############################################################
#  [*] 12_comovement — a market's asset from its price path
#
#  The live fallback when a market's smart account is not in
#  the registry: once its window has started, its price
#  follows the fair value of ITS asset (crypto_updown: the
#  market absorbs a Binance move within seconds). With the
#  window known (start from the creation time, horizon from
#  the account's cadence), every candidate asset a is scored
#  on the market's seconds with maker fills in [start, τ)
#  (p = that second's mean fill price of Up, FV_a = the
#  crypto_updown diffusion fair value from Binance a's 1s
#  closes — HYPE: 1m futures — at second − L, σ = trailing
#  1h realized volatility):
#
#    level    mean (p − FV_a)²
#    centered the same after removing the mean offset (the
#             market's persistent disagreement with the model
#             — crypto_updown: φ(60 s) = 0.52 — is not
#             evidence about the asset)
#    diff     mean (Δp − ΔFV_a)² over consecutive fill seconds
#    diffD    the same with Δ over ≥ D seconds (each row paired
#             with the market's last row at least D s
#             earlier): longer steps lift the FV signal above
#             the fills' bid/ask bounce (D = 10, 30)
#
#  Predict argmin. Decision rules:
#
#    single   each market on its own
#    joint    the markets of one window slot (same start and
#             horizon, one per asset) matched one-to-one to
#             the assets (linear_sum_assignment)
#    account  an account's k consecutive markets pooled (sum
#             of their per-market scores at τ = full window)
#             — how fast co-movement labels a NEW account
#
#  Statistic and lag L are chosen on TRAIN (windows starting
#  before SPLIT); TEST is scored once with the choice. Writes
#
#    results/comove_train_scan.csv  TRAIN accuracy per
#                                   statistic × lag × horizon
#    results/comove_accuracy.csv    TEST accuracy per horizon
#                                   × asset × τ × rule
#    results/comove_account.csv     TEST account labels from
#                                   k pooled markets
#    results/comove_margin.csv      accuracy vs coverage above
#                                   a score-ratio margin
#    results/comove_confusion.csv   true × predicted (TEST,
#                                   single, τ = 120 s)
############################################################


import sys
import time

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, "/research/updown_identify")
from identify_common import (ASSETS, CACHE, HORIZON_S, RESULTS, SYMBOLS, Klines, fair_value,  # noqa: E402
                             sigma_1m, wilson)

SPLIT = 1776816000

# decision times τ (seconds after the window start)
TAUS = {"5m": [10, 20, 30, 45, 60, 90, 120, 180, 240, 299],
        "15m": [10, 20, 30, 60, 90, 120, 180, 300, 600, 899],
        "4h": [30, 60, 300, 900, 1800, 3600, 7200, 14399]}
LAGS = [2, 3, 4, 5, 6, 8]
STATS = ["level", "centered", "diff", "diff10", "diff30"]
ACCOUNT_K = [1, 2, 3, 5, 8]
MARGINS = [1.0, 1.1, 1.25, 1.5, 2.0, 3.0]








############################################################
# second_prices
############################################################
#
# Maker fills → one row per (market, second) inside [start,
# end): the mean p1 of that second, with the market's
# start, end, horizon and true asset; sorted by (mk, epoch).
#
# Used by:
#   - main (below)
############################################################

def second_prices(truth):
    f = pd.read_parquet(f"{CACHE}/fills.parquet", columns=["mk", "epoch", "p1"])
    m = pd.read_parquet(f"{CACHE}/fills_markets.parquet").merge(
        truth[["condition_id", "asset", "horizon", "created_block"]], on="condition_id")
    f = f.merge(m[["mk", "start", "end"]], on="mk")
    f = f[(f.epoch >= f.start) & (f.epoch < f.end)]
    s = f.groupby(["mk", "epoch"], sort=True).p1.mean().reset_index()
    s = s.merge(m[["mk", "start", "end", "horizon", "asset"]], on="mk").sort_values(["mk", "epoch"])
    return s.reset_index(drop=True), m.sort_values("mk").reset_index(drop=True)








