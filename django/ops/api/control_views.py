############################################################
#  [*] Control API — the GUI's system panel
#
#    GET  /django/api/control/overview              — everything below, one call
#    POST /django/api/control/jobs/<name>           — {"enabled": bool}
#    POST /django/api/control/jobs/<name>/run       — {param: value} → {"job_run_id"}
#    GET  /django/api/control/jobs/runs             — ?limit=&name= history
#    GET  /django/api/control/jobs/runs/<id>        — one run (progress polling)
#    POST /django/api/control/streams/<stream>/pause — {"target": live|backfill, "paused": bool}
#    POST /django/api/control/segments/retry        — {"stream"} → {"reset": n}
#    POST /django/api/control/reconcile             — → {"job_run_id"}
#    POST /django/api/control/compression           — {"enabled": bool}
#    POST /django/api/control/candles/refresh       — {"since","until"} → {"job_run_id"}
#    GET  /django/api/control/audit                 — ?limit= recent actions
#
#  Every route needs a session (ops/auth.py middleware).
#  Actions never touch processes directly — the house stack
#  gives the API no docker socket: pauses are SystemState
#  switches the daemons read between steps, job runs are
#  queued JobRun rows the cron dispatcher executes within a
#  minute. Every POST, successful or not, leaves an AuditLog
#  row. No RPC call happens in any request: chain heads come
#  from the live daemon's heartbeat.
############################################################


import json
import re
from datetime import UTC, datetime, timedelta
from functools import wraps
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from django.conf import settings
from django.db import connection
from django.db.models import Count, F, Max, Sum
from django.http import JsonResponse
from django.utils import timezone

from analytics.api.common import ApiError, api_view, int_param, to_api
from analytics.models import AnalyticsState
from ops import jobs
from ops.models import AuditLog, JobRun
from polyscanner.ingest import segments
from polyscanner.ingest.control import is_paused, last_beat, set_paused
from polyscanner.models import IngestionCheck, ScanSegment

STREAMS = ("fills", "discovery")
TARGETS = ("live", "backfill")

# The live daemon ticks every 15 s: silent this long = down
LIVE_STALE = timedelta(minutes=2)

# Backfill workers step every few seconds: a running segment
# untouched this long has no live worker behind it
WORKER_STALE = timedelta(minutes=5)








############################################################
# action_view
############################################################
#
# Decorator for the POST routes: JSON body in
# request.json (400 if malformed), ApiError → JSON error,
# and one AuditLog row per call — ok or not, a malformed
# body included — with the acting account (linked, and its
# e-mail as recorded), the route's name and the body plus
# the URL parameters as params. The URL parameters win a
# key clash: a body {"name": …} must never rewrite which
# job the audit row names.
#
# Used by:
#   - every POST view below
############################################################

