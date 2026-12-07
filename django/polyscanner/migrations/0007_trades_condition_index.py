############################################################
#  [*] 0007 — trades by market: (condition_id, time DESC)
#
#  Market-level reads of the UNCOMPRESSED chunks — the API's
#  recent-fills window and the real-time branch of
#  market_candles_1h — otherwise seq-scan the live chunk,
#  which grows ~5M rows a day (EXPLAIN on production, API
#  build report). Compressed chunks keep no btree entries;
#  TimescaleDB builds this only on uncompressed data.
#
#  transaction_per_chunk builds chunk by chunk, each in its
#  own transaction, so ingestion only waits while ITS chunk
#  is being indexed — and that option cannot run inside a
#  transaction block, hence atomic = False. Partial on
#  condition_id IS NOT NULL: unattributed fills are never
#  read by market.
#
#  The (address, time) twin is deliberately NOT created yet:
#  it would tax every backfill COPY, and wallet history is
#  read market by market through this very index (and the
#  market-ordered columnstore of 0010 — analytics/api/
#  trades.wallet_trades_page). It would only speed up the
#  address-scan fallback; if wanted, add it once the
#  backfill is done (only the live weeks are uncompressed
#  then).
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ("polyscanner", "0006_ingestion_check"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                CREATE INDEX IF NOT EXISTS trades_condition_time_idx
                ON trades (condition_id, time DESC)
                WITH (timescaledb.transaction_per_chunk)
                WHERE condition_id IS NOT NULL;
            """,
            reverse_sql="DROP INDEX IF EXISTS trades_condition_time_idx;",
        ),
    ]
