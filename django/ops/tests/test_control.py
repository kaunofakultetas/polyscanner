############################################################
#  [*] Control API tests — the system panel
#
#  Every /django/api/control/* route through the real
#  middleware, logged in as an administrator, against the
#  throwaway database of runTests.sh. Pinned: the overview's
#  shape at every nesting level against swagger/swagger.yaml
#  (and its numbers, from hand-made segments, runs and
#  heartbeats), masked RPC URLs, every POST's body
#  validation (400s, 404s for unknown jobs and streams, 405
#  for GET), the audit row every action leaves — ok, failed
#  or malformed, linked to the account — the pause switches
#  as the daemons read them (ingest/control.is_paused),
#  segment retries touching only error segments, the job
#  switch behind is_enabled, a queued run followed through
#  the history and detail routes and the dispatcher, a
#  retired job seen in the run history only, and
#  compression: a 404 without a policy (the migrations
#  create none), alter_job with one.
############################################################


import json
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.db import connection
from django.test import override_settings
from django.utils import timezone

from analytics.models import AnalyticsState
from analytics.tests.test_api import ApiTestCase
from ops import jobs
from ops.api.control_views import STREAMS, TARGETS
from ops.models import AuditLog, JobConfig, JobRun
from ops.tests.support import ADMIN_EMAIL
from polyscanner.ingest.control import beat, is_paused, set_paused
from polyscanner.models import IngestionCheck, ScanSegment, SystemState

OVERVIEW = "/django/api/control/overview"
RUNS = "/django/api/control/jobs/runs"
AUDIT = "/django/api/control/audit"
RECONCILE = "/django/api/control/reconcile"
COMPRESSION = "/django/api/control/compression"
CANDLES = "/django/api/control/candles/refresh"
RETRY = "/django/api/control/segments/retry"

# One valid path per POST route
ACTIONS = [
    "/django/api/control/jobs/refresh_candles",
    "/django/api/control/jobs/refresh_candles/run",
    "/django/api/control/streams/fills/pause",
    RETRY,
    RECONCILE,
    COMPRESSION,
    CANDLES,
]

MALFORMED_BODY = {"error": "body must be a JSON object"}








############################################################
# ControlTestCase
############################################################
#
# analytics' ApiTestCase — the logged-in client, get,
# assertBadRequest, assertMatchesSchema — plus post for the
# actions.
#
# Used by:
#   - every test class below
############################################################

class ControlTestCase(ApiTestCase):






    ############################################################
    # post
    ############################################################
    #
    # POSTs a JSON body — or `raw` text exactly as given, for
    # the malformed ones — asserts the status and the JSON
    # content type, returns the decoded answer.
    #
    # Used by:
    #   - every action test below
    ############################################################

    def post(self, path, body=None, status=200, raw=None):
        data = raw if raw is not None else json.dumps({} if body is None else body)
        response = self.client.post(path, data=data, content_type="application/json")
        self.assertEqual(response.status_code, status, response.content[:500])
        self.assertTrue(response["Content-Type"].startswith("application/json"), response["Content-Type"])
        return response.json()








############################################################
# OverviewTests
############################################################
#
# The fills stream gets a live tail and one backfill segment
# per status (one running segment stale, so one worker
# counts), discovery gets nothing; the live daemon has
# ticked; two jobs have runs; one job is switched off.
############################################################

