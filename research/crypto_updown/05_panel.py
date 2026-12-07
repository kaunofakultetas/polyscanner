############################################################
#  [*] 05_panel — the checkpoint panel (market vs Binance)
#
#  Builds the two tables every later script reads:
#
#    cache/sec/<YYYY-MM>.parquet — maker fills aggregated
#      per (mk, epoch second): count, tok, usd, Σp1·tok,
#      the last fill's p1, and per taker side (buy = taker
#      bought Up, i.e. maker long1 = -1; sell = taker sold
#      Up) tok, Σp1·tok, last / min / max p1.
#
#    cache/panel.parquet — one row per (market, checkpoint)
#      at τ = start + f·H for f in FRACS:
#        market side  last maker fill p1 before τ and its
#                     age, last taker-buy (≈ ask) and
#                     taker-sell (≈ bid) p1 and ages, VWAP
#                     and tok over [τ - w, τ), w = H/30
#        Binance side S_open (the 04_validate main rule),
#                     S_τ = last trade before τ, r = ln
#                     S_τ/S_open, t_rem = end - τ, and σ per
#                     √second from four estimators on 1m
#                     returns strictly before τ: rv15m,
#                     rv1h, rv24h, ewma (half-life 1h)
#
#  Everything at τ uses data strictly before τ (fills with
#  epoch < τ, klines closed by τ) — no lookahead. On-chain
#  epoch is the block time, i.e. AFTER the off-chain match,
#  so market prices here are, if anything, slightly stale.
############################################################


import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (CACHE, FILLS, SEC, SYMBOLS, TEST_END, DenseSeries,  # noqa: E402
                           load_markets, study_connect, vol_estimators)

PANEL_PATH = f"{CACHE}/panel.parquet"

FRACS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99]








############################################################
# build_seconds
############################################################
#
# cache/sec/<month>.parquet from cache/fills/<month>.parquet
# (maker rows only — the market-level price series).
# `last` = the fill with the highest (block, log_index).
#
# Used by:
#   - main (below)
############################################################

def build_seconds(con, month):
    out = f"{SEC}/{month}.parquet"
    if os.path.exists(out):
        return
    t = time.time()
    con.execute(f"""
        COPY (
            SELECT mk, epoch, count(*)::INTEGER AS n, sum(tok) AS tok, sum(usd) AS usd, sum(p1 * tok) AS pv,
                   arg_max(p1, block::BIGINT * 100000 + log_index) AS last_p1,
                   coalesce(sum(tok) FILTER (WHERE long1 = -1), 0) AS buy_tok,
                   coalesce(sum(p1 * tok) FILTER (WHERE long1 = -1), 0) AS buy_pv,
                   arg_max(p1, block::BIGINT * 100000 + log_index) FILTER (WHERE long1 = -1) AS buy_last,
                   min(p1) FILTER (WHERE long1 = -1) AS buy_min, max(p1) FILTER (WHERE long1 = -1) AS buy_max,
                   coalesce(sum(tok) FILTER (WHERE long1 = 1), 0) AS sell_tok,
                   coalesce(sum(p1 * tok) FILTER (WHERE long1 = 1), 0) AS sell_pv,
                   arg_max(p1, block::BIGINT * 100000 + log_index) FILTER (WHERE long1 = 1) AS sell_last,
                   min(p1) FILTER (WHERE long1 = 1) AS sell_min, max(p1) FILTER (WHERE long1 = 1) AS sell_max
            FROM read_parquet('{FILLS}/{month}.parquet')
            WHERE maker
            GROUP BY mk, epoch
            ORDER BY mk, epoch
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)
    """)
    os.replace(f"{out}.part", out)
    print(f"sec {month}: {time.time() - t:.0f}s", flush=True)








############################################################
# market_side
############################################################
#
# The market columns of the panel for one month: ASOF joins
# of the checkpoints against the per-second table (last
# fill, last taker buy, last taker sell strictly before τ)
# and a window VWAP from cumulative sums at τ and τ - w.
#
# Used by:
#   - main (below)
############################################################

def market_side(con, month, cp):
    con.register("cp", cp)
    df = con.execute(f"""
        WITH s AS (
            SELECT *, sum(tok) OVER w AS cum_tok, sum(pv) OVER w AS cum_pv
            FROM read_parquet('{SEC}/{month}.parquet')
            WINDOW w AS (PARTITION BY mk ORDER BY epoch ROWS UNBOUNDED PRECEDING)
        ),
        b AS (SELECT mk, epoch, buy_last FROM s WHERE buy_tok > 0),
        a AS (SELECT mk, epoch, sell_last FROM s WHERE sell_tok > 0)
        SELECT cp.mk, cp.f, cp.tau,
               l.last_p1 AS p_last, cp.tau - l.epoch AS age_last,
               b.buy_last AS p_buy, cp.tau - b.epoch AS age_buy,
               a.sell_last AS p_sell, cp.tau - a.epoch AS age_sell,
               coalesce(l.cum_tok, 0) - coalesce(l0.cum_tok, 0) AS tok_w,
               (coalesce(l.cum_pv, 0) - coalesce(l0.cum_pv, 0))
                   / nullif(coalesce(l.cum_tok, 0) - coalesce(l0.cum_tok, 0), 0) AS vwap_w
        FROM cp
        ASOF LEFT JOIN s l  ON cp.mk = l.mk  AND cp.tau > l.epoch
        ASOF LEFT JOIN s l0 ON cp.mk = l0.mk AND cp.tau_w > l0.epoch
        ASOF LEFT JOIN b    ON cp.mk = b.mk  AND cp.tau > b.epoch
        ASOF LEFT JOIN a    ON cp.mk = a.mk  AND cp.tau > a.epoch
    """).df()
    con.unregister("cp")
    return df








