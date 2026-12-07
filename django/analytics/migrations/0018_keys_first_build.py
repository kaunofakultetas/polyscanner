############################################################
#  [*] 0018 — the aggregates again, keys first, in key order
#
#  Each table 0017 set aside comes back under its own name
#  with its columns in the order its model declares them —
#  the key first, frozen in ORDER — and its rows in
#  primary-key order. 0015 left WalletMarket's rows roughly
#  in market order, so a wallet page read one heap page per
#  market; now one wallet's rows sit side by side (until
#  updates move them: an updated row goes where there is
#  room). Built the way 0015 built them, in this
#  migration's one transaction:
#
#    1. the table: Django's own DDL per column (column_sql),
#       the key columns first, the model's CHECKs inline —
#       no primary key and no foreign key during the load.
#       Its NOT NULLs take their plain names, which 0017
#       set aside with the old tables (0015, building
#       beside *_old tables that kept theirs, had to call
#       its own *_not_null1)
#    2. the rows: a second connection (REPEATABLE READ,
#       read-only) COPYs the old table out in binary, sorted
#       by the key; this transaction COPYs them in WITH
#       FREEZE (no hint-bit or freeze rewrites of the pages
#       later); the generated usd_vol is computed again
#    3. the check: row counts and the sums of the money
#       columns equal the old table's (to a scale of their
#       absolute values: the same rows summed in another
#       order) — any difference raises and rolls back whole
#    4. the primary key (built over sorted rows), Django's
#       indexes and foreign keys, ANALYZE; the old table
#       dropped
#
#  Needs the disk for one more copy of WalletMarket (77 GB)
#  plus its sort (~60 GB of temp files): run after deploy
#  D2b freed the old aggregates. On production in a window
#  with ingestion stopped and wal_level minimal (~1–1½ h).
#  The reverse sets the tables aside again (for 0017's
#  reverse to rename back): their columns stay keys first.
#  tests/test_rekey_migrations.py runs it over data.
############################################################


import os
import threading
from importlib import import_module

import psycopg2
from django.db import migrations


MODELS = ["WalletMarket", "MarketStats", "MarketSignal", "WalletStats", "WalletInformed", "WalletMarkout"]

SUFFIX = "_keys_last"

# 0017's renames, run again by the reverse
SET_ASIDE_SQL = import_module("analytics.migrations.0017_keys_first_set_aside").SET_ASIDE_SQL

# Both sides of each stream: the id maps are gone, but the
# sort of WalletMarket's 357M rows spills its temp files —
# room for them
SETTINGS = ("SET LOCAL work_mem = '1GB'", "SET LOCAL maintenance_work_mem = '2GB'",
            "SET LOCAL max_parallel_workers_per_gather = 0", "SET LOCAL temp_file_limit = '100GB'")

# Each table's columns in the order its model declares them
# (2026-11-04), the key first — frozen here, so the
# migration builds the same tables whatever the models
# become
ORDER = {
    "WalletMarket": ["wallet_id", "market_id", "n_trades", "n_maker", "usd_vol", "usd_maker", "usd_buy", "usd_sell",
                     "cash", "tok1", "usd_long1", "usd_short1", "tok_long1", "tok_short1", "ptok_long1",
                     "ptok_short1", "first_at", "last_at"],
    "MarketStats": ["market_id", "category", "n_fills", "n_rows", "volume_usd", "first_at", "last_at", "last_price1",
                    "updated_at"],
    "MarketSignal": ["market_id", "n_long", "n_short", "net_tokens", "net_usd_open", "net_usd_24h", "taker_usd_24h",
                     "bottom_usd_24h", "usd_all_24h", "last_price1", "last_at", "computed_at"],
    "WalletStats": ["wallet_id", "n_markets", "n_resolved", "n_trades", "usd_vol", "maker_share", "pnl_resolved",
                    "usd_buy_resolved", "roi", "win_rate", "top_category", "updown_share", "first_at", "last_at",
                    "archetype", "skill_score", "skill_tier", "skill_score_ud", "skill_tier_ud", "informed_score",
                    "informed_score_ud", "details", "updated_at"],
    "WalletInformed": ["wallet_id", "updown", "markets", "fills", "sx", "sxx"],
    "WalletMarkout": ["market_id", "wallet_id", "n", "mo_sum"],
}

# The columns whose sums the check compares, per model (the
# row count is compared for every table)
SUMS = {
    "WalletMarket": ["cash", "tok1", "usd_buy", "usd_sell", "n_trades"],
    "MarketStats": ["volume_usd", "n_fills"],
    "MarketSignal": ["net_tokens", "n_long"],
    "WalletStats": ["usd_vol", "n_trades"],
    "WalletInformed": ["sx", "fills"],
    "WalletMarkout": ["mo_sum", "n"],
}








############################################################
# keys_first_sql
############################################################
#
# The CREATE TABLE of `model` with its columns in ORDER —
# its key first — each column as the schema editor would
# define it, the model's constraints inline (its CHECKs) and
# no foreign key (the schema editor's column_sql leaves them
# out). Returns the SQL, its params and the columns the COPY
# writes (every column but a generated one).
#
# Used by:
#   - build (below)
############################################################