class OverviewTests(ControlTestCase):

    def setUp(self):
        super().setUp()
        ScanSegment.objects.create(stream="fills", start_block=1000, end_block=None, next_block=1500,
                                   status="running", rows_written=42)
        ScanSegment.objects.create(stream="fills", start_block=0, end_block=99, next_block=100, status="done",
                                   rows_written=10)
        ScanSegment.objects.create(stream="fills", start_block=100, end_block=199, next_block=150, status="running",
                                   rows_written=5)
        stale = ScanSegment.objects.create(stream="fills", start_block=200, end_block=299, next_block=200,
                                           status="running")
        ScanSegment.objects.filter(pk=stale.pk).update(updated_at=self.now - timedelta(minutes=10))
        ScanSegment.objects.create(stream="fills", start_block=300, end_block=399, next_block=320, status="error",
                                   last_error="RpcError: " + "x" * 400)
        beat("live", safe_head=1600)
        set_paused("backfill", "fills", True)
        jobs.set_enabled("categorize_markets", False)
        JobRun.objects.create(job_id="attribute_pending", status="ok", trigger="cron",
                              started_at=self.now - timedelta(seconds=5), finished_at=self.now - timedelta(seconds=1.5))
        JobRun.objects.create(job_id="verify_ingestion", status="running", trigger="manual", started_at=self.now,
                              requested_by=ADMIN_EMAIL, requested_by_account=self.admin)
        IngestionCheck.objects.create(windows=20, events_chain=100, ok=True)
        IngestionCheck.objects.create(windows=20, events_chain=90, missing=1, ok=False)
        AnalyticsState.objects.update_or_create(name="bootstrap_progress", defaults={"value": '["markets", "wm0"]'})


    def test_the_shape_is_the_swagger_schema_at_every_level(self):
        body = self.get(OVERVIEW)
        self.assertMatchesSchema(body, "ControlOverview")
        self.assertMatchesSchema(body["streams"], "ControlStreams")
        for name, stream in body["streams"].items():
            with self.subTest(stream=name):
                self.assertMatchesSchema(stream, "ControlStream")
                self.assertMatchesSchema(stream["backfill"], "ControlStreamBackfill")
                self.assertMatchesSchema(stream["backfill"]["segments"], "SegmentCounts")
                self.assertMatchesSchema(stream["paused"], "StreamPauses")
                for error in stream["backfill"]["errors"]:
                    self.assertMatchesSchema(error, "SegmentError")
        self.assertMatchesSchema(body["streams"]["fills"]["live"], "ControlStreamLive")
        self.assertIsNone(body["streams"]["discovery"]["live"])

        self.assertEqual(len(body["jobs"]), len(jobs.JOBS))
        for job in body["jobs"]:
            with self.subTest(job=job["name"]):
                self.assertMatchesSchema(job, "ControlJob")
                if job["last_run"] is not None:
                    self.assertMatchesSchema(job["last_run"], "JobRun")

        self.assertMatchesSchema(body["daemons"], "ControlDaemons")
        self.assertMatchesSchema(body["daemons"]["live"], "LiveDaemon")
        self.assertMatchesSchema(body["daemons"]["backfill"], "BackfillDaemons")
        for daemon in body["daemons"]["backfill"].values():
            self.assertMatchesSchema(daemon, "BackfillDaemon")
        # The migrations register no compression policy
        self.assertIsNone(body["compression"])
        self.assertMatchesSchema(body["candles"], "ControlCandles")
        self.assertMatchesSchema(body["analytics"], "ControlAnalytics")
        for check in body["reconciliation"]:
            self.assertMatchesSchema(check, "ReconciliationRun")
        self.assertMatchesSchema(body["database"], "ControlDatabase")
        self.assertMatchesSchema(body["config"], "ControlConfig")


    def test_the_numbers(self):
        body = self.get(OVERVIEW)
        self.assertTrue(body["time"].endswith("Z"))
        self.assertEqual(body["head_block"], 1600 + settings.SCANNER_CONFIRMATIONS)
        # Following finality, the safe head is (nearly) the head
        beat("live", safe_head=1600, finalized=True)
        self.assertEqual(self.get(OVERVIEW)["head_block"], 1600)

        fills = body["streams"]["fills"]
        self.assertEqual({key: fills["live"][key] for key in ("next_block", "blocks_behind", "rows", "last_error")},
                         {"next_block": 1500, "blocks_behind": 101, "rows": 42, "last_error": None})
        backfill = fills["backfill"]
        self.assertEqual((backfill["blocks_done"], backfill["blocks_total"], backfill["percent"], backfill["rows"]),
                         (100 + 50 + 0 + 20, 400, 42.5, 15))
        self.assertEqual(backfill["segments"], {"pending": 0, "running": 2, "done": 1, "error": 1})
        self.assertEqual(backfill["workers"], 1)
        self.assertEqual(backfill["errors"], [{"start_block": 300, "next_block": 320, "error": ("RpcError: " + "x" * 400)[:300]}])
        self.assertEqual(fills["paused"], {"live": False, "backfill": True})
        self.assertEqual(body["streams"]["discovery"]["paused"], {"live": False, "backfill": False})
        self.assertEqual(body["streams"]["discovery"]["backfill"]["percent"], None)

        by_name = {job["name"]: job for job in body["jobs"]}
        self.assertEqual(list(by_name), list(jobs.JOBS))
        self.assertEqual((by_name["attribute_pending"]["enabled"], by_name["categorize_markets"]["enabled"]),
                         (True, False))
        self.assertEqual((by_name["refresh_candles"]["schedule"], by_name["refresh_candles"]["params"]),
                         (None, ["since", "until"]))
        last = by_name["attribute_pending"]["last_run"]
        self.assertEqual((last["status"], last["trigger"], last["duration_s"], last["requested_by"]), ("ok", "cron", 3.5, None))
        self.assertTrue(by_name["verify_ingestion"]["running"])
        self.assertEqual(by_name["verify_ingestion"]["last_run"]["requested_by"], ADMIN_EMAIL)
        self.assertIsNone(by_name["rebuild_wallet_stats"]["last_run"])

        self.assertTrue(body["daemons"]["live"]["alive"])
        self.assertEqual(body["daemons"]["backfill"], {"fills": {"workers": 1}, "discovery": {"workers": 0}})
        self.assertEqual(body["candles"], {"materialized_until": None})
        self.assertEqual(body["analytics"], {"aggregates_ready": False, "bootstrap_progress": ["markets", "wm0"]})
        self.assertEqual([check["ok"] for check in body["reconciliation"]], [False, True])
        self.assertGreater(body["database"]["size_bytes"], 0)
        self.assertGreaterEqual(body["database"]["trades_estimate"], 0)
        self.assertEqual(
            {key: body["config"][key] for key in ("chunk_size", "confirmations", "discovery_enabled")},
            {"chunk_size": settings.SCANNER_CHUNK_SIZE, "confirmations": settings.SCANNER_CONFIRMATIONS,
             "discovery_enabled": settings.DISCOVERY_ENABLED},
        )


    def test_an_idle_system_keeps_the_shape(self):
        ScanSegment.objects.all().delete()
        SystemState.objects.all().delete()
        AnalyticsState.objects.filter(name="bootstrap_progress").delete()
        body = self.get(OVERVIEW)
        self.assertIsNone(body["head_block"])
        self.assertEqual(body["daemons"]["live"], {"alive": False, "last_tick_at": None})
        self.assertEqual(body["analytics"]["bootstrap_progress"], [])
        for stream in body["streams"].values():
            self.assertIsNone(stream["live"])
            self.assertEqual(stream["backfill"]["segments"], {"pending": 0, "running": 0, "done": 0, "error": 0})
            self.assertMatchesSchema(stream["backfill"], "ControlStreamBackfill")


    def test_a_silent_live_daemon_is_not_alive(self):
        SystemState.objects.filter(name="heartbeat.live").update(
            value=json.dumps({"at": (timezone.now() - timedelta(minutes=3)).isoformat(), "safe_head": 1600}),
        )
        self.assertFalse(self.get(OVERVIEW)["daemons"]["live"]["alive"])


    def test_rpc_urls_never_show_a_secret(self):
        secrets = ["alchemyKEY123", "0123456789abcdef0123456789abcdef", "a" * 64, "b" * 40, "dkeySECRET", "hunter2"]
        urls = [
            "https://polygon.drpc.org",
            f"https://polygon-mainnet.g.alchemy.com/v2/{secrets[0]}",
            f"https://polygon-mainnet.infura.io/v3/{secrets[1]}",
            f"https://rpc.ankr.com/polygon/{secrets[2]}",
            f"https://x.matic.quiknode.pro/{secrets[3]}/",
            f"https://lb.drpc.org/ogrpc?network=polygon&dkey={secrets[4]}",
            f"https://rpc:{secrets[5]}@node.example:8545/rpc",
        ]
        with override_settings(POLYGON_RPC_URLS=urls):
            body = self.get(OVERVIEW)
        self.assertEqual(body["config"]["rpc_urls"], [
            "https://polygon.drpc.org",
            "https://polygon-mainnet.g.alchemy.com/v2/***",
            "https://polygon-mainnet.infura.io/v3/***",
            "https://rpc.ankr.com/polygon/***",
            "https://x.matic.quiknode.pro/***/",
            "https://lb.drpc.org/ogrpc?network=***&dkey=***",
            "https://***@node.example:8545/rpc",
        ])
        text = json.dumps(body)
        for secret in secrets:
            self.assertNotIn(secret, text)


    def test_get_only(self):
        response = self.client.post(OVERVIEW)
        self.assertEqual((response.status_code, response["Allow"]), (405, "GET"))








