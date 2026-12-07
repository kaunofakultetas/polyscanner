############################################################
#  [*] Fair value — P(Up) of a live window from Binance
#
#  research/crypto_updown FINDINGS §10, P3 + P4, with the
#  boundary timing and parameters re-validated on production
#  September 2026 data (below):
#
#    FV     = Φ(ln(S_t / S_open) / √(k²·σ_t²·(settle − t) + s²))
#    FV_cal = ε/2 + (1 − ε)·FV
#    gap    = FV_cal − p_last
#
#    open    start + REFERENCE_OFFSET_S[horizon], settle = end
#            + the same: the old resolver's sample times (a
#            V3 window's are further down)
#    S_open  mean of the 1 s closes of the three seconds
#            before the open (the P2 open)
#    S_t     the close of second t−1 (the last closed bar);
#            from the settle on, the settle sample itself
#            (t_rem 0: the outcome is known up to the noise s)
#    σ_t     per √s from 1 m log returns of minutes closed by
#            t (reference_kline_1m; missing minutes carry the
#            previous close, r² = 0, like the research):
#              rv1h = mean r² of the last 60 minutes ÷ 60
#              ewma = r² with a 60-minute half-life ÷ 60
#    p_last  p1 of the market's last maker fill (time ≤ t)
#
#  Parameters per horizon, the old resolver's windows:
#
#    horizon  offset  σ     k     ε       s (bp)
#    5m       −35 s   rv1h  0.98  0.01    2.0 (all assets)
#    15m      −29 s   ewma  0.90  0.0125  2.0 (all assets)
#    4h         0     ewma  0.90  0       1.75
#
#  Re-validation 2026-09-28 (production data: 72,107
#  identified, unflagged, resolved windows of the 7 spot
#  assets, starts 2026-09-02 00:00 → 09-28 17:25 UTC, prices
#  = reference_kline_1s; TRAIN = starts before 2026-09-18
#  02:50 UTC (the first 60%), TEST after it, scored once):
#
#    P2  the Binance proxy (mean of 3 closes) agrees with the
#        chain outcome best when sampled BEFORE the nominal
#        boundaries — offset chosen on TRAIN, TEST agreement
#        new vs research timing: 5m −35 s 94.9% vs 89.3%
#        (+5.6 pp [4.8, 6.4], day-clustered), 15m −29 s 97.1%
#        vs 94.7% (+2.3 pp [1.7, 2.9]); 4h −25 s 99.6% vs
#        98.6% (+0.9 pp [0.2, 1.6]). Research (April): 0 s
#    P3  k / s / ε refit on TRAIN (grid, research log-loss),
#        TEST log-loss at the research checkpoints vs the
#        research parameters and timing: 5m 0.3682 vs 0.4196
#        (Δ −0.051 [−0.060, −0.043]), 15m 0.3771 vs 0.3905
#        (Δ −0.013 [−0.020, −0.007]) — adopted; 4h 0.3890 vs
#        0.3889 (Δ +0.0001 [−0.005, +0.004]) — no win, the
#        research parameters and timing stay
#
#  s rose from the research's 0.65–1.05 bp to 2 bp: the
#  resolving feed tracks Binance less tightly than in April.
#  Against the market (fills ≤ 10 s old, Sep 27–28 only) the
#  FV still loses (5m log-loss 0.451 vs 0.402) — the market
#  sees the resolving feed itself.
#
#  The resolver's 1h / 1d series (since 2026-10-19) are
#  identified but NOT priced (PRICED_HORIZONS): research's P3
#  rows for them (1h EWMA k 0.88 ε 0.005 s 0; 1d rv24h k 1.14
#  ε 0.0075 s 0) were fitted on the tape era's UMA-text
#  markets, which resolved on the Binance 1h candle and the
#  noon-ET close. The resolver's hourly markets sample before
#  the boundaries like 5m / 15m — 1,536 windows of 2026-10-19
#  → 10-27, assets from outcome matching: TRAIN (starts
#  before 10-24 08:00 UTC) picks −26 s, TEST agreement 98.70%
#  vs 96.10% at the candle's 0 s — so neither that timing nor
#  s = 0 carries over, and rv24h is not implemented. Pricing
#  them waits for a production re-validation like
#  September's; adding them to PARAMS changes fv_version, so
#  the blend panel and the efficiency days are rebuilt.
#  REFERENCE_OFFSET_S holds their timing for the Binance
#  proxy (updown/learn.py, updown/monitors.py); 1d assumes
#  the 1h value — no daily account has an asset yet to
#  measure it on.
#
#  The research's EWMA runs over months of history; here it
#  is the normalized weighted mean over the last
#  EWMA_LOOKBACK minutes (the truncated weight is 0.5^12 =
#  0.02%), needing EWMA_MIN minutes.
#
#  V3 windows (method v3_request, trading since 2026-11-23):
#  their price feed reports a 60-second average, so the open
#  and the settle are read as one, with parameters of their
#  own:
#
#    sample  the mean of the V3_AVERAGE_S one-second closes
#            that end V3_SHIFT_S from the boundary (the start
#            for S_open, the end for the settle)
#    S_t     until the settle average begins: the last closed
#            bar, and the time left is the time to its first
#            second plus a third of its length (the variance
#            of an average of a diffusion). While it runs:
#            the seconds already in it, the last close
#            standing in for the rest, and only the unseen
#            share's variance is left. From its end: the
#            sample itself
#
#    horizon  σ     k     ε       s (bp)
#    5m       rv1h  0.94  0.0025  0.5
#    15m      rv1h  0.96  0       0.75
#    4h       ewma  0.90  0       1.75
#
#  Validation 2026-12-04 (production: 22,678 resolved V3
#  windows of the 8 assets, starts 2026-11-23 12:00 → 12-04
#  00:00 UTC, the official open and close from the chain;
#  TRAIN = starts before 2026-11-29 19:45 UTC (the first
#  60%), TEST after it, scored once — BTC, ETH and ZEC moved
#  on 12-01 and are in TEST only):
#
#    sample  the shift picked on TRAIN (−4 s for 5m and 15m
#            alike). TEST: the sample's return differs from
#            the official one by 0.83 bp rms (5m) / 1.06 bp
#            (15m), against 5.13 / 4.89 bp for the three
#            closes at −35 / −29 s, and it names the outcome
#            of 99.19% / 99.24% of the windows against
#            94.72% / 97.39%
#    FV      σ / k / s / ε fitted on TRAIN (grid, research
#            log-loss at the checkpoints), TEST against the
#            old resolver's sampling and parameters: 5m
#            0.3292 vs 0.3650 (Δ −0.036 [−0.042, −0.029],
#            6 h blocks), 15m 0.3836 vs 0.3931 (Δ −0.0095
#            [−0.012, −0.007]) — most of it in the last
#            quarter of the window (5m: 0.073 vs 0.162)
#    4h      91 windows, too few to fit: the old resolver's
#            parameters with the average (outcome named in
#            98.9% vs 95.6%, log-loss 0.3668 vs 0.3688)
#
#  Binance quotes in USDT and the feed in USD, about 12 bp
#  apart on the spot pairs; S_t / S_open does not see it.
#  The proxy of updown/monitors.py and updown/learn.py keeps
#  the three closes for every window (its bars are set for
#  that sample).
#
#  Before the window opens FV = 0.5 (driftless: the move is
#  symmetric). Market prices come from the chain, which
#  ingestion reads ~100 s behind the head (the reorg
#  margin), so p_last is at least that stale — `fills_
#  through` says how far fills are in.
############################################################


