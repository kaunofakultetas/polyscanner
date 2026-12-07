############################################################
#  [*] 0003 — a run's status and trigger are checked
#
#  CHECK constraints for JobRun.status (requested, running,
#  ok, failed, skipped) and JobRun.trigger (cron, manual):
#  until now those were Django choices only, which no write
#  path enforces. Production held no other value on
#  2026-11-03 (statuses ok, skipped and failed; triggers
#  cron and manual). Each ADD CONSTRAINT scans the table
#  under its exclusive lock — milliseconds at ~30,000 runs;
#  lock_timeout gives up after 10 s (rerun migrate then).
############################################################


from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("ops", "0002_job_registry"),
    ]

    operations = [
        migrations.RunSQL(sql="SET LOCAL lock_timeout = '10s'", reverse_sql=migrations.RunSQL.noop),
        migrations.AddConstraint(
            model_name="jobrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ("requested", "running", "ok", "failed", "skipped"))),
                name="jobrun_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="jobrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("trigger__in", ("cron", "manual"))),
                name="jobrun_trigger_valid",
            ),
        ),
    ]
