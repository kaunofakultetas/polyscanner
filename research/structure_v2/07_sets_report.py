############################################################
#  [*] structure_v2/07_sets_report — Q1 tables from the set
#      engine (design data only)
#
#  Reads cache/sets_<era>_<window>/ parts of 06_sets.py for
#  the DESIGN data — v1 (all) and v2 (design: before
#  2026-07-01) — and writes:
#
#    sets_coverage   — sets, legs, active days, and how often
#                      each basket is computable at all (all
#                      current legs fresh: yes; >= 2 fresh
#                      bids: no; any-side sum: any)
#    sets_dev_hist   — time-weighted distribution of the
#                      deviation (yes: 1 - Σask, no: Σbid - 1,
#                      any: Σlast - 1) over computable time
#    sets_episodes   — episodes per criterion: count, sets,
#                      per 1,000 set-days, duration quantiles,
#                      share lasting >= 15 / 30 / 60 s, size,
#                      the share ended by expiry (a leg went
#                      stale first) and the share whose legs
#                      all filled within 2 s ("sweep": one
#                      taker taking the arbitrage)
#    sets_exec       — the delayed basket trade per criterion
#                      × latency, for episodes whose NET edge at
#                      the signal is > 0 (signal = "net") and for
#                      every episode ("all"): acted, complete
#                      share, net return per $ (event = set
#                      clustered 95% CI, plain and $-weighted at
#                      capacity), $ profit and capacity per day,
#                      holding time, and among complete baskets
#                      the share whose deviation was still there
#                      at our fills (persisted: gross > 0;
#                      persisted_net: > the fees paid)
#    sets_exec_by_cat, _by_year, _by_size, _by_margin — the
#                      base rule (gross0 episodes, base latency,
#                      net signal) split by category, year, set
#                      size (and sweep vs spread-out episodes),
#                      minimum signal edge (and the sets whose
#                      every listed leg traded)
#
#  Fees: the engine is fee-free; here every leg pays
#  fees_lib.fee_per_token at its executed price (the measured
#  V2 schedule; the log says if the stand-in was used), and
#  the net edge at the signal is dev - Σ fee(signal prices).
#
#  Returns per $ staked: complete yes basket — (payoff −
#  cost) / cost, payoff 1 if the winner is among the bought
#  legs (0 otherwise); complete no basket — locked by
#  conversion: (k − 1 − cost) / cost (holding ~0), and the
#  hold-to-resolution value Σ(1 − win) for reference;
#  incomplete baskets — the filled legs held to resolution.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/07_sets_report.py
############################################################


import importlib
import os

import numpy as np
import pandas as pd

from fees_lib import fee_per_token, schedule_source
from structure_lib import CACHE, MARKETS_PATH, TEST_START, V2_START, cluster_means, log, open_con, save

gt = importlib.import_module("05_group_tape")
sets = importlib.import_module("06_sets")

RUNS = [("v1", "all"), ("v2", "design"), ("v2", "design_F10")]

# calendar days of each design run (capacity per day): V1
# counts from 2024-01-01 (the sets' activity before is
# negligible), V2 design is 2026-04-28 → 2026-07-01
V1_FROM = 1704067200
DAYS = {"v1": (V2_START - V1_FROM) / 86400, "v2": (TEST_START - V2_START) / 86400}

DUR_Q = [0.5, 0.9, 0.99]

# minimum net edge at the signal (on top of > 0)
MARGINS = [0.0, 0.005, 0.01, 0.02]








############################################################
# read_parts
############################################################
#
# All bucket parts of one kind ("episodes", "execs", "hist",
# "stats") of one run, concatenated (empty frame if none).
#
# Used by:
#   - main (below)
############################################################

def read_parts(era, window, kind):
    d = f"{CACHE}/sets_{era}_{window}"
    files = sorted(f for f in os.listdir(d) if f.startswith(kind + "_")) if os.path.isdir(d) else []
    return pd.concat([pd.read_parquet(f"{d}/{f}") for f in files], ignore_index=True) if files else pd.DataFrame()