import math
import threading
import time
from datetime import datetime, timedelta, timezone

from . import reference
from .identify import HORIZON_S, NOT_SHADOWED_SQL

PARAMS = {
    "5m": {"sigma": "rv1h", "k": 0.98, "eps": 0.01},
    "15m": {"sigma": "ewma", "k": 0.90, "eps": 0.0125},
    "4h": {"sigma": "ewma", "k": 0.90, "eps": 0.0},
}

# The horizons priced here — live, the window path, the
# blend panel, the efficiency monitor and their API filters:
# the ones with parameters (1h / 1d are not: file header)
PRICED_HORIZONS = list(PARAMS)

# The resolving feed's sample times relative to the nominal
# boundaries, seconds (the P2 re-validation above; 1h / 1d
# for the proxy only, file header)
REFERENCE_OFFSET_S = {"5m": -35, "15m": -29, "1h": -26, "4h": 0, "1d": -26}

# s per horizon (× asset where it differs) in bp: the 5m /
# 15m refit is pooled over the assets; 4h keeps the
# research's 1.75
NOISE_BP = {"5m": {}, "15m": {}, "4h": {}}
POOLED_NOISE_BP = {"5m": 2.0, "15m": 2.0, "4h": 1.75}

# The V3 price feeds (file header): parameters, s in bp, the
# length of the average the feed reports and where it ends
# relative to the boundary, seconds
V3_PARAMS = {
    "5m": {"sigma": "rv1h", "k": 0.94, "eps": 0.0025},
    "15m": {"sigma": "rv1h", "k": 0.96, "eps": 0.0},
    "4h": {"sigma": "ewma", "k": 0.90, "eps": 0.0},
}
V3_NOISE_BP = {"5m": 0.5, "15m": 0.75, "4h": 1.75}
V3_AVERAGE_S = 60
V3_SHIFT_S = -4

