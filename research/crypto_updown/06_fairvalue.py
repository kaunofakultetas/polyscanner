############################################################
#  [*] 06_fairvalue — market price vs a diffusion fair value
#
#  Q1 of the study. At each panel checkpoint τ inside a
#  window (cache/panel.parquet, 05_panel.py) compares two
#  forecasts of the outcome:
#
#    market  p1 of maker fills just before τ: p_last (last
#            fill), p_mid ((last taker-buy + last taker-
#            sell)/2), vwap_w (VWAP over the last H/30) —
#            the representation is picked on TRAIN
#    FV      Φ(r / √(k²σ²·t_rem + s²)): r = log return
#            since the open, σ per √s from rv15m / rv1h /
#            rv24h / ewma, s = the reference noise implied by the
#            Binance-vs-resolution misses (04_validate), k
#            a volatility scale fitted on TRAIN per horizon
#
#  TRAIN = windows starting before 2026-02-01, TEST = the
#  rest up to the cutover. Scores: log-loss, Brier and
#  calibration per horizon × checkpoint; differences with
#  day-clustered bootstrap CIs; a logistic blend (logit
#  market + logit FV) fitted on TRAIN and scored on TEST;
#  and the residual table E[y - p_mkt | FV - p_mkt].
#
#  Outputs: results/q1_scores.csv, q1_kfit.csv, q1_fvcal.csv
#  (the TRAIN tail floor ε of fv_cal = ε/2 + (1 - ε)·FV),
#  q1_calibration.csv, q1_blend.csv,
#  q1_residual.csv (gap = fv_cal - market),
#  q1_residual_by_age.csv (the residual slope by the age of
#  the last trade — separates staleness from mispricing)
############################################################


import sys

import numpy as np
import pandas as pd
# statsmodels.api fails to import under pandas 3 (tsa
# decorators); the discrete models import fine directly
from statsmodels.discrete.discrete_model import Logit
from statsmodels.tools.tools import add_constant

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (CACHE, RESULTS, TRAIN_END, brier, cluster_bootstrap,  # noqa: E402
                           fair_value, logit, logloss, tail_floor)

PANEL_PATH = f"{CACHE}/panel.parquet"

SIGMAS = ["rv15m", "rv1h", "rv24h", "ewma"]
K_GRID = np.round(np.arange(0.5, 2.01, 0.02), 2)
EPS_GRID = np.round(np.arange(0.0, 0.1001, 0.0025), 4)
MARKET_REPS = ["p_last", "p_mid", "vwap_w"]
HORIZONS = ["5m", "15m", "1h", "4h", "1d"]








############################################################
# load_panel
############################################################
#
# Resolved checkpoints with f > 0 (the open itself is
# 08_biases.py's), the three market representations (NaN
# when the underlying fills are older than max(10s, H/10)),
# the reference noise s per (family, horizon, asset), the
# period label and the day cluster.
#
# Used by:
#   - main (below)
############################################################

def load_panel():
    p = pd.read_parquet(PANEL_PATH)
    p = p[p.resolved & p.win1.notna() & (p.f > 0)].copy()
    p["y"] = p.win1.astype(float)
    p["period"] = np.where(p.start_epoch < TRAIN_END, "train", "test")
    p["day"] = p.start_epoch // 86400
    amax = np.maximum(10, p.horizon_s / 10)
    p["p_last"] = p.p_last.where(p.age_last <= amax)
    p["p_mid"] = ((p.p_buy + p.p_sell) / 2).where((p.age_buy <= amax) & (p.age_sell <= amax))
    p["vwap_w"] = p.vwap_w.where(p.tok_w > 0)
    noise = pd.read_csv(f"{RESULTS}/validation_noise.csv")
    p = p.merge(noise[["family", "horizon", "asset", "noise_bp"]], on=["family", "horizon", "asset"], how="left")
    p["noise"] = p.noise_bp.fillna(0.0) / 1e4
    return p








############################################################
# fit_k
############################################################
#
# The volatility scale k minimizing TRAIN log-loss for one
# horizon and σ estimator (grid search).
#
# Used by:
#   - main (below)
############################################################

def fit_k(tr, sig):
    col = f"sig_{sig}"
    ok = tr[col].notna() & tr.r.notna()
    t = tr[ok]
    ll = [logloss(fair_value(t.r.values, t[col].values, t.t_rem.values, t.noise.values, k), t.y.values).mean()
          for k in K_GRID]
    return K_GRID[int(np.argmin(ll))], float(np.min(ll)), int(ok.sum())








############################################################
# score_rows
############################################################
#
# One results row per (horizon, f, period, forecaster):
# mean log-loss / Brier and the log-loss difference to the
# market with its day-clustered 95% CI, on the rows where
# the market and every FV variant are all defined (so all
# forecasters are scored on identical checkpoints).
#
# Used by:
#   - main (below)
############################################################

def score_rows(g, forecasters, hor, f, period):
    rows = []
    ll_m = logloss(g.p_mkt.values, g.y.values)
    for name in forecasters:
        ll = logloss(g[name].values, g.y.values)
        d, lo, hi = cluster_bootstrap(ll - ll_m, g.day.values)
        rows.append((hor, f, period, name, len(g), ll.mean(), brier(g[name].values, g.y.values).mean(), d, lo, hi))
    return rows