############################################################
# set_meta
############################################################
#
# One row per set: category (the legs' most common one,
# ties alphabetical — it sets the fee rate, so it must not
# change between runs), legs, number of winning legs among
# the traded ones (1 = the set resolved inside its traded
# legs), the set's resolution time (latest leg resolution,
# else latest last fill), and whether every listed leg
# traded (catalog sets list untraded legs too; a chain-only
# set knows only its traded legs).
#
# Used by:
#   - main (below)
#   - 13_test.py
############################################################

def set_meta(con):
    return con.execute(f"""
        WITH legs AS (
            SELECT g.gid, g.n_listed, g.n_traded, m.category, m.win1, coalesce(m.resolved_epoch, m.tl_prod) AS t_res
            FROM read_parquet('{gt.GROUPS_PATH}') g JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
            WHERE g.kind = 'set'
        ), cat AS (
            SELECT gid, first(category ORDER BY n DESC, category) AS category
            FROM (SELECT gid, category, count(*) AS n FROM legs WHERE category IS NOT NULL GROUP BY 1, 2) GROUP BY 1
        )
        SELECT l.gid, any_value(c.category) AS category, count(*) AS n_legs, sum(l.win1) AS n_win,
               count(*) FILTER (WHERE l.win1 IS NULL) AS n_unres, max(l.t_res) AS t_res,
               bool_and(l.n_listed = l.n_traded) AS listing_complete
        FROM legs l LEFT JOIN cat c USING (gid) GROUP BY 1
    """).df()








############################################################
# leg_sums
############################################################
#
# Per execution row: the sum of a per-leg price list column
# (`col`: sig, px or pw) and the sum of the fees of buying
# those tokens at those prices in the row's category.
# Returns two Series aligned with x (0 for empty lists).
#
# Used by:
#   - exec_returns (below)
############################################################

def leg_sums(x, col):
    e = pd.DataFrame({"row": np.repeat(np.arange(len(x)), x[col].map(len).to_numpy()),
                      "q": np.concatenate([np.asarray(v, dtype=float) for v in x[col]] + [np.empty(0)])})
    e["category"] = x.category.to_numpy()[e.row.to_numpy()]
    e["fee"] = 0.0
    for c, g in e.groupby("category"):
        e.loc[g.index, "fee"] = fee_per_token(g.q.to_numpy(), c)
    sq = np.bincount(e.row, weights=e.q, minlength=len(x))
    sf = np.bincount(e.row, weights=e.fee, minlength=len(x))
    return pd.Series(sq, index=x.index), pd.Series(sf, index=x.index)








############################################################
# exec_returns
############################################################
#
# Per executed episode: complete flag, cost incl. fees (VWAP
# and worst price), the net edge at the signal, the return
# per $ (conversion-locked for complete no baskets), $
# staked and $ profit at capacity, holding days.
#
# Used by:
#   - main (below)
#   - 13_test.py
############################################################

def exec_returns(x, meta):
    x = x.merge(meta[["gid", "category", "t_res", "n_legs", "listing_complete"]].rename(columns={"n_legs": "set_legs"}),
                on="gid", how="left").reset_index(drop=True)
    x["size"] = pd.cut(x.set_legs, [0, 2, 3, 6, 12, 10_000], labels=["2", "3", "4-6", "7-12", "13+"])
    q, fq = leg_sums(x, "px")
    w, fw = leg_sums(x, "pw")
    _, fs = leg_sums(x, "sig")
    has = x.n_filled > 0
    x["cost"] = np.where(has, q + fq, np.nan)
    x["cost_worst"] = np.where(has, w + fw, np.nan)
    x["fee_exec"] = fq
    x["edge_signal"] = x.dev_signal - fs
    x["complete"] = x.n_filled == x.n_legs
    # the deviation still there at OUR fills (complete baskets):
    # yes 1 - Σ ask', no (k - 1) - Σ (1 - bid')
    x["dev_exec"] = np.where(x.complete, np.where(x.basket == "yes", 1 - q, x.n_filled - 1 - q), np.nan)
    conv = x.complete & (x.basket == "no")
    pay = np.where(conv, x.n_filled - 1, x.payoff)
    x["ret"] = pay / x.cost - 1
    x["ret_worst"] = pay / x.cost_worst - 1
    x["ret_hold"] = x.payoff / x.cost - 1
    x["stake"] = x.cost * x.cap_sets
    x["profit"] = x.stake * x.ret
    x["hold_days"] = np.where(conv, 0.0, (x.t_res - x.t_start).clip(lower=0) / 86400)
    x["year"] = pd.to_datetime(x.t_start, unit="s").dt.year
    x["cluster"] = x.gid
    return x








