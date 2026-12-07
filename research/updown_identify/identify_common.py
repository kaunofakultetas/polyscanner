############################################################
#  [*] identify_common — shared helpers of updown_identify
#
#  Paths, the asset → Binance symbol map, the kline loader
#  and the Binance proxies of the analysis scripts:
#
#    09_binance.py      — downloads the klines (kline_file)
#    11_outcome_match.py, 12_comovement.py, 13_census.py —
#                         read them through Klines
#
#  Time is integer epoch SECONDS (UTC). Klines are keyed by
#  their OPEN second: kline t covers [t, t + step), so "the
#  price just before second T" is the close of the kline
#  that opened at T − step.
############################################################


import os

import numpy as np
import pandas as pd
from scipy.stats import norm

STUDY = "/research/updown_identify"
CACHE = f"{STUDY}/cache"
RESULTS = f"{STUDY}/results"
BINANCE = f"{CACHE}/binance"
UPDOWN_BINANCE = "/research/crypto_updown/cache/binance"

HORIZON_S = {"5m": 300, "15m": 900, "4h": 14400}
ASSETS = ["BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "HYPE"]

# move-size bins (bp) of the outcome likelihoods (eps_for)
MOVE_BINS = [0.5, 1, 2, 5, 10]

# asset → (market, Binance symbol); HYPE has no spot pair,
# only the USD-M perpetual (no 1s klines)
SYMBOLS = {
    "BTC": ("spot", "BTCUSDT"), "ETH": ("spot", "ETHUSDT"), "SOL": ("spot", "SOLUSDT"),
    "XRP": ("spot", "XRPUSDT"), "DOGE": ("spot", "DOGEUSDT"), "BNB": ("spot", "BNBUSDT"),
    "HYPE": ("um", "HYPEUSDT"),
}








############################################################
# kline_file
############################################################
#
# The parquet of one (symbol, interval, period) — period a
# month "YYYY-MM" or a day "YYYY-MM-DD": this study's cache,
# or the crypto_updown study's for the months it holds.
#
# Used by:
#   - 09_binance.py (the writer), Klines (below)
############################################################

def kline_file(symbol, interval, period):
    mine = f"{BINANCE}/{interval}/{symbol}-{period}.parquet"
    theirs = f"{UPDOWN_BINANCE}/{interval}/{symbol}-{period}.parquet"
    return theirs if not os.path.exists(mine) and os.path.exists(theirs) else mine








############################################################
# periods_between
############################################################
#
# The kline periods covering [t0, t1]: whole months where a
# monthly file exists, else the days of that month.
#
# Used by:
#   - Klines.load (below)
############################################################

def periods_between(symbol, interval, t0, t1):
    out = []
    for m in pd.period_range(pd.to_datetime(t0, unit="s"), pd.to_datetime(t1, unit="s"), freq="M"):
        month = str(m)
        if os.path.exists(kline_file(symbol, interval, month)):
            out.append(month)
            continue
        days = pd.date_range(m.start_time, m.end_time.normalize(), freq="D")
        out += [d.strftime("%Y-%m-%d") for d in days
                if t0 - 86400 <= d.timestamp() <= t1 and os.path.exists(kline_file(symbol, interval, d.strftime("%Y-%m-%d")))]
    return out








############################################################
# Klines
############################################################
#
# One symbol's klines over [t0, t1] as dense arrays on the
# interval grid (gaps forward-filled: a missing kline's
# close is the previous close, its open that close), for
# vectorized O(1) lookups. Empty when nothing is cached —
# every lookup is then NaN.
#
# Used by:
#   - 11_outcome_match.py, 12_comovement.py, 13_census.py
############################################################

class Klines:

    def __init__(self, symbol, interval, t0, t1):
        self.step = 1 if interval == "1s" else 60
        files = [kline_file(symbol, interval, p) for p in periods_between(symbol, interval, t0, t1)]
        files = [f for f in files if os.path.exists(f)]
        if not files:
            self.t0, self.o, self.c = 0, np.array([np.nan]), np.array([np.nan])
            return
        k = pd.concat([pd.read_parquet(f, columns=["t", "o", "c"]) for f in files], ignore_index=True)
        k = k[(k.t >= t0 - 86400) & (k.t <= t1 + 86400)].drop_duplicates("t").sort_values("t")
        self.t0 = int(k.t.iloc[0])
        n = (int(k.t.iloc[-1]) - self.t0) // self.step + 1
        idx = ((k.t.values - self.t0) // self.step).astype(np.int64)
        c = np.full(n, np.nan)
        o = np.full(n, np.nan)
        c[idx], o[idx] = k.c.values, k.o.values
        self.c = pd.Series(c).ffill().values
        self.o = np.where(np.isnan(o), self.c, o)






    ############################################################
    # Klines.at
    ############################################################
    #
    # arr[(T − t0) / step] for integer epoch seconds T (any
    # shape), NaN outside the series.
    ############################################################

    def at(self, arr, T):
        i = (np.asarray(T, dtype=np.int64) - self.t0) // self.step
        ok = (i >= 0) & (i < len(arr))
        return np.where(ok, arr[np.clip(i, 0, len(arr) - 1)], np.nan)






    ############################################################
    # Klines.before
    ############################################################
    #
    # The last price strictly before second T: the close of
    # the kline that opened at T − step.
    ############################################################

    def before(self, T):
        return self.at(self.c, np.asarray(T, dtype=np.int64) - self.step)






    ############################################################
    # Klines.first
    ############################################################
    #
    # The first price at/after second T: the open of the
    # kline that opens at T.
    ############################################################

    def first(self, T):
        return self.at(self.o, T)








############################################################
# proxy_up
############################################################
#
# The Binance proxy of an up/down outcome (1 = Up) for
# windows [starts, ends) — the crypto_updown study's rules
# (FINDINGS §2): with 1s klines the mean of the last three
# 1s closes before the start vs before the end; with 1m
# klines the open of the start minute vs the close of the
# last minute. A tie counts as Up; NaN when either price is
# missing.
#
# Used by:
#   - 11_outcome_match.py, 13_census.py
############################################################

def proxy_up(k, starts, ends):
    starts, ends = np.asarray(starts, dtype=np.int64), np.asarray(ends, dtype=np.int64)
    if k.step == 1:
        s0 = np.mean([k.before(starts - j) for j in range(3)], axis=0)
        s1 = np.mean([k.before(ends - j) for j in range(3)], axis=0)
    else:
        s0 = k.first(starts)
        s1 = k.before(ends)
    return np.where(np.isnan(s0) | np.isnan(s1), np.nan, (s1 >= s0).astype(float))








############################################################
# proxy_move
############################################################
#
# proxy_up plus the size of the Binance move behind it:
# (up, |log return| in basis points) — small moves are where
# the proxy and the resolving feed disagree (FINDINGS §2 of
# crypto_updown: < 0.5 bp 64%, > 5 bp 99.9%), so the
# outcome likelihoods weight each window by its move
# (MOVE_BINS / eps_for).
#
# Used by:
#   - 11_outcome_match.py, 13_census.py
############################################################

def proxy_move(k, starts, ends):
    starts, ends = np.asarray(starts, dtype=np.int64), np.asarray(ends, dtype=np.int64)
    if k.step == 1:
        s0 = np.mean([k.before(starts - j) for j in range(3)], axis=0)
        s1 = np.mean([k.before(ends - j) for j in range(3)], axis=0)
    else:
        s0 = k.first(starts)
        s1 = k.before(ends)
    bad = np.isnan(s0) | np.isnan(s1)
    up = np.where(bad, np.nan, (s1 >= s0).astype(float))
    with np.errstate(invalid="ignore", divide="ignore"):
        move = np.where(bad, np.nan, np.abs(np.log(s1 / s0)) * 1e4)
    return up, move








############################################################
# eps_for
############################################################
#
# Per-window disagreement probability ε from the move size
# (bp) and a table eps[bin] (bins cut at MOVE_BINS, fitted
# on TRAIN by 11_outcome_match.py → results/outcome_eps.csv).
#
# Used by:
#   - 11_outcome_match.py, 13_census.py
############################################################

def eps_for(move, eps):
    b = np.digitize(np.nan_to_num(move, nan=0.0), MOVE_BINS)
    return np.asarray(eps)[b]








############################################################
# sigma_1m
############################################################
#
# σ per √second at times T from the 1m klines that CLOSED
# by T: root mean square 1m log return over the previous
# `minutes` minutes, ÷ √60. NaN where history is missing.
#
# Used by:
#   - 12_comovement.py
############################################################

def sigma_1m(k1m, T, minutes=60):
    T = np.asarray(T, dtype=np.int64)
    last = T // 60 * 60 - 60
    r2 = np.zeros(len(T))
    for j in range(minutes):
        a = k1m.before(last - 60 * j + 60)
        b = k1m.before(last - 60 * j)
        r2 += np.log(a / b) ** 2
    return np.sqrt(r2 / minutes / 60.0)








############################################################
# fair_value
############################################################
#
# The crypto_updown driftless-diffusion P(Up): Φ(r / √(k²σ²
# ·t_rem + s²)) for the log return so far r, remaining
# seconds t_rem, σ per √s, volatility scale k and reference
# noise s (a return).
#
# Used by:
#   - 12_comovement.py
############################################################

def fair_value(r, sig, t_rem, k=0.85, noise=0.8e-4):
    sd = np.sqrt((k * sig) ** 2 * np.maximum(t_rem, 0) + noise ** 2)
    return norm.cdf(r / np.maximum(sd, 1e-12))








############################################################
# wilson
############################################################
#
# Wilson 95% interval for k successes out of n (scalars).
#
# Used by:
#   - 05_creation_rule.py, 11_outcome_match.py,
#     12_comovement.py, 13_census.py
############################################################

def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return mid - half, mid + half
