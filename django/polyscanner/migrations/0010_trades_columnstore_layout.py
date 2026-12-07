############################################################
#  [*] 0010 — trades columnstore layout
#
#  0004 segmented by address: with millions of wallets the
#  segments hold a handful of rows each and per-segment
#  overhead eats the ratio. Measured on 2M rows of the V2
#  era (the backfill must compress ~870M of them into the
#  disk that is left):
#
#    uncompressed                          770 MB
#    segmentby address,  orderby time      495 MB   1.6x
#    no segmentby, orderby condition_id,   188 MB   4.1x
#      time (+ bloom(address))
#
#  No segmentby and market-ordered batches: a market's fills
#  (and a transaction's matched orders) sit together, so the
#  per-batch dictionaries catch the repeated hashes and ids,
#  and market queries prune on the condition_id min/max. A
#  bloom filter on address keeps wallet lookups pruning batch
#  by batch. The setting applies to chunks compressed from
#  now on (per-chunk settings); older chunks keep 0004's
#  layout until recompressed.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0009_systemstate"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                ALTER TABLE trades SET (
                    timescaledb.compress,
                    timescaledb.compress_segmentby = '',
                    timescaledb.compress_orderby = 'condition_id, time',
                    timescaledb.compress_index = 'bloom(address)'
                );
            """,
            reverse_sql="""
                ALTER TABLE trades SET (
                    timescaledb.compress,
                    timescaledb.compress_segmentby = 'address',
                    timescaledb.compress_orderby = 'time',
                    timescaledb.compress_index = ''
                );
            """,
        ),
    ]
