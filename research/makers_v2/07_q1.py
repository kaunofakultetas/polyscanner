############################################################
#  [*] 07_q1 — Q1: where makers earn, net of adverse
#  selection (design windows)
#
#  From the engine's design cubes (V1 + V2 to DESIGN_END),
#  per era (V1a < 2025-07, V1b → the switch, V2d → 07-01,
#  and the pooled design) and universe (every category, the
#  non-updown pool "main", the up/down sample per window and
#  pooled "updown"):
#
#    es          effective half-spread earned per $ (vs the
#                prevailing two-sided mid), es_c in cents
#                per token
#    rs_<h>      realized spread at +1m / +5m / +1h / +1d per
#                $ (vs the later two-sided mid); as_<h> = rs
#                − es on the same fills = adverse selection
#    lrs_<h>     the traders-study markout (last price)
#    rr, rr_net  held to the resolution per $, gross / net of
#                the maker fee; es_r + as_r its decomposition
#
#  Tables (results/q1_*.csv): overview; by price (q = the
#  price of the token the maker ends up long), time to the
#  resolution, time to the scheduled end, market age, prior-
#  24h liquidity, the maker's side; by fill size, activity
#  gap and the prior minute's move (cube B); sports in play;
#  and the counterparty split (V2 design: taker tier /
#  archetype / informedness decile as of the fill month,
#  06_tiers) — the makers' economics against each kind of
#  taker.
#
#    python3 /research/makers_v2/07_q1.py
############################################################


import pandas as pd

from makers_common import (
    study_connect, log, save, label, out_glob, ratio_ci, TIERS_PATH, Q_LABELS, TTR_LABELS, TTE_LABELS,
    TTE_LABELS_UD, AGE_LABELS, LIQ_LABELS, SIZE_LABELS, GAP_LABELS, MV_LABELS, CUTOVER_EPOCH, DESIGN_END, TEST_END, V1_HALF,
)
from report_lib import register_cubes, moment_table, UNIVERSE_SQL, RATIOS, RATIOS_B

DESIGN = [("v1", "design"), ("v2", "design")]

# calendar days per era (for $ per day)
V1_START = 1669000000  # 2022-11-21, the tape's first day
ERA_DAYS = {"V1a": (V1_HALF - V1_START) / 86400, "V1b": (CUTOVER_EPOCH - V1_HALF) / 86400,
            "V2d": (DESIGN_END - CUTOVER_EPOCH) / 86400, "design": (DESIGN_END - V1_START) / 86400,
            "test": (TEST_END - DESIGN_END) / 86400}

# sweep position labels (cube B, V2 only): the fill's level
# in its taker's sweep, the sweep's number of levels
DEPTH_LABELS = ["n/a", "top level", "2nd level", "3rd+ level"]
LEVEL_LABELS = ["n/a", "1-level sweep", "2 levels", "3+ levels"]

# the ratios printed in the main tables (all are saved)
SHOW = ["es", "rs_m1", "rs_h1", "as_h1", "rs_d1", "lrs_h1", "rr_net"]








############################################################
# table
############################################################
#
# One Q1 table: the cube view grouped by era (and the pooled
# design), by universe (each category and the pools) and by
# the extra `keys`, → cell stats + $ per day → saved as
# results/<name>.csv. `labels` maps a key column to its
# bucket labels; `ratios` limits the ratios (cube B);
# pooled=False skips the pooled design (the test tables).
#
# Used by:
#   - main (below)
############################################################

def table(con, view, keys, name, where="TRUE", labels=None, show=SHOW, ratios=None, pooled=True):
    frames = []
    ratios = ratios or list(RATIOS)
    for era_key in ("era", "'design' AS era") if pooled else ("era",):
        for cat_key in ("cat", f"{UNIVERSE_SQL} AS cat"):
            frames.append(moment_table(con, view, [era_key, cat_key] + keys, ratios, where))
    out = pd.concat(frames, ignore_index=True)
    out = out.sort_values(["era", "cat"] + [k.split(" AS ")[-1] for k in keys]).reset_index(drop=True)
    out["usd_per_day"] = out.usd / out.era.map(ERA_DAYS)
    for col, labs in (labels or {}).items():
        out[col + "_label"] = label(out[col], labs) if not callable(labs) else labs(out)
    save(out, name, echo=False)
    cols = ["era", "cat"] + [k.split(" AS ")[-1] for k in keys] + [c + "_label" for c in (labels or {})] + \
           ["n", "usd", "events"] + show
    print(f"\n== {name}", flush=True)
    with pd.option_context("display.width", 260, "display.max_columns", 40, "display.max_rows", 400):
        print(out[[c for c in cols if c in out]].round(4).to_string(index=False), flush=True)
    return out








