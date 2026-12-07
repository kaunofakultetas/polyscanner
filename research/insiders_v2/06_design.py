############################################################
#  [*] 06_design — the variant scan on design and validation
#
#  Every candidate rule (insiders_common.rule_mask) over a
#  grid of thresholds, scored as a FOLLOW strategy: one $1
#  bet per (market, token) at the rule's first flag, bought
#  at the buy-side maker VWAP of [t + 30 s, t + 630 s), the
#  measured V2 taker fee on top ('design' schedule), held to
#  resolution. Periods:
#
#    design      the V1 tape (2022-11 → 2026-04-28)
#    validation  V2, the switch → 2026-06-30
#
#  The test period (2026-07-01 → 09-30) is never read here.
#
#  Per variant and period: follow_stats (counts, win rate
#  vs entry, net return with event-bootstrap CI at +30 s /
#  +2 min / +10 min, gross, all-side VWAP variant, fee) plus
#  `excess` = mean(net return − price-matched baseline), the
#  baseline being every taker buy ≥ $500 of the period in the
#  same category and entry-price decile (what an
#  uninformed follower of big buys gets at that price).
#
#  Selection, stated before the scan: per family, the
#  variant with the highest WORSE-OF-TWO net return at +30 s
#  — min(design, validation) — among those with ≥ 100 bets
#  and ≥ 50 distinct events in design and ≥ 30 bets and ≥ 20
#  events in validation (design alone while V2 is not
#  built). The V1 tape is long but fee-less and pre-switch;
#  the validation months are short but have the test's
#  contracts and real fees, so a rule must work in both.
#  The winners are conditioned by category and hours to the
#  scheduled end (descriptive). The pre-registered test
#  rules are written into 07_test.py's header from these
#  tables.
#
#    results/design_grid.csv, design_ranking.csv,
#    design_winners.csv, design_decomposition.csv (the
#    signal fill's own edge per token vs the follower's),
#    design_conditioning.csv, design_by_year.csv,
#    design_baseline.csv, design_episodes.csv,
#    variants_scanned.csv
#
#    python3 /research/insiders_v2/06_design.py [cap_v1]
#
#  (`cap_v1` only caches the capacity of every design bet
#  while the V1 tape exists — run it before pruning tape_v1)
############################################################


import os
import sys

import numpy as np
import pandas as pd

from insiders_common import (
    study_connect, log, save, derive, rule_mask, first_bets, follow_frame, follow_stats, load_fees, capacity,
    cluster_bootstrap, add_subcat, CACHE, MARKETS_PATH, DESIGN_END, DELAYS,
)

PROBES = {"v1": f"{CACHE}/probes_v1.parquet", "v2": f"{CACHE}/probes_v2.parquet"}

# capacity of every design bet of every variant (the `cap_v1`
# mode, run while the V1 tape still exists)
CAP_V1_PATH = f"{CACHE}/cap_v1.parquet"

# selection floors for a winner (design / validation)
MIN_BETS = 100
MIN_EVENTS = 50
MIN_BETS_VAL = 30
MIN_EVENTS_VAL = 20

# bootstrap replicates in the scan (the winners get more)
N_BOOT_SCAN = 400
N_BOOT_WIN = 2000

# price ranges of the flagged token: longshots, anything
# short of near-certain, the middle
PRICE_RANGES = [(0, 0.35), (0, 0.9), (0.35, 0.9)]

# hours-to-scheduled-end buckets (conditioning)
H_EDGES = [-1e9, 6, 24, 24 * 7, 1e12]
H_LABELS = ["<6h", "6-24h", "1-7d", ">7d"]

# the union of every family's loosest cut, in SQL over a
# probes file (rule_mask then applies each variant exactly)
LOOSE_SQL = """
    (kind IN ('ep1k', 'ep5k') AND q_own <= 0.2 AND prior <= 2)
    OR (kind = 'taker' AND q_post - q_pre >= 0.03 AND usd >= 0.25 * greatest(coalesce(v24, 0), 1))
    OR (kind = 'taker' AND age = 0 AND usd >= 1000)
    OR (kind = 'taker' AND q_pre <= 0.35 AND (
            (nb_6h >= 3 AND ub_6h >= 2000 AND q_pre - q_6h >= 0.03)
         OR (nb_24h >= 3 AND ub_24h >= 2000 AND q_pre - q_24h >= 0.03)
         OR (own_n_6h >= 3 AND own_u_6h >= 2000 AND q_pre - q_6h >= 0.03)))
    OR (kind = 'taker' AND usd >= 500 AND (res_t >= 1 OR mo_t >= 1 OR lsw_n >= 1))
"""