############################################################
# exec_table
############################################################
#
# The trade table over groups `by`: acted episodes, sets,
# complete share, net return per $ (plain and $-weighted,
# clustered by set), worst-price return, profit and
# capacity per day, median holding days. Only acted
# episodes with at least one filled leg and a known payoff
# enter returns.
#
# Used by:
#   - main (below)
############################################################

def exec_table(x, by, days):
    x = x[(x.n_filled > 0) & np.isfinite(x.ret)]
    if x.empty:
        return pd.DataFrame()
    a = cluster_means(x, by, "ret").rename(columns={"n": "trades", "n_clusters": "sets", "mean": "ret", "lo": "ret_lo", "hi": "ret_hi"})
    w = cluster_means(x, by, "ret", w="stake")[["mean", "lo", "hi"]].rename(columns={"mean": "ret_usd", "lo": "ret_usd_lo", "hi": "ret_usd_hi"})
    wr = cluster_means(x, by, "ret_worst")[["mean"]].rename(columns={"mean": "ret_worst"})
    g = x.groupby(by, observed=True)
    extra = g.agg(complete=("complete", "mean"), profit_usd=("profit", "sum"), stake_usd=("stake", "sum"),
                  hold_days_med=("hold_days", "median"), edge_signal_med=("edge_signal", "median"),
                  fee_med=("fee_exec", "median"), dur_med=("dur", "median"),
                  persisted=("dev_exec", lambda v: (v.dropna() > 0).mean())).reset_index()
    pn = x[x.complete].assign(net=lambda d: d.dev_exec - d.fee_exec > 0).groupby(by, observed=True).net.mean()
    extra["persisted_net"] = extra.set_index(by).index.map(pn)
    out = pd.concat([a.drop(columns=["se"]), w, wr], axis=1).merge(extra, on=by)
    if days:
        out["profit_per_day"] = out.profit_usd / days
        out["stake_per_day"] = out.stake_usd / days
    return out








