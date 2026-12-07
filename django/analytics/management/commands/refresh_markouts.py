############################################################
#  [*] refresh_markouts — fold final trade weeks into markouts
#
#    manage.py refresh_markouts [--budget 45]
#
#  Folds the trades chunks whose rows are final into the
#  wallet markout sums, oldest first, and collapses the
#  markets closed behind them (analytics/markouts.py) — the
#  inputs of the nightly informed_score. Each chunk commits
#  with its ledger row, so a run can stop anywhere and the
#  next one continues. Run by cron hourly; the history's
#  first pass takes a day of runs, then a week's chunk
#  arrives once a week. Skips while aggregates_ready is off
#  (the folds read MarketStats).
############################################################


from django.core.management.base import BaseCommand
from django.db import connection

from analytics.markouts import refresh
from analytics.models import AnalyticsState








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Fold final trade weeks into the wallet markout sums behind informed_score"


    def add_arguments(self, parser):
        parser.add_argument("--budget", type=int, default=45, help="minutes after which no new chunk is started")


    def handle(self, *args, **opts):
        if not AnalyticsState.objects.filter(name="aggregates_ready", enabled=True).exists():
            self.stdout.write("aggregates not ready yet — skipped")
            return

        with connection.cursor() as cur:
            chunks, fills = refresh(cur, budget=opts["budget"] * 60)
        self.stdout.write(f"{chunks} chunks folded, {fills:,} taker fills")
