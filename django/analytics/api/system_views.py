############################################################
#  [*] System endpoint — is the pipeline alive?
#
#  One cheap read of everything that says whether ingestion
#  works: the chain streams' live tails and backfill ledgers
#  (ScanSegment), the age of the newest chain fill, the
#  analytics handover flag, the trades compression policy
#  and the newest reconciliation run (IngestionCheck). No
#  RPC call is ever made here — the chain head is not
#  asked for, so lag is told in seconds: since the newest
#  chain fill and since each live tail last stepped.
#
#    GET /django/api/health — status, streams, freshness
############################################################


import time
from datetime import timedelta

from django.conf import settings
from django.db import DatabaseError, transaction
from django.db.models import Count, F, Sum
from django.http import JsonResponse
from django.utils import timezone

from polyscanner.models import IngestionCheck, ScanSegment

from .common import ApiError, aggregates_ready, api_view, fetch, rnd, to_api


# The ingest_live tick runs every 15 s: a live tail idle
# for longer than this, or a newest chain fill older than
# FILLS_STALE, marks the service degraded
LIVE_STALE = timedelta(minutes=5)
FILLS_STALE = timedelta(minutes=10)

# Every health statement is tiny — anything slower means
# the database is in trouble, and health must still answer
HEALTH_TIMEOUT_MS = 2000








############################################################
# stream_entry
############################################################
#
# The empty report skeleton of one chain stream, filled in
# by health_report. Discovery only counts as enabled when
# DISCOVERY_ENABLED is on (its tail does not move
# otherwise, and that is not a problem).
#
# Used by:
#   - health_report (below)
############################################################

def stream_entry(stream):
    return {
        "enabled": not stream.startswith("discovery") or settings.DISCOVERY_ENABLED,
        "live": None,
        "backfill": {
            "blocks_done": 0,
            "blocks_total": 0,
            "percent": None,
            "rows_written": 0,
            "segments": {status: 0 for status, _label in ScanSegment.STATUSES},
        },
    }








############################################################
# health_report
############################################################
#
# Builds the whole health document at `now` — seven small
# queries, each index-backed or over a tiny table:
#
#   - SELECT 1 (the round trip, reported as latency_ms)
#   - the live tails (≤ one ScanSegment row per stream)
#   - the backfill ledger, grouped by stream × status
#   - max(time) of chain fills in the last day — the
#     literal time bound confines it to the newest chunk,
#     and trades_time_idx answers it from its first entry
#   - the aggregates_ready flag
#   - the trades compression job — PAUSED on purpose while
#     the chain backfill writes into old weeks, so it is
#     reported as a flag, never as a problem. Read from
#     TimescaleDB's own catalog tables: the public
#     timescaledb_information.jobs view costs ~2× more to
#     plan on a fresh connection
#   - the newest IngestionCheck (checked_at index)
#
# latency_ms is the first round trip, so it includes the
# connection setup when the request had to open one (every
# request does unless CONN_MAX_AGE keeps connections).
# Returns the document; database errors propagate (health
# turns them into the 503 "down" answer).
#
# Used by:
#   - health (below)
############################################################