def action_view(name):
    def wrap(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method != "POST":
                return JsonResponse({"error": "method not allowed"}, status=405, headers={"Allow": "POST"})
            actor = {"user": request.current_user.email, "user_account": request.current_user}
            try:
                request.json = json.loads(request.body or b"{}")
                if not isinstance(request.json, dict):
                    raise ValueError
            except ValueError:
                AuditLog.objects.create(**actor, action=name, params=kwargs, ok=False, detail="malformed body")
                return JsonResponse({"error": "body must be a JSON object"}, status=400)
            params = {**request.json, **kwargs}
            try:
                result = view(request, *args, **kwargs)
            except ApiError as error:
                AuditLog.objects.create(**actor, action=name, params=params, ok=False, detail=error.message)
                return JsonResponse({"error": error.message}, status=error.status)
            AuditLog.objects.create(**actor, action=name, params=params, ok=True)
            return JsonResponse(result)
        return wrapper
    return wrap








############################################################
# _mask_url
############################################################
#
# RPC URLs carry API keys in their path (Alchemy/Infura
# /v2/<key>, Ankr /polygon/<key>, QuickNode /<token>/), in
# the query (drpc ?dkey=) or as user:password@ — show the
# scheme, host and shape, never a secret: the user info,
# every query value, the segment after a /vN/ and every
# path segment or query name of 16+ characters become ***.
# Over-masking a long but harmless segment is the accepted
# cost.
#
# Used by:
#   - overview (below) — config.rpc_urls
############################################################

def _mask_url(url):
    parts = urlsplit(url)
    netloc = parts.netloc if "@" not in parts.netloc else "***@" + parts.netloc.rpartition("@")[2]
    pieces = parts.path.split("/")
    path = "/".join(
        "***" if piece and (len(piece) >= 16 or (i and re.fullmatch(r"v[0-9]+", pieces[i - 1]))) else piece
        for i, piece in enumerate(pieces)
    )
    query = "&".join(
        ("***" if len(key) >= 16 else key) + "=***" for key, _value in parse_qsl(parts.query, keep_blank_values=True)
    )
    return urlunsplit((parts.scheme, netloc, path, query, ""))








############################################################
# _utc
############################################################
#
# A body's ISO-8601 date or date-time string as an aware
# UTC datetime — naive means UTC, like every time parameter
# of the read API (analytics/api/common.time_param).
# Anything else raises ValueError.
#
# Used by:
#   - candles_refresh (below)
############################################################

def _utc(raw):
    if not isinstance(raw, str):
        raise ValueError(f"not a string: {raw!r}")
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC)








############################################################
# _stream_state
############################################################
#
# One stream's live tail and backfill progress from the
# segment ledger; blocks_behind uses the chain head the live
# daemon last reported. The error list is the first five
# failed segments by block.
#
# Used by:
#   - overview (below) — streams and daemons.backfill
############################################################

def _stream_state(stream, safe_head):
    live = segments.live_segment(stream)
    backfill = ScanSegment.objects.filter(stream=stream, end_block__isnull=False)
    totals = backfill.aggregate(
        total=Sum(F("end_block") - F("start_block") + 1),
        done=Sum(F("next_block") - F("start_block")),
        rows=Sum("rows_written"),
    )
    by_status = {s: 0 for s in ("pending", "running", "done", "error")}
    by_status.update(dict(backfill.values_list("status").annotate(n=Count("id"))))
    total, done = totals["total"] or 0, totals["done"] or 0
    fresh = timezone.now() - WORKER_STALE

    return {
        "live": None if live is None else {
            "next_block": live.next_block,
            "blocks_behind": None if safe_head is None else max(0, safe_head + 1 - live.next_block),
            "rows": live.rows_written,
            "last_error": live.last_error or None,
            "updated_at": to_api(live.updated_at),
        },
        "backfill": {
            "blocks_done": done,
            "blocks_total": total,
            "percent": round(done / total * 100, 2) if total else None,
            "rows": totals["rows"] or 0,
            "segments": by_status,
            "workers": backfill.filter(status="running", updated_at__gte=fresh).count(),
            "errors": [
                {"start_block": s.start_block, "next_block": s.next_block, "error": s.last_error[:300]}
                for s in backfill.filter(status="error").order_by("start_block")[:5]
            ],
        },
        "paused": {target: is_paused(target, stream) for target in TARGETS},
    }








############################################################
# _jobs_state
############################################################
#
# The registry joined with its switches and latest runs.
# The jobs listed are those of ops/jobs.py — a retired job
# keeps its JobConfig row while its runs last, but is never
# listed here.
#
# Used by:
#   - overview (below) — jobs
############################################################

def _jobs_state():
    latest = {}
    for run in JobRun.objects.filter(pk__in=JobRun.objects.values("job").annotate(m=Max("pk")).values("m")):
        latest[run.job_id] = run
    running = set(JobRun.objects.filter(status="running").values_list("job", flat=True))

    out = []
    for job in jobs.JOBS.values():
        run = latest.get(job.name)
        out.append({
            "name": job.name,
            "description": job.description,
            "schedule": job.schedule,
            "params": list(job.params),
            "enabled": jobs.is_enabled(job.name),
            "running": job.name in running,
            "last_run": None if run is None else _run_json(run, tail=False),
        })
    return out








