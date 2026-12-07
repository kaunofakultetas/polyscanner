############################################################
#  [*] 10_report — Markdown renderings of the result tables
#
#  Reads results/*.csv and prints the tables FINDINGS.md
#  quotes, already rounded, so every number in the write-up
#  is transcribed mechanically from a script output. No
#  computation beyond pivoting / averaging the CSVs.
#
#    python3 10_report.py > cache/report.md
############################################################


import os

import numpy as np
import pandas as pd

from skill_common import RESULTS

REC = os.environ.get("SKILL_REC", "tstat_roi_g")








############################################################
# md
############################################################
#
# One DataFrame as a GitHub Markdown table, floats rounded
# to `nd` significant decimals.
#
# Used by:
#   - every section function below
############################################################

def md(df, nd=4):
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_float_dtype(df[c]):
            df[c] = df[c].map(lambda x: "" if pd.isna(x) else f"{x:.{nd}g}" if abs(x) < 1e5 else f"{x:,.0f}")
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "|".join("---" for _ in df.columns) + "|"
    rows = ["| " + " | ".join(map(str, r)) + " |" for r in df.itertuples(index=False)]
    return "\n".join([head, sep] + rows)








############################################################
# read
############################################################
#
# A result CSV, or None when that script has not run.
#
# Used by:
#   - every section function below
############################################################

def read(name):
    path = f"{RESULTS}/{name}.csv"
    return pd.read_csv(path) if os.path.exists(path) else None








############################################################
# section_q1
############################################################
#
# Summary, who-funds-whom tiers and concentration.
#
# Used by:
#   - main (below)
############################################################

def section_q1():
    s = read("q1_summary")
    if s is None:
        return
    print("## Q1 summary\n")
    cols = ["universe", "wallets", "usd_bn", "share_profitable", "share_pnl_zero",
            "share_profitable_vol1k", "pnl_median", "pnl_q10", "pnl_q90", "pnl_q99", "roi_median", "roi_median_vol1k",
            "pooled_roi", "pooled_roi_lo", "pooled_roi_hi", "gross_profit_m", "share_no_buy", "maker_share"]
    print(md(s[[c for c in cols if c in s.columns]]), "\n")
    for uni in ("rest", "updown"):
        for dim in ("volume", "markets", "maker", "cohort"):
            t = read(f"q1_tiers_{dim}_{uni}")
            if t is not None:
                print(f"### tiers {dim} — {uni}\n")
                print(md(t.drop(columns=["universe", "dim"])), "\n")
    c = read("q1_concentration")
    if c is not None:
        print("### concentration\n")
        print(md(c), "\n")
    c = read("q1_category")
    if c is not None:
        print("### categories (rest)\n")
        print(md(c), "\n")








############################################################
# section_q2
############################################################
#
# The FDR table per universe.
#
# Used by:
#   - main (below)
############################################################

def section_q2():
    for uni in ("rest", "updown"):
        t = read(f"q2_luck_{uni}")
        if t is None:
            continue
        print(f"## Q2 luck — {uni}\n")
        cols = ["null", "stratum", "wallets", "real_share_t_gt2", "null_share_t_gt2", "real_share_t_lt_m2",
                "null_share_t_lt_m2", "sd_t_real", "sd_t_null", "mean_t_real", "mean_t_null", "pi0", "pi_plus_0.05",
                "fdr_plus_0.05", "pi_plus_0.2", "pi_plus_0.4", "pi_minus_0.2", "pi_minus_0.4", "median_t"]
        print(md(t[[c for c in cols if c in t.columns]]), "\n")








############################################################
# section_q3
############################################################
#
# The score horse race (per period), the recommended
# score's deciles / top-N / min-sample / eligibility, and
# the resolution-window robustness.
#
# Used by:
#   - main (below)
############################################################

