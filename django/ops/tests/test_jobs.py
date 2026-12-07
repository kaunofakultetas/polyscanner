############################################################
#  [*] Job tests — the registry, the runner, the dispatcher
#
#  ops/jobs.py against the throwaway database of runTests.sh:
#  manual_args (declared params only), execute (ok, failed,
#  skipped because disabled, skipped because another
#  connection holds the job lock), request + dispatch
#  (exactly once — also with two dispatchers at once, a
#  TransactionTestCase, since row locks only matter between
#  committed transactions of different connections),
#  sweep_interrupted (a ghost run swept; a live or a
#  just-claimed one left alone) and the generated crontab:
#  render_crontab() equals the committed cron/crontab byte
#  for byte (runTests.sh mounts ../cron at /cron; elsewhere
#  that check skips itself with a visible reason).
#
#  No real job command runs: ops.jobs.call_command is
#  patched with a recorder — except where the point is a
#  real command's output (Django's own `check`).
############################################################


import threading
import time
import zlib
from contextlib import contextmanager
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import SkipTest, mock

from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import connection, connections
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.utils import timezone

from ops import jobs
from ops.jobs import JOBS, Job, manual_args, render_crontab
from ops.models import JobRun
from ops.tests.support import ADMIN_EMAIL, make_admin

# The mounted location (runTests.sh) first, the repo layout
# second
CRONTAB_CANDIDATES = [
    Path("/cron/crontab"),
    Path(settings.ROOT_DIR).parent / "cron" / "crontab",
]

# Stand-in jobs (patched into JOBS per test) — each runs
# Django's `check` unless call_command is patched
QA_JOBS = {
    "qa_check": Job("qa_check", "check", "Django's system check", None),
    "qa_params": Job("qa_params", "check", "A job with parameters", None, params=("since", "until")),
}








############################################################
# job_lock_held_elsewhere
############################################################
#
# Holds the job's advisory lock from a SECOND database
# connection for the duration of the block — what a run in
# another process looks like. (From this test's own
# connection the lock would prove nothing: PostgreSQL
# advisory locks are re-entrant per session.)
#
# Used by:
#   - ExecuteTests, SweepTests (below)
############################################################

@contextmanager
def job_lock_held_elsewhere(name):
    other = connections.create_connection("default")
    try:
        with other.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", [zlib.crc32(f"job:{name}".encode())])
        yield
    finally:
        other.close()








############################################################
# ManualArgsTests
############################################################

class ManualArgsTests(SimpleTestCase):

    def test_declared_params_in_declared_order(self):
        self.assertEqual(manual_args("refresh_candles", {"until": "2026-06-01", "since": "2026-05-01"}),
                         ["--since", "2026-05-01", "--until", "2026-06-01"])
        self.assertEqual(manual_args("load_research", {"study": "calibration"}), ["--study", "calibration"])


    def test_empty_values_are_left_out(self):
        self.assertEqual(manual_args("refresh_candles", {"since": "2026-05-01", "until": ""}), ["--since", "2026-05-01"])
        self.assertEqual(manual_args("refresh_candles", {"until": None}), [])
        self.assertEqual(manual_args("verify_ingestion", {}), [])


    def test_undeclared_params_are_refused(self):
        cases = [
            ("refresh_candles", {"days": "30"}, "days"),
            ("refresh_candles", {"since": "2026-05-01", "--days": "1"}, "--days"),
            # verify_ingestion's command HAS --windows; the job
            # does not declare it, so a GUI request cannot pass it
            ("verify_ingestion", {"windows": "500"}, "windows"),
        ]
        for name, values, named in cases:
            with self.subTest(name=name, values=values):
                with self.assertRaises(ValueError) as caught:
                    manual_args(name, values)
                self.assertIn(f"job {name} takes no parameter(s)", str(caught.exception))
                self.assertIn(named, str(caught.exception))








############################################################
# ExecuteTests
############################################################