############################################################
# binance_side
############################################################
#
# The reference columns for one asset's checkpoints: S_open
# by family rule (1s_mean3 for 5m/15m/4h, the 1h candle open
# for hourly, the noon-ET 1m close for daily), S_τ from 1s
# data when present (else the last closed 1m kline — up to
# 59s stale, used for HYPE and pre-Sep-2025 hourly), r,
# t_rem and the σ estimators.
#
# Used by:
#   - main (below)
############################################################

def binance_side(cp, s1, s60):
    fam = cp.family.values
    st, tau = cp.start_epoch.values, cp.tau.values


    # STEP 1: the window's opening reference price — for
    # 5m/15m/4h the mean of the last three 1s closes (the
    # best proxy of the smoothed resolving feed, 04_validate)
    # =======================================================
    open_1s = np.mean([s1.before(st - j) for j in range(3)], axis=0)
    open_1m = s60.first(st)
    s_open = np.where(fam == "hourly", open_1m, np.where(np.isnan(open_1s), open_1m, open_1s))
    s_open = np.where(fam == "daily", s60.before(st + 60), s_open)


    # STEP 2: the reference price just before τ
    # =========================================
    s_tau_1s = s1.before(tau)
    s_tau = np.where(np.isnan(s_tau_1s), s60.before(tau // 60 * 60), s_tau_1s)
    src = np.where(np.isnan(s_tau_1s), "1m", "1s")

    out = pd.DataFrame({"s_open": s_open, "s_tau": s_tau, "px_src": src})
    out["r"] = np.log(out.s_tau / out.s_open)
    # a daily window's open is only known 60s after start
    out.loc[(fam == "daily") & (tau < st + 60), "r"] = 0.0
    out["t_rem"] = cp.end_epoch.values - tau
    for name, v in vol_estimators(s60, tau).items():
        out[f"sig_{name}"] = v
    return out








############################################################
# main
############################################################
#
# Seconds tables for every month, then the panel month by
# month: checkpoints → market side (DuckDB) → Binance side
# (numpy, one asset at a time) → cache/panel.parquet.
#
# Used by:
#   - run_all.sh (step 5)
############################################################

def main():
    con = study_connect()
    os.makedirs(SEC, exist_ok=True)
    mk = load_markets()
    mk = mk[mk.start_epoch < TEST_END]
    months = sorted(f[:7] for f in os.listdir(FILLS) if f.endswith(".parquet"))


    # STEP 1: per-second maker aggregates
    # ===================================
    for month in months:
        build_seconds(con, month)


    # STEP 2: checkpoints and their market side
    # =========================================
    parts = []
    for month in months:
        m = mk[mk.month == month]
        cp = pd.DataFrame({"mk": np.repeat(m.mk.values, len(FRACS)),
                           "f": np.tile(FRACS, len(m))})
        cp = cp.merge(m[["mk", "start_epoch", "end_epoch", "horizon_s"]], on="mk")
        cp["tau"] = (cp.start_epoch + np.round(cp.f * cp.horizon_s)).astype("int64")
        cp["tau_w"] = cp.tau - np.maximum(cp.horizon_s // 30, 5)
        t = time.time()
        parts.append(market_side(con, month, cp[["mk", "f", "tau", "tau_w"]]))
        print(f"panel market side {month}: {len(cp):,} checkpoints in {time.time() - t:.0f}s", flush=True)
    panel = pd.concat(parts, ignore_index=True)
    panel = panel.merge(mk[["mk", "family", "asset", "horizon", "horizon_s", "start_epoch", "end_epoch",
                            "win1", "resolved", "month"]], on="mk")


    # STEP 3: Binance side, one asset at a time
    # =========================================
    sides = []
    for asset in SYMBOLS:
        idx = panel.index[panel.asset == asset]
        if len(idx) == 0:
            continue
        s1, s60 = DenseSeries(asset, "1s"), DenseSeries(asset, "1m")
        side = binance_side(panel.loc[idx], s1, s60)
        side.index = idx
        sides.append(side)
        del s1, s60
        print(f"panel binance side {asset}: {len(idx):,}", flush=True)
    panel = panel.join(pd.concat(sides))
    panel.to_parquet(PANEL_PATH, index=False)
    print(f"panel: {len(panel):,} rows, {panel.mk.nunique():,} markets")








if __name__ == "__main__":
    main()