############################################################
# tte_labels
############################################################
#
# Scheduled-end labels: up/down rows use the second-scale
# up/down buckets, the rest the hour/day ones.
#
# Used by:
#   - main (below)
############################################################

def tte_labels(out):
    ud = out.cat.astype(str).str.startswith("ud") | (out.cat == "updown")
    return pd.Series(label(out.tte_b, TTE_LABELS).where(~ud, label(out.tte_b, TTE_LABELS_UD)), index=out.index)








############################################################
# counterparty
############################################################
#
# The makers' economics against each kind of taker, V2d
# (the V2 counterparty table joined to the point-in-time
# tiers of 06_tiers on (taker, universe, month)): per tier,
# per archetype and per informedness decile, universe main /
# updown and each category. Per $ of the makers' position;
# pnl_usd = the makers' resolution PnL against that group.
#
# Used by:
#   - main (below)
############################################################

def counterparty(con, window="design", name="q1_counterparty"):
    era = "V2d" if window == "design" else "test"
    con.execute(f"""
        CREATE OR REPLACE TEMP VIEW tk AS
        SELECT t.*, t.cat LIKE 'ud_%' AS updown, '{era}' AS era,
               coalesce(r.tier, 'unscored') AS tier, coalesce(r.archetype, 'new_v2') AS archetype, r.decile
        FROM read_parquet('{out_glob("v2", window, "taker")}') t
        LEFT JOIN read_parquet('{TIERS_PATH}') r ON r.wid = t.cwid AND r.ud = (t.cat LIKE 'ud_%') AND r.month = t.month
    """)
    sums = """sum(usd) AS usd, sum(tusd) AS tusd, sum(e_es) AS e_es, sum(e_usd) AS e_usd,
              sum(m1_rs) AS m1_rs, sum(m1_usd) AS m1_usd, sum(h1_rs) AS h1_rs, sum(h1_usd) AS h1_usd,
              sum(d1_rs) AS d1_rs, sum(d1_usd) AS d1_usd, sum(r_rs) AS r_rs, sum(r_usd) AS r_usd, sum(nt) AS nt"""
    out = []
    for group in ("tier", "archetype", "decile"):
        for cat_key in ("cat", f"CASE WHEN updown THEN 'updown' ELSE 'main' END AS cat"):
            df = con.execute(f"SELECT era, {cat_key}, {group} AS grp, eid, {sums} FROM tk GROUP BY ALL").df()
            df["grouping"] = group
            out.append(df)
    df = pd.concat(out, ignore_index=True)
    df["grp"] = df.grp.astype(str)
    rows = []
    for (grouping, era, cat, grp), g in df.groupby(["grouping", "era", "cat", "grp"]):
        row = {"grouping": grouping, "era": era, "cat": cat, "grp": grp, "usd": g.usd.sum(),
               "taker_usd": g.tusd.sum(), "taker_fills": g.nt.sum(), "events": g.eid.nunique()}
        for r, (num, den) in {"es": ("e_es", "e_usd"), "rs_m1": ("m1_rs", "m1_usd"), "rs_h1": ("h1_rs", "h1_usd"),
                              "rs_d1": ("d1_rs", "d1_usd"), "rr": ("r_rs", "r_usd")}.items():
            R, se, G = ratio_ci(g[num].fillna(0), g[den].fillna(0), g.eid)
            row.update({r: R, f"{r}_lo": R - 1.96 * se, f"{r}_hi": R + 1.96 * se})
        row["pnl_usd"] = g.r_rs.sum()
        rows.append(row)
    res = pd.DataFrame(rows)
    tot = res.groupby(["grouping", "era", "cat"]).usd.transform("sum")
    res["usd_share"] = res.usd / tot
    save(res, name, echo=False)
    with pd.option_context("display.width", 260, "display.max_columns", 40, "display.max_rows", 400):
        show = res[res.cat.isin(["main", "updown", "sports", "politics", "crypto_other", "other"])]
        print(f"\n== {name}", flush=True)
        print(show[["grouping", "era", "cat", "grp", "usd_share", "usd", "events", "es", "rs_m1", "rs_h1", "rs_d1",
                    "rr", "rr_lo", "rr_hi", "pnl_usd"]].round(4).to_string(index=False), flush=True)








