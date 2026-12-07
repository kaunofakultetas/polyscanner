############################################################
#  [*] 01_fetch — the money flowing into and out of wallets
#
#  Every Transfer of the three dollars Polymarket wallets
#  hold — pUSD (Polymarket USD, the V2 exchanges' collateral
#  since 2026-04-28), USDC.e (what pUSD wraps) and native
#  USDC — straight from the Polygon RPC in 100-block getLogs
#  windows (the free tier's cap), all three tokens in one
#  call. A window carries ~20–40k transfers, almost all of
#  them trade settlement, so each is sorted by transaction
#  and only the money flows are kept:
#
#    deposit     — pUSD minted to a wallet outside any trade
#                  or CTF transaction (USDC.e wrapped into
#                  pUSD); every leg of the transaction is
#                  kept, so the route and whoever paid it in
#                  can be followed
#    withdrawal  — pUSD burned outside a trade (the wallets'
#                  pUSD → the relay contract → burn); every
#                  leg kept
#    peer        — pUSD moved between non-Polymarket
#                  addresses, no mint or burn; every leg kept
#    wallet_usdc — a USDC.e / USDC transfer in any other
#                  transaction that touches a wallet of
#                  cache/wallets.parquet (00_wallets.py)
#
#  Dropped: transactions with a pUSD leg to or from an
#  exchange (trades — already on the tape) and those with a
#  leg to or from the CTF, the neg-risk adapter or its
#  wrapped collateral (splits, merges, redemptions — the
#  ledger's PnL already holds them).
#
#    python3 01_fetch.py <first_block> <last_block> [workers]
#    python3 01_fetch.py probe <first_block> <windows>
#
#  Resumable: one parquet shard of legs per SHARD blocks in
#  cache/flows/ and its counts in cache/flows_stats/, each
#  written whole (under a .tmp name, then renamed) or not at
#  all, skipped when present. The shard holding last_block
#  ends there — delete it before extending the range.
############################################################


import os
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import orjson
import pyarrow as pa
import pyarrow.parquet as pq
import requests

RPC = os.environ.get("POLYGON_RPC_URL", "https://polygon.drpc.org")
CACHE = "/research/flows_v2/cache"
OUT = f"{CACHE}/flows"
STATS = f"{CACHE}/flows_stats"
WINDOW = 100
SHARD = 100_000
FLUSH = 50

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x" + "0" * 40

# The tokens, by the small code stored in `token`; all have
# 6 decimals, so `amount` is micro-dollars
PUSD = "0xc011a7e12a19f7b1f670d46f03b03f3342e82dfb"
USDC_E = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
TOKENS = {PUSD: 1, USDC_E: 2, USDC: 3}

# A pUSD leg to or from one of these is trade settlement
EXCHANGES = {
    "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e",   # V1 CTF exchange
    "0xc5d563a36ae78145c45a50134d48a1215220f80a",   # V1 neg-risk exchange
    "0xe111180000d2663c0091e4f400237545b87b996b",   # V2 CTF exchange
    "0xe2222d279d744050d28e00520010520000310f59",   # V2 neg-risk exchange
}

# A leg to or from one of these is a split, merge or
# redemption: the CTF, the neg-risk adapter and its wrapped
# collateral
CTF_SIDE = {
    "0x4d97dcd97ec945f40cf65f87097ace5ea0476045",
    "0xd91e80cf2e7be2e162c6513ced06f1dd0da35296",
    "0x3a3bd7bb9528e159577f7c2e685cc81a765002e2",
}

# Addresses that are never a wallet's counterparty in a
# peer transfer
POLYMARKET = EXCHANGES | CTF_SIDE | {PUSD}

SCHEMA = pa.schema([
    ("block", pa.int64()), ("block_ts", pa.int64()), ("tx", pa.string()), ("log_index", pa.int32()),
    ("token", pa.int8()), ("src", pa.string()), ("dst", pa.string()), ("amount", pa.int64()), ("kind", pa.string()),
])

# Per shard: the transfers seen per token, the transactions
# per class, and the kept legs per kind — the volume checks
# of FINDINGS §1
STATS_SCHEMA = pa.schema([
    ("start", pa.int64()), ("last", pa.int64()), ("seconds", pa.float64()),
    ("logs_pusd", pa.int64()), ("logs_usdc_e", pa.int64()), ("logs_usdc", pa.int64()),
    ("tx_trade", pa.int64()), ("tx_ctf", pa.int64()), ("tx_deposit", pa.int64()), ("tx_withdrawal", pa.int64()),
    ("tx_peer", pa.int64()), ("tx_usdc", pa.int64()),
    ("rows_deposit", pa.int64()), ("rows_withdrawal", pa.int64()), ("rows_peer", pa.int64()),
    ("rows_wallet_usdc", pa.int64()),
])

