############################################################
#  [*] makers_v2/10_test — the ONE out-of-sample test
#
#  PRE-REGISTRATION — frozen 2026-10-11 23:52 UTC, before
#  any test-window number was computed by this study (the
#  engine had only run its design windows: V1 and V2 fills
#  before 2026-07-01, resolutions before 2026-07-01; no
#  out_v2_test folder existed). This header and REGISTERED
#  below are the record.
#
#  Test window: V2 maker fills 2026-07-01 00:00 → 2026-10-01
#  00:00 UTC in markets resolved on chain by the 2026-10-10
#  16:00 UTC export; references and horizons exactly as in
#  design (05_engine: two-sided mid from fills ≤ 30 min old,
#  60 s for up/down; the payoff once resolved), maker fees
#  as paid.
#
#  Rules — the K = 8 picked by 09_q3_design.py's bar (scan
#  of 8,528 design cells, 210 candidates). Unit: net
#  resolution return per $ of the maker's position, design
#  pooled V1 + V2d [95% CI by event] (events); V1a | V1b |
#  V2d point estimates (V2d ± 1.96 SE, events); V2d maker
#  position $ per day (up/down × 8 for the sample). "q" =
#  the price of the token the maker ends up long; a band is
#  both sides of a market whose favorite trades in it.
#    R1  sports, q .05–.10 (bids on the 5–10c side / asks on
#        the 90–95c side), market < 1 h old (age_b 0)
#        +411.9% [376.3, 447.5] (24,534) | +347% | +479% |
#        +33% ± 51% (2,979) | $1.6k/day
#    R2  all non-updown ("main"), q .05–.10, market < 1 h old
#        +295.7% [263.3, 328.1] (45,817) | +1% | +375% |
#        +62% ± 41% (9,040) | $3.1k/day
#    R3  sports, band .90–.95, market < 1 h old
#        +106.6% [90.4, 122.9] (25,775) | +12% | +160% |
#        +3.9% ± 6.9% (3,302) | $12.8k/day
#    R4  main, q < .05, market < 1 h old
#        +227.8% [182.5, 273.1] (67,377) | +128% | +290% |
#        +36% ± 86% (15,535) | $2.7k/day
#    R5  up/down 5m, band .90–.95, prior-24h maker volume
#        $10k–100k (liq_b 2)
#        +1.33% [0.83, 1.83] (5,225) | — | +1.49% |
#        +1.03% ± 0.67% (2,237) | $784k/day
#    R6  up/down 5m, band .80–.90, 2–5 min before the window
#        close (tte_b 4)
#        +1.41% [0.88, 1.95] (16,014) | — | +1.51% |
#        +1.26% ± 0.76% (8,166) | $820k/day
#    R7  weather, band .90–.95, the mid moved ≥ 2c against
#        the maker's new position in the prior minute (cube
#        B, mv_b 0)
#        +12.65% [7.80, 17.50] (5,872) | +13.1% | +14.2% |
#        +9.7% ± 7.0% (2,939) | $3.1k/day
#    R8  up/down, all windows, band .80–.90, 2–5 min before
#        the close
#        +1.27% [0.77, 1.77] (22,473) | — | +1.29% |
#        +1.22% ± 0.72% (9,347) | $904k/day
#  R1–R4 are one phenomenon (resting quotes on the longshot
#  side of brand-new markets, mostly V1 2025-Q4 – 2026-Q1;
#  in V2d alone only R2 clears the bar) and R5, R6, R8 are
#  another (up/down 5m favorites near the close); the K = 8
#  are far from independent.
#
#  Pass bar (per rule, stated in advance): the net
#  resolution return per $ of maker position has a 95% CI
#  clustered by event whose LOWER bound is > 0 — both the
#  Poisson cluster bootstrap and the linearized SE floored
#  by the fair-price null variance — on ≥ 50 distinct
#  events, AND the +1h realized spread per $ is > 0. A rule
#  "survives multiple testing" if it also passes at the
#  Bonferroni level (1 − 0.05/K two-sided).
#
#  Q2 hypotheses (stated in advance; each for the main and
#  the up/down universe, ≥ 50 events):
#    H1  V2-design makers in the top quintile of net
#        resolution return per $ (≥ $10k resolved maker $,
#        ≥ 20 events) earn a net resolution return per $ > 0
#        in the test (CI lower bound > 0) and more than the
#        bottom quintile
#    H2  the same with the +1h realized spread as the basis
#        and the outcome
#
#  Everything else (by month, by category, fee schedule,
#  counterparty, the full scan on the test window) is
#  reported but cannot rescue a rule.
#
#  The script refuses to run without MAKERS_TOUCH_TEST=1.
#
#  Outputs: results/test_rules.csv (one row per rule),
#  test_rules_by_month.csv, test_q2_*.csv, test_q1_*.csv,
#  test_scan.csv, fees_test.csv.
#
#  Run log (appended after the freeze, nothing above
#  changed): one run, 2026-10-12 00:00–00:54 UTC, no crash
#  (engine 116.5M test maker fills; 5 of 8 rules pass, all
#  5 also at the Bonferroni level: R1–R5; H1/H2 pass for
#  up/down, fail for main). Afterwards only comments were
#  edited (two STEP underline widths, this log); the frozen
#  file is cache/logs/10_test_frozen.py, sha256 94494d66…
#  (cache/logs/freeze_sha256.txt). The post-test audit of
#  R1–R4 is 11_young_audit.py (descriptive, after the run).
############################################################