# The old resolver's sample: this many one-second closes
POINT_S = 3

# σ estimators over 1 m returns
RV_MINUTES = 60
EWMA_HALFLIFE = 60
EWMA_LOOKBACK = 720
EWMA_MIN = 360

# Windows listed as upcoming this long before their start
UPCOMING_S = 300

# How far back a live window's last fill is looked for
FILL_LOOKBACK = timedelta(hours=6)

# σ is recomputed once per minute and symbol; the dev server
# is threaded, so every access holds the lock
_SIGMA_CACHE = {}
_SIGMA_LOCK = threading.Lock()

# A V3 open sample (60 as-of reads) is kept once its last
# second is reference.STALE_S old — a bar that late no
# longer comes: {(symbol, sample end): mean}, under the lock
_OPEN_CACHE = {}
_OPEN_LOCK = threading.Lock()








############################################################
# params_of / noise_bp
############################################################
#
# The σ estimator, k and ε of a horizon, and its s in bp for
# an asset — the V3 feeds' own with `v3` (a window whose
# method is v3_request), else the old resolver's.
#
# Used by:
#   - window_fv, live_snapshot, window_series (below)
#   - updown/blend.py — _panel_rows; updown/efficiency.py —
#     _fv_path (the σ estimator)
############################################################

def params_of(horizon, v3=False):
    return V3_PARAMS[horizon] if v3 else PARAMS[horizon]


def noise_bp(horizon, asset, v3=False):
    if v3:
        return V3_NOISE_BP[horizon]
    return NOISE_BP[horizon].get(asset, POOLED_NOISE_BP[horizon])








############################################################
# fair_value / tail_floor
############################################################
#
# The driftless diffusion P(Up) given the log return so far
# r, σ per √s, the remaining seconds, the volatility scale
# k and the reference noise s (a return, not bp); Φ via
# math.erf. tail_floor is the TRAIN recalibration.
#
# Used by:
#   - window_fv (below)
############################################################

def fair_value(r, sigma, t_rem, k, noise):
    sd = math.sqrt((k * sigma) ** 2 * max(t_rem, 0) + noise ** 2)
    return 0.5 * (1 + math.erf(r / max(sd, 1e-12) / math.sqrt(2)))


def tail_floor(fv, eps):
    return eps / 2 + (1 - eps) * fv








