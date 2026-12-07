############################################################
#  [*] Jobs — the registry and runner behind the cron service
#
#  Periodic work is plain management commands fired by the
#  polyscanner-cron container (busybox crond → `docker exec
#  polyscanner-django python3 manage.py run_job <name>`) —
#  no broker, no workers. This module is the single list of
#  those jobs: cron/crontab is GENERATED from JOBS
#  (`manage.py print_crontab`), and ops/tests/test_jobs.py
#  fails when the two drift apart. The JobConfig table
#  mirrors it as the registry every JobRun points at.
#
#    sync_registry()         — JobConfig rows for JOBS, and
#                              retired_at for the jobs gone
#                              (after every migrate)
#    execute(name, trigger)  — run one job now, recorded as a
#                              JobRun (skipped when disabled
#                              or already running)
#    request(name, args, by) — queue a manual run (GUI); the
#                              every-minute dispatcher picks
#                              it up
#    dispatch()              — run queued requests until none
#                              are left
#    sweep_interrupted()     — a run whose process died (its
#                              job lock is free while the row
#                              says running) becomes failed
#
#  Cron runs on local time (Europe/Vilnius): no daily job
#  is scheduled 03:00–03:59, the hour DST skips in spring
#  and repeats in autumn (the every-few-minutes and hourly
#  jobs just lose or repeat one idempotent tick then).
#  ops/tests/test_jobs.py pins that too.
############################################################


import io
import traceback
from dataclasses import dataclass, field
from datetime import timedelta

from django.core.management import call_command
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Q
from django.utils import timezone

from polyscanner.ingest.locks import advisory_lock

from .models import JobConfig, JobRun

# Characters of a run's output kept in JobRun.output_tail
OUTPUT_TAIL = 20_000

# dispatch commits a claimed run as "running" a moment
# BEFORE execute takes the job lock — a run younger than
# this is never swept, or a sweeper landing in that gap
# would fail a run that is just starting
SWEEP_GRACE = timedelta(minutes=1)

# The container every job is exec'ed in
JOB_CONTAINER = "polyscanner-django"








############################################################
# Job
############################################################
#
# One schedulable command. schedule is a 5-field cron
# expression, or None for a manual-only job; params names
# the options a manual run may pass (validated by
# manual_args).
#
# Used by:
#   - JOBS (below), the control API
############################################################

@dataclass(frozen=True)
class Job:
    name: str
    command: str
    description: str
    schedule: str | None
    args: tuple = ()
    params: tuple = field(default_factory=tuple)








JOBS = {job.name: job for job in [
    Job("attribute_pending", "attribute_pending",
        "Patch live fills whose market discovery had not seen yet", "*/5 * * * *"),
    Job("list_traded_markets", "list_traded_markets",
        "List the markets behind fills on tokens the catalog lacks (the V2 exchanges register none)",
        "*/15 * * * *", params=("days", "limit", "receipts")),
    Job("repair_attribution", "repair_attribution",
        "Attribute fills older than a week of markets listed late, with their aggregates and markouts",
        "15 1 * * *", params=("days", "budget")),
    Job("check_references", "check_references",
        "Count the orphans of the links the database holds no foreign key for", "25 4 * * *"),
    Job("categorize_markets", "categorize_markets",
        "Categorize newly traded markets", "*/10 * * * *"),
    Job("compress_backfilled", "compress_backfilled",
        "Compress the trades chunks the V2 backfill has finished writing", "20 * * * *"),
    Job("refresh_candles_v2", "refresh_candles",
        "Materialize hourly candles over the V2 era as the backfill fills it", "30 2 * * *",
        args=("--since", "2026-04-28")),
    Job("verify_ingestion", "verify_ingestion",
        "Reconcile random chain windows against the trades table", "15 4 * * *",
        args=("--windows", "20")),
    Job("rebuild_wallet_stats", "rebuild_wallet_stats",
        "Rebuild per-wallet results, archetypes and scores", "30 5 * * *"),
    Job("refresh_fees", "refresh_fees",
        "Measure the taker fee schedule from the last week of chain fills", "50 4 * * *"),
    Job("refresh_signals", "refresh_signals",
        "Rebuild the smart-money scanner: skilled wallets' positions and 24h flow per live market", "40 * * * *"),
    Job("refresh_markouts", "refresh_markouts",
        "Fold final trade weeks into the wallet markouts behind the informed score", "5 * * * *"),
    Job("housekeeping", "housekeeping",
        "Prune expired sessions, old job runs and old failed logins", "45 4 * * *"),
    Job("backup_config", "backup_config",
        "Back up accounts, job settings, audit log, ingestion ledger and the up/down registry", "10 4 * * *"),
    Job("identify_updown", "identify_updown",
        "Identify asset and window of new crypto up/down markets (backlog in bounded bites)", "*/5 * * * *"),
    Job("learn_updown_accounts", "learn_updown_accounts",
        "Label unknown up/down creator accounts from their resolved outcomes", "25 * * * *"),
    Job("refit_updown_blend", "refit_updown_blend",
        "Refit the up/down market + fair value blend; adopt only what beats both on test", "10 5 * * *"),
    Job("refresh_updown_efficiency", "refresh_updown_efficiency",
        "Compute the daily up/down efficiency monitor (absorption, pick-offs, mispriced volume)", "40 5 * * *",
        params=("since",)),
    Job("refresh_candles", "refresh_candles",
        "Materialize hourly candles over a chosen date range", None,
        params=("since", "until")),
    Job("load_research", "load_research",
        "Load the research findings and result tables shown on the edge pages", None,
        params=("study",)),
    Job("backfill_v3", "backfill_v3",
        "Read the planned history of the 2026 contract generation: its markets, then its exchange's fills", None,
        params=("workers",)),
]}