@mock.patch.dict(JOBS, QA_JOBS)
class ExecuteTests(TestCase):

    def test_ok_run_is_recorded_with_its_output(self):
        run = jobs.execute("qa_check")
        run.refresh_from_db()
        self.assertEqual((run.job_id, run.status, run.trigger), ("qa_check", "ok", "cron"))
        self.assertLessEqual(run.started_at, run.finished_at)
        self.assertIn("System check identified no issues", run.output_tail)


    def test_a_raising_command_is_a_failed_run_with_its_traceback(self):
        with mock.patch("ops.jobs.call_command", side_effect=RuntimeError("boom")):
            run = jobs.execute("qa_check")
            run.refresh_from_db()
            self.assertEqual(run.status, "failed")
            self.assertIsNotNone(run.finished_at)
            self.assertIn("Traceback", run.output_tail)
            self.assertIn("RuntimeError: boom", run.output_tail)

            # The cron entry point exits non-zero on it
            with self.assertRaises(CommandError):
                call_command("run_job", "qa_check", stdout=StringIO())
        self.assertEqual(list(JobRun.objects.values_list("status", flat=True)), ["failed", "failed"])


    def test_a_disabled_job_skips_its_cron_runs_only(self):
        jobs.set_enabled("qa_check", False)
        with mock.patch("ops.jobs.call_command") as command:
            skipped = jobs.execute("qa_check")
            command.assert_not_called()
            manual = jobs.execute("qa_check", trigger="manual")
            command.assert_called_once()
        self.assertEqual((skipped.status, skipped.output_tail), ("skipped", "job is disabled"))
        self.assertEqual(manual.status, "ok")
        self.assertFalse(jobs.is_enabled("qa_check"))


    def test_every_job_is_enabled_until_switched_off(self):
        self.assertTrue(all(jobs.is_enabled(name) for name in jobs.JOBS))
        jobs.set_enabled("attribute_pending", False)
        self.assertFalse(jobs.is_enabled("attribute_pending"))
        jobs.set_enabled("attribute_pending", True)
        self.assertTrue(jobs.is_enabled("attribute_pending"))


    def test_a_job_running_elsewhere_is_a_recorded_skip(self):
        with mock.patch("ops.jobs.call_command") as command:
            with job_lock_held_elsewhere("qa_check"):
                skipped = jobs.execute("qa_check")
                queued = jobs.request("qa_check")
                self.assertEqual(jobs.dispatch(), 1)
            command.assert_not_called()

            self.assertEqual((skipped.status, skipped.output_tail), ("skipped", "already running"))
            queued.refresh_from_db()
            self.assertEqual((queued.status, queued.output_tail), ("skipped", "already running"))
            self.assertIsNotNone(queued.finished_at)

            # Released: the job runs again
            self.assertEqual(jobs.execute("qa_check").status, "ok")
            command.assert_called_once()








############################################################
# RequestDispatchTests
############################################################