############################################################
# open_at / settle_at
############################################################
#
# When the resolving feed's open and settle samples of a
# window are complete: its nominal boundaries shifted by
# REFERENCE_OFFSET_S — by V3_SHIFT_S for a V3 window, where
# that is the end of the average.
#
# Used by:
#   - settle_estimate, remaining_s, window_fv, live_snapshot,
#     window_series (below)
#   - updown/monitors.py — the proxy agreement
#   - updown/learn.py — Proxy (the feed timing)
#   - updown/blend.py — _panel_rows; updown/efficiency.py —
#     _fv_path
############################################################

def open_at(horizon, start, v3=False):
    return start + (V3_SHIFT_S if v3 else REFERENCE_OFFSET_S[horizon])


def settle_at(horizon, end, v3=False):
    return end + (V3_SHIFT_S if v3 else REFERENCE_OFFSET_S[horizon])








############################################################
# sample_seconds / boundary_sample
############################################################
#
# The feed's price at a boundary, as Binance shows it: the
# mean of the one-second closes of the seconds before `at`
# (open_at / settle_at) — three of them for the old
# resolver, the V3_AVERAGE_S of the feed's average for a V3
# window. sample_seconds says which; `close(second)` is the
# caller's as-of close. None unless every second has one.
#
# Used by:
#   - settle_estimate, live_snapshot, window_series (below)
#   - updown/blend.py — _panel_rows; updown/efficiency.py —
#     _fv_path
############################################################

def sample_seconds(at, v3=False):
    return range(at - (V3_AVERAGE_S if v3 else POINT_S), at)


def boundary_sample(close, at, v3=False):
    # newest second first: the order the three closes have always been summed in
    values = [close(second) for second in reversed(sample_seconds(at, v3))]
    return sum(values) / len(values) if all(values) else None








############################################################
# settle_estimate / remaining_s
############################################################
#
# What stands in for S_t at time t, and the seconds of
# volatility still between it and the settle sample.
#
# The old resolver: the last closed bar and the time to the
# settle; from the settle on the sample itself, nothing
# left.
#
# A V3 window settles on an average. Until its first second
# the last closed bar is the best guess of it, and the
# variance to come is that of the time up to there plus a
# third of the average's length. While the average runs, the
# seconds already in it are known and the last close stands
# in for the others: the guess is their weighted mean, and
# what is left is the unseen share's variance — the share
# squared times a third of the seconds to go. From its end
# on: the sample, nothing left.
#
# settle_estimate gives None when a close it needs is
# missing.
#
# Used by:
#   - window_fv (remaining_s), live_snapshot, window_series
#     (below)
#   - updown/blend.py — _panel_rows; updown/efficiency.py —
#     _fv_path
############################################################

def settle_estimate(close, horizon, end, t, v3=False):
    settle = settle_at(horizon, end, v3)
    if t >= settle:
        return boundary_sample(close, settle, v3)
    last = close(t - 1)
    if not v3 or t <= settle - V3_AVERAGE_S or not last:
        return last
    known = [close(second) for second in range(settle - V3_AVERAGE_S, t)]
    return (sum(known) + (settle - t) * last) / V3_AVERAGE_S if all(known) else None


def remaining_s(horizon, end, t, v3=False):
    left = max(settle_at(horizon, end, v3) - t, 0)
    if not v3:
        return left
    if left >= V3_AVERAGE_S:
        return left - V3_AVERAGE_S + V3_AVERAGE_S / 3
    return (left / V3_AVERAGE_S) ** 2 * left / 3








############################################################
# window_fv
############################################################
#
# (FV, FV_cal) of a window of `horizon` / `asset` at time t
# with open S_open, S_t as settle_estimate gives it, σ —
# (None, None) when an input is missing; (0.5, 0.5) before
# the open sample. The remaining time runs to the settle,
# not to the nominal end (remaining_s); `v3` picks the V3
# feeds' sampling and parameters.
#
# Used by:
#   - live_snapshot, window_series (below)
#   - updown/blend.py — _panel_rows; updown/efficiency.py —
#     _fv_path
############################################################