############################################################
# main
############################################################
#
# Picks the market representation and fits k on TRAIN,
# then scores every forecaster per horizon × checkpoint in
# both periods, the blend, calibration and residual tables.
#
# Used by:
#   - run_all.sh (step 6)
############################################################

def main():
    p = load_panel()
    print(f"panel checkpoints (resolved, f>0): {len(p):,}")


    # STEP 1: the market representation with the best TRAIN
    # log-loss on rows where all three exist
    # =====================================================
    tr = p[p.period == "train"]
    both = tr.dropna(subset=MARKET_REPS)
    rep_ll = {rep: logloss(both[rep].values, both.y.values).mean() for rep in MARKET_REPS}
    best_rep = min(rep_ll, key=rep_ll.get)
    print(f"market representations, TRAIN log-loss on {len(both):,} common rows: {rep_ll} → {best_rep}")
    p["p_mkt"] = p[best_rep]


    # STEP 2: σ scale k per horizon × estimator on TRAIN
    # (horizons without TRAIN windows borrow the 15m k)
    # ==================================================
    kfit = []
    for hor in HORIZONS:
        t = p[(p.period == "train") & (p.horizon == hor)]
        for sig in SIGMAS:
            k, ll, n = fit_k(t, sig) if len(t) else (np.nan, np.nan, 0)
            kfit.append((hor, sig, k, ll, n))
    kfit = pd.DataFrame(kfit, columns=["horizon", "sigma", "k", "train_logloss", "n_train"])
    kfit.to_csv(f"{RESULTS}/q1_kfit.csv", index=False)
    print(kfit.to_string())
    k15 = {r.sigma: r.k for r in kfit[kfit.horizon == "15m"].itertuples()}
    kmap = {(r.horizon, r.sigma): (r.k if not np.isnan(r.k) else k15.get(r.sigma, 1.0)) for r in kfit.itertuples()}
    for sig in SIGMAS:
        p[f"fv_{sig}_k1"] = fair_value(p.r.values, p[f"sig_{sig}"].values, p.t_rem.values, p.noise.values)
        ks = np.array([kmap[(h, sig)] for h in p.horizon])
        p[f"fv_{sig}"] = fair_value(p.r.values, p[f"sig_{sig}"].values, p.t_rem.values, p.noise.values, ks)
    fvs = [f"fv_{s}" for s in SIGMAS] + [f"fv_{s}_k1" for s in SIGMAS]


    # STEP 3: the diffusion FV is overconfident in its tails
    # (jumps, reference-feed disagreement): the TRAIN tail
    # floor fv_cal = ε/2 + (1 - ε)·FV per horizon, for the
    # horizon's best fitted-k σ (grid MLE of ε) — FV-only
    # rows, so 5m (TRAIN windows resolved untraded) gets one
    # ======================================================
    fvcal = []
    for hor in HORIZONS:
        kk = kfit[(kfit.horizon == hor)].dropna(subset=["k"])
        if not len(kk):
            continue
        sig = kk.loc[kk.train_logloss.idxmin()].sigma
        t = p[(p.period == "train") & (p.horizon == hor)].dropna(subset=[f"fv_{sig}"])
        ll = [logloss(tail_floor(t[f"fv_{sig}"].values, e), t.y.values).mean() for e in EPS_GRID]
        fvcal.append((hor, sig, kmap[(hor, sig)], EPS_GRID[int(np.argmin(ll))], min(ll), len(t)))
    fvcal = pd.DataFrame(fvcal, columns=["horizon", "sigma", "k", "eps", "train_logloss", "n_train"])
    fvcal.to_csv(f"{RESULTS}/q1_fvcal.csv", index=False)
    print(fvcal.to_string())
    p["fv_cal"] = np.nan
    for r in fvcal.itertuples():
        sel = p.horizon == r.horizon
        p.loc[sel, "fv_cal"] = tail_floor(p.loc[sel, f"fv_{r.sigma}"].values, r.eps)
    fvs.append("fv_cal")


    # STEP 4: scores per horizon × checkpoint × period on
    # the common rows (market + all FV variants defined)
    # ===================================================
    ev = p.dropna(subset=["p_mkt"] + fvs)
    print(f"scored checkpoints: {len(ev):,} ({len(ev) / len(p):.0%} of panel)")
    rows = []
    for (hor, f, period), g in ev.groupby(["horizon", "f", "period"]):
        rows += score_rows(g, ["p_mkt"] + fvs, hor, f, period)
    for (hor, period), g in ev.groupby(["horizon", "period"]):
        rows += score_rows(g, ["p_mkt"] + fvs, hor, "all", period)
    sc = pd.DataFrame(rows, columns=["horizon", "f", "period", "forecaster", "n", "logloss", "brier",
                                     "d_logloss_vs_mkt", "d_lo", "d_hi"])
    sc.to_csv(f"{RESULTS}/q1_scores.csv", index=False)
    show = sc[(sc.f == "all") & sc.forecaster.isin(["p_mkt"] + [f"fv_{s}" for s in SIGMAS])]
    print(show.to_string())


    # STEP 5: the logistic blend — fitted on TRAIN per
    # horizon × checkpoint bucket, scored on TEST
    # ================================================
    best_fv = min([f"fv_{s}" for s in SIGMAS],
                  key=lambda c: logloss(ev[ev.period == "train"][c].values, ev[ev.period == "train"].y.values).mean())
    print(f"best FV on TRAIN: {best_fv}")
    ev["x_m"], ev["x_f"] = logit(ev.p_mkt.values), logit(ev[best_fv].values)
    ev["fb"] = pd.cut(ev.f.astype(float), [0, 0.35, 0.75, 1.0], labels=["early", "mid", "late"])
    blend = []
    for (hor, fb), g in ev.groupby(["horizon", "fb"], observed=True):
        tr, te = g[g.period == "train"], g[g.period == "test"]
        if len(tr) < 500 or len(te) < 500:
            continue
        X = add_constant(tr[["x_m", "x_f"]])
        fit = Logit(tr.y, X).fit(disp=0, cov_type="cluster", cov_kwds={"groups": tr.day})
        pb = fit.predict(add_constant(te[["x_m", "x_f"]]))
        d_bm, lo_bm, hi_bm = cluster_bootstrap(logloss(pb.values, te.y.values) - logloss(te.p_mkt.values, te.y.values),
                                               te.day.values)
        blend.append((hor, fb, len(tr), len(te), fit.params["const"], fit.params["x_m"], fit.bse["x_m"],
                      fit.params["x_f"], fit.bse["x_f"], logloss(te.p_mkt.values, te.y.values).mean(),
                      logloss(te[best_fv].values, te.y.values).mean(), logloss(pb.values, te.y.values).mean(),
                      d_bm, lo_bm, hi_bm))
    blend = pd.DataFrame(blend, columns=["horizon", "fbucket", "n_train", "n_test", "b0", "b_mkt", "se_mkt",
                                         "b_fv", "se_fv", "test_ll_mkt", "test_ll_fv", "test_ll_blend",
                                         "d_blend_vs_mkt", "d_lo", "d_hi"])
    blend.to_csv(f"{RESULTS}/q1_blend.csv", index=False)
    print(blend.to_string())


    # STEP 6: calibration (20 bins) of the market, the best
    # raw FV and fv_cal
    # =====================================================
    cal = []
    for name in ["p_mkt", best_fv, "fv_cal"]:
        b = np.clip((ev[name] * 20).astype(int), 0, 19)
        g = ev.assign(bin=b).groupby(["horizon", "period", "bin"])
        c = g.agg(n=("y", "size"), mean_p=(name, "mean"), mean_y=("y", "mean")).reset_index()
        c["forecaster"] = name
        cal.append(c)
    pd.concat(cal).to_csv(f"{RESULTS}/q1_calibration.csv", index=False)


    # STEP 7: residual predictability — does the gap to FV
    # predict the outcome beyond the market price?
    # ====================================================
    edges = [-1, -0.3, -0.2, -0.1, -0.05, -0.02, 0.02, 0.05, 0.1, 0.2, 0.3, 1]
    ev["gap"] = ev.fv_cal - ev.p_mkt
    ev["gap_bin"] = pd.cut(ev.gap, edges)
    res = []
    for (hor, fb, period, gb), g in ev.groupby(["horizon", "fb", "period", "gap_bin"], observed=True):
        m, lo, hi = cluster_bootstrap((g.y - g.p_mkt).values, g.day.values)
        res.append((hor, fb, period, str(gb), len(g), g.gap.mean(), m, lo, hi))
    res = pd.DataFrame(res, columns=["horizon", "fbucket", "period", "gap_bin", "n", "mean_gap",
                                     "mean_y_minus_p", "lo", "hi"])
    res.to_csv(f"{RESULTS}/q1_residual.csv", index=False)
    print(res[res.horizon.isin(["5m", "15m"])].to_string())


    # STEP 8: is the residual just a stale last trade? The
    # slope Σ gap·(y - p) / Σ gap² by the age of the market
    # price (1 = the outcome moves one-for-one with the gap)
    # ======================================================
    ev["age_bin"] = pd.cut(ev.age_last.astype(float), [0, 1, 3, 6, 15, 30, 90, 360, 1e9], right=True)
    sl = []
    for (hor, period, ab), g in ev[ev.gap.abs() > 1e-6].groupby(["horizon", "period", "age_bin"], observed=True):
        s, lo, hi = cluster_bootstrap(((g.y - g.p_mkt) / g.gap).values, g.day.values, weights=(g.gap ** 2).values)
        sl.append((hor, period, str(ab), len(g), g.gap.abs().mean(), s, lo, hi))
    sl = pd.DataFrame(sl, columns=["horizon", "period", "age_s", "n", "mean_abs_gap", "slope", "lo", "hi"])
    sl.to_csv(f"{RESULTS}/q1_residual_by_age.csv", index=False)
    print(sl.to_string())








if __name__ == "__main__":
    main()
