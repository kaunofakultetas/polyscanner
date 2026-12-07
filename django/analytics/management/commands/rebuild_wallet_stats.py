############################################################
#  [*] rebuild_wallet_stats — the nightly wallet table
#
#    manage.py rebuild_wallet_stats
#
#  Runs analytics.wallet_stats.rebuild_wallet_stats (see
#  there). The cron job "rebuild_wallet_stats" calls it
#  nightly; the control API can queue a manual run.
############################################################


from django.core.management.base import BaseCommand

from analytics.wallet_stats import rebuild_wallet_stats








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Rebuild analytics_walletstats from the wallet × market ledger"


    def handle(self, *args, **opts):
        self.stdout.write(rebuild_wallet_stats())
