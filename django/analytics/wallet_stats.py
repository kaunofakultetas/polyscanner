############################################################
#  [*] Wallet stats — the nightly per-wallet rebuild
#
#  rebuild_wallet_stats() recomputes analytics_walletstats
#  from WalletMarket joined to resolutions and categories:
#  one pass over the ~330M ledger rows grouped by wallet,
#  built beside the live table in a schema of its own
#  (BUILD_SCHEMA) and swapped in within one short
#  transaction, so readers never see a half table.
#
#  The rows are written and rewritten (the INSERT, then the
#  full-table UPDATEs of STEP 2) in an UNLOGGED scratch
#  table with no index — no WAL and no index entries for
#  the row versions the UPDATEs replace; the table that goes
#  live is a compact copy, with its primary key and every
#  index the model defines built last, under the names
#  Django's migrations gave them (a later RemoveIndex /
#  RenameIndex must find them). It is built under the live
#  table's own name: index names are unique per schema, so
#  both tables carry the same ones until the swap.
#
#  The swap needs the live table's exclusive lock: it waits
#  for the readers of the moment, and every new reader
#  queues behind it while it does. So an attempt gives up
#  after SWAP_LOCK_TIMEOUT_MS (the most it holds readers
#  up) and retries with backoff for up to SWAP_PATIENCE —
#  then the job fails loudly and the old table stays live.
#
#  Refuses to run while aggregates_ready is off (a
#  half-loaded WalletMarket must never be published).
############################################################


import time

from django.db import OperationalError, connection, transaction

from .markouts import apply_informed
from .models import AnalyticsState, WalletStats
from .scores import apply_scores
from .skill import apply_skill

# The build's schema — the scratch table and the new table,
# which carries the live table's name until the swap moves
# it over; dropped once the swap is done
BUILD_SCHEMA = "walletstats_build"
SCRATCH = f"{BUILD_SCHEMA}.scratch"

# The swap: how long one attempt waits for the live table's
# readers (milliseconds), the pause between attempts —
# doubling from 1 s up to SWAP_PAUSE_MAX — and how long to
# keep trying before the rebuild fails (seconds)
SWAP_LOCK_TIMEOUT_MS = 2000
SWAP_PAUSE_MAX = 60
SWAP_PATIENCE = 30 * 60

# SQLSTATE of a lock wait cut short by lock_timeout
LOCK_NOT_AVAILABLE = "55P03"

# The most temp file space the rebuild's session may hold:
# the disk also holds the database, and a spill that fills
# it leaves Postgres no room for WAL. Past it the statement
# fails and the old table stays live.
TEMP_FILE_LIMIT = "60GB"

# The resolved-market join: winning_index 0 → token1 paid 1,
# 1 → token2 paid 1 (win1 = 0); split payouts are excluded
_WIN1 = "CASE r.winning_index WHEN 0 THEN 1.0 WHEN 1 THEN 0.0 END"
_PNL = f"(w.cash + w.tok1 * {_WIN1})"

# research/signals' skill score, per domain (crypto up/down
# apart from the rest): Σ min(pnl, vol) / (Σ vol + V0) over
# resolved markets — the cap keeps one lottery ticket from
# making a wallet skilled, V0 shrinks thin records to 0 —
# and NULL under SKILL_MIN_MARKETS of them. Parameters as
# chosen on the study's training period. Kept in details
# (signals_skill / signals_skill_ud) for reference only:
# research/skill found its top wallets earn about half what
# the t-score's do out of sample, so skill_score is now that
# t-score (analytics/skill.py).
SKILL_V0 = 100_000
SKILL_MIN_MARKETS = 10
_MAIN = "r.market_id IS NOT NULL AND s.category IS DISTINCT FROM 'crypto_updown'"
_UD = "r.market_id IS NOT NULL AND s.category = 'crypto_updown'"


def _skill(domain):
    return (f"CASE WHEN count(*) FILTER (WHERE {domain}) >= {SKILL_MIN_MARKETS} THEN"
            f" sum(least({_PNL}, w.usd_vol)) FILTER (WHERE {domain})"
            f" / (sum(w.usd_vol) FILTER (WHERE {domain}) + {SKILL_V0}) END")