import importlib
import os
import sys

import numpy as np
import pandas as pd

from makers_common import (
    study_connect, log, save, cluster_bootstrap, ratio_ci, Q_LABELS, DESIGN_END, TEST_END, UD_SAMPLE,
)
from report_lib import register_cubes

# the registered rules (see header): cube, universe (a
# category / ud_<window> / the pools 'main' / 'updown'),
# price ('all', 'q<bucket label>' one-sided, 'b<band>'
# two-sided), filter dimension and value
REGISTERED = [
    dict(id="R1", cube="a", universe="sports", price="q.05-.10", dim="age_b", fval="0"),
    dict(id="R2", cube="a", universe="main", price="q.05-.10", dim="age_b", fval="0"),
    dict(id="R3", cube="a", universe="sports", price="b.90-.95", dim="age_b", fval="0"),
    dict(id="R4", cube="a", universe="main", price="q<.05", dim="age_b", fval="0"),
    dict(id="R5", cube="a", universe="ud_5m", price="b.90-.95", dim="liq_b", fval="2"),
    dict(id="R6", cube="a", universe="ud_5m", price="b.80-.90", dim="tte_b", fval="4"),
    dict(id="R7", cube="b", universe="weather", price="b.90-.95", dim="mv_b", fval="0"),
    dict(id="R8", cube="a", universe="updown", price="b.80-.90", dim="tte_b", fval="4"),
]

K = max(len(REGISTERED), 1)
TEST_DAYS = (TEST_END - DESIGN_END) / 86400

# two-sided bands (as in 09_q3_design.BANDS)
BANDS = {"b.50-.65": [4, 5], "b.65-.80": [3, 6], "b.80-.90": [2, 7], "b.90-.95": [1, 8], "b>=.95": [0, 9, 10]}








############################################################
# rule_where
############################################################
#
# The SQL predicate of one rule's cell on a cube view.
#
# Used by:
#   - evaluate (below)
############################################################

def rule_where(rule):
    parts = []
    u = rule["universe"]
    if u == "main":
        parts.append("cat NOT LIKE 'ud_%'")
    elif u == "updown":
        parts.append("cat LIKE 'ud_%'")
    else:
        parts.append(f"cat = '{u}'")
    p = rule["price"]
    if p.startswith("q"):
        parts.append(f"qb = {Q_LABELS.index(p[1:])}")
    elif p.startswith("b"):
        parts.append(f"qb IN ({', '.join(str(q) for q in BANDS[p])})")
    d, v = rule.get("dim", "none"), rule.get("fval", "all")
    if d in ("size_b", "gap_b", "mv_b"):
        parts.append(f"dim = '{d[:-2]}' AND val = {int(v)}")
    elif d != "none":
        parts.append(f"{d} = {int(v)}")
    return " AND ".join(parts)








