############################################################
#  [*] Up/Down endpoints — live crypto windows and their FV
#
#  The crypto resolver's 5m / 15m / 4h "Up or Down" windows
#  as identified on chain (updown/windows.py), priced against
#  Binance with the research fair value (updown/fairvalue.py,
#  crypto_updown FINDINGS P3/P4), next to the market's last
#  on-chain maker price. INFORMATION, not a trade signal:
#  the research found the FV gap mostly a latency race that
#  closes within seconds — and chain fills reach this API
#  ~100 s late. Its 1h / 1d windows are identified but have
#  no fair value (fairvalue.PRICED_HORIZONS): the window
#  endpoint shows their identification and outcome, the
#  monitors watch them, the live list, the blend and the
#  efficiency table leave them out — so the ?horizon=
#  filters there accept the priced horizons only.
#
#    GET /django/api/updown/live                     — active / upcoming windows
#    GET /django/api/updown/windows/<condition_id>   — one window's per-second path
#    GET /django/api/updown/health                   — identification + feed monitors
#    GET /django/api/updown/efficiency               — the daily P5 monitor
############################################################


from datetime import datetime, timedelta, timezone

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.utils import timezone as dj_timezone

from analytics.api.common import ApiError, api_view, choice_param, condition_id_arg, int_param, rnd
from analytics.api.common import statement_timeout, to_api
from updown import blend, fairvalue, monitors, reference
from updown.models import UpdownEfficiency

# The live snapshot is shared by every poller for this long
LIVE_CACHE_SECONDS = 1

# The monitors are heavier and move slowly
HEALTH_CACHE_SECONDS = 60

# Window series: points at most
MAX_POINTS = 15_000








############################################################
# _ts
############################################################
#
# Unix seconds → the API's ISO-8601 Z timestamp.
#
# Used by:
#   - every view below
############################################################

def _ts(seconds):
    return None if seconds is None else to_api(datetime.fromtimestamp(seconds, timezone.utc))








############################################################
# _live_document
############################################################
#
# fairvalue.live_snapshot in wire format.
#
# Used by:
#   - updown_live (below)
############################################################

def _live_document(snapshot):
    return {
        "time": _ts(snapshot["time"]),
        "fills_through": to_api(snapshot["fills_through"]),
        "feed": {
            symbol: {"asset": f["asset"], "venue": f["venue"], "last": to_api(f["last"]),
                     "lag_s": rnd(f["lag_s"], 1), "stale": f["stale"], "close": f["close"]}
            for symbol, f in snapshot["feed"].items()
        },
        "windows": [
            {
                "condition_id": w["condition_id"], "asset": w["asset"], "horizon": w["horizon"],
                "symbol": w["symbol"], "start": _ts(w["start"]), "end": _ts(w["end"]), "phase": w["phase"],
                "t_rem": rnd(w["t_rem"], 1), "s_open": w["s_open"], "s_t": w["s_t"],
                "sigma": rnd(w["sigma"], 9), "sigma_estimator": w["sigma_estimator"], "k": w["k"],
                "eps": w["eps"], "noise_bp": w["noise_bp"],
                "fv": rnd(w["fv"], 4), "fv_cal": rnd(w["fv_cal"], 4),
                "p_last": rnd(w["p_last"], 4), "p_last_at": to_api(w["p_last_at"]),
                "p_last_age_s": rnd(w["p_last_age_s"], 1), "gap": rnd(w["gap"], 4),
                "flags": w["flags"], "method": w["method"], "confidence": w["confidence"],
                "ambiguous": w["ambiguous"], "creator": w["creator"],
                "p_blend": rnd(w["p_blend"], 4),
                "blend": None if w["blend"] is None else {
                    "fitted_at": to_api(w["blend"]["fitted_at"]), "n_train": w["blend"]["n_train"],
                    "ll_blend": rnd(w["blend"]["ll_blend"], 4), "ll_market": rnd(w["blend"]["ll_market"], 4)},
            }
            for w in snapshot["windows"]
        ],
    }








############################################################
# updown_live
############################################################
#
# GET /django/api/updown/live
#
# Every window of a priced horizon (5m / 15m / 4h) with
# start − 5 min ≤ now < end whose asset is known: S_open,
# S_t, σ, FV, FV_cal, the market's last maker price p_last
# (and its age), gap = FV_cal − p_last, flags (upcoming,
# stale_feed, no_open_price, no_sigma, ambiguous_start,
# no_fills, perp_feed), how the window was identified, and
# the blend forecast p_blend with its fit's context
# (updown/blend.py — null unless an adopted fit applies and
# the market price is ≤ 10 s old). ?asset= and ?horizon=
# filter (the priced horizons only: 1h / 1d windows are
# never listed). One snapshot is computed per
# LIVE_CACHE_SECONDS and shared by every poller (a handful
# of index probes; well under a second).
#
# Used by:
#   - no GUI page yet — the contract is swagger's
#     UpdownLive, for the frontend
#   - updown/tests/test_api.py
############################################################