############################################################
# build_grid
############################################################
#
# The scanned variants as (family, params) pairs — every
# one counts toward the multiple-testing tally.
#
# Used by:
#   - main (below)
############################################################

def build_grid():
    grid = []
    for kind in ("ep1k", "ep5k"):
        for qmax in (0.20, 0.10):
            grid.append(("F1", {"kind": kind, "qmax": qmax}))
    for imp in (0.03, 0.05, 0.10, 0.20):
        for share in (0.25, 1.0):
            for vmax in (2000, 20000, 1e12):
                for qmin, qmax in PRICE_RANGES:
                    grid.append(("F2", {"imp": imp, "share": share, "vmax": vmax, "qmin": qmin, "qmax": qmax}))
    for zmin in (1000, 5000, 20000):
        for qmax in (0.35, 0.9):
            grid.append(("F3", {"zmin": zmin, "qmax": qmax}))
    for h in (6, 24):
        for nmin in (3, 5, 10):
            for umin in (2000, 10000):
                for dmin in (0.03, 0.05):
                    grid.append(("F4", {"h": h, "nmin": nmin, "umin": umin, "dmin": dmin, "qmax": 0.35}))
    for nmin in (3, 5):
        for umin in (2000, 10000):
            grid.append(("F4r", {"nmin": nmin, "umin": umin, "dmin": 0.03, "qmax": 0.35}))
    for score in ("res", "mo"):
        for tmin in (1, 2, 3):
            for zmin in (500, 2000):
                for vmax in (5000, 50000, 1e12):
                    for qmin, qmax in PRICE_RANGES[1:]:
                        grid.append(("F5", {"score": score, "tmin": tmin, "zmin": zmin, "vmax": vmax,
                                            "qmin": qmin, "qmax": qmax, "enter": True}))
    for zmin in (1000, 5000):
        grid.append(("F5w", {"zmin": zmin, "qmax": 0.35}))
    return grid








############################################################
# rule_name
############################################################
#
# A readable, unique name of one variant.
#
# Used by:
#   - main (below)
############################################################

def rule_name(family, p):
    keys = [k for k in p if k not in ("cats", "hmax")]
    parts = [f"{k}={'inf' if p[k] == 1e12 else p[k]}" for k in keys]
    return f"{family}: " + " ".join(parts)








############################################################
# load_period
############################################################
#
# The loose-cut probes of one period, resolved only, with
# the derived rule inputs and the follow economics at the
# 'design' fee schedule.
#
# Used by:
#   - main (below)
############################################################

def load_period(con, period, fees):
    if period == "design":
        src, cut = PROBES["v1"], "TRUE"
    else:
        src, cut = PROBES["v2"], f"epoch < {DESIGN_END}"
    df = con.execute(f"""
        SELECT * FROM read_parquet('{src}')
        WHERE payoff IS NOT NULL AND {cut} AND ({LOOSE_SQL})
    """).df()
    df = derive(df)
    df["fee_period"] = "design"
    return follow_frame(df, fees)








############################################################
# baseline
############################################################
#
# Net return at +30 s of every taker buy ≥ $500 of the
# period, by category × entry-price decile: the price-matched
# benchmark of `excess`.
#
# Used by:
#   - main (below)
############################################################

def baseline(con, period, fees):
    src, cut = (PROBES["v1"], "TRUE") if period == "design" else (PROBES["v2"], f"epoch < {DESIGN_END}")
    d0 = DELAYS[0]
    df = con.execute(f"""
        SELECT mid, s, category, eid, payoff, {", ".join(f"q_ask_{d}, q_all_{d}" for d in DELAYS)}
        FROM read_parquet('{src}')
        WHERE payoff IS NOT NULL AND {cut} AND kind = 'taker' AND usd >= 500
    """).df()
    df["fee_period"] = "design"
    df = follow_frame(df, fees)
    df = df[df[f"ret_{d0}"].notna()]
    df["bin"] = np.clip(np.floor(df[f"q_ask_{d0}"] * 10), 0, 9).astype(int)
    base = df.groupby(["category", "bin"]).agg(base_ret=(f"ret_{d0}", "mean"), base_n=(f"ret_{d0}", "size"),
                                               base_win=("payoff", lambda x: (x == 1).mean()),
                                               base_entry=(f"q_ask_{d0}", "mean")).reset_index()
    return base








