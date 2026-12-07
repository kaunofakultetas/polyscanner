############################################################
#  [*] 0004 — who acted, as a link to the account
#
#  JobConfig.updated_by, JobRun.requested_by and AuditLog.user
#  hold e-mails: the audit snapshot, kept as it was
#  recorded. Each gets a nullable foreign key to
#  ops_systemuser next to it — updated_by_account,
#  requested_by_account, user_account (SET_NULL: deleting an
#  account empties its links, the snapshots stay) — which
#  the code sets wherever a logged-in account acts, and
#  which this backfills: a snapshot links the account whose
#  e-mail matches it case-insensitively (an exact match
#  first, then the oldest account, should two differ only
#  in case). Empty snapshots (cron runs, switches nobody
#  flipped) and failed logins link nothing — no account
#  performed those, whatever address was typed.
#
#  The backfill may share the migration with the new keys:
#  Django switches each one it adds to IMMEDIATE for the
#  rest of the transaction, so the backfill's checks run as
#  it goes, and none is still pending when the three indexes
#  are built at the end (PostgreSQL refuses CREATE INDEX on
#  a table with pending trigger events). ADD COLUMN takes
#  each table's exclusive lock for a moment; lock_timeout
#  gives up after 10 s (rerun migrate then).
#  tests/test_migrations.py runs it over every case
#  production held. The reverse drops the three columns.
############################################################


import django.db.models.deletion
from django.db import migrations, models


LINK_SQL = """
    UPDATE ops_jobconfig c SET updated_by_account_id = (
        SELECT u.id FROM ops_systemuser u WHERE lower(u.email) = lower(c.updated_by)
        ORDER BY u.email = c.updated_by DESC, u.id LIMIT 1
    )
    WHERE c.updated_by <> ''
      AND EXISTS (SELECT 1 FROM ops_systemuser u WHERE lower(u.email) = lower(c.updated_by));

    UPDATE ops_jobrun r SET requested_by_account_id = (
        SELECT u.id FROM ops_systemuser u WHERE lower(u.email) = lower(r.requested_by)
        ORDER BY u.email = r.requested_by DESC, u.id LIMIT 1
    )
    WHERE r.requested_by <> ''
      AND EXISTS (SELECT 1 FROM ops_systemuser u WHERE lower(u.email) = lower(r.requested_by));

    UPDATE ops_auditlog a SET user_account_id = (
        SELECT u.id FROM ops_systemuser u WHERE lower(u.email) = lower(a."user")
        ORDER BY u.email = a."user" DESC, u.id LIMIT 1
    )
    WHERE a.action <> 'login_failed'
      AND EXISTS (SELECT 1 FROM ops_systemuser u WHERE lower(u.email) = lower(a."user"));
"""


class Migration(migrations.Migration):

    dependencies = [
        ("ops", "0003_jobrun_checks"),
    ]

    operations = [
        migrations.RunSQL(sql="SET LOCAL lock_timeout = '10s'", reverse_sql=migrations.RunSQL.noop),
        migrations.AddField(
            model_name="jobconfig",
            name="updated_by_account",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    to="ops.systemuser"),
        ),
        migrations.AddField(
            model_name="jobrun",
            name="requested_by_account",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    to="ops.systemuser"),
        ),
        migrations.AddField(
            model_name="auditlog",
            name="user_account",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    to="ops.systemuser"),
        ),
        migrations.RunSQL(sql=LINK_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
