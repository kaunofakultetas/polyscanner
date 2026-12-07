############################################################
#  [*] backfill — parallel workers over planned segments
#
#  The long-running process of the polyscanner-backfill and
#  polyscanner-backfill-discovery services, run inside
#  polyscanner-django by ops run_service: N forked worker
#  processes per stream, each claiming ScanSegments
#  (segments.claim) and stepping them until done: fills
#  SCANNER_BACKFILL_STEP blocks per step (one write
#  transaction; fetched SCANNER_CHUNK_SIZE at a time),
#  discovery SCANNER_CHUNK_SIZE.
#
#    manage.py backfill --stream fills --workers 3 [--until-done]
#    manage.py backfill --stream discovery --workers 1
#    manage.py backfill --stream discovery_v3 --workers 3 --until-done
#
#  The two services run "fills" and "discovery"; the V3
#  history streams ("fills_v3", "discovery_v3") have no
#  service — backfill_v3 runs them once, to the end.
#
#  A pause from the control panel (SystemState
#  pause.backfill.<stream>) takes effect after the step in
#  flight: the worker hands its segment back and idles until
#  the switch is off.
#
#  Fills never run past the discovery frontier — each fills
#  stream behind its own discovery (segments.backfill_limit):
#  a worker that reaches it hands its segment back (status
#  pending) and naps, so backfilled rows are always
#  attributed at write time. Discovery refuses to start
#  while DISCOVERY_ENABLED is off.
#
#  Crash-safe by construction (see ingest/segments.py): kill
#  it anywhere, restart it, it resumes at every segment's
#  next_block with nothing duplicated. A graceful stop
#  (SIGTERM — run_service sends it when the service's
#  container stops) also hands every claimed segment
#  straight back, so the restart does not wait out the
#  claim lease.
############################################################


import logging
import multiprocessing
import os
import signal
import socket
import sys
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from polyscanner.ingest import segments
from polyscanner.ingest.control import is_paused
from polyscanner.ingest.discovery import DiscoveryStream
from polyscanner.ingest.discovery_v3 import V3DiscoveryStream
from polyscanner.ingest.fills import FillsStream, V3FillsStream
from polyscanner.ingest.rpc import PolygonRpc
from polyscanner.models import ScanSegment

logger = logging.getLogger("polyscanner.backfill")

STREAMS = {"fills": FillsStream, "discovery": DiscoveryStream,
           "fills_v3": V3FillsStream, "discovery_v3": V3DiscoveryStream}

# The streams that write trades: long steps, and a limit to
# wait behind
FILLS_STREAMS = ("fills", "fills_v3")

# Read from the newest segment down: the markets that trade
# today were made in the last days, and the live tail's
# fills wait unattributed for them
NEWEST_FIRST = ("discovery_v3",)

# How often a worker re-reads the discovery frontier, and
# how long it naps when there is nothing it may do
FRONTIER_EVERY_STEPS = 20
IDLE_SLEEP = 30

# Set by SIGTERM in a worker: finish the step in flight, hand
# the segment back (pending) and exit — a restart then resumes
# at once instead of waiting out the 15-minute lease
_stopping = False








############################################################
# _request_stop / _nap
############################################################
#
# The worker's SIGTERM handler, and a sleep that wakes up
# early when a stop was requested.
#
# Used by:
#   - worker_loop (below)
############################################################

def _request_stop(signum, frame):
    global _stopping
    _stopping = True


def _nap(seconds):
    deadline = time.monotonic() + seconds
    while not _stopping and time.monotonic() < deadline:
        time.sleep(1)








############################################################
# worker_loop
############################################################
#
# One worker process: claim → step until the segment is
# done / blocked / failed → claim the next. Logs throughput
# once a minute. Exits when --until-done and the stream has
# no unfinished segments left.
#
# Used by:
#   - Command.handle (below) — one per forked process
############################################################

