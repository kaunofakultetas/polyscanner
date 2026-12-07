############################################################
#  [*] compress_backfilled — compress behind the backfill
#
#    manage.py compress_backfilled [--budget 50] [--relayout]
#                                  [--dry-run]
#
#  The trades compression policy is paused while the V2-era
#  backfill writes into weeks-old time ranges (it would keep
#  compressing chunks under the workers). Paused for the
#  whole backfill, though, the uncompressed V2 era would need
#  ~300 GB. This job (cron, hourly) closes that gap: every
#  block below the LOWEST unfinished fills backfill segment
#  is final by construction (segments.py), so every chunk
#  ending a day before that block's timestamp — and at least
#  a week ago, like the policy — can be compressed now. A
#  partially compressed chunk (rows written after its first
#  compression) is recompressed, into the current layout
#  (migration 0010) when it was compressed in an older one.
#
#  Once no fills backfill segment is left the job resumes
#  the compression policy and then relayouts the history:
#  chunks still in 0004's address-segmented layout are
#  recompressed into the current one, oldest first, as many
#  as fit the --budget minutes per run. --relayout does that
#  before the backfill is done. Idempotent; the job lock
#  (ops/jobs.py) keeps runs from overlapping.
############################################################


import time
from datetime import datetime, timedelta, timezone

from django.core.management.base import BaseCommand
from django.db import connection

from polyscanner.ingest.rpc import PolygonRpc
from polyscanner.ingest.segments import fills_backfill_frontier

# Distance kept between the last compressed chunk and the
# backfill frontier, and the policy's own minimum age
FRONTIER_MARGIN = timedelta(days=1)
MIN_AGE = timedelta(days=7)

# Chunk status bits (_timescaledb_catalog.chunk.status)
COMPRESSED = 1
PARTIAL = 8

# Every trades chunk ending before the cutoff: its status and
# whether its own compression settings differ from the
# hypertable's current ones. Uncompressed chunks first (the
# most disk back per minute), then partial ones, then the
# relayout candidates; oldest first within each
CHUNKS_SQL = """
    SELECT format('%%I.%%I', ch.chunk_schema, ch.chunk_name), ch.range_start, ch.range_end, c.status,
           s.segmentby IS DISTINCT FROM h.segmentby OR s.orderby IS DISTINCT FROM h.orderby
    FROM timescaledb_information.chunks ch
    JOIN _timescaledb_catalog.chunk c ON c.relid = format('%%I.%%I', ch.chunk_schema, ch.chunk_name)::regclass
    LEFT JOIN _timescaledb_catalog.compression_settings s ON s.relid = c.relid
    CROSS JOIN (SELECT segmentby, orderby FROM _timescaledb_catalog.compression_settings
                WHERE relid = 'trades'::regclass) h
    WHERE ch.hypertable_name = 'trades' AND ch.range_end <= %s
    ORDER BY c.status & 1, c.status & 8 = 0, ch.range_start
"""

# A chunk's footprint: its row store plus its compressed rows
SIZE_SQL = """
    SELECT pg_total_relation_size(%s::regclass) + coalesce((
        SELECT sum(after_compression_total_bytes)::bigint FROM chunk_compression_stats('trades')
        WHERE format('%%I.%%I', chunk_schema, chunk_name) = %s AND compression_status = 'Compressed'), 0)
"""








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Compress trades chunks the V2 backfill is finished with, then move the history to the current layout"


    def add_arguments(self, parser):
        parser.add_argument("--budget", type=int, default=50, help="minutes after which no new chunk is started")
        parser.add_argument("--relayout", action="store_true", help="relayout old chunks before the backfill is done")
        parser.add_argument("--dry-run", action="store_true")


    def handle(self, *args, **opts):
        lowest = fills_backfill_frontier()
        now = datetime.now(timezone.utc)

        if lowest is None:
            self._resume_policy(opts["dry_run"])
            cutoff, relayout = now - MIN_AGE, True
            self.stdout.write(f"fills backfill finished → chunks ending before {cutoff:%Y-%m-%d %H:%M}, history relayout on")
        else:
            frontier_time = datetime.fromtimestamp(PolygonRpc().block_timestamps([lowest])[lowest], timezone.utc)
            cutoff, relayout = min(frontier_time - FRONTIER_MARGIN, now - MIN_AGE), opts["relayout"]
            self.stdout.write(f"backfill frontier at block {lowest:,} ({frontier_time:%Y-%m-%d %H:%M} UTC) → chunks ending before {cutoff:%Y-%m-%d %H:%M}")

        deadline = time.monotonic() + opts["budget"] * 60
        with connection.cursor() as cur:
            cur.execute(CHUNKS_SQL, [cutoff])
            for chunk, start, end, status, differs in cur.fetchall():
                compressed, partial = bool(status & COMPRESSED), bool(status & PARTIAL)
                # Only a chunk compressed before has a layout of its own
                old_layout = compressed and differs
                if compressed and not partial and not (relayout and old_layout):
                    continue
                if time.monotonic() > deadline:
                    self.stdout.write(f"budget of {opts['budget']} min used — the rest waits for the next run")
                    break
                self._compress(cur, chunk, start, end, recompress=old_layout, partial=partial, dry_run=opts["dry_run"])






    ############################################################
    # _compress
    ############################################################
    #
    # One chunk: compress it (a partial one: merge its new
    # rows in), or with recompress rebuild it in the current
    # layout — logged with its size before and after.
    # recompress rebuilds a fully compressed chunk in memory,
    # but on a partial one it only merges the new rows, in the
    # chunk's own layout: a partial old-layout chunk is
    # decompressed whole and compressed fresh instead (if the
    # run dies in between, the next one finds it uncompressed).
    ############################################################

    def _compress(self, cur, chunk, start, end, recompress, partial, dry_run):
        cur.execute(SIZE_SQL, [chunk, chunk])
        before = cur.fetchone()[0]
        label = f"{chunk} [{start:%Y-%m-%d} → {end:%Y-%m-%d}) {before / 1e9:.1f} GB"
        verb = "relayout" if recompress else "compress"
        if dry_run:
            self.stdout.write(f"  would {verb} {label}")
            return

        started = time.monotonic()
        if recompress and partial:
            cur.execute("SELECT decompress_chunk(%s::regclass)", [chunk])
            recompress = False
        cur.execute("SELECT compress_chunk(%s::regclass, recompress => %s)", [chunk, recompress])
        cur.execute(SIZE_SQL, [chunk, chunk])
        after = cur.fetchone()[0]
        self.stdout.write(f"  {verb}ed {label} → {after / 1e9:.1f} GB in {(time.monotonic() - started) / 60:.0f} min")






    ############################################################
    # _resume_policy
    ############################################################
    #
    # The backfill is done: the regular policy takes over new
    # chunks.
    ############################################################

    def _resume_policy(self, dry_run):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT job_id, scheduled FROM timescaledb_information.jobs
                WHERE hypertable_name = 'trades' AND proc_name = 'policy_compression'
            """)
            for job_id, scheduled in cur.fetchall():
                if not scheduled and not dry_run:
                    cur.execute("SELECT alter_job(%s, scheduled => true)", [job_id])
                    self.stdout.write(f"compression policy job {job_id} resumed")