############################################################
# ValidationTests
############################################################
#
# Every POST validates its body before it does anything —
# and nothing it refused was queued or switched.
############################################################

class ValidationTests(ControlTestCase):

    def test_every_action_refuses_a_non_object_body(self):
        for path in ACTIONS:
            for raw in ("{", "[]", "null", '"on"', "5", "true"):
                with self.subTest(path=path, body=raw):
                    self.assertEqual(self.post(path, raw=raw, status=400), MALFORMED_BODY)


    def test_every_action_is_post_only(self):
        for path in ACTIONS:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual((response.status_code, response["Allow"]), (405, "POST"))


    def test_job_toggle(self):
        for body in ({}, {"enabled": "yes"}, {"enabled": 1}, {"enabled": None}):
            with self.subTest(body=body):
                self.assertEqual(self.post("/django/api/control/jobs/housekeeping", body, status=400),
                                 {"error": "enabled must be true or false"})
        self.assertEqual(self.post("/django/api/control/jobs/nope", {"enabled": True}, status=404),
                         {"error": "unknown job nope"})
        # No switch was touched, no row made for the unknown job
        self.assertFalse(JobConfig.objects.exclude(updated_by="").exists())
        self.assertFalse(JobConfig.objects.filter(name="nope").exists())


    def test_job_run(self):
        self.assertIn("takes no parameter(s) days",
                      self.post("/django/api/control/jobs/refresh_candles/run", {"days": 3}, status=400)["error"])
        self.assertIn("takes no parameter(s) windows",
                      self.post("/django/api/control/jobs/verify_ingestion/run", {"windows": 500}, status=400)["error"])
        self.assertEqual(self.post("/django/api/control/jobs/nope/run", status=404), {"error": "unknown job nope"})
        self.assertFalse(JobRun.objects.exists())


    def test_stream_pause(self):
        expected = {"error": 'body must be {"target": "live"|"backfill", "paused": bool}'}
        for body in ({}, {"target": "both", "paused": True}, {"target": "live"}, {"target": "live", "paused": "yes"},
                     {"target": ["live"], "paused": True}):
            with self.subTest(body=body):
                self.assertEqual(self.post("/django/api/control/streams/fills/pause", body, status=400), expected)
        self.assertEqual(self.post("/django/api/control/streams/trades/pause", {"target": "live", "paused": True},
                                   status=404), {"error": "unknown stream trades"})
        self.assertFalse(SystemState.objects.filter(name__startswith="pause.").exists())


    def test_segments_retry(self):
        for body in ({}, {"stream": "trades"}, {"stream": ["fills"]}):
            with self.subTest(body=body):
                self.assertEqual(self.post(RETRY, body, status=400), {"error": "stream must be fills or discovery"})


    def test_compression(self):
        for body in ({}, {"enabled": "no"}, {"enabled": 0}):
            with self.subTest(body=body):
                self.assertEqual(self.post(COMPRESSION, body, status=400), {"error": "enabled must be true or false"})


    def test_candles_refresh(self):
        not_iso = {"error": "since/until must be ISO dates, e.g. 2026-05-01"}
        for body in ({}, {"since": "yesterday"}, {"since": 20260501}, {"since": "2026-05-01", "until": "soon"},
                     {"since": "2026-05-01", "until": 0}):
            with self.subTest(body=body):
                self.assertEqual(self.post(CANDLES, body, status=400), not_iso)
        after = {"error": "until must be after since"}
        for body in ({"since": "2026-05-02", "until": "2026-05-01"}, {"since": "2026-05-01", "until": "2026-05-01"},
                     # the same instant, written two ways
                     {"since": "2026-05-01T03:00:00+03:00", "until": "2026-05-01T00:00:00Z"}):
            with self.subTest(body=body):
                self.assertEqual(self.post(CANDLES, body, status=400), after)
        self.assertFalse(JobRun.objects.exists())


    def test_candles_refresh_mixes_naive_and_aware_times(self):
        # A naive since with an aware until used to crash the
        # comparison (a 500); the job gets both in UTC
        run_id = self.post(CANDLES, {"since": "2026-05-01", "until": "2026-05-02T03:00:00+03:00"})["job_run_id"]
        self.assertEqual(JobRun.objects.get(pk=run_id).args,
                         ["--since", "2026-05-01T00:00:00", "--until", "2026-05-02T00:00:00"])
        run_id = self.post(CANDLES, {"since": "2026-05-01T03:00:00+03:00", "until": None})["job_run_id"]
        self.assertEqual(JobRun.objects.get(pk=run_id).args, ["--since", "2026-05-01T00:00:00"])








