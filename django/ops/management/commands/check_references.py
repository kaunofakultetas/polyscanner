############################################################
#  [*] check_references — the orphans of the logical joins
#
#    manage.py check_references [--stale-hours 24]
#
#  The links the database holds no foreign key for (the
#  "Logical joins" of _DOCS/database.dbml: trades → market,
#  token and wallet, wallet stats → wallet, hourly candles →
#  market) are counted here instead, every night:
#
#    unknown tokens  — chain fills of the last 7 days on a
#                      token the catalog still lacks after
#                      --stale-hours: CTF positions
#                      (list_traded_markets should have
#                      proven them by then) and the positions
#                      of the 2026 generation's binary
#                      markets and groups of questions (V3
#                      discovery should hold them)
#    late fills      — unattributed fills of the last 30
#                      days, older than an hour, on a token
#                      the catalog knows (attribute_pending
#                      and repair_attribution are behind)
#    trades          — the last day's attributed fills whose
#                      market, token or wallet row (the
#                      signer's, the counterparty's) is
#                      missing
#    wallet stats    — rows whose wallet is missing
#    candles         — the last 3 days' hourly candles whose
#                      market is missing
#    moved markets   — CTF conditions moved to V3 whose two
#                      V3 tokens are not on their market
#
#  A fill's token is known by a market's own token row or by
#  its V3 alias (fills.TOKENS_SQL). One count is printed and
#  never fails the run: the fills on V3's parlays, which are
#  kept with their legs (V3Condition) and have no market yet.
#
#  Prints every count; any non-zero one fails the run (the
#  job ledger shows it failed, the output says which link).
#  Bounds are literals so the planner leaves older chunks
#  out; the whole run reads ~5 weeks of trades' unattributed
#  rows and one day of attributed ones (~2 min).
############################################################


from datetime import datetime, timedelta, timezone

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from polyscanner.ingest.fills import TOKENS_SQL
from polyscanner.ingest.v3_ids import PARLAY_TOKEN_SQL

_PARLAY = PARLAY_TOKEN_SQL.format(column="t.token_id")

# Chain fills of [%(week)s, %(stale)s) on tokens the catalog
# lacks: (tokens, fills) of the ones it should know, then of
# the V3 parlays' positions
UNKNOWN_TOKENS_SQL = f"""
    SELECT count(DISTINCT t.token_id) FILTER (WHERE NOT {_PARLAY}), count(*) FILTER (WHERE NOT {_PARLAY}),
           count(DISTINCT t.token_id) FILTER (WHERE {_PARLAY}), count(*) FILTER (WHERE {_PARLAY})
    FROM trades t
    WHERE t.condition_id IS NULL AND t.source = 1 AND t.time >= %(week)s AND t.time < %(stale)s
      AND NOT EXISTS (SELECT 1 FROM {TOKENS_SQL} mt WHERE mt.token_id = t.token_id)
"""

# Unattributed chain fills of [%(month)s, %(hour)s) whose
# token the catalog knows: (tokens, fills)
LATE_FILLS_SQL = f"""
    SELECT count(DISTINCT t.token_id), count(*)
    FROM trades t
    JOIN {TOKENS_SQL} mt ON mt.token_id = t.token_id
    WHERE t.condition_id IS NULL AND t.source = 1 AND t.time >= %(month)s AND t.time < %(hour)s
"""

# The last day's attributed fills against the catalog and
# the wallet registry, by distinct key: (markets, tokens,
# wallets) missing — a fill's wallets are its signer and
# its counterparty
TRADES_SQL = f"""
    WITH day AS MATERIALIZED (
        SELECT condition_id, token_id, wallet_id, counterparty_id FROM trades
        WHERE condition_id IS NOT NULL AND time >= %(day)s AND time < %(hour)s
    )
    SELECT
        (SELECT count(*) FROM (SELECT DISTINCT condition_id FROM day) d
         WHERE NOT EXISTS (SELECT 1 FROM polyscanner_market m WHERE m.condition_id = d.condition_id)),
        (SELECT count(*) FROM (SELECT DISTINCT token_id FROM day WHERE token_id IS NOT NULL) d
         WHERE NOT EXISTS (SELECT 1 FROM {TOKENS_SQL} t WHERE t.token_id = d.token_id)),
        (SELECT count(*) FROM (SELECT wallet_id FROM day UNION
                               SELECT counterparty_id FROM day WHERE counterparty_id IS NOT NULL) d
         WHERE NOT EXISTS (SELECT 1 FROM polyscanner_wallet w WHERE w.id = d.wallet_id))
"""

