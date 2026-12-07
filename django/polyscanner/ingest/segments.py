############################################################
#  [*] Segments — resumable, exactly-once block streams
#
#  Chain ingestion is a set of ScanSegment rows per stream
#  ("fills", "discovery"): fixed backfill ranges claimed by
#  backfill workers, and one live tail (end_block NULL)
#  advanced by the ingest_live task. Two more streams have
#  backfill ranges only — "fills_v3" and "discovery_v3", the
#  history of the 2026 contract generation from before the
#  live tails read it. A stream object has
#
#    fetch(rpc, a, b)    — network only, returns a payload
#    write(cur, payload) — database only, returns row count
#
#  and run_step() glues them together. Exactly-once is the
#  step transaction: the rows and the segment's next_block
#  advance commit together, behind a compare-and-swap on
#  next_block — a crashed step leaves nothing, and a second
#  worker that grabbed the same segment after a lease expiry
#  finds next_block moved and aborts without writing.
#
#  Ordering rule: a fill can only be attributed once its
#  market is in the catalog, so backfill fills never run past
#  the discovery frontier (fills_backfill_limit) and live
#  fills never past live discovery (fills_live_limit). The
#  parquet catalog already covers markets created up to
#  CATALOG_SNAPSHOT_BLOCK. The V3 history keeps the same
#  rule between its own two streams (backfill_limit).
#
#  The V3 exchange's fills are split between two streams at
#  one block, v3_fills_from: "fills_v3" segments end just
#  below it, the live "fills" tail reads that exchange from
#  it on. The block is not stored anywhere else — it is the
#  end of the last planned "fills_v3" segment plus one, so
#  planning that history (plan_v3_history) is what hands the
#  exchange to the live tail, and the two cannot overlap.
############################################################


import logging
import time
from datetime import timedelta

from django.conf import settings
from django.db import connection, transaction
from django.db.models import F, Min, Max, Q
from django.utils import timezone

from ..models import ScanSegment
from .contracts import CATALOG_SNAPSHOT_BLOCK

logger = logging.getLogger(__name__)

# A running segment whose worker has not stepped for this long
# is considered abandoned and may be claimed again
LEASE = timedelta(minutes=15)

# A failed segment is retried after this pause
ERROR_RETRY = timedelta(minutes=5)








############################################################
# SegmentMoved
############################################################
#
# Raised inside a step transaction when the segment's
# next_block is no longer the one this step started from —
# another worker advanced it. The rollback discards this
# step's rows.
############################################################

class SegmentMoved(Exception):
    pass








############################################################
# plan
############################################################
#
# Splits [start, end] into fixed backfill segments of `size`
# blocks for one stream. Idempotent (ignore_conflicts on
# (stream, start_block)), so re-planning the same range is a
# no-op. Returns how many segments now exist in the range.
#
# Used by:
#   - prepare_chain_backfill management command
############################################################

def plan(stream, start, end, size):
    ScanSegment.objects.bulk_create([
        ScanSegment(stream=stream, start_block=s, end_block=min(s + size - 1, end), next_block=s)
        for s in range(start, end + 1, size)
    ], ignore_conflicts=True)
    return ScanSegment.objects.filter(stream=stream, start_block__gte=start, start_block__lte=end).count()








############################################################
# live_segment / ensure_live
############################################################
#
# The stream's live tail — the single row with end_block
# NULL. ensure_live creates it at start_block if missing.
#
# Used by:
#   - advance_live, the limits below, prepare_chain_backfill
############################################################

def live_segment(stream):
    return ScanSegment.objects.filter(stream=stream, end_block__isnull=True).first()


def ensure_live(stream, start_block):
    segment = live_segment(stream)
    if segment is None:
        segment = ScanSegment.objects.create(
            stream=stream, start_block=start_block, end_block=None,
            next_block=start_block, status="running",
        )
    return segment








############################################################
# discovery_frontier
############################################################
#
# The lowest block NOT yet covered by market discovery:
# every market created below it is in the catalog. That is
# the lowest next_block among unfinished discovery backfill
# segments, else the live tail's next_block — and never less
# than the catalog snapshot, which covers everything up to
# CATALOG_SNAPSHOT_BLOCK on its own.
#
# Used by:
#   - fills_backfill_limit (below), health endpoint
############################################################

