############################################################
#  [*] updown_common — shared helpers of the crypto_updown study
#
#  Paths, the train/test split, the asset → Binance symbol
#  map, the price-series loaders, the fair-value model and
#  the scoring / bootstrap helpers of the numbered scripts:
#
#    01_markets.py  — maps markets to (asset, window) and
#                     writes cache/markets.parquet
#    02_binance.py  — downloads Binance klines into
#                     cache/binance/{1s,1m}/
#    03_tape.py     — extracts the fills of the mapped
#                     markets into cache/fills/
#    05_panel.py    — per-second aggregates cache/sec/ and
#                     the checkpoint panel
#    04, 06 … 11    — read those caches (see run_all.sh)
#
#  Time is always integer epoch SECONDS (UTC). Klines are
#  keyed by their OPEN second: the 1s kline t covers
#  [t, t+1), so "the price at second T" is the close of
#  kline T-1 (the last trade strictly before T).
############################################################


import os
import sys

import numpy as np
import pandas as pd
from scipy.signal import lfilter
from scipy.stats import norm

sys.path.insert(0, "/research/common")
from research_common import connect, CUTOVER_EPOCH  # noqa: E402

STUDY = "/research/crypto_updown"
CACHE = f"{STUDY}/cache"
RESULTS = f"{STUDY}/results"
BINANCE = f"{CACHE}/binance"
FILLS = f"{CACHE}/fills"
SEC = f"{CACHE}/sec"
MARKETS_PATH = f"{CACHE}/markets.parquet"

# Strict time split: rules are chosen on windows STARTING
# before TRAIN_END, and tested once on TRAIN_END → cutover
TRAIN_END = 1769904000  # 2026-02-01 00:00 UTC
TEST_END = CUTOVER_EPOCH

# slug/question asset spellings → one canonical asset code
ASSET_ALIASES = {
    "btc": "BTC", "bitcoin": "BTC",
    "eth": "ETH", "ethereum": "ETH", "archethereum": "ETH",
    "sol": "SOL", "solana": "SOL", "archsolana": "SOL",
    "xrp": "XRP", "archxrp": "XRP",
    "doge": "DOGE", "dogecoin": "DOGE",
    "bnb": "BNB",
    "hype": "HYPE", "hyperliquid": "HYPE",
}

# Binance series per asset. HYPE has no Binance SPOT pair,
# only the USD-M perpetual (1m klines, no 1s)
SYMBOLS = {
    "BTC": ("spot", "BTCUSDT"),
    "ETH": ("spot", "ETHUSDT"),
    "SOL": ("spot", "SOLUSDT"),
    "XRP": ("spot", "XRPUSDT"),
    "DOGE": ("spot", "DOGEUSDT"),
    "BNB": ("spot", "BNBUSDT"),
    "HYPE": ("um", "HYPEUSDT"),
}

HORIZON_S = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}

# probability clip of every log-loss (see logloss)
CLIP = 0.001

# half-life (minutes) of the ewma volatility estimator
EWMA_HALFLIFE_MIN = 60








############################################################
# study_connect
############################################################
#
# The shared DuckDB connection with this study's budget
# (2 threads / 8GB, the brief's hard cap) and spill folder.
#
# Used by:
#   - 01_markets.py, 03_tape.py, 05_panel.py, 07_latency.py,
#     09_wallets.py, 10_rules.py, 11_fees.py
############################################################

def study_connect():
    os.makedirs(RESULTS, exist_ok=True)
    return connect(threads=2, memory="8GB", temp=f"{CACHE}/tmp")








############################################################
# kline_path
############################################################
#
# Where 02_binance.py stores one month of one series:
# cache/binance/<interval>/<SYMBOL>-<YYYY-MM>.parquet with
# columns t (open second, int64), o, h, l, c, v.
#
# Used by:
#   - 02_binance.py (the writer; DenseSeries lists the folder)
############################################################

def kline_path(symbol, interval, month):
    return f"{BINANCE}/{interval}/{symbol}-{month}.parquet"








