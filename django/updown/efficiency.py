############################################################
#  [*] Efficiency — the P5 monitor, per day × asset × horizon
#
#  research/crypto_updown §10 P5 (definitions of
#  07_latency.py): how fast the market absorbs Binance moves
#  and what the fastest takers earn on stale quotes, as a
#  small daily table (UpdownEfficiency). Per resolved,
#  unflagged window whose fills are ingested — of a priced
#  horizon only (the 1h / 1d series have no fair value:
#  updown/fairvalue.py) — a second-by-second grid
#  j = 0 … H−1:
#
#    m[j]   p1 of the market's last maker fill at or before
#           second S+j (carried from before the window), and
#           its age
#    FV[j]  FV_cal at t = S+j+1 as the live endpoint computes
#           it (current fairvalue parameters and timing)
#    taker volume of second S+j bought / sold Up, with Σp1·tok
#
#  events     |FV[j] − FV[j−3]| ≥ JUMP with a fresh (≤ FRESH_S)
#             m at j−3, j in [10, H−31), one per window per
#             30 s
#  absorbed_L Σ sign·(m[j+L] − m[j−3]) / Σ |ΔFV|, L = 2/4/6/30
#  pickoff    taker volume in the jump direction 1–10 s after
#             an event: its cost (usd) and realized PnL per $
#  mispriced  the share of all taker cost executed at least θ
#             better than FV of the same second (θ = 0.05,
#             0.20)
#
#  The market side comes from ONE aggregate read per batch of
#  markets (a row per market-second with activity, the
#  grouping done in the database); a run computes at most
#  MAX_DAYS_PER_RUN missing days, newest first — or, told a
#  date, every day from it on again (after late fills or
#  corrected windows): a day that is ready gets new rows, one
#  that is not keeps the rows it has.
############################################################


import logging
import time
from datetime import date, datetime, timedelta, timezone

import numpy as np
from django.db import connection, transaction
from django.utils import timezone as dj_timezone

from . import blend, fairvalue, reference
from .identify import HORIZON_S, NOT_SHADOWED_SQL

logger = logging.getLogger(__name__)

JUMP = 0.10
JUMP_SPAN = 3
FRESH_S = 10
EVENT_GAP_S = 30
LAGS = (2, 4, 6, 30)
PICKOFF_LAGS = range(1, 11)
THETAS = {"05": 0.05, "20": 0.20}

# Maker fills this long before a window seed its market price
PRE_S = 900

# Days per run, and how far back missing days are filled
MAX_DAYS_PER_RUN = 3
LOOKBACK_DAYS = 30

# Markets per aggregate read of trades
BATCH = 150

MARKET_SQL = """
    SELECT x.condition_id, x.t,
           (array_agg(x.p1 ORDER BY x.block_number DESC, x.log_index DESC) FILTER (WHERE x.role = 'maker'))[1],
           coalesce(sum(x.token_amount) FILTER (WHERE x.role = 'taker' AND x.long1), 0),
           coalesce(sum(x.p1 * x.token_amount) FILTER (WHERE x.role = 'taker' AND x.long1), 0),
           coalesce(sum(x.token_amount) FILTER (WHERE x.role = 'taker' AND NOT x.long1), 0),
           coalesce(sum(x.p1 * x.token_amount) FILTER (WHERE x.role = 'taker' AND NOT x.long1), 0)
    FROM (
        SELECT condition_id, extract(epoch FROM time)::bigint AS t, role, block_number, log_index, token_amount,
               CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END AS p1,
               (direction = 'BUY') = (nonusdc_side = 'token1') AS long1
        FROM trades
        WHERE condition_id = ANY(%s) AND time >= %s AND time < %s
    ) x
    GROUP BY 1, 2
"""








############################################################
# window_sums
############################################################
#
# The P5 sums of ONE window from its grids (numpy arrays of
# length H): fv, m (NaN before the first fill), age, and
# the taker buy / sell tokens and Σp1·tok per second; `up`
# = the outcome. Returns a dict of additive sums (so days
# aggregate by summing). Pure — the tests drive it.
#
# Used by:
#   - compute_day (below), tests
############################################################