############################################################
# AuditTests
############################################################

class AuditTests(ControlTestCase):

    def test_ok_failed_and_malformed_actions_are_audited(self):
        self.post("/django/api/control/streams/fills/pause", {"target": "live", "paused": True})
        self.post("/django/api/control/streams/fills/pause", {"target": "sideways", "paused": True}, status=400)
        self.post("/django/api/control/jobs/nope", {"enabled": True}, status=404)
        self.post(RETRY, raw="[", status=400)
        self.post(COMPRESSION, {"enabled": True}, status=404)
        self.assertEqual(list(AuditLog.objects.order_by("id").values_list("user", "action", "params", "ok", "detail")), [
            (ADMIN_EMAIL, "stream_pause", {"stream": "fills", "target": "live", "paused": True}, True, ""),
            (ADMIN_EMAIL, "stream_pause", {"stream": "fills", "target": "sideways", "paused": True}, False,
             'body must be {"target": "live"|"backfill", "paused": bool}'),
            (ADMIN_EMAIL, "job_toggle", {"name": "nope", "enabled": True}, False, "unknown job nope"),
            (ADMIN_EMAIL, "segments_retry", {}, False, "malformed body"),
            (ADMIN_EMAIL, "compression", {"enabled": True}, False, "no compression policy on trades"),
        ])
        self.assertEqual(set(AuditLog.objects.values_list("user_account", flat=True)), {self.admin.pk})
        switch = SystemState.objects.get(name="pause.live.fills")
        self.assertEqual((switch.updated_by, switch.updated_by_account_id), (ADMIN_EMAIL, self.admin.pk))


    def test_url_parameters_win_over_the_body(self):
        self.post("/django/api/control/jobs/housekeeping", {"enabled": False, "name": "attribute_pending"})
        self.assertEqual(AuditLog.objects.get().params, {"name": "housekeeping", "enabled": False})
        self.assertFalse(jobs.is_enabled("housekeeping"))
        untouched = JobConfig.objects.get(name="attribute_pending")
        self.assertEqual((untouched.enabled, untouched.updated_by, untouched.updated_by_account), (True, "", None))


    def test_the_audit_route_lists_newest_first(self):
        self.post(RECONCILE)
        self.post(RETRY, {"stream": "discovery"})
        AuditLog.objects.create(user="stranger@polyscanner.test", action="login_failed", ok=False, detail="unknown account")

        body = self.get(AUDIT)
        self.assertMatchesSchema(body, "AuditLog")
        entries = body["entries"]
        for entry in entries:
            self.assertMatchesSchema(entry, "AuditEntry")
        self.assertEqual([entry["action"] for entry in entries], ["login_failed", "segments_retry", "reconcile"])
        self.assertEqual((entries[0]["user"], entries[0]["ok"], entries[0]["detail"], entries[0]["params"]),
                         ("stranger@polyscanner.test", False, "unknown account", {}))
        self.assertEqual((entries[1]["params"], entries[1]["detail"]), ({"stream": "discovery"}, None))
        self.assertTrue(entries[0]["at"].endswith("Z"))

        self.assertEqual(len(self.get(AUDIT + "?limit=2")["entries"]), 2)
        self.assertBadRequest(AUDIT + "?limit=0", "limit must be between 1 and 1000")
        self.assertBadRequest(AUDIT + "?limit=1001", "limit must be between 1 and 1000")
        self.assertBadRequest(AUDIT + "?limit=many", "limit must be an integer")








