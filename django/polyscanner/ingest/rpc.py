############################################################
#  [*] Polygon JSON-RPC client — raw, retrying, multi-URL
#
#  A thin requests-based client instead of web3.py: a busy
#  100-block eth_getLogs answers ~14k logs / 13 MB, and
#  web3's per-field formatters (AttributeDict, HexBytes)
#  cost more CPU than the whole decode. Logs come back as
#  plain dicts of hex strings.
#
#  Endpoints come from settings.POLYGON_RPC_URLS (drpc's
#  free tier today, Alchemy once its key arrives); a failed
#  attempt rotates to the next URL. Two failure classes:
#
#    RangeTooLarge — the provider refuses the block span
#                    (drpc free: code 35 above ~100 blocks);
#                    never retried here, callers split the
#                    window (fills.fetch_fill_logs)
#    RpcError      — everything else, after max_attempts
#                    tries with jittered exponential backoff
#                    (1s → 60s); callers leave their cursor
#                    in place and redo the step later
############################################################


import json
import logging
import random
import time

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# orjson parses a 13 MB getLogs answer ~4x faster than the
# stdlib — it is in the image, but the client works without it
try:
    import orjson
    _loads = orjson.loads
except ImportError:
    _loads = json.loads

# The live tail's finality probe: two quick tries — not the
# full retry policy, which would stall a tick for minutes —
# and after a failure, how long (s) the tail keeps to head −
# confirmations before asking again
FINALITY_ATTEMPTS = 2
FINALITY_RETRY = 300

# Error-message fragments that mean "ask for less", not
# "something broke" — providers phrase it differently
_RANGE_FRAGMENTS = (
    "block range", "ranges over", "too many", "range is too large", "response size",
    "query returned more than", "limit exceeded", "exceeds the limit",
)








############################################################
# RpcError / RangeTooLarge
############################################################

class RpcError(Exception):
    pass


class RangeTooLarge(RpcError):
    pass








############################################################
# PolygonRpc
############################################################
#
# One client per worker process (the requests.Session keeps
# connections alive). `calls` / `bytes_in` count traffic for
# the step logs; the block-timestamp cache is bounded and
# only used for providers that omit log.blockTimestamp.
#
# Used by:
#   - ingest/fills.py, ingest/discovery.py — every fetch
#   - ingest/segments.py — the chain head
############################################################

class PolygonRpc:

    def __init__(self, urls=None, timeout=90, max_attempts=8):
        self.urls = list(urls or settings.POLYGON_RPC_URLS)
        self.timeout = timeout
        self.max_attempts = max_attempts
        self.session = requests.Session()
        self.calls = 0
        self.bytes_in = 0
        self._url_index = 0
        self._timestamps = {}
        self._finality_retry_at = 0.0
        # Whether the last safe_head was the finalized block
        self.finality = False






    ############################################################
    # PolygonRpc._request
    ############################################################
    #
    # POSTs one payload (a single call or a batch list) with
    # the retry policy described in the file header (at most
    # `attempts` tries, default max_attempts). Returns the
    # decoded JSON body; JSON-RPC level errors are left for
    # the caller to inspect, except range refusals, which are
    # raised as RangeTooLarge at once.
    ############################################################

    def _request(self, payload, label, attempts=None):
        attempts = attempts or self.max_attempts
        delay = 1.0
        last_error = None

        for _attempt in range(attempts):
            url = self.urls[self._url_index % len(self.urls)]
            try:
                response = self.session.post(url, json=payload, timeout=self.timeout)
                self.calls += 1
                self.bytes_in += len(response.content)
                body = _loads(response.content) if response.content else None

                # A range refusal comes back as HTTP 400 with a
                # JSON-RPC error body — check it before the status
                error = body.get("error") if isinstance(body, dict) else None
                if error:
                    message = str(error.get("message", "")).lower()
                    if error.get("code") == 35 or any(f in message for f in _RANGE_FRAGMENTS):
                        raise RangeTooLarge(f"{label}: {error}")
                    raise RpcError(f"{label}: {error}")

                response.raise_for_status()
                return body

            except RangeTooLarge:
                raise
            except (requests.RequestException, ValueError, RpcError) as e:
                last_error = e
                self._url_index += 1
                time.sleep(delay * (1 + random.random() / 2))
                delay = min(delay * 2, 60)

        raise RpcError(f"{label} failed after {attempts} attempts: {last_error}")






    ############################################################
    # PolygonRpc.call
    ############################################################

    def call(self, method, params, attempts=None):
        body = self._request({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, method, attempts)
        return body["result"]






    ############################################################
    # PolygonRpc.head
    ############################################################

    def head(self):
        return int(self.call("eth_blockNumber", []), 16)






    ############################################################
    # PolygonRpc.safe_head
    ############################################################
    #
    # The newest block the live tail may write: the chain's
    # finalized block (Polygon's deterministic finality —
    # measured 3–4 blocks, ~5 s behind the head, where a fixed
    # margin needed ~100 s), which no reorg can touch. When it
    # cannot be read — a provider without the tag, or an
    # outage — the tail keeps to the old rule, head −
    # `confirmations`, and asks again after FINALITY_RETRY: an
    # outage never leaves it on the slow rule for good.
    #
    # Used by:
    #   - ingest_live — the limit of every tick
    ############################################################

    def safe_head(self, confirmations):
        if time.monotonic() >= self._finality_retry_at:
            try:
                finalized = self.call("eth_getBlockByNumber", ["finalized", False], attempts=FINALITY_ATTEMPTS)
                self.finality = True
                return int(finalized["number"], 16)
            except (RpcError, KeyError, TypeError, ValueError) as error:
                logger.warning("no finalized block from the RPC (%s) — %d blocks behind the head for the next %d s",
                               error, confirmations, FINALITY_RETRY)
                self._finality_retry_at = time.monotonic() + FINALITY_RETRY
        self.finality = False
        return self.head() - confirmations






    ############################################################
    # PolygonRpc.get_logs
    ############################################################
    #
    # eth_getLogs over [from_block, to_block] inclusive.
    # `topics` follows the JSON-RPC shape: position 0 may be
    # a list (OR of event signatures).
    ############################################################

    def get_logs(self, addresses, topics, from_block, to_block):
        return self.call("eth_getLogs", [{
            "address": addresses,
            "topics": topics,
            "fromBlock": hex(from_block),
            "toBlock": hex(to_block),
        }])






    ############################################################
    # PolygonRpc.block_timestamps
    ############################################################
    #
    # block → unix timestamp for providers whose logs lack
    # blockTimestamp (drpc includes it; not every provider
    # does). Batched 50 per request, cached (bounded at
    # 200k blocks — cleared, not LRU, when it overflows).
    ############################################################

    def block_timestamps(self, blocks):
        missing = sorted({b for b in blocks if b not in self._timestamps})

        for i in range(0, len(missing), 50):
            chunk = missing[i:i + 50]
            batch = [
                {"jsonrpc": "2.0", "id": j, "method": "eth_getBlockByNumber", "params": [hex(b), False]}
                for j, b in enumerate(chunk)
            ]
            answers = self._request(batch, "eth_getBlockByNumber[batch]")
            for answer in answers:
                if answer.get("error") or not answer.get("result"):
                    raise RpcError(f"eth_getBlockByNumber: {answer.get('error')}")
                self._timestamps[chunk[answer["id"]]] = int(answer["result"]["timestamp"], 16)

        if len(self._timestamps) > 200_000:
            wanted = {b: self._timestamps[b] for b in blocks}
            self._timestamps = dict(wanted)
            return wanted
        return {b: self._timestamps[b] for b in blocks}
