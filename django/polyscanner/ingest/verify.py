############################################################
#  [*] Verify — reconciliation of trades against the chain
#
#  The exactly-once machinery (segments.py) is only as good
#  as its proof. run_check() samples random 100-block windows
#  inside already-processed fills ranges, re-fetches their
#  OrderFilled logs from the RPC and compares the decodable
#  events (tx_hash, log_index) with the chain rows stored in
#  `trades` for the same blocks:
#
#    missing — on chain, not in the table   (lost writes)
#    extra   — in the table, not on chain, or stored twice
#              (double writes, reorged blocks)
#
#  and walks the segment ledger for planning holes (a block
#  range between CUTOVER_BLOCK and the live tail that no
#  segment covers). Every run is stored as an IngestionCheck;
#  ok means zero missing, zero extra, no holes.
#
#  The V3 exchange's fills are held to the chain only where
#  the streams have read them all (segments.v3_fills_complete_
#  from: the live tail since it took the exchange in, and the
#  history once its segments are done). A window below that
#  block is compared without that exchange on either side —
#  its fills there are not missing, they are not read yet.
############################################################


import random

from django.db import connection

from ..models import IngestionCheck, ScanSegment
from . import segments
from .contracts import CTF_EXCHANGES, CUTOVER_BLOCK, EXCHANGE_CODES, EXCHANGES, V3_EXCHANGE
from .fills import decode_fill, fetch_fill_logs








############################################################
# processed_ranges
############################################################
#
# [start, next_block − 1] of every segment that has written
# something — the blocks a check may sample.
#
# Used by:
#   - run_check (below)
############################################################

def processed_ranges(stream="fills"):
    return [
        (s.start_block, s.next_block - 1)
        for s in ScanSegment.objects.filter(stream=stream).order_by("start_block")
        if s.next_block > s.start_block
    ]








############################################################
# ledger_holes
############################################################
#
# Block ranges between CUTOVER_BLOCK and the live tail's
# start that no segment of `stream` was planned for. A
# healthy ledger returns [].
#
# Used by:
#   - run_check (below)
############################################################

def ledger_holes(stream="fills"):
    segments = list(ScanSegment.objects.filter(stream=stream).order_by("start_block"))
    holes = []
    expected = CUTOVER_BLOCK
    for s in segments:
        if s.start_block > expected:
            holes.append([expected, s.start_block - 1])
        if s.end_block is None:
            break
        expected = max(expected, s.end_block + 1)
    return holes








############################################################
# _window_keys
############################################################
#
# (chain keys, table keys with multiplicity) for one window.
# The table query is bounded by the window's timestamps so
# TimescaleDB prunes to the one or two chunks involved. `v3`
# says whether the V3 exchange's fills belong in the
# comparison; without it they are left out of both sides.
############################################################

def _window_keys(rpc, cur, a, b, v3=True):
    logs = fetch_fill_logs(rpc, a, b, exchanges=EXCHANGES if v3 else CTF_EXCHANGES)
    stamps = {}
    if any(not log.get("blockTimestamp") for log in logs) or not logs:
        stamps = rpc.block_timestamps({a, b} | {int(log["blockNumber"], 16) for log in logs})

    chain = set()
    times = []
    for log in logs:
        row = decode_fill(log, stamps.get(int(log["blockNumber"], 16)))
        if row is not None:
            chain.add((row[2], row[3]))
            times.append(row[0])

    if times:
        t0, t1 = min(times), max(times)
    else:
        from datetime import datetime, timezone
        t0 = datetime.fromtimestamp(stamps[a], timezone.utc)
        t1 = datetime.fromtimestamp(stamps[b], timezone.utc)

    cur.execute("""
        SELECT tx_hash, log_index, count(*)
        FROM trades
        WHERE source = 1
          AND time BETWEEN %s - interval '1 second' AND %s + interval '1 second'
          AND block_number BETWEEN %s AND %s
          AND (%s OR exchange IS DISTINCT FROM %s)
        GROUP BY tx_hash, log_index
    """, [t0, t1, a, b, v3, EXCHANGE_CODES[V3_EXCHANGE]])
    table = {(tx, li): n for tx, li, n in cur.fetchall()}
    return chain, table








############################################################
# run_check
############################################################
#
# Samples `windows` windows (length-weighted over the
# processed ranges), compares, stores and returns the
# IngestionCheck.
#
# Used by:
#   - tasks.verify_ingestion (daily), verify_ingestion command
############################################################

def run_check(rpc, windows=20, span=100):
    ranges = [(a, b) for a, b in processed_ranges() if b - a + 1 >= span]
    total = sum(b - a + 1 for a, b in ranges)
    missing = extra = events = 0
    samples = []
    v3_from = segments.v3_fills_complete_from()

    with connection.cursor() as cur:
        for _ in range(windows if total else 0):
            pick = random.randrange(total)
            for a, b in ranges:
                length = b - a + 1
                if pick < length:
                    start = a + min(pick, length - span)
                    break
                pick -= length
            end = start + span - 1

            v3 = v3_from is not None and start >= v3_from
            chain, table = _window_keys(rpc, cur, start, end, v3)
            lost = len(chain - table.keys())
            double = sum(n - 1 for n in table.values() if n > 1) + len(table.keys() - chain)
            missing += lost
            extra += double
            events += len(chain)
            samples.append({"from": start, "to": end, "chain": len(chain), "missing": lost, "extra": double,
                            "v3": v3})

    holes = ledger_holes()
    return IngestionCheck.objects.create(
        windows=len(samples), events_chain=events, missing=missing, extra=extra,
        ledger_holes=holes, ok=(missing == 0 and extra == 0 and not holes),
        details={"samples": samples},
    )
