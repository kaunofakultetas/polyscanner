############################################################
#  [*] 0002 — the handover flag and the hourly candles
#
#  - the aggregates_ready flag row (OFF: the ingestion hook
#    is a no-op until bootstrap_analytics hands over)
#  - market_candles_1h: a TimescaleDB continuous aggregate
#    over the maker fills of trades (one row per market per
#    hour, token1-equivalent OHLC, VWAP, volume, fill count).
#    Real-time mode (materialized_only = false) serves the
#    newest hours straight from the hypertable, and the
#    refresh policy materializes the last 3 days every 15
#    minutes. History and backfilled ranges fall outside
#    that window: refresh_candles (analytics command)
#    materializes them explicitly.
#
#  atomic = False: TimescaleDB refuses to create a
#  continuous aggregate inside a transaction block.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ("analytics", "0001_initial"),
        ("polyscanner", "0005_production_schema"),
    ]

    operations = [
        migrations.RunSQL(
            sql="INSERT INTO analytics_analyticsstate (name, enabled, value, updated_at) "
                "VALUES ('aggregates_ready', false, '', now()) ON CONFLICT (name) DO NOTHING;",
            reverse_sql="DELETE FROM analytics_analyticsstate WHERE name = 'aggregates_ready';",
        ),
        migrations.RunSQL(
            sql="""
                CREATE MATERIALIZED VIEW market_candles_1h
                WITH (timescaledb.continuous, timescaledb.materialized_only = false) AS
                SELECT
                    time_bucket(INTERVAL '1 hour', time) AS bucket,
                    condition_id,
                    first(CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END, time) AS open1,
                    max(CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END) AS high1,
                    min(CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END) AS low1,
                    last(CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END, time) AS close1,
                    sum((CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END) * token_amount)
                        / nullif(sum(token_amount), 0) AS vwap1,
                    sum(usd_amount) AS volume_usd,
                    count(*) AS n_fills
                FROM trades
                WHERE role = 'maker' AND condition_id IS NOT NULL
                GROUP BY bucket, condition_id
                WITH NO DATA;
            """,
            reverse_sql="DROP MATERIALIZED VIEW IF EXISTS market_candles_1h;",
        ),
        migrations.RunSQL(
            sql="""
                SELECT add_continuous_aggregate_policy('market_candles_1h',
                    start_offset => INTERVAL '3 days',
                    end_offset => INTERVAL '1 hour',
                    schedule_interval => INTERVAL '15 minutes');
            """,
            reverse_sql="SELECT remove_continuous_aggregate_policy('market_candles_1h', if_exists => true);",
        ),
    ]