# research/traders' archetype inputs that this one pass over
# the ledger yields, kept in details for the rules in
# analytics/scores.py (the neg-risk set trades need a pass
# of their own there). A market not categorized yet (NULL)
# counts as 'other'; q_held is the entry VWAP of the net
# position held.
CATEGORIES = ("sports", "politics", "crypto_other", "economics", "weather", "culture", "other", "crypto_updown")
_CATEGORY = "coalesce(s.category, 'other')"
_Q_HELD = ("CASE WHEN w.tok1 >= 0 THEN w.ptok_long1 / nullif(w.tok_long1, 0)"
           " ELSE 1 - w.ptok_short1 / nullif(w.tok_short1, 0) END")
_SPAN_DAYS = "extract(epoch FROM max(w.last_at) - min(w.first_at)) / 86400"


# top_category: the category most of the wallet's markets
# are in (s.category as stored; the markets not categorized
# yet count as one more group, which names no category) —
# what mode() over s.category gave, as one count FILTER per
# category: an ordered-set aggregate keeps the GROUP BY from
# hashing, so mode() sorted all ~330M joined ledger rows
# (~75 GB of temp files). Ties go to the alphabetically
# first category, as mode()'s did, the uncategorized group
# first of all; NULL when that group wins.
def _top_category():
    counts = ", ".join(["count(*) FILTER (WHERE s.category IS NULL)"]
                       + [f"count(*) FILTER (WHERE s.category = '{c}')" for c in sorted(CATEGORIES)])
    labels = ", ".join(["NULL"] + [f"'{c}'" for c in sorted(CATEGORIES)])
    return f"(ARRAY[{labels}]::text[])[array_position(ARRAY[{counts}], greatest({counts}))]"


def _archetype_inputs():
    volumes = ", ".join(f"coalesce(sum(w.usd_vol) FILTER (WHERE {_CATEGORY} = '{c}'), 0)" for c in CATEGORIES)
    names = ", ".join(f"'{c}'" for c in CATEGORIES)
    return {
        "two_sided_share": "avg((w.tok_long1 > 0 AND w.tok_short1 > 0)::int)",
        "round_trip_ratio": "sum(least(w.tok_long1, w.tok_short1)) / nullif(sum(greatest(w.tok_long1, w.tok_short1)), 0)",
        "span_days": _SPAN_DAYS,
        "fills_per_span_day": f"sum(w.n_trades) / greatest({_SPAN_DAYS}, 1)",
        "mean_fill": "sum(w.usd_vol) / nullif(sum(w.n_trades), 0)",
        "top_cat_share_vol": f"greatest({volumes}) / nullif(sum(w.usd_vol), 0)",
        "top_category_vol": f"(ARRAY[{names}])[array_position(ARRAY[{volumes}], greatest({volumes}))]",
        "max_longshot_win": (f"coalesce(max({_PNL}) FILTER (WHERE r.market_id IS NOT NULL AND {_CATEGORY} <> 'crypto_updown'"
                             f" AND {_Q_HELD} < 0.2 AND {_PNL} > 0), 0)"),
    }


def _details():
    fields = {
        "n_resolved_main": f"count(*) FILTER (WHERE {_MAIN})",
        "n_resolved_ud": f"count(*) FILTER (WHERE {_UD})",
        "signals_skill": _skill(_MAIN),
        "signals_skill_ud": _skill(_UD),
        "two_share": "2 * sum(least(w.usd_long1, w.usd_short1)) / nullif(sum(w.usd_vol), 0)",
        **_archetype_inputs(),
    }
    return "jsonb_build_object(" + ", ".join(f"'{k}', {v}" for k, v in fields.items()) + ")"








############################################################
# rebuild_wallet_stats
############################################################
#
# One pass over analytics_walletmarket (~350M rows) grouped
# by wallet id, each row joined to its market's resolution
# and stats by the market id. Results use resolved markets
# only; activity uses everything. The skill scores come out of the same
# pass; their tiers (and later research labels) are set by
# analytics.scores.apply_scores before the swap. Everything
# runs on autocommit, statement by statement: the live table
# is only read by the LIKEs of STEPs 1 and 3, and locked by
# the swap.
#
# Used by:
#   - the rebuild_wallet_stats management command — cron
#     job "rebuild_wallet_stats" (nightly) and manual runs
############################################################

