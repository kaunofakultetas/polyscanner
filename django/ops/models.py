############################################################
#  [*] Models — accounts, job registry and ledger, audit log
#
#    SystemUser — an administrator of the GUI (email +
#                 password hash); every API route except
#                 health and auth/* needs one's session
#    JobConfig  — the job registry: a row per job ops/jobs.py
#                 defines and per retired job the ledger
#                 still names, with its enable switch
#    JobRun     — one execution of a job: cron-triggered or
#                 requested from the GUI, with status,
#                 timing and the tail of its output
#    AuditLog   — every control action: who, what, when,
#                 whether it worked
#
#  Who acted is kept twice: the e-mail as it was recorded
#  then (JobConfig.updated_by, JobRun.requested_by,
#  AuditLog.user — the audit snapshot, never rewritten) and
#  a link to the account next to it (the *_account foreign
#  keys), set wherever a logged-in account acts. Deleting an
#  account only empties its links; the snapshots stay.
############################################################


from django.db import models

# The states of a run (the life cycle is told at JobRun) and
# what started it — the choices and the CHECK constraints
# of JobRun.status and JobRun.trigger
RUN_STATUSES = ("requested", "running", "ok", "failed", "skipped")
RUN_TRIGGERS = ("cron", "manual")








############################################################
# SystemUser
############################################################
#
# Passwords are Django password hashes (PBKDF2, the
# default hasher) — never stored or logged in clear. The
# session holds only the email; the account is re-read on
# every request (ops/auth.py), so deactivating it locks the
# user out at once.
#
# Used by:
#   - ops/auth.py, ops/api/auth_views.py
#   - ensure_admin command — creates/updates the admin
#   - JobConfig, JobRun, AuditLog (below) — the *_account
#     links
############################################################

class SystemUser(models.Model):
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=256)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_login = models.DateTimeField(null=True, blank=True)


    def __str__(self):
        return self.email








############################################################
# JobConfig
############################################################
#
# The job registry. Every job ops/jobs.py defines has a row
# — sync_registry writes them after every migrate, and
# ensure_registered before a run is recorded, so a job that
# is new since the last migrate still gets one. So has
# every retired job whose runs are still in the ledger:
# retired_at is when the sync found it gone from the code,
# cleared again should it come back. JobRun.job points
# here, so the ledger can only name a job of this table;
# housekeeping drops a retired row once its last run is
# pruned.
#
# enabled is the cron switch: a job is enabled until someone
# switches it off — a row nobody touched is enabled, and so
# is a job without a row. updated_at, updated_by and
# updated_by_account record the last change of the switch
# (or the row's creation): when, the e-mail as recorded
# then, and the account behind it — the last two empty
# while nobody flipped it.
#
# Used by:
#   - ops/jobs.py — ensure_registered (execute reads the
#     cron switch off it: a disabled job's cron runs are
#     recorded as skipped), is_enabled, set_enabled,
#     sync_registry
#   - control API — the enable toggle and the jobs list
#   - housekeeping command — prunes retired rows
############################################################

class JobConfig(models.Model):
    name = models.CharField(max_length=64, primary_key=True)
    enabled = models.BooleanField(default=True)
    retired_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_by_account = models.ForeignKey(SystemUser, null=True, blank=True, on_delete=models.SET_NULL)


    def __str__(self):
        return f"{self.name}={'on' if self.enabled else 'off'}"








############################################################
# JobRun
############################################################
#
# Life cycle: requested (queued from the GUI) → running →
# ok | failed; cron runs start at running; a disabled or
# already-running job's cron run is recorded as skipped. A
# run whose process died mid-way is swept to failed by the
# dispatcher (ops/jobs.py, sweep_interrupted). `args` are
# the extra command-line arguments of a manual run,
# validated against the job's allowed parameters. CHECK
# constraints hold status and trigger to their choices.
#
# job is the registry row of the job (PROTECT: a job with
# runs is never deleted under them). JobConfig is keyed by
# the job's name, so job_id IS that name — and the column
# keeps its old name, `name`, which the deploy scripts
# read. The (name, requested_at DESC) index serves the
# foreign key too, so it gets no index of its own.
# requested_by_account is the account that queued a manual
# run, next to its e-mail as recorded; both stay empty for
# cron runs.
#
# Used by:
#   - ops/jobs.py — execute / request / dispatch
#   - control API — run history and progress polling
#   - updown/monitors.py — the last runs of the up/down jobs
#   - housekeeping command — prunes old runs
############################################################

class JobRun(models.Model):
    STATUSES = [(s, s) for s in RUN_STATUSES]
    TRIGGERS = [(t, t) for t in RUN_TRIGGERS]

    job = models.ForeignKey(JobConfig, on_delete=models.PROTECT, db_column="name", db_index=False,
                            related_name="runs")
    status = models.CharField(max_length=12, choices=STATUSES, db_index=True)
    trigger = models.CharField(max_length=12, choices=TRIGGERS)
    args = models.JSONField(default=list, blank=True)
    requested_by = models.CharField(max_length=254, blank=True, default="")
    requested_by_account = models.ForeignKey(SystemUser, null=True, blank=True, on_delete=models.SET_NULL)
    requested_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    output_tail = models.TextField(blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["job", "-requested_at"], name="jobrun_name_recent_idx")]
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=RUN_STATUSES), name="jobrun_status_valid"),
            models.CheckConstraint(condition=models.Q(trigger__in=RUN_TRIGGERS), name="jobrun_trigger_valid"),
        ]


    def __str__(self):
        return f"{self.job_id} #{self.pk} {self.status}"








############################################################
# AuditLog
############################################################
#
# `user` is the e-mail as recorded: the acting account's,
# or for login_failed the address that was typed.
# user_account links the account wherever a logged-in one
# acted — a control action, a login, a logout — and stays
# empty for a failed login, which no account performed
# (not even the one whose address was typed).
#
# Used by:
#   - ops/api/control_views.py — one row per control action
#   - ops/api/auth_views.py — logins and logouts
#   - ops/auth.py — failed logins and the login brake
############################################################

class AuditLog(models.Model):
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.CharField(max_length=254)
    user_account = models.ForeignKey(SystemUser, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=64)
    params = models.JSONField(default=dict, blank=True)
    ok = models.BooleanField(default=True)
    detail = models.TextField(blank=True, default="")


    def __str__(self):
        return f"{self.at:%Y-%m-%d %H:%M} {self.user} {self.action}"