@api_view
def updown_live(request):
    asset = choice_param(request, "asset", [a.lower() for a in reference.ASSETS], None)
    horizon = choice_param(request, "horizon", fairvalue.PRICED_HORIZONS, None)

    document = cache.get("updown:live")
    if document is None:
        with statement_timeout(3000), connection.cursor() as cur:
            snapshot = fairvalue.live_snapshot(cur)
        blend.annotate(snapshot["windows"], snapshot["time"])
        document = _live_document(snapshot)
        cache.set("updown:live", document, LIVE_CACHE_SECONDS)
    windows = [w for w in document["windows"]
               if (asset is None or w["asset"] == asset.upper()) and (horizon is None or w["horizon"] == horizon)]
    return JsonResponse({**document, "windows": windows})








############################################################
# updown_window
############################################################
#
# GET /django/api/updown/windows/<condition_id>
#
# One window: its identification, the FV parameters, and
# its path from the start to min(end, now) — a point every
# ?step= seconds (default 1 for 5m/15m, 10 for 4h; 1–300)
# with S, σ, FV, FV_cal, p_last as of that second and its
# age, the gap — reconstructed from the 1 s klines and the
# market's maker fills. Plus the outcome once resolved (the
# chain's payout) next to the Binance proxy's (P2). A window
# that cannot be priced — asset or start unknown, or a 1h /
# 1d one — has its identification and chain outcome only
# (params null, no series, no proxy). 404 for a condition id
# that is not a crypto-resolver window.
#
# Used by:
#   - no GUI page yet — the contract is swagger's
#     UpdownWindowSeries, for the frontend
#   - updown/tests/test_api.py
############################################################

@api_view
def updown_window(request, condition_id):
    condition_id = condition_id_arg(condition_id)
    with statement_timeout(10000), connection.cursor() as cur:
        cur.execute("""
            SELECT w.asset, w.horizon, extract(epoch FROM w.start)::bigint, extract(epoch FROM w."end")::bigint,
                   w.method, w.confidence, w.ambiguous, w.creator, w.created_block, w.created_ts,
                   r.winning_index, r.resolved_at
            FROM updown_window w
            LEFT JOIN polyscanner_market m ON m.condition_id = w.condition_id
            LEFT JOIN polyscanner_marketresolution r ON r.market_id = m.id
            WHERE w.condition_id = %s
        """, [condition_id])
        row = cur.fetchone()
        if row is None:
            raise ApiError(404, f"no up/down window {condition_id}")
        (asset, horizon, start, end, method, confidence, ambiguous, creator, created_block, created_ts,
         winning, resolved_at) = row
        info = {
            "condition_id": condition_id, "asset": asset, "horizon": horizon, "start": _ts(start),
            "end": _ts(end), "method": method, "confidence": confidence, "ambiguous": ambiguous,
            "creator": creator, "created_block": created_block, "created_at": to_api(created_ts),
        }
        priced = asset in reference.ASSETS and horizon in fairvalue.PRICED_HORIZONS and start is not None
        step = int_param(request, "step", 10 if horizon == "4h" else 1, 1, 300)
        series, fills = None, []
        if priced:
            cur.execute("""
                SELECT extract(epoch FROM time)::bigint,
                       CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END
                FROM trades
                WHERE condition_id = %s AND role = 'maker' AND time >= %s AND time < %s
                ORDER BY time, block_number, log_index
            """, [condition_id, datetime.fromtimestamp(start - 3600, timezone.utc),
                  datetime.fromtimestamp(end + 3600, timezone.utc)])
            fills = cur.fetchall()
            if (end - start) // step > MAX_POINTS:
                raise ApiError(400, f"step too small: at most {MAX_POINTS} points per window")
            series = fairvalue.window_series(cur, {"asset": asset, "horizon": horizon, "start": start, "end": end,
                                                   "method": method}, fills, step)

    up = None if winning not in (0, 1) else winning == 0
    proxy_up = series["proxy_up"] if series else None
    return JsonResponse({
        "window": info,
        "params": None if series is None else {"symbol": series["symbol"], **series["params"]},
        "s_open": series["s_open"] if series else None,
        "step": step,
        "fills": sum(1 for t, _p in fills if start <= t < end) if priced else 0,
        "series": [] if series is None else [
            {"t": _ts(p["t"]), "t_rem": p["t_rem"], "s": p["s"], "sigma": rnd(p["sigma"], 9),
             "fv": rnd(p["fv"], 4), "fv_cal": rnd(p["fv_cal"], 4), "p_last": rnd(p["p_last"], 4),
             "age_s": p["age_s"], "gap": rnd(p["gap"], 4)}
            for p in series["points"]
        ],
        "outcome": {
            "resolved": up is not None, "winning_index": winning, "up": up, "resolved_at": to_api(resolved_at),
            "proxy_up": proxy_up, "proxy_move_bp": rnd(series["proxy_move_bp"], 2) if series else None,
            "agrees": None if up is None or proxy_up is None else up == proxy_up,
        },
    })








