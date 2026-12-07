############################################################
#  [*] 0015 — the aggregates rebuilt on integer keys
#
#  The six tables 0014 set aside come back under their own
#  names, keyed by the catalog's ids instead of hex text:
#
#    WalletMarket    (wallet_id, market_id) — 352M rows
#    MarketStats     market_id; '' category becomes NULL
#    MarketSignal    market_id
#    WalletStats     wallet_id (no foreign key: the nightly
#                    rebuild swaps the table); '' top
#                    category and skill tiers become NULL
#    WalletInformed  (wallet_id, updown)
#    WalletMarkout   (market_id, wallet_id)
#
#  Each table is built the same way, in this migration's one
#  transaction: Django's own CREATE TABLE for the new model,
#  its primary key dropped while the table is empty; the
#  rows copied from the *_old table through LEFT JOINs to
#  polyscanner_wallet and polyscanner_market into NOT NULL
#  key columns, so a row whose address or condition id the
#  catalog lacks fails the migration instead of vanishing;
#  then the parity check — per market for WalletMarket
#  (rows, usd_vol, cash, tok1), row counts and a sum for the
#  others — which raises (and rolls everything back) on any
#  difference; then the primary key, Django's indexes and
#  the foreign keys, built over the loaded table rather than
#  maintained row by row (a foreign key on WalletMarket
#  during the load would queue 352M deferred checks), then
#  ANALYZE.
#
#  WalletMarket is streamed: a second connection (REPEATABLE
#  READ, read-only) COPYs the joined rows out in binary, and
#  this transaction COPYs them into the table it just
#  created WITH FREEZE — written frozen, so no 80 GB
#  anti-wraparound pass follows. Both run with 1 GB of
#  work_mem so the two id maps hash in memory (3.3M wallets,
#  5.2M markets), and no parallel workers (their hashes live
#  in the container's 2 GB /dev/shm). The small tables are
#  copied by INSERT … SELECT in this connection.
#
#  On production this runs in a window with ingestion and
#  the scheduler stopped (~1–1.5 h). The reverse drops the
#  new tables; 0014's reverse then brings the old ones back.
#  tests/test_rekey_migrations.py runs both directions over
#  data.
############################################################


import os
import threading

import django.db.models.deletion
import django.db.models.expressions
import psycopg2
from django.db import migrations, models


# Build order: WalletMarket first (most of the time), the
# rest in any order
MODELS = ["WalletMarket", "MarketStats", "MarketSignal", "WalletStats", "WalletInformed", "WalletMarkout"]

# The per-connection settings of the build (both sides of
# the WalletMarket stream)
SETTINGS = ("SET LOCAL work_mem = '1GB'", "SET LOCAL maintenance_work_mem = '2GB'",
            "SET LOCAL max_parallel_workers_per_gather = 0", "SET LOCAL temp_file_limit = '40GB'")

_WM_COLUMNS = ["n_trades", "n_maker", "usd_maker", "usd_buy", "usd_sell", "cash", "tok1", "usd_long1", "usd_short1",
               "tok_long1", "tok_short1", "ptok_long1", "ptok_short1", "first_at", "last_at"]

_WS_COLUMNS = ["n_markets", "n_resolved", "n_trades", "usd_vol", "maker_share", "pnl_resolved", "usd_buy_resolved",
               "roi", "win_rate", "top_category", "updown_share", "first_at", "last_at", "archetype",
               "skill_score", "skill_tier", "skill_score_ud", "skill_tier_ud", "informed_score",
               "informed_score_ud", "details", "updated_at"]

# The wallet labels whose empty string meant "none": NULL now
_WS_LABELS = ("top_category", "skill_tier", "skill_tier_ud")

WALLET_MARKET_SELECT = f"""
    SELECT wl.id, m.id, {", ".join("w." + c for c in _WM_COLUMNS)}
    FROM analytics_walletmarket_old w
    LEFT JOIN polyscanner_wallet wl ON wl.address = w.address
    LEFT JOIN polyscanner_market m ON m.condition_id = w.condition_id
"""