############################################################
# score_variant
############################################################
#
# follow_stats of one variant's bets plus the excess over
# the price-matched baseline.
#
# Used by:
#   - main (below)
############################################################

def score_variant(bets, base, n_boot):
    row = follow_stats(bets, n_boot=n_boot)
    d0 = DELAYS[0]
    ok = bets[bets[f"ret_{d0}"].notna()].copy()
    if len(ok):
        ok["bin"] = np.clip(np.floor(ok[f"q_ask_{d0}"] * 10), 0, 9).astype(int)
        ok = ok.merge(base[["category", "bin", "base_ret"]], on=["category", "bin"], how="left")
        row["excess"] = (ok[f"ret_{d0}"] - ok.base_ret).mean()
    return row








############################################################
# episode_table
############################################################
#
# Every longshot episode flag (VWAP so far ≤ 20c at the
# $1k / $5k crossing) of both periods, fresh or not: win
# rate (event-bootstrap CI) vs the VWAP the bettor paid,
# their ratio, and the follow return — the traders study's
# §4 table on this study's follow economics.
#
# Used by:
#   - main (below)
############################################################

def episode_table(con, fees):
    rows = []
    for period, (src, cut) in (("design", (PROBES["v1"], "TRUE")),
                               ("validation", (PROBES["v2"], f"epoch < {DESIGN_END}"))):
        if not os.path.exists(src):
            continue
        df = con.execute(f"""
            SELECT * FROM read_parquet('{src}')
            WHERE payoff IS NOT NULL AND {cut} AND kind IN ('ep1k', 'ep5k') AND q_own <= 0.2
        """).df()
        df = derive(df)
        df["fee_period"] = "design"
        df = follow_frame(df, fees)
        for (kind, fresh), g in df.groupby(["kind", "fresh"]):
            won = (g.payoff == 1).astype(float)
            pt, lo, hi = cluster_bootstrap(won, np.ones(len(g)), g.eid, n_boot=N_BOOT_SCAN)
            rows.append({"period": period, "kind": kind, "fresh": fresh, "episodes": len(g),
                         "events": g.eid.nunique(), "win_rate": pt, "win_lo": lo, "win_hi": hi,
                         "vwap_paid": g.q_own.mean(), "win_over_paid": pt / g.q_own.mean(),
                         "follow_ret_30": g[f"ret_{DELAYS[0]}"].mean()})
    return pd.DataFrame(rows)








############################################################
# cap_v1
############################################################
#
# Capacity of the union of all variants' design bets (it
# depends on the bet, not the rule) → cache/cap_v1.parquet,
# so the 5.5 GB V1 tape can be pruned before the V2 era is
# built.
#
# Used by:
#   - main (below) — `06_design.py cap_v1`
############################################################

def cap_v1(con, grid, fees):
    df = load_period(con, "design", fees)
    keys = ["mid", "s", "epoch", "wid"]
    bets = pd.concat([first_bets(df[rule_mask(df, f, p)])[keys + [f"q_ask_{DELAYS[0]}"]] for f, p in grid])
    bets = bets.drop_duplicates(keys)
    log(f"design bets of all variants: {len(bets):,}")
    capacity(con, bets, "v1")[keys + [f"cap_{DELAYS[0]}", f"cap_ex_self_{DELAYS[0]}"]].to_parquet(CAP_V1_PATH)








############################################################
# design_capacity
############################################################
#
# A design rule's bets with their capacity: from the cap_v1
# cache when it exists, else off the V1 tape.
#
# Used by:
#   - main (below)
############################################################

def design_capacity(con, bets):
    if not os.path.exists(CAP_V1_PATH):
        return capacity(con, bets, "v1")
    cap = pd.read_parquet(CAP_V1_PATH)
    return bets.merge(cap, on=["mid", "s", "epoch", "wid"], how="left")








