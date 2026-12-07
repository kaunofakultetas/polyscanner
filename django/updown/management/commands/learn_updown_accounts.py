############################################################
#  [*] learn_updown_accounts — label unknown creators (D4)
#
#    manage.py learn_updown_accounts
#
#  Cron job "learn_updown_accounts" (hourly): every creator
#  without a label is matched against Binance (updown/
#  learn.py) — the horizon from its cadence, the asset from
#  its resolved outcomes at a margin ≥ ln 1000 — and a label
#  back-fills its UpdownWindow rows. Reads Binance REST
#  klines from data-api.binance.vision (allowlisted).
############################################################


import logging
import sys

from django.core.management.base import BaseCommand

from updown import learn








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Label unknown up/down creators by outcome matching and back-fill their windows"


    def handle(self, *args, **opts):
        logging.basicConfig(level=logging.INFO, stream=sys.stdout)
        learn.run(say=self.stdout.write)
