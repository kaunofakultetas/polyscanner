############################################################
#  [*] refresh_signals — the smart-money scanner table
#
#    manage.py refresh_signals
#
#  Rebuilds MarketSignal (analytics/smart_money.py): the
#  skilled wallets' positions and 24h flow in every live,
#  unresolved market. Needs the aggregates handover and a
#  nightly wallet-stats rebuild (the skill tiers) — skipped
#  before either. Run by cron hourly.
############################################################


from django.core.management.base import BaseCommand
from django.db import connection

from analytics.models import AnalyticsState, WalletStats
from analytics.smart_money import refresh_market_signals








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Rebuild the smart-money scanner table from the skill tiers and the last 24h of fills"


    def handle(self, *args, **opts):
        if not AnalyticsState.objects.filter(name="aggregates_ready", enabled=True).exists():
            self.stdout.write("aggregates not ready yet — skipped")
            return
        if not WalletStats.objects.exists():
            self.stdout.write("no wallet stats yet (nightly rebuild) — skipped")
            return
        with connection.cursor() as cur:
            cur.execute("SET statement_timeout = '30min'")
            rows = refresh_market_signals(cur)
        self.stdout.write(f"{rows:,} markets with skilled positions or flow")
