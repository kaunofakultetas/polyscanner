############################################################
#  [*] favorites_v2/06_test — THE one pre-registered test
#
#  PRE-REGISTRATION, frozen 2026-10-11 16:48 UTC from the
#  design scan (05_design.py: results/design_candidates.csv,
#  design_updown_candidates.csv), before any trade of the
#  test period was read. Run ONCE, with FAV_TOUCH_TEST=1.
#
#  Test period: triggers in [2026-07-01, 2026-10-01) on the
#  V2 chain tape, markets resolved on chain by 2026-10-10
#  16:00 UTC (the markets_v2 export); triggered markets still
#  unresolved at that edge are counted (test_unresolved.csv).
#
#  Design selection (fixed criteria, 05_design.candidates):
#  pooled design CI > 0 under event AND category × day
#  clusters, r > 0 in V2d and in every V1 half with ≥ 30
#  clusters, next-fill and 5-min variants > 0; CIs with the
#  null-SE floor. 280 non-up/down cells (8 groups × 7 bins ×
#  5 conditions) + 36 up/down cells (6 groups × 3 bins × 2
#  conditions) = 316 cells scanned; 0 non-up/down and 4
#  up/down cells passed. Those 4 are the registered rules:
#
#    U1  up/down 5m,  after the window end, mid in [.97,.99)
#    U2  up/down 5m,  after the window end, mid in [.95,.97)
#    U3  up/down all windows, after the end, mid in [.97,.99)
#    U4  up/down all windows, after the end, mid in [.95,.97)
#
#  (U3/U4 contain U1/U2: four overlapping tests of ONE
#  phenomenon, the post-close certainty discount.)
#
#  Entry: the first second at or after the window end with a
#  fresh (≤ 60 s) two-sided mid of the favorite in the bin;
#  buy the favorite at the taker-buy VWAP of the 15 s after
#  that second, floored at signal − 5c (fav_stats.FLOOR);
#  pay the taker fee measured on the TEST months' own taker
#  fills (03_fees.py rerun, tag _test; sensitivity: the
#  design schedule); hold to the chain resolution.
#
#  PASS BAR, per rule, all of:
#    1. mean net return per $: 95% CI lower bound > 0,
#       clustered by window end (all assets of one window),
#       SE floored at the fair-price null SE
#    2. ≥ 50 distinct clusters with a fill
#    3. the next-fill variant's mean > 0
#  Also reported: Bonferroni CI over the 4 rules, the
#  category × day clustered CI, zero-fee / raw / optimistic /
#  5-min / 2c- and 10c-floor variants, lock-up, return per
#  day of locked capital, capacity.
#
#  DIAGNOSTICS (no pass claim — every non-up/down cell failed
#  in design; reported to show whether the design null holds
#  out of sample):
#    D1 all, E−24h anchor, [.90,.95)   D2 all, E−24h, [.80,.85)
#    D3 all, first passage, [.90,.95)  D4 all, stable30, [.97,.99)
#    D5 all, stable30, [.99,1]         D6 sports, stable30, [.97,.99)
#    D7 all, after sched. end, [.99,1] D8 all, first, [.70,.80)
#    D9 all, first passage, [.99,1]
#  plus the full test-period scan of all 316 cells
#  (test_scan.csv, test_updown_scan.csv: descriptive, 316
#  comparisons) and the test-period anatomy (04c).
#
#  Steps: test fee schedule → test triggers (04, 04b) →
#  anatomy (04c) → rule and diagnostic statistics → scans →
#  losers → unresolved counts.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e FAV_TOUCH_TEST=1 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/06_test.py
############################################################


import importlib.util
import os
import sys

import pandas as pd
from scipy.stats import norm

from fav_lib import CACHE, DESIGN_END, MARKETS_PATH, RES_EDGE, STUDY, TEST_END, open_con, save
from fav_stats import build_fee_model, build_trades, cell_means, cell_ratio, post_paths

RULES = [
    {"name": "U1", "universe": "ud", "grp": "updown_5m", "bin": 6, "cond": "after_end"},
    {"name": "U2", "universe": "ud", "grp": "updown_5m", "bin": 5, "cond": "after_end"},
    {"name": "U3", "universe": "ud", "grp": "all", "bin": 6, "cond": "after_end"},
    {"name": "U4", "universe": "ud", "grp": "all", "bin": 5, "cond": "after_end"},
]

# diagnostics: reported out of sample, no pass claim
DIAGNOSTICS = [
    {"name": "D1", "universe": "main", "grp": "all", "bin": 4, "cond": "at_e24"},
    {"name": "D2", "universe": "main", "grp": "all", "bin": 2, "cond": "at_e24"},
    {"name": "D3", "universe": "main", "grp": "all", "bin": 4, "cond": "first"},
    {"name": "D4", "universe": "main", "grp": "all", "bin": 6, "cond": "stable30"},
    {"name": "D5", "universe": "main", "grp": "all", "bin": 7, "cond": "stable30"},
    {"name": "D6", "universe": "main", "grp": "sports", "bin": 6, "cond": "stable30"},
    {"name": "D7", "universe": "main", "grp": "all", "bin": 7, "cond": "after_end"},
    {"name": "D8", "universe": "main", "grp": "all", "bin": 1, "cond": "first"},
    {"name": "D9", "universe": "main", "grp": "all", "bin": 7, "cond": "first"},
]