WALLET_STATS_SQL = """
    SELECT count(*) FROM analytics_walletstats s
    WHERE NOT EXISTS (SELECT 1 FROM polyscanner_wallet w WHERE w.id = s.wallet_id)
"""

CANDLES_SQL = """
    SELECT count(DISTINCT c.condition_id) FROM market_candles_1h c
    WHERE c.bucket >= %(days3)s
      AND NOT EXISTS (SELECT 1 FROM polyscanner_market m WHERE m.condition_id = c.condition_id)
"""

# The CTF conditions moved to V3 whose market holds no V3
# token of theirs — the market was missing from the catalog
# when the move was read
MOVED_SQL = """
    SELECT count(*) FROM polyscanner_v3condition c
    WHERE c.ctf_condition_id IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM polyscanner_tokenalias a
                      JOIN polyscanner_market m ON m.id = a.market_id
                      WHERE m.condition_id = c.ctf_condition_id)
"""








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Count the orphans of the links the database holds no foreign key for"


    def add_arguments(self, parser):
        parser.add_argument("--stale-hours", type=int, default=24)


    def handle(self, *args, **opts):
        now = datetime.now(timezone.utc)
        bounds = {
            "hour": now - timedelta(hours=1), "day": now - timedelta(days=1), "days3": now - timedelta(days=3),
            "week": now - timedelta(days=7), "month": now - timedelta(days=30),
            "stale": now - timedelta(hours=opts["stale_hours"]),
        }
        counts = {}
        with connection.cursor() as cur:
            cur.execute(UNKNOWN_TOKENS_SQL, bounds)
            tokens, fills, parlay_tokens, parlay_fills = cur.fetchone()
            counts[f"unknown tokens (fills of the last 7 days, token unknown for {opts['stale_hours']} h)"] = (
                tokens, f"{tokens:,} tokens, {fills:,} fills")
            cur.execute(LATE_FILLS_SQL, bounds)
            tokens, fills = cur.fetchone()
            counts["late fills (last 30 days, older than an hour, on a known token)"] = (
                fills, f"{tokens:,} tokens, {fills:,} fills")
            cur.execute(TRADES_SQL, bounds)
            markets, missing_tokens, wallets = cur.fetchone()
            counts["trades → market (last day)"] = (markets, f"{markets:,} markets")
            counts["trades → token (last day)"] = (missing_tokens, f"{missing_tokens:,} tokens")
            counts["trades → wallet (last day)"] = (wallets, f"{wallets:,} wallets")
            cur.execute(WALLET_STATS_SQL)
            orphans = cur.fetchone()[0]
            counts["wallet stats → wallet"] = (orphans, f"{orphans:,} rows")
            cur.execute(CANDLES_SQL, bounds)
            markets = cur.fetchone()[0]
            counts["candles → market (last 3 days)"] = (markets, f"{markets:,} markets")
            cur.execute(MOVED_SQL)
            moved = cur.fetchone()[0]
            counts["moved markets → their V3 tokens"] = (moved, f"{moved:,} conditions")

        failed = [name for name, (count, _) in counts.items() if count]
        for name, (count, text) in counts.items():
            self.stdout.write(f"{'FAIL' if count else 'ok  '} {name}: {text}")
        self.stdout.write(f"note V3 parlays have no market yet (fills of the last 7 days): "
                          f"{parlay_tokens:,} tokens, {parlay_fills:,} fills")
        if failed:
            raise CommandError(f"orphans on {len(failed)} link(s): {'; '.join(failed)}")
