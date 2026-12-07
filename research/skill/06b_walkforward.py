############################################################
#  [*] 06b_walkforward — Q3: which skill score persists out
#      of sample?
#
#  For every window k (quarters 2023Q2 … 2026Q2 stub) and
#  universe, every score of wf_lib.SCORES is computed from
#  the prior table (markets resolved before the window) and
#  judged on the wallets' NEXT-window fills (decision-time
#  outcome, valued at resolution):
#
#    - rank IC: Spearman(score, next ROI) and (score, next
#      edge) over eligible wallets with ≥ 5 next-window units
#    - deciles: all eligible wallets ranked at T (no future
#      conditioning); pooled next-window ROI / edge per
#      decile, D10 − D1 spread, 95% CIs by the block
#      bootstrap over market clusters
#    - top-100 / top-1000: next-window Σ PnL, pooled ROI and
#      edge, hit rate, survival (share still trading)
#
#  Periods: "select" = windows starting before 2026 (all
#  choices are made here), "holdout" = 2026Q1 + the 2026Q2
#  stub, reported once. Eligibility = ≥ MIN_UNITS prior
#  units; sensitivity to that threshold, to the prior sample
#  size (min-sample curves) and to the outcome definition
#  (resolution-window) is written alongside. Results:
#
#    results/q3_ic_<uni>.csv, q3_ic_summary_<uni>.csv,
#    q3_deciles_<uni>.csv, q3_topn_<uni>.csv,
#    q3_topn_windows_<uni>.csv, q3_minsample_<uni>.csv,
#    q3_eligibility_<uni>.csv, q3_eb_params_<uni>.csv,
#    q3_windows_<uni>.csv, q3_robust_rnext_<uni>.csv,
#    q3_deciles_ew_<uni>.csv (equal-weighted decile outcomes
#    of active wallets, per window)
############################################################


import os
import time

import numpy as np
import pandas as pd

from skill_common import save_csv, WINDOWS, HOLDOUT_START
from wf_lib import (SCORES, WF_DIR, compute_scores, load_prior, load_next, load_rnext, wallet_outcomes,
                    group_sums, boot_groups)

MIN_UNITS = 10
MIN_NEXT_UNITS = 5
TOP_N = (100, 1000)
KEY_SCORES = ["pnl", "roi", "winrate", "edge_usd", "tstat_roi", "tstat_edge", "tstat_roi_g", "eb_roi", "eb_edge",
              "eb_edge_z", "eb_edge_365", "sig_skill", "pv_edge_10k"]
SAMPLE_BINS = [1, 3, 5, 10, 20, 50, 100, 300, 10**9]
SAMPLE_LABELS = ["1-2", "3-4", "5-9", "10-19", "20-49", "50-99", "100-299", "300+"]
ELIG_GRID = [1, 3, 5, 20, 50, 100]








############################################################
# spearman
############################################################
#
# Rank correlation of two aligned Series, NaN-safe; None
# when fewer than 30 complete pairs.
#
# Used by:
#   - evaluate_window (below)
############################################################

def spearman(a, b):
    m = a.notna() & b.notna() & np.isfinite(a) & np.isfinite(b)
    if m.sum() < 30:
        return np.nan
    return np.corrcoef(a[m].rank().values, b[m].rank().values)[0, 1]








############################################################
# evaluate_window
############################################################
#
# All per-window evaluations of one universe: IC rows,
# per-(score) decile and top-N block sums (accumulated by
# the caller per period), per-window top-N point rows,
# min-sample IC rows, the eligibility grid, and equal-
# weighted decile outcomes of the active wallets (mean /
# median next edge, mean ROI winsorized to [−1, 5], hit
# rate) — the dollar-pooled deciles are dominated by each
# decile's largest wallets, these are not.
#
# Used by:
#   - main (below)
############################################################

