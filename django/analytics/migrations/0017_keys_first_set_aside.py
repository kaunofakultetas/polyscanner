############################################################
#  [*] 0017 — the keys-last aggregates set aside
#
#  analytics 0015 built the six rekeyed tables from the
#  migration-time models, whose fields added by a migration
#  come last — so wallet_id and market_id ended up as the
#  last columns. 0018 builds each table again with its key
#  columns first and its rows in key order; this sets the
#  current tables aside under *_keys_last names first, and
#  with them every name the new tables take: their indexes
#  and their NOT NULL constraints (PostgreSQL 18 names
#  those and keeps the names unique in the schema — left
#  behind, they would push 0018's onto *_not_null1, as the
#  *_old tables pushed 0015's). It commits on its own: 0018
#  streams the rows through a second connection, which
#  sees only committed names (as in 0014 / 0015). The
#  reverse renames everything back.
############################################################


from django.db import migrations


TABLES = ["analytics_walletmarket", "analytics_marketstats", "analytics_marketsignal",
          "analytics_walletstats", "analytics_walletinformed", "analytics_walletmarkout"]

SUFFIX = "_keys_last"

_ARRAY = "ARRAY[" + ", ".join(f"'{table}'" for table in TABLES) + "]"

SET_ASIDE_SQL = f"""
    DO $$
    DECLARE t text; i text;
    BEGIN
        FOREACH t IN ARRAY {_ARRAY} LOOP
            FOR i IN SELECT c.relname FROM pg_index x JOIN pg_class c ON c.oid = x.indexrelid
                     WHERE x.indrelid = t::regclass LOOP
                EXECUTE format('ALTER INDEX %I RENAME TO %I', i, i || '{SUFFIX}');
            END LOOP;
            FOR i IN SELECT conname FROM pg_constraint WHERE conrelid = t::regclass AND contype = 'n' LOOP
                EXECUTE format('ALTER TABLE %I RENAME CONSTRAINT %I TO %I', t, i, i || '{SUFFIX}');
            END LOOP;
            EXECUTE format('ALTER TABLE %I RENAME TO %I', t, t || '{SUFFIX}');
        END LOOP;
    END $$;
"""

BACK_SQL = f"""
    DO $$
    DECLARE t text; i text;
    BEGIN
        FOREACH t IN ARRAY {_ARRAY} LOOP
            EXECUTE format('ALTER TABLE %I RENAME TO %I', t || '{SUFFIX}', t);
            FOR i IN SELECT c.relname FROM pg_index x JOIN pg_class c ON c.oid = x.indexrelid
                     WHERE x.indrelid = t::regclass AND c.relname LIKE '%\\{SUFFIX}' LOOP
                EXECUTE format('ALTER INDEX %I RENAME TO %I', i, left(i, length(i) - {len(SUFFIX)}));
            END LOOP;
            FOR i IN SELECT conname FROM pg_constraint
                     WHERE conrelid = t::regclass AND contype = 'n' AND conname LIKE '%\\{SUFFIX}' LOOP
                EXECUTE format('ALTER TABLE %I RENAME CONSTRAINT %I TO %I', t, i,
                               left(i, length(i) - {len(SUFFIX)}));
            END LOOP;
        END LOOP;
    END $$;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0016_drop_rekey_old"),
    ]

    operations = [
        migrations.RunSQL(sql=SET_ASIDE_SQL, reverse_sql=BACK_SQL),
    ]