# The wallets of cache/wallets.parquet — loaded once per
# worker process (load_wallets)
WALLETS = set()








############################################################
# load_wallets
############################################################
#
# Fills WALLETS from cache/wallets.parquet (~3M addresses,
# ~350 MB as a Python set) — the worker initializer.
#
# Used by:
#   - __main__ (below) — each worker process, and the probe
############################################################

def load_wallets():
    WALLETS.update(pq.read_table(f"{CACHE}/wallets.parquet", columns=["address"]).column("address").to_pylist())








############################################################
# get_logs
############################################################
#
# The three tokens' Transfer events over [a, b], with
# retries and exponential backoff (up to a minute between
# tries, so a throttled provider is waited out rather than
# hammered); a range or size refusal halves the window.
#
# Used by:
#   - fetch_window (below)
############################################################

def get_logs(session, a, b):
    payload = {"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [{
        "address": list(TOKENS), "topics": [TRANSFER], "fromBlock": hex(a), "toBlock": hex(b)}]}
    delay = 1.0
    last = None
    for _attempt in range(12):
        try:
            # orjson: a window is 20–40 MB of JSON
            body = orjson.loads(session.post(RPC, json=payload, timeout=120).content)
            if "error" in body:
                message = str(body["error"]).lower()
                if any(f in message for f in ("range", "too many", "too large", "exceed", "limit")) or body["error"].get("code") == 35:
                    if a == b:
                        raise RuntimeError(f"block {a} refused: {body['error']}")
                    mid = (a + b) // 2
                    return get_logs(session, a, mid) + get_logs(session, mid + 1, b)
                raise RuntimeError(str(body["error"]))
            if not isinstance(body.get("result"), list):
                raise RuntimeError(f"no result: {str(body)[:200]}")
            return body["result"]
        except (requests.RequestException, orjson.JSONDecodeError, ValueError, RuntimeError) as error:
            last = error
            time.sleep(delay)
            delay = min(delay * 2, 60)
    raise RuntimeError(f"getLogs {a}-{b} failed: {last}")








############################################################
# classify
############################################################
#
# One transaction's legs → its class. Trade and CTF first:
# a transaction that settles a trade or touches the CTF is
# not a money flow even when it also mints or burns pUSD
# (redemption payouts mint pUSD to the wallet — the ledger
# already has them). Then a pUSD mint makes a deposit, a
# burn a withdrawal, any other pUSD leg a peer transfer;
# what is left moves only USDC.e / USDC.
#
# Used by:
#   - fetch_window (below)
############################################################

def classify(legs):
    if any(token == 1 and (src in EXCHANGES or dst in EXCHANGES) for token, src, dst, _, _ in legs):
        return "trade"
    if any(src in CTF_SIDE or dst in CTF_SIDE for _, src, dst, _, _ in legs):
        return "ctf"
    if any(token == 1 and src == ZERO for token, src, _, _, _ in legs):
        return "deposit"
    if any(token == 1 and dst == ZERO for token, _, dst, _, _ in legs):
        return "withdrawal"
    if any(token == 1 for token, _, _, _, _ in legs):
        return "peer"
    return "usdc"








############################################################
# fetch_window
############################################################
#
# One getLogs window → the kept legs (SCHEMA dicts) and its
# counts (added into `counts`). A transaction's logs all
# sit in one block, so a window always holds whole
# transactions.
#
# Used by:
#   - fetch_shard, probe (below)
############################################################

def fetch_window(session, a, b, counts):
    txs = defaultdict(list)
    meta = {}


    # STEP 1: the window's transfers, grouped by transaction
    # ======================================================
    for log in get_logs(session, a, b):
        topics = log["topics"]
        if len(topics) != 3:
            continue
        token = TOKENS[log["address"].lower()]
        counts[("logs", token)] += 1
        tx = log["transactionHash"]
        txs[tx].append((token, "0x" + topics[1][-40:], "0x" + topics[2][-40:], int(log["data"], 16), int(log["logIndex"], 16)))
        if tx not in meta:
            meta[tx] = (int(log["blockNumber"], 16), int(log["blockTimestamp"], 16) if log.get("blockTimestamp") else None)


    # STEP 2: classify each transaction and keep its money
    # flows — every leg of a deposit, withdrawal or peer
    # transfer, only the wallet legs of a USDC one
    # ====================================================
    rows = []
    for tx, legs in txs.items():
        kind = classify(legs)
        counts[("tx", kind)] += 1
        if kind in ("trade", "ctf"):
            continue
        if kind == "usdc":
            legs = [leg for leg in legs if leg[1] in WALLETS or leg[2] in WALLETS]
            kind = "wallet_usdc"
        block, block_ts = meta[tx]
        for token, src, dst, amount, log_index in legs:
            rows.append({"block": block, "block_ts": block_ts, "tx": tx, "log_index": log_index, "token": token,
                         "src": src, "dst": dst, "amount": amount, "kind": kind})
        counts[("rows", kind)] += len(legs)
    return rows