############################################################
# DenseSeries
############################################################
#
# One asset's whole downloaded kline history as dense numpy
# arrays (open, close, volume) on a regular grid, for O(1)
# vectorized lookups. Memory: ~21M seconds of 1s BTC data
# ≈ 0.5GB, so scripts hold one asset at a time.
#
#   before(T) — close of the kline ending at T (the last
#               trade strictly before second T)
#   first(T)  — open of the kline starting at T
#
# Out-of-range lookups return NaN.
#
# Used by:
#   - 04_validate.py, 05_panel.py, 07_latency.py, 10_rules.py
############################################################

class DenseSeries:






    ############################################################
    # DenseSeries.__init__
    ############################################################
    #
    # Loads every month file of the asset's series. An asset
    # without that interval (HYPE has no 1s) yields an empty
    # series whose lookups are all NaN.
    #
    # Used by:
    #   - the scripts listed on the class banner
    ############################################################

    def __init__(self, asset, interval):
        _, symbol = SYMBOLS[asset]
        self.step = 1 if interval == "1s" else 60
        folder = f"{BINANCE}/{interval}"
        files = sorted(f for f in os.listdir(folder) if f.startswith(symbol + "-")) if os.path.isdir(folder) else []
        if not files:
            self.t0, self.o, self.c, self.v = 0, np.array([np.nan]), np.array([np.nan]), np.array([0.0])
            return
        k = pd.concat([pd.read_parquet(f"{folder}/{f}") for f in files], ignore_index=True)
        k = k.drop_duplicates("t").sort_values("t")
        self.t0 = int(k.t.iloc[0])
        n = (int(k.t.iloc[-1]) - self.t0) // self.step + 1
        idx = ((k.t.values - self.t0) // self.step).astype(np.int64)
        self.c = np.full(n, np.nan)
        self.o = np.full(n, np.nan)
        self.v = np.zeros(n)
        self.c[idx], self.o[idx], self.v[idx] = k.c.values, k.o.values, k.v.values


        # STEP 1: forward-fill gaps: a missing kline's close is
        # the previous close, and its open equals that close
        # =====================================================
        filled = pd.Series(self.c).ffill().values
        self.o = np.where(np.isnan(self.o), filled, self.o)
        self.c = filled






    ############################################################
    # DenseSeries.at
    ############################################################
    #
    # Array lookup of kline index (T - t0) / step for integer
    # epoch seconds T (any shape), NaN outside the series.
    #
    # Used by:
    #   - DenseSeries.before / DenseSeries.first (below)
    ############################################################

    def at(self, arr, T):
        i = (np.asarray(T, dtype=np.int64) - self.t0) // self.step
        ok = (i >= 0) & (i < len(arr))
        return np.where(ok, arr[np.clip(i, 0, len(arr) - 1)], np.nan)






    ############################################################
    # DenseSeries.before
    ############################################################
    #
    # Last traded price strictly before second T: the close of
    # the kline that ends at T.
    #
    # Used by:
    #   - the scripts listed on the class banner
    ############################################################

    def before(self, T):
        return self.at(self.c, np.asarray(T, dtype=np.int64) - self.step)






    ############################################################
    # DenseSeries.first
    ############################################################
    #
    # First traded price at/after second T: the open of the
    # kline that starts at T.
    #
    # Used by:
    #   - the scripts listed on the class banner
    ############################################################

    def first(self, T):
        return self.at(self.o, T)








############################################################
# vol_estimators
############################################################
#
# σ per √second at each τ from 1m log returns of klines that
# CLOSED by τ (index of the last closed kline = the one that
# opened at floor(τ/60)*60 - 60):
#
#   rv15m — mean r² over the last 15 minutes
#   rv1h  — mean r² over the last 60 minutes
#   rv24h — mean r² over the last 1440 minutes
#   ewma  — exponentially weighted r², half-life 60 min
#
# NaN where the history is incomplete. `s60` is the asset's
# 1m DenseSeries (gaps forward-filled, so they add r² = 0).
#
# Used by:
#   - 05_panel.py (binance_side), fv_grid (below)
############################################################

def vol_estimators(s60, tau):
    c = s60.c
    r2 = np.zeros(len(c))
    r2[1:] = np.log(c[1:] / c[:-1]) ** 2
    r2 = np.nan_to_num(r2)
    cum = np.concatenate([[0.0], np.cumsum(r2)])
    lam = 0.5 ** (1.0 / EWMA_HALFLIFE_MIN)
    ew = lfilter([1 - lam], [1, -lam], r2)
    i = (np.asarray(tau, dtype=np.int64) // 60 * 60 - 60 - s60.t0) // 60
    out = {}
    for name, n in (("rv15m", 15), ("rv1h", 60), ("rv24h", 1440)):
        ok = (i - n >= 1) & (i < len(c))
        ii = np.clip(i, n + 1, len(c) - 1)
        out[name] = np.where(ok, np.sqrt((cum[ii + 1] - cum[ii + 1 - n]) / n / 60.0), np.nan)
    ok = (i >= 1440) & (i < len(c))
    out["ewma"] = np.where(ok, np.sqrt(ew[np.clip(i, 0, len(c) - 1)] / 60.0), np.nan)
    return out








############################################################
# fair_value
############################################################
#
# Driftless-diffusion P(Up) given the log return so far r,
# the remaining seconds t_rem, σ per √s, the reference
# noise s (the resolving feed vs Binance, 04_validate) and a
# volatility scale k:  Φ(r / √(k²σ²·t_rem + s²)).
#
# Used by:
#   - 06_fairvalue.py, fv_grid (below)
############################################################

def fair_value(r, sig, t_rem, noise, k=1.0):
    sd = np.sqrt((k * sig) ** 2 * np.maximum(t_rem, 0) + noise ** 2)
    return norm.cdf(r / np.maximum(sd, 1e-12))








############################################################
# tail_floor
############################################################
#
# The tail-floor recalibration of a fair value: with
# probability ε the outcome is a coin flip the diffusion
# cannot see (jumps, resolving-feed disagreement), so
# P(Up) = ε/2 + (1 - ε)·FV. ε is fitted per horizon on
# TRAIN by 06_fairvalue (results/q1_fvcal.csv).
#
# Used by:
#   - 06_fairvalue.py, fv_grid (below)
############################################################

def tail_floor(fv, eps):
    return eps / 2 + (1 - eps) * fv








############################################################
# logit
############################################################
#
# log(p / (1 - p)) with p clipped to [0.001, 0.999].
#
# Used by:
#   - 06_fairvalue.py (the blend regressors)
############################################################

def logit(x):
    x = np.clip(x, 0.001, 0.999)
    return np.log(x / (1 - x))








############################################################
# load_sec_chunk
############################################################
#
# The per-second maker aggregates (cache/sec/<month>, built
# by 05_panel.py) of one chunk of windows `m` (a contiguous
# mk range of one horizon/asset/month), restricted to [S -
# 900 s, S + H) of each window, sorted by (mk, epoch).
#
# Used by:
#   - 07_latency.py, 10_rules.py
############################################################

def load_sec_chunk(con, month, m):
    H = int(m.horizon_s.iloc[0])
    sec = con.execute(f"""
        SELECT mk, epoch, last_p1, buy_tok, buy_pv, buy_max, sell_tok, sell_pv, sell_min
        FROM read_parquet('{SEC}/{month}.parquet')
        WHERE mk BETWEEN {m.mk.min()} AND {m.mk.max()}
        ORDER BY mk, epoch
    """).df()
    sec = sec.merge(m[["mk", "start_epoch"]], on="mk")
    return sec[(sec.epoch >= sec.start_epoch - 900) & (sec.epoch < sec.start_epoch + H)]








############################################################
# second_grid
############################################################
#
# The per-second market arrays of N windows of length H
# from their per-second maker aggregates `sec` (sorted by
# mk, epoch):
#
#   m        (N, H+1) — column 0 the last pre-window price,
#            column j+1 the last fill p1 by the end of
#            second S+j (forward-filled)
#   age      (N, H)   — seconds since the last fill (a
#            pre-window fill counts as age j+1)
#   buy_tok / buy_pv  — taker-BUY-Up volume and Σp1·tok in
#            second S+j; buy_max its highest p1 (NaN = none)
#   sell_tok / sell_pv / sell_min — the taker-SELL-Up side
#
# Used by:
#   - 07_latency.py, 10_rules.py
############################################################

def second_grid(sec, mks, starts, H):
    N = len(mks)
    pos = pd.Series(np.arange(N), index=mks)
    i = pos.reindex(sec.mk.values).values
    j = sec.epoch.values - starts[i]
    m = np.full((N, H + 1), np.nan)
    pre = sec[j < 0].groupby("mk").last_p1.last()
    m[pos.reindex(pre.index).values, 0] = pre.values
    inw = (j >= 0) & (j < H)
    ii, jj = i[inw], j[inw]
    m[ii, jj + 1] = sec.last_p1.values[inw]
    m = pd.DataFrame(m).ffill(axis=1).values
    last = np.full((N, H + 1), -1)
    last[ii, jj + 1] = jj
    last = np.maximum.accumulate(last, axis=1)[:, 1:]
    age = np.arange(H)[None, :] - last
    g = {"m": m, "age": np.where(last < 0, np.arange(H)[None, :] + 1, age)}
    for col in ("buy_tok", "buy_pv", "sell_tok", "sell_pv"):
        a = np.zeros((N, H))
        a[ii, jj] = sec[col].values[inw]
        g[col] = a
    for col in ("buy_max", "sell_min"):
        a = np.full((N, H), np.nan)
        a[ii, jj] = sec[col].values[inw]
        g[col] = a
    return g








############################################################
# fv_grid
############################################################
#
# FV at the end of each second of each window: the Binance
# close of second S+j against the mean3 open, σ = the
# `sigma` estimator at that second (1m klines closed by
# then — the same definition 06_fairvalue fits k with),
# volatility scale k, reference noise `noise` (a return,
# not bp); with cal = ε the TRAIN tail floor ε/2 + (1 - ε)
# ·FV is applied on top (tail_floor).
#
# Used by:
#   - 07_latency.py, 10_rules.py
############################################################

def fv_grid(s1, s60, starts, H, k, noise, sigma="rv1h", cal=None):
    s_open = np.mean([s1.before(starts - j) for j in range(3)], axis=0)
    t = starts[:, None] + np.arange(H)[None, :] + 1
    sig = vol_estimators(s60, t)[sigma]
    r = np.log(s1.before(t) / s_open[:, None])
    fv = fair_value(r, sig, (starts[:, None] + H) - t, noise, k)
    if cal is not None:
        fv = tail_floor(fv, cal)
    return fv








############################################################
# fv_params
############################################################
#
# The TRAIN-chosen fair-value settings per horizon from
# 06_fairvalue's results/q1_kfit.csv: the σ estimator whose
# fitted-k FV has the lowest TRAIN log-loss, and that k —
# FV-only fits (Binance + outcomes, no market prices), so
# they exist for 5m too (its Dec-Jan windows resolved
# although untraded). Plus the TRAIN reference noise per
# (horizon, asset) in bp (validation_noise.csv; the 15m
# old/new slug families are averaged). Returns (sigma, k,
# noise) dicts; an unfitted horizon falls back to rv1h, 1.
# With cal=True also the TRAIN tail floor {horizon: ε} of
# results/q1_fvcal.csv (fv_cal = ε/2 + (1 - ε)·FV) as a
# fourth value.
#
# Used by:
#   - 07_latency.py, 10_rules.py
############################################################

def fv_params(cal=False):
    kfit = pd.read_csv(f"{RESULTS}/q1_kfit.csv").dropna(subset=["k"])
    best = kfit.loc[kfit.groupby("horizon").train_logloss.idxmin()].set_index("horizon")
    sigma = {h: best.sigma.get(h, "rv1h") for h in HORIZON_S}
    k = {h: float(best.k.get(h, 1.0)) for h in HORIZON_S}
    noise = pd.read_csv(f"{RESULTS}/validation_noise.csv").groupby(["horizon", "asset"]).noise_bp.mean().to_dict()
    if not cal:
        return sigma, k, noise
    c = pd.read_csv(f"{RESULTS}/q1_fvcal.csv")
    return sigma, k, noise, {r.horizon: float(r.eps) for r in c.itertuples()}








############################################################
# fee_schedule
############################################################
#
# The taker-fee regimes dated by 11_fees.py from the token
# residuals of full-exit taker buys (results/fees_daily.csv,
# BTC/ETH markets), per $ notional, p = price of the token
# traded:
#
#   none  day < a_day               0
#   A     a_day ≤ day < b_day       0.25·(p(1-p))²  (≤ 1.5625%)
#   B     day ≥ b_day               c·(1-p)         (c ≈ 0.0722)
#
# Returns {horizon: (a_day, b_day, c)} with days as epoch //
# 86400. Horizons 11_fees did not measure (1d) are absent —
# fee_rate treats them as fee-free (unverified).
#
# Used by:
#   - fee_rate / fee_sql (below), 09_wallets.py, 10_rules.py
############################################################

def fee_schedule():
    d = pd.read_csv(f"{RESULTS}/fees_daily.csv")
    d = d[d.n >= 100].sort_values("day")
    out = {}
    for h, g in d.groupby("horizon"):
        a = g[g.zero_share < 0.2].day.min()
        b = g[g.med_over_a > 2].day.min()
        out[h] = (int(a), int(b), float(g[g.day >= b].c_b.median()))
    return out








############################################################
# fee_rate
############################################################
#
# Vectorized taker fee per $ notional for token prices,
# trade days and horizons under a fee_schedule().
#
# Used by:
#   - 10_rules.py (summarize)
############################################################

def fee_rate(price, day, horizon, sched):
    price, day, hor = np.asarray(price, float), np.asarray(day), np.asarray(horizon)
    rate = np.zeros(len(price))
    for h, (a, b, c) in sched.items():
        sel = hor == h
        rate = np.where(sel & (day >= a) & (day < b), 0.25 * (price * (1 - price)) ** 2, rate)
        rate = np.where(sel & (day >= b), c * (1 - price), rate)
    return rate








############################################################
# fee_sql
############################################################
#
# The same fee rate as a DuckDB CASE expression over the
# column names `pt` (token price), `day` and `horizon`.
# pt is clamped to [0, 1]: 13 of the 264M taker rows carry
# nonsense aggregate prices (e.g. $50 for 0.07 tokens).
#
# Used by:
#   - 09_wallets.py (per-wallet taker fee estimates)
############################################################

def fee_sql(sched, pt="pt", day="day", horizon="horizon"):
    pt = f"greatest(0, least(1, {pt}))"
    arms = []
    for h, (a, b, c) in sched.items():
        arms.append(f"WHEN {horizon} = '{h}' AND {day} >= {b} THEN {c} * (1 - {pt})")
        arms.append(f"WHEN {horizon} = '{h}' AND {day} >= {a} THEN 0.25 * pow({pt} * (1 - {pt}), 2)")
    return "CASE " + " ".join(arms) + " ELSE 0 END"








############################################################
# wilson
############################################################
#
# Wilson 95% interval for k successes out of n (vectorized).
#
# Used by:
#   - 04_validate.py
############################################################

def wilson(k, n, z=1.96):
    k, n = np.asarray(k, dtype=float), np.asarray(n, dtype=float)
    p = np.where(n > 0, k / np.maximum(n, 1), np.nan)
    d = 1 + z * z / np.maximum(n, 1)
    mid = (p + z * z / (2 * np.maximum(n, 1))) / d
    half = z * np.sqrt(p * (1 - p) / np.maximum(n, 1) + z * z / (4 * np.maximum(n, 1) ** 2)) / d
    return mid - half, mid + half








############################################################
# logloss
############################################################
#
# Per-row log-loss of probability forecasts p for outcomes
# y ∈ {0, 1}; p is clipped to [CLIP, 1 - CLIP] so a
# confident miss costs at most -ln(CLIP) ≈ 6.9 nats.
#
# Used by:
#   - 06_fairvalue.py, 08_biases.py
############################################################

def logloss(p, y):
    p = np.clip(p, CLIP, 1 - CLIP)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))