def rebuild_wallet_stats():
    # While aggregates_ready is off, WalletMarket is empty or
    # half loaded — never publish stats built on it
    if not AnalyticsState.objects.filter(name="aggregates_ready", enabled=True).exists():
        return "aggregates not ready yet — skipped"

    started = time.monotonic()
    live = WalletStats._meta.db_table
    new = f"{BUILD_SCHEMA}.{live}"
    with connection.cursor() as cur:


        # STEP 1: the scratch table beside the live one — its
        # columns, defaults and NOT NULLs, unlogged, no index
        # ===================================================
        # 4 GB: the GROUP BY hashes its ~3.2M wallets (~3 GB)
        # in memory. And no parallel workers: a parallel hash
        # lives in /dev/shm (2 GB in the postgres container),
        # which that hash overflows ("could not resize shared
        # memory segment")
        cur.execute("SET work_mem = '4GB'")
        cur.execute("SET max_parallel_workers_per_gather = 0")
        cur.execute(f"SET temp_file_limit = '{TEMP_FILE_LIMIT}'")
        cur.execute(f"DROP SCHEMA IF EXISTS {BUILD_SCHEMA} CASCADE")
        cur.execute(f"CREATE SCHEMA {BUILD_SCHEMA}")
        cur.execute(f"CREATE UNLOGGED TABLE {SCRATCH} (LIKE {live} INCLUDING ALL EXCLUDING INDEXES)")
        cur.execute(f"""
            INSERT INTO {SCRATCH}
                (wallet_id, n_markets, n_resolved, n_trades, usd_vol, maker_share, pnl_resolved, usd_buy_resolved,
                 roi, win_rate, top_category, updown_share, first_at, last_at, archetype,
                 skill_score, skill_tier, skill_score_ud, skill_tier_ud, details, updated_at)
            SELECT
                w.wallet_id,
                count(*),
                count(r.market_id),
                sum(w.n_trades),
                sum(w.usd_vol),
                coalesce(sum(w.usd_maker) / nullif(sum(w.usd_vol), 0), 0),
                coalesce(sum(w.cash + w.tok1 * {_WIN1}) FILTER (WHERE r.market_id IS NOT NULL), 0),
                coalesce(sum(w.usd_buy) FILTER (WHERE r.market_id IS NOT NULL), 0),
                sum(w.cash + w.tok1 * {_WIN1}) FILTER (WHERE r.market_id IS NOT NULL)
                    / nullif(sum(w.usd_buy) FILTER (WHERE r.market_id IS NOT NULL), 0),
                (count(*) FILTER (WHERE r.market_id IS NOT NULL AND w.cash + w.tok1 * {_WIN1} > 0))::float
                    / nullif(count(r.market_id), 0),
                {_top_category()},
                coalesce(sum(w.usd_vol) FILTER (WHERE s.category = 'crypto_updown') / nullif(sum(w.usd_vol), 0), 0),
                min(w.first_at),
                max(w.last_at),
                '',
                NULL,
                NULL,
                NULL,
                NULL,
                {_details()},
                now()
            FROM analytics_walletmarket w
            LEFT JOIN polyscanner_marketresolution r ON r.market_id = w.market_id AND r.winning_index IS NOT NULL
            LEFT JOIN analytics_marketstats s ON s.market_id = w.market_id
            GROUP BY w.wallet_id
        """)
        rows = cur.rowcount


        # STEP 2: the skill t-score (analytics/skill.py), the
        # markout informedness (analytics/markouts.py), then
        # the research-backed labels (analytics/scores.py)
        # ===================================================
        apply_skill(cur, SCRATCH)
        apply_informed(cur, SCRATCH)
        apply_scores(cur, SCRATCH)


        # STEP 3: the new table — a compact, logged copy of the
        # final rows, then its primary key and the model's
        # indexes (their canonical names are free in this
        # schema), then planner statistics
        # =====================================================
        cur.execute(f"CREATE TABLE {new} (LIKE {live} INCLUDING ALL EXCLUDING INDEXES)")
        cur.execute(f"INSERT INTO {new} SELECT * FROM {SCRATCH}")
        cur.execute(f"DROP TABLE {SCRATCH}")
        cur.execute(f"ALTER TABLE {new} ADD PRIMARY KEY (wallet_id)")
        create_indexes(cur)
        cur.execute(f"ANALYZE {new}")


        # STEP 4: swap it in
        # ==================
        attempts = swap_in(cur, live, new)
        cur.execute(f"DROP SCHEMA {BUILD_SCHEMA}")

    swap = f", swapped in at attempt {attempts}" if attempts > 1 else ""
    return f"{rows:,} wallets in {(time.monotonic() - started) / 60:.0f} min{swap}"








