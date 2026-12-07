############################################################
#  [*] 0013 — trades without the Gamma market and event ids
#
#  market_id and event_id came with the parquet tape; the
#  chain loader kept copying them from the catalog, but no
#  query read them — attribution is condition_id (and
#  nonusdc_side). Trade is managed=False, so RemoveField
#  only updates the migration state and the DDL is the
#  RunSQL. On the compressed hypertable DROP COLUMN edits the
#  catalog of the hypertable, its chunks and their
#  compressed chunks (tested on TimescaleDB 2.30 with
#  compressed chunks and a continuous aggregate), but it
#  needs ACCESS EXCLUSIVE on every one of them: lock_timeout
#  gives up after 10 s rather than queue in front of the
#  live tail's writes (rerun migrate then).
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0012_drop_dead_catalog_columns"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                SET LOCAL lock_timeout = '10s';
                ALTER TABLE trades DROP COLUMN market_id, DROP COLUMN event_id;
            """,
            reverse_sql="ALTER TABLE trades ADD COLUMN market_id text, ADD COLUMN event_id text;",
        ),
        migrations.RemoveField(model_name="trade", name="market_id"),
        migrations.RemoveField(model_name="trade", name="event_id"),
    ]
