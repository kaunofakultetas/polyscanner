############################################################
#  [*] run_requested_jobs — the manual-run dispatcher
#
#    manage.py run_requested_jobs
#
#  Started detached by cron every minute: first sweeps runs
#  whose process died (ops/jobs.py, sweep_interrupted), then
#  executes queued GUI requests until the queue is empty.
#  Several dispatchers may run at once; row locks keep them
#  from taking the same request.
############################################################


from django.core.management.base import BaseCommand

from ops.jobs import dispatch, sweep_interrupted








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Execute job runs queued from the GUI"


    def handle(self, *args, **opts):
        swept = sweep_interrupted()
        done = dispatch()
        self.stdout.write(f"swept {swept} interrupted, ran {done} requested")