############################################################
# StreamPauseTests
############################################################

class StreamPauseTests(ControlTestCase):

    def test_pause_round_trip_as_the_daemons_read_it(self):
        for stream in STREAMS:
            for target in TARGETS:
                with self.subTest(stream=stream, target=target):
                    path = f"/django/api/control/streams/{stream}/pause"
                    body = self.post(path, {"target": target, "paused": True})
                    self.assertEqual(body, {"stream": stream, "target": target, "paused": True})
                    self.assertMatchesSchema(body, "StreamPause")
                    self.assertEqual(
                        {(s, t) for s in STREAMS for t in TARGETS if is_paused(t, s)}, {(stream, target)},
                    )
                    self.assertTrue(self.get(OVERVIEW)["streams"][stream]["paused"][target])
                    self.assertEqual(SystemState.objects.get(name=f"pause.{target}.{stream}").updated_by, ADMIN_EMAIL)

                    self.post(path, {"target": target, "paused": False})
                    self.assertFalse(is_paused(target, stream))








############################################################
# SegmentsRetryTests
############################################################

class SegmentsRetryTests(ControlTestCase):

    def test_only_error_backfill_segments_of_the_stream_are_reset(self):
        def segment(stream, start, status, end_offset=99):
            return ScanSegment.objects.create(
                stream=stream, start_block=start, end_block=None if end_offset is None else start + end_offset,
                next_block=start, status=status, error_count=3, worker="w1", last_error="boom",
            )

        failed = [segment("fills", 0, "error"), segment("fills", 100, "error")]
        others = [segment("fills", 200, "pending"), segment("fills", 300, "running"), segment("fills", 400, "done"),
                  segment("discovery", 0, "error"), segment("fills", 5000, "error", end_offset=None)]

        body = self.post(RETRY, {"stream": "fills"})
        self.assertEqual(body, {"stream": "fills", "reset": 2})
        self.assertMatchesSchema(body, "SegmentsRetry")
        for row in failed:
            row.refresh_from_db()
            # the error text stays for the record
            self.assertEqual((row.status, row.error_count, row.worker, row.last_error), ("pending", 0, "", "boom"))
        for row in others:
            before = (row.status, row.error_count, row.worker)
            row.refresh_from_db()
            self.assertEqual((row.status, row.error_count, row.worker), before, row)
        self.assertEqual(self.post(RETRY, {"stream": "fills"})["reset"], 0)








