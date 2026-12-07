############################################################
#  [*] 01_fetch — the UMA oracle's events for Polymarket
#
#  ProposePrice / DisputePrice / Settle of the Optimistic
#  Oracles Polymarket's UMA adapters request prices from
#  (0x2c0367… for the UMA CTF adapter 0x65070be9… and the
#  neg-risk side's 0x69c47de9…; UMA's OptimisticOracleV2
#  0xee3afe… for the older adapter 0x6a9d2226…), straight from the
#  Polygon RPC in 100-block getLogs windows (the free tier's
#  cap). A proposal is the moment an outcome becomes public
#  and pending: the trigger research/favorites_v2 could not
#  test (its one positive ex-post pocket, the last hour
#  before resolution).
#
#    python3 01_fetch.py <first_block> <last_block> [workers]
#
#  Resumable: one parquet shard per SHARD blocks in
#  cache/oo/, written whole or not at all, skipped when
#  present.
############################################################


import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pyarrow as pa
import pyarrow.parquet as pq
import requests
from eth_abi import decode
from eth_utils import keccak

RPC = os.environ.get("POLYGON_RPC_URL", "https://polygon.drpc.org")
OUT = "/research/uma_v2/cache/oo"

ORACLES = ["0x2c0367a9db231ddebd88a94b4f6461a6e47c58b1", "0xee3afe347d5c74317041e2618c49534daf887c24"]
REQUESTERS = {"0x65070be91477460d8a7aeeb94ef92fe056c2f2a7", "0x69c47de9d4d3dad79590d61b9e05918e03775f24",
              "0x6a9d222616c90fca5754cd1333cfd9b7fb6a4f74"}

# OptimisticOracleV2 events: name, non-indexed ABI types
EVENTS = {
    "0x6e51dd00371aabffa82cd401592f76ed51e98a9ea4b58751c70463a2c78b5ca1":
        ("propose", ["bytes32", "uint256", "bytes", "int256", "uint256", "address"]),
    "0x5165909c3d1c01c5d1e121ac6f6d01dda1ba24bc9e1f975b5a375339c15be7f3":
        ("dispute", ["bytes32", "uint256", "bytes", "int256"]),
    "0x3f384afb4bd9f0aef0298c80399950011420eb33b0e1a750b20966270247b9a0":
        ("settle", ["bytes32", "uint256", "bytes", "int256", "uint256"]),
}

WINDOW = 100
SHARD = 100_000

SCHEMA = pa.schema([
    ("block", pa.int64()), ("log_index", pa.int32()), ("tx", pa.string()), ("block_ts", pa.int64()),
    ("event", pa.string()), ("oracle", pa.string()), ("requester", pa.string()), ("proposer", pa.string()), ("disputer", pa.string()),
    ("request_ts", pa.int64()), ("ancillary_hash", pa.string()), ("ancillary_head", pa.string()),
    ("price", pa.float64()), ("expiration_ts", pa.int64()),
])








############################################################
# get_logs
############################################################
#
# The oracles' three events over [a, b], with retries and
# backoff; a range refusal halves the window.
#
# Used by:
#   - fetch_shard (below)
############################################################

def get_logs(session, a, b):
    payload = {"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [{
        "address": ORACLES, "topics": [list(EVENTS)], "fromBlock": hex(a), "toBlock": hex(b)}]}
    delay = 1.0
    for _attempt in range(10):
        try:
            body = session.post(RPC, json=payload, timeout=60).json()
            if "error" in body:
                message = str(body["error"]).lower()
                if "range" in message or "too many" in message or body["error"].get("code") == 35:
                    if a == b:
                        raise RuntimeError(f"block {a} refused: {body['error']}")
                    mid = (a + b) // 2
                    return get_logs(session, a, mid) + get_logs(session, mid + 1, b)
                raise RuntimeError(str(body["error"]))
            return body["result"]
        except (requests.RequestException, ValueError, RuntimeError) as error:
            last = error
            time.sleep(delay)
            delay = min(delay * 2, 60)
    raise RuntimeError(f"getLogs {a}-{b} failed: {last}")








############################################################
# row
############################################################
#
# One log → a SCHEMA row, or None for a requester that is
# not Polymarket's.
#
# Used by:
#   - fetch_shard (below)
############################################################

def row(log):
    topics = log["topics"]
    requester = "0x" + topics[1][-40:]
    if requester not in REQUESTERS:
        return None
    name, types = EVENTS[topics[0]]
    values = decode(types, bytes.fromhex(log["data"][2:]))
    ancillary = values[2]
    return {
        "block": int(log["blockNumber"], 16), "log_index": int(log["logIndex"], 16), "tx": log["transactionHash"],
        "block_ts": int(log["blockTimestamp"], 16) if log.get("blockTimestamp") else None,
        "event": name, "oracle": log["address"].lower(), "requester": requester, "proposer": "0x" + topics[2][-40:],
        "disputer": "0x" + topics[3][-40:] if len(topics) > 3 else "",
        "request_ts": values[1], "ancillary_hash": "0x" + keccak(ancillary).hex(),
        "ancillary_head": ancillary[:300].decode("utf-8", "replace"),
        "price": values[3] / 1e18, "expiration_ts": values[4] if name == "propose" else None,
    }








############################################################
# fetch_shard
############################################################
#
# One SHARD of blocks → its parquet, written under a .tmp
# name and renamed, so a killed run leaves no half shard.
#
# Used by:
#   - __main__ (below)
############################################################

def fetch_shard(start, last):
    path = f"{OUT}/{start:09d}.parquet"
    if os.path.exists(path):
        return 0
    session = requests.Session()
    rows = []
    for a in range(start, min(start + SHARD, last + 1), WINDOW):
        for log in get_logs(session, a, min(a + WINDOW - 1, start + SHARD - 1, last)):
            parsed = row(log)
            if parsed:
                rows.append(parsed)
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), f"{path}.tmp", compression="zstd")
    os.rename(f"{path}.tmp", path)
    return len(rows)








if __name__ == "__main__":
    first, last = int(sys.argv[1]), int(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    os.makedirs(OUT, exist_ok=True)
    starts = range(first - first % SHARD, last + 1, SHARD)
    started = time.monotonic()
    with ThreadPoolExecutor(workers) as pool:
        for n, (start, rows) in enumerate(zip(starts, pool.map(lambda s: fetch_shard(s, last), starts)), 1):
            print(f"shard {start:,}: {rows:,} events  ({n}/{len(starts)}, {time.monotonic() - started:.0f}s)", flush=True)