TEST_WHERE = f"t.s >= {DESIGN_END} AND t.s < {TEST_END} AND m.res_epoch <= {RES_EDGE}"
TEST_DAYS = (TEST_END - DESIGN_END) / 86400

# the pass bar
MIN_CLUSTERS = 50

# the return columns' bought prices — the null-SE floor
QCOL = {"r": "q", "r0": "q", "r_raw": "q_raw", "r_excl": "q_raw", "r_nxt": "q_v3", "r300": "q_v2",
        "r_f02": "q", "r_f10": "q"}








############################################################
# load_script
############################################################
#
# Another numbered script of the study as a module (their
# file names start with a digit, so no plain import).
#
# Used by:
#   - run_script, main (below)
############################################################

def load_script(name):
    spec = importlib.util.spec_from_file_location(name.replace(".py", "").replace("-", "_"), f"{STUDY}/{name}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod








############################################################
# run_script
############################################################
#
# Runs another numbered script's main() in-process with the
# given argv and environment (they gate the test period on
# FAV_TOUCH_TEST themselves). The environment is set BEFORE
# the import: 03_fees.py reads it at import time.
#
# Used by:
#   - main (below)
############################################################

def run_script(name, argv, env=None):
    for k, v in (env or {}).items():
        os.environ[k] = v
    mod = load_script(name)
    sys.argv = [name] + argv
    mod.main()








############################################################
# rule_where
############################################################
#
# The SQL filter of one rule's filled trades in `tr`.
#
# Used by:
#   - rule_stats (below)
############################################################

def rule_where(rule):
    w = f"bin = {rule['bin']} AND cond = '{rule['cond']}' AND q IS NOT NULL AND NOT post_res"
    if rule["grp"] != "all":
        w += f" AND grp = '{rule['grp']}'"
    return w








############################################################
# rule_stats
############################################################
#
# One rule on the current `tr`: trigger and fill counts,
# clusters, bought price, win / loss / 50-50 rates, the
# primary net return with its event-clustered CI (null-SE
# floor), the Bonferroni CI over `k` rules and the category
# × day CI, every fill / cost variant, exact lock-up p50 /
# p90, return per day of locked capital (clustered CI),
# capacity per calendar day of the test, and the pass flag.
#
# Used by:
#   - main (below)
############################################################

def rule_stats(con, rule, k, cap_col):
    w = rule_where(rule)
    trig_w = w.replace(" AND q IS NOT NULL", "")
    base = con.execute(f"""
        SELECT count(*) FILTER (WHERE {trig_w}) AS n_trig,
               count(*) FILTER (WHERE {w}) AS n_fill,
               avg(q) FILTER (WHERE {w}) AS q_mean, avg(win) FILTER (WHERE {w}) AS win_rate,
               avg((win = 0)::INT) FILTER (WHERE {w}) AS loss_rate, avg((win = 0.5)::INT) FILTER (WHERE {w}) AS half_rate,
               avg(fee_rate) FILTER (WHERE {w}) AS fee_mean,
               quantile_cont(lock_h, 0.5) FILTER (WHERE {w}) AS lock_p50_h,
               quantile_cont(lock_h, 0.9) FILTER (WHERE {w}) AS lock_p90_h,
               sum({cap_col}) FILTER (WHERE {w}) / {TEST_DAYS} AS cap_usd_day,
               median({cap_col}) FILTER (WHERE {w}) AS cap_p50
        FROM tr
    """).df().iloc[0].to_dict()
    out = {**rule, **base}
    z_bonf = abs(norm.ppf(0.025 / k))
    for col, cl, tag in (("r", "cluster", "r"), ("r", "cluster_day", "r_day"), ("r0", "cluster", "r0"),
                         ("r_raw", "cluster", "r_raw"), ("r_excl", "cluster", "r_excl"),
                         ("r_nxt", "cluster", "r_nxt"), ("r300", "cluster", "r300"),
                         ("r_f02", "cluster", "r_f02"), ("r_f10", "cluster", "r_f10")):
        d = cell_means(con, [], col, w, cluster=cl, null_q=QCOL[col])
        if d.empty:
            continue
        d = d.iloc[0]
        out[tag], out[f"{tag}_lo"], out[f"{tag}_hi"] = d["mean"], d["lo"], d["hi"]
        if tag == "r":
            out["n"], out["n_clusters"], out["r_se"] = d.n, d.n_clusters, d.se
            out["r_lo_bonf"], out["r_hi_bonf"] = d["mean"] - z_bonf * d.se, d["mean"] + z_bonf * d.se
    d = cell_ratio(con, [], "r", "greatest(lock_h, 1.0 / 60) / 24", f"{w} AND lock_h IS NOT NULL")
    if not d.empty:
        out["r_per_day"], out["r_per_day_lo"], out["r_per_day_hi"] = d.ratio.iloc[0], d.lo.iloc[0], d.hi.iloc[0]
    out["pass"] = bool(out.get("r_lo", -1) > 0 and out.get("n_clusters", 0) >= MIN_CLUSTERS and out.get("r_nxt", -1) > 0)
    return out








############################################################
# unresolved
############################################################
#
# Test-period triggers per (group, bin, condition) and how
# many of them had no usable chain resolution by RES_EDGE —
# the censoring of the test.
#
# Used by:
#   - main (below)
############################################################

def unresolved(con, trig_glob, ud):
    grp = "'updown_' || coalesce(m.ud_h, 'other')" if ud else "m.category"
    return con.execute(f"""
        SELECT {grp} AS grp, t.bin, t.cond, count(*) n_trig,
               count(*) FILTER (WHERE NOT ((m.win1 IS NOT NULL OR m.payout = '[1, 1]') AND m.res_epoch <= {RES_EDGE}))
                   AS n_unresolved
        FROM read_parquet('{trig_glob}') t JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE t.s >= {DESIGN_END} AND t.s < {TEST_END}
        GROUP BY ALL ORDER BY ALL
    """).df()








############################################################
# main
############################################################
#
# The one test run (see the header for the order of steps).
#
# Used by:
#   - run by hand (docker run line in the header), ONCE
############################################################

def main():
    if os.environ.get("FAV_TOUCH_TEST") != "1":
        sys.exit("06_test.py touches the test period: run it once, with FAV_TOUCH_TEST=1")


    # STEP 1: the test months' own fee schedule, triggers, anatomy
    # ============================================================
    if not os.path.exists(f"{STUDY}/results/fee_schedule_test.csv"):
        run_script("03_fees.py", [], {"FAV_FEE_FROM": str(DESIGN_END), "FAV_FEE_TO": str(TEST_END), "FAV_FEE_TAG": "_test"})
    run_script("04_triggers.py", ["test"])
    run_script("04b_updown.py", ["test"])
    run_script("04c_anatomy.py", ["test"])
    design = load_script("05_design.py")
    # one period only: the scan's pooled row IS the test
    design.DAYS["T"] = design.DAYS["design"] = TEST_DAYS
    con = open_con()


    # STEP 2: the registered up/down rules, test fees then design fees
    # ================================================================
    rows = []
    for tag in ("_test", ""):
        build_fee_model(con, tag)
        build_trades(con, f"{CACHE}/ud_test/*.parquet", TEST_WHERE, ud=True, test_from=DESIGN_END)
        for rule in RULES:
            rows.append({**rule_stats(con, rule, len(RULES), "cap_5m"), "fees": "test" if tag else "design"})
        if tag:
            save(design.scan(con, ["grp", "bin", "cond", "half"], "cap_5m"), "test_updown_scan", echo=False)
            save(unresolved(con, f"{CACHE}/ud_test/*.parquet", True), "test_updown_unresolved", echo=False)
    save(pd.DataFrame(rows), "test_rules")


    # STEP 3: the non-up/down diagnostics, the full scan, the losers
    # ==============================================================
    build_fee_model(con, "_test")
    build_trades(con, f"{CACHE}/trig_test/*.parquet", TEST_WHERE, test_from=DESIGN_END)
    save(pd.DataFrame([rule_stats(con, d, 1, "cap_1h") for d in DIAGNOSTICS]), "test_diagnostics")
    save(design.scan(con, ["grp", "bin", "cond", "half"], "cap_1h"), "test_scan", echo=False)
    save(design.decomposition(con, ["grp", "bin", "cond", "half"]).query("half == 'design'"), "test_decomposition", echo=False)
    save(unresolved(con, f"{CACHE}/trig_test/*.parquet", False), "test_unresolved", echo=False)
    lo = con.execute(f"""
        SELECT t.mkt, t.grp, t.bin, t.cond, t.token, t.s, t.q_sig, t.q, t.win, t.res_epoch, t.lock_h, t.sched_end,
               m.question, m.payout, m.neg_risk
        FROM tr t JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE t.bin >= 5 AND t.q IS NOT NULL AND NOT t.post_res AND t.win < 1
    """).df()
    if len(lo):
        paths = post_paths(con, lo.sort_values("s").drop_duplicates(["mkt", "token"]), RES_EDGE)
        lo = lo.merge(paths, on=["mkt", "s", "token"], how="left")
    save(lo, "test_losers", echo=False)








if __name__ == "__main__":
    main()