def window_fv(horizon, asset, start, end, t, s_open, s_t, sigma, v3=False):
    if t < open_at(horizon, start, v3):
        return 0.5, 0.5
    t_rem = remaining_s(horizon, end, t, v3)
    if not s_open or not s_t or (sigma is None and t_rem > 0):
        return None, None
    p = params_of(horizon, v3)
    fv = fair_value(math.log(s_t / s_open), sigma or 0.0, t_rem, p["k"], noise_bp(horizon, asset, v3) / 1e4)
    return fv, tail_floor(fv, p["eps"])








############################################################
# sigmas
############################################################
#
# σ per √s at time t for both estimators from one symbol's
# minute bars {minute open second: (open, close)}: the last
# closed minute is the one opening at floor(t/60)·60 − 60
# (vol_estimators of the research). Missing minutes are
# forward-filled. Returns {"rv1h": σ | None, "ewma": σ |
# None}.
#
# Used by:
#   - symbol_sigmas, window_series (below)
############################################################

def sigmas(bars, t):
    last = int(t) // 60 * 60 - 60
    first = last - EWMA_LOOKBACK * 60
    closes, previous = [], None
    for minute in range(first, last + 1, 60):
        bar = bars.get(minute)
        previous = bar[1] if bar else previous
        closes.append(previous)

    r2 = []
    for a, b in zip(closes, closes[1:]):
        r2.append(math.log(b / a) ** 2 if a and b else None)

    out = {"rv1h": None, "ewma": None}
    recent = r2[-RV_MINUTES:]
    if len(recent) == RV_MINUTES and all(x is not None for x in recent) and bars.get(last):
        out["rv1h"] = math.sqrt(sum(recent) / RV_MINUTES / 60.0)

    lam = 0.5 ** (1.0 / EWMA_HALFLIFE)
    weight = total = 0.0
    used = 0
    for age, x in enumerate(reversed(r2)):
        if x is None:
            break
        w = lam ** age
        weight, total, used = weight + w, total + w * x, used + 1
    if used >= EWMA_MIN and bars.get(last):
        out["ewma"] = math.sqrt(total / weight / 60.0)
    return out








############################################################
# symbol_sigmas
############################################################
#
# {symbol: {"rv1h", "ewma"}} at time t for the given
# symbols, from one read of the 1 m view — cached per
# (symbol, minute) once both estimators exist: σ only moves
# when a minute closes.
#
# Used by:
#   - live_snapshot (below)
############################################################

def symbol_sigmas(cur, symbols, t):
    minute = int(t) // 60
    out, missing = {}, []
    with _SIGMA_LOCK:
        for symbol in symbols:
            hit = _SIGMA_CACHE.get((symbol, minute))
            if hit is None:
                missing.append(symbol)
            else:
                out[symbol] = hit
    if missing:
        end = minute * 60
        bars = reference.minute_bars(cur, missing, end - (EWMA_LOOKBACK + 2) * 60, end)
        fresh = {symbol: sigmas(bars[symbol], t) for symbol in missing}
        out.update(fresh)
        with _SIGMA_LOCK:
            for symbol, value in fresh.items():
                # an incomplete answer (warm-up, a gap being repaired)
                # is recomputed on the next call, not pinned for the minute
                if None not in value.values():
                    _SIGMA_CACHE[(symbol, minute)] = value
            for key in [key for key in _SIGMA_CACHE if key[1] < minute - 1]:
                del _SIGMA_CACHE[key]
    return out








############################################################
# last_fills
############################################################
#
# condition_id → (time, p1) of each market's last maker fill
# with time ≤ until, one index probe per market
# (trades_condition_time_idx) over literal time bounds.
#
# Used by:
#   - live_snapshot (below)
############################################################

