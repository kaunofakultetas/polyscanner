############################################################
#  [*] refit_updown_blend — the nightly blend refit
#
#    manage.py refit_updown_blend [--no-build]
#
#  Cron job "refit_updown_blend": brings the checkpoint
#  panel up to date (updown/blend.py build_panel — the
#  trailing 30 days of resolved windows whose fills are
#  ingested) and refits the market + fair value blend per
#  horizon × phase, adopting a fit only under the rule in
#  blend.py's header. --no-build refits on the panel as it
#  is.
############################################################


import logging
import sys

from django.core.management.base import BaseCommand

from updown import blend








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Build the up/down checkpoint panel and refit the market + fair value blend"


    def add_arguments(self, parser):
        parser.add_argument("--no-build", action="store_true", help="refit on the panel as it is")


    def handle(self, *args, **opts):
        logging.basicConfig(level=logging.INFO, stream=sys.stdout)
        if not opts["no_build"]:
            stats = blend.build_panel(say=self.stdout.write)
            self.stdout.write(f"panel: {stats}")
        fits = blend.refit(say=self.stdout.write)
        adopted = [f"{f.horizon}/{f.phase}" for f in fits if f.adopted]
        self.stdout.write(f"refit_updown_blend: {len(fits)} fits, adopted {adopted or 'none'}")
