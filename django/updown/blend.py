############################################################
#  [*] Blend — the market + fair value forecaster (nightly)
#
#  research/crypto_updown FINDINGS §3 "Blend": the market
#  price and the Binance fair value carry comparable,
#  separate information, and a logistic blend of the two
#  beat the market in every TEST horizon × phase:
#
#    logit(P) = b0 + b_m·logit(p_mkt) + b_f·logit(FV_cal)
#
#  This is the first PREDICTION the platform serves, so it
#  is refitted and re-validated every night and only served
#  while it is proven:
#
#    build_panel — the checkpoint panel (UpdownCheckpoint):
#        every resolved, unflagged window of the trailing
#        TRAILING_DAYS whose fills are fully ingested, at the
#        research checkpoints f = 0.1 … 0.9, 0.95, 0.99:
#        FV_cal as the live endpoint computes it (current
#        fairvalue parameters and timing) and p_mkt = p1 of
#        the last maker fill at most FRESH_S old. Built once
#        per window (a day's windows ≈ 34k bounded index
#        probes on trades); a change of the FV parameters
#        rebuilds the rows it tagged
#    refit — per horizon × phase (early f ≤ 0.35, mid ≤ 0.75,
#        late) and pooled ("all"), on the rows with a fresh
#        market price: the first TRAIN_SHARE of the windows
#        (by start) train, the rest test. Logistic regression
#        by Newton / IRLS on the 3 parameters, ridge RIDGE on
#        the slopes. Every attempt is stored (UpdownBlend)
#
#  ADOPTION RULE — a fit is served only if, on its TEST
#  rows (never seen by the fit):
#
#    1. there is data: ≥ MIN_ROWS train and test rows, and
#       the test spans ≥ MIN_TEST_DAYS days (a day bootstrap
#       needs days)
#    2. both weights are positive (b_m, b_f > 0 — the
#       research's model; a negative weight is a sign of a
#       degenerate fit)
#    3. its log-loss beats the fair value alone (point)
#    4. its log-loss beats the market alone, and the day-
#       bootstrap 95% CI of (blend − market) lies entirely
#       below 0
#
#  Otherwise the attempt is recorded with its reason and the
#  previously adopted fit stays in service — or none. A
#  served fit must also be younger than SERVE_MAX_AGE and
#  computed under the fair-value parameters in force.
#  serving_fits / annotate apply it to the live windows:
#  p_blend only where the market's last maker price is at
#  most FRESH_S old (as in training), for open windows.
############################################################


import hashlib
import json
import logging
import math
import time
from datetime import datetime, timedelta, timezone

import numpy as np
from django.db import connection, transaction
from django.utils import timezone as dj_timezone

from polyscanner.ingest.segments import v3_fills_complete_from
from polyscanner.models import ScanSegment

from . import fairvalue, reference
from .identify import HORIZON_S, NOT_SHADOWED_SQL
from .models import PHASES, UpdownBlend

logger = logging.getLogger(__name__)

# The research checkpoints (fractions of the window); their
# phases (models.PHASES, phase_of) are fitted one by one
FRACS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99]

# p_mkt: the last maker fill at most this old (the research's
# fresh-price bound; also what p_blend demands live)
FRESH_S = 10

# The panel: windows of the trailing days; rows kept longer
TRAILING_DAYS = 30
KEEP_DAYS = 45

# The fit: time split, data minimums, ridge on the slopes,
# the research's probability clip, bootstrap draws
TRAIN_SHARE = 0.7
MIN_ROWS = 500
MIN_TEST_DAYS = 3
RIDGE = 1.0
CLIP = 0.001
N_BOOT = 1000

# A fit is served this long at most
SERVE_MAX_AGE = timedelta(days=14)

# Fills of a window must be ingested this far around it
INGEST_MARGIN_S = 600

_FITS_CACHE = {"at": 0.0, "fits": None}








############################################################
# fv_version
############################################################
#
# A short tag of the fair-value parameters in force (k, ε,
# s, σ estimators, the reference offsets of the priced
# horizons, and the V3 feeds' parameters and sampling):
# panel rows and fits carry it, and nothing computed under
# another version is used. The proxy timing of the unpriced
# 1h / 1d is no fair-value parameter, so it stays out:
# adding it left the September parameters' tag (and the
# panel and fits built under it) as they were.
#
# Used by:
#   - build_panel, refit, serving_fits (below)
#   - updown/efficiency.py — run
############################################################

