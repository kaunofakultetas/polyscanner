############################################################
#  [*] 08_category — Q5: does skill in category C predict
#      skill in C better than overall skill does?
#
#  Rest universe only (crypto_updown is one category). For
#  every window, each (wallet, category) pair with ≥ 5 prior
#  units IN the category and ≥ 10 prior units overall is
#  scored three ways, all from markets resolved before the
#  window:
#
#    overall  — the wallet's overall EB edge (wf_lib)
#    catonly  — EB edge estimated inside the category only
#               (population prior per category × turnover
#               stratum)
#    hier     — hierarchical: the category edge shrunk toward
#               the wallet's OWN overall EB edge instead of the
#               population, τ² of the category deviations by
#               DerSimonian–Laird per category
#
#  and judged on the wallet's next-window fills in that same
#  category (≥ 3 next units for the ICs). Horse race: rank
#  IC of each score, and the rank regression next_edge ~
#  rank(catonly) + rank(overall) per window. Writes:
#
#    results/q5_category_ic.csv     — per window × category
#    results/q5_category_summary.csv — mean ICs per category
#                                      and period, D10 pooled
#                                      next edge with CIs
############################################################


import os

import numpy as np
import pandas as pd

from skill_common import save_csv, WINDOWS, HOLDOUT_START
from wf_lib import (WF_DIR, compute_scores, eb_shrink, fit_normal_normal, ratio_variance, load_prior, load_next,
                    group_sums, boot_groups)

CATEGORIES = ["sports", "politics", "crypto_other", "economics", "weather", "culture", "other"]
MIN_CAT_UNITS = 5
MIN_UNITS = 10
MIN_NEXT_UNITS = 3
VARIANTS = ["overall", "catonly", "hier"]








############################################################
# hier_shrink
############################################################
#
# Shrinks each pair's category edge x toward the wallet's
# own overall EB edge m: x̂ = m + τ²/(τ² + v)·(x − m), τ²
# of the deviations x − m by the same marginal ML fit as
# the overall score (wf_lib.fit_normal_normal, deviations
# winsorized 0.5/99.5%, their mean fixed at 0).
#
# Used by:
#   - score_pairs (below)
############################################################

def hier_shrink(x, v, m):
    d = x - m
    ok = np.isfinite(d) & np.isfinite(v)
    out = np.full(len(x), np.nan)
    if ok.sum() < 30:
        return out
    lo, hi = np.quantile(d[ok], [0.005, 0.995])
    vv = np.maximum(v[ok], 1e-8)
    _, tau2 = fit_normal_normal(np.clip(d[ok], lo, hi), vv)
    out[ok] = m[ok] + tau2 / (tau2 + vv) * d[ok]
    return out








############################################################
# score_pairs
############################################################
#
# The three scores for every eligible (wallet, category)
# pair of one window. The category edge's variance is the
# empirical blend floored by the fair-price model variance
# VE / U², as for the overall score.
#
# Used by:
#   - main (below)
############################################################

def score_pairs(pc, overall):
    pc = pc[pc.n_units >= MIN_CAT_UNITS].copy()
    pc = pc[pc.wid.isin(overall.index)]
    pc["overall"] = overall.reindex(pc.wid.values).values
    pc["x"] = pc.E / pc.U
    pc["v"] = np.maximum(ratio_variance(pc.x.values, pc.n_units.values, pc.U.values, pc.EE.values, pc.EU.values,
                                        pc.UU.values, pc.U.values), pc.VE.values / pc.U.values ** 2)
    pc["catonly"] = np.nan
    pc["hier"] = np.nan
    for c in pc.cat.unique():
        m = (pc.cat == c).values
        pc.loc[m, "catonly"] = eb_shrink(pc.x.values[m], pc.v.values[m], pc.U.values[m])[0]
        pc.loc[m, "hier"] = hier_shrink(pc.x.values[m], pc.v.values[m], pc.overall.values[m])
    return pc








############################################################
# main
############################################################
#
# Per window: overall EB edge → pair scores → next-window
# per-(wallet, category) outcomes → ICs, rank regression
# and pooled D10 block sums per (category, variant, period).
#
# Used by:
#   - manual runs (Q5 of FINDINGS.md)
############################################################