def worker_loop(stream_name, worker, until_done):
    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    rpc = PolygonRpc()
    stream = STREAMS[stream_name]()
    gated = stream_name in FILLS_STREAMS
    span = settings.SCANNER_BACKFILL_STEP if gated else settings.SCANNER_CHUNK_SIZE
    started = last_log = time.monotonic()
    blocks = rows = 0

    while not _stopping:
        # Paused from the control panel: claim nothing, check
        # again after a nap
        if is_paused("backfill", stream_name):
            _nap(IDLE_SLEEP)
            continue

        limit = segments.backfill_limit(stream_name)
        segment = segments.claim(stream_name, worker, max_block=limit, newest_first=stream_name in NEWEST_FIRST)

        if segment is None:
            unfinished = ScanSegment.objects.filter(stream=stream_name, end_block__isnull=False).exclude(status="done")
            if until_done and not unfinished.exists():
                logger.info("%s: no segments left, exiting", worker)
                return
            _nap(IDLE_SLEEP)
            continue

        logger.info("%s: claimed %s", worker, segment)
        steps = 0
        paused = False
        while segment.status != "done" and not _stopping:
            if is_paused("backfill", stream_name):
                paused = True
                break
            if gated and steps % FRONTIER_EVERY_STEPS == 0:
                limit = segments.backfill_limit(stream_name)
            step_limit = limit if limit is not None else segment.end_block
            step_start = segment.next_block

            try:
                result = segments.run_step(segment, stream, rpc, span, step_limit, worker)
            except segments.SegmentMoved as e:
                logger.warning("%s: %s", worker, e)
                break
            except Exception as e:
                logger.exception("%s: step failed at %s", worker, segment.next_block)
                segments.record_error(segment, e)
                break

            if result is None:
                # Blocked by the discovery frontier: hand it back
                ScanSegment.objects.filter(pk=segment.pk, worker=worker).update(status="pending")
                logger.info("%s: %s waits for discovery (frontier %s)", worker, segment, limit + 1)
                _nap(IDLE_SLEEP)
                break

            steps += 1
            blocks += result[0] - step_start + 1
            rows += result[1]

            now = time.monotonic()
            if now - last_log >= 60:
                elapsed = now - started
                logger.info(
                    "%s: @%s  %.0f blocks/s  %.0f rows/s  %.1f MB/s in  (%d RPC calls)",
                    worker, f"{segment.next_block:,}", blocks / elapsed, rows / elapsed,
                    rpc.bytes_in / elapsed / 1e6, rpc.calls,
                )
                last_log = now

        if (_stopping or paused) and segment.status != "done":
            ScanSegment.objects.filter(pk=segment.pk, worker=worker).update(status="pending", worker="")
            logger.info("%s: %s — %s handed back at %s", worker, "stopping" if _stopping else "paused",
                        segment, f"{segment.next_block:,}")








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Run backfill workers over the planned ScanSegments (crash-safe, resumable)"


    def add_arguments(self, parser):
        parser.add_argument("--stream", choices=sorted(STREAMS), required=True)
        parser.add_argument("--workers", type=int, default=2)
        parser.add_argument("--until-done", action="store_true")


    def handle(self, *args, **opts):
        stream_name = opts["stream"]
        if stream_name.startswith("discovery") and not settings.DISCOVERY_ENABLED:
            raise CommandError("DISCOVERY_ENABLED is off — the discovery stream is not verified yet")

        logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                            format="%(asctime)s %(levelname)s %(name)s %(message)s")
        host = socket.gethostname()[:12]

        # Children must not inherit the parent's DB connection
        connections.close_all()
        ctx = multiprocessing.get_context("fork")
        children = [
            ctx.Process(target=worker_loop, args=(stream_name, f"{host}-{stream_name}-{i}", opts["until_done"]))
            for i in range(opts["workers"])
        ]
        for child in children:
            child.start()

        # Forward a stop to the workers and wait for them to hand
        # their segments back (compose gives the container 60s)
        def stop(signum, frame):
            for child in children:
                if child.is_alive():
                    os.kill(child.pid, signal.SIGTERM)

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        for child in children:
            child.join()
