############################################################
#  [*] 0004 — crypto-resolver markets by creation block
#
#  identify_updown asks every 5 minutes for the crypto-
#  resolver markets that have no UpdownWindow yet, newest
#  creation block first. polyscanner_market (2.3M rows,
#  3.6 GB heap) has no index on oracle or created_block, so
#  that is a sequential scan of > 20 s under load. This
#  partial index holds only the resolver's markets
#  (~3,100 a day), covering condition_id, so the anti-join
#  is an index-only walk from the newest block down.
#
#  It indexes a table of the polyscanner app from here on
#  purpose: the one integration point this app needs in the
#  catalog, added without touching polyscanner's migration
#  chain (other work lands there). Django manages no model
#  field for it. CONCURRENTLY never blocks the discovery
#  writers (it waits for older transactions instead), and
#  cannot run in a transaction block — atomic = False.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ("updown", "0003_reference_klines"),
        ("polyscanner", "0010_trades_columnstore_layout"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                CREATE INDEX CONCURRENTLY IF NOT EXISTS updown_market_crypto_block
                ON polyscanner_market (created_block DESC) INCLUDE (condition_id)
                WHERE oracle = '0x58e1745bedda7312c4cddb72618923da1b90efde' AND created_block IS NOT NULL;
            """,
            reverse_sql="DROP INDEX CONCURRENTLY IF EXISTS updown_market_crypto_block;",
        ),
    ]