############################################################
# _run_json
############################################################
#
# One JobRun on the wire; `tail` adds its output_tail (the
# lists leave it out — it holds up to 20 000 characters).
# name is the job's name (job_id — JobConfig is keyed by
# it); requested_by the e-mail as recorded at the request.
#
# Used by:
#   - _jobs_state (above) — last_run
#   - job_runs, job_run_detail (below)
############################################################

def _run_json(run, tail=True):
    duration = None
    if run.started_at and run.finished_at:
        duration = round((run.finished_at - run.started_at).total_seconds(), 1)
    out = {
        "id": run.pk,
        "name": run.job_id,
        "status": run.status,
        "trigger": run.trigger,
        "args": run.args,
        "requested_by": run.requested_by or None,
        "requested_at": to_api(run.requested_at),
        "started_at": to_api(run.started_at),
        "finished_at": to_api(run.finished_at),
        "duration_s": duration,
    }
    if tail:
        out["output_tail"] = run.output_tail
    return out








############################################################
# overview
############################################################
#
# GET /django/api/control/overview
#
# The whole system panel in one response: streams, jobs,
# daemons, compression, candles watermark, analytics
# readiness, the newest reconciliation runs, database size
# and (masked) configuration.
#
# Used by:
#   - vite System page — polled every ~10 s
############################################################

@api_view
def overview(request):
    heartbeat = last_beat("live") or {}
    safe_head = heartbeat.get("safe_head")
    # The chain head: the tail's safe head is the finalized
    # block (a few blocks behind), or head − confirmations
    # while the RPC names none
    head_block = None
    if safe_head is not None:
        head_block = safe_head if heartbeat.get("finalized") else safe_head + settings.SCANNER_CONFIRMATIONS
    beat_at = datetime.fromisoformat(heartbeat["at"]) if heartbeat.get("at") else None

    with connection.cursor() as cur:
        cur.execute("""
            SELECT job_id, scheduled FROM timescaledb_information.jobs
            WHERE hypertable_name = 'trades' AND proc_name = 'policy_compression'
        """)
        compression = cur.fetchone()
        # Before any materialization the watermark is the minimum
        # timestamp (a BC date no Python datetime can hold)
        cur.execute("""
            SELECT CASE WHEN w > '1971-01-01' THEN w END FROM (
                SELECT _timescaledb_functions.to_timestamp(_timescaledb_functions.cagg_watermark(h.id)) AS w
                FROM _timescaledb_catalog.continuous_agg ca
                JOIN _timescaledb_catalog.hypertable h ON h.id = ca.mat_hypertable_id
                WHERE ca.user_view_name = 'market_candles_1h'
            ) watermark
        """)
        watermark = cur.fetchone()
        cur.execute("SELECT pg_database_size(current_database()), approximate_row_count('trades')")
        db_size, trades_estimate = cur.fetchone()

    ready = AnalyticsState.objects.filter(name="aggregates_ready", enabled=True).exists()
    progress = AnalyticsState.objects.filter(name="bootstrap_progress").values_list("value", flat=True).first()
    fresh = timezone.now() - WORKER_STALE
    streams = {stream: _stream_state(stream, safe_head) for stream in STREAMS}
    materialized = watermark[0] if watermark else None

    return JsonResponse({
        "time": to_api(timezone.now()),
        "head_block": head_block,
        "streams": streams,
        "jobs": _jobs_state(),
        "daemons": {
            "live": {"alive": bool(beat_at and timezone.now() - beat_at < LIVE_STALE), "last_tick_at": to_api(beat_at)},
            "backfill": {stream: {"workers": streams[stream]["backfill"]["workers"]} for stream in STREAMS},
        },
        "compression": None if compression is None else {"job_id": compression[0], "scheduled": compression[1]},
        "candles": {"materialized_until": to_api(materialized)},
        "analytics": {"aggregates_ready": ready, "bootstrap_progress": json.loads(progress) if progress else []},
        "reconciliation": [
            {"checked_at": to_api(c.checked_at), "ok": c.ok, "windows": c.windows, "events_chain": c.events_chain,
             "missing": c.missing, "extra": c.extra, "ledger_holes": c.ledger_holes}
            for c in IngestionCheck.objects.order_by("-checked_at")[:10]
        ],
        "database": {"size_bytes": db_size, "trades_estimate": trades_estimate},
        "config": {
            "rpc_urls": [_mask_url(u) for u in settings.POLYGON_RPC_URLS],
            "chunk_size": settings.SCANNER_CHUNK_SIZE,
            "confirmations": settings.SCANNER_CONFIRMATIONS,
            "discovery_enabled": settings.DISCOVERY_ENABLED,
        },
    })