def health_report(now):
    problems = []


    # STEP 1: the database round trip
    # ===============================
    started = time.monotonic()
    fetch("SELECT 1", timeout_ms=HEALTH_TIMEOUT_MS)
    latency_ms = (time.monotonic() - started) * 1000


    # STEP 2: live tails and backfill ledgers per stream
    # ==================================================
    streams = {stream: stream_entry(stream) for stream, _label in ScanSegment.STREAMS}

    for segment in ScanSegment.objects.filter(end_block__isnull=True):
        entry = streams.setdefault(segment.stream, stream_entry(segment.stream))
        idle = (now - segment.updated_at).total_seconds()
        entry["live"] = {
            "start_block": segment.start_block,
            "next_block": segment.next_block,
            "rows_written": segment.rows_written,
            "updated_at": to_api(segment.updated_at),
            "seconds_since_update": rnd(idle, 1),
            "last_error": segment.last_error or None,
            "error_count": segment.error_count,
        }
        if entry["enabled"] and segment.last_error:
            problems.append(f"{segment.stream} live tail: last step failed — {segment.last_error[:200]}")
        if entry["enabled"] and idle > LIVE_STALE.total_seconds():
            problems.append(f"{segment.stream} live tail idle for {idle:.0f} s")

    ledger = (
        ScanSegment.objects.filter(end_block__isnull=False)
        .values("stream", "status")
        .annotate(
            segments=Count("id"),
            blocks_total=Sum(F("end_block") - F("start_block") + 1),
            blocks_done=Sum(F("next_block") - F("start_block")),
            rows_written=Sum("rows_written"),
        )
    )
    for group in ledger:
        backfill = streams.setdefault(group["stream"], stream_entry(group["stream"]))["backfill"]
        backfill["segments"][group["status"]] = group["segments"]
        backfill["blocks_total"] += group["blocks_total"]
        backfill["blocks_done"] += group["blocks_done"]
        backfill["rows_written"] += group["rows_written"]

    for stream, entry in streams.items():
        backfill = entry["backfill"]
        if backfill["blocks_total"]:
            backfill["percent"] = rnd(backfill["blocks_done"] / backfill["blocks_total"] * 100, 2)
        if entry["enabled"] and entry["live"] is None and stream not in ScanSegment.HISTORY_STREAMS:
            problems.append(f"{stream} has no live tail")
        if backfill["segments"].get("error"):
            problems.append(f"{backfill['segments']['error']} {stream} backfill segment(s) in error (retried automatically)")


    # STEP 3: the newest chain fill
    # =============================
    newest = fetch(
        "SELECT max(time) AS newest FROM trades WHERE source = 1 AND time > %s",
        [now - timedelta(days=1)], HEALTH_TIMEOUT_MS,
    )[0]["newest"]
    fill_age = (now - newest).total_seconds() if newest is not None else None
    if newest is None:
        problems.append("no chain fill in the last 24 h")
    elif fill_age > FILLS_STALE.total_seconds():
        problems.append(f"newest chain fill is {fill_age:.0f} s old")


    # STEP 4: flags — aggregates, compression, reconciliation
    # =======================================================
    ready = aggregates_ready()

    jobs = fetch("""
        SELECT j.id AS job_id, j.scheduled
        FROM _timescaledb_config.bgw_job j
        JOIN _timescaledb_catalog.hypertable h ON h.id = j.hypertable_id
        WHERE h.schema_name = 'public' AND h.table_name = 'trades' AND j.proc_name = 'policy_compression'
        ORDER BY j.id LIMIT 1
    """, timeout_ms=HEALTH_TIMEOUT_MS)
    compression = {"job_id": jobs[0]["job_id"], "scheduled": jobs[0]["scheduled"]} if jobs else None

    check = IngestionCheck.objects.defer("details").order_by("-checked_at").first()
    reconciliation = None
    if check is not None:
        reconciliation = {
            "checked_at": to_api(check.checked_at),
            "ok": check.ok,
            "windows": check.windows,
            "events_chain": check.events_chain,
            "missing": check.missing,
            "extra": check.extra,
            "ledger_holes": check.ledger_holes,
        }
        if not check.ok:
            problems.append(
                f"reconciliation at {reconciliation['checked_at']} failed: {check.missing} missing, "
                f"{check.extra} extra, {len(check.ledger_holes or [])} ledger hole(s)"
            )


    # STEP 5: the verdict
    # ===================
    return {
        "status": "degraded" if problems else "ok",
        "problems": problems,
        "time": to_api(now),
        "database": {"reachable": True, "latency_ms": rnd(latency_ms, 1)},
        "streams": streams,
        "last_chain_trade": {"time": to_api(newest), "seconds_ago": rnd(fill_age, 1)},
        "aggregates_ready": ready,
        "compression_policy": compression,
        "reconciliation": reconciliation,
    }








############################################################
# health
############################################################
#
# GET /django/api/health
#
# 200 with status "ok" or "degraded" (the `problems` list
# says why: a failed or idle live tail, stale chain fills,
# backfill segments in error, a failed reconciliation);
# 503 with status "down" when the database cannot be
# reached or does not answer within HEALTH_TIMEOUT_MS.
#
# Exempt from ATOMIC_REQUESTS: the request transaction
# would need the database before the view even runs, and a
# dead database must still get a JSON answer here.
#
# Used by:
#   - no frontend or monitor yet — swagger/swagger.yaml
#     documents it for the future ones
#   - analytics/tests/test_api.py (HealthTests)
############################################################

@transaction.non_atomic_requests
@api_view
def health(request):
    now = timezone.now()
    try:
        return JsonResponse(health_report(now))
    except (DatabaseError, ApiError) as error:
        reachable = isinstance(error, ApiError)
        reason = "database did not answer in time" if reachable else f"database unreachable ({type(error).__name__})"
        return JsonResponse({
            "status": "down",
            "problems": [reason],
            "time": to_api(now),
            "database": {"reachable": reachable, "latency_ms": None},
        }, status=503)
