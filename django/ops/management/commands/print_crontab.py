############################################################
#  [*] print_crontab — generate cron/crontab from the registry
#
#    manage.py print_crontab > cron/crontab
#
#  The crontab baked into polyscanner-cron is generated from
#  ops/jobs.py, never edited by hand (ops/tests/test_jobs.py
#  fails when they differ).
############################################################


from django.core.management.base import BaseCommand

from ops.jobs import render_crontab








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Print the polyscanner-cron crontab generated from ops/jobs.py"


    def handle(self, *args, **opts):
        self.stdout.write(render_crontab())
