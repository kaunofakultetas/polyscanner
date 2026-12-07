############################################################
#  [*] Markouts — research/traders' informedness score
#
#  How far the price moves in a wallet's favour in the hour
#  after its taker fills (research/traders FINDINGS §3,
#  production spec B). Scored on all prior history, the top
#  decile of this t-score earned +154 bp [91, 223] on its
#  later taker flow outside crypto up/down, out of sample and
#  gross of fees — informed flow, not luck. Inside up/down
#  its top decile persists as well (+140 to +168 bp), about
#  the size of the taker fees there.
#
#    refresh(cur, budget) — folds the trades chunks (weeks)
#        whose rows are final, oldest first, until the budget
#        is spent. Per chunk, in ONE transaction with its
#        MarkoutChunk marker:
#          fold     — every taker fill's +1h markout long1 ·
#                     (P_1h − p1), P_1h the VWAP of the
#                     market's last maker-fill minute bar in
#                     [minute(t), minute(t) + 60 min] — its
#                     payout when the market resolved and its
#                     last trade came first — summed per
#                     wallet × market into WalletMarkout
#          collapse — markets resolved and quiet for a day
#                     behind the folds can take no more fills:
#                     their rows fold into the wallet's
#                     WalletInformed moments and are deleted
#                     (the per-market table stays a few GB
#                     instead of ~180M rows)
#    apply_informed(cur, table) — in the nightly rebuild:
#        informed_score(_ud) = the t-statistic across the
#        wallet's markets of its per-market mean markout, ≥ 20
#        fills over ≥ 5 markets, plus percentile and tier —
#        only once every final chunk is folded (a half-folded
#        history would score 2023's wallets alone)
#    fold_market(cur, start, end, condition) — one market's
#        fills of a folded chunk, attributed after its fold
#        (analytics/repair.py), folded in without a collapse
#
#  A chunk is final once the fills backfill has passed it by
#  a day and it is older than the 7-day attribution window
#  (late-attributed fills must be in first): each is folded
#  exactly once, never recomputed, so the score covers the
#  wallet's whole history — the design the study validated
#  (the spec's trailing year would need an unfold the
#  collapse cannot give back). A fill arriving in a market
#  after its collapse (a trade after the resolution) opens a
#  second observation of that market — measured: 336 of
#  593k resolved markets ever traded more than an hour after
#  their resolution.
############################################################


import time
from datetime import datetime, timedelta, timezone

from django.db import transaction

from polyscanner.ingest.rpc import PolygonRpc
from polyscanner.ingest.segments import fills_backfill_frontier

from .models import MarkoutChunk

# How long after a chunk's end its rows can still change: the
# backfill frontier margin and the attribution window
FRONTIER_MARGIN = timedelta(days=1)
SETTLED = timedelta(days=8)

# How long a resolved market must be quiet behind the folds
# before its rows collapse
CLOSE_MARGIN = timedelta(days=1)

# Eligibility of a score, and the informed tier: the top
# decile of the night's scored wallets (the study's signal)
MIN_FILLS = 20
MIN_MARKETS = 5
INFORMED_PCT = 0.9

# Binary resolutions by condition id, built once per refresh
RESOLUTIONS_SQL = """
    CREATE TEMP TABLE mo_res AS
    SELECT m.condition_id, max(CASE r.winning_index WHEN 0 THEN 1.0 ELSE 0.0 END) AS win1
    FROM polyscanner_marketresolution r
    JOIN polyscanner_market m ON m.id = r.market_id
    WHERE r.winning_index IN (0, 1)
    GROUP BY 1
"""

# Per chunk: the maker-fill minute bars of [start, end + 61
# min), and per bar minute m its forward price — the vwap of
# the last bar in [m, m + 60 min]
BARS_SQL = """
    CREATE TEMP TABLE mo_bars AS
    SELECT condition_id, date_trunc('minute', time) AS m,
           sum(CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END * token_amount)
               / nullif(sum(token_amount), 0) AS vwap
    FROM trades
    WHERE role = 'maker' AND condition_id IS NOT NULL AND time >= %(start)s AND time < %(bars_end)s
    GROUP BY 1, 2
"""

FORWARD_SQL = """
    CREATE TEMP TABLE mo_fwd AS
    SELECT condition_id, m, last_value(vwap) OVER (
               PARTITION BY condition_id ORDER BY m RANGE BETWEEN CURRENT ROW AND INTERVAL '60 minutes' FOLLOWING) AS fwd
    FROM mo_bars
"""