############################################################
# evaluate
############################################################
#
# One rule on one cube view: per-event sums → the net
# resolution return per $ with the Poisson cluster
# bootstrap (95% and Bonferroni), the linearized SE floored
# by the fair-price null variance, the +1h realized spread,
# the effective half-spread, events, $ per day, days to
# resolution per $; `by_month` adds a row per month.
#
# Used by:
#   - main (below)
############################################################

def evaluate(con, view, rule, days, by_month=False):
    keys = "eid, month" if by_month else "eid"
    df = con.execute(f"""
        SELECT {keys}, sum(usd) AS usd, sum(r_usd) AS r_usd, sum(r_rs) AS r_rs, sum(r_fee) AS r_fee,
               sum(h1_usd) AS h1_usd, sum(h1_rs) AS h1_rs, sum(e_usd) AS e_usd, sum(e_es) AS e_es,
               sum(r_dd) AS r_dd, sum(r_ntok) AS r_ntok, sum(r_tokp) AS r_tokp, sum(r_tok) AS r_tok
        FROM {view} WHERE {rule_where(rule)} GROUP BY ALL
    """).df()
    groups = [("all", df)] + ([(m, g) for m, g in df.groupby("month")] if by_month else [])
    rows = []
    scale = UD_SAMPLE if rule["universe"].startswith("ud") or rule["universe"] == "updown" else 1
    for name, g in groups:
        g = g.groupby("eid", as_index=False).sum(numeric_only=True)
        res = g[g.r_usd > 0]
        num = res.r_rs - res.r_fee
        pt, lo, hi = cluster_bootstrap(num, res.r_usd, res.eid)
        _, blo, bhi = cluster_bootstrap(num, res.r_usd, res.eid, alpha=0.05 / K)
        pbar = (res.r_tokp / res.r_tok.where(res.r_tok > 0)).clip(0, 1).fillna(0.5)
        R, se, G = ratio_ci(num, res.r_usd, res.eid, v0=res.r_ntok ** 2 * pbar * (1 - pbar))
        h1, h1_se, _ = ratio_ci(g.h1_rs.fillna(0), g.h1_usd.fillna(0), g.eid)
        es, _, _ = ratio_ci(g.e_es.fillna(0), g.e_usd.fillna(0), g.eid)
        rows.append({"rule": rule["id"], "month": name, "events": int((res.r_usd > 0).sum()),
                     "usd": g.usd.sum(), "usd_per_day": g.usd.sum() * scale / days,
                     "pnl_net_per_day": num.sum() * scale / days, "rr_net": pt, "boot_lo": lo, "boot_hi": hi,
                     "bonf_lo": blo, "bonf_hi": bhi, "lin_se_floored": se, "lin_lo": R - 1.96 * se,
                     "rs_h1": h1, "rs_h1_lo": h1 - 1.96 * h1_se, "es": es,
                     "days_per_usd": res.r_dd.sum() / res.r_usd.sum() if len(res) else np.nan,
                     "resolved_share": g.r_usd.sum() / g.usd.sum() if g.usd.sum() else np.nan})
    return rows








