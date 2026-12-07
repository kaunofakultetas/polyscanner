############################################################
#  [*] ingest_status — where every chain stream stands
#
#    manage.py ingest_status [--resume-compression]
#
#  Prints, per stream: the live tail's lag behind the chain
#  head, backfill progress (blocks done / total, segments by
#  status, rows written, recent errors), the discovery
#  frontier the fills backfill is gated on, and the
#  unattributed-fill count. --resume-compression re-enables
#  the trades compression policy that prepare_chain_backfill
#  paused — run it once the fills backfill is done.
############################################################


from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.models import Count, F, Sum

from polyscanner.ingest import segments
from polyscanner.ingest.rpc import PolygonRpc
from polyscanner.models import ScanSegment








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Show chain ingestion progress (and optionally resume compression)"


    def add_arguments(self, parser):
        parser.add_argument("--resume-compression", action="store_true")


    def handle(self, *args, **opts):
        rpc = PolygonRpc()
        head = rpc.head()
        self.stdout.write(f"chain head {head:,} (safe {rpc.safe_head(settings.SCANNER_CONFIRMATIONS):,}), "
                          f"discovery {'ENABLED' if settings.DISCOVERY_ENABLED else 'disabled'}")

        for stream in ("discovery", "fills"):
            live = segments.live_segment(stream)
            if live:
                self.stdout.write(f"\n[{stream}] live @ {live.next_block:,} — {head - live.next_block:,} blocks behind"
                                  f"{' — ERROR: ' + live.last_error[:120] if live.last_error else ''}")
            backfill = ScanSegment.objects.filter(stream=stream, end_block__isnull=False)
            total = backfill.aggregate(n=Sum(F("end_block") - F("start_block") + 1))["n"] or 0
            done = backfill.aggregate(n=Sum(F("next_block") - F("start_block")))["n"] or 0
            rows = backfill.aggregate(n=Sum("rows_written"))["n"] or 0
            by_status = dict(backfill.values_list("status").annotate(n=Count("id")))
            if total:
                self.stdout.write(f"[{stream}] backfill {done:,}/{total:,} blocks ({done / total * 100:.1f}%), "
                                  f"{rows:,} rows, segments {by_status}")
            for seg in backfill.filter(status="error")[:3]:
                self.stdout.write(f"    error @ {seg.next_block:,}: {seg.last_error[:150]}")

        self.stdout.write(f"\ndiscovery frontier (fills backfill gate): {segments.discovery_frontier():,}")
        with connection.cursor() as cur:
            cur.execute("SELECT count(*) FROM trades WHERE condition_id IS NULL AND source = 1 AND time > now() - interval '30 days'")
            self.stdout.write(f"unattributed chain fills (30d): {cur.fetchone()[0]:,}")

            cur.execute("""
                SELECT job_id, scheduled FROM timescaledb_information.jobs
                WHERE hypertable_name = 'trades' AND proc_name = 'policy_compression'
            """)
            for job_id, scheduled in cur.fetchall():
                if opts["resume_compression"] and not scheduled:
                    cur.execute("SELECT alter_job(%s, scheduled => true)", [job_id])
                    scheduled = True
                self.stdout.write(f"compression policy job {job_id}: {'active' if scheduled else 'PAUSED'}")
