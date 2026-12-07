############################################################
#  [*] Repair — attribution of fills older than a week
#
#  attribute_pending patches the last 7 days' fills of a
#  market listed late (polyscanner/ingest/listing.py); its
#  older fills sit in compressed chunks. There TimescaleDB
#  2.30 rewrites a WHOLE chunk for the join attribute_pending
#  runs, for an IN / ANY / OR list of tokens and for
#  condition_id IS NULL alone, and only the batches holding
#  the rows for ONE token_id = constant — measured 2026-11-05
#  on throwaway copies of the production layout: 300k tuples
#  decompressed for 2k matches (the 100k per-statement limit
#  stops it) against 2 of 300 batches moved, 20 of 2,000 on a
#  2M-row week, the rest filtered after an in-memory
#  decompression. So the repair runs one UPDATE per token and
#  chunk, bounded by the token's first and last fill there
#  (the batches' time metadata spares most of a 15-minute
#  market's week). Each used to decompress the chunk's
#  batches in memory, ~24 s on a production week; since the
#  compact layout (polyscanner 0020) the columnstore keeps a
#  bloom filter on token_id, which leaves the statement the
#  batches holding the token — under a second. The moved
#  batches leave the chunk partially compressed, and
#  compress_backfilled merges them back as new batches (2
#  written, 298 untouched in the test).
#
#  The work list is built one chunk at a time, each count
#  bounded by constants the planner prunes the other chunks
#  with. Joined to the chunks view instead, the planner took
#  the view for one row and rescanned the whole window once
#  per chunk of the table: a 400-day run read 2.3 TB in 26 h
#  without finishing its list (2026-11-07), where one pass
#  takes ~2 s per chunk.
#
#  The batches a patch moves leave its chunk partially
#  compressed, and compress_backfilled (hourly, at :20) and
#  the trades compression policy merge such rows back into
#  compressed batches — moving rows a unit in flight may be
#  patching. Its UPDATE then fails with a serialization
#  failure (run 35846 died of one at 11:20 on 2026-11-09);
#  the unit's transaction rolls back whole, and it is simply
#  run again: only rows still unattributed are patched, so a
#  retry repeats nothing.
#
#  A work unit is one market in one chunk, in ONE
#  transaction: its tokens' rows patched, handed to ROW_HOOKS
#  (WalletMarket, MarketStats, the wallet registry) and
#  folded into the markouts (markouts.fold_market) — exactly
#  once, since a re-run finds no NULL rows left in it. Only
#  chunks refresh_markouts has folded are touched: one still
#  waiting for its fold is left to a later run, so the two
#  never race over its rows. Units run most fills first (a
#  budget buys the most history) and a market's chunks
#  newest first.
############################################################


import time
from collections import Counter

from django.db import OperationalError, transaction

from polyscanner.ingest.fills import RETURNING_SQL, ROW_HOOKS, TOKENS_SQL

from .markouts import RESOLUTIONS_SQL, fold_market
from .models import MarkoutChunk

# A guard far above one token's rows in a chunk's
# unattributed batches (a week holds ~30k) and far below a
# chunk (25–47M rows): a statement that would decompress more
# fails instead of rewriting a week
MAX_DECOMPRESSED = 1_000_000

# Attempts at a unit that loses a race with a concurrent
# compression, and the pause between them in seconds
ATTEMPTS = 5
RETRY_PAUSE = 10

# The SQLSTATEs of a transaction that lost a race and can
# simply run again: serialization_failure (the row was moved
# under the patch) and deadlock_detected
RETRYABLE = {"40001", "40P01"}

# The trades chunks [since, before) overlaps, oldest first
CHUNKS_SQL = """
    SELECT range_start, range_end FROM timescaledb_information.chunks
    WHERE hypertable_name = 'trades' AND range_end > %(since)s AND range_start < %(before)s
    ORDER BY range_start
"""

# The unattributed chain fills of one chunk's part of the
# window whose token the catalog knows now (a market's own
# token or its V3 alias), per token — the bounds bound as
# literals, so only that chunk is read
WORK_SQL = f"""
    SELECT m.condition_id, t.token_id, mt.outcome_index, count(*), min(t.time), max(t.time)
    FROM trades t
    JOIN {TOKENS_SQL} mt ON mt.token_id = t.token_id
    JOIN polyscanner_market m ON m.id = mt.market_id
    WHERE t.condition_id IS NULL AND t.source = 1 AND t.time >= %(since)s AND t.time < %(before)s
    GROUP BY 1, 2, 3
"""

# One token's rows in one chunk: every value a constant (the
# client binds them as literals), the shape that moves only
# the batches holding them
PATCH_SQL = f"""
    UPDATE trades t SET condition_id = %(condition)s, nonusdc_side = %(side)s
    WHERE t.token_id = %(token)s AND t.condition_id IS NULL AND t.source = 1
      AND t.time >= %(first)s AND t.time <= %(last)s
    RETURNING {RETURNING_SQL}
"""








