############################################################
#  [*] housekeeping — prune what grows without bound
#
#    manage.py housekeeping
#
#  Daily cron job "housekeeping":
#    - expired sessions (Django's clearsessions)
#    - JobRun rows older than JOB_RUN_DAYS (the cron jobs
#      alone write ~820 a day)
#    - then the registry rows of retired jobs left without
#      runs: the registry keeps a retired job only while the
#      ledger names it (a job still in ops/jobs.py keeps its
#      row, runs or not)
#    - failed-login audit rows older than LOGIN_FAILED_DAYS
#      (the login brake only looks at the last 15 minutes)
#  Control actions and successful logins stay in the audit
#  log for good.
############################################################


from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from ops.jobs import JOBS
from ops.models import AuditLog, JobConfig, JobRun

JOB_RUN_DAYS = 90
LOGIN_FAILED_DAYS = 30








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Prune expired sessions, old job runs, retired jobs without runs and old failed-login rows"


    def handle(self, *args, **opts):
        call_command("clearsessions")
        now = timezone.now()
        runs, _ = JobRun.objects.filter(requested_at__lt=now - timedelta(days=JOB_RUN_DAYS)).exclude(
            status__in=("requested", "running")).delete()
        retired, _ = JobConfig.objects.filter(retired_at__isnull=False, runs__isnull=True).exclude(
            name__in=list(JOBS)).delete()
        failures, _ = AuditLog.objects.filter(action="login_failed", at__lt=now - timedelta(days=LOGIN_FAILED_DAYS)).delete()
        self.stdout.write(f"expired sessions cleared, {runs:,} old job runs, {retired:,} retired jobs without runs "
                          f"and {failures:,} old failed logins pruned")
