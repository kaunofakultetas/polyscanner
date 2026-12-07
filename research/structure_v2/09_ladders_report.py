############################################################
#  [*] structure_v2/09_ladders_report — Q2 tables from the
#      ladder engine (design data only)
#
#  Reads cache/ladders_<era>_<window>/ parts of
#  08_ladders.py for the DESIGN runs — v1 (all) and v2
#  (design: before 2026-07-01) — and writes:
#
#    ladders_coverage  — families, legs, pairs per type and
#                        the share of grid seconds with a
#                        valid fresh pair
#    ladders_dev_hist  — time-weighted distribution of the
#                        best pair's b_s - a_l, and of the
#                        adjacent any-side diagnostic
#    ladders_episodes  — episodes per type × criterion:
#                        count, families, duration quantiles,
#                        share lasting >= 15 / 30 / 60 s, size,
#                        ended-by-expiry and sweep shares (as
#                        in 07_sets_report.py)
#    ladders_exec      — the delayed pair trade per criterion
#                        × latency × type (plus ALL, and PATH =
#                        path_up + path_dn), net signal (edge at
#                        the signal > 0, fees charged here from
#                        the engine's prices) and all: acted,
#                        net return per $ (95% CI clustered by
#                        family), worst-price return, payoff
#                        < 1 share (a broken nesting), holding
#                        days, $ profit and capacity per day
#
#    ladders_exec_by_margin — the base latency by minimum
#                        signal edge, by category, and with a
#                        deliberately wide cluster (category ×
#                        resolution day: one game's or one
#                        day's families together)
#
#  Return per $: (payoff - cost) / cost with payoff =
#  (1 - win_strict) + win_loose (>= 1 if nested), cost = No
#  on the strict leg + Yes on the loose leg + both fees;
#  annualized by the days until the payoff is realized.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/09_ladders_report.py
############################################################


import importlib
import os

import numpy as np
import pandas as pd

from fees_lib import fee_per_token, schedule_source
from structure_lib import CACHE, FAMILIES_PATH, MARKETS_PATH, TEST_START, V2_START, cluster_means, log, open_con, save

gt = importlib.import_module("05_group_tape")
sets = importlib.import_module("06_sets")

RUNS = [("v1", "all"), ("v2", "design"), ("v2", "design_F10")]

# calendar days of each design run (capacity per day), as
# in 07_sets_report.py
V1_FROM = 1704067200
DAYS = {"v1": (V2_START - V1_FROM) / 86400, "v2": (TEST_START - V2_START) / 86400}

# minimum net edge at the signal (on top of > 0)
MARGINS = [0.0, 0.005, 0.01, 0.02]








############################################################
# read_parts
############################################################
#
# All bucket parts of one kind of one ladder run.
#
# Used by:
#   - main (below)
############################################################

def read_parts(era, window, kind):
    d = f"{CACHE}/ladders_{era}_{window}"
    files = sorted(f for f in os.listdir(d) if f.startswith(kind + "_")) if os.path.isdir(d) else []
    return pd.concat([pd.read_parquet(f"{d}/{f}") for f in files], ignore_index=True) if files else pd.DataFrame()








############################################################
# fam_meta
############################################################
#
# One row per family group: type, category (the legs' most
# common one, ties alphabetical — it sets the fee rate, so
# it must not change between runs), legs.
#
# Used by:
#   - main (below)
#   - 13_test.py
############################################################

def fam_meta(con):
    return con.execute(f"""
        WITH legs AS (
            SELECT g.gid, f.ftype, m.category
            FROM read_parquet('{gt.GROUPS_PATH}') g
            JOIN read_parquet('{FAMILIES_PATH}') f USING (mkt)
            JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
            WHERE g.kind = 'fam'
        ), cat AS (
            SELECT gid, first(category ORDER BY n DESC, category) AS category
            FROM (SELECT gid, category, count(*) AS n FROM legs WHERE category IS NOT NULL GROUP BY 1, 2) GROUP BY 1
        )
        SELECT l.gid, min(l.ftype) AS ftype, any_value(c.category) AS category, count(*) AS n_legs
        FROM legs l LEFT JOIN cat c USING (gid) GROUP BY 1
    """).df()