def main():
    rows, acc = [], {}
    for k in range(1, len(WINDOWS)):
        if not os.path.exists(f"{WF_DIR}/pcat_rest_{k}.parquet"):
            continue
        p = load_prior("rest", k).set_index("wid")
        p = p[p.n_units >= MIN_UNITS]
        if len(p) < 200:
            continue
        period = "holdout" if WINDOWS[k][1] >= HOLDOUT_START else "select"
        sc, _ = compute_scores(p)
        pairs = score_pairs(pd.read_parquet(f"{WF_DIR}/pcat_rest_{k}.parquet"), sc.eb_edge)


        # STEP 1: next-window outcomes per (wallet, category)
        # ===================================================
        nx = load_next("rest", k)
        g = nx.groupby(["wid", "cat"])
        nc = pd.DataFrame({"n_units": g.cid.nunique(), "usd": g.usd.sum(), "pnl": g.pnl.sum(),
                           "e_usd": g.e_usd.sum()}).reset_index()
        nc["edge_next"] = nc.e_usd / nc.usd
        nc["roi_next"] = nc.pnl / nc.usd
        both = pairs.merge(nc[nc.n_units >= MIN_NEXT_UNITS], on=["wid", "cat"], suffixes=("", "_next"))


        # STEP 2: per category — ICs, rank regression, D10
        # block sums of each variant
        # ================================================
        for c in sorted(pairs.cat.unique()):
            b = both[both.cat == c].replace([np.inf, -np.inf], np.nan).dropna(subset=VARIANTS + ["edge_next", "roi_next"])
            if len(b) < 100:
                continue
            r = {v: b[v].rank(pct=True) for v in VARIANTS}
            y = b.edge_next.rank(pct=True)
            row = dict(window=WINDOWS[k][0], k=k, period=period, category=CATEGORIES[c], n_pairs=len(b),
                       **{f"ic_edge_{v}": np.corrcoef(r[v], y)[0, 1] for v in VARIANTS},
                       **{f"ic_roi_{v}": np.corrcoef(r[v], b.roi_next.rank(pct=True))[0, 1] for v in VARIANTS})
            X = np.column_stack([np.ones(len(b)), r["catonly"] - 0.5, r["overall"] - 0.5])
            beta = np.linalg.lstsq(X, y - 0.5, rcond=None)[0]
            row.update(beta_cat=beta[1], beta_overall=beta[2])
            rows.append(row)

            pc = pairs[pairs.cat == c]
            nxc = nx[nx.cat == c]
            for v in VARIANTS:
                s = pc.set_index("wid")[v].dropna()
                if len(s) < 100:
                    continue
                dec = pd.Series(pd.qcut(s.rank(method="first"), 10, labels=False).values, index=s.index)
                sums = group_sums(nxc, dec, 10)
                key = (CATEGORIES[c], v, period)
                if key not in acc:
                    acc[key] = {c_: x.copy() for c_, x in sums.items()}
                else:
                    for c_, x in sums.items():
                        acc[key][c_] += x
        print(f"{WINDOWS[k][0]}: {len(pairs):,} pairs", flush=True)

    ic = pd.DataFrame(rows)
    save_csv(ic, "q5_category_ic", show=20)


    # STEP 3: summary — mean IC per category × period, and
    # the pooled D10 next-window edge / ROI per variant
    # ====================================================
    cols = [f"ic_edge_{v}" for v in VARIANTS] + [f"ic_roi_{v}" for v in VARIANTS] + ["beta_cat", "beta_overall"]
    summ = ic.groupby(["category", "period"])[cols].mean().reset_index()
    summ["windows"] = ic.groupby(["category", "period"]).size().values
    summ["pairs"] = ic.groupby(["category", "period"]).n_pairs.sum().values
    d10 = []
    for (cat, v, period), sums in acc.items():
        res, spread = boot_groups(sums)
        d10.append(dict(category=cat, period=period, variant=v, d10_edge=res.edge.iloc[-1],
                        d10_edge_lo=res.edge_lo.iloc[-1], d10_edge_hi=res.edge_hi.iloc[-1], d10_roi=res.roi.iloc[-1],
                        d10_roi_lo=res.roi_lo.iloc[-1], d10_roi_hi=res.roi_hi.iloc[-1], d1_edge=res.edge.iloc[0],
                        edge_spread=spread["edge_spread"], edge_spread_lo=spread["edge_spread_lo"],
                        edge_spread_hi=spread["edge_spread_hi"]))
    d10 = pd.DataFrame(d10).pivot_table(index=["category", "period"], columns="variant").reset_index()
    d10.columns = ["_".join(c).strip("_") for c in d10.columns]
    save_csv(summ.merge(d10, on=["category", "period"], how="left"), "q5_category_summary", show=30)








if __name__ == "__main__":
    main()
