############################################################
#  [*] App config — the operations app
#
#  Accounts and sessions, the job registry and ledger behind
#  the cron container, the audit log and the control API.
#  ready() hooks the registry sync onto post_migrate: after
#  every migrate (a deploy runs one) the JobConfig table
#  matches the job list in ops/jobs.py again.
############################################################


from django.apps import AppConfig
from django.apps import apps as global_apps
from django.db import DEFAULT_DB_ALIAS
from django.db.models.signals import post_migrate








############################################################
# sync_job_registry
############################################################
#
# The post_migrate receiver: hands the JobConfig model of
# the migrated state to ops/jobs.sync_registry. migrate
# passes the state's own models (`apps`) — a migrate back
# to an older state gets models of that state — while flush
# (the test runner, between TransactionTestCases) passes
# none, so the installed ones stand in. A state without
# the registry yet (ops before 0002, or not migrated at all)
# is left alone: its table has no retired_at to write.
#
# Used by:
#   - OpsConfig.ready (below) — post_migrate of the ops app
############################################################

def sync_job_registry(app_config, using=DEFAULT_DB_ALIAS, apps=global_apps, **kwargs):
    # ops.jobs imports the models, which cannot be imported
    # while the app registry is still loading this module
    from .jobs import sync_registry

    try:
        configs = apps.get_model("ops", "JobConfig")
    except LookupError:
        return
    if any(field.name == "retired_at" for field in configs._meta.get_fields()):
        sync_registry(configs, using)








############################################################
# OpsConfig
############################################################
#
# ready() connects sync_job_registry (above) for this app's
# post_migrate only (sender), so the sync runs once per
# migrate, not once per installed app.
#
# Used by:
#   - INSTALLED_APPS ("ops.apps.OpsConfig")
############################################################

class OpsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "ops"


    def ready(self):
        post_migrate.connect(sync_job_registry, sender=self)