############################################################
# test_tables
############################################################
#
# The descriptive Q1 tables of the TEST window (10_test.py,
# after the rules were evaluated): overview, by price, by
# time to resolution, the counterparty split with the
# test-month tiers.
#
# Used by:
#   - 10_test.py
############################################################

def test_tables(con):
    register_cubes(con, "cube_a", [("v2", "test")], "ca")
    table(con, "ca", [], "test_q1_overview", pooled=False,
          show=["es", "es_c", "rs_m1", "as_m1", "rs_h1", "as_h1", "rs_d1", "rr", "rr_net", "rr_net_lo", "rr_net_hi",
                "rr_cov"])
    table(con, "ca", ["qb"], "test_q1_by_price", labels={"qb": Q_LABELS}, pooled=False)
    table(con, "ca", ["ttr_b"], "test_q1_by_ttr", labels={"ttr_b": TTR_LABELS}, pooled=False)
    counterparty(con, "test", "test_q1_counterparty")








############################################################
# main
############################################################
#
# Registers the design cubes and writes every Q1 table.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    register_cubes(con, "cube_a", DESIGN, "ca")
    register_cubes(con, "cube_b", DESIGN, "cb")


    # STEP 1: the overview, per era × universe
    # ========================================
    log("overview")
    table(con, "ca", [], "q1_overview",
          show=["es", "es_c", "rs_m1", "as_m1", "rs_m5", "rs_h1", "as_h1", "rs_d1", "as_d1", "lrs_h1", "rr",
                "rr_net", "rr_net_lo", "rr_net_hi", "es_r", "as_r", "rr_cov", "es_cov", "days_per_usd"])


    # STEP 2: market-state segments (cube A)
    # ======================================
    log("by price / time / age / liquidity / side")
    table(con, "ca", ["qb"], "q1_by_price", labels={"qb": Q_LABELS})
    table(con, "ca", ["ttr_b"], "q1_by_ttr", labels={"ttr_b": TTR_LABELS})
    table(con, "ca", ["tte_b"], "q1_by_tte", labels={"tte_b": tte_labels})
    table(con, "ca", ["age_b"], "q1_by_age", labels={"age_b": AGE_LABELS})
    table(con, "ca", ["liq_b"], "q1_by_liq", labels={"liq_b": LIQ_LABELS})
    table(con, "ca", ["l1"], "q1_by_side")


    # STEP 3: flow segments (cube B)
    # ==============================
    log("by fill size / gap / prior move")
    show_b = ["es", "rs_m1", "as_m1", "rs_h1", "as_h1", "rr_net"]
    for dim, labs, name in (("size", SIZE_LABELS, "q1_by_size"), ("gap", GAP_LABELS, "q1_by_gap"),
                            ("mv", MV_LABELS, "q1_by_move"), ("depth", DEPTH_LABELS, "q1_by_depth"),
                            ("levels", LEVEL_LABELS, "q1_by_levels")):
        table(con, "cb", [f"val AS {dim}_b"], name, where=f"dim = '{dim}'", labels={f"{dim}_b": labs}, show=show_b,
              ratios=RATIOS_B)


    # STEP 4: sports in play — V1 by the catalog start (the
    # sports end_date), V2 by the last 3 h before resolution
    # ======================================================
    log("sports in play")
    con.execute("""
        CREATE OR REPLACE TEMP VIEW sp AS
        SELECT *, CASE WHEN tte_b = 0 THEN 'live (after catalog start)'
                       WHEN tte_b BETWEEN 1 AND 5 THEN 'pre (before catalog start)'
                       WHEN ttr_b BETWEEN 1 AND 4 THEN 'no start: last 3h before resolution'
                       WHEN ttr_b BETWEEN 5 AND 8 THEN 'no start: earlier'
                       ELSE 'other' END AS phase
        FROM ca WHERE cat = 'sports'
    """)
    table(con, "sp", ["phase"], "q1_sports_inplay")


    # STEP 5: who is on the other side
    # ================================
    log("counterparty split")
    counterparty(con)








if __name__ == "__main__":
    main()