# Every taker fill's markout, summed per wallet × market: its
# minute's forward price (a hash join — nearly every taker
# fill has its own maker legs in its minute; the rare one
# without probes the bars instead); fills with neither a
# bar nor a payout are not counted. Keyed by the ids the
# ledger is: the market's, and the wallet's as the fill
# stores it
SUMS_SQL = """
    CREATE TEMP TABLE mo_sums AS
    SELECT market_id, wallet_id, count(mo) AS n, sum(mo) AS mo_sum
    FROM (
        SELECT f.market_id, f.wallet_id,
               f.long1 * (coalesce(CASE WHEN f.last_at < f.time + interval '1 hour' THEN f.win1 END,
                                   fw.fwd, b.vwap) - f.p1) AS mo
        FROM (
            SELECT t.condition_id, mk.id AS market_id, t.wallet_id, t.time, date_trunc('minute', t.time) AS m0,
                   s.last_at, res.win1,
                   CASE WHEN t.nonusdc_side = 'token1' THEN t.price ELSE 1 - t.price END AS p1,
                   CASE WHEN (t.direction = 'BUY') = (t.nonusdc_side = 'token1') THEN 1 ELSE -1 END AS long1
            FROM trades t
            JOIN polyscanner_market mk ON mk.condition_id = t.condition_id
            JOIN analytics_marketstats s ON s.market_id = mk.id
            LEFT JOIN mo_res res ON res.condition_id = t.condition_id
            WHERE t.role = 'taker' AND t.time >= %(start)s AND t.time < %(end)s
        ) f
        LEFT JOIN mo_fwd fw ON fw.condition_id = f.condition_id AND fw.m = f.m0
        LEFT JOIN LATERAL (
            SELECT b.vwap FROM mo_bars b
            WHERE fw.m IS NULL AND b.condition_id = f.condition_id AND b.m > f.m0 AND b.m <= f.m0 + interval '60 minutes'
            ORDER BY b.m DESC LIMIT 1
        ) b ON true
    ) fills
    GROUP BY 1, 2
"""

# fold_market's cut of the two: one market's bars and taker
# fills (the anchors are asserted by tests/test_markouts.py)
BARS_MARKET_SQL = BARS_SQL.replace("AND condition_id IS NOT NULL", "AND condition_id = %(condition)s")
SUMS_MARKET_SQL = SUMS_SQL.replace("WHERE t.role = 'taker'", "WHERE t.condition_id = %(condition)s AND t.role = 'taker'")

# Into the ledger, by the ids the sums carry
UPSERT_SQL = """
    INSERT INTO analytics_walletmarkout AS w (market_id, wallet_id, n, mo_sum)
    SELECT s.market_id, s.wallet_id, s.n, s.mo_sum
    FROM mo_sums s
    WHERE s.n > 0
    ON CONFLICT (market_id, wallet_id) DO UPDATE SET n = w.n + EXCLUDED.n, mo_sum = w.mo_sum + EXCLUDED.mo_sum
"""

# Markets resolved, with their last trade and resolution
# before %(closed_before)s: their rows → the moments. A
# market not categorized yet (category NULL) is outside up/down
COLLAPSE_SQL = """
    WITH closed AS (
        DELETE FROM analytics_walletmarkout w
        USING analytics_marketstats s, polyscanner_marketresolution r
        WHERE s.market_id = w.market_id AND r.market_id = w.market_id
          AND greatest(r.resolved_at, s.last_at) < %(closed_before)s
        RETURNING w.wallet_id, coalesce(s.category = 'crypto_updown', false) AS updown, w.n, w.mo_sum / w.n AS x
    )
    INSERT INTO analytics_walletinformed AS a (wallet_id, updown, markets, fills, sx, sxx)
    SELECT wallet_id, updown, count(*), sum(n), sum(x), sum(x * x) FROM closed GROUP BY 1, 2
    ON CONFLICT (wallet_id, updown) DO UPDATE SET
        markets = a.markets + EXCLUDED.markets, fills = a.fills + EXCLUDED.fills,
        sx = a.sx + EXCLUDED.sx, sxx = a.sxx + EXCLUDED.sxx
"""