def fv_version():
    spec = {"params": fairvalue.PARAMS,
            "offsets": {h: fairvalue.REFERENCE_OFFSET_S[h] for h in fairvalue.PRICED_HORIZONS},
            "noise": fairvalue.NOISE_BP, "pooled": fairvalue.POOLED_NOISE_BP,
            "v3": {"params": fairvalue.V3_PARAMS, "noise": fairvalue.V3_NOISE_BP,
                   "average_s": fairvalue.V3_AVERAGE_S, "shift_s": fairvalue.V3_SHIFT_S}}
    return hashlib.sha1(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:12]








############################################################
# phase_of
############################################################
#
# The research's phase bucket of a window fraction f:
# early (0, 0.35], mid (0.35, 0.75], late above; None
# before the start.
#
# Used by:
#   - build_panel, annotate (below)
############################################################

def phase_of(f):
    if f <= 0:
        return None
    return "early" if f <= 0.35 else "mid" if f <= 0.75 else "late"








############################################################
# logit / sigmoid / logloss
############################################################
#
# With the research's clip (0.001) — numpy arrays.
#
# Used by:
#   - fit_logistic, evaluate, predict (below)
############################################################

def logit(p):
    p = np.clip(np.asarray(p, dtype=float), CLIP, 1 - CLIP)
    return np.log(p / (1 - p))


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.asarray(x, dtype=float)))


def logloss(p, y):
    p = np.clip(np.asarray(p, dtype=float), CLIP, 1 - CLIP)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))








############################################################
# fit_logistic
############################################################
#
# Newton / IRLS for logistic regression on the columns of X
# (the first is the intercept), maximizing the log-
# likelihood minus RIDGE/2·Σ slope² (the intercept carries
# only a 1e-6 guard). Returns the coefficient vector.
#
# Used by:
#   - fit_cell (below), tests
############################################################

def fit_logistic(X, y, ridge=RIDGE, iterations=100):
    beta = np.zeros(X.shape[1])
    penalty = np.full(X.shape[1], float(ridge))
    penalty[0] = 1e-6
    for _ in range(iterations):
        mu = sigmoid(X @ beta)
        gradient = X.T @ (y - mu) - penalty * beta
        hessian = (X * (mu * (1 - mu))[:, None]).T @ X + np.diag(penalty)
        step = np.linalg.solve(hessian, gradient)
        beta = beta + step
        if np.max(np.abs(step)) < 1e-10:
            break
    return beta








############################################################
# day_ci
############################################################
#
# The mean of x and its 95% CI from a bootstrap over the
# clusters (days): N_BOOT multinomial redraws of the days.
#
# Used by:
#   - fit_cell (below)
############################################################

def day_ci(x, clusters, seed=7):
    x = np.asarray(x, dtype=float)
    uniq, codes = np.unique(np.asarray(clusters), return_inverse=True)
    sums = np.bincount(codes, weights=x, minlength=len(uniq))
    counts = np.bincount(codes, minlength=len(uniq)).astype(float)
    draws = np.random.default_rng(seed).multinomial(len(uniq), np.full(len(uniq), 1 / len(uniq)), size=N_BOOT)
    boot = (draws @ sums) / np.maximum(draws @ counts, 1e-12)
    return float(sums.sum() / counts.sum()), float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))








############################################################
# decide
############################################################
#
# The adoption rule of the file header on one scored fit:
# (adopted, reason). Pure — the tests pin it.
#
# Used by:
#   - fit_cell (below), tests
############################################################