def section_q3():
    for uni in ("rest", "updown"):
        s = read(f"q3_ic_summary_{uni}")
        if s is None:
            continue
        print(f"## Q3 horse race — {uni}\n")
        cols = ["score", "period", "windows", "ic_edge", "ic_edge_ci", "ic_roi", "ic_roi_ci", "share_windows_ic_pos",
                "edge_spread", "edge_spread_lo", "edge_spread_hi", "d10_edge", "d10_edge_lo", "d10_edge_hi",
                "roi_spread", "roi_spread_lo", "roi_spread_hi", "d10_roi", "d10_roi_lo", "d10_roi_hi"]
        for period in ("select", "holdout"):
            x = s[s.period == period].sort_values("ic_edge", ascending=False)
            print(f"### {period}\n")
            print(md(x[[c for c in cols if c in x.columns]]), "\n")
        d = read(f"q3_deciles_{uni}")
        if d is not None:
            print(f"### deciles of {REC}\n")
            print(md(d[d.score == REC].drop(columns=["score"])), "\n")
        ew = read(f"q3_deciles_ew_{uni}")
        if ew is not None:
            print("### equal-weighted deciles (mean over windows of active wallets)\n")
            ew["period"] = np.where(ew.window.str.startswith("2026"), "holdout", "select")
            x = ew[ew.score.isin([REC, "eb_roi", "edge_usd", "pnl", "roi", "winrate"])]
            x = x.groupby(["score", "period", "decile"])[["n_active", "mean_edge", "median_edge", "mean_roi_w",
                                                          "hit_rate"]].mean().reset_index()
            print(md(x[x.decile.isin([1, 5, 9, 10])]), "\n")
        t = read(f"q3_topn_{uni}")
        if t is not None:
            print("### top-N pooled\n")
            keep = t[t.score.isin([REC, "pnl", "roi", "winrate", "edge_usd", "eb_roi", "tstat_roi", "eb_edge_z", "sig_skill"])]
            cols = ["score", "top_n", "period", "usd", "pnl", "pnl_lo", "pnl_hi", "roi", "roi_lo", "roi_hi", "edge",
                    "edge_lo", "edge_hi", "carried_roi", "maker_share"]
            print(md(keep[[c for c in cols if c in keep.columns]].sort_values(["top_n", "period", "score"])), "\n")
        w = read(f"q3_topn_windows_{uni}")
        if w is not None:
            print(f"### top-1000 per window, {REC} vs pnl\n")
            x = w[(w.top_n == 1000) & w.score.isin([REC, "pnl", "sig_skill"])]
            print(md(x[["window", "score", "n_active", "survival", "pnl", "usd", "roi", "edge", "carried_roi",
                        "hit_rate"]]), "\n")
        m = read(f"q3_minsample_{uni}")
        if m is not None:
            print("### min-sample: mean IC (select windows) by prior units\n")
            m["period"] = np.where(m.window.str.startswith("2026"), "holdout", "select")
            x = m[m.period == "select"].groupby(["score", "prior_units"])[["ic_edge", "ic_roi", "n_ic"]].mean()
            print(md(x.reset_index().pivot(index="prior_units", columns="score", values="ic_edge").reset_index()), "\n")
        e = read(f"q3_eligibility_{uni}")
        if e is not None:
            print("### eligibility grid (select windows, mean)\n")
            e["period"] = np.where(e.window.str.startswith("2026"), "holdout", "select")
            x = e[e.period == "select"].groupby(["score", "min_units"])[["ic_edge", "top_decile_edge",
                                                                           "top_decile_roi"]].mean().reset_index()
            print(md(x[x.score.isin([REC, "eb_roi", "edge_usd", "pnl"])]), "\n")
        r = read(f"q3_robust_rnext_{uni}")
        if r is not None:
            print("### resolution-window outcome (mean over windows)\n")
            r["period"] = np.where(r.window.str.startswith("2026"), "holdout", "select")
            print(md(r.groupby(["score", "period"])[["ic_edge", "ic_roi", "top_decile_edge", "top_decile_roi"]]
                     .mean().reset_index()), "\n")








############################################################
# section_q4
############################################################
#
# Style shares at the holdout start, persistence by type,
# carried vs round-trip split of D10.
#
# Used by:
#   - main (below)
############################################################

def section_q4():
    for uni in ("rest", "updown"):
        t = read(f"q4_types_{uni}")
        if t is None:
            continue
        print(f"## Q4 — {uni}\n")
        print(md(t[t.window.isin(["2025Q3", "2026Q1"])]), "\n")
        p = read(f"q4_persistence_{uni}")
        if p is not None:
            x = p.groupby(["type", "score", "period"])[["ic_edge", "ic_roi", "ic_maker_roi", "ic_taker_roi",
                                                         "ic_carried_roi"]].mean().reset_index()
            print(md(x), "\n")
        c = read(f"q4_carried_{uni}")
        if c is not None:
            print(md(c[c.score.isin([REC, "maker_roi", "taker_roi", "eb_taker_roi"])]), "\n")








############################################################
# section_q5_q6
############################################################
#
# Category horse race and the exported top wallets.
#
# Used by:
#   - main (below)
############################################################

def section_q5_q6():
    s = read("q5_category_summary")
    if s is not None:
        print("## Q5 category\n")
        print(md(s), "\n")
    for uni in ("rest", "updown"):
        t = read(f"top_wallets_{uni}")
        if t is not None:
            print(f"## Q6 top wallets — {uni}\n")
            print(md(t.head(15)), "\n")
            print(t["style"].value_counts().to_string(), "\n")
            print(t.category_focus.value_counts().to_string(), "\n")
        p = read(f"q6_score_params_{uni}")
        if p is not None:
            print(md(p), "\n")








if __name__ == "__main__":
    section_q1()
    section_q2()
    section_q3()
    section_q4()
    section_q5_q6()