############################################################
# job_toggle
############################################################
#
# POST /django/api/control/jobs/<name>
#
# {"enabled": bool}. A disabled job's cron runs are
# recorded as skipped; manual runs still work.
#
# Used by:
#   - vite System page — the jobs table switch
############################################################

@action_view("job_toggle")
def job_toggle(request, name):
    if name not in jobs.JOBS:
        raise ApiError(404, f"unknown job {name}")
    enabled = request.json.get("enabled")
    if not isinstance(enabled, bool):
        raise ApiError(400, "enabled must be true or false")
    jobs.set_enabled(name, enabled, by=request.current_user)
    return {"name": name, "enabled": enabled}








############################################################
# job_run
############################################################
#
# POST /django/api/control/jobs/<name>/run
#
# Body: the job's declared params (e.g. refresh_candles:
# {"since","until"}). Queues the run; the cron dispatcher
# starts it within a minute.
#
# Used by:
#   - vite System page — "run now"
############################################################

@action_view("job_run")
def job_run(request, name):
    if name not in jobs.JOBS:
        raise ApiError(404, f"unknown job {name}")
    try:
        run = jobs.request(name, request.json, by=request.current_user)
    except ValueError as error:
        raise ApiError(400, str(error))
    return {"job_run_id": run.pk}








############################################################
# job_runs
############################################################
#
# GET /django/api/control/jobs/runs
#
# Run history, newest first, optionally one job's only
# (?name= — a job of ops/jobs.py; a retired one is a 400
# like any unknown name, while its runs still show in the
# unfiltered history), without the output tails.
#
# Used by:
#   - vite System page — the run history table
############################################################

@api_view
def job_runs(request):
    limit = int_param(request, "limit", 50, 1, 500)
    runs = JobRun.objects.order_by("-pk")
    name = request.GET.get("name")
    if name:
        if name not in jobs.JOBS:
            raise ApiError(400, f"unknown job {name}")
        runs = runs.filter(job=name)
    return JsonResponse({"runs": [_run_json(r, tail=False) for r in runs[:limit]]})








############################################################
# job_run_detail
############################################################
#
# GET /django/api/control/jobs/runs/<run_id>
#
# One run with its output tail — the GUI polls it after
# "run now" until the status is final.
#
# Used by:
#   - vite System page — manual run progress
############################################################

@api_view
def job_run_detail(request, run_id):
    run = JobRun.objects.filter(pk=run_id).first()
    if run is None:
        raise ApiError(404, f"no job run {run_id}")
    return JsonResponse(_run_json(run))








############################################################
# stream_pause
############################################################
#
# POST /django/api/control/streams/<stream>/pause
#
# {"target": "live"|"backfill", "paused": bool}. Takes
# effect after the step in flight: the live daemon checks
# every tick, backfill workers before every step.
#
# Used by:
#   - vite System page — stream switches
############################################################