def decide(n_train, n_test, days_test, b_m, b_f, ll_blend, ll_market, ll_fv, d_market_hi):
    if n_train < MIN_ROWS or n_test < MIN_ROWS:
        return False, f"too few rows: {n_train} train / {n_test} test (need {MIN_ROWS} each)"
    if days_test < MIN_TEST_DAYS:
        return False, f"test spans {days_test} day(s) — a day bootstrap needs {MIN_TEST_DAYS}"
    if not (b_m > 0 and b_f > 0):
        return False, f"degenerate weights b_m={b_m:.3f}, b_f={b_f:.3f}"
    if not ll_blend < ll_fv:
        return False, f"does not beat the fair value alone ({ll_blend:.4f} vs {ll_fv:.4f})"
    if not ll_blend < ll_market:
        return False, f"does not beat the market alone ({ll_blend:.4f} vs {ll_market:.4f})"
    if not d_market_hi < 0:
        return False, f"blend − market CI reaches {d_market_hi:+.4f} ≥ 0"
    return True, (f"beats the market ({ll_blend:.4f} vs {ll_market:.4f}, CI < 0) and the fair value "
                  f"({ll_fv:.4f})")








############################################################
# fit_cell
############################################################
#
# One horizon × phase: split, fit on TRAIN, score on TEST
# once, decide, store an UpdownBlend row. `rows` = dict of
# numpy arrays (start, p_mkt, fv_cal, up) of that cell;
# `cut` = the horizon's TRAIN/TEST boundary (unix seconds).
# Returns the stored row.
#
# Used by:
#   - refit (below)
############################################################

def fit_cell(horizon, phase, rows, cut, version):
    train = rows["start"] < cut
    test = ~train
    n_train, n_test = int(train.sum()), int(test.sum())
    days = rows["start"] // 86400
    record = UpdownBlend(horizon=horizon, phase=phase, n_train=n_train, n_test=n_test,
                         days_test=int(len(np.unique(days[test]))), fv_version=version)
    if n_train:
        record.train_start = datetime.fromtimestamp(int(rows["start"][train].min()), timezone.utc)
        record.train_end = datetime.fromtimestamp(int(rows["start"][train].max()), timezone.utc)
    if n_test:
        record.test_start = datetime.fromtimestamp(int(rows["start"][test].min()), timezone.utc)
        record.test_end = datetime.fromtimestamp(int(rows["start"][test].max()), timezone.utc)
    if n_train < MIN_ROWS or n_test < MIN_ROWS:
        record.adopted, record.reason = decide(n_train, n_test, record.days_test, 0, 0, 0, 0, 0, 0)
        record.save()
        return record


    # STEP 1: fit on TRAIN
    # ====================
    X = np.column_stack([np.ones(len(rows["up"])), logit(rows["p_mkt"]), logit(rows["fv_cal"])])
    y = rows["up"].astype(float)
    b0, b_m, b_f = fit_logistic(X[train], y[train])


    # STEP 2: score on TEST, once — blend vs market vs FV
    # ===================================================
    blend = logloss(sigmoid(X[test] @ np.array([b0, b_m, b_f])), y[test])
    market = logloss(rows["p_mkt"][test], y[test])
    fv = logloss(rows["fv_cal"][test], y[test])
    record.b0, record.b_m, record.b_f = float(b0), float(b_m), float(b_f)
    record.ll_blend, record.ll_market, record.ll_fv = float(blend.mean()), float(market.mean()), float(fv.mean())
    record.d_market, record.d_market_lo, record.d_market_hi = day_ci(blend - market, days[test])
    record.d_fv, record.d_fv_lo, record.d_fv_hi = day_ci(blend - fv, days[test])
    record.adopted, record.reason = decide(n_train, n_test, record.days_test, record.b_m, record.b_f,
                                           record.ll_blend, record.ll_market, record.ll_fv, record.d_market_hi)
    record.save()
    return record








############################################################
# _block_time
############################################################
#
# The time of a block in unix seconds, read off the creation
# blocks and times of updown_window: interpolated between
# the nearest creation at or below the block and the nearest
# above it (they are minutes apart; INGEST_MARGIN_S covers
# the error), the nearest one's time when the block lies
# beyond the last, None while the table is empty.
#
# Used by:
#   - fills_ingested, v3_fills_ingested_from (below)
############################################################

def _block_time(cur, block):
    cur.execute("""
        (SELECT created_block, extract(epoch FROM created_ts)::bigint FROM updown_window
         WHERE created_block <= %s ORDER BY created_block DESC LIMIT 1)
        UNION ALL
        (SELECT created_block, extract(epoch FROM created_ts)::bigint FROM updown_window
         WHERE created_block > %s ORDER BY created_block LIMIT 1)
    """, [block, block])
    found = cur.fetchall()
    if len(found) == 2 and found[1][0] != found[0][0]:
        (b0, t0), (b1, t1) = found
        return t0 + (block - b0) * (t1 - t0) / (b1 - b0)
    return found[0][1] if found else None








