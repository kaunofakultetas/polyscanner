############################################################
#  [*] refresh_updown_efficiency — the daily P5 monitor
#
#    manage.py refresh_updown_efficiency [--since DATE]
#
#  Cron job "refresh_updown_efficiency": computes the
#  UpdownEfficiency rows (updown/efficiency.py) of up to 3
#  missing days of the last 30 — yesterday first — whose
#  fills are completely ingested. With --since (a UTC day,
#  year-month-day) every day from it on is computed again
#  too: for the days whose windows or fills changed after
#  their rows were made. A day that is not ready keeps its
#  rows.
############################################################


import logging
import sys
from datetime import date

from django.core.management.base import BaseCommand, CommandError

from updown import efficiency








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Compute the daily up/down efficiency monitor (absorption, pick-offs, mispriced volume)"


    def add_arguments(self, parser):
        parser.add_argument("--since", default=None,
                            help="Compute every day from this UTC day (YYYY-MM-DD) on again")


    def handle(self, *args, **opts):
        logging.basicConfig(level=logging.INFO, stream=sys.stdout)
        since = None
        if opts["since"]:
            try:
                since = date.fromisoformat(opts["since"])
            except ValueError:
                raise CommandError(f"--since wants a day as YYYY-MM-DD, not {opts['since']!r}")
        result = efficiency.run(say=self.stdout.write, since=since)
        self.stdout.write(f"refresh_updown_efficiency: {result}")