def discovery_frontier():
    segments = ScanSegment.objects.filter(stream="discovery")
    backfill = segments.filter(end_block__isnull=False)
    # Segments wholly below the catalog snapshot (the resolution
    # catch-up of 2026-04-13 → cutover) never gate fills: every
    # market created there is in the catalog already
    lowest_open = (backfill.filter(end_block__gt=CATALOG_SNAPSHOT_BLOCK)
                   .exclude(status="done").aggregate(m=Min("next_block"))["m"])

    if lowest_open is not None:
        frontier = lowest_open
    else:
        live = segments.filter(end_block__isnull=True).first()
        if live is not None:
            frontier = live.next_block
        else:
            frontier = (backfill.aggregate(m=Max("end_block"))["m"] or 0) + 1

    return max(frontier, CATALOG_SNAPSHOT_BLOCK + 1)








############################################################
# fills_backfill_frontier
############################################################
#
# The lowest block a fills backfill has NOT written yet —
# the lowest next_block among the unfinished segments of
# either fills stream, None once they are all done. Every
# trades row below it is final (segments are exactly-once),
# so jobs working behind the backfill (compression, markout
# folds) stop there.
#
# Used by:
#   - compress_backfilled command, analytics/markouts.py
############################################################

def fills_backfill_frontier():
    return (ScanSegment.objects.filter(stream__in=("fills", "fills_v3"), end_block__isnull=False)
            .exclude(status="done").aggregate(m=Min("next_block"))["m"])








############################################################
# v3_fills_from / v3_fills_complete_from
############################################################
#
# v3_fills_from: the first block whose V3 exchange fills the
# live "fills" tail reads — the block after the last planned
# "fills_v3" segment, None while no such segment exists (the
# live tail then reads no V3 fill at all).
#
# v3_fills_complete_from: the first block from which every
# V3 fill is in trades as far as the streams have read —
# above every unfinished "fills_v3" segment, or the start of
# the planned history once it is all done. None with
# v3_fills_from.
#
# Used by:
#   - ingest_live command — FillsStream.v3_from, each tick
#   - ingest/verify.py — whether a sampled window should
#     hold the V3 exchange's fills
#   - plan_v3_history command — refuses to plan twice
############################################################

def v3_fills_from():
    last = ScanSegment.objects.filter(stream="fills_v3").aggregate(m=Max("end_block"))["m"]
    return None if last is None else last + 1


def v3_fills_complete_from():
    history = ScanSegment.objects.filter(stream="fills_v3")
    unfinished = history.exclude(status="done").aggregate(m=Max("end_block"))["m"]
    if unfinished is not None:
        return unfinished + 1
    return history.aggregate(m=Min("start_block"))["m"]








############################################################
# fills_backfill_limit / fills_live_limit
############################################################
#
# The highest block the fills stream may process. Backfill:
# strictly below the contiguous discovery frontier, so every
# backfilled fill is attributed at write time. Live: behind
# LIVE discovery only — markets created in the not-yet-
# backfilled gap would otherwise stall realtime ingestion;
# their few live rows get patched by attribute_pending.
# With discovery disabled the live tail runs ungated.
#
# Used by:
#   - backfill_limit (below), tasks.ingest_live
############################################################

def fills_backfill_limit():
    return discovery_frontier() - 1


def fills_live_limit(safe_head):
    if not settings.DISCOVERY_ENABLED:
        return safe_head
    live = live_segment("discovery")
    return safe_head if live is None else min(safe_head, live.next_block - 1)








############################################################
# backfill_limit
############################################################
#
# The highest block a backfill stream may process, None for
# no limit. The two fills streams wait for their discovery:
# "fills" for the CTF's (fills_backfill_limit), "fills_v3"
# for the lowest block the V3 discovery history has not
# read yet — no limit once that history is done. The
# discovery streams wait for nothing.
#
# Used by:
#   - backfill command — claims and steps
############################################################

def backfill_limit(stream):
    if stream == "fills":
        return fills_backfill_limit()
    if stream == "fills_v3":
        lowest = (ScanSegment.objects.filter(stream="discovery_v3", end_block__isnull=False)
                  .exclude(status="done").aggregate(m=Min("next_block"))["m"])
        return None if lowest is None else lowest - 1
    return None








