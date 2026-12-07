############################################################
#  [*] rpc_common — paced Polygon RPC for the fetch scripts
#
#  The updown_identify fetchers (03_fetch_creation.py,
#  08_fetch_resolution.py) run INSIDE the polyscanner-django
#  container, the only one with egress to the RPC provider:
#
#    sudo -n docker exec -i polyscanner-django \
#      python3 /research/updown_identify/<script>.py \
#      >> research/updown_identify/cache/<file>.jsonl
#
#  /research is mounted read-only there, so every fetcher
#  prints one JSON record per line on stdout (the caller
#  appends them to the cache file) and resumes by reading the
#  keys already present in that file.
#
#  The production backfill shares the provider's free tier:
#  Pacer keeps this study at ≤ 2 HTTP requests per second,
#  and batches carry at most BATCH calls.
############################################################


import json
import os
import sys
import time

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from polyscanner.ingest.rpc import PolygonRpc, RpcError  # noqa: E402,F401

STUDY = "/research/updown_identify"
CACHE = f"{STUDY}/cache"

CTF = "0x4d97dcd97ec945f40cf65f87097ace5ea0476045"
ENTRY_POINT = "0x4337084d9e255ff0702461cf8895ce9e3b5ff108"
CRYPTO_ORACLE = "0x58e1745bedda7312c4cddb72618923da1b90efde"

# ConditionPreparation(bytes32 indexed conditionId, address indexed oracle,
#                      bytes32 indexed questionId, uint256 outcomeSlotCount)
TOPIC_PREP = "0xab3760c3bd2bb38b5bcf54dc79802ed67338b4cf29f3054ded67ed24661e4177"
# the crypto resolver's own report event: data = (questionId, payouts[]),
# topic1 = the reporting account
TOPIC_ORACLE_REPORT = "0xc50439cd283e6353c0e168fc9138df7f9d5ef15bd02cc0e63cb80f5e474b2e27"
# UserOperationEvent(bytes32 indexed userOpHash, address indexed sender,
#                    address indexed paymaster, uint256 nonce, bool success,
#                    uint256 actualGasCost, uint256 actualGasUsed)
TOPIC_USER_OP = "0x49628fd1471006c1482da88028e9ce4dbb080b815c9b0344d39e5a8e6ec1419f"

ORACLE_TOPIC = "0x" + CRYPTO_ORACLE[2:].rjust(64, "0")

BATCH = 10
MAX_RPS = 2.0








############################################################
# Pacer
############################################################
#
# A minimal rate limiter: wait() blocks until at least
# 1 / MAX_RPS seconds have passed since the previous
# request.
#
# Used by:
#   - paced_call / paced_batch (below)
############################################################

class Pacer:

    def __init__(self, rps=MAX_RPS):
        self.gap = 1.0 / rps
        self.last = 0.0






    ############################################################
    # Pacer.wait
    ############################################################

    def wait(self):
        delay = self.last + self.gap - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        self.last = time.monotonic()








_RPC = None
_PACER = Pacer()








############################################################
# rpc
############################################################
#
# The process-wide PolygonRpc client (production's retrying
# multi-URL client from polyscanner.ingest.rpc).
#
# Used by:
#   - paced_call / paced_batch (below)
############################################################

def rpc():
    global _RPC
    if _RPC is None:
        _RPC = PolygonRpc()
    return _RPC








############################################################
# paced_call
############################################################
#
# One JSON-RPC call behind the pacer.
#
# Used by:
#   - 03_fetch_creation.py, 08_fetch_resolution.py
############################################################

def paced_call(method, params):
    _PACER.wait()
    return rpc().call(method, params)








############################################################
# paced_batch
############################################################
#
# Several calls of one method as JSON-RPC batches of at most
# BATCH entries (one paced HTTP request each). Returns the
# results in input order; an entry-level error raises
# RpcError (the caller's record is then simply not written
# and the next run retries it).
#
# Used by:
#   - 03_fetch_creation.py, 08_fetch_resolution.py
############################################################

def paced_batch(method, params_list):
    out = []
    for i in range(0, len(params_list), BATCH):
        chunk = params_list[i:i + BATCH]
        payload = [{"jsonrpc": "2.0", "id": j, "method": method, "params": p} for j, p in enumerate(chunk)]
        _PACER.wait()
        answers = rpc()._request(payload, f"{method}[batch]")
        by_id = {a.get("id"): a for a in answers}
        for j in range(len(chunk)):
            a = by_id.get(j)
            if a is None or a.get("error") or a.get("result") is None:
                raise RpcError(f"{method}: {a.get('error') if a else 'missing answer'}")
            out.append(a["result"])
    return out








############################################################
# done_keys
############################################################
#
# The `key` field of every record already in a JSONL cache
# file (missing file = nothing done), so a rerun only
# fetches what is missing. A torn last line (the previous
# run was killed mid-write) is ignored.
#
# Used by:
#   - 03_fetch_creation.py, 08_fetch_resolution.py
############################################################

def done_keys(path):
    keys = set()
    if not os.path.exists(path):
        return keys
    with open(path) as f:
        for line in f:
            try:
                keys.add(json.loads(line)["key"])
            except (ValueError, KeyError):
                continue
    return keys








############################################################
# emit
############################################################
#
# One record → one stdout line (flushed, so a killed run
# loses at most the record in flight).
#
# Used by:
#   - 03_fetch_creation.py, 08_fetch_resolution.py
############################################################

def emit(record):
    sys.stdout.write(json.dumps(record, separators=(",", ":")) + "\n")
    sys.stdout.flush()