def keys_first_sql(model, schema_editor):
    quote = schema_editor.quote_name
    by_column = {field.column: field for field in model._meta.local_concrete_fields if field.column}
    if sorted(by_column) != sorted(ORDER[model.__name__]):
        raise RuntimeError(f"{model.__name__}: its columns are not the {len(ORDER[model.__name__])} this migration orders")
    fields = [by_column[column] for column in ORDER[model.__name__]]
    definitions, params, copied = [], [], []
    for field in fields:
        definition, field_params = schema_editor.column_sql(model, field)
        definitions.append(f"{quote(field.column)} {definition}")
        params.extend(field_params or [])
        if not getattr(field, "generated", False):
            copied.append(field.column)
    for constraint in model._meta.constraints:
        definitions.append(constraint.constraint_sql(model, schema_editor))
    return f"CREATE TABLE {quote(model._meta.db_table)} ({', '.join(definitions)})", params, copied








############################################################
# stream
############################################################
#
# Rows of `source` into `table` through an OS pipe: a thread
# runs the reader connection's COPY (… ORDER BY the key) TO
# STDOUT into the pipe, this transaction's COPY … FROM STDIN
# WITH FREEZE drains it (FREEZE needs the table created in
# the copying transaction — which is why the reader cannot
# be this connection). Should the writer fail, closing its
# end makes the reader's next write fail, so the thread
# always ends; a reader failure is raised after the
# writer's.
#
# Used by:
#   - build (below)
############################################################

def stream(schema_editor, source, table, columns, keys):
    connection = schema_editor.connection
    select = f"SELECT {', '.join(columns)} FROM {source} ORDER BY {', '.join(keys)}"
    reader = psycopg2.connect(**connection.get_connection_params())
    try:
        reader.set_session(isolation_level="REPEATABLE READ", readonly=True)
        rfd, wfd = os.pipe()
        failures = []

        def produce():
            try:
                with os.fdopen(wfd, "wb") as sink, reader.cursor() as cur:
                    for setting in SETTINGS:
                        cur.execute(setting)
                    cur.copy_expert(f"COPY ({select}) TO STDOUT (FORMAT binary)", sink)
            except BaseException as error:
                failures.append(error)

        thread = threading.Thread(target=produce, name=f"{table}-reader", daemon=True)
        thread.start()
        try:
            with os.fdopen(rfd, "rb") as sink, connection.cursor() as cur:
                cur.copy_expert(f"COPY {table} ({', '.join(columns)}) FROM STDIN (FORMAT binary, FREEZE)", sink)
        finally:
            thread.join()
        if failures:
            raise failures[0]
    finally:
        reader.close()








############################################################
# build / set_aside_again
############################################################
#
# The forward and reverse of this migration (the file
# header tells the steps). `apps` is the state after 0017,
# whose models are the rekeyed ones.
#
# Used by:
#   - Migration.operations (below)
############################################################

def build(apps, schema_editor):
    with schema_editor.connection.cursor() as cur:
        for setting in SETTINGS:
            cur.execute(setting)

    for name in MODELS:
        model = apps.get_model("analytics", name)
        table = model._meta.db_table
        old = table + SUFFIX
        keys = [field.column for field in model._meta.pk_fields]


        # STEP 1: the bare table, keys first, its inline
        # primary key (a one-to-one key's) dropped while empty
        # ====================================================
        sql, params, columns = keys_first_sql(model, schema_editor)
        schema_editor.execute(sql, params or None)
        schema_editor.execute(f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{table}_pkey"')


        # STEP 2: the rows in key order, and the check against
        # the old table
        # ====================================================
        stream(schema_editor, old, table, columns, keys)
        sums = SUMS[name]
        compare = " OR ".join(
            f"abs(a.s{i} - b.s{i}) > 1e-9 * (a.m{i} + 1)" for i in range(len(sums)))
        with schema_editor.connection.cursor() as cur:
            cur.execute(f"""
                SELECT count(*) FROM
                    (SELECT count(*) AS n, {", ".join(f"sum({c}) AS s{i}, sum(abs({c})) AS m{i}"
                                                       for i, c in enumerate(sums))} FROM {old}) a,
                    (SELECT count(*) AS n, {", ".join(f"sum({c}) AS s{i}" for i, c in enumerate(sums))}
                     FROM {table}) b
                WHERE a.n <> b.n OR {compare}
            """)
            differences = cur.fetchone()[0]
        if differences:
            raise RuntimeError(f"{table}: its keys-first copy differs from {old} — rolled back")


        # STEP 3: the key, the indexes, the foreign keys,
        # statistics; the old table goes
        # ===============================================
        quoted = ", ".join(schema_editor.quote_name(key) for key in keys)
        schema_editor.execute(f'ALTER TABLE "{table}" ADD CONSTRAINT "{table}_pkey" PRIMARY KEY ({quoted})')
        for statement in schema_editor._model_indexes_sql(model):
            schema_editor.execute(statement)
        for field in model._meta.local_fields:
            if field.remote_field and field.db_constraint:
                schema_editor.execute(schema_editor._create_fk_sql(model, field, "_fk_%(to_table)s_%(to_column)s"))
        schema_editor.execute(f'ANALYZE "{table}"')
        schema_editor.execute(f'DROP TABLE "{old}"')


def set_aside_again(apps, schema_editor):
    # params=None: the SQL's % are format()'s, not placeholders
    schema_editor.execute(SET_ASIDE_SQL, params=None)








class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0017_keys_first_set_aside"),
    ]

    operations = [
        migrations.RunPython(build, set_aside_again),
    ]