def last_fills(cur, condition_ids, since, until):
    if not condition_ids:
        return {}
    cur.execute("""
        SELECT c.cid, f.time, f.p1
        FROM unnest(%s::text[]) AS c(cid)
        CROSS JOIN LATERAL (
            SELECT time, CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END AS p1
            FROM trades
            WHERE condition_id = c.cid AND role = 'maker' AND time > %s AND time <= %s
            ORDER BY time DESC, block_number DESC, log_index DESC
            LIMIT 1
        ) f
    """, [list(condition_ids), since, until])
    return {cid: (t, p1) for cid, t, p1 in cur.fetchall()}








############################################################
# fills_through
############################################################
#
# The time of the newest ingested chain fill (the live
# tail runs ~100 s behind the chain head) — the literal
# one-day bound keeps it to the newest chunk, where
# trades_time_idx answers from its first entry.
#
# Used by:
#   - live_snapshot (below)
############################################################

def fills_through(cur, now_dt):
    cur.execute("SELECT max(time) FROM trades WHERE source = 1 AND time > %s", [now_dt - timedelta(days=1)])
    return cur.fetchone()[0]








############################################################
# live_snapshot
############################################################
#
# Every active or upcoming window (start − UPCOMING_S ≤ now
# < end) of a priced horizon with an asset, priced at now:
# the document behind GET /django/api/updown/live (the view
# rounds and caches it; 1h / 1d windows are not in it).
# Where a V3 window stands in a slot (asset, horizon,
# start), the old resolver's untraded window of that slot
# is left out (identify.NOT_SHADOWED_SQL).
# A V3 window is priced off its feed's average (file
# header); its open sample is read once and kept
# (_OPEN_CACHE).
# Reads: the windows (start index), the as-of 1 s closes
# for every S_open / S_t, σ per symbol (cached per minute),
# each market's last maker fill, the feed's newest second
# per symbol.
#
# flags per window:
#   upcoming        — not started: FV = 0.5 by construction
#   stale_feed      — the symbol's newest second is older
#                     than reference.STALE_S
#   no_open_price   — a second of the open sample has no bar
#                     in reach
#   no_sigma        — not enough 1 m history for σ
#   ambiguous_start — off-schedule creation: the start may
#                     be a neighbouring slot — no FV until
#                     settled (updown/windows.py)
#   no_fills        — no maker fill yet (as far as ingested)
#   perp_feed       — HYPE: priced off the USD-M perpetual
#
# Used by:
#   - updown/api/updown_views.py — updown_live
############################################################

