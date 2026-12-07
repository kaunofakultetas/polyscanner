############################################################
#  [*] 10_rules — tradable FV-gap rules, strict time split
#
#  Q5 of the study. One rule family, scanned on TRAIN
#  (windows starting before 2026-02-01 — in practice 15m
#  only: 5m markets were untraded before 2026-02) and
#  tested ONCE on TEST (2026-02-01 → cutover), on 15m and,
#  as a pure transfer, on 5m:
#
#    FV-gap taker (θ, phase, band, FV mode) — 5 × 4 × 2 × 2
#    = 80 variants scanned
#      decision at the end of second S+j: FV[j] from Binance
#      (fv_grid; σ estimator and k as chosen on TRAIN by
#      06_fairvalue — fv_params; mode "cal" applies the
#      TRAIN recalibration q1_fvcal.csv); send an IOC limit
#      buy of Up at FV - θ or of Down at (1 - FV) - θ
#      execution: it fills only if on-chain maker fills on
#      that side exist D…D+W-1 s later with EVERY fill of
#      that second inside the limit (buy_max ≤ FV - θ, or
#      sell_min ≥ FV + θ); price = that second's VWAP,
#      size = that second's maker volume (the capacity)
#      one trade per window (the earliest), decision
#      seconds restricted by phase (share of the window
#      elapsed) and band (FV inside [0.1, 0.9] or any)
#
#  The observed fills were taken by someone: the backtest
#  assumes we could have been that taker (competition for
#  the same liquidity is not modeled) — PnL is therefore
#  an upper bound at the stated size. Fees: flat 0-3% of
#  notional, the p(1-p)² curve (peak 1.56% at p = 0.5), and
#  the schedule actually in force as dated by 11_fees.py
#  (net_sched: none → A 0.25·(p(1-p))² → B 0.0722·(1-p)).
#
#  Outputs: results/q5_train_scan.csv (every variant),
#  q5_test.csv (the chosen rule: fees, delay D, window W,
#  by asset / month), q5_mispriced_volume.csv,
#  q5_diagnostics.csv (the chosen rule by decision FV,
#  price, phase, size), and the trades cache/q5_trades.parquet
############################################################


import itertools
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (CACHE, RESULTS, SEC, TEST_END, TRAIN_END, DenseSeries,  # noqa: E402
                           cluster_bootstrap, fee_rate, fee_schedule, fv_grid, fv_params,
                           load_markets, load_sec_chunk, second_grid, study_connect)

ASSETS_1S = ["BTC", "ETH", "SOL", "XRP", "DOGE", "BNB"]
THETAS = [0.03, 0.05, 0.08, 0.12, 0.20]
PHASES = {"all": (0.0, 1.0), "early": (0.0, 0.5), "mid": (0.5, 0.8), "late": (0.8, 1.0)}
BANDS = {"any": (0.0, 1.0), "mid": (0.1, 0.9)}
MODES = ["raw", "cal"]
D_MAIN, W_MAIN = 4, 5
D_SENS, W_SENS = [2, 4, 6, 8], [2, 5, 10]
FLAT_FEES = [0.0, 0.01, 0.02, 0.03]
SELECT_FEE = 0.02
MIN_TRADES = 300








############################################################
# fee_curve
############################################################
#
# The p(1-p)²-shaped taker fee rate per $ notional (0.25 ·
# (p(1-p))², 1.56% at p = 0.5, ~0.2% at 0.1 / 0.9) — regime
# A of the schedule 11_fees.py recovers from the tape.
#
# Used by:
#   - summarize (below)
############################################################

def fee_curve(p):
    return 0.25 * (p * (1 - p)) ** 2








############################################################
# first_trade
############################################################
#
# The earliest executable trade per window for one variant:
# for decision seconds j allowed by `allow` (N, H), the
# first execution second t = j + o (o in D…D+W-1) whose
# maker fills are all inside the limit, on either side.
# Returns per window (side, j, t) with side 0 = no trade,
# +1 = bought Up, -1 = bought Down.
#
# Used by:
#   - scan_chunk (below)
############################################################

def first_trade(fv, g, allow, theta, D, W):
    N, H = fv.shape
    best = np.full((N, 3), -1, dtype=np.int64)
    best[:, 0] = 0
    first_t = np.full(N, H + 1)
    for o in range(D, D + W):
        if o >= H:
            break
        up = np.zeros((N, H), dtype=bool)
        dn = np.zeros((N, H), dtype=bool)
        with np.errstate(invalid="ignore"):
            up[:, :H - o] = g["buy_max"][:, o:] <= fv[:, :H - o] - theta
            dn[:, :H - o] = g["sell_min"][:, o:] >= fv[:, :H - o] + theta
        for side, hit in ((1, up & allow), (-1, dn & allow)):
            has = hit.any(axis=1)
            j = np.argmax(hit, axis=1)
            t = j + o
            better = has & (t < first_t)
            best[better] = np.stack([np.full(better.sum(), side), j[better], t[better]], axis=1)
            first_t = np.where(better, t, first_t)
    return best