def window_sums(fv, m, age, buy_tok, buy_pv, sell_tok, sell_pv, up):
    H = len(fv)
    out = {"events": 0, "jump": 0.0, "pickoff_cost": 0.0, "pickoff_pnl": 0.0, "taker_cost": 0.0,
           **{f"absorbed_{L}": 0.0 for L in LAGS}, **{f"mispriced_{k}": 0.0 for k in THETAS}}


    # STEP 1: jump events (07_latency.events)
    # =======================================
    d = np.full(H, np.nan)
    d[JUMP_SPAN:] = fv[JUMP_SPAN:] - fv[:-JUMP_SPAN]
    fresh = np.zeros(H, dtype=bool)
    fresh[JUMP_SPAN:] = age[:-JUMP_SPAN] <= FRESH_S
    candidate = (np.abs(np.nan_to_num(d)) >= JUMP) & fresh
    candidate[:10] = False
    candidate[max(H - 31, 0):] = False
    events, last = [], -10 * EVENT_GAP_S
    for j in np.nonzero(candidate)[0]:
        if j - last >= EVENT_GAP_S:
            events.append(j)
            last = j


    # STEP 2: absorption and pick-offs per event
    # ==========================================
    for j in events:
        sign = 1.0 if d[j] > 0 else -1.0
        out["events"] += 1
        out["jump"] += abs(d[j])
        m_pre = m[j - JUMP_SPAN]
        for L in LAGS:
            out[f"absorbed_{L}"] += sign * (m[min(j + L, H - 1)] - m_pre)
        for L in PICKOFF_LAGS:
            c = j + L
            if c >= H:
                break
            tok, pv = (buy_tok[c], buy_pv[c]) if sign > 0 else (sell_tok[c], sell_pv[c])
            if tok > 0:
                vwap = pv / tok
                out["pickoff_cost"] += (vwap if sign > 0 else 1 - vwap) * tok
                out["pickoff_pnl"] += sign * ((1.0 if up else 0.0) - vwap) * tok


    # STEP 3: mispriced taker volume vs the same-second FV
    # ====================================================
    ok = ~np.isnan(fv)
    for tok, pv, side in ((buy_tok, buy_pv, 1.0), (sell_tok, sell_pv, -1.0)):
        has = ok & (tok > 0)
        if not has.any():
            continue
        vwap = pv[has] / tok[has]
        cost = (vwap if side > 0 else 1 - vwap) * tok[has]
        out["taker_cost"] += float(cost.sum())
        better = side * (fv[has] - vwap)
        for k, theta in THETAS.items():
            out[f"mispriced_{k}"] += float(cost[better >= theta].sum())
    return out








############################################################
# _fv_path
############################################################
#
# FV_cal at t = start + j + 1 for j = 0 … H−1 through the
# production functions (fairvalue.window_fv, the open sample
# and the settle estimate of the window's feed — the V3
# feeds' with `v3` — sigmas() cached per minute); NaN where
# an input is missing. `close(second)` = the as-of 1 s close.
#
# Used by:
#   - compute_day (below)
############################################################