############################################################
# fetch_shard
############################################################
#
# One SHARD of blocks → its legs parquet and its counts
# parquet, each under a .tmp name, then renamed — the stats
# file last, so a shard counts as done only when both are
# whole. The legs go out a row group per FLUSH windows: a
# whole shard of them as Python dicts is over a GB per
# worker.
#
# Used by:
#   - __main__ (below)
############################################################

def fetch_shard(start, last):
    path, stats_path = f"{OUT}/{start:09d}.parquet", f"{STATS}/{start:09d}.parquet"
    if os.path.exists(stats_path):
        return start, None
    started = time.monotonic()
    session = requests.Session()
    counts = Counter()
    rows = []
    end = min(start + SHARD - 1, last)
    with pq.ParquetWriter(f"{path}.tmp", SCHEMA, compression="zstd") as writer:
        for n, a in enumerate(range(start, end + 1, WINDOW), 1):
            rows.extend(fetch_window(session, a, min(a + WINDOW - 1, end), counts))
            if n % FLUSH == 0 or a + WINDOW > end:
                writer.write_table(pa.Table.from_pylist(rows, schema=SCHEMA))
                rows = []
    os.rename(f"{path}.tmp", path)
    stats = {"start": start, "last": end, "seconds": time.monotonic() - started,
             "logs_pusd": counts[("logs", 1)], "logs_usdc_e": counts[("logs", 2)], "logs_usdc": counts[("logs", 3)],
             **{f"tx_{k}": counts[("tx", k)] for k in ("trade", "ctf", "deposit", "withdrawal", "peer", "usdc")},
             **{f"rows_{k}": counts[("rows", k)] for k in ("deposit", "withdrawal", "peer", "wallet_usdc")}}
    pq.write_table(pa.Table.from_pylist([stats], schema=STATS_SCHEMA), f"{stats_path}.tmp", compression="zstd")
    os.rename(f"{stats_path}.tmp", stats_path)
    return start, stats








############################################################
# probe
############################################################
#
# `windows` windows from first_block, nothing written: the
# kept rows per kind and the time per window — what sizes
# the full run.
#
# Used by:
#   - __main__ (below) — `probe` mode
############################################################

def probe(first, windows):
    load_wallets()
    session = requests.Session()
    counts = Counter()
    started = time.monotonic()
    for a in range(first, first + windows * WINDOW, WINDOW):
        fetch_window(session, a, a + WINDOW - 1, counts)
    seconds = (time.monotonic() - started) / windows
    print(f"{windows} windows from {first}: {seconds:.2f} s per window")
    for key, n in sorted(counts.items(), key=str):
        print(f"  {key}: {n:,} ({n / windows:,.1f} per window)")








if __name__ == "__main__":
    if sys.argv[1] == "probe":
        probe(int(sys.argv[2]), int(sys.argv[3]))
        sys.exit()
    first, last = int(sys.argv[1]), int(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(STATS, exist_ok=True)
    starts = list(range(first - first % SHARD, last + 1, SHARD))
    started = time.monotonic()
    done = 0
    with ProcessPoolExecutor(workers, initializer=load_wallets) as pool:
        for start, stats in pool.map(fetch_shard, starts, [last] * len(starts)):
            done += 1
            elapsed = time.monotonic() - started
            if stats is None:
                print(f"shard {start:,}: already done ({done}/{len(starts)})", flush=True)
                continue
            kept = sum(stats[f"rows_{k}"] for k in ("deposit", "withdrawal", "peer", "wallet_usdc"))
            print(f"shard {start:,}: {stats['logs_pusd'] + stats['logs_usdc_e'] + stats['logs_usdc']:,} transfers, "
                  f"{stats['tx_deposit']:,} deposits, {stats['tx_withdrawal']:,} withdrawals, {stats['tx_peer']:,} peer, "
                  f"{kept:,} legs kept, {stats['seconds']:.0f} s  ({done}/{len(starts)}, {elapsed / 60:.0f} min)", flush=True)