############################################################
# JobControlTests
############################################################

class JobControlTests(ControlTestCase):

    def test_the_toggle_is_what_is_enabled_reads(self):
        body = self.post("/django/api/control/jobs/housekeeping", {"enabled": False})
        self.assertEqual(body, {"name": "housekeeping", "enabled": False})
        self.assertMatchesSchema(body, "JobToggle")
        self.assertFalse(jobs.is_enabled("housekeeping"))
        switch = JobConfig.objects.get(name="housekeeping")
        self.assertEqual((switch.updated_by, switch.updated_by_account), (ADMIN_EMAIL, self.admin))

        self.post("/django/api/control/jobs/housekeeping", {"enabled": True})
        self.post("/django/api/control/jobs/attribute_pending", {"enabled": False})
        self.assertFalse(jobs.is_enabled("attribute_pending"))
        by_name = {job["name"]: job for job in self.get(OVERVIEW)["jobs"]}
        self.assertEqual((by_name["housekeeping"]["enabled"], by_name["attribute_pending"]["enabled"]), (True, False))
        # ... and the next cron run of it is a recorded skip
        with mock.patch("ops.jobs.call_command") as command:
            self.assertEqual(jobs.execute("attribute_pending").status, "skipped")
        command.assert_not_called()


    def test_a_queued_run_through_history_detail_and_the_dispatcher(self):
        body = self.post("/django/api/control/jobs/refresh_candles/run", {"since": "2026-05-01", "until": ""})
        self.assertMatchesSchema(body, "JobRunQueued")
        run_id = body["job_run_id"]
        run = JobRun.objects.get(pk=run_id)
        self.assertEqual((run.job_id, run.status, run.trigger, run.args, run.requested_by, run.requested_by_account),
                         ("refresh_candles", "requested", "manual", ["--since", "2026-05-01"], ADMIN_EMAIL, self.admin))

        history = self.get(RUNS)
        self.assertMatchesSchema(history, "JobRunList")
        self.assertEqual([entry["id"] for entry in history["runs"]], [run_id])
        self.assertMatchesSchema(history["runs"][0], "JobRun")

        detail = self.get(f"{RUNS}/{run_id}")
        self.assertMatchesSchema(detail, "JobRun", "JobRunOutput")
        self.assertEqual((detail["status"], detail["started_at"], detail["duration_s"], detail["output_tail"]),
                         ("requested", None, None, ""))

        with mock.patch("ops.jobs.call_command", side_effect=lambda *args, **kwargs: kwargs["stdout"].write("done\n")):
            self.assertEqual(jobs.dispatch(), 1)
        detail = self.get(f"{RUNS}/{run_id}")
        self.assertEqual((detail["status"], detail["output_tail"]), ("ok", "done\n"))
        self.assertGreaterEqual(detail["duration_s"], 0)
        self.assertTrue(detail["finished_at"].endswith("Z"))


    def test_history_filters_and_validation(self):
        reconcile = self.post(RECONCILE)["job_run_id"]
        candles = self.post(CANDLES, {"since": "2026-05-01"})["job_run_id"]
        study = self.post("/django/api/control/jobs/load_research/run", {"study": "calibration"})["job_run_id"]

        self.assertEqual([entry["id"] for entry in self.get(RUNS)["runs"]], [study, candles, reconcile])
        self.assertEqual([entry["id"] for entry in self.get(RUNS + "?limit=1")["runs"]], [study])
        verify = self.get(RUNS + "?name=verify_ingestion")["runs"]
        self.assertEqual([(entry["id"], entry["name"], entry["args"]) for entry in verify],
                         [(reconcile, "verify_ingestion", [])])
        self.assertEqual(JobRun.objects.get(pk=study).args, ["--study", "calibration"])
        self.assertEqual(JobRun.objects.get(pk=candles).args, ["--since", "2026-05-01T00:00:00"])

        self.assertBadRequest(RUNS + "?name=nope", "unknown job nope")
        self.assertBadRequest(RUNS + "?limit=0", "limit must be between 1 and 500")
        self.assertBadRequest(RUNS + "?limit=501", "limit must be between 1 and 500")
        self.assertEqual(self.get(f"{RUNS}/999999", status=404), {"error": "no job run 999999"})
        self.assertEqual(self.get(f"{RUNS}/nope", status=404), {"error": "not found"})


    def test_reconcile_takes_an_empty_body(self):
        body = self.post(RECONCILE, raw="")
        run = JobRun.objects.get(pk=body["job_run_id"])
        self.assertEqual((run.job_id, run.status, run.requested_by_account),
                         ("verify_ingestion", "requested", self.admin))


    def test_a_retired_job_is_history_only(self):
        # Its registry row and runs remain; the registry's job
        # list, the switch, "run now" and the history filter
        # know only the jobs of ops/jobs.py
        JobConfig.objects.create(name="sync_markets", retired_at=self.now)
        old = JobRun.objects.create(job_id="sync_markets", status="ok", trigger="cron")
        self.assertNotIn("sync_markets", [job["name"] for job in self.get(OVERVIEW)["jobs"]])
        self.assertEqual(len(self.get(OVERVIEW)["jobs"]), len(jobs.JOBS))
        self.assertEqual([(entry["id"], entry["name"]) for entry in self.get(RUNS)["runs"]], [(old.pk, "sync_markets")])
        self.assertBadRequest(RUNS + "?name=sync_markets", "unknown job sync_markets")
        self.assertEqual(self.post("/django/api/control/jobs/sync_markets", {"enabled": False}, status=404),
                         {"error": "unknown job sync_markets"})
        self.assertEqual(self.post("/django/api/control/jobs/sync_markets/run", status=404),
                         {"error": "unknown job sync_markets"})








