############################################################
#  [*] prepare_chain_backfill — set up the V2-era rebuild
#
#  Everything from CUTOVER_BLOCK (the V1→V2 exchange switch,
#  2026-04-28) to the chain head is rebuilt from chain. This
#  command prepared that (--segment-size sets the blocks per
#  segment, --dry-run only reports):
#
#    1. pins the live tails of both streams at the current
#       safe head (existing tails keep their position)
#    2. plans the backfill segments [CUTOVER_BLOCK, live
#       start) for "fills" and "discovery"
#    3. pauses the trades compression policy — the backfill
#       writes into weeks-old time ranges that the policy
#       would otherwise compress under it; ingest_status
#       resumes it (--resume-compression) once the fills
#       backfill is done
#    4. removes the defective tape rows at/after the cutover
#       (source NULL only — never chain rows): whole chunks
#       that hold nothing else are dropped, the boundary
#       chunk is DELETEd
#    5. creates the partial index behind attribute_pending
#       where it is missing (as polyscanner 0019 does now)
#
#  Its work is done: the backfill segments finished on
#  2026-09-30 and nothing runs the command any more. A
#  re-run is NOT harmless — step 3 pauses the compression
#  policy again, which has run since the backfill ended.
############################################################


from datetime import datetime, timezone

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection, transaction

from polyscanner.ingest import segments
from polyscanner.ingest.contracts import CUTOVER_BLOCK
from polyscanner.ingest.rpc import PolygonRpc








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Plan the V2-era chain backfill and clear the defective tape rows (idempotent)"


    def add_arguments(self, parser):
        parser.add_argument("--segment-size", type=int, default=50_000)
        parser.add_argument("--dry-run", action="store_true")






    ############################################################
    # handle
    ############################################################

    def handle(self, *args, **opts):
        dry = opts["dry_run"]
        size = opts["segment_size"]
        rpc = PolygonRpc()
        safe_head = rpc.head() - settings.SCANNER_CONFIRMATIONS


        # STEP 1: live tails — realtime starts right here
        # ===============================================
        if dry:
            fills_live = segments.live_segment("fills")
            discovery_live = segments.live_segment("discovery")
            fills_start = fills_live.start_block if fills_live else safe_head + 1
            discovery_start = discovery_live.start_block if discovery_live else safe_head + 1
        else:
            fills_start = segments.ensure_live("fills", safe_head + 1).start_block
            discovery_start = segments.ensure_live("discovery", safe_head + 1).start_block
        self.stdout.write(f"live tails: fills from {fills_start:,}, discovery from {discovery_start:,}")


        # STEP 2: backfill segments [CUTOVER, live start)
        # ===============================================
        for stream, live_start in (("fills", fills_start), ("discovery", discovery_start)):
            span = live_start - CUTOVER_BLOCK
            if dry:
                self.stdout.write(f"{stream}: would plan {span:,} blocks in {-(-span // size)} segments")
            else:
                n = segments.plan(stream, CUTOVER_BLOCK, live_start - 1, size)
                self.stdout.write(f"{stream}: {n} backfill segments over {span:,} blocks")


        # STEP 3: pause compression while the backfill writes
        # into old time ranges
        # ===================================================
        with connection.cursor() as cur:
            cur.execute("""
                SELECT job_id, scheduled FROM timescaledb_information.jobs
                WHERE hypertable_name = 'trades' AND proc_name = 'policy_compression'
            """)
            for job_id, scheduled in cur.fetchall():
                if scheduled and not dry:
                    cur.execute("SELECT alter_job(%s, scheduled => false)", [job_id])
                self.stdout.write(f"compression policy job {job_id}: {'paused' if not dry else 'would pause'}")

        self._clear_tape_after_cutover(dry)

        if not dry:
            with connection.cursor() as cur:
                cur.execute("CREATE INDEX IF NOT EXISTS trades_unattributed_idx ON trades (token_id) WHERE condition_id IS NULL")
            self.stdout.write("partial index trades_unattributed_idx ready")






    ############################################################
    # _clear_tape_after_cutover
    ############################################################
    #
    # The tape rows at/after CUTOVER_BLOCK lost every SELL fill,
    # so they go before the chain rows replace them. Chunks
    # starting after the cutover time that hold ONLY tape rows
    # are dropped outright (instant); the rest is a DELETE
    # restricted by time, so compressed batches outside the
    # window are never decompressed.
    ############################################################

    def _clear_tape_after_cutover(self, dry):
        with connection.cursor() as cur:
            cur.execute("SELECT min(time) FROM trades WHERE time > '2026-04-27' AND block_number >= %s AND source IS NULL",
                        [CUTOVER_BLOCK])
            first = cur.fetchone()[0]
            if first is None:
                self.stdout.write("tape after cutover: already cleared")
                return
            self.stdout.write(f"tape after cutover starts at {first}")

            cur.execute("""
                SELECT format('%%I.%%I', chunk_schema, chunk_name), range_start, range_end
                FROM timescaledb_information.chunks
                WHERE hypertable_name = 'trades' AND range_start >= %s
                ORDER BY range_start
            """, [first])
            for chunk, start, end in cur.fetchall():
                cur.execute(f"SELECT count(*) FILTER (WHERE source IS NOT NULL), count(*) FROM {chunk}")
                chain_rows, total = cur.fetchone()
                if chain_rows:
                    self.stdout.write(f"  {chunk} [{start:%Y-%m-%d} → {end:%Y-%m-%d}) has chain rows — DELETE path")
                    continue
                self.stdout.write(f"  {'would drop' if dry else 'dropping'} {chunk} [{start:%Y-%m-%d} → {end:%Y-%m-%d}): {total:,} tape rows")
                if not dry:
                    cur.execute("SELECT drop_chunks('trades', older_than => %s::timestamptz, newer_than => %s::timestamptz)", [end, start])

            cur.execute("SELECT count(*) FROM trades WHERE time >= %s AND block_number >= %s AND source IS NULL",
                        [first, CUTOVER_BLOCK])
            left = cur.fetchone()[0]
            self.stdout.write(f"  boundary rows to delete: {left:,}")
            if left and not dry:
                with transaction.atomic():
                    # The rows sit in a compressed chunk: TimescaleDB decompresses the
                    # affected batches first, far past its 100k-tuple DML safety cap
                    cur.execute("SET LOCAL timescaledb.max_tuples_decompressed_per_dml_transaction = 0")
                    cur.execute("DELETE FROM trades WHERE time >= %s AND block_number >= %s AND source IS NULL",
                                [first, CUTOVER_BLOCK])
                self.stdout.write(f"  deleted {cur.rowcount:,} rows at {datetime.now(timezone.utc):%H:%M:%S}")