# Per wallet and universe: the closed markets' moments plus
# the open markets' means → the t-statistic
SCORES_SQL = f"""
    CREATE TEMP TABLE informed_scores AS
    SELECT wallet_id,
           max(score) FILTER (WHERE NOT updown) AS score, max(k) FILTER (WHERE NOT updown) AS markets,
           max(fills) FILTER (WHERE NOT updown) AS fills,
           max(score) FILTER (WHERE updown) AS score_ud, max(k) FILTER (WHERE updown) AS markets_ud,
           max(fills) FILTER (WHERE updown) AS fills_ud
    FROM (
        SELECT wallet_id, updown, k, fills,
               CASE WHEN k >= {MIN_MARKETS} AND fills >= {MIN_FILLS} AND var > 0 THEN (sx / k) / sqrt(var / k) END AS score
        FROM (
            SELECT wallet_id, updown, sum(markets) AS k, sum(fills) AS fills, sum(sx) AS sx,
                   (sum(sxx) - sum(sx) ^ 2 / sum(markets)) / nullif(sum(markets) - 1, 0) AS var
            FROM (
                SELECT wallet_id, updown, markets, fills, sx, sxx FROM analytics_walletinformed
                UNION ALL
                SELECT w.wallet_id, coalesce(s.category = 'crypto_updown', false), 1, w.n, w.mo_sum / w.n,
                       (w.mo_sum / w.n) ^ 2
                FROM analytics_walletmarkout w
                JOIN analytics_marketstats s ON s.market_id = w.market_id
            ) moments
            GROUP BY 1, 2
        ) wallet
    ) scored
    GROUP BY 1
"""








############################################################
# fold_chunk
############################################################
#
# Folds one chunk and collapses the markets closed behind it,
# in one transaction with its marker; needs the session's
# mo_res temp table (refresh builds it). Returns the fills
# counted.
#
# Used by:
#   - refresh (below), tests
############################################################

def fold_chunk(cur, start, end):
    for table in ("mo_bars", "mo_fwd", "mo_sums"):
        cur.execute(f"DROP TABLE IF EXISTS {table}")
    params = {"start": start, "end": end, "bars_end": end + timedelta(minutes=61)}
    cur.execute(BARS_SQL, params)
    cur.execute("CREATE INDEX ON mo_bars (condition_id, m)")
    cur.execute("ANALYZE mo_bars")
    cur.execute(FORWARD_SQL)
    cur.execute("ANALYZE mo_fwd")
    cur.execute(SUMS_SQL, params)
    cur.execute("SELECT coalesce(sum(n), 0)::bigint FROM mo_sums")
    fills = cur.fetchone()[0]

    with transaction.atomic():
        cur.execute(UPSERT_SQL)
        cur.execute(COLLAPSE_SQL, {"closed_before": end - CLOSE_MARGIN})
        MarkoutChunk.objects.create(range_start=start, range_end=end, fills=fills)
    for table in ("mo_bars", "mo_fwd", "mo_sums"):
        cur.execute(f"DROP TABLE {table}")
    return fills








############################################################
# fold_market
############################################################
#
# Folds ONE market's taker fills of a chunk fold_chunk has
# folded already — fills attributed after that fold (the
# repair) — into WalletMarkout, inside the caller's
# transaction: fold_chunk's bars, forward prices and sums
# cut down to the market, but no collapse and no marker
# (the chunk keeps its own; a later fold_chunk collapses the
# market once it is closed). Exactly once is the caller's:
# a market's fills of a chunk must be folded here at most
# once — the repair folds in the transaction that patches
# them. Needs mo_res, like fold_chunk. Returns the fills
# counted.
#
# Used by:
#   - analytics/repair.py — repair_attribution
#   - tests/test_repair.py
############################################################

def fold_market(cur, start, end, condition):
    for table in ("mo_bars", "mo_fwd", "mo_sums"):
        cur.execute(f"DROP TABLE IF EXISTS {table}")
    params = {"start": start, "end": end, "bars_end": end + timedelta(minutes=61), "condition": condition}
    cur.execute(BARS_MARKET_SQL, params)
    cur.execute(FORWARD_SQL)
    cur.execute(SUMS_MARKET_SQL, params)
    cur.execute("SELECT coalesce(sum(n), 0)::bigint FROM mo_sums")
    fills = cur.fetchone()[0]
    cur.execute(UPSERT_SQL)
    for table in ("mo_bars", "mo_fwd", "mo_sums"):
        cur.execute(f"DROP TABLE {table}")
    return fills