############################################################
# create_indexes
############################################################
#
# Builds every index WalletStats defines (db_index fields
# with their _like twins, Meta.indexes) on the new table in
# BUILD_SCHEMA, from the very statements Django's migrations
# run — the schema editor's _model_indexes_sql, names and
# all; the primary key is added apart (its name comes from
# the table's). Those statements name the bare table, so
# they run with BUILD_SCHEMA as the search path, restored
# before the transaction ends (inside an outer one, a SET
# LOCAL would outlive it). test_wallet_stats pins the result
# against a freshly migrated table.
#
# Used by:
#   - rebuild_wallet_stats — STEP 3
############################################################

def create_indexes(cur):
    statements = connection.schema_editor(collect_sql=True)._model_indexes_sql(WalletStats)
    with transaction.atomic():
        cur.execute("SELECT current_setting('search_path')")
        search_path = cur.fetchone()[0]
        cur.execute("SELECT set_config('search_path', %s, true)", [BUILD_SCHEMA])
        for statement in statements:
            cur.execute(str(statement))
        cur.execute("SELECT set_config('search_path', %s, true)", [search_path])








############################################################
# swap_in
############################################################
#
# Replaces the live table by `new` in one short
# transaction: DROP the live one (its indexes go with it),
# move the new one into the live table's schema, indexes
# and constraints included. An attempt waits at most
# SWAP_LOCK_TIMEOUT_MS for the live table's readers — they
# are short (the API's under statement timeouts, the hourly
# refresh_signals reads it for seconds) — and a missed lock
# pauses 1, 2, 4 … SWAP_PAUSE_MAX seconds before the next,
# for SWAP_PATIENCE in all. Then the new table is dropped
# and the rebuild fails, the old table still live. The lock
# timeout is restored like create_indexes' search path.
# Returns the attempts it took.
#
# Used by:
#   - rebuild_wallet_stats — STEP 4
############################################################

def swap_in(cur, live, new):
    cur.execute("SELECT current_schema()")
    schema = cur.fetchone()[0]
    deadline = time.monotonic() + SWAP_PATIENCE
    pause = 1
    attempts = 0
    while True:
        attempts += 1
        try:
            with transaction.atomic():
                cur.execute("SELECT current_setting('lock_timeout')")
                lock_timeout = cur.fetchone()[0]
                cur.execute("SELECT set_config('lock_timeout', %s, true)", [f"{SWAP_LOCK_TIMEOUT_MS}ms"])
                cur.execute(f"DROP TABLE {live}")
                cur.execute(f"ALTER TABLE {new} SET SCHEMA {schema}")
                cur.execute("SELECT set_config('lock_timeout', %s, true)", [lock_timeout])
            return attempts
        except OperationalError as error:
            if getattr(error.__cause__, "pgcode", None) != LOCK_NOT_AVAILABLE:
                raise
            if time.monotonic() + pause > deadline:
                cur.execute(f"DROP SCHEMA {BUILD_SCHEMA} CASCADE")
                raise RuntimeError(
                    f"wallet stats not swapped in: {live} stayed locked by its readers through {attempts}"
                    f" attempts over {SWAP_PATIENCE // 60} min — the old table is still live") from error
        time.sleep(pause)
        pause = min(pause * 2, SWAP_PAUSE_MAX)