############################################################
# scan_chunk
############################################################
#
# All variants (θ × phase × band × FV mode) for one chunk
# of windows at delay D / window W: one row per window that
# traded, with the execution VWAP (token1-equivalent p1),
# size, the decision-time FV, outcome and day. `fvs` maps
# mode → FV grid ("raw" diffusion FV, "cal" its TRAIN
# recalibration).
#
# Used by:
#   - run_period (below)
############################################################

def scan_chunk(fvs, g, m, variants, D, W):
    N, H = fvs["raw"].shape
    frac = (np.arange(H) + 1) / H
    y = m.win1.values
    rows = []
    for vid, (theta, phase, band, mode) in variants:
        fv = fvs[mode]
        f0, f1 = PHASES[phase]
        b0, b1 = BANDS[band]
        allow = ((frac >= f0) & (frac < f1))[None, :] & (fv >= b0) & (fv <= b1) & (g["age"] <= 30)
        best = first_trade(fv, g, allow, theta, D, W)
        tr = np.nonzero(best[:, 0] != 0)[0]
        if not len(tr):
            continue
        side, j, t = best[tr, 0], best[tr, 1], best[tr, 2]
        tok = np.where(side > 0, g["buy_tok"][tr, t], g["sell_tok"][tr, t])
        pv = np.where(side > 0, g["buy_pv"][tr, t], g["sell_pv"][tr, t])
        rows.append(pd.DataFrame({"vid": vid, "mk": m.mk.values[tr], "side": side, "j": j, "t": t,
                                  "p1": pv / tok, "tok": tok, "fv": fv[tr, j], "y": y[tr],
                                  "day": m.start_epoch.values[tr] // 86400}))
    return rows








############################################################
# run_period
############################################################
#
# Scans every (asset, horizon, month) chunk of one period
# for the given variants and (D, W) settings; also sums the
# mispriced maker volume (taker fills ≥ θ better than the
# same-second FV) per horizon for the capacity table.
#
# Used by:
#   - main (below)
############################################################

def run_period(con, mk, period, variants_by_hor, settings, sigma, kmap, noise, cal):
    trades, mis = [], []
    lo, hi = (0, TRAIN_END) if period == "train" else (TRAIN_END, TEST_END)
    sel = mk[(mk.start_epoch >= lo) & (mk.start_epoch < hi)]
    for asset in ASSETS_1S:
        s1, s60 = DenseSeries(asset, "1s"), DenseSeries(asset, "1m")
        for (hor, month), m in sel[sel.asset == asset].groupby(["horizon", "month"]):
            if hor not in variants_by_hor or not os.path.exists(f"{SEC}/{month}.parquet"):
                continue
            t0 = time.time()
            m = m.sort_values("mk")
            H = int(m.horizon_s.iloc[0])
            g = second_grid(load_sec_chunk(con, month, m), m.mk.values, m.start_epoch.values, H)
            args = (s1, s60, m.start_epoch.values.astype(np.int64), H, kmap.get(hor, 1.0),
                    noise.get((hor, asset), 1.0) / 1e4, sigma[hor])
            fvs = {"raw": fv_grid(*args), "cal": fv_grid(*args, cal=cal.get(hor))}
            for D, W in settings:
                for r in scan_chunk(fvs, g, m, variants_by_hor[hor], D, W):
                    r["D"], r["W"], r["asset"], r["horizon"], r["month"] = D, W, asset, hor, month
                    trades.append(r)
            # mispriced maker volume at the same second (no delay,
            # calibrated FV) — the pool any rule competes for
            fv = fvs["cal"]
            for theta in THETAS:
                with np.errstate(invalid="ignore"):
                    up = g["buy_max"] <= fv - theta
                    dn = g["sell_min"] >= fv + theta
                usd = (np.where(up, g["buy_pv"], 0).sum() + np.where(dn, g["sell_tok"] - g["sell_pv"], 0).sum())
                mis.append((period, hor, asset, month, theta, usd, g["buy_pv"].sum() + (g["sell_tok"] - g["sell_pv"]).sum()))
            print(f"{period} {asset} {hor} {month}: {len(m):,} windows ({time.time() - t0:.0f}s)", flush=True)
        del s1, s60
    trades = pd.concat(trades, ignore_index=True) if trades else pd.DataFrame()
    mis = pd.DataFrame(mis, columns=["period", "horizon", "asset", "month", "theta", "usd_mispriced", "usd_taker_total"])
    return trades, mis








############################################################
# summarize
############################################################
#
# Per-trade economics of one set of trades: cost = price
# paid per token × size (Up at p1, Down at 1 - p1), PnL =
# payoff - cost, per-$ returns with day-clustered CIs, net
# of flat fees, of the fee curve and of the dated fee
# schedule of 11_fees (net_sched), capacity per day, and
# two robustness views: equal weight per trade and the
# share of PnL from the largest 1% of trades.
#
# Used by:
#   - main (below)
############################################################

def summarize(t, ndays, sched):
    price = np.where(t.side > 0, t.p1, 1 - t.p1)
    payoff = np.where(t.side > 0, t.y, 1 - t.y)
    cost = price * t.tok
    pnl = (payoff - price) * t.tok
    r, lo, hi = cluster_bootstrap(pnl / cost, t.day.values, weights=cost)
    out = {"n_trades": len(t), "n_days": t.day.nunique(), "usd_cost": cost.sum(), "usd_per_day": cost.sum() / ndays,
           "hit_rate": (payoff == 1).mean(), "mean_price": np.average(price, weights=cost),
           "edge_fv_per_usd": np.average(np.where(t.side > 0, t.fv - t.p1, t.p1 - t.fv) / price, weights=cost),
           "pnl_per_usd": r, "lo": lo, "hi": hi, "pnl_usd": pnl.sum()}
    # robustness: every trade at $1 (equal weight), and the
    # share of PnL made by the largest 1% of trades
    e, elo, ehi = cluster_bootstrap(pnl / cost, t.day.values)
    big = np.abs(pnl) >= np.quantile(np.abs(pnl), 0.99)
    out.update({"pnl_per_trade_eqw": e, "eqw_lo": elo, "eqw_hi": ehi,
                "top1pct_pnl_share": pnl[big].sum() / pnl.sum() if pnl.sum() else np.nan,
                "pnl_per_usd_ex_top1pct": pnl[~big].sum() / cost[~big].sum()})
    for fee in FLAT_FEES:
        n, nlo, nhi = cluster_bootstrap(pnl / cost - fee, t.day.values, weights=cost)
        out[f"net{int(fee * 100)}"], out[f"net{int(fee * 100)}_lo"], out[f"net{int(fee * 100)}_hi"] = n, nlo, nhi
    n, nlo, nhi = cluster_bootstrap(pnl / cost - fee_curve(price), t.day.values, weights=cost)
    out["net_curve"], out["net_curve_lo"], out["net_curve_hi"] = n, nlo, nhi
    # the fee schedule actually in force (dated by 11_fees)
    fs = fee_rate(price, t.day.values, t.horizon.values, sched)
    n, nlo, nhi = cluster_bootstrap(pnl / cost - fs, t.day.values, weights=cost)
    out["fee_sched_mean"] = np.average(fs, weights=cost)
    out["net_sched"], out["net_sched_lo"], out["net_sched_hi"] = n, nlo, nhi
    return pd.Series(out)








############################################################
# main
############################################################
#
# TRAIN scan of every variant → the chosen rule (highest
# lower CI bound of net PnL per $ at a 2% fee, ≥ 300
# trades) → ONE test run with its D / W sensitivity, then
# the PnL breakdown of that same rule (no re-selection).
#
# Used by:
#   - run_all.sh (step 10)
############################################################

def main():
    con = study_connect()
    mk = load_markets()
    mk = mk[mk.resolved & (mk.start_epoch < TEST_END) & mk.horizon.isin(["5m", "15m"])
            & mk.family.isin(["updown", "updown_old"]) & mk.asset.isin(ASSETS_1S)]
    sigma, kmap, noise, cal = fv_params(cal=True)
    sched = fee_schedule()
    print(f"FV: sigma={sigma}, k={kmap}, cal={cal}")
    variants = list(enumerate(itertools.product(THETAS, PHASES, BANDS, MODES)))
    vmap = dict(variants)


    # STEP 1: TRAIN — every variant at the main delay/window
    # (15m only: 5m windows before 2026-02 have no fills)
    # ======================================================
    trades, mis_tr = run_period(con, mk, "train", {"15m": variants}, [(D_MAIN, W_MAIN)],
                                sigma, kmap, noise, cal)
    ndays_tr = mk[mk.start_epoch < TRAIN_END].start_epoch.floordiv(86400).nunique()
    scan = []
    for (hor, vid), t in trades.groupby(["horizon", "vid"]):
        s = summarize(t, ndays_tr, sched)
        theta, phase, band, mode = vmap[vid]
        scan.append(pd.concat([pd.Series({"horizon": hor, "vid": vid, "theta": theta, "phase": phase,
                                          "band": band, "fv_mode": mode}), s]))
    scan = pd.DataFrame(scan)
    scan.to_csv(f"{RESULTS}/q5_train_scan.csv", index=False)
    print(scan.sort_values("net2_lo", ascending=False).head(20).to_string())


    # STEP 2: the pre-registered choice, per horizon
    # ==============================================
    ok = scan[scan.n_trades >= MIN_TRADES]
    chosen = ok.loc[ok.groupby("horizon").net2_lo.idxmax()]
    print("CHOSEN on TRAIN:")
    print(chosen[["horizon", "vid", "theta", "phase", "band", "fv_mode", "n_trades", "pnl_per_usd", "net2",
                  "net2_lo"]].to_string())


    # STEP 3: TEST — run once: the chosen variant per horizon
    # under every (D, W) setting (main + sensitivity)
    # =======================================================
    settings = sorted({(d, W_MAIN) for d in D_SENS} | {(D_MAIN, w) for w in W_SENS})
    test_vars = {r.horizon: [(r.vid, vmap[r.vid])] for r in chosen.itertuples()}
    # 5m windows were listed but untraded before 2026-02, so
    # 5m has no TRAIN scan: it gets the 15m choice untouched
    test_vars.setdefault("5m", test_vars["15m"])
    te, mis_te = run_period(con, mk, "test", test_vars, settings, sigma, kmap, noise, cal)
    ndays_te = mk[mk.start_epoch >= TRAIN_END].start_epoch.floordiv(86400).nunique()
    rows = []
    for (hor, D, W), t in te.groupby(["horizon", "D", "W"]):
        rows.append(pd.concat([pd.Series({"horizon": hor, "slice": "ALL", "D": D, "W": W}), summarize(t, ndays_te, sched)]))
    main_te = te[(te.D == D_MAIN) & (te.W == W_MAIN)]
    for key in ("asset", "month"):
        for (hor, v), t in main_te.groupby(["horizon", key]):
            rows.append(pd.concat([pd.Series({"horizon": hor, "slice": f"{key}={v}", "D": D_MAIN, "W": W_MAIN}),
                                   summarize(t, t.day.nunique(), sched)]))
    res = pd.DataFrame(rows)
    res.to_csv(f"{RESULTS}/q5_test.csv", index=False)
    print(res.to_string())
    mis = pd.concat([mis_tr, mis_te]).groupby(["period", "horizon", "theta"])[["usd_mispriced", "usd_taker_total"]].sum()
    mis["share"] = mis.usd_mispriced / mis.usd_taker_total
    mis.reset_index().to_csv(f"{RESULTS}/q5_mispriced_volume.csv", index=False)
    print(mis.to_string())


    # STEP 4: where the chosen rule's PnL comes from — by
    # decision FV, execution price, window phase and size,
    # TRAIN vs TEST at the main D / W (no re-selection)
    # ====================================================
    tr_c = trades[trades.vid.isin(chosen.vid)].assign(period="train")
    te_c = main_te.assign(period="test")
    both = pd.concat([tr_c, te_c], ignore_index=True)
    both.to_parquet(f"{CACHE}/q5_trades.parquet", index=False)
    both["price"] = np.where(both.side > 0, both.p1, 1 - both.p1)
    both["fv_side"] = np.where(both.side > 0, both.fv, 1 - both.fv)
    both["frac"] = (both.t + 1) / both.horizon.map({"5m": 300, "15m": 900})
    both["cost"] = both.price * both.tok
    cuts = {"fv_side": [0, 0.3, 0.5, 0.7, 0.9, 0.97, 1.0], "price": [0, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0],
            "frac": [0, 0.25, 0.5, 0.75, 0.9, 1.0], "cost": [0, 10, 100, 1000, 1e12]}
    diag = []
    for key, edges in cuts.items():
        both["bucket"] = pd.cut(both[key], edges, include_lowest=True).astype(str)
        for (hor, per, b), t in both.groupby(["horizon", "period", "bucket"]):
            if len(t) >= 30:
                s = summarize(t, t.day.nunique(), sched)
                diag.append(pd.concat([pd.Series({"horizon": hor, "period": per, "by": key, "bucket": b}), s]))
    diag = pd.DataFrame(diag)
    diag.to_csv(f"{RESULTS}/q5_diagnostics.csv", index=False)
    print(diag[["horizon", "period", "by", "bucket", "n_trades", "usd_cost", "pnl_per_usd", "lo", "hi",
                "pnl_per_trade_eqw"]].to_string())








if __name__ == "__main__":
    main()
