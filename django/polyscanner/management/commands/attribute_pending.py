############################################################
#  [*] attribute_pending — patch fills of late-known markets
#
#    manage.py attribute_pending [--days 7]
#
#  Live fills of markets discovery had not seen yet are
#  written with condition_id NULL; this patches them from
#  MarketToken and feeds the patched rows to the analytics
#  hook in the same transaction (ingest/fills.py). Run by
#  cron every few minutes; the advisory lock skips a run
#  that would overlap a slow previous one.
############################################################


from django.core.management.base import BaseCommand
from django.db import connection, transaction

from polyscanner.ingest.fills import attribute_pending
from polyscanner.ingest.locks import advisory_lock








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Attribute chain fills written before their market was in the catalog"


    def add_arguments(self, parser):
        # Beyond the compression age (7 days) the UPDATE rewrites
        # compressed batches and waits out running compressions
        parser.add_argument("--days", type=int, default=7)


    def handle(self, *args, **opts):
        with advisory_lock("attribute_pending") as acquired:
            if not acquired:
                self.stdout.write("another attribute_pending is running — skipped")
                return
            with transaction.atomic(), connection.cursor() as cur:
                patched = attribute_pending(cur, days=opts["days"])
        self.stdout.write(f"patched {patched:,} fills")
