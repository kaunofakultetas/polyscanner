############################################################
#  [*] verify_ingestion — reconcile trades against the chain
#
#    manage.py verify_ingestion [--windows 20]
#
#  Runs ingest/verify.run_check on demand (the daily cron
#  task does the same) and prints each sampled window. Exits
#  non-zero when the check fails, so it can gate deploys.
############################################################


from django.core.management.base import BaseCommand, CommandError

from polyscanner.ingest.rpc import PolygonRpc
from polyscanner.ingest.verify import run_check








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Re-fetch random processed block windows and compare them with the trades table"


    def add_arguments(self, parser):
        parser.add_argument("--windows", type=int, default=20)


    def handle(self, *args, **opts):
        check = run_check(PolygonRpc(), windows=opts["windows"])
        for s in check.details.get("samples", []):
            self.stdout.write(f"  [{s['from']:,}–{s['to']:,}] chain {s['chain']:>6}  missing {s['missing']}  extra {s['extra']}")
        self.stdout.write(f"{check.windows} windows, {check.events_chain:,} chain events: "
                          f"missing {check.missing}, extra {check.extra}, ledger holes {check.ledger_holes}")
        if not check.ok:
            raise CommandError("ingestion check FAILED")
        self.stdout.write(self.style.SUCCESS("ingestion check OK"))