############################################################
# pair_returns
############################################################
#
# Per executed pair: both fees charged at the executed No /
# Yes prices (and at the worst prices), the net edge at the
# signal dev - fee(No @ sig_no) - fee(Yes @ sig_yes), the
# return per $, stake and profit at capacity, the days until
# the payoff is realized.
#
# Used by:
#   - main (below)
#   - 13_test.py
############################################################

def pair_returns(x, meta):
    x = x.merge(meta[["gid", "ftype", "category"]], on="gid").reset_index(drop=True)
    for c in ("sig_no", "sig_yes", "px_no", "px_yes", "pw_no", "pw_yes"):
        x["f_" + c] = 0.0
    for cat, g in x.groupby("category"):
        for c in ("sig_no", "sig_yes", "px_no", "px_yes", "pw_no", "pw_yes"):
            x.loc[g.index, "f_" + c] = fee_per_token(g[c].fillna(0.5).to_numpy(), cat)
    x["cost"] = x.px_no + x.px_yes + x.f_px_no + x.f_px_yes
    x["cost_worst"] = x.pw_no + x.pw_yes + x.f_pw_no + x.f_pw_yes
    x["fee_exec"] = x.f_px_no + x.f_px_yes
    x["edge_signal"] = x.dev_signal - x.f_sig_no - x.f_sig_yes
    x["ret"] = x.payoff / x.cost - 1
    x["ret_worst"] = x.payoff / x.cost_worst - 1
    x["stake"] = x.cost * x.cap_units
    x["profit"] = x.stake * x.ret
    x["hold_days"] = ((x.t_real - x.t_start) / 86400).clip(lower=0)
    x["cluster"] = x.gid
    return x








############################################################
# exec_table
############################################################
#
# The pair-trade table over groups `by` (both legs filled,
# payoff known): trades, families, net return per $ with
# its family-clustered CI ($-weighted too), worst-price
# return, the broken-nesting share (payoff < 1), the share
# that paid 2 (the outcome landed between the two legs),
# median holding days, annualized return of the mean, profit
# and capacity per day.
#
# Used by:
#   - main (below)
############################################################

def exec_table(x, by, days):
    x = x[(x.n_filled == 2) & np.isfinite(x.ret)]
    if x.empty:
        return pd.DataFrame()
    a = cluster_means(x, by, "ret").rename(columns={"n": "trades", "n_clusters": "families", "mean": "ret", "lo": "ret_lo", "hi": "ret_hi"})
    w = cluster_means(x, by, "ret", w="stake")[["mean", "lo", "hi"]].rename(columns={"mean": "ret_usd", "lo": "ret_usd_lo", "hi": "ret_usd_hi"})
    wr = cluster_means(x, by, "ret_worst")[["mean"]].rename(columns={"mean": "ret_worst"})
    extra = x.groupby(by, observed=True).agg(broken=("payoff", lambda s: (s < 1).mean()), middle=("payoff", lambda s: (s >= 2).mean()),
                                             hold_days_med=("hold_days", "median"),
                                             profit_usd=("profit", "sum"), stake_usd=("stake", "sum"),
                                             edge_signal_med=("edge_signal", "median"), fee_med=("fee_exec", "median"),
                                             dur_med=("dur", "median")).reset_index()
    out = pd.concat([a.drop(columns=["se"]), w, wr], axis=1).merge(extra, on=by)
    out["ret_annual_of_mean"] = out.ret * 365 / out.hold_days_med.clip(lower=1)
    if days:
        out["profit_per_day"] = out.profit_usd / days
        out["stake_per_day"] = out.stake_usd / days
    return out








