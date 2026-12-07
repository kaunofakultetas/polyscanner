############################################################
#  [*] identify_updown — map new crypto-resolver markets
#
#    manage.py identify_updown [--max-blocks 300] [--rate 2]
#                              [--budget 240]
#
#  Cron job "identify_updown" (every 5 min): one bounded
#  pass of updown/windows.run — the catalog's resolver
#  markets without an UpdownWindow, newest creation block
#  first, one getLogs per cluster of blocks at ≤ --rate
#  requests/s (drpc's free tier is shared with the
#  backfills). The next run continues the backlog; new
#  markets (created ~24 h ahead) always go first.
#
#    manage.py identify_updown --rederive
#
#  recomputes the start and flag of every stored row instead
#  (plain rounding + neighbour flags, updown/windows.py
#  rederive) and exits — under the job's advisory lock, so
#  it waits for a cron run in flight.
############################################################


import logging
import sys
import time

from django.core.management.base import BaseCommand

from polyscanner.ingest.locks import advisory_lock
from polyscanner.ingest.rpc import PolygonRpc
from updown import windows








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Identify asset, horizon and window of crypto-resolver markets (bounded, newest first)"


    def add_arguments(self, parser):
        parser.add_argument("--max-blocks", type=int, default=300, help="creation blocks per run")
        parser.add_argument("--rate", type=float, default=2.0, help="RPC requests per second")
        parser.add_argument("--budget", type=float, default=240.0, help="seconds of work per run")
        parser.add_argument("--rederive", action="store_true", help="recompute every stored row, then exit")


    def handle(self, *args, **opts):
        logging.basicConfig(level=logging.INFO, stream=sys.stdout)
        if opts["rederive"]:
            # the cron job's own lock: never interleaved with a run
            while True:
                with advisory_lock("job:identify_updown") as acquired:
                    if acquired:
                        changed, groups = windows.rederive(say=self.stdout.write)
                        break
                time.sleep(5)
            self.stdout.write(f"rederive: {changed} rows changed over {groups} creator series")
            return
        rpc = PolygonRpc(max_attempts=3, timeout=30)
        windows.run(rpc, max_blocks=opts["max_blocks"], rate=opts["rate"], budget=opts["budget"],
                    say=self.stdout.write)
