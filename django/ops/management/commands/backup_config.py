############################################################
#  [*] backup_config — the state nothing else can rebuild
#
#    manage.py backup_config [--dir /backups] [--keep 14]
#
#  Daily cron job "backup_config": a compressed dumpdata of
#  the tables that exist nowhere but here — the GUI accounts
#  and their job switches, job history and audit log, the
#  ingestion ledger (which block ranges are done, the live
#  tails, the pause switches and heartbeats), the
#  reconciliation history, the analytics handover flag, the
#  calibration fits and the crypto up/down account registry
#  (whose learned labels took days of outcomes). Restore
#  with `manage.py loaddata <file>`.
#
#  Everything else is rebuilt from its source, just slower:
#  the V2-era trades from the chain (backfill), the catalog
#  by discovery, wallet stats and
#  the scanner by their nightly jobs, the research tables by
#  load_research, the Binance prices by ingest_reference.
#  The tape-era trades and the markets.parquet catalog rows
#  have no source left (the parquet files were deleted in
#  October 2026), and neither have the aggregates
#  (WalletMarket, MarketStats — their loader read the tape):
#  only a database backup keeps them.
#
#  /backups is _DATA/backups on the host. The newest --keep
#  files are kept, older ones deleted.
############################################################


from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

# app labels / app.Model names dumped
MODELS = [
    "ops",
    "polyscanner.ScanSegment",
    "polyscanner.SystemState",
    "polyscanner.IngestionCheck",
    "analytics.AnalyticsState",
    "analytics.CalibrationFit",
    "updown.UpdownAccount",
]








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Back up the accounts, job settings, audit log, ingestion ledger and up/down registry"


    def add_arguments(self, parser):
        parser.add_argument("--dir", default="/backups")
        parser.add_argument("--keep", type=int, default=14)


    def handle(self, *args, **opts):
        folder = Path(opts["dir"])
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"config-{timezone.localtime():%Y-%m-%d-%H%M}.json.gz"
        call_command("dumpdata", *MODELS, indent=None, output=str(path), verbosity=0)

        dumps = sorted(folder.glob("config-*.json.gz"))
        for old in dumps[:-opts["keep"]] if opts["keep"] > 0 else []:
            old.unlink()
        self.stdout.write(f"{path.name}: {path.stat().st_size / 1e6:.1f} MB ({min(len(dumps), opts['keep'])} kept)")