def evaluate_window(uni, k, p, sc, nx, out):
    ic_rows, dec, top, top_rows, ms_rows, el_rows, ew_rows = [], {}, {}, [], [], [], []
    wname = WINDOWS[k][0]
    active = out[out.n_units >= MIN_NEXT_UNITS]
    elig = p.n_units >= MIN_UNITS
    n_elig = int(elig.sum())
    base_share_active = out.index.isin(p.index[elig]).sum() / max(n_elig, 1)


    # STEP 1: per score — IC, deciles, top-N
    # ======================================
    for s_name in SCORES:
        s = sc.loc[elig, s_name].replace([np.inf, -np.inf], np.nan).dropna()
        if len(s) < 200:
            continue
        a = s.reindex(active.index).dropna()
        ic_rows.append(dict(universe=uni, window=wname, k=k, score=s_name, n_eligible=len(s), n_ic=len(a),
                            ic_roi=spearman(a, active.roi.reindex(a.index)),
                            ic_edge=spearman(a, active.edge.reindex(a.index)),
                            ic_pnl=spearman(a, active.pnl.reindex(a.index))))
        dec_of = pd.Series(pd.qcut(s.rank(method="first"), 10, labels=False).values, index=s.index)
        dec[s_name] = group_sums(nx, dec_of, 10)
        o = active.reindex(dec_of.index).dropna(subset=["usd"]).assign(decile=dec_of)
        g = o.groupby("decile")
        ew_rows.append(pd.DataFrame({
            "universe": uni, "window": wname, "k": k, "score": s_name, "decile": np.arange(1, 11),
            "n_active": g.size().reindex(range(10)).values,
            "mean_edge": g.edge.apply(lambda x: x.clip(-1, 1).mean()).reindex(range(10)).values,
            "median_edge": g.edge.median().reindex(range(10)).values,
            "mean_roi_w": g.roi.apply(lambda x: x.clip(-1, 5).mean()).reindex(range(10)).values,
            "hit_rate": g.pnl.apply(lambda x: (x > 0).mean()).reindex(range(10)).values,
        }))
        for n in TOP_N:
            ids = s.nlargest(n).index
            top[(s_name, n)] = group_sums(nx, pd.Series(0, index=ids), 1)
            o = out.reindex(ids)
            act = o.dropna(subset=["usd"])
            top_rows.append(dict(universe=uni, window=wname, k=k, score=s_name, top_n=n, n_active=len(act),
                                 survival=len(act) / n, pnl=act.pnl.sum(), usd=act.usd.sum(),
                                 roi=act.pnl.sum() / max(act.usd.sum(), 1e-9),
                                 edge=act.e_usd.sum() / max(act.usd.sum(), 1e-9),
                                 carried_roi=(act.pnl - act.g_rt).sum() / max(act.c_cost.sum(), 1e-9),
                                 hit_rate=(act.pnl > 0).mean() if len(act) else np.nan,
                                 median_prior_units=p.n_units.reindex(ids).median(),
                                 median_prior_usd=p.U.reindex(ids).median()))


    # STEP 2: min-sample curves — IC within bins of prior
    # units, no eligibility cut
    # ===================================================
    b = pd.cut(p.n_units, SAMPLE_BINS, labels=SAMPLE_LABELS, right=False)
    for s_name in KEY_SCORES:
        for lab in SAMPLE_LABELS:
            s = sc.loc[b == lab, s_name].replace([np.inf, -np.inf], np.nan).dropna()
            a = s.reindex(active.index).dropna()
            ms_rows.append(dict(universe=uni, window=wname, k=k, score=s_name, prior_units=lab, n_ic=len(a),
                                ic_roi=spearman(a, active.roi.reindex(a.index)),
                                ic_edge=spearman(a, active.edge.reindex(a.index))))


    # STEP 3: eligibility grid for the key scores — IC and
    # top-decile vs rest pooled ROI
    # ====================================================
    for m_units in ELIG_GRID:
        e = p.n_units >= m_units
        for s_name in KEY_SCORES:
            s = sc.loc[e, s_name].replace([np.inf, -np.inf], np.nan).dropna()
            if len(s) < 200:
                continue
            a = s.reindex(active.index).dropna()
            top10 = s[s.rank(pct=True) > 0.9].index
            o = out.reindex(top10).dropna(subset=["usd"])
            el_rows.append(dict(universe=uni, window=wname, k=k, score=s_name, min_units=m_units, n_eligible=len(s),
                                ic_roi=spearman(a, active.roi.reindex(a.index)),
                                ic_edge=spearman(a, active.edge.reindex(a.index)),
                                top_decile_roi=o.pnl.sum() / max(o.usd.sum(), 1e-9),
                                top_decile_edge=o.e_usd.sum() / max(o.usd.sum(), 1e-9)))

    meta = dict(universe=uni, window=wname, k=k, n_prior=len(p), n_eligible=n_elig,
                eligible_active_next=base_share_active, next_wallets=len(out), next_usd=out.usd.sum(),
                next_pnl_all=out.pnl.sum())
    return ic_rows, dec, top, top_rows, ms_rows, el_rows, meta, ew_rows