############################################################
# main
############################################################
#
# Grid × {design, validation} → winners → conditioning and
# yearly stability of the winners.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    fees = load_fees()
    grid = build_grid()
    if sys.argv[1:] == ["cap_v1"]:
        cap_v1(con, grid, fees)
        return
    save(pd.DataFrame([{"family": f, "rule": rule_name(f, p)} for f, p in grid]), "variants_scanned", echo=False)
    log(f"{len(grid)} variants")


    # STEP 1: the two periods and their baselines
    # ===========================================
    data, bases = {}, {}
    for period in ("design", "validation"):
        if not os.path.exists(PROBES["v1" if period == "design" else "v2"]):
            log(f"{period}: no probes yet, skipped")
            continue
        data[period] = load_period(con, period, fees)
        bases[period] = baseline(con, period, fees)
        log(f"{period}: {len(data[period]):,} loose-cut probes")
    save(pd.concat([b.assign(period=p) for p, b in bases.items()]), "design_baseline", echo=False)


    # STEP 2: every variant on both periods
    # =====================================
    rows, bets_of = [], {}
    for family, p in grid:
        name = rule_name(family, p)
        for period, df in data.items():
            bets = first_bets(df[rule_mask(df, family, p)])
            bets_of[(name, period)] = bets
            rows.append({"family": family, "rule": name, "period": period,
                         **score_variant(bets, bases[period], N_BOOT_SCAN)})
    scan = pd.DataFrame(rows)
    save(scan, "design_grid", echo=False)


    # STEP 3: per family the design winner, with validation
    # =====================================================
    d0 = DELAYS[0]
    wide = scan.pivot_table(index=["family", "rule"], columns="period", values=[f"ret_{d0}", "bets", "events"])
    wide.columns = [f"{a}_{b}" for a, b in wide.columns]
    wide = wide.reset_index()
    ok = (wide.bets_design >= MIN_BETS) & (wide.events_design >= MIN_EVENTS)
    if "validation" in data:
        ok &= (wide.bets_validation >= MIN_BETS_VAL) & (wide.events_validation >= MIN_EVENTS_VAL)
        wide["score"] = wide[[f"ret_{d0}_design", f"ret_{d0}_validation"]].min(axis=1)
    else:
        wide["score"] = wide[f"ret_{d0}_design"]
    save(wide.sort_values("score", ascending=False), "design_ranking", echo=False)
    winners = wide[ok].sort_values("score", ascending=False).groupby("family").head(1).rule.tolist()
    rows, decomp = [], []
    for name in winners:
        for period in data:
            bets = bets_of[(name, period)]
            bets = design_capacity(con, bets) if period == "design" else capacity(con, bets, "v2")
            rows.append({"rule": name, "period": period, **score_variant(bets, bases[period], N_BOOT_WIN)})
            f = bets[bets[f"ret_{d0}"].notna()]
            decomp.append({"rule": name, "period": period, "filled": len(f), "own_price": f.q_own.mean(),
                           "entry": f[f"q_ask_{d0}"].mean(), "win_rate": (f.payoff == 1).mean(),
                           "own_edge": (f.payoff - f.q_own).mean(),
                           "follower_gross_edge": (f.payoff - f[f"q_ask_{d0}"]).mean(),
                           "slippage": (f[f"q_ask_{d0}"] - f.q_own).mean(),
                           "fee_per_token": (f[f"fee_{d0}"] * f[f"q_ask_{d0}"]).mean(),
                           "median_h_res": f.h_res.median()})
    save(pd.DataFrame(rows), "design_winners")
    save(pd.DataFrame(decomp), "design_decomposition")


    # STEP 4: the winners by category, time to end and year
    # =====================================================
    rows, years = [], []
    markets = con.execute(f"SELECT mid, question FROM read_parquet('{MARKETS_PATH}')").df()
    for name in winners:
        for period in data:
            bets = add_subcat(bets_of[(name, period)], markets)
            bets["h_b"] = pd.cut(bets.h_end, H_EDGES, labels=H_LABELS).astype(str).replace("nan", "unknown")
            for col in ("category", "subcat", "h_b"):
                for key, g in bets.groupby(col):
                    rows.append({"rule": name, "period": period, "by": col, "value": key,
                                 **score_variant(g, bases[period], N_BOOT_SCAN)})
            if period == "design":
                bets["year"] = pd.to_datetime(bets.epoch, unit="s").dt.year
                for key, g in bets.groupby("year"):
                    years.append({"rule": name, "year": key, **score_variant(g, bases[period], N_BOOT_SCAN)})
    save(pd.DataFrame(rows), "design_conditioning", echo=False)
    save(pd.DataFrame(years), "design_by_year")


    # STEP 5: the traders study's table — longshot episodes,
    # fresh vs not, win rate vs the VWAP paid at the flag
    # ======================================================
    save(episode_table(con, fees), "design_episodes")








if __name__ == "__main__":
    main()
