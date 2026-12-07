############################################################
#  [*] refresh_candles — materialize market_candles_1h history
#
#  The continuous aggregate's policy only refreshes the last
#  3 days. History (the tape) and backfilled ranges must be
#  materialized explicitly — until then real-time mode
#  computes them on the fly from the hypertable on every
#  query, which is slow:
#
#    manage.py refresh_candles [--since 2022-11-01] [--until now] [--days 14]
#
#  Walks the range oldest → newest in windows of --days,
#  one refresh_continuous_aggregate call per window
#  (autocommit — TimescaleDB refuses it inside a
#  transaction), printing progress. Re-running is cheap for
#  windows already materialized and unchanged.
#
#  Run it once after the migration, and again after the
#  chain backfill has filled the V2 era (2026-04-28 → now).
############################################################


import time
from datetime import datetime, timedelta, timezone

from django.core.management.base import BaseCommand
from django.db import connection








############################################################
# _utc
############################################################
#
# A --since/--until value → aware UTC: a naive value is read
# as UTC, an explicit offset is CONVERTED (replacing the
# tzinfo would shift "…+03:00" by three hours).
############################################################

def _utc(moment):
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Materialize market_candles_1h over a historical range, window by window"


    def add_arguments(self, parser):
        parser.add_argument("--since", default="2022-11-01")
        parser.add_argument("--until", default="")
        parser.add_argument("--days", type=int, default=14)


    def handle(self, *args, **opts):
        start = _utc(datetime.fromisoformat(opts["since"]))
        end = (_utc(datetime.fromisoformat(opts["until"]))
               if opts["until"] else datetime.now(timezone.utc) - timedelta(hours=1))
        step = timedelta(days=opts["days"])

        cursor_at = start
        with connection.cursor() as cur:
            while cursor_at < end:
                window_end = min(cursor_at + step, end)
                t0 = time.monotonic()
                cur.execute("CALL refresh_continuous_aggregate('market_candles_1h', %s, %s)", [cursor_at, window_end])
                self.stdout.write(f"{cursor_at:%Y-%m-%d} → {window_end:%Y-%m-%d}: {time.monotonic() - t0:.0f}s")
                cursor_at = window_end