############################################################
# robustness_rnext
############################################################
#
# The key scores judged on the RESOLUTION-WINDOW outcome
# instead (lifetime PnL of the markets whose last trade
# falls in the window — the classic persistence design,
# which also counts fills made before the score date):
# rank ICs and the top-decile pooled ROI / edge.
#
# Used by:
#   - main (below)
############################################################

def robustness_rnext(uni, k, p, sc):
    out = load_rnext(uni, k)
    active = out[out.n_units >= MIN_NEXT_UNITS]
    elig = p.n_units >= MIN_UNITS
    rows = []
    for s_name in KEY_SCORES:
        s = sc.loc[elig, s_name].replace([np.inf, -np.inf], np.nan).dropna()
        if len(s) < 200:
            continue
        a = s.reindex(active.index).dropna()
        o = out.reindex(s[s.rank(pct=True) > 0.9].index).dropna(subset=["usd"])
        rows.append(dict(universe=uni, window=WINDOWS[k][0], k=k, score=s_name, n_ic=len(a),
                         ic_roi=spearman(a, active.roi.reindex(a.index)),
                         ic_edge=spearman(a, active.edge.reindex(a.index)),
                         top_decile_roi=o.pnl.sum() / max(o.usd.sum(), 1e-9),
                         top_decile_edge=o.e_usd.sum() / max(o.usd.sum(), 1e-9)))
    return rows








############################################################
# add_sums
############################################################
#
# Accumulates block-sum dicts (pooling windows of a period).
#
# Used by:
#   - main (below)
############################################################

def add_sums(acc, key, sums):
    if key not in acc:
        acc[key] = {c: v.copy() for c, v in sums.items()}
    else:
        for c, v in sums.items():
            acc[key][c] += v








############################################################
# main
############################################################
#
# Walks every window of both universes, then bootstraps the
# pooled decile and top-N sums per period and writes the
# summary tables.
#
# Used by:
#   - manual runs (Q3 of FINDINGS.md)
############################################################

