############################################################
#  [*] 0019 — the hourly candles over the compact trades
#
#  market_candles_1h is a continuous aggregate, bound to the
#  hypertable it was created on: it cannot follow the rows
#  to trades_compact (polyscanner 0020). This creates its
#  twin over the compact table — the same definition, the
#  same real-time mode — empty and without a refresh policy,
#  as market_candles_1h_compact. The compact_trades command
#  materializes each range it copies, and polyscanner 0021
#  swaps the two views' names with the tables' and gives
#  this one the policy.
#
#  atomic = False: TimescaleDB refuses to create a
#  continuous aggregate inside a transaction block.
############################################################


from django.db import migrations


BUILD_SQL = """
    CREATE MATERIALIZED VIEW market_candles_1h_compact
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
    FROM trades_compact
    WHERE role = 'maker' AND condition_id IS NOT NULL
    GROUP BY bucket, condition_id
    WITH NO DATA;
"""








class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ("analytics", "0018_keys_first_build"),
        ("polyscanner", "0020_trades_compact_build"),
    ]

    operations = [
        migrations.RunSQL(sql=BUILD_SQL, reverse_sql="DROP MATERIALIZED VIEW IF EXISTS market_candles_1h_compact;"),
    ]
