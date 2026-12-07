############################################################
#  [*] 0018 — one row per wallet
#
#  The wallet registry the aggregates are rekeyed onto
#  (analytics 0014): every address that WalletMarket,
#  WalletStats, WalletInformed or WalletMarkout names gets
#  its integer id, inserted in address order. WalletMarket
#  alone names every wallet that ever traded (the others are
#  built from it), but the union costs little more than its
#  own scan and leaves no orphan whatever the four held.
#
#  Its own migration, committed before analytics 0014 runs:
#  0014 streams the rekeyed rows through a second database
#  connection, which only sees committed ids. The fill reads
#  the 352M-row WalletMarket once (~5 min on production) —
#  in a window with ingestion stopped, so no wallet appears
#  between this commit and 0014. The reverse drops the table.
############################################################


from django.db import migrations, models


FILL_SQL = """
    SET LOCAL work_mem = '1GB';
    SET LOCAL max_parallel_workers_per_gather = 0;
    INSERT INTO polyscanner_wallet (address)
    SELECT address FROM (
        SELECT address FROM analytics_walletmarket
        UNION SELECT address FROM analytics_walletstats
        UNION SELECT address FROM analytics_walletinformed
        UNION SELECT address FROM analytics_walletmarkout
    ) a
    ORDER BY address;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0017_systemstate_account"),
        ("analytics", "0013_remove_marketsignal_category"),
    ]

    operations = [
        migrations.CreateModel(
            name="Wallet",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("address", models.CharField(max_length=42)),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("address",), name="wallet_address_key"),
                    models.CheckConstraint(condition=models.Q(("address__regex", "^0x[0-9a-f]{40}$")),
                                           name="wallet_address_valid"),
                ],
            },
        ),
        migrations.RunSQL(sql=FILL_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