def main():
    for uni in ("rest", "updown"):
        ic, top_rows, ms, el, metas, eb, rob, ew = [], [], [], [], [], [], [], []
        dec_acc, top_acc = {}, {}
        t0 = time.time()
        for k in range(1, len(WINDOWS)):
            if not os.path.exists(f"{WF_DIR}/prior_{uni}_{k}.parquet"):
                continue
            p = load_prior(uni, k).set_index("wid")
            if (p.n_units >= MIN_UNITS).sum() < 200:
                continue
            sc, params = compute_scores(p)
            eb += [dict(universe=uni, window=WINDOWS[k][0], **x) for x in params]
            nx = load_next(uni, k)
            out = wallet_outcomes(nx)
            r = evaluate_window(uni, k, p, sc, nx, out)
            rob += robustness_rnext(uni, k, p, sc)
            ic += r[0]
            top_rows += r[3]
            ms += r[4]
            el += r[5]
            metas.append(r[6])
            ew += r[7]
            period = "holdout" if WINDOWS[k][1] >= HOLDOUT_START else "select"
            for s_name, sums in r[1].items():
                add_sums(dec_acc, (s_name, period), sums)
            for key, sums in r[2].items():
                add_sums(top_acc, key + (period,), sums)
            print(f"{uni} {WINDOWS[k][0]}: {len(p):,} prior wallets, {r[6]['n_eligible']:,} eligible, "
                  f"{len(out):,} next [{time.time() - t0:.0f}s]", flush=True)
        if not ic:
            continue


        # STEP 1: per-window tables
        # =========================
        ic = pd.DataFrame(ic)
        save_csv(ic, f"q3_ic_{uni}", show=10)
        save_csv(pd.DataFrame(top_rows), f"q3_topn_windows_{uni}", show=10)
        save_csv(pd.DataFrame(ms), f"q3_minsample_{uni}", show=10)
        save_csv(pd.DataFrame(el), f"q3_eligibility_{uni}", show=10)
        save_csv(pd.concat(ew), f"q3_deciles_ew_{uni}", show=10)
        save_csv(pd.DataFrame(metas), f"q3_windows_{uni}")
        save_csv(pd.DataFrame(eb), f"q3_eb_params_{uni}", show=10)
        save_csv(pd.DataFrame(rob), f"q3_robust_rnext_{uni}", show=10)


        # STEP 2: pooled deciles and top-N per period, with
        # block-bootstrap CIs
        # =================================================
        dec_rows, spreads, top_pool = [], [], []
        for (s_name, period), sums in dec_acc.items():
            res, spread = boot_groups(sums)
            res.insert(0, "decile", np.arange(1, 11))
            res.insert(0, "period", period)
            res.insert(0, "score", s_name)
            dec_rows.append(res)
            spreads.append(dict(score=s_name, period=period, **spread,
                                d10_roi=res.roi.iloc[-1], d10_roi_lo=res.roi_lo.iloc[-1], d10_roi_hi=res.roi_hi.iloc[-1],
                                d10_edge=res.edge.iloc[-1], d10_edge_lo=res.edge_lo.iloc[-1],
                                d10_edge_hi=res.edge_hi.iloc[-1]))
        for (s_name, n, period), sums in top_acc.items():
            res, _ = boot_groups(sums)
            top_pool.append(dict(score=s_name, top_n=n, period=period, **res.iloc[0].to_dict()))
        save_csv(pd.concat(dec_rows), f"q3_deciles_{uni}", show=10)
        save_csv(pd.DataFrame(top_pool).sort_values(["top_n", "period", "roi"]), f"q3_topn_{uni}", show=50)


        # STEP 3: one summary row per score: mean IC per
        # period (± 1.96·sd/√K over windows) + pooled spreads
        # ===================================================
        ic["period"] = np.where(ic.k.map(lambda k: WINDOWS[k][1]) >= HOLDOUT_START, "holdout", "select")
        g = ic.groupby(["score", "period"])
        summ = pd.DataFrame({
            "windows": g.ic_edge.count(), "ic_roi": g.ic_roi.mean(),
            "ic_roi_ci": 1.96 * g.ic_roi.std() / np.sqrt(g.ic_roi.count()),
            "ic_edge": g.ic_edge.mean(), "ic_edge_ci": 1.96 * g.ic_edge.std() / np.sqrt(g.ic_edge.count()),
            "share_windows_ic_pos": g.ic_roi.apply(lambda x: (x.dropna() > 0).mean()),
            "share_windows_icedge_pos": g.ic_edge.apply(lambda x: (x.dropna() > 0).mean()),
        }).reset_index()
        summ = summ.merge(pd.DataFrame(spreads), on=["score", "period"], how="left")
        save_csv(summ.sort_values(["period", "ic_edge"], ascending=[False, False]), f"q3_ic_summary_{uni}", show=50)








if __name__ == "__main__":
    main()
