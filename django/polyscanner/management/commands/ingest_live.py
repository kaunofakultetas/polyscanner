############################################################
#  [*] ingest_live — the realtime tail of the chain streams
#
#    manage.py ingest_live            — one tick, then exit
#    manage.py ingest_live --loop     — the polyscanner-live
#                                       daemon: a tick every
#                                       --interval seconds
#
#  A tick advances live discovery first — the CTF's events
#  and the 2026 generation's in one step (LiveDiscoveryStream)
#  — so markets created in the window are in the catalog
#  before their fills, then live fills (the V3 exchange's
#  from the block its history ends at, segments.v3_fills_from),
#  each up to the chain's finalized block
#  (rpc.safe_head: ~5 s behind the head, and no reorg can
#  touch it — rows are never corrected afterwards; head −
#  SCANNER_CONFIRMATIONS, ~100 s, only when the RPC cannot
#  name it), for at most --budget seconds — a tick after an
#  outage catches up in bounded bites. Paused streams
#  (control API) are skipped; every tick stamps the
#  heartbeat.live liveness row.
#
#  A plain process instead of a scheduler: cron cannot go
#  below one minute, and the exactly-once guarantee lives in
#  the segment step transactions, not in how often this
#  runs. The advisory lock keeps two copies (a restart
#  overlap, a manual one-off) from advancing together. SIGTERM
#  finishes the tick in flight, then exits. A watchdog exits
#  the daemon when a tick hangs past STALL_LIMIT (an RPC
#  answer trickling in under the per-read timeout stalled
#  the tail for 22 minutes on 2026-10-11): its docker exec
#  ends with it, and the polyscanner-live service's restart
#  policy brings it back at the segment cursors, so nothing
#  is lost or written twice.
############################################################


import logging
import os
import signal
import sys
import threading
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from polyscanner.ingest import segments
from polyscanner.ingest.control import beat, is_paused
from polyscanner.ingest.discovery_v3 import KINDS, LiveDiscoveryStream
from polyscanner.ingest.fills import FillsStream
from polyscanner.ingest.locks import advisory_lock
from polyscanner.ingest.rpc import PolygonRpc

logger = logging.getLogger("polyscanner.live")

# Seconds without a finished tick after which the daemon is
# stuck — a tick is bounded by --budget plus the RPC retry
# policy (a few minutes at worst)
STALL_LIMIT = 600








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Advance the live tails of the chain streams (once, or --loop as a daemon)"


    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")
        # 5 s: the up/down fair value compares against the last
        # market fill, and a 5-minute window cannot wait longer
        parser.add_argument("--interval", type=float, default=5.0, help="seconds between tick starts")
        parser.add_argument("--budget", type=float, default=80.0, help="max seconds of work per tick")


    def handle(self, *args, **opts):
        logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                            format="%(asctime)s %(levelname)s %(name)s %(message)s")
        self.stopping = False
        signal.signal(signal.SIGTERM, self._stop)
        signal.signal(signal.SIGINT, self._stop)

        # One RPC client and stream objects per process: the
        # token cache survives across ticks
        rpc = PolygonRpc()
        fills, discovery = FillsStream(), LiveDiscoveryStream()
        self.last_tick = time.monotonic()
        if opts["loop"]:
            threading.Thread(target=self._watchdog, daemon=True).start()

        while not self.stopping:
            started = time.monotonic()
            try:
                close_old_connections()
                self._tick(rpc, fills, discovery, opts["budget"])
            except Exception:
                logger.exception("live tick failed — retrying next tick")
            self.last_tick = time.monotonic()
            if not opts["loop"]:
                break
            while not self.stopping and time.monotonic() - started < opts["interval"]:
                time.sleep(0.5)






    ############################################################
    # _watchdog / _stalled
    ############################################################
    #
    # The daemon's dead-man switch (see the header): checks
    # every 30 s, exits the process when stalled.
    ############################################################

    def _watchdog(self):
        while True:
            time.sleep(30)
            if self._stalled(time.monotonic()):
                os._exit(1)


    def _stalled(self, now):
        stuck = now - self.last_tick
        if stuck <= STALL_LIMIT:
            return False
        logger.error("no live tick has finished for %.0f s — exiting so the container restarts", stuck)
        return True






    ############################################################
    # _tick
    ############################################################
    #
    # One pass over both streams under the advisory lock.
    ############################################################

    def _tick(self, rpc, fills, discovery, budget):
        with advisory_lock("ingest_live") as acquired:
            if not acquired:
                logger.info("another ingest_live holds the lock — skipped")
                return
            safe_head = rpc.safe_head(settings.SCANNER_CONFIRMATIONS)
            deadline = time.monotonic() + budget
            # the V3 exchange is this tail's from the block the
            # ledger says, and nobody's before its history is planned
            fills.v3_from = segments.v3_fills_from()

            if settings.DISCOVERY_ENABLED and not is_paused("live", "discovery"):
                steps, rows = segments.advance_live(discovery, rpc, safe_head, deadline)
                if steps:
                    logger.info("live discovery: %d steps, %d catalog rows", steps, rows)

            if not is_paused("live", "fills"):
                steps, rows = segments.advance_live(fills, rpc, segments.fills_live_limit(safe_head), deadline)
                if steps:
                    logger.info("live fills: %d steps, %d rows (head %d)", steps, rows, safe_head)

            # v3_fills_from also tells plan_v3_history that this
            # tail knows V3 (None until the history is planned),
            # v3_kinds which of its conditions this tail reads
            beat("live", safe_head=safe_head, finalized=rpc.finality, v3_fills_from=fills.v3_from, v3_kinds=KINDS)






    ############################################################
    # _stop
    ############################################################

    def _stop(self, signum, frame):
        self.stopping = True