def _fv_path(horizon, asset, start, end, close, bars, sigma_cache, v3=False):
    H = HORIZON_S[horizon]
    estimator = fairvalue.params_of(horizon, v3)["sigma"]
    s_open = fairvalue.boundary_sample(close, fairvalue.open_at(horizon, start, v3), v3)
    settle = fairvalue.settle_at(horizon, end, v3)
    s_settle = fairvalue.boundary_sample(close, settle, v3)
    out = np.full(H, np.nan)
    for j in range(H):
        t = start + j + 1
        key = (t // 60, estimator)
        if key not in sigma_cache:
            sigma_cache[key] = fairvalue.sigmas(bars, t)[estimator]
        s_t = s_settle if t >= settle else fairvalue.settle_estimate(close, horizon, end, t, v3)
        _fv, fv_cal = fairvalue.window_fv(horizon, asset, start, end, t, s_open, s_t, sigma_cache[key], v3)
        if fv_cal is not None:
            out[j] = fv_cal
    return out








############################################################
# compute_day
############################################################
#
# The UpdownEfficiency rows of one UTC day: its resolved,
# unflagged windows of the priced horizons — a slot once:
# an old window with a V3 one in its slot is out
# (identify.NOT_SHADOWED_SQL) — their FV paths per asset,
# the market grids from MARKET_SQL in batches, the sums per
# asset × horizon. Every window must lie inside the ingested
# fills ranges, a V3 one also above `v3_from`, the time from
# which the V3 exchange's fills are complete (None: no V3
# window is ready) — else the day is not ready and None
# comes back. Returns the row dicts written, or None.
#
# Used by:
#   - run (below)
############################################################

def compute_day(day, ingested, say=print, v3_from=None):
    lo_day = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
    with connection.cursor() as cur:
        cur.execute(f"""
            SELECT w.condition_id, w.asset, w.horizon, extract(epoch FROM w.start)::bigint,
                   extract(epoch FROM w."end")::bigint, r.winning_index = 0, w.method = 'v3_request'
            FROM updown_window w
            JOIN polyscanner_market m ON m.condition_id = w.condition_id
            JOIN polyscanner_marketresolution r ON r.market_id = m.id
            WHERE w.start >= %s AND w.start < %s AND NOT w.ambiguous AND w.asset = ANY(%s)
              AND w.horizon = ANY(%s) AND r.winning_index IN (0, 1)
              AND {NOT_SHADOWED_SQL.format(w="w")}
        """, [datetime.fromtimestamp(lo_day, timezone.utc), datetime.fromtimestamp(lo_day + 86400, timezone.utc),
              list(reference.ASSETS), fairvalue.PRICED_HORIZONS])
        windows = cur.fetchall()
    if not windows or not all(any(t0 <= w[3] - PRE_S and w[4] <= t1 for t0, t1 in ingested) for w in windows):
        return None
    if any(w[6] and (v3_from is None or w[3] - PRE_S < v3_from) for w in windows):
        return None

    sums = {}
    lo, hi = lo_day - PRE_S - 300, lo_day + 86400 + max(HORIZON_S[h] for h in fairvalue.PRICED_HORIZONS) + 120
    for asset in sorted({w[1] for w in windows}):
        mine = [w for w in windows if w[1] == asset]
        with connection.cursor() as cur:
            cur.execute("SET max_parallel_workers_per_gather = 0")
            dense, bars = blend._day_prices(cur, reference.ASSETS[asset][1], lo, hi)

            def close(second):
                i = second - lo
                return float(dense[i]) if 0 <= i < len(dense) and dense[i] == dense[i] else None

            sigma_cache = {}
            for b in range(0, len(mine), BATCH):
                batch = mine[b:b + BATCH]
                cur.execute(MARKET_SQL, [[w[0] for w in batch],
                                         datetime.fromtimestamp(min(w[3] for w in batch) - PRE_S, timezone.utc),
                                         datetime.fromtimestamp(max(w[4] for w in batch) + 1, timezone.utc)])
                seconds = {}
                for cid, t, m_last, bt, bp, st, sp in cur.fetchall():
                    seconds.setdefault(cid, []).append((t, m_last, bt, bp, st, sp))
                for cid, _asset, horizon, start, end, up, v3 in batch:
                    H = HORIZON_S[horizon]
                    rows = sorted(seconds.get(cid, []))
                    maker = [(t, p) for t, p, *_ in rows if p is not None]
                    m_secs = np.array([t for t, _ in maker], dtype=np.int64)
                    m_vals = np.array([p for _, p in maker], dtype=float)
                    grid_secs = start + np.arange(H)
                    idx = np.searchsorted(m_secs, grid_secs, side="right") - 1
                    m = np.where(idx >= 0, m_vals[np.maximum(idx, 0)] if len(m_vals) else np.nan, np.nan)
                    age = np.where(idx >= 0, grid_secs - (m_secs[np.maximum(idx, 0)] if len(m_secs) else 0), 10**9)
                    arrays = {k: np.zeros(H) for k in ("bt", "bp", "st", "sp")}
                    for t, _p, bt, bp, st, sp in rows:
                        if start <= t < start + H:
                            j = t - start
                            arrays["bt"][j], arrays["bp"][j], arrays["st"][j], arrays["sp"][j] = bt, bp, st, sp
                    fv = _fv_path(horizon, asset, start, end, close, bars, sigma_cache, v3)
                    part = window_sums(fv, m, age, arrays["bt"], arrays["bp"], arrays["st"], arrays["sp"], up)
                    cell = sums.setdefault((asset, horizon), {"windows": 0})
                    cell["windows"] += 1
                    for k, v in part.items():
                        cell[k] = cell.get(k, 0.0) + v

    out = []
    for (asset, horizon), s in sorted(sums.items()):
        out.append({
            "day": day, "asset": asset, "horizon": horizon, "windows": s["windows"], "events": int(s["events"]),
            **{f"absorbed_{L}": s[f"absorbed_{L}"] / s["jump"] if s["jump"] else None for L in LAGS},
            "pickoff_usd": s["pickoff_cost"],
            "pickoff_pnl_per_usd": s["pickoff_pnl"] / s["pickoff_cost"] if s["pickoff_cost"] else None,
            "taker_usd": s["taker_cost"],
            **{f"mispriced_share_{k}": s[f"mispriced_{k}"] / s["taker_cost"] if s["taker_cost"] else None
               for k in THETAS},
        })
    return out








############################################################
# run
############################################################
#
# One refresh_updown_efficiency pass: the days of the last
# LOOKBACK_DAYS (yesterday first) without rows under the
# current FV version whose fills are ingested — at most
# MAX_DAYS_PER_RUN of them — computed and written (one
# transaction per day, replacing the day's rows). With
# `since` (a date), every day from it up to yesterday is
# computed again as well, however many and however far
# back: what the days need after their windows or fills
# changed. A day that is not ready is left as it is.
# Returns {day: rows written or "not ready"}.
#
# Used by:
#   - refresh_updown_efficiency command (cron, daily; with
#     --since by hand)
############################################################

def run(now=None, say=print, since=None):
    from .models import UpdownEfficiency

    now = now or dj_timezone.now()
    version = blend.fv_version()
    today = now.astimezone(timezone.utc).date()
    done = set(UpdownEfficiency.objects.filter(fv_version=version).values_list("day", flat=True).distinct())
    reach = LOOKBACK_DAYS if since is None else max(LOOKBACK_DAYS, (today - since).days)
    with connection.cursor() as cur:
        ingested = blend.fills_ingested(cur)
        v3_from = blend.v3_fills_ingested_from(cur)
    result, computed = {}, 0
    for back in range(1, reach + 1):
        day = today - timedelta(days=back)
        again = since is not None and day >= since
        if not again and (day in done or computed >= MAX_DAYS_PER_RUN or back > LOOKBACK_DAYS):
            continue
        started = time.monotonic()
        rows = compute_day(day, ingested, say=say, v3_from=v3_from)
        if rows is None:
            result[day.isoformat()] = "not ready"
            continue
        with transaction.atomic():
            UpdownEfficiency.objects.filter(day=day).delete()
            UpdownEfficiency.objects.bulk_create([UpdownEfficiency(**row, fv_version=version) for row in rows])
        computed += 0 if again else 1
        result[day.isoformat()] = len(rows)
        say(f"efficiency {day}: {len(rows)} cells, {sum(r['events'] for r in rows)} events "
            f"({time.monotonic() - started:.0f} s)")
    return result