def live_snapshot(cur, now=None):
    now = now or time.time()
    t = int(now)
    t_dt = datetime.fromtimestamp(t, timezone.utc)


    # STEP 1: the windows of the next few minutes
    # ===========================================
    cur.execute(f"""
        SELECT w.condition_id, w.asset, w.horizon, extract(epoch FROM w.start)::bigint,
               extract(epoch FROM w."end")::bigint, w.method, w.confidence, w.ambiguous, w.creator
        FROM updown_window w
        WHERE w.start > %s AND w.start <= %s AND w."end" > %s AND w.asset IS NOT NULL AND w.horizon IS NOT NULL
          AND {NOT_SHADOWED_SQL.format(w="w")}
        ORDER BY w.start, w.horizon, w.asset
    """, [t_dt - timedelta(seconds=max(HORIZON_S[h] for h in PRICED_HORIZONS)), t_dt + timedelta(seconds=UPCOMING_S),
          t_dt])
    windows = [dict(zip(("condition_id", "asset", "horizon", "start", "end", "method", "confidence",
                         "ambiguous", "creator"), row)) for row in cur.fetchall()]
    windows = [w for w in windows if w["asset"] in reference.ASSETS and w["horizon"] in PRICED_HORIZONS]


    # STEP 2: Binance — newest seconds, S_open / S_t, σ
    # =================================================
    symbols = sorted({reference.ASSETS[w["asset"]][1] for w in windows} | set(reference.SYMBOL_ASSET))
    newest = reference.latest_seconds(cur, symbols, hours=1)
    points = [(s, t - 1) for s in symbols]
    with _OPEN_LOCK:
        kept = dict(_OPEN_CACHE)
    for w in windows:
        symbol = reference.ASSETS[w["asset"]][1]
        v3 = w["method"] == "v3_request"
        opened, settle = open_at(w["horizon"], w["start"], v3), settle_at(w["horizon"], w["end"], v3)
        if opened <= t and not (v3 and (symbol, opened) in kept):
            points += [(symbol, second) for second in sample_seconds(opened, v3)]
        if settle <= t:
            points += [(symbol, second) for second in sample_seconds(settle, v3)]
        elif v3:
            # the seconds of the settle average that have passed
            points += [(symbol, second) for second in range(settle - V3_AVERAGE_S, t)]
    closes = reference.closes_asof(cur, points)
    sigma = symbol_sigmas(cur, symbols, t)

    feed = {}
    for symbol in symbols:
        last = newest.get(symbol)
        lag = None if last is None else now - (last.timestamp() + 1)
        feed[symbol] = {
            "asset": reference.SYMBOL_ASSET[symbol],
            "venue": reference.ASSETS[reference.SYMBOL_ASSET[symbol]][0],
            "last": last,
            "lag_s": lag,
            "stale": lag is None or lag > reference.STALE_S,
            "close": closes.get((symbol, t - 1)),
        }


    # STEP 3: the market side — each window's last maker fill
    # =======================================================
    through = fills_through(cur, t_dt)
    fills = last_fills(cur, [w["condition_id"] for w in windows], t_dt - FILL_LOOKBACK, t_dt)


    # STEP 4: price every window
    # ==========================
    out, fresh = [], {}
    for w in windows:
        asset, horizon, start, end = w["asset"], w["horizon"], w["start"], w["end"]
        symbol = reference.ASSETS[asset][1]
        v3 = w["method"] == "v3_request"
        params = params_of(horizon, v3)
        opened = open_at(horizon, start, v3)

        def close(second, symbol=symbol):
            return closes.get((symbol, second))

        s_open = kept.get((symbol, opened)) if v3 else None
        if s_open is None and opened <= t:
            s_open = boundary_sample(close, opened, v3)
            if v3 and s_open is not None and t - opened >= reference.STALE_S:
                fresh[(symbol, opened)] = s_open
        s_t = settle_estimate(close, horizon, end, t, v3)
        sig = sigma[symbol][params["sigma"]]
        fv, fv_cal = window_fv(horizon, asset, start, end, t, s_open, s_t, sig, v3)
        if w["ambiguous"]:
            # the start is uncertain until settled — plain rounding
            # was wrong for most flagged September windows
            fv = fv_cal = None
        fill = fills.get(w["condition_id"])
        p_last = fill[1] if fill else None

        flags = []
        if t < start:
            flags.append("upcoming")
        if feed[symbol]["stale"]:
            flags.append("stale_feed")
        if opened <= t and s_open is None:
            flags.append("no_open_price")
        if sig is None:
            flags.append("no_sigma")
        if w["ambiguous"]:
            flags.append("ambiguous_start")
        if fill is None:
            flags.append("no_fills")
        if reference.ASSETS[asset][0] == "perp":
            flags.append("perp_feed")

        out.append({
            **w,
            "symbol": symbol,
            "phase": "upcoming" if t < start else "open",
            "t_rem": end - now,
            "s_open": s_open,
            "s_t": s_t,
            "sigma": sig,
            "sigma_estimator": params["sigma"],
            "k": params["k"],
            "eps": params["eps"],
            "noise_bp": noise_bp(horizon, asset, v3),
            "fv": fv,
            "fv_cal": fv_cal,
            "p_last": p_last,
            "p_last_at": fill[0] if fill else None,
            "p_last_age_s": now - fill[0].timestamp() if fill else None,
            "gap": fv_cal - p_last if fv_cal is not None and p_last is not None else None,
            "flags": flags,
        })

    # the open samples settled by now, kept for the windows' lifetime
    longest = max(HORIZON_S[h] for h in PRICED_HORIZONS)
    with _OPEN_LOCK:
        _OPEN_CACHE.update(fresh)
        for key in [key for key in _OPEN_CACHE if key[1] < t - longest - UPCOMING_S]:
            del _OPEN_CACHE[key]
    return {"time": now, "fills_through": through, "feed": feed, "windows": out}








