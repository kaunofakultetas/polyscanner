############################################################
#  [*] 0019 — the unattributed-fills index, from a migration
#
#  attribute_pending finds the live fills whose token the
#  catalog did not know yet through the partial index
#  trades_unattributed_idx (token_id, WHERE condition_id IS
#  NULL). prepare_chain_backfill created it on production in
#  September 2026, so a database built from the migrations
#  alone had no such index (ops/dbml's check found it). It
#  is built here only where no relation has its name: on
#  production nothing runs, so TimescaleDB never meets an
#  index build over the compressed chunks. The reverse
#  leaves it — it may be older than this migration.
############################################################


from django.db import migrations


# A list of one statement: RunSQL passes it whole, the DO
# body unsplit
CREATE_SQL = ["""
DO $$
BEGIN
    IF to_regclass('trades_unattributed_idx') IS NULL THEN
        CREATE INDEX trades_unattributed_idx ON trades (token_id) WHERE condition_id IS NULL;
    END IF;
END
$$
"""]








class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0018_wallet"),
    ]

    operations = [
        migrations.RunSQL(sql=CREATE_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
