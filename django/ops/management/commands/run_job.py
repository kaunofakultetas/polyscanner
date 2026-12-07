############################################################
#  [*] run_job — the cron entry point for one job
#
#    manage.py run_job <name>
#
#  What every line of cron/crontab calls: runs the job from
#  the ops/jobs.py registry and records it as a JobRun
#  (skipped when the job is disabled or already running).
#  Exits non-zero when the job failed.
############################################################


from django.core.management.base import BaseCommand, CommandError

from ops.jobs import JOBS, execute








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Run one registered job (ops/jobs.py) and record it"


    def add_arguments(self, parser):
        parser.add_argument("name", choices=sorted(JOBS))


    def handle(self, *args, **opts):
        run = execute(opts["name"], trigger="cron")
        self.stdout.write(f"{run.job_id} #{run.pk}: {run.status}")
        if run.status == "failed":
            raise CommandError(f"job {run.job_id} failed — see JobRun #{run.pk}")