############################################################
# brier
############################################################
#
# Per-row Brier score (p - y)², unclipped.
#
# Used by:
#   - 06_fairvalue.py
############################################################

def brier(p, y):
    return (p - y) ** 2








############################################################
# cluster_bootstrap
############################################################
#
# Mean of `x` with a 95% percentile interval from a cluster
# bootstrap: whole clusters (e.g. UTC days — every market of
# a day shares its volatility regime, and BTC/ETH/SOL/XRP
# windows at the same time move together) are resampled
# with replacement, n_boot times. Returns (mean, lo, hi).
#
# Used by:
#   - 06_fairvalue.py, 07_latency.py, 08_biases.py,
#     09_wallets.py, 10_rules.py
############################################################

def cluster_bootstrap(x, cluster, n_boot=1000, seed=7, weights=None):
    x = np.asarray(x, dtype=float)
    w = np.ones_like(x) if weights is None else np.asarray(weights, dtype=float)
    ok = ~np.isnan(x)
    codes, uniq = pd.factorize(np.asarray(cluster)[ok])
    sums = np.bincount(codes, weights=(x * w)[ok], minlength=len(uniq))
    cnts = np.bincount(codes, weights=w[ok], minlength=len(uniq))
    if cnts.sum() == 0:
        return np.nan, np.nan, np.nan
    rng = np.random.default_rng(seed)
    draws = rng.multinomial(len(uniq), np.full(len(uniq), 1.0 / len(uniq)), size=n_boot)
    boot = (draws @ sums) / np.maximum(draws @ cnts, 1e-12)
    return sums.sum() / cnts.sum(), np.percentile(boot, 2.5), np.percentile(boot, 97.5)








