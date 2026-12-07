############################################################
#  [*] 0021 — the compact trades take the name
#
#  The compact_trades command (in the tree between 0020's
#  deploy and this one's) has copied every row of trades
#  into trades_compact and materialized the candles' twin
#  (analytics 0019). This swaps the names, in one
#  transaction:
#
#    trades              → trades_old
#    trades_compact      → trades
#    market_candles_1h          → market_candles_1h_old
#    market_candles_1h_compact  → market_candles_1h
#
#  and with the tables every name the new one takes: the
#  indexes and the NOT NULL constraints (PostgreSQL 18 names
#  those; the chunks follow their hypertable's). The policies
#  move too: the candles' refresh policy from the old view to
#  the new, and the compression policy from the old table to
#  the new one where the old one has it — a database built
#  from the migrations has none (production's was registered
#  by the tape loader), and gets none here.
#
#  The renames need every chunk's exclusive lock; the swap
#  waits two minutes for them at most, then fails whole.
#
#  The old table and view stay, untouched and unwritten,
#  until a later migration drops them: the way back is the
#  reverse of this one, for as long as nothing has been
#  written to the new table that the old one lacks. The
#  deploy runs this with the writers stopped and the copy
#  verified; on an empty database it renames two empty
#  tables.
############################################################


from django.db import migrations


# Every index and NOT NULL constraint of the table {table}
# renamed, its leading {prefix} replaced by {name}, then the
# table itself to {name}
_RENAME = """
    FOR i IN SELECT c.relname FROM pg_index x JOIN pg_class c ON c.oid = x.indexrelid
             WHERE x.indrelid = '{table}'::regclass AND c.relname LIKE '{prefix}\\_%' LOOP
        EXECUTE format('ALTER INDEX %I RENAME TO %I', i, '{name}' || substr(i, {cut}));
    END LOOP;
    FOR i IN SELECT conname FROM pg_constraint
             WHERE conrelid = '{table}'::regclass AND contype = 'n' AND conname LIKE '{prefix}\\_%' LOOP
        EXECUTE format('ALTER TABLE {table} RENAME CONSTRAINT %I TO %I', i, '{name}' || substr(i, {cut}));
    END LOOP;
    ALTER TABLE {table} RENAME TO {name};
"""


def _rename(table, prefix, name):
    return _RENAME.format(table=table, prefix=prefix, name=name, cut=len(prefix) + 1)


# The renames take every chunk's lock exclusively: rather
# than queue behind a long reader with every later query
# behind them, the swap gives up after two minutes and
# changes nothing (the transaction's setting, gone with it)
_LOCK_TIMEOUT = "PERFORM set_config('lock_timeout', '120s', true);"

_CANDLES_POLICY = """
    PERFORM add_continuous_aggregate_policy('market_candles_1h',
        start_offset => INTERVAL '3 days',
        end_offset => INTERVAL '1 hour',
        schedule_interval => INTERVAL '15 minutes');
"""

_COMPRESSION_POLICY = """
    compresses := EXISTS (SELECT 1 FROM timescaledb_information.jobs
                          WHERE hypertable_name = 'trades' AND proc_name = 'policy_compression');
    PERFORM remove_compression_policy('trades', if_exists => true);
"""

_COMPRESSION_POLICY_BACK = """
    IF compresses THEN
        PERFORM add_compression_policy('trades', compress_after => INTERVAL '7 days',
                                       schedule_interval => INTERVAL '12 hours');
    END IF;
"""

SWITCH_SQL = f"""
    DO $$
    DECLARE i text; compresses boolean;
    BEGIN
        {_LOCK_TIMEOUT}
        PERFORM remove_continuous_aggregate_policy('market_candles_1h', if_exists => true);
        ALTER MATERIALIZED VIEW market_candles_1h RENAME TO market_candles_1h_old;
        {_COMPRESSION_POLICY}
        {_rename('trades', 'trades', 'trades_old')}
        {_rename('trades_compact', 'trades_compact', 'trades')}
        ALTER MATERIALIZED VIEW market_candles_1h_compact RENAME TO market_candles_1h;
        {_CANDLES_POLICY}
        {_COMPRESSION_POLICY_BACK}
    END $$;
"""

BACK_SQL = f"""
    DO $$
    DECLARE i text; compresses boolean;
    BEGIN
        {_LOCK_TIMEOUT}
        PERFORM remove_continuous_aggregate_policy('market_candles_1h', if_exists => true);
        ALTER MATERIALIZED VIEW market_candles_1h RENAME TO market_candles_1h_compact;
        {_COMPRESSION_POLICY}
        {_rename('trades', 'trades', 'trades_compact')}
        {_rename('trades_old', 'trades_old', 'trades')}
        ALTER MATERIALIZED VIEW market_candles_1h_old RENAME TO market_candles_1h;
        {_CANDLES_POLICY}
        {_COMPRESSION_POLICY_BACK}
    END $$;
"""








class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0020_trades_compact_build"),
        ("analytics", "0019_candles_compact_build"),
    ]

    operations = [
        migrations.RunSQL(sql=[SWITCH_SQL], reverse_sql=[BACK_SQL]),
    ]
