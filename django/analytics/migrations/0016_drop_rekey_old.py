############################################################
#  [*] 0016 — the aggregates' old tables go
#
#  analytics 0014 set the six address-keyed tables aside as
#  *_old and 0015 rebuilt them on integer keys, a per-market
#  parity check passing before they went live (deploy D2,
#  2026-11-03). With the new tables trusted — the ingestion
#  hook, every cron job and the nightly rebuild ran on them —
#  the old ones are dropped: 223 GB on production, the old
#  WalletMarket alone 214 GB. Nothing reads them. The
#  reverse leaves them dropped; 0014's reverse creates them
#  again, empty, should a migration go back past it.
############################################################


from importlib import import_module

from django.db import migrations


TABLES = import_module("analytics.migrations.0014_rekey_set_aside").TABLES

DROP_SQL = "DROP TABLE " + ", ".join(f"{table}_old" for table in TABLES)


class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0015_rekey_build"),
    ]

    operations = [
        migrations.RunSQL(sql=DROP_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
