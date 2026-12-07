############################################################
#  [*] 0002 — JobConfig becomes the job registry
#
#  Until now ops_jobconfig held a row only for a job someone
#  had switched (one on production), while ops_jobrun named
#  its job in plain text — 17 names on 2026-11-03, two of
#  them jobs ops/jobs.py no longer has (sync_markets,
#  net_ledger_fees), and two jobs of the code had never run.
#  This makes the switch table the registry and the ledger's
#  name a foreign key into it:
#
#    1. ops_jobconfig gets retired_at (NULL: a job of the
#       code)
#    2. every job ops/jobs.py defined on 2026-11-03
#       (REGISTRY, embedded — a migration must not read code
#       that moves on) and every other name the ledger holds
#       gets a row, enabled; an existing row keeps its switch
#    3. every row outside REGISTRY is retired as of now
#    4. ops_jobrun.name becomes JobRun.job: the column keeps
#       its name and type (deploy scripts read it) and only
#       gains FOREIGN KEY (name) REFERENCES ops_jobconfig
#       (name), deferrable like every Django key and checked
#       over every existing run as it is added. Its index is
#       jobrun_name_recent_idx, whose leading column it is —
#       the model state moves that index over to the new
#       field, the database keeps it as it is
#
#  From then on the post_migrate sync (ops/apps.py) keeps
#  the rows in step with the code after every migrate. The
#  new column and the key take short exclusive locks on the
#  two tables; lock_timeout gives up after 10 s (rerun
#  migrate then). tests/test_migrations.py runs it over a
#  little of every case production held. The reverse drops
#  the key and the column; the rows stay (an enabled row
#  means what no row meant before).
############################################################


import django.db.models.deletion
from django.db import migrations, models


# The jobs ops/jobs.py defined on 2026-11-03
REGISTRY = [
    "attribute_pending", "categorize_markets", "compress_backfilled", "refresh_candles_v2", "verify_ingestion",
    "rebuild_wallet_stats", "refresh_fees", "refresh_signals", "refresh_markouts", "housekeeping", "backup_config",
    "identify_updown", "learn_updown_accounts", "refit_updown_blend", "refresh_updown_efficiency", "refresh_candles",
    "load_research",
]

REGISTER_SQL = """
    INSERT INTO ops_jobconfig (name, enabled, updated_at, updated_by)
    SELECT name, true, now(), '' FROM (
        SELECT unnest(%s::varchar[]) AS name
        UNION
        SELECT name FROM ops_jobrun
    ) AS jobs
    ON CONFLICT (name) DO NOTHING
"""

RETIRE_SQL = """
    UPDATE ops_jobconfig SET retired_at = now() WHERE name <> ALL(%s::varchar[])
"""


class Migration(migrations.Migration):

    dependencies = [
        ("ops", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql="SET LOCAL lock_timeout = '10s'", reverse_sql=migrations.RunSQL.noop),
        migrations.AddField(
            model_name="jobconfig",
            name="retired_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunSQL(sql=[(REGISTER_SQL, [REGISTRY]), (RETIRE_SQL, [REGISTRY])],
                          reverse_sql=migrations.RunSQL.noop),
        migrations.SeparateDatabaseAndState(
            # Django's own DDL for a key on the existing column:
            # same column, same type, the constraint added
            database_operations=[
                migrations.AlterField(
                    model_name="jobrun",
                    name="name",
                    field=models.ForeignKey(db_column="name", db_index=False,
                                            on_delete=django.db.models.deletion.PROTECT, related_name="runs",
                                            to="ops.jobconfig"),
                ),
            ],
            state_operations=[
                migrations.RemoveIndex(model_name="jobrun", name="jobrun_name_recent_idx"),
                migrations.RemoveField(model_name="jobrun", name="name"),
                migrations.AddField(
                    model_name="jobrun",
                    name="job",
                    field=models.ForeignKey(db_column="name", db_index=False,
                                            on_delete=django.db.models.deletion.PROTECT, related_name="runs",
                                            to="ops.jobconfig"),
                ),
                migrations.AddIndex(
                    model_name="jobrun",
                    index=models.Index(fields=["job", "-requested_at"], name="jobrun_name_recent_idx"),
                ),
            ],
        ),
    ]