INSERTS = {
    "MarketStats": """
        INSERT INTO analytics_marketstats (market_id, category, n_fills, n_rows, volume_usd, first_at, last_at,
                                           last_price1, updated_at)
        SELECT m.id, nullif(s.category, ''), s.n_fills, s.n_rows, s.volume_usd, s.first_at, s.last_at,
               s.last_price1, s.updated_at
        FROM analytics_marketstats_old s
        LEFT JOIN polyscanner_market m ON m.condition_id = s.condition_id
    """,
    "MarketSignal": """
        INSERT INTO analytics_marketsignal (market_id, n_long, n_short, net_tokens, net_usd_open, net_usd_24h,
                                            taker_usd_24h, bottom_usd_24h, usd_all_24h, last_price1, last_at,
                                            computed_at)
        SELECT m.id, s.n_long, s.n_short, s.net_tokens, s.net_usd_open, s.net_usd_24h, s.taker_usd_24h,
               s.bottom_usd_24h, s.usd_all_24h, s.last_price1, s.last_at, s.computed_at
        FROM analytics_marketsignal_old s
        LEFT JOIN polyscanner_market m ON m.condition_id = s.condition_id
    """,
    "WalletStats": f"""
        INSERT INTO analytics_walletstats (wallet_id, {", ".join(_WS_COLUMNS)})
        SELECT wl.id, {", ".join(f"nullif(s.{c}, '')" if c in _WS_LABELS else "s." + c for c in _WS_COLUMNS)}
        FROM analytics_walletstats_old s
        LEFT JOIN polyscanner_wallet wl ON wl.address = s.address
    """,
    "WalletInformed": """
        INSERT INTO analytics_walletinformed (wallet_id, updown, markets, fills, sx, sxx)
        SELECT wl.id, i.updown, i.markets, i.fills, i.sx, i.sxx
        FROM analytics_walletinformed_old i
        LEFT JOIN polyscanner_wallet wl ON wl.address = i.address
    """,
    "WalletMarkout": """
        INSERT INTO analytics_walletmarkout (market_id, wallet_id, n, mo_sum)
        SELECT m.id, wl.id, o.n, o.mo_sum
        FROM analytics_walletmarkout_old o
        LEFT JOIN polyscanner_market m ON m.condition_id = o.condition_id
        LEFT JOIN polyscanner_wallet wl ON wl.address = o.address
    """,
}

# Parity: each query returns the number of differences (0 =
# the new table holds exactly the old one's rows). Float
# sums are compared to a scale of their absolute values —
# the same rows summed in another order differ in the last
# digits, and usd_vol is now usd_buy + usd_sell, summed per
# row in another order than the hook's running total
PARITY = {
    "WalletMarket": """
        SELECT count(*) FROM (
            SELECT condition_id, count(*) AS n, sum(usd_vol) AS v, sum(abs(usd_vol)) AS av,
                   sum(cash) AS c, sum(abs(cash)) AS ac, sum(tok1) AS t, sum(abs(tok1)) AS at
            FROM analytics_walletmarket_old GROUP BY condition_id
        ) a FULL JOIN (
            SELECT m.condition_id, count(*) AS n, sum(w.usd_vol) AS v, sum(w.cash) AS c, sum(w.tok1) AS t
            FROM analytics_walletmarket w JOIN polyscanner_market m ON m.id = w.market_id
            GROUP BY m.condition_id
        ) b USING (condition_id)
        WHERE a.n IS DISTINCT FROM b.n
           OR abs(a.v - b.v) > 1e-9 * (a.av + 1)
           OR abs(a.c - b.c) > 1e-9 * (a.ac + 1)
           OR abs(a.t - b.t) > 1e-9 * (a.at + 1)
    """,
    "MarketStats": """
        SELECT (SELECT count(*) FROM analytics_marketstats_old) - (SELECT count(*) FROM analytics_marketstats)
             + CASE WHEN (SELECT sum(n_fills) FROM analytics_marketstats_old)
                         IS NOT DISTINCT FROM (SELECT sum(n_fills) FROM analytics_marketstats) THEN 0 ELSE 1 END
    """,
    "MarketSignal": """
        SELECT (SELECT count(*) FROM analytics_marketsignal_old) - (SELECT count(*) FROM analytics_marketsignal)
    """,
    "WalletStats": """
        SELECT (SELECT count(*) FROM analytics_walletstats_old) - (SELECT count(*) FROM analytics_walletstats)
             + CASE WHEN (SELECT sum(n_trades) FROM analytics_walletstats_old)
                         IS NOT DISTINCT FROM (SELECT sum(n_trades) FROM analytics_walletstats) THEN 0 ELSE 1 END
    """,
    "WalletInformed": """
        SELECT (SELECT count(*) FROM analytics_walletinformed_old) - (SELECT count(*) FROM analytics_walletinformed)
             + CASE WHEN (SELECT sum(fills) FROM analytics_walletinformed_old)
                         IS NOT DISTINCT FROM (SELECT sum(fills) FROM analytics_walletinformed) THEN 0 ELSE 1 END
    """,
    "WalletMarkout": """
        SELECT (SELECT count(*) FROM analytics_walletmarkout_old) - (SELECT count(*) FROM analytics_walletmarkout)
             + CASE WHEN (SELECT sum(n) FROM analytics_walletmarkout_old)
                         IS NOT DISTINCT FROM (SELECT sum(n) FROM analytics_walletmarkout) THEN 0 ELSE 1 END
    """,
}








