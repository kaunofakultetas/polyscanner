############################################################
#  [*] 0004 — the trades hypertable, hand-written DDL
#
#  The Trade model is managed=False, so 0003 only recorded
#  its state; this migration creates the real table and
#  turns it into a TimescaleDB hypertable: 7-day chunks
#  (the tape spans ~3.5 years → ~190 chunks), columnstore
#  settings segmented by address (wallet queries stay fast
#  on compressed chunks without btree indexes) and ordered
#  by time. Compression of individual chunks happens in
#  the import_trades loader (rolling, to keep the on-disk
#  footprint down during the bulk load) and via the policy
#  it registers at the end.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0003_trade_tradeimportprogress"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                CREATE TABLE trades (
                    time          timestamptz NOT NULL,
                    block_number  bigint NOT NULL,
                    tx_hash       text NOT NULL,
                    log_index     integer NOT NULL,
                    address       text NOT NULL,
                    role          text NOT NULL,
                    direction     text NOT NULL,
                    usd_amount    double precision,
                    token_amount  double precision,
                    price         double precision,
                    market_id     text,
                    condition_id  text,
                    event_id      text,
                    nonusdc_side  text
                );
                SELECT create_hypertable('trades', 'time', chunk_time_interval => INTERVAL '7 days');
                ALTER TABLE trades SET (
                    timescaledb.compress,
                    timescaledb.compress_segmentby = 'address',
                    timescaledb.compress_orderby = 'time'
                );
            """,
            reverse_sql="DROP TABLE trades;",
        ),
    ]
