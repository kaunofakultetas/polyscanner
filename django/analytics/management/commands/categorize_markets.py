############################################################
#  [*] categorize_markets — categories for new markets
#
#    manage.py categorize_markets
#
#  Fills analytics_marketstats.category for markets that
#  have none yet (analytics.categories.categorize_pending).
#  The cron job "categorize_markets" runs it every 10
#  minutes: a new market's text may only arrive with
#  discovery after its first fills.
############################################################


from django.core.management.base import BaseCommand
from django.db import connection, transaction

from analytics.categories import categorize_pending








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Categorize markets that have no category yet"


    def handle(self, *args, **opts):
        with transaction.atomic(), connection.cursor() as cur:
            n = categorize_pending(cur)
        self.stdout.write(f"categorized {n:,} markets")