############################################################
# stream_wallet_market
############################################################
#
# WalletMarket's rows from the old table into the new one
# through an OS pipe: a thread runs the reader connection's
# COPY … TO STDOUT into the pipe, this transaction's COPY …
# FROM STDIN WITH FREEZE drains it (FREEZE needs the table
# created in the copying transaction — which is why the
# reader cannot be this connection). Binary on both sides:
# the SELECT's column types are the new table's. Should the
# writer fail, closing its end makes the reader's next write
# fail, so the thread always ends; a reader failure is
# raised after the writer's (a cut stream also fails the
# COPY, and the parity check after it).
#
# Used by:
#   - build (below)
############################################################

def stream_wallet_market(schema_editor):
    connection = schema_editor.connection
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
                    cur.copy_expert(f"COPY ({WALLET_MARKET_SELECT}) TO STDOUT (FORMAT binary)", sink)
            except BaseException as error:
                failures.append(error)

        thread = threading.Thread(target=produce, name="walletmarket-reader", daemon=True)
        thread.start()
        try:
            with os.fdopen(rfd, "rb") as source, connection.cursor() as cur:
                cur.copy_expert(f"COPY analytics_walletmarket (wallet_id, market_id, {', '.join(_WM_COLUMNS)})"
                                f" FROM STDIN (FORMAT binary, FREEZE)", source)
        finally:
            thread.join()
        if failures:
            raise failures[0]
    finally:
        reader.close()








############################################################
# build / unbuild
############################################################
#
# The forward and reverse of the data half (the file header
# tells the steps). `apps` is the state after this
# migration's model changes, so each model is the rekeyed
# one; its DDL comes from the schema editor itself —
# table_sql for the table (the foreign keys it queues on
# deferred_sql are taken off and run after the load),
# _model_indexes_sql for the indexes — so the tables are
# exactly the ones Django would create.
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


        # STEP 1: the bare table — Django's DDL, its primary
        # key dropped while empty, its foreign keys held back
        # ===================================================
        queued = len(schema_editor.deferred_sql)
        sql, params = schema_editor.table_sql(model)
        foreign_keys = schema_editor.deferred_sql[queued:]
        del schema_editor.deferred_sql[queued:]
        schema_editor.execute(sql, params or None)
        schema_editor.execute(f'ALTER TABLE "{table}" DROP CONSTRAINT "{table}_pkey"')


        # STEP 2: the rows, and the parity check against the
        # old table
        # ==================================================
        if name == "WalletMarket":
            stream_wallet_market(schema_editor)
        else:
            schema_editor.execute(INSERTS[name])
        with schema_editor.connection.cursor() as cur:
            cur.execute(PARITY[name])
            differences = cur.fetchone()[0]
        if differences:
            raise RuntimeError(f"{table}: {differences} differences from {table}_old — rekey rolled back")


        # STEP 3: the key, the indexes, the foreign keys,
        # statistics
        # ===============================================
        columns = ", ".join(f'"{field.column}"' for field in model._meta.pk_fields)
        schema_editor.execute(f'ALTER TABLE "{table}" ADD CONSTRAINT "{table}_pkey" PRIMARY KEY ({columns})')
        for statement in schema_editor._model_indexes_sql(model):
            schema_editor.execute(statement)
        for statement in foreign_keys:
            schema_editor.execute(statement)
        schema_editor.execute(f'ANALYZE "{table}"')


def unbuild(apps, schema_editor):
    for name in reversed(MODELS):
        schema_editor.execute(f'DROP TABLE "{apps.get_model("analytics", name)._meta.db_table}"')