############################################################
# claim
############################################################
#
# Hands one backfill segment of `stream` to `worker`:
# pending ones first, then abandoned running ones (lease
# expired), then failed ones past ERROR_RETRY — lowest
# start_block first (the highest with `newest_first`),
# skipping rows another worker holds. `max_block` keeps a
# claim below a limit (the discovery frontier for fills).
# Returns the segment or None.
#
# Used by:
#   - backfill management command — its worker loop
############################################################

def claim(stream, worker, max_block=None, newest_first=False):
    now = timezone.now()
    with transaction.atomic():
        candidates = (
            ScanSegment.objects.select_for_update(skip_locked=True)
            .filter(stream=stream, end_block__isnull=False)
            .filter(
                Q(status="pending")
                | Q(status="running", updated_at__lt=now - LEASE)
                | Q(status="error", updated_at__lt=now - ERROR_RETRY)
            )
        )
        if max_block is not None:
            candidates = candidates.filter(next_block__lte=max_block)

        segment = candidates.order_by("-start_block" if newest_first else "start_block").first()
        if segment is None:
            return None

        ScanSegment.objects.filter(pk=segment.pk).update(status="running", worker=worker, updated_at=now)
        segment.status, segment.worker = "running", worker
        return segment








############################################################
# run_step
############################################################
#
# Processes one step [a, b] of `segment`: a = next_block,
# b = a + span - 1 capped by the segment end and
# `limit_block`. Returns (b, rows) or None when there is
# nothing to do yet (limit reached).
############################################################

def run_step(segment, stream, rpc, span, limit_block, worker=""):
    a = segment.next_block
    b = a + span - 1
    if segment.end_block is not None:
        b = min(b, segment.end_block)
    b = min(b, limit_block)
    if b < a:
        return None


    # STEP 1: fetch outside any transaction — a slow RPC must
    # not hold database locks
    # ======================================================
    payload = stream.fetch(rpc, a, b)


    # STEP 2: CAS on next_block, write, advance — one commit
    # ======================================================
    with transaction.atomic():
        still_ours = (
            ScanSegment.objects.select_for_update()
            .filter(pk=segment.pk, next_block=a)
            .exists()
        )
        if not still_ours:
            raise SegmentMoved(f"{segment} moved away from {a}")

        with connection.cursor() as cur:
            rows = stream.write(cur, payload)

        done = segment.end_block is not None and b >= segment.end_block
        ScanSegment.objects.filter(pk=segment.pk).update(
            next_block=b + 1,
            rows_written=F("rows_written") + rows,
            status="done" if done else "running",
            worker=worker,
            last_error="",
            error_count=0,
            updated_at=timezone.now(),
        )

    segment.next_block = b + 1
    segment.status = "done" if done else "running"
    return b, rows








############################################################
# record_error
############################################################
#
# Marks a failed step on its segment: backfill segments go
# to status "error" (re-claimable after ERROR_RETRY), the
# live tail keeps running and just records the message.
#
# Used by:
#   - advance_live (below), backfill command
############################################################

def record_error(segment, error):
    ScanSegment.objects.filter(pk=segment.pk).update(
        status="running" if segment.end_block is None else "error",
        last_error=f"{type(error).__name__}: {error}"[:2000],
        error_count=F("error_count") + 1,
        updated_at=timezone.now(),
    )








############################################################
# advance_live
############################################################
#
# Advances a stream's live tail up to `limit_block` in
# SCANNER_CHUNK_SIZE steps until caught up or `deadline`
# (time.monotonic()) passes. Returns (steps, rows). A step
# error is recorded on the segment and ends this run — the
# next live tick retries from the same next_block.
#
# Used by:
#   - tasks.ingest_live
############################################################

def advance_live(stream, rpc, limit_block, deadline):
    segment = live_segment(stream.name)
    if segment is None:
        return 0, 0

    steps = rows = 0
    while time.monotonic() < deadline:
        try:
            result = run_step(segment, stream, rpc, settings.SCANNER_CHUNK_SIZE, limit_block, worker="live")
        except Exception as e:
            logger.exception("live %s step failed at %s", stream.name, segment.next_block)
            record_error(segment, e)
            break
        if result is None:
            break
        steps += 1
        rows += result[1]
    return steps, rows