############################################################
# is_enabled / set_enabled
############################################################
#
# A job is enabled until someone switches it off: only its
# JobConfig row can disable it, and a job without a row
# counts as enabled. `by` is the SystemUser who flipped the
# switch, or nothing outside the GUI — the row keeps the
# account and its e-mail as recorded then.
#
# Used by:
#   - control API — the toggle and the jobs list
############################################################

def is_enabled(name):
    config = JobConfig.objects.filter(name=name).first()
    return config.enabled if config else True


def set_enabled(name, enabled, by=None):
    JobConfig.objects.update_or_create(name=name, defaults={
        "enabled": enabled, "updated_by": by.email if by else "", "updated_by_account": by,
    })








############################################################
# ensure_registered
############################################################
#
# The job's JobConfig row, created (enabled) when it is
# missing. Every run row needs one — JobRun.job is a
# foreign key, checked when the run commits — and
# sync_registry only writes them at migrate time, so the
# first run of a job added since then would otherwise fail.
# One primary-key lookup when the row exists, which execute
# reads the cron switch from anyway.
#
# Used by:
#   - execute, request (below)
############################################################

def ensure_registered(name):
    config, _created = JobConfig.objects.get_or_create(name=name)
    return config








############################################################
# sync_registry
############################################################
#
# Makes JobConfig match JOBS: every job gets a row (a new
# one starts enabled) and loses any retired_at — it is
# back in the code. Every other row is a retired job: its
# retired_at is set to now the first time the sync finds
# it and never moved after; the row stays while the ledger
# still names the job, until housekeeping prunes its last
# run. No switch is touched. `configs` is the model to
# write through: post_migrate passes the migrated state's
# own JobConfig, not the one imported here.
#
# Used by:
#   - ops/apps.py — sync_job_registry (post_migrate)
############################################################

def sync_registry(configs=JobConfig, using=DEFAULT_DB_ALIAS):
    rows = configs.objects.using(using)
    rows.bulk_create([configs(name=name) for name in JOBS], ignore_conflicts=True)
    rows.filter(name__in=list(JOBS), retired_at__isnull=False).update(retired_at=None)
    rows.filter(retired_at__isnull=True).exclude(name__in=list(JOBS)).update(retired_at=timezone.now())








############################################################
# manual_args
############################################################
#
# A manual run's {"param": "value"} → command-line args,
# accepting only the job's declared params (a GUI request
# can never inject an arbitrary option). Raises ValueError
# with a readable message.
#
# Used by:
#   - control API (jobs run) via request (below)
############################################################

def manual_args(name, values):
    job = JOBS[name]
    unknown = sorted(set(values) - set(job.params))
    if unknown:
        raise ValueError(f"job {name} takes no parameter(s) {', '.join(unknown)}")
    out = []
    for key in job.params:
        if values.get(key) not in (None, ""):
            out += [f"--{key}", str(values[key])]
    return out








############################################################
# execute
############################################################
#
# Runs one job in this process and records it. `run` is the
# JobRun of a queued manual request (already marked
# running by dispatch); cron runs create their own, on the
# job's registry row (ensure_registered — which also holds
# the cron switch). The job lock makes a second concurrent
# run of the same job a recorded skip instead of double
# work.
#
# Used by:
#   - run_job command (cron), dispatch (below)
############################################################