class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0014_rekey_set_aside"),
        ("polyscanner", "0018_wallet"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(state_operations=[
            migrations.RemoveIndex(model_name="walletmarket", name="wm_condition_tok1_idx"),
            migrations.RemoveField(model_name="marketsignal", name="condition_id"),
            migrations.RemoveField(model_name="marketstats", name="condition_id"),
            migrations.RemoveField(model_name="walletinformed", name="address"),
            migrations.RemoveField(model_name="walletmarket", name="address"),
            migrations.RemoveField(model_name="walletmarket", name="condition_id"),
            migrations.RemoveField(model_name="walletmarkout", name="address"),
            migrations.RemoveField(model_name="walletmarkout", name="condition_id"),
            migrations.RemoveField(model_name="walletstats", name="address"),
            migrations.AddField(
                model_name="marketsignal",
                name="market",
                field=models.OneToOneField(default=None, on_delete=django.db.models.deletion.PROTECT,
                                           primary_key=True, serialize=False, to="polyscanner.market"),
                preserve_default=False,
            ),
            migrations.AddField(
                model_name="marketstats",
                name="market",
                field=models.OneToOneField(default=None, on_delete=django.db.models.deletion.PROTECT,
                                           primary_key=True, serialize=False, to="polyscanner.market"),
                preserve_default=False,
            ),
            migrations.AddField(
                model_name="walletinformed",
                name="wallet",
                field=models.ForeignKey(db_index=False, default=None, on_delete=django.db.models.deletion.PROTECT,
                                        to="polyscanner.wallet"),
                preserve_default=False,
            ),
            migrations.AddField(
                model_name="walletmarket",
                name="market",
                field=models.ForeignKey(db_index=False, default=None, on_delete=django.db.models.deletion.PROTECT,
                                        to="polyscanner.market"),
                preserve_default=False,
            ),
            migrations.AddField(
                model_name="walletmarket",
                name="wallet",
                field=models.ForeignKey(db_index=False, default=None, on_delete=django.db.models.deletion.PROTECT,
                                        to="polyscanner.wallet"),
                preserve_default=False,
            ),
            migrations.AddField(
                model_name="walletmarkout",
                name="market",
                field=models.ForeignKey(db_index=False, default=None, on_delete=django.db.models.deletion.PROTECT,
                                        to="polyscanner.market"),
                preserve_default=False,
            ),
            migrations.AddField(
                model_name="walletmarkout",
                name="wallet",
                field=models.ForeignKey(db_index=False, default=None, on_delete=django.db.models.deletion.PROTECT,
                                        to="polyscanner.wallet"),
                preserve_default=False,
            ),
            migrations.AddField(
                model_name="walletstats",
                name="wallet",
                field=models.OneToOneField(db_constraint=False, default=None,
                                           on_delete=django.db.models.deletion.DO_NOTHING, primary_key=True,
                                           serialize=False, to="polyscanner.wallet"),
                preserve_default=False,
            ),
            migrations.AlterField(
                model_name="marketstats",
                name="category",
                field=models.CharField(blank=True, max_length=20, null=True),
            ),
            migrations.AlterField(
                model_name="walletinformed",
                name="pk",
                field=models.CompositePrimaryKey("wallet_id", "updown", blank=True, editable=False, primary_key=True,
                                                 serialize=False),
            ),
            migrations.AlterField(
                model_name="walletmarket",
                name="pk",
                field=models.CompositePrimaryKey("wallet_id", "market_id", blank=True, editable=False,
                                                 primary_key=True, serialize=False),
            ),
            migrations.AlterField(
                model_name="walletmarket",
                name="usd_vol",
                field=models.GeneratedField(db_persist=True,
                                            expression=django.db.models.expressions.CombinedExpression(
                                                models.F("usd_buy"), "+", models.F("usd_sell")),
                                            output_field=models.FloatField()),
            ),
            migrations.AlterField(
                model_name="walletmarkout",
                name="pk",
                field=models.CompositePrimaryKey("market_id", "wallet_id", blank=True, editable=False,
                                                 primary_key=True, serialize=False),
            ),
            migrations.AddIndex(
                model_name="marketstats",
                index=models.Index(condition=models.Q(("category__isnull", True)), fields=["market"],
                                   name="ms_uncategorized_idx"),
            ),
            migrations.AddIndex(
                model_name="walletmarket",
                index=models.Index(fields=["market", "tok1"], name="wm_market_tok1_idx"),
            ),
            migrations.AddConstraint(
                model_name="marketstats",
                constraint=models.CheckConstraint(
                    condition=models.Q(("category__in", ["sports", "politics", "crypto_other", "economics", "weather",
                                                         "culture", "other", "crypto_updown"])),
                    name="marketstats_category_valid"),
            ),
            migrations.AlterField(
                model_name="walletstats",
                name="skill_tier",
                field=models.CharField(blank=True, db_index=True, max_length=8, null=True),
            ),
            migrations.AlterField(
                model_name="walletstats",
                name="skill_tier_ud",
                field=models.CharField(blank=True, max_length=8, null=True),
            ),
            migrations.AlterField(
                model_name="walletstats",
                name="top_category",
                field=models.CharField(blank=True, max_length=20, null=True),
            ),
            migrations.AddConstraint(
                model_name="walletstats",
                constraint=models.CheckConstraint(condition=models.Q(("skill_tier__in", ["top1", "top", "bot"])),
                                                  name="walletstats_skill_tier_valid"),
            ),
            migrations.AddConstraint(
                model_name="walletstats",
                constraint=models.CheckConstraint(condition=models.Q(("skill_tier_ud__in", ["top1", "top", "bot"])),
                                                  name="walletstats_skill_tier_ud_valid"),
            ),
            migrations.AddConstraint(
                model_name="walletstats",
                constraint=models.CheckConstraint(
                    condition=models.Q(("top_category__in", ["sports", "politics", "crypto_other", "economics",
                                                             "weather", "culture", "other", "crypto_updown"])),
                    name="walletstats_top_category_valid"),
            ),
        ]),
        migrations.RunPython(build, unbuild),
    ]
