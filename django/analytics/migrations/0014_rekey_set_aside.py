############################################################
#  [*] 0014 — the aggregates set aside for their rekey
#
#  Step 2 of the 2026-11 model plan moves the six wallet and
#  market aggregates onto the catalog's integer ids (0015).
#  Their rows are copied, not altered in place — a 352M-row
#  UPDATE would leave WalletMarket twice its size on disk —
#  so the old tables first step aside under *_old names, and
#  their indexes with them (index names are unique per
#  schema, and 0015's tables take the same ones).
#
#  Committed on its own: 0015 streams WalletMarket through a
#  second database connection, which sees only committed
#  names — a rename inside 0015's own transaction would leave
#  that reader waiting for the lock its writer holds. It runs
#  after polyscanner 0018, which fills the wallet registry
#  from these tables under their old names. 0016 drops the
#  *_old tables once the new ones are trusted. The reverse
#  renames everything back — or, once 0016 has dropped them,
#  creates the old tables again, empty, from this state's
#  models (the rows cannot come back; tests migrate both
#  ways over such empty tables).
############################################################


from django.db import migrations


TABLES = ["analytics_walletmarket", "analytics_marketstats", "analytics_marketsignal",
          "analytics_walletstats", "analytics_walletinformed", "analytics_walletmarkout"]

_ARRAY = "ARRAY[" + ", ".join(f"'{table}'" for table in TABLES) + "]"

SET_ASIDE_SQL = f"""
    DO $$
    DECLARE t text; i text;
    BEGIN
        FOREACH t IN ARRAY {_ARRAY} LOOP
            FOR i IN SELECT c.relname FROM pg_index x JOIN pg_class c ON c.oid = x.indexrelid
                     WHERE x.indrelid = t::regclass LOOP
                EXECUTE format('ALTER INDEX %I RENAME TO %I', i, i || '_old');
            END LOOP;
            EXECUTE format('ALTER TABLE %I RENAME TO %I', t, t || '_old');
        END LOOP;
    END $$;
"""

BACK_SQL = f"""
    DO $$
    DECLARE t text; i text;
    BEGIN
        FOREACH t IN ARRAY {_ARRAY} LOOP
            EXECUTE format('ALTER TABLE %I RENAME TO %I', t || '_old', t);
            FOR i IN SELECT c.relname FROM pg_index x JOIN pg_class c ON c.oid = x.indexrelid
                     WHERE x.indrelid = t::regclass AND c.relname LIKE '%\\_old' LOOP
                EXECUTE format('ALTER INDEX %I RENAME TO %I', i, left(i, length(i) - 4));
            END LOOP;
        END LOOP;
    END $$;
"""


# The models of these tables, by table name (their state is
# 0013's: this migration changes no model)
MODELS = {"analytics_walletmarket": "WalletMarket", "analytics_marketstats": "MarketStats",
          "analytics_marketsignal": "MarketSignal", "analytics_walletstats": "WalletStats",
          "analytics_walletinformed": "WalletInformed", "analytics_walletmarkout": "WalletMarkout"}








############################################################
# bring_back
############################################################
#
# The reverse: the *_old tables renamed back with their
# indexes while they exist, or — dropped by 0016 — created
# again, empty, by the schema editor from the old models
# (their original names, columns and indexes).
#
# Used by:
#   - Migration.operations (below)
############################################################

def bring_back(apps, schema_editor):
    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT to_regclass('analytics_walletmarket_old') IS NOT NULL")
        set_aside = cur.fetchone()[0]
    if set_aside:
        # params=None: the SQL's % are format() and LIKE, not
        # placeholders the schema editor must merge
        schema_editor.execute(BACK_SQL, params=None)
        return
    for table in TABLES:
        schema_editor.create_model(apps.get_model("analytics", MODELS[table]))


class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0013_remove_marketsignal_category"),
        ("polyscanner", "0018_wallet"),
    ]

    operations = [
        migrations.RunSQL(sql=SET_ASIDE_SQL, reverse_sql=migrations.RunSQL.noop),
        migrations.RunPython(migrations.RunPython.noop, bring_back),
    ]