############################################################
# main
############################################################
#
# The four tables for each design run.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    log(f"fees: {schedule_source()}")
    meta = fam_meta(con)
    cov, hist, eps_t, ex_t, ex_m = [], [], [], [], []
    for era, window in RUNS:
        st = read_parts(era, window, "stats")
        if st.empty:
            continue
        # the F sensitivity run is labelled e.g. "v2_F10"
        label = era if window in ("all", "design") else f"{era}_{window.split('_')[-1]}"
        st = st.merge(meta, on="gid", suffixes=("", "_m"))
        days = DAYS[era]


        # STEP 1: coverage and the deviation histograms
        # =============================================
        c = st.groupby("ftype").agg(families=("gid", "size"), legs=("n_legs", "sum"), pairs=("n_pairs", "sum"),
                                    grid=("n_grid", "sum"), ok=("n_ok", "sum")).reset_index()
        c["ok_share"] = c.ok / c.grid
        cov.append(c.assign(era=label))
        h = read_parts(era, window, "hist").merge(meta[["gid", "ftype"]], on="gid")
        hh = h.groupby(["basket", "ftype", "bin"]).sec.sum().reset_index()
        hh["share"] = hh.sec / hh.groupby(["basket", "ftype"]).sec.transform("sum")
        hh["dev_lo"] = sets.DEV_EDGES[hh.bin]
        hh["dev_hi"] = sets.DEV_EDGES[hh.bin + 1]
        hist.append(hh.assign(era=label))


        # STEP 2: episodes
        # ================
        e = read_parts(era, window, "episodes")
        if not e.empty:
            e = e.merge(meta[["gid", "ftype"]], on="gid")
            e["dur"] = e.t_end - e.t_start
            g = e.groupby(["ftype", "crit"])
            t = g.agg(episodes=("gid", "size"), families_with=("gid", "nunique"), dev_max_med=("dev_max", "median"),
                      dev_max_p90=("dev_max", lambda s: s.quantile(0.9)),
                      ge15=("dur", lambda s: (s >= 15).mean()), ge30=("dur", lambda s: (s >= 30).mean()),
                      ge60=("dur", lambda s: (s >= 60).mean()), by_expiry=("by_expiry", "mean"),
                      sweep=("span", lambda s: (s <= 2).mean()),
                      dur_p50=("dur", "median"), dur_p90=("dur", lambda s: s.quantile(0.9))).reset_index()
            t["per_day"] = t.episodes / days
            eps_t.append(t.assign(era=label))


        # STEP 3: the delayed pair trade
        # ==============================
        x = read_parts(era, window, "execs")
        if not x.empty:
            x = pair_returns(x, meta)
            net = x[x.edge_signal > 0]
            ex_t.append(exec_table(net, ["crit", "lat", "ftype"], days).assign(era=label, signal="net"))
            ex_t.append(exec_table(net, ["crit", "lat"], days).assign(era=label, ftype="ALL", signal="net"))
            ex_t.append(exec_table(x, ["crit", "lat"], days).assign(era=label, ftype="ALL", signal="all"))
            # path ladders pooled (up and down): 13_test.py's Q2-path
            paths = net[net.ftype.isin(["path_up", "path_dn"])]
            ex_t.append(exec_table(paths, ["crit", "lat"], days).assign(era=label, ftype="PATH", signal="net"))
            base = x[(x.lat == "base") & (x.crit == "gross0")]
            for m in MARGINS:
                ex_m.append(exec_table(base[base.edge_signal > m], ["ftype"], days).assign(era=label, margin=m))
            bnet = base[base.edge_signal > 0]
            ex_m.append(exec_table(bnet, ["category"], days).assign(era=label, margin="by_category"))
            wide = bnet.assign(cluster=pd.factorize(bnet.category + (bnet.t_real // 86400).astype(str))[0])
            ex_m.append(exec_table(wide, ["ftype"], days).assign(era=label, margin="cluster_resolution_day"))
    save(pd.concat(cov), "ladders_coverage")
    save(pd.concat(hist), "ladders_dev_hist", echo=False)
    if eps_t:
        save(pd.concat(eps_t), "ladders_episodes", max_rows=100)
    if ex_t:
        save(pd.concat(ex_t), "ladders_exec", max_rows=100)
        save(pd.concat(ex_m), "ladders_exec_by_margin", max_rows=100)








if __name__ == "__main__":
    main()