############################################################
# work_units
############################################################
#
# The repair's work list over [since, before): one unit per
# market and chunk — condition, chunk start and end, fills,
# and per token its side and its first and last fill there —
# ordered by the market's fills over the whole range
# (largest first), then the market's chunks newest first.
# Counted chunk by chunk (WORK_SQL once per chunk of
# CHUNKS_SQL, the window clipped to it); a unit keeps its
# chunk's whole range even where the window cuts the chunk,
# since the markout fold and its MarkoutChunk marker are
# keyed on that range.
#
# Used by:
#   - run (below)
#   - tests/test_repair.py
############################################################

def work_units(cur, since, before):
    cur.execute(CHUNKS_SQL, {"since": since, "before": before})
    units = {}
    for start, end in cur.fetchall():
        cur.execute(WORK_SQL, {"since": max(since, start), "before": min(before, end)})
        for condition, token, index, fills, first, last in cur.fetchall():
            unit = units.setdefault((condition, start), {
                "condition": condition, "start": start, "end": end, "fills": 0, "tokens": [],
            })
            unit["fills"] += fills
            unit["tokens"].append({"token": int(token), "side": "token1" if index == 0 else "token2",
                                   "first": first, "last": last})
    market_fills = Counter()
    for unit in units.values():
        market_fills[unit["condition"]] += unit["fills"]
    return sorted(units.values(),
                  key=lambda u: (-market_fills[u["condition"]], u["condition"], -u["start"].timestamp()))








############################################################
# repair_unit
############################################################
#
# One unit in one transaction: each token's rows patched
# (PATCH_SQL under the MAX_DECOMPRESSED guard), the patched
# rows handed to ROW_HOOKS, and the market's taker fills of
# the chunk folded into the markouts. Needs the session's
# mo_res (run builds it). Returns (fills patched, markout
# fills folded).
#
# Used by:
#   - run (below)
#   - tests/test_repair.py
############################################################

def repair_unit(cur, unit):
    with transaction.atomic():
        cur.execute("SET LOCAL timescaledb.max_tuples_decompressed_per_dml_transaction = %s", [MAX_DECOMPRESSED])
        rows = []
        for token in unit["tokens"]:
            cur.execute(PATCH_SQL, {"condition": unit["condition"], **token})
            rows += [list(row) for row in cur.fetchall()]
        if not rows:
            return 0, 0
        for hook in ROW_HOOKS:
            hook(cur, rows)
        folded = fold_market(cur, unit["start"], unit["end"], unit["condition"])
    return len(rows), folded








############################################################
# repair_unit_retried
############################################################
#
# repair_unit, run again — after RETRY_PAUSE seconds, up to
# ATTEMPTS times in all — when its transaction lost a race
# with a concurrent compression (a RETRYABLE SQLSTATE on the
# driver's error); `say` gets a line per retry. Any other
# error, or the last attempt's, is raised.
#
# Used by:
#   - run (below)
#   - tests/test_repair.py
############################################################

def repair_unit_retried(cur, unit, say):
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return repair_unit(cur, unit)
        except OperationalError as exc:
            if getattr(exc.__cause__, "pgcode", None) not in RETRYABLE or attempt == ATTEMPTS:
                raise
            say(f"  {unit['condition'][:14]}… {unit['start']:%Y-%m-%d}: lost a race with a compression "
                f"({exc.__cause__.pgcode}), attempt {attempt + 1} of {ATTEMPTS}")
            time.sleep(RETRY_PAUSE)








############################################################
# run
############################################################
#
# Repairs the units of [since, before) whose chunk is folded,
# in order, until `budget` seconds are spent (at least one
# unit). `say` gets the plan and a progress line every 25
# units. Returns the counts: units done and left, units
# waiting for their chunk's fold, fills patched, markout
# fills folded.
#
# Used by:
#   - repair_attribution command
#   - tests/test_repair.py
############################################################

def run(cur, since, before, budget, say=print):
    started = time.monotonic()
    units = work_units(cur, since, before)
    folded_chunks = set(MarkoutChunk.objects.values_list("range_start", flat=True))
    ready = [u for u in units if u["start"] in folded_chunks]
    result = {"units": 0, "left": len(ready), "waiting": len(units) - len(ready), "fills": 0, "markouts": 0}
    say(f"{len(units):,} market-weeks to repair ({sum(u['fills'] for u in units):,} fills), "
        f"{result['waiting']:,} waiting for their chunk's markout fold")
    if not ready:
        return result

    cur.execute("DROP TABLE IF EXISTS mo_res")
    cur.execute(RESOLUTIONS_SQL)
    cur.execute("CREATE INDEX ON mo_res (condition_id)")
    cur.execute("ANALYZE mo_res")
    for unit in ready:
        if result["units"] and time.monotonic() - started > budget:
            break
        fills, markouts = repair_unit_retried(cur, unit, say)
        result["units"] += 1
        result["left"] -= 1
        result["fills"] += fills
        result["markouts"] += markouts
        if result["units"] % 25 == 0:
            say(f"  {result['units']:,} done, {result['fills']:,} fills, {time.monotonic() - started:.0f} s")
    cur.execute("DROP TABLE mo_res")
    return result