@mock.patch.dict(JOBS, QA_JOBS)
class RequestDispatchTests(TestCase):

    def test_request_validates_and_queues(self):
        with self.assertRaisesMessage(ValueError, "unknown job nope"):
            jobs.request("nope")
        with self.assertRaisesMessage(ValueError, "takes no parameter(s) days"):
            jobs.request("qa_params", {"days": "3"})
        self.assertFalse(JobRun.objects.exists())

        admin = make_admin()
        run = jobs.request("qa_params", {"since": "2026-05-01"}, by=admin)
        self.assertEqual(
            (run.status, run.trigger, run.args, run.requested_by, run.requested_by_account, run.started_at),
            ("requested", "manual", ["--since", "2026-05-01"], ADMIN_EMAIL, admin, None),
        )
        # Outside the GUI nobody is named
        anonymous = jobs.request("qa_check")
        self.assertEqual((anonymous.requested_by, anonymous.requested_by_account), ("", None))


    def test_dispatch_runs_every_request_once_in_order(self):
        first = jobs.request("qa_params", {"since": "2026-05-01"})
        second = jobs.request("qa_check")
        third = jobs.request("qa_params", {"until": "2026-06-01"})
        with mock.patch("ops.jobs.call_command") as command:
            self.assertEqual(jobs.dispatch(), 3)
            self.assertEqual(jobs.dispatch(), 0)
        self.assertEqual([call.args for call in command.call_args_list],
                         [("check", "--since", "2026-05-01"), ("check",), ("check", "--until", "2026-06-01")])
        for run in (first, second, third):
            run.refresh_from_db()
            self.assertEqual(run.status, "ok")
            self.assertLessEqual(run.started_at, run.finished_at)


    def test_run_requested_jobs_sweeps_then_dispatches(self):
        JobRun.objects.create(job=jobs.ensure_registered("qa_check"), status="running", trigger="manual",
                              started_at=timezone.now() - timedelta(minutes=10))
        jobs.request("qa_check")
        out = StringIO()
        with mock.patch("ops.jobs.call_command"):
            call_command("run_requested_jobs", stdout=out)
        self.assertEqual(out.getvalue().strip(), "swept 1 interrupted, ran 1 requested")
        self.assertEqual(sorted(JobRun.objects.values_list("status", flat=True)), ["failed", "ok"])








############################################################
# DispatchConcurrencyTests
############################################################
#
# Two dispatchers against one queue, as when a long job
# keeps one alive into the next minute. Real committed rows
# and real separate connections (one per thread), so this
# is a TransactionTestCase — Django runs those after every
# TestCase and empties the tables after each test.
############################################################

class DispatchConcurrencyTests(TransactionTestCase):

    def test_two_dispatchers_share_the_queue_without_overlap(self):
        registry = {f"qa_{k}": Job(f"qa_{k}", f"command_{k}", "QA", None) for k in range(6)}
        executed, errors, done = [], [], {}
        guard = threading.Lock()
        start = threading.Barrier(2)

        def slow_command(command, *args, **kwargs):
            with guard:
                executed.append(command)
            time.sleep(0.2)

        def dispatcher(label):
            try:
                start.wait()
                done[label] = jobs.dispatch()
            except Exception as error:
                errors.append(error)
            finally:
                connections.close_all()

        with mock.patch.dict(JOBS, registry), mock.patch("ops.jobs.call_command", side_effect=slow_command):
            for name in registry:
                jobs.request(name)
            threads = [threading.Thread(target=dispatcher, args=(label,)) for label in "AB"]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=60)

        self.assertEqual(errors, [])
        self.assertEqual(sorted(executed), sorted(job.command for job in registry.values()))
        self.assertEqual(done["A"] + done["B"], len(registry))
        self.assertEqual(set(JobRun.objects.values_list("status", flat=True)), {"ok"})


    def test_a_row_claimed_elsewhere_is_skipped_not_waited_for(self):
        with mock.patch.dict(JOBS, QA_JOBS), mock.patch("ops.jobs.call_command") as command:
            run = jobs.request("qa_check")
            other = connections.create_connection("default")
            try:
                # Another dispatcher mid-claim holds the row lock
                other.set_autocommit(False)
                with other.cursor() as cur:
                    cur.execute("SELECT id FROM ops_jobrun WHERE id = %s FOR UPDATE", [run.pk])
                # Were the lock waited for, fail fast instead of hanging
                with connection.cursor() as cur:
                    cur.execute("SET lock_timeout = '5s'")
                self.assertEqual(jobs.dispatch(), 0)
                command.assert_not_called()
                self.assertEqual(JobRun.objects.get(pk=run.pk).status, "requested")
            finally:
                other.close()
                with connection.cursor() as cur:
                    cur.execute("RESET lock_timeout")
            self.assertEqual(jobs.dispatch(), 1)
            command.assert_called_once()








