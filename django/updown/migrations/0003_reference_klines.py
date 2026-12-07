############################################################
#  [*] 0003 — Binance reference prices: 1 s klines + 1 m view
#
#  reference_kline_1s: one row per symbol per second, `time`
#  = the kline's open second (the bar [time, time + 1 s)),
#  written by the polyscanner-reference daemon (ingest_
#  reference): spot 1 s klines, and for HYPE (no Binance
#  spot pair) the USD-M perpetual's per-second last price.
#  1-day chunks, a unique (symbol, time) index for the
#  idempotent upserts (live stream and REST gap repair
#  overlap), columnstore segmented by symbol.
#
#  Sized on real data (6 symbols × 3 April days of Binance
#  1 s klines, compressed in a throwaway TimescaleDB 2.30):
#  every second present; 17.9 bytes/row with a float8
#  volume, of which the volume alone is 6.7 — stored as
#  `real` instead: 14.9 bytes/row → 8 symbols ≈ 10.3 MB/day
#  ≈ 3.8 GB/year. Compressed after 2 days, dropped after 180
#  days: ≈ 1.9 GB steady state (+ ~0.3 GB for the 2 raw
#  days) — well under the 5 GB/year target on a tight disk,
#  and still 2× the research's 3-month refit window.
#
#  reference_kline_1m: the 1-minute view the σ estimators
#  read (FV P3: 1 m log returns of closed minutes), a
#  continuous aggregate over the 1 s rows — real-time mode
#  serves the unmaterialized minutes from the raw table,
#  the policy materializes the last day every 5 minutes
#  (start_offset stays below the raw retention, so dropped
#  raw chunks never erase materialized minutes: the 1 m
#  history outlives the 1 s one). Compressed after 7 days
#  (~12k rows a day).
#
#  atomic = False: TimescaleDB refuses to create a
#  continuous aggregate inside a transaction block.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ("updown", "0002_registry_seed"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                CREATE TABLE reference_kline_1s (
                    symbol  text NOT NULL,
                    time    timestamptz NOT NULL,
                    open    double precision NOT NULL,
                    high    double precision NOT NULL,
                    low     double precision NOT NULL,
                    close   double precision NOT NULL,
                    volume  real
                );
                SELECT create_hypertable('reference_kline_1s', 'time', chunk_time_interval => INTERVAL '1 day');
                CREATE UNIQUE INDEX reference_kline_1s_symbol_time ON reference_kline_1s (symbol, time DESC);
                ALTER TABLE reference_kline_1s SET (
                    timescaledb.compress,
                    timescaledb.compress_segmentby = 'symbol',
                    timescaledb.compress_orderby = 'time DESC'
                );
                SELECT add_compression_policy('reference_kline_1s', compress_after => INTERVAL '2 days');
                SELECT add_retention_policy('reference_kline_1s', drop_after => INTERVAL '180 days');
            """,
            reverse_sql="DROP TABLE IF EXISTS reference_kline_1s;",
        ),
        migrations.RunSQL(
            sql="""
                CREATE MATERIALIZED VIEW reference_kline_1m
                WITH (timescaledb.continuous, timescaledb.materialized_only = false) AS
                SELECT
                    symbol,
                    time_bucket(INTERVAL '1 minute', time) AS bucket,
                    first(open, time) AS open,
                    max(high) AS high,
                    min(low) AS low,
                    last(close, time) AS close,
                    sum(volume) AS volume,
                    count(*) AS seconds
                FROM reference_kline_1s
                GROUP BY symbol, time_bucket(INTERVAL '1 minute', time)
                WITH NO DATA;
            """,
            reverse_sql="DROP MATERIALIZED VIEW IF EXISTS reference_kline_1m;",
        ),
        migrations.RunSQL(
            sql="""
                SELECT add_continuous_aggregate_policy('reference_kline_1m',
                    start_offset => INTERVAL '1 day',
                    end_offset => INTERVAL '1 minute',
                    schedule_interval => INTERVAL '5 minutes');
                ALTER MATERIALIZED VIEW reference_kline_1m SET (timescaledb.compress = true);
                SELECT add_compression_policy('reference_kline_1m', compress_after => INTERVAL '7 days');
            """,
            reverse_sql="""
                SELECT remove_compression_policy('reference_kline_1m', if_exists => true);
                SELECT remove_continuous_aggregate_policy('reference_kline_1m', if_exists => true);
            """,
        ),
    ]