############################################################
# CompressionTests
############################################################
#
# The migrations register no compression policy on trades
# (the tape loader does, in production), so the plain case
# is the 404; with one added inside the test transaction,
# the route really alter_job()s it.
############################################################

class CompressionTests(ControlTestCase):

    def policy(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT job_id, scheduled FROM timescaledb_information.jobs
                WHERE hypertable_name = 'trades' AND proc_name = 'policy_compression'
            """)
            return cur.fetchone()


    def test_without_a_policy_it_is_a_404(self):
        self.assertIsNone(self.policy())
        self.assertEqual(self.post(COMPRESSION, {"enabled": False}, status=404),
                         {"error": "no compression policy on trades"})


    def test_with_a_policy_it_switches_the_job(self):
        with connection.cursor() as cur:
            cur.execute("SELECT add_compression_policy('trades', INTERVAL '30 days')")
            job_id = cur.fetchone()[0]

        body = self.post(COMPRESSION, {"enabled": False})
        self.assertEqual(body, {"job_id": job_id, "scheduled": False})
        self.assertMatchesSchema(body, "CompressionState")
        self.assertEqual(self.policy(), (job_id, False))
        self.assertEqual(self.get(OVERVIEW)["compression"], {"job_id": job_id, "scheduled": False})

        self.post(COMPRESSION, {"enabled": True})
        self.assertEqual(self.policy(), (job_id, True))
        self.assertEqual(AuditLog.objects.filter(action="compression", ok=True).count(), 2)