############################################################
# fills_ingested
############################################################
#
# The time ranges [t0, t1) whose fills are completely in
# the trades table as far as the old exchanges go: the fills
# backfill segments that are done (merged) and the live
# tail's processed range, blocks turned into times by
# _block_time. The fills of the V3 exchange have a bound of
# their own (v3_fills_ingested_from, below).
#
# Used by:
#   - build_panel (below)
#   - updown/efficiency.py — run
############################################################

def fills_ingested(cur):
    ranges = []
    segments = ScanSegment.objects.filter(stream="fills")
    for s in segments.filter(end_block__isnull=False, status="done").order_by("start_block"):
        if ranges and s.start_block <= ranges[-1][1] + 1:
            ranges[-1][1] = max(ranges[-1][1], s.end_block)
        else:
            ranges.append([s.start_block, s.end_block])
    for s in segments.filter(end_block__isnull=True):
        ranges.append([s.start_block, s.next_block - 1])

    out = []
    for a, b in ranges:
        t0, t1 = _block_time(cur, a), _block_time(cur, b)
        if t0 is not None and t1 is not None and t1 > t0:
            out.append((t0 + INGEST_MARGIN_S, t1 - INGEST_MARGIN_S))
    return out








############################################################
# v3_fills_ingested_from
############################################################
#
# The time from which the V3 exchange's fills are completely
# in the trades table, or None while none of them counts as
# complete: the live tail reads that exchange only from the
# block its history was planned at, and the history below it
# arrives segment by segment (segments.v3_fills_complete_from
# is the block). A V3 window is ready for a statistic only
# when it lies above this bound — one from before it would
# be read with a part of its fills, or none.
#
# Used by:
#   - build_panel (below)
#   - updown/efficiency.py — run
############################################################

def v3_fills_ingested_from(cur):
    block = v3_fills_complete_from()
    at = None if block is None else _block_time(cur, block)
    return None if at is None else at + INGEST_MARGIN_S








############################################################
# _day_prices
############################################################
#
# One symbol's 1 s closes over [lo, hi) as a dense,
# forward-filled array (NaN before the first bar) and its
# 1 m bars from lo − the EWMA history: the inputs of every
# FV_cal of a panel day.
#
# Used by:
#   - build_panel (below)
############################################################

def _day_prices(cur, symbol, lo, hi):
    closes = reference.second_closes(cur, symbol, lo, hi)
    dense = np.full(hi - lo, np.nan)
    if closes:
        keys = np.fromiter(closes.keys(), dtype=np.int64)
        dense[keys - lo] = np.fromiter(closes.values(), dtype=float)
        # forward fill: each second takes the last bar at or before it
        last = np.where(np.isnan(dense), 0, np.arange(len(dense)))
        dense = dense[np.maximum.accumulate(last)]
    bars = reference.minute_bars(cur, [symbol], lo - (fairvalue.EWMA_LOOKBACK + 2) * 60, hi)[symbol]
    return dense, bars








############################################################
# _panel_rows
############################################################
#
# The checkpoint rows of one day's windows (condition, asset,
# horizon, start, end, up, whether it is a V3 window):
# FV_cal by the production functions (fairvalue.window_fv
# with the open sample and the settle estimate of the
# window's feed, σ from sigmas(), cached per minute), p_mkt
# from ONE bounded LATERAL read of trades (the last maker
# fill in [τ − FRESH_S, τ] per checkpoint, literal outer
# bounds so only the day's chunks are touched).
#
# Used by:
#   - build_panel (below)
############################################################