############################################################
# main
############################################################
#
# The four table families for each design run.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    log(f"fees: {schedule_source()}")
    meta = set_meta(con)
    cov, hist, eps_t, ex_t, ex_cat, ex_year, ex_size, ex_margin = [], [], [], [], [], [], [], []
    for era, window in RUNS:
        st = read_parts(era, window, "stats")
        if st.empty:
            continue
        # the F sensitivity run is labelled e.g. "v2_F10"
        label = era if window in ("all", "design") else f"{era}_{window.split('_')[-1]}"
        st = st.merge(meta, on="gid", suffixes=("", "_m"))
        days = DAYS[era]
        set_days = ((st.t_last - st.t_first) / 86400).clip(lower=1 / 24).sum()


        # STEP 1: coverage and deviation histograms
        # =========================================
        c = st.groupby("category").agg(sets=("gid", "size"), legs=("n_legs", "sum"), grid=("n_grid", "sum"),
                                       yes_ok=("n_yes_ok", "sum"), no_ok=("n_no_ok", "sum"), any_ok=("n_any_ok", "sum")).reset_index()
        for b in ("yes_ok", "no_ok", "any_ok"):
            c[b + "_share"] = c[b] / c.grid
        cov.append(c.assign(era=label))
        h = read_parts(era, window, "hist").merge(meta[["gid", "category"]], on="gid")
        hh = h.groupby(["basket", "category", "bin"]).sec.sum().reset_index()
        hh = pd.concat([hh, h.groupby(["basket", "bin"]).sec.sum().reset_index().assign(category="ALL")])
        hh["share"] = hh.sec / hh.groupby(["basket", "category"]).sec.transform("sum")
        hh["dev_lo"] = sets.DEV_EDGES[hh.bin]
        hh["dev_hi"] = sets.DEV_EDGES[hh.bin + 1]
        hist.append(hh.assign(era=label))


        # STEP 2: episodes per criterion
        # ==============================
        e = read_parts(era, window, "episodes")
        if not e.empty:
            e["dur"] = e.t_end - e.t_start
            g = e.groupby(["basket", "crit"])
            t = g.agg(episodes=("gid", "size"), sets_with=("gid", "nunique"), dev_max_med=("dev_max", "median"),
                      dev_max_p90=("dev_max", lambda s: s.quantile(0.9)),
                      ge15=("dur", lambda s: (s >= 15).mean()), ge30=("dur", lambda s: (s >= 30).mean()),
                      ge60=("dur", lambda s: (s >= 60).mean()), by_expiry=("by_expiry", "mean"),
                      sweep=("span", lambda s: (s <= 2).mean())).reset_index()
            for q in DUR_Q:
                t[f"dur_p{int(q * 100)}"] = g.dur.quantile(q).to_numpy()
            t["per_1000_set_days"] = t.episodes / set_days * 1000
            t["per_day"] = t.episodes / days
            eps_t.append(t.assign(era=label, sets_total=len(st), set_days=set_days))


        # STEP 3: the delayed basket trade — every criterion ×
        # latency (net signal and all), then the base rule's
        # splits
        # ====================================================
        x = read_parts(era, window, "execs")
        if not x.empty:
            x = exec_returns(x, meta)
            if not e.empty:
                x = x.merge(e[["gid", "basket", "crit", "t_start", "span"]].drop_duplicates(["gid", "basket", "crit", "t_start"]),
                            on=["gid", "basket", "crit", "t_start"], how="left")
                x["sweep"] = np.where(x.span <= 2, "sweep", "spread_out")
            net = x[x.edge_signal > 0]
            ex_t.append(exec_table(net, ["basket", "crit", "lat"], days).assign(era=label, signal="net"))
            ex_t.append(exec_table(x, ["basket", "crit", "lat"], days).assign(era=label, signal="all"))
            ex_t.append(exec_table(net[net.complete], ["basket", "crit", "lat"], days).assign(era=label, signal="net_complete"))
            base = net[(net.lat == "base") & (net.crit == "gross0")]
            ex_cat.append(exec_table(base, ["basket", "category"], days).assign(era=label))
            yt = exec_table(base, ["basket", "year"], None).assign(era=label)
            if not yt.empty:
                epoch = lambda y: (pd.to_datetime(y.astype(str) + "-01-01") - pd.Timestamp("1970-01-01")) // pd.Timedelta("1s")
                y0 = epoch(yt.year)
                y1 = np.minimum(epoch(yt.year + 1), V2_START if era == "v1" else TEST_START)
                yt["profit_per_day"] = yt.profit_usd / ((y1 - np.maximum(y0, V2_START if era == "v2" else 0)) / 86400)
            ex_year.append(yt)
            ex_size.append(exec_table(base, ["basket", "size"], days).assign(era=label))
            if "sweep" in base:
                ex_size.append(exec_table(base, ["basket", "sweep"], days).assign(era=label))
            for m in MARGINS:
                bm = x[(x.lat == "base") & (x.crit == "gross0") & (x.edge_signal > m)]
                ex_margin.append(exec_table(bm, ["basket"], days).assign(era=label, margin=m))
            ex_margin.append(exec_table(base[base.listing_complete.fillna(True)], ["basket"], days).assign(era=label, margin="listing_complete"))
    save(pd.concat(cov), "sets_coverage")
    save(pd.concat(hist), "sets_dev_hist", echo=False)
    if eps_t:
        save(pd.concat(eps_t), "sets_episodes")
    if ex_t:
        save(pd.concat(ex_t), "sets_exec")
        save(pd.concat(ex_cat), "sets_exec_by_cat")
        save(pd.concat(ex_year), "sets_exec_by_year")
        save(pd.concat(ex_size), "sets_exec_by_size")
        save(pd.concat(ex_margin), "sets_exec_by_margin")








if __name__ == "__main__":
    main()
