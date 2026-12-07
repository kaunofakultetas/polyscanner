############################################################
#  [*] list_traded_markets — catalog markets proven by fills
#
#    manage.py list_traded_markets [--days 7] [--min-age 10]
#                                  [--limit 50] [--receipts 5]
#
#  Fills on a token the catalog lacks stay unattributed: the
#  V2 exchanges register no tokens (ingest/listing.py). This
#  lists the markets behind the most-traded such tokens of
#  the last --days — fills at least --min-age minutes old,
#  since the live tail lists a known oracle's market before
#  its first fill anyway — then patches the last 7 days'
#  fills like attribute_pending (under its lock, skipped
#  while a run of it holds that). Cron every 15 minutes; a
#  manual run with a long --days and --limit lists the
#  history, whose fills older than 7 days are then
#  repair_attribution's. RPC only when there are tokens to
#  prove; an unproven token is tried again on the next run,
#  with its newest fills. The advisory lock skips a run that
#  would overlap another (a manual history run, a slow one).
############################################################


from datetime import datetime, timedelta, timezone

from django.core.management.base import BaseCommand
from django.db import connection, transaction

from polyscanner.ingest.fills import attribute_pending
from polyscanner.ingest.listing import candidates, list_tokens
from polyscanner.ingest.locks import advisory_lock
from polyscanner.ingest.rpc import PolygonRpc








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "List the markets behind fills on tokens the catalog lacks (the V2 exchanges register none)"


    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=7)
        parser.add_argument("--min-age", type=int, default=10, help="minutes")
        parser.add_argument("--limit", type=int, default=50)
        parser.add_argument("--receipts", type=int, default=5)


    def handle(self, *args, **opts):
        with advisory_lock("list_traded_markets") as acquired:
            if not acquired:
                self.stdout.write("another list_traded_markets is running — skipped")
                return
            self.list_markets(opts)






    ############################################################
    # Command.list_markets
    ############################################################
    #
    # The run itself, under the command's lock.
    ############################################################

    def list_markets(self, opts):
        now = datetime.now(timezone.utc)

        # STEP 1: the tokens to prove
        # ===========================
        with connection.cursor() as cur:
            rows = candidates(cur, now - timedelta(days=opts["days"]), now - timedelta(minutes=opts["min_age"]),
                              opts["limit"])
        fills = sum(row[2] for row in rows)
        self.stdout.write(f"{len(rows):,} tokens without a market ({fills:,} fills, last {opts['days']} days)")


        # STEP 2: their markets, from a fill each
        # =======================================
        if rows:
            rpc = PolygonRpc()
            with connection.cursor() as cur:
                result = list_tokens(rpc, cur, rows, receipts=opts["receipts"])
            self.stdout.write(f"listed {len(result['listed']):,} markets, {rpc.calls:,} RPC calls")
            for kind in ("unproven", "conflicts"):
                if result[kind]:
                    shown = ", ".join(str(x)[:14] + "…" for x in result[kind][:5])
                    self.stdout.write(f"{kind}: {len(result[kind]):,} ({shown})")


        # STEP 3: their recent fills
        # ==========================
        with advisory_lock("attribute_pending") as acquired:
            if not acquired:
                self.stdout.write("attribute_pending is running — it patches the fills")
                return
            with transaction.atomic(), connection.cursor() as cur:
                patched = attribute_pending(cur)
        self.stdout.write(f"patched {patched:,} fills")
