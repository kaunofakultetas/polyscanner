############################################################
#  [*] backfill_v3 — read the planned V3 history, once
#
#    manage.py backfill_v3 [--workers 3]
#
#  Reads the segments plan_v3_history planned, to the end:
#  first the V3 market events (discovery_v3, newest segment
#  first — today's markets were made in the last days),
#  then the V3 exchange's fills (fills_v3) — in that order,
#  so that every fill finds its market in the catalog and is
#  written attributed. Each part is the backfill command's
#  worker pool with --until-done: crash-safe, resumable, a
#  second run goes on where the first stopped and a third
#  finds nothing to do.
#
#  The pool runs as a child process: backfill forks its
#  workers and closes every database connection first, and
#  this process's connection holds the job's lock (ops/
#  jobs.py) for as long as the run lasts.
#
#  A manual job: it runs for hours, detached, and its last
#  lines are the two streams' ledgers.
############################################################


import subprocess
import sys

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count, Sum

from polyscanner.models import ScanSegment

STREAMS = ("discovery_v3", "fills_v3")








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Read the planned history of the 2026 contract generation: its markets, then its fills"


    def add_arguments(self, parser):
        parser.add_argument("--workers", type=int, default=3)


    def handle(self, *args, **opts):
        for stream in STREAMS:
            if not ScanSegment.objects.filter(stream=stream).exclude(status="done").exists():
                self.stdout.write(f"{stream}: nothing left to read")
                continue
            self.stdout.write(f"{stream}: reading with {opts['workers']} workers")
            pool = subprocess.run([sys.executable, "manage.py", "backfill", "--stream", stream,
                                   "--workers", str(opts["workers"]), "--until-done"])
            if pool.returncode:
                raise CommandError(f"the {stream} workers ended with status {pool.returncode}")

        for stream in STREAMS:
            ledger = ScanSegment.objects.filter(stream=stream).values("status").annotate(
                segments=Count("id"), rows=Sum("rows_written"))
            text = ", ".join(f"{row['segments']} {row['status']} ({row['rows'] or 0:,} rows)" for row in ledger)
            self.stdout.write(f"{stream}: {text or 'no segments planned'}")