############################################################
# fv_matrix
############################################################
#
# (rows × assets) fair values of every candidate at each
# row's (second − lag): window-open reference = mean of the
# last three 1s closes before the start (1m open for HYPE),
# σ = trailing 1h realized volatility at the start.
#
# Used by:
#   - main (below)
############################################################

def fv_matrix(s, lag, series):
    starts = np.unique(s.start.values)
    cols = []
    for a in ASSETS:
        k, k1m = series[a]
        if k.step == 1:
            s_open = np.mean([k.before(starts - j) for j in range(3)], axis=0)
        else:
            s_open = k.first(starts)
        sig = sigma_1m(k1m, starts)
        so = pd.Series(s_open, index=starts).reindex(s.start.values).values
        sg = pd.Series(sig, index=starts).reindex(s.start.values).values
        px = k.before(s.epoch.values + 1 - lag)
        cols.append(fair_value(np.log(px / so), sg, s.end.values - s.epoch.values))
    return np.column_stack(cols)








############################################################
# pair_back
############################################################
#
# For every row: the index of the same market's last row at
# least D seconds earlier (−1 when there is none). Rows are
# sorted by (mk, epoch), so one searchsorted on the combined
# key finds them all.
#
# Used by:
#   - main (below)
############################################################

def pair_back(mk, epoch, d):
    key = mk.astype(np.int64) * (1 << 32) + epoch.astype(np.int64)
    j = np.searchsorted(key, key - d, side="right") - 1
    ok = (j >= 0) & (mk[np.clip(j, 0, None)] == mk)
    return np.where(ok, j, -1)








############################################################
# scores_at
############################################################
#
# Per market, per candidate: the statistic over its rows
# with second < start + τ → (markets × assets), NaN for a
# market with no such row (diff: fewer than two). Sums go
# through np.bincount on the market codes.
#
# Used by:
#   - main (below)
############################################################

def scores_at(stat, e, de, first, codes, n_mk, rel, tau):
    sel = rel < tau
    c = codes[sel]
    n = np.bincount(c, minlength=n_mk).astype(float)
    out = np.empty((n_mk, e.shape[1]))
    if stat.startswith("diff"):
        d2, valid = de[stat]
        dsel = sel & valid
        dc = codes[dsel]
        dn = np.bincount(dc, minlength=n_mk).astype(float)
        for j in range(e.shape[1]):
            out[:, j] = np.bincount(dc, weights=d2[dsel, j], minlength=n_mk) / np.maximum(dn, 1)
        out[dn == 0] = np.nan
        return out
    for j in range(e.shape[1]):
        s2 = np.bincount(c, weights=e[sel, j] ** 2, minlength=n_mk) / np.maximum(n, 1)
        if stat == "centered":
            s1 = np.bincount(c, weights=e[sel, j], minlength=n_mk) / np.maximum(n, 1)
            s2 = s2 - s1 ** 2 + 1e-6
        out[:, j] = s2
    out[n == 0] = np.nan
    return out








############################################################
# joint_assign
############################################################
#
# Slot-wise one-to-one matching of markets to assets that
# minimizes the total score (a market without rows costs the
# same for every asset). Returns the asset index per market.
#
# Used by:
#   - main (below)
############################################################

def joint_assign(score, slot_codes):
    pred = np.full(len(score), -1)
    order = np.argsort(slot_codes, kind="stable")
    bounds = np.flatnonzero(np.diff(slot_codes[order])) + 1
    for grp in np.split(order, bounds):
        cost = score[grp]
        cost = np.where(np.isnan(cost), np.nanmean(cost) if np.isfinite(cost).any() else 0.0, cost)
        r, c = linear_sum_assignment(cost)
        pred[grp[r]] = c
    return pred








