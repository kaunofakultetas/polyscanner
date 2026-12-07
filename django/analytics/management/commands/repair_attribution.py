############################################################
#  [*] repair_attribution — attribute fills older than a week
#
#    manage.py repair_attribution [--days 30] [--budget 50]
#
#  The fills of a market listed late that are older than
#  attribute_pending's 7 days, from the last --days: patched
#  one market-week at a time with their aggregates and
#  markouts (analytics/repair.py), most fills first, for at
#  most --budget minutes. Cron nightly with the defaults (a
#  market listed more than a week after its first fill); a
#  manual run with a long --days and --budget works through
#  the history. Re-runs continue where the last stopped.
############################################################


from datetime import datetime, timedelta, timezone

from django.core.management.base import BaseCommand
from django.db import connection

from analytics.repair import run
from polyscanner.ingest.locks import advisory_lock

# attribute_pending's window (its --days): younger fills are
# its to patch
ATTRIBUTION_DAYS = 7








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Attribute fills older than a week of markets listed late, with their aggregates and markouts"


    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)
        parser.add_argument("--budget", type=int, default=50, help="minutes")


    def handle(self, *args, **opts):
        now = datetime.now(timezone.utc)
        with advisory_lock("repair_attribution") as acquired:
            if not acquired:
                self.stdout.write("another repair_attribution is running — skipped")
                return
            with connection.cursor() as cur:
                result = run(cur, now - timedelta(days=opts["days"]), now - timedelta(days=ATTRIBUTION_DAYS),
                             opts["budget"] * 60, say=self.stdout.write)
        self.stdout.write(f"repaired {result['units']:,} market-weeks ({result['fills']:,} fills, "
                          f"{result['markouts']:,} markout fills), {result['left']:,} left, "
                          f"{result['waiting']:,} waiting for their markout fold")