############################################################
# SweepTests
############################################################

class SweepTests(TestCase):

    def running(self, name, started_ago=timedelta(minutes=10)):
        return JobRun.objects.create(job=jobs.ensure_registered(name), status="running", trigger="cron",
                                     started_at=timezone.now() - started_ago, output_tail="half way")


    def test_a_ghost_run_is_swept(self):
        ghost = self.running("attribute_pending")
        self.assertEqual(jobs.sweep_interrupted(), 1)
        ghost.refresh_from_db()
        self.assertEqual(ghost.status, "failed")
        self.assertIsNotNone(ghost.finished_at)
        self.assertEqual(ghost.output_tail, "half way\n[interrupted — the process died]")
        self.assertEqual(jobs.sweep_interrupted(), 0)


    def test_a_truly_running_one_is_left_alone(self):
        live = self.running("attribute_pending")
        ghost = self.running("categorize_markets")
        with job_lock_held_elsewhere("attribute_pending"):
            self.assertEqual(jobs.sweep_interrupted(), 1)
        live.refresh_from_db()
        ghost.refresh_from_db()
        self.assertEqual((live.status, live.finished_at), ("running", None))
        self.assertEqual(ghost.status, "failed")


    def test_a_just_claimed_run_waits_for_the_next_pass(self):
        # dispatch commits "running" a moment before execute
        # takes the job lock — a sweeper in between must not
        # fail the run
        fresh = self.running("attribute_pending", started_ago=timedelta(seconds=1))
        self.assertEqual(jobs.sweep_interrupted(), 0)
        fresh.refresh_from_db()
        self.assertEqual(fresh.status, "running")








############################################################
# CrontabTests
############################################################
#
# cron/crontab is generated, never edited (print_crontab
# writes it): the committed file must be exactly what the
# registry renders, every scheduled job must be on it, no
# manual-only job may be, and no daily job may sit in
# 03:00–03:59 (the hour DST skips / repeats — cron runs on
# Europe/Vilnius time).
############################################################

class CrontabTests(SimpleTestCase):

    def test_the_committed_crontab_is_what_the_registry_renders(self):
        path = next((candidate for candidate in CRONTAB_CANDIDATES if candidate.is_file()), None)
        if path is None:
            raise SkipTest("cron/crontab not found — runTests.sh mounts ../cron at /cron")
        hint = "regenerate it: manage.py print_crontab > cron/crontab"
        self.assertMultiLineEqual(path.read_text(), render_crontab(), hint)
        self.assertEqual(path.read_bytes(), render_crontab().encode(), hint)


    def test_print_crontab_prints_exactly_the_rendering(self):
        out = StringIO()
        call_command("print_crontab", stdout=out)
        self.assertEqual(out.getvalue(), render_crontab())


    def test_every_scheduled_job_and_only_those(self):
        text = render_crontab()
        for job in JOBS.values():
            with self.subTest(job=job.name):
                line = f"docker exec polyscanner-django python3 manage.py run_job {job.name} >/dev/null 2>&1"
                if job.schedule is None:
                    self.assertNotIn(f" run_job {job.name} ", text)
                    continue
                self.assertIn(f"{job.schedule} {line}\n", text)
                self.assertEqual(len(job.schedule.split()), 5)
        self.assertIn("* * * * * docker exec -d polyscanner-django python3 manage.py run_requested_jobs\n", text)


    def test_no_daily_job_in_the_dst_hour(self):
        for job in JOBS.values():
            if job.schedule is None:
                continue
            hour = job.schedule.split()[1]
            if hour == "*" or hour.startswith("*/"):
                continue
            hours = set()
            for part in hour.split(","):
                base, _slash, step = part.partition("/")
                low, _dash, high = base.partition("-")
                hours |= set(range(int(low), int(high or low) + 1, int(step or 1)))
            with self.subTest(job=job.name, hours=sorted(hours)):
                self.assertNotIn(3, hours)