############################################################
# argmin_pred
############################################################
#
# (markets × assets) scores → (prediction, has data, ratio
# of the second-best to the best score).
#
# Used by:
#   - main (below)
############################################################

def argmin_pred(score):
    has = np.isfinite(score).any(axis=1)
    filled = np.where(np.isnan(score), np.inf, score)
    pred = np.where(has, filled.argmin(axis=1), -1)
    srt = np.sort(filled, axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = np.where(has, srt[:, 1] / np.maximum(srt[:, 0], 1e-12), np.nan)
    return pred, has, ratio








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    t = time.time()
    truth = pd.read_parquet(f"{CACHE}/truth.parquet")
    s, m = second_prices(truth)
    mks = m.mk.values
    codes = pd.Series(np.arange(len(mks)), index=mks).reindex(s.mk.values).values
    rel = (s.epoch - s.start).values
    first = np.r_[True, s.mk.values[1:] != s.mk.values[:-1]]
    y = m.asset.map({a: i for i, a in enumerate(ASSETS)}).values
    period = np.where(m.start.values < SPLIT, "train", "test")
    slot_codes = pd.factorize(m.start.astype(str) + m.horizon)[0]
    print(f"{len(s):,} market-seconds with maker fills in {s.mk.nunique():,} markets ({time.time() - t:.0f}s)",
          flush=True)
    t0, t1 = int(s.start.min()) - 7200, int(s.epoch.max()) + 60
    series = {}
    for a in ASSETS:
        market, symbol = SYMBOLS[a]
        k1m = Klines(symbol, "1m", t0, t1)
        series[a] = (Klines(symbol, "1s", t0, t1) if market == "spot" else k1m, k1m)


    # STEP 1: TRAIN scan — statistic × lag, mean accuracy
    # over the horizon's decision times (single rule)
    # ===================================================
    scan, fvs = [], {}
    for lag in LAGS:
        F = fv_matrix(s, lag, series)
        # float32 keeps the 6 lags × 4 error matrices < 3 GB
        e = (s.p1.values[:, None] - F).astype(np.float32)
        de = {"diff": ((np.vstack([np.zeros((1, F.shape[1]), np.float32), np.diff(e, axis=0)]) ** 2), ~first)}
        for dd in (10, 30):
            back = pair_back(s.mk.values, s.epoch.values, dd)
            de[f"diff{dd}"] = ((e - e[np.maximum(back, 0)]) ** 2, back >= 0)
        fvs[lag] = (e, de)
        for stat in STATS:
            for h in HORIZON_S:
                sel = (m.horizon.values == h) & (period == "train")
                accs = []
                for tau in TAUS[h]:
                    pred, has, _ = argmin_pred(scores_at(stat, e, de, first, codes, len(mks), rel, tau))
                    accs.append(((pred == y) & sel).sum() / max((has & sel).sum(), 1))
                scan.append({"lag": lag, "stat": stat, "horizon": h, "train_accuracy": float(np.mean(accs))})
            print(f"lag {lag} {stat}: " + ", ".join(f"{r['horizon']} {r['train_accuracy']:.3f}"
                                                   for r in scan[-3:]) + f" ({time.time() - t:.0f}s)", flush=True)
    scan = pd.DataFrame(scan)
    scan.to_csv(f"{RESULTS}/comove_train_scan.csv", index=False)
    best = scan.loc[scan.groupby("horizon").train_accuracy.idxmax()].set_index("horizon")
    print(best.to_string(), flush=True)


    # STEP 2: TEST with each horizon's TRAIN choice — single
    # and joint rules at every τ
    # ======================================================
    rows, preds = [], []
    for h in HORIZON_S:
        lag, stat = int(best.loc[h, "lag"]), best.loc[h, "stat"]
        e, de = fvs[lag]
        hm = m.horizon.values == h
        for tau in TAUS[h]:
            score = scores_at(stat, e, de, first, codes, len(mks), rel, tau)
            single, has, ratio = argmin_pred(score)
            joint = np.full(len(mks), -1)
            joint[hm] = joint_assign(score[hm], slot_codes[hm])
            preds.append(pd.DataFrame({"mk": mks[hm], "horizon": h, "tau": tau, "pred": single[hm], "truth": y[hm],
                                       "ratio": ratio[hm], "has": has[hm], "period": period[hm]}))
            for rule, pred in (("single", single), ("joint", joint)):
                for per in ("train", "test"):
                    for a_i, a in enumerate(ASSETS):
                        sel = hm & (period == per) & (y == a_i)
                        rows.append({"horizon": h, "tau": tau, "rule": rule, "period": per, "asset": a,
                                     "lag": lag, "stat": stat, "n": int(sel.sum()),
                                     "with_fills": int((sel & has).sum()), "correct": int((sel & (pred == y)).sum())})
    acc = pd.DataFrame(rows)
    acc.to_csv(f"{RESULTS}/comove_accuracy.csv", index=False)
    summ = acc[acc.period == "test"].groupby(["horizon", "tau", "rule"])[["n", "with_fills", "correct"]].sum()
    summ["accuracy_with_fills"] = summ.correct / summ.with_fills.clip(lower=1)
    summ["coverage"] = summ.with_fills / summ.n
    print(summ.round(4).to_string(), flush=True)


    # STEP 3: account pooling — the sum of k consecutive
    # markets' full-window scores of one series (TEST)
    # ==================================================
    arows = []
    for h in HORIZON_S:
        lag, stat = int(best.loc[h, "lag"]), best.loc[h, "stat"]
        e, de = fvs[lag]
        score = scores_at(stat, e, de, first, codes, len(mks), rel, HORIZON_S[h])
        z = score / np.nanmean(score, axis=1, keepdims=True)
        for a_i, a in enumerate(ASSETS):
            idx = np.flatnonzero((m.horizon.values == h) & (period == "test") & (y == a_i)
                                 & np.isfinite(score).all(axis=1))
            idx = idx[np.argsort(m.start.values[idx])]
            for k in ACCOUNT_K:
                blocks = len(idx) // k
                if blocks == 0:
                    continue
                pooled = z[idx[:blocks * k]].reshape(blocks, k, -1).sum(axis=1)
                arows.append({"horizon": h, "asset": a, "k": k, "blocks": blocks,
                              "correct": int((pooled.argmin(axis=1) == a_i).sum())})
    ac = pd.DataFrame(arows).groupby(["horizon", "k"])[["blocks", "correct"]].sum().reset_index()
    ac["accuracy"] = ac.correct / ac.blocks
    ac[["lo", "hi"]] = [wilson(k, n) for k, n in zip(ac.correct, ac.blocks)]
    ac.to_csv(f"{RESULTS}/comove_account.csv", index=False)
    print(ac.round(4).to_string(), flush=True)


    # STEP 4: margin rule (single) and the confusion table
    # ====================================================
    p = pd.concat(preds, ignore_index=True)
    test = p[(p.period == "test") & p.has]
    mrows = []
    for (h, tau), g in test.groupby(["horizon", "tau"]):
        for mg in MARGINS:
            d = g[g.ratio >= mg]
            k, n = int((d.pred == d.truth).sum()), len(d)
            lo, hi = wilson(k, n)
            mrows.append({"horizon": h, "tau": tau, "margin": mg, "declared": n / len(g), "n": n,
                          "accuracy": k / n if n else np.nan, "lo": lo, "hi": hi})
    pd.DataFrame(mrows).to_csv(f"{RESULTS}/comove_margin.csv", index=False)
    c = test[(test.tau == 120) & (test.horizon == "5m")]
    conf = pd.crosstab(c.truth.map(dict(enumerate(ASSETS))), c.pred.map(dict(enumerate(ASSETS))))
    conf.to_csv(f"{RESULTS}/comove_confusion.csv")
    print(conf.to_string())








if __name__ == "__main__":
    main()
