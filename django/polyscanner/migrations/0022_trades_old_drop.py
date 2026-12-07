############################################################
#  [*] 0022 — the old trades table goes
#
#  0021 gave the compact table the name trades and kept the
#  text-and-float one beside it as trades_old, with its
#  candles as market_candles_1h_old: the way back while the
#  new table proved itself (deploy T2, 2026-11-13). Nothing
#  reads or writes either any more, and every row of the old
#  table was proven present in the new one before the names
#  were swapped. This drops both — 157 GB of table and 6 GB
#  of candles on production.
#
#  The reverse builds the two again, EMPTY: the table in the
#  layout the migrations up to 0019 arrived at, the candles
#  with the definition of analytics 0019 (which is analytics
#  0002's). 0021's reverse renames them back, so a database
#  that migrates below 0021 — the migration tests do — gets
#  a trades table of the old shape to stand on. It does not
#  get the rows: on production this reverse is not a way
#  back, the fills live in the compact table only.
#
#  atomic = False: TimescaleDB refuses to create a continuous
#  aggregate inside a transaction block. The two drops
#  therefore commit one after the other, and each says IF
#  EXISTS so that a run which stopped between them can simply
#  be repeated. A drop that loses a deadlock to a refresh of
#  the old candles still in flight is tried again (drop_old).
############################################################


import time

from importlib import import_module

from django.db import migrations
from django.db.utils import OperationalError

# A drop cancelled by a deadlock is tried this many times in
# all, PAUSE seconds apart; DEADLOCK is its SQLSTATE
ATTEMPTS = 5
PAUSE = 2
DEADLOCK = "40P01"


DROP_SQL = [
    "DROP MATERIALIZED VIEW IF EXISTS market_candles_1h_old",
    "DROP TABLE IF EXISTS trades_old",
]

# The old layout, as 0004 to 0019 left it: the hash and the
# addresses as text, the amounts as doubles, bloom filter on
# the address
OLD_TABLE_SQL = """
    CREATE TABLE trades_old (
        time            timestamptz NOT NULL,
        block_number    bigint NOT NULL,
        tx_hash         text NOT NULL,
        log_index       integer NOT NULL,
        address         text NOT NULL,
        role            text NOT NULL,
        direction       text NOT NULL,
        usd_amount      double precision,
        token_amount    double precision,
        price           double precision,
        condition_id    text,
        nonusdc_side    text,
        token_id        numeric(78, 0),
        counterparty    text,
        fee             double precision,
        exchange        smallint,
        source          smallint
    );
    SELECT create_hypertable('trades_old', 'time', chunk_time_interval => INTERVAL '7 days');
    ALTER TABLE trades_old SET (
        timescaledb.compress,
        timescaledb.compress_segmentby = '',
        timescaledb.compress_orderby = 'condition_id, time',
        timescaledb.compress_index = 'bloom(address)'
    );
    CREATE INDEX trades_old_condition_time_idx ON trades_old (condition_id, time DESC)
        WHERE condition_id IS NOT NULL;
    CREATE INDEX trades_old_unattributed_idx ON trades_old (token_id) WHERE condition_id IS NULL;
"""

# The candles' definition is written once, in analytics
# 0019; here it is read over the old table, under the old
# view's name (the longer name first: the view's holds the
# table's)
OLD_CANDLES_SQL = (import_module("analytics.migrations.0019_candles_compact_build").BUILD_SQL
                   .replace("market_candles_1h_compact", "market_candles_1h_old")
                   .replace("trades_compact", "trades_old"))








############################################################
# drop_old
############################################################
#
# The two drops, each tried again when it loses a deadlock.
# Dropping the candles locks the old table first and the
# view's materialization after it; a refresh of that view
# takes the two the other way round. 0021 removed the view's
# refresh policy, but a refresh that had already started
# runs to its end, and when the drop meets one PostgreSQL
# cancels the drop. The refresh then finishes within
# moments and the drop, repeated, goes through. The
# migration tests meet this — 0021's reverse starts such a
# refresh a few milliseconds before they migrate forward
# again; on production the old view's last refresh ended
# with the swap. Any other error, and a deadlock on the last
# attempt, is raised as it is.
#
# Used by:
#   - Migration (below), forwards
#   - polyscanner/tests/test_migrations.py
############################################################

def drop_old(apps, schema_editor):
    for statement in DROP_SQL:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                schema_editor.execute(statement)
                break
            except OperationalError as exc:
                if getattr(exc.__cause__, "pgcode", None) != DEADLOCK or attempt == ATTEMPTS:
                    raise
                time.sleep(PAUSE)








############################################################
# build_old
############################################################
#
# The old table and its candles again, empty: the table
# with everything on it in one call, then the view in a
# call of its own, outside any transaction.
#
# Used by:
#   - Migration (below), backwards
############################################################

def build_old(apps, schema_editor):
    schema_editor.execute(OLD_TABLE_SQL, params=None)
    schema_editor.execute(OLD_CANDLES_SQL, params=None)








class Migration(migrations.Migration):

    atomic = False

    dependencies = [
        ("polyscanner", "0021_trades_compact_switch"),
    ]

    operations = [
        migrations.RunPython(drop_old, reverse_code=build_old),
    ]