def execute(name, trigger="cron", run=None):
    job = JOBS[name]
    config = ensure_registered(name)

    if trigger == "cron" and not config.enabled:
        return JobRun.objects.create(job_id=name, status="skipped", trigger=trigger,
                                     started_at=timezone.now(), finished_at=timezone.now(),
                                     output_tail="job is disabled")

    with advisory_lock(f"job:{name}") as acquired:
        if not acquired:
            if run is None:
                return JobRun.objects.create(job_id=name, status="skipped", trigger=trigger,
                                             started_at=timezone.now(), finished_at=timezone.now(),
                                             output_tail="already running")
            JobRun.objects.filter(pk=run.pk).update(status="skipped", finished_at=timezone.now(),
                                                    output_tail="already running")
            run.status = "skipped"
            return run

        if run is None:
            run = JobRun.objects.create(job_id=name, status="running", trigger=trigger, started_at=timezone.now())

        buffer = io.StringIO()
        status = "ok"
        try:
            call_command(job.command, *job.args, *run.args, stdout=buffer, stderr=buffer)
        except BaseException:
            status = "failed"
            buffer.write("\n" + traceback.format_exc())
        finally:
            JobRun.objects.filter(pk=run.pk).update(
                status=status, finished_at=timezone.now(), output_tail=buffer.getvalue()[-OUTPUT_TAIL:],
            )
        run.status = status
        return run








############################################################
# request
############################################################
#
# Queues a manual run: returns the JobRun (status
# requested) the GUI polls. `by` is the SystemUser who asked
# (nothing for a run queued outside the GUI): the run keeps
# the account and its e-mail as recorded then. Raises
# ValueError for unknown jobs or parameters.
#
# Used by:
#   - control API — jobs run, reconcile, candles refresh
############################################################

def request(name, values=None, by=None):
    if name not in JOBS:
        raise ValueError(f"unknown job {name}")
    args = manual_args(name, values or {})
    ensure_registered(name)
    return JobRun.objects.create(job_id=name, status="requested", trigger="manual", args=args,
                                 requested_by=by.email if by else "", requested_by_account=by)








############################################################
# dispatch
############################################################
#
# Claims queued requests one at a time (FOR UPDATE SKIP
# LOCKED — concurrent dispatchers never take the same row)
# and executes them, until the queue is empty. The cron
# line starts a detached dispatcher every minute, so a long
# job never holds up requests queued behind it for longer
# than a minute.
#
# Used by:
#   - run_requested_jobs command (cron, every minute)
############################################################

def dispatch():
    done = 0
    while True:
        with transaction.atomic():
            run = (JobRun.objects.select_for_update(skip_locked=True)
                   .filter(status="requested").order_by("requested_at", "pk").first())
            if run is None:
                return done
            JobRun.objects.filter(pk=run.pk).update(status="running", started_at=timezone.now())
        execute(run.job_id, trigger="manual", run=run)
        done += 1








############################################################
# sweep_interrupted
############################################################
#
# A "running" row whose job lock is free has no live
# process behind it (container restart, OOM kill) — mark it
# failed so the GUI never shows a ghost run forever. Runs
# started within SWEEP_GRACE are left for the next pass.
# The lock is tried from THIS session, and PostgreSQL
# advisory locks are re-entrant per session — so a caller
# must not hold a job lock itself. Returns how many were
# swept.
#
# Used by:
#   - run_requested_jobs command (cron, every minute)
############################################################

def sweep_interrupted():
    swept = 0
    settled = Q(started_at__lt=timezone.now() - SWEEP_GRACE) | Q(started_at__isnull=True)
    for run in JobRun.objects.filter(settled, status="running"):
        with advisory_lock(f"job:{run.job_id}") as free:
            if free:
                JobRun.objects.filter(pk=run.pk, status="running").update(
                    status="failed", finished_at=timezone.now(),
                    output_tail=(run.output_tail + "\n[interrupted — the process died]")[-OUTPUT_TAIL:],
                )
                swept += 1
    return swept








############################################################
# render_crontab
############################################################
#
# The crontab text for polyscanner-cron: one line per
# scheduled job plus the every-minute dispatcher of manual
# requests (detached, see dispatch). Output is discarded —
# every run records itself in JobRun.
#
# Used by:
#   - print_crontab command → cron/crontab
#   - ops/tests/test_jobs.py — the drift check
############################################################

def render_crontab():
    exec_ = f"docker exec {JOB_CONTAINER} python3 manage.py"
    lines = [
        "# ------------------------------------------------------------",
        "#  GENERATED by `manage.py print_crontab` from ops/jobs.py —",
        "#  edit the registry there, then regenerate this file and",
        "#  rebuild polyscanner-cron. Local time (Europe/Vilnius): no",
        "#  daily job runs 03:00-03:59, the hour DST skips / repeats.",
        "# ------------------------------------------------------------",
        "",
        "# Manual runs queued from the GUI (detached: a long job never",
        "# blocks the requests behind it)",
        f"* * * * * docker exec -d {JOB_CONTAINER} python3 manage.py run_requested_jobs",
        "",
    ]
    for job in JOBS.values():
        if job.schedule is None:
            continue
        lines.append(f"# {job.description}")
        lines.append(f"{job.schedule} {exec_} run_job {job.name} >/dev/null 2>&1")
        lines.append("")
    return "\n".join(lines)