############################################################
# cluster_bootstrap_diff
############################################################
#
# mean(x | a) - mean(x | ~a) with a 95% cluster-bootstrap
# interval (the same resampled clusters feed both means).
# Returns (diff, lo, hi).
#
# Used by:
#   - 08_biases.py (momentum)
############################################################

def cluster_bootstrap_diff(x, a, cluster, n_boot=1000, seed=7):
    x, a = np.asarray(x, dtype=float), np.asarray(a, dtype=bool)
    codes, uniq = pd.factorize(np.asarray(cluster))
    n = len(uniq)
    if n == 0 or a.all() or not a.any():
        return np.nan, np.nan, np.nan
    s1 = np.bincount(codes, weights=np.where(a, x, 0), minlength=n)
    c1 = np.bincount(codes, weights=a.astype(float), minlength=n)
    s0 = np.bincount(codes, weights=np.where(~a, x, 0), minlength=n)
    c0 = np.bincount(codes, weights=(~a).astype(float), minlength=n)
    rng = np.random.default_rng(seed)
    draws = rng.multinomial(n, np.full(n, 1.0 / n), size=n_boot)
    boot = (draws @ s1) / np.maximum(draws @ c1, 1e-12) - (draws @ s0) / np.maximum(draws @ c0, 1e-12)
    return s1.sum() / c1.sum() - s0.sum() / c0.sum(), np.percentile(boot, 2.5), np.percentile(boot, 97.5)








############################################################
# load_markets
############################################################
#
# The mapped market universe written by 01_markets.py (one
# row per market with asset, horizon, window start/end in
# epoch seconds, win1). Filters are plain pandas masks.
#
# Used by:
#   - 04_validate.py, 05_panel.py, 07_latency.py,
#     08_biases.py, 10_rules.py
############################################################

def load_markets():
    return pd.read_parquet(MARKETS_PATH)