############################################################
# main
############################################################
#
# The protocol: guard → the engine on the test window →
# fees → the registered rules → the Q2 hypotheses → the
# descriptive test tables.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    if os.environ.get("MAKERS_TOUCH_TEST") != "1":
        raise SystemExit("10_test.py runs once, with MAKERS_TOUCH_TEST=1 (see its header)")
    if not REGISTERED:
        raise SystemExit("no rules registered")
    engine = importlib.import_module("05_engine")
    fees = importlib.import_module("04_fees")
    tiers = importlib.import_module("06_tiers")
    q1 = importlib.import_module("07_q1")
    q2 = importlib.import_module("08_q2")


    # STEP 1: the engine on the test window (once)
    # ============================================
    if not os.environ.get("MAKERS_TEST_REUSE"):
        engine.main("v2", "test")
    con = study_connect()


    # STEP 2: the fees the test months charged
    # ========================================
    log("fees, test months")
    save(fees.fee_table(con, DESIGN_END, TEST_END), "fees_test", echo=False)


    # STEP 3: the registered rules
    # ============================
    register_cubes(con, "cube_a", [("v2", "test")], "ta")
    register_cubes(con, "cube_b", [("v2", "test")], "tb")
    rows = []
    for rule in REGISTERED:
        view = "ta" if rule["cube"] == "a" else "tb"
        rows += evaluate(con, view, rule, TEST_DAYS, by_month=True)
    res = pd.DataFrame(rows)
    allm = res[res.month == "all"].copy()
    allm["pass"] = (allm.boot_lo > 0) & (allm.lin_lo > 0) & (allm.events >= 50) & (allm.rs_h1 > 0)
    allm["pass_bonferroni"] = allm["pass"] & (allm.bonf_lo > 0)
    save(allm, "test_rules")
    save(res[res.month != "all"], "test_rules_by_month")


    # STEP 4: the Q2 hypotheses (P3 = V2 design → P4 = test)
    # ======================================================
    log("Q2 on the test window")
    q2.register(con, [("v2", "design"), ("v2", "test")])
    wt = q2.wallet_totals(con)
    per, corr = q2.persistence(con, wt, [("P3", "P4")])
    save(per, "test_q2_persistence")
    save(corr, "test_q2_persistence_corr")
    hyp = []
    for name, basis, metric in (("H1", "rr", "rr_net"), ("H2", "h1", "rs_h1")):
        for uni in ("main", "updown"):
            p = per[(per.uni == uni) & (per.basis == basis)].set_index("quintile")
            if not {1, 5} <= set(p.index):
                continue
            top, bot = p.loc[5], p.loc[1]
            hyp.append({"hypothesis": name, "uni": uni, "top": top[metric], "top_lo": top[f"{metric}_lo"],
                        "top_hi": top[f"{metric}_hi"], "bottom": bot[metric], "top_events": top[f"{metric}_ev"],
                        "pass": bool(top[f"{metric}_lo"] > 0 and top[metric] > bot[metric]
                                     and top[f"{metric}_ev"] >= 50)})
    save(pd.DataFrame(hyp), "test_q2_hypotheses")
    save(q2.top_vs_rest(con, wt, [("P3", "P4")]), "test_q2_top_vs_rest")
    save(q2.concentration(wt[wt.period == "P4"]), "test_q2_concentration")


    # STEP 5: descriptive test tables — the overview, the
    # counterparty split with test-month tiers
    # ===================================================
    log("descriptive test tables")
    tiers.build_tiers(con, with_test=True)
    q1.test_tables(con)


    # STEP 6: the whole design scan replayed on the test
    # window (descriptive: how many cells clear the bar
    # when nothing was selected)
    # ==================================================
    q3 = importlib.import_module("09_q3_design")
    register_cubes(con, "cube_a", [("v2", "test")], "ca")
    register_cubes(con, "cube_b", [("v2", "test")], "cb")
    q3.materialize(con)
    scan = pd.concat([q3.scan(con, dim) for dim in q3.FILTERS_A + q3.FILTERS_B], ignore_index=True)
    scan["clears_bar"] = (scan.rr_net_lo > 0) & (scan.rr_net_ev >= 50) & (scan.rs_h1 > 0)
    save(scan, "test_scan", echo=False)
    log(f"test scan: {len(scan):,} cells, {int(scan.clears_bar.sum())} clear the bar")








if __name__ == "__main__":
    main()