@action_view("stream_pause")
def stream_pause(request, stream):
    if stream not in STREAMS:
        raise ApiError(404, f"unknown stream {stream}")
    target, paused = request.json.get("target"), request.json.get("paused")
    if target not in TARGETS or not isinstance(paused, bool):
        raise ApiError(400, "body must be {\"target\": \"live\"|\"backfill\", \"paused\": bool}")
    set_paused(target, stream, paused, by=request.current_user)
    return {"stream": stream, "target": target, "paused": paused}








############################################################
# segments_retry
############################################################
#
# POST /django/api/control/segments/retry
#
# {"stream"}: failed backfill segments back to pending with
# a clean error count — they are re-claimed at once instead
# of after the error back-off.
#
# Used by:
#   - vite System page — "retry failed segments"
############################################################

@action_view("segments_retry")
def segments_retry(request):
    stream = request.json.get("stream")
    if stream not in STREAMS:
        raise ApiError(400, "stream must be fills or discovery")
    reset = ScanSegment.objects.filter(stream=stream, status="error", end_block__isnull=False).update(
        status="pending", error_count=0, worker="",
    )
    return {"stream": stream, "reset": reset}








############################################################
# reconcile
############################################################
#
# POST /django/api/control/reconcile
#
# Queues the verify_ingestion job now.
#
# Used by:
#   - vite System page — "run reconciliation"
############################################################

@action_view("reconcile")
def reconcile(request):
    run = jobs.request("verify_ingestion", {}, by=request.current_user)
    return {"job_run_id": run.pk}








############################################################
# compression
############################################################
#
# POST /django/api/control/compression
#
# {"enabled": bool} — the trades compression policy (paused
# while the V2 backfill writes into old time ranges; resume
# it once the fills backfill is done).
#
# Used by:
#   - vite System page — compression switch
############################################################

@action_view("compression")
def compression(request):
    enabled = request.json.get("enabled")
    if not isinstance(enabled, bool):
        raise ApiError(400, "enabled must be true or false")
    with connection.cursor() as cur:
        cur.execute("""
            SELECT job_id FROM timescaledb_information.jobs
            WHERE hypertable_name = 'trades' AND proc_name = 'policy_compression'
        """)
        row = cur.fetchone()
        if row is None:
            raise ApiError(404, "no compression policy on trades")
        cur.execute("SELECT alter_job(%s, scheduled => %s)", [row[0], enabled])
    return {"job_id": row[0], "scheduled": enabled}








############################################################
# candles_refresh
############################################################
#
# POST /django/api/control/candles/refresh
#
# {"since", "until"} (ISO-8601 date or date-time strings,
# naive = UTC; until optional = now) — queues
# refresh_candles over that range. The job gets both bounds
# converted to naive UTC: the command reads naive times as
# UTC and would silently drop an offset.
#
# Used by:
#   - vite System page — candles form
############################################################

@action_view("candles_refresh")
def candles_refresh(request):
    since, until = request.json.get("since"), request.json.get("until")
    try:
        start = _utc(since)
        end = _utc(until) if until not in (None, "") else None
    except ValueError:
        raise ApiError(400, "since/until must be ISO dates, e.g. 2026-05-01")
    if end is not None and end <= start:
        raise ApiError(400, "until must be after since")
    values = {"since": start.replace(tzinfo=None).isoformat(), "until": end and end.replace(tzinfo=None).isoformat()}
    run = jobs.request("refresh_candles", values, by=request.current_user)
    return {"job_run_id": run.pk}








############################################################
# audit
############################################################
#
# GET /django/api/control/audit
#
# Newest control actions and logins first (id breaks ties,
# so the order is stable).
#
# Used by:
#   - vite System page — audit log
############################################################

@api_view
def audit(request):
    limit = int_param(request, "limit", 100, 1, 1000)
    return JsonResponse({"entries": [
        {"at": to_api(a.at), "user": a.user, "action": a.action, "params": a.params, "ok": a.ok,
         "detail": a.detail or None}
        for a in AuditLog.objects.order_by("-at", "-id")[:limit]
    ]})