############################################################
# updown_health
############################################################
#
# GET /django/api/updown/health
#
# The D5 monitors (updown/monitors.py): coverage of the last
# ?hours= (default 24, 1–168) of creations and the share
# with a registered creator, unknown creators, the creation
# lead's drift, Binance-proxy vs chain-outcome agreement,
# the resolution timing of the windows that ended in those
# hours (per horizon, `resolution`), feed freshness per
# symbol, the reference daemon's heartbeat, the jobs' last
# runs. status "degraded" with the reasons in `problems`.
# Cached HEALTH_CACHE_SECONDS. Behind the login like every
# route but /django/api/health.
#
# Used by:
#   - no GUI page yet — swagger's UpdownHealth
#   - updown/tests/test_api.py
############################################################

@api_view
def updown_health(request):
    hours = int_param(request, "hours", 24, 1, 168)
    key = f"updown:health:{hours}"
    report = cache.get(key)
    if report is None:
        with statement_timeout(20000), connection.cursor() as cur:
            report = monitors.health_report(cur, dj_timezone.now(), hours=hours)
        cache.set(key, report, HEALTH_CACHE_SECONDS)
    feed = {s: {**f, "last": to_api(f["last"]), "lag_s": rnd(f["lag_s"], 1)} for s, f in report["feed"].items()}
    lead = report["lead"]
    return JsonResponse({
        **report,
        "time": to_api(dj_timezone.now()),
        "coverage": {**report["coverage"], "registered_share": rnd(report["coverage"]["registered_share"], 4)},
        "unknown_creators": [
            {**u, "first_created_at": to_api(u["first_created_at"]), "last_created_at": to_api(u["last_created_at"])}
            for u in report["unknown_creators"]
        ],
        "lead": {**lead, "median_s": rnd(lead["median_s"], 1), "drift_s": rnd(lead["drift_s"], 1)},
        "proxy_agreement": {
            h: {**p, "share": rnd(p["share"], 4), "big_share": rnd(p["big_share"], 4),
                "worst_asset": None if p["worst_asset"] is None else {**p["worst_asset"],
                                                                      "share": rnd(p["worst_asset"]["share"], 4)}}
            for h, p in report["proxy_agreement"].items()
        },
        "feed": feed,
        "daemon": {**report["daemon"], "last_beat_at": to_api(report["daemon"]["last_beat_at"])},
        "jobs": {name: None if j is None else {"status": j["status"], "started_at": to_api(j["started_at"]),
                                               "finished_at": to_api(j["finished_at"])}
                 for name, j in report["jobs"].items()},
    })









############################################################
# updown_efficiency
############################################################
#
# GET /django/api/updown/efficiency
#
# The P5 efficiency monitor (updown/efficiency.py): per UTC
# day × asset × horizon, the jump events, the absorbed
# share after 2 / 4 / 6 / 30 s, the pick-off volume and its
# realized PnL per $, the share of taker notional executed
# ≥ 0.05 / 0.20 better than the fair value. ?asset= and
# ?horizon= filter (the priced horizons — the only ones the
# table holds), ?days= (default 30, 1–180) back from today;
# newest day first.
#
# Used by:
#   - no GUI page yet — swagger's UpdownEfficiency
#   - updown/tests/test_api.py
############################################################

@api_view
def updown_efficiency(request):
    asset = choice_param(request, "asset", [a.lower() for a in reference.ASSETS], None)
    horizon = choice_param(request, "horizon", fairvalue.PRICED_HORIZONS, None)
    days = int_param(request, "days", 30, 1, 180)
    rows = UpdownEfficiency.objects.filter(day__gte=dj_timezone.now().date() - timedelta(days=days))
    if asset:
        rows = rows.filter(asset=asset.upper())
    if horizon:
        rows = rows.filter(horizon=horizon)
    return JsonResponse({
        "days": days,
        "rows": [
            {"day": r.day.isoformat(), "asset": r.asset, "horizon": r.horizon, "windows": r.windows,
             "events": r.events, "absorbed_2": rnd(r.absorbed_2, 4), "absorbed_4": rnd(r.absorbed_4, 4),
             "absorbed_6": rnd(r.absorbed_6, 4), "absorbed_30": rnd(r.absorbed_30, 4),
             "pickoff_usd": rnd(r.pickoff_usd, 2), "pickoff_pnl_per_usd": rnd(r.pickoff_pnl_per_usd, 4),
             "taker_usd": rnd(r.taker_usd, 2), "mispriced_share_05": rnd(r.mispriced_share_05, 4),
             "mispriced_share_20": rnd(r.mispriced_share_20, 4), "computed_at": to_api(r.computed_at)}
            for r in rows.order_by("-day", "asset", "horizon")
        ],
    })