def _panel_rows(cur, windows, day, version):
    lo, hi = day - 300, day + 86400 + max(HORIZON_S[h] for h in fairvalue.PRICED_HORIZONS) + 120
    rows = []
    for asset in sorted({w[1] for w in windows}):
        if asset not in reference.ASSETS:
            continue
        symbol = reference.ASSETS[asset][1]
        dense, bars = _day_prices(cur, symbol, lo, hi)
        sigma_cache = {}

        def close(second):
            i = second - lo
            return float(dense[i]) if 0 <= i < len(dense) and dense[i] == dense[i] else None

        for cid, a, horizon, start, end, up, v3 in windows:
            if a != asset:
                continue
            h = HORIZON_S[horizon]
            s_open = fairvalue.boundary_sample(close, fairvalue.open_at(horizon, start, v3), v3)
            estimator = fairvalue.params_of(horizon, v3)["sigma"]
            for f in FRACS:
                tau = start + int(round(f * h))
                minute = tau // 60
                if (minute, estimator) not in sigma_cache:
                    sigma_cache[(minute, estimator)] = fairvalue.sigmas(bars, tau)[estimator]
                s_t = fairvalue.settle_estimate(close, horizon, end, tau, v3)
                _fv, fv_cal = fairvalue.window_fv(horizon, asset, start, end, tau, s_open, s_t,
                                                  sigma_cache[(minute, estimator)], v3)
                rows.append({"condition_id": cid, "f": f, "phase": phase_of(f), "tau": tau, "up": up,
                             "fv_cal": fv_cal, "fv_version": version})
    if not rows:
        return rows

    cur.execute("""
        SELECT c.cid, extract(epoch FROM c.tau)::bigint, extract(epoch FROM f.time)::bigint, f.p1
        FROM unnest(%s::text[], %s::timestamptz[]) AS c(cid, tau)
        CROSS JOIN LATERAL (
            SELECT time, CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END AS p1
            FROM trades
            WHERE condition_id = c.cid AND role = 'maker'
              AND time <= c.tau AND time >= c.tau - make_interval(secs => %s)
              AND time >= %s AND time < %s
            ORDER BY time DESC, block_number DESC, log_index DESC
            LIMIT 1
        ) f
    """, [[r["condition_id"] for r in rows], [datetime.fromtimestamp(r["tau"], timezone.utc) for r in rows],
          FRESH_S, datetime.fromtimestamp(lo, timezone.utc), datetime.fromtimestamp(hi, timezone.utc)])
    fresh = {(cid, tau): (t, p) for cid, tau, t, p in cur.fetchall()}
    for row in rows:
        hit = fresh.get((row["condition_id"], row["tau"]))
        row["p_mkt"], row["age_s"] = (hit[1], row["tau"] - hit[0]) if hit else (None, None)
    return rows








############################################################
# build_panel
############################################################
#
# Brings the checkpoint panel up to date (file header): rows
# of another FV version and rows of windows that started
# more than KEEP_DAYS ago go, then every resolved, unflagged
# window of a priced horizon (fairvalue.PRICED_HORIZONS — no
# 1h / 1d) of the trailing TRAILING_DAYS without rows, whose
# fills are completely ingested and whose market traded, is
# added — a UTC day at a time (one transaction each). An old
# window with a V3 one in its slot is never a candidate
# (identify.NOT_SHADOWED_SQL: it would be priced every night
# and never give a row), a V3 window only from where the V3
# exchange's fills are complete. A row
# stores only what is its own: the window's asset, horizon
# and start stay in updown_window. Returns the stats dict.
#
# Used by:
#   - refit_updown_blend command (cron, nightly)
############################################################

