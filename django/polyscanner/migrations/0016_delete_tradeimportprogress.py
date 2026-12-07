############################################################
#  [*] 0016 — the tape loader's ledger goes with the tape
#
#  polyscanner_tradeimportprogress recorded which row groups
#  of users.parquet import_trades had loaded into trades.
#  The parquet files were deleted in October 2026 and the
#  importers with them, so the ledger can never be read
#  again; the deploy script keeps a CSV of its 1,224 rows in
#  _DATA/backups before this drops the table. The reverse
#  recreates it empty.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0015_catalog_nulls_and_keys"),
    ]

    operations = [
        migrations.DeleteModel(
            name="TradeImportProgress",
        ),
    ]
