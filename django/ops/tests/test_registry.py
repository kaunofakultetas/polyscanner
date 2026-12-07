############################################################
#  [*] Registry tests — JobConfig as the list every run names
#
#  The registry against the throwaway database of
#  runTests.sh: what the post_migrate sync leaves after
#  migrate (a row per job of ops/jobs.py, none retired),
#  sync_registry itself (a missing row back, a job gone from
#  the code retired once, a job back in the code un-retired,
#  no switch touched), the receiver's wiring and its
#  restraint on a state without the registry, the first run
#  of a job newer than the last migrate (ensure_registered),
#  and housekeeping pruning a retired job once its runs are.
#
#  LedgerIntegrityTests is a TransactionTestCase: Django's
#  keys are DEFERRABLE INITIALLY DEFERRED, so a missing job
#  is only refused when the run commits — which a TestCase
#  never does.
############################################################


from datetime import timedelta
from io import StringIO
from unittest import mock

from django.apps import apps
from django.core.management import call_command
from django.core.management.sql import emit_post_migrate_signal
from django.db import DEFAULT_DB_ALIAS, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import ProtectedError
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from ops import jobs
from ops.apps import sync_job_registry
from ops.jobs import JOBS
from ops.management.commands.housekeeping import JOB_RUN_DAYS, LOGIN_FAILED_DAYS
from ops.models import AuditLog, JobConfig, JobRun
from ops.tests.test_jobs import QA_JOBS








############################################################
# RegistrySyncTests
############################################################

class RegistrySyncTests(TestCase):

    def test_after_migrate_every_job_has_a_live_row(self):
        rows = dict(JobConfig.objects.values_list("name", "retired_at"))
        for name in JOBS:
            with self.subTest(job=name):
                self.assertIn(name, rows)
                self.assertIsNone(rows[name])
        # Anything else in the table is a retired job
        self.assertTrue(all(retired for name, retired in rows.items() if name not in JOBS))


    def test_the_sync_adds_retires_and_brings_back(self):
        JobConfig.objects.filter(name="load_research").delete()
        jobs.set_enabled("housekeeping", False)
        JobConfig.objects.filter(name="refresh_fees").update(retired_at=timezone.now() - timedelta(days=9))
        gone = JobConfig.objects.create(name="gone_job")
        JobRun.objects.create(job=gone, status="ok", trigger="cron")

        jobs.sync_registry()
        restored = JobConfig.objects.get(name="load_research")
        self.assertEqual((restored.enabled, restored.retired_at, restored.updated_by), (True, None, ""))
        self.assertIsNone(JobConfig.objects.get(name="refresh_fees").retired_at)
        retired = JobConfig.objects.get(name="gone_job").retired_at
        self.assertIsNotNone(retired)
        # The switches are never touched
        self.assertFalse(jobs.is_enabled("housekeeping"))

        # Retired once: a second pass keeps the first instant
        jobs.sync_registry()
        self.assertEqual(JobConfig.objects.get(name="gone_job").retired_at, retired)
        self.assertEqual(JobConfig.objects.filter(retired_at__isnull=True).count(), len(JOBS))


    def test_post_migrate_runs_the_sync(self):
        JobConfig.objects.filter(name="load_research").delete()
        emit_post_migrate_signal(verbosity=0, interactive=False, db=DEFAULT_DB_ALIAS)
        self.assertTrue(JobConfig.objects.filter(name="load_research", retired_at__isnull=True).exists())


    def test_a_state_without_the_registry_is_left_alone(self):
        # migrate back to ops 0001 sends post_migrate with that
        # state's models: no retired_at to write
        JobConfig.objects.filter(name="load_research").delete()
        before = MigrationExecutor(connection).loader.project_state(("ops", "0001_initial")).apps
        sync_job_registry(apps.get_app_config("ops"), apps=before)
        self.assertFalse(JobConfig.objects.filter(name="load_research").exists())


    @mock.patch.dict(JOBS, QA_JOBS)
    def test_a_new_jobs_first_run_registers_it(self):
        self.assertFalse(JobConfig.objects.filter(name__in=QA_JOBS).exists())
        with mock.patch("ops.jobs.call_command"):
            run = jobs.execute("qa_check")
        queued = jobs.request("qa_params", {"since": "2026-05-01"})
        self.assertEqual((run.job.name, run.job.enabled, queued.job.name), ("qa_check", True, "qa_params"))
        self.assertEqual(JobConfig.objects.filter(name__in=QA_JOBS, retired_at__isnull=True).count(), 2)