############################################################
# window_series
############################################################
#
# One window's FV-vs-market path, a point every `step`
# seconds from its start to min(end, now): at each t the
# FV / FV_cal as live_snapshot would have shown them (S_t as
# settle_estimate gives it, σ from minutes closed by t), the
# market's p_last as of t and its age, the gap. Plus the
# Binance proxy of the outcome (P2: the settle sample vs the
# open sample, each as the window's feed reads it; ties are
# Up). `window` carries asset, horizon, start, end and the
# method (v3_request picks the V3 feeds' sampling); `fills`
# = maker fills [(unix time, p1)] in time order.
#
# Used by:
#   - updown/api/updown_views.py — updown_window
############################################################

def window_series(cur, window, fills, step, now=None):
    now = now or time.time()
    asset, horizon, start, end = window["asset"], window["horizon"], window["start"], window["end"]
    symbol = reference.ASSETS[asset][1]
    v3 = window.get("method") == "v3_request"
    params = params_of(horizon, v3)
    stop = min(end, int(now))


    # STEP 1: the Binance inputs of the whole window at once
    # ======================================================
    opened, settle = open_at(horizon, start, v3), settle_at(horizon, end, v3)
    reach = len(sample_seconds(opened, v3)) + reference.ASOF_WINDOW_S
    seconds = reference.second_closes(cur, symbol, min(opened, start) - reach, end)
    bars = reference.minute_bars(cur, [symbol], start - (EWMA_LOOKBACK + 2) * 60, end)[symbol]

    def asof(second):
        for back in range(reference.ASOF_WINDOW_S):
            if second - back in seconds:
                return seconds[second - back]
        return None

    s_open = boundary_sample(asof, opened, v3)
    s_settle = boundary_sample(asof, settle, v3) if now >= settle else None


    # STEP 2: the path — σ per minute, p_last carried forward
    # =======================================================
    points, sigma_by_minute, i, last_fill = [], {}, 0, None
    for t in range(start, stop + 1, step) if stop >= start else []:
        minute = t // 60
        if minute not in sigma_by_minute:
            sigma_by_minute[minute] = sigmas(bars, t)[params["sigma"]]
        sig = sigma_by_minute[minute]
        while i < len(fills) and fills[i][0] <= t:
            last_fill = fills[i]
            i += 1
        s_t = s_settle if t >= settle else settle_estimate(asof, horizon, end, t, v3)
        fv, fv_cal = window_fv(horizon, asset, start, end, t, s_open, s_t, sig, v3)
        p_last = last_fill[1] if last_fill else None
        points.append({
            "t": t, "t_rem": end - t, "s": s_t, "sigma": sig, "fv": fv, "fv_cal": fv_cal,
            "p_last": p_last, "age_s": t - last_fill[0] if last_fill else None,
            "gap": fv_cal - p_last if fv_cal is not None and p_last is not None else None,
        })


    # STEP 3: the Binance proxy of the outcome, once ended
    # ====================================================
    proxy_up = move_bp = None
    if s_open and s_settle and now >= end:
        proxy_up = s_settle >= s_open
        move_bp = abs(math.log(s_settle / s_open)) * 1e4
    return {"s_open": s_open, "points": points, "proxy_up": proxy_up, "proxy_move_bp": move_bp,
            "symbol": symbol, "params": {**params, "noise_bp": noise_bp(horizon, asset, v3)}}