############################################################
# final_before
############################################################
#
# The time before which trades rows no longer change: the
# fills backfill frontier's time less FRONTIER_MARGIN (no
# frontier once the backfill is done), and never later than
# now − SETTLED.
#
# Used by:
#   - refresh (below)
############################################################

def final_before(now):
    settled = now - SETTLED
    lowest = fills_backfill_frontier()
    if lowest is None:
        return settled
    frontier = datetime.fromtimestamp(PolygonRpc().block_timestamps([lowest])[lowest], timezone.utc)
    return min(frontier - FRONTIER_MARGIN, settled)








############################################################
# refresh
############################################################
#
# Folds the final chunks not folded yet, oldest first — so
# the folded chunks are always a prefix of the tape and a
# collapse never misses a fill — until `budget` seconds are
# spent (always at least one). Returns (chunks, fills).
#
# Used by:
#   - the refresh_markouts command — cron job "refresh_markouts"
############################################################

def refresh(cur, budget, now=None):
    now = now or datetime.now(timezone.utc)
    started = time.monotonic()
    pending = pending_chunks(cur, now)
    if not pending:
        return 0, 0

    # The fold's aggregates are wide: keep them in memory
    cur.execute("SET work_mem = '1GB'")
    cur.execute("DROP TABLE IF EXISTS mo_res")
    cur.execute(RESOLUTIONS_SQL)
    cur.execute("CREATE INDEX ON mo_res (condition_id)")
    cur.execute("ANALYZE mo_res")
    folded, fills = 0, 0
    for start, end in pending:
        if folded and time.monotonic() - started > budget:
            break
        fills += fold_chunk(cur, start, end)
        folded += 1
    cur.execute("DROP TABLE mo_res")
    return folded, fills








############################################################
# pending_chunks
############################################################
#
# The final trades chunks not folded yet, oldest first, as
# (range_start, range_end).
#
# Used by:
#   - refresh, apply_informed (below)
############################################################

def pending_chunks(cur, now):
    cur.execute("""
        SELECT range_start, range_end FROM timescaledb_information.chunks
        WHERE hypertable_name = 'trades' AND range_end <= %s
          AND range_start NOT IN (SELECT range_start FROM analytics_markoutchunk)
        ORDER BY range_start
    """, [final_before(now)])
    return cur.fetchall()








############################################################
# apply_informed
############################################################
#
# informed_score / informed_score_ud of every eligible
# wallet of `table` (the rebuild's side table) with the
# counts behind them in details (informed_markets / _fills,
# *_ud), then each score's percentile and tier among the
# night's scored wallets (details informed_pct /
# informed_tier = 'informed' for the top decile; *_ud).
# Leaves them NULL while final chunks wait to be folded;
# returns whether it scored.
#
# Used by:
#   - analytics/wallet_stats.rebuild_wallet_stats — STEP 2
############################################################

def apply_informed(cur, table, now=None):
    if pending_chunks(cur, now or datetime.now(timezone.utc)):
        return False
    cur.execute("DROP TABLE IF EXISTS informed_scores")
    cur.execute(SCORES_SQL)
    cur.execute("CREATE INDEX ON informed_scores (wallet_id)")
    cur.execute("ANALYZE informed_scores")
    cur.execute(f"""
        UPDATE {table} t SET
            informed_score = i.score, informed_score_ud = i.score_ud,
            details = t.details || jsonb_strip_nulls(jsonb_build_object(
                'informed_markets', i.markets, 'informed_fills', i.fills,
                'informed_markets_ud', i.markets_ud, 'informed_fills_ud', i.fills_ud))
        FROM informed_scores i
        WHERE i.wallet_id = t.wallet_id
    """)
    cur.execute("DROP TABLE informed_scores")

    for score, suffix in (("informed_score", ""), ("informed_score_ud", "_ud")):
        cur.execute(f"""
            UPDATE {table} t SET
                details = t.details || jsonb_build_object(
                    'informed_pct{suffix}', round(x.pr::numeric, 4),
                    'informed_tier{suffix}', CASE WHEN x.pr >= {INFORMED_PCT} THEN 'informed' ELSE '' END)
            FROM (SELECT wallet_id, percent_rank() OVER (ORDER BY {score}) AS pr
                  FROM {table} WHERE {score} IS NOT NULL) x
            WHERE x.wallet_id = t.wallet_id
        """)
    return True