def build_panel(now=None, say=print):
    now = now or dj_timezone.now()
    version = fv_version()
    stats = {"days": 0, "windows": 0, "rows": 0, "fresh": 0, "skipped_not_ingested": 0}


    # STEP 1: retention (by the window's start) and stale
    # fair-value versions
    # ===================================================
    with connection.cursor() as cur:
        cur.execute("SET max_parallel_workers_per_gather = 0")
        cur.execute("""
            DELETE FROM updown_checkpoint c USING updown_window w
            WHERE w.condition_id = c.condition_id AND (w.start < %s OR c.fv_version <> %s)
        """, [now - timedelta(days=KEEP_DAYS), version])
        stats["deleted"] = cur.rowcount
        ingested = fills_ingested(cur)
        v3_from = v3_fills_ingested_from(cur)


        # STEP 2: the windows still missing from the panel
        # ================================================
        cur.execute(f"""
            SELECT w.condition_id, w.asset, w.horizon, extract(epoch FROM w.start)::bigint,
                   extract(epoch FROM w."end")::bigint, r.winning_index = 0, w.method = 'v3_request'
            FROM updown_window w
            JOIN polyscanner_market m ON m.condition_id = w.condition_id
            JOIN polyscanner_marketresolution r ON r.market_id = m.id
            WHERE w.start >= %s AND w."end" <= %s AND NOT w.ambiguous AND w.asset IS NOT NULL
              AND w.horizon = ANY(%s) AND r.winning_index IN (0, 1)
              AND NOT EXISTS (SELECT 1 FROM updown_checkpoint c WHERE c.condition_id = w.condition_id)
              AND {NOT_SHADOWED_SQL.format(w="w")}
              AND (w.method <> 'v3_request' OR w.start >= to_timestamp(%s))
        """, [now - timedelta(days=TRAILING_DAYS), now - timedelta(minutes=30), fairvalue.PRICED_HORIZONS,
              float("inf") if v3_from is None else v3_from])
        candidates = cur.fetchall()
    ready = [w for w in candidates if any(t0 <= w[3] and w[4] <= t1 for t0, t1 in ingested)]
    stats["skipped_not_ingested"] = len(candidates) - len(ready)
    by_day = {}
    for w in ready:
        by_day.setdefault(w[3] // 86400 * 86400, []).append(w)


    # STEP 3: day by day — FV_cal, the fresh market price, rows
    # =========================================================
    for day in sorted(by_day):
        started = time.monotonic()
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("SET LOCAL max_parallel_workers_per_gather = 0")
            rows = _panel_rows(cur, by_day[day], day, version)
            traded = {r["condition_id"] for r in rows if r["p_mkt"] is not None}
            rows = [r for r in rows if r["condition_id"] in traded]
            if rows:
                cur.execute("""
                    INSERT INTO updown_checkpoint (condition_id, f, phase, tau, up, fv_cal, p_mkt, age_s,
                                                   fv_version, built_at)
                    SELECT v.condition_id, v.f, v.phase, to_timestamp(v.tau), v.up, v.fv_cal, v.p_mkt, v.age_s,
                           v.fv_version, now()
                    FROM jsonb_to_recordset(%s::jsonb) AS v(condition_id text, f float8, phase text, tau bigint,
                         up boolean, fv_cal float8, p_mkt float8, age_s int, fv_version text)
                    ON CONFLICT (condition_id, f) DO NOTHING
                """, [json.dumps(rows)])
        stats["days"] += 1
        stats["windows"] += len(traded)
        stats["rows"] += len(rows)
        stats["fresh"] += sum(r["p_mkt"] is not None for r in rows)
        say(f"panel {datetime.fromtimestamp(day, timezone.utc):%Y-%m-%d}: {len(traded)} windows, {len(rows)} rows, "
            f"{sum(r['p_mkt'] is not None for r in rows)} with a fresh market price "
            f"({time.monotonic() - started:.0f} s)")
    return stats








############################################################
# read_panel
############################################################
#
# The rows the fit learns from: (horizon, phase, window
# start in unix seconds, p_mkt, fv_cal, up) of every
# checkpoint with a fresh market price and a fair value,
# computed under `version`, of a window that started at
# `since` or later. The horizon and start are the window's
# (updown_window's start index picks the trailing days, a
# hash join their checkpoints — about a second for 30 days
# on production). Sorted by window, so a fit's float sums
# never depend on the physical order of the rows.
#
# Used by:
#   - refit (below)
#   - updown/tests/test_migrations.py — the read before and
#     after migration 0009
############################################################

def read_panel(cur, since, version):
    cur.execute("""
        SELECT w.horizon, c.phase, extract(epoch FROM w.start)::bigint, c.p_mkt, c.fv_cal, c.up
        FROM updown_checkpoint c
        JOIN updown_window w ON w.condition_id = c.condition_id
        WHERE w.start >= %s AND c.fv_version = %s AND c.p_mkt IS NOT NULL AND c.fv_cal IS NOT NULL
        ORDER BY w.start, c.condition_id, c.f
    """, [since, version])
    return cur.fetchall()








############################################################
# refit
############################################################
#
# The nightly fit of every priced horizon × phase (and
# "all") on the panel's fresh-price rows of the trailing
# TRAILING_DAYS under the current FV version (file header).
# Returns the stored UpdownBlend rows.
#
# Used by:
#   - refit_updown_blend command (cron, nightly)
############################################################

def refit(now=None, say=print):
    now = now or dj_timezone.now()
    version = fv_version()
    with connection.cursor() as cur:
        data = read_panel(cur, now - timedelta(days=TRAILING_DAYS), version)
    fits = []
    for horizon in fairvalue.PRICED_HORIZONS:
        cell = [r for r in data if r[0] == horizon]
        if not cell:
            fits.append(fit_cell(horizon, "all", {"start": np.array([], dtype=np.int64), "p_mkt": np.array([]),
                                                  "fv_cal": np.array([]), "up": np.array([], dtype=bool)},
                                 0, version))
            continue
        arrays = {"phase": np.array([r[1] for r in cell]), "start": np.array([r[2] for r in cell], dtype=np.int64),
                  "p_mkt": np.array([r[3] for r in cell], dtype=float),
                  "fv_cal": np.array([r[4] for r in cell], dtype=float), "up": np.array([r[5] for r in cell])}
        starts = np.unique(arrays["start"])
        cut = int(np.quantile(starts, TRAIN_SHARE))
        for phase in PHASES + ["all"]:
            m = np.ones(len(cell), dtype=bool) if phase == "all" else arrays["phase"] == phase
            record = fit_cell(horizon, phase, {k: v[m] for k, v in arrays.items() if k != "phase"}, cut, version)
            fits.append(record)
            say(f"blend {horizon}/{phase}: {record.n_train} train / {record.n_test} test rows, "
                f"{'ADOPTED' if record.adopted else 'not adopted'} — {record.reason}")
    _FITS_CACHE["at"] = 0.0
    return fits








############################################################
# serving_fits
############################################################
#
# {(horizon, phase): UpdownBlend} of the fits in service:
# per cell the newest adopted fit younger than SERVE_MAX_AGE
# under the current FV version. Cached 60 s per process.
#
# Used by:
#   - annotate (below)
############################################################

def serving_fits(now=None):
    if _FITS_CACHE["fits"] is not None and time.monotonic() - _FITS_CACHE["at"] < 60:
        return _FITS_CACHE["fits"]
    now = now or dj_timezone.now()
    fits = {}
    for fit in (UpdownBlend.objects.filter(adopted=True, fv_version=fv_version(),
                                           fitted_at__gte=now - SERVE_MAX_AGE).order_by("fitted_at")):
        fits[(fit.horizon, fit.phase)] = fit
    _FITS_CACHE.update(at=time.monotonic(), fits=fits)
    return fits








############################################################
# predict
############################################################
#
# The blend's P(Up) for one market price and fair value.
#
# Used by:
#   - annotate (below), tests
############################################################

def predict(fit, p_mkt, fv_cal):
    x = fit.b0 + fit.b_m * float(logit(p_mkt)) + fit.b_f * float(logit(fv_cal))
    return 1.0 / (1.0 + math.exp(-x))








############################################################
# annotate
############################################################
#
# Adds p_blend and blend to live_snapshot's windows: the fit
# of the window's horizon × phase (the horizon's pooled one
# when its phase has none in service); blend = that fit's
# context (fitted_at, n_train, ll_blend, ll_market) or None;
# p_blend only for an open window with FV_cal and a market
# price at most FRESH_S old — else None.
#
# Used by:
#   - updown/api/updown_views.py — updown_live
############################################################

def annotate(windows, now):
    fits = serving_fits()
    for w in windows:
        f = (now - w["start"]) / HORIZON_S[w["horizon"]]
        phase = phase_of(f)
        fit = (fits.get((w["horizon"], phase)) or fits.get((w["horizon"], "all"))) if phase else None
        w["blend"] = None if fit is None else {"fitted_at": fit.fitted_at, "n_train": fit.n_train,
                                               "ll_blend": fit.ll_blend, "ll_market": fit.ll_market}
        fresh = w["p_last"] is not None and w["p_last_age_s"] is not None and w["p_last_age_s"] <= FRESH_S
        w["p_blend"] = predict(fit, w["p_last"], w["fv_cal"]) if fit and fresh and w["fv_cal"] is not None else None
    return windows
