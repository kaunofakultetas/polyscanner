############################################################
#  [*] refresh_fees — the measured taker fee schedule
#
#    manage.py refresh_fees [--days 7]
#
#  Rebuilds FeeRate from the trailing week of on-chain taker
#  fills (analytics/fees.py) — what the calibration edge's
#  actionable test charges a trade. Run by cron nightly.
############################################################


from django.core.management.base import BaseCommand
from django.db import connection

from analytics.fees import refresh_fee_rates








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Measure the taker fee schedule from the last week of chain fills"


    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7)


    def handle(self, *args, **opts):
        with connection.cursor() as cur:
            cells = refresh_fee_rates(cur, days=opts["days"])
        self.stdout.write(f"{cells} fee cells from the last {opts['days']} days")