############################################################
# LedgerIntegrityTests
############################################################
#
# What the database itself refuses, at commit: a run of a
# job the registry lacks, deleting a job that has runs, and
# a status or trigger outside the choices (those CHECKs
# fail at once). A new job's first runs commit fine.
############################################################

class LedgerIntegrityTests(TransactionTestCase):

    def test_a_run_of_a_missing_job_is_refused_at_commit(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                JobRun.objects.create(job_id="no_such_job", status="ok", trigger="cron")
                # Deferred: inside the transaction the row is in
                self.assertTrue(JobRun.objects.filter(job_id="no_such_job").exists())
        self.assertFalse(JobRun.objects.filter(job_id="no_such_job").exists())


    @mock.patch.dict(JOBS, QA_JOBS)
    def test_a_new_jobs_first_runs_commit(self):
        with mock.patch("ops.jobs.call_command"):
            self.assertEqual(jobs.execute("qa_check").status, "ok")
        jobs.request("qa_params")
        self.assertEqual(sorted(JobRun.objects.values_list("job", flat=True)), ["qa_check", "qa_params"])


    def test_a_job_with_runs_is_never_deleted(self):
        config = jobs.ensure_registered("housekeeping")
        JobRun.objects.create(job=config, status="ok", trigger="cron")
        with self.assertRaises(ProtectedError):
            config.delete()
        # ... not even behind the ORM's back
        with self.assertRaises(IntegrityError), connection.cursor() as cur:
            cur.execute("DELETE FROM ops_jobconfig WHERE name = 'housekeeping'")
        self.assertTrue(JobConfig.objects.filter(name="housekeeping").exists())


    def test_a_status_or_trigger_outside_the_choices_is_refused(self):
        jobs.ensure_registered("housekeeping")
        for fields in ({"status": "done", "trigger": "cron"}, {"status": "ok", "trigger": "api"}):
            with self.subTest(fields=fields):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    JobRun.objects.create(job_id="housekeeping", **fields)
        self.assertFalse(JobRun.objects.exists())








############################################################
# HousekeepingTests
############################################################
#
# The nightly prune: runs older than JOB_RUN_DAYS (unless
# still queued or running), then the retired jobs left
# without runs — while a job of ops/jobs.py keeps its row
# with no runs at all, even one wrongly marked retired —
# and old failed logins.
############################################################

class HousekeepingTests(TestCase):

    def run_at(self, name, at, status="ok"):
        run = JobRun.objects.create(job=jobs.ensure_registered(name), status=status, trigger="cron")
        JobRun.objects.filter(pk=run.pk).update(requested_at=at)
        return run.pk


    def test_old_runs_then_retired_jobs_without_runs_go(self):
        now = timezone.now()
        old = now - timedelta(days=JOB_RUN_DAYS + 1)
        JobConfig.objects.bulk_create([JobConfig(name=name, retired_at=old) for name in
                                       ("gone_old", "gone_recent", "gone_never_ran")])
        JobConfig.objects.filter(name="load_research").update(retired_at=old)
        kept = {
            self.run_at("gone_recent", now - timedelta(days=1)),
            self.run_at("attribute_pending", now),
            self.run_at("attribute_pending", old, status="running"),
        }
        self.run_at("gone_old", old)
        self.run_at("attribute_pending", old)
        AuditLog.objects.create(user="nobody@polyscanner.test", action="login_failed", ok=False)
        AuditLog.objects.update(at=now - timedelta(days=LOGIN_FAILED_DAYS + 1))

        out = StringIO()
        call_command("housekeeping", stdout=out)
        self.assertEqual(out.getvalue().strip(), "expired sessions cleared, 2 old job runs, 2 retired jobs without "
                                                 "runs and 1 old failed logins pruned")
        self.assertEqual(set(JobRun.objects.values_list("pk", flat=True)), kept)
        names = set(JobConfig.objects.values_list("name", flat=True))
        self.assertEqual(names & {"gone_old", "gone_recent", "gone_never_ran"}, {"gone_recent"})
        self.assertLessEqual(set(JOBS), names)
