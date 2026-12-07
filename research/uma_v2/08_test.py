############################################################
#  [*] uma_v2/08_test — THE one pre-registered test
#
#  PRE-REGISTRATION, frozen 2026-10-11 19:50 UTC from the
#  design scan (07_design.py: results/design_rules.csv,
#  design_candidates.csv), before any trade or price of the
#  test period was read. (The oracle-event descriptives of
#  04_describe.py — liveness, dispute and flip rates — span
#  both periods; they hold no price or return.) Run ONCE,
#  with FAV_TOUCH_TEST=1.
#
#  Test: proposals 2026-07-01 → 2026-09-30 (block time) of
#  a 0/1 outcome in traded, non-up/down markets, resolved on
#  chain by 2026-10-10 16:00 UTC (the markets_v2 export);
#  a market resolved by the decision time or a dispute
#  before it excludes the trade.
#
#  Design result: 0 of 264 cells (4 delays × 6 caps × 11
#  groups) passed the fixed criteria (CI > 0 under event
#  AND day clusters, positive in May and in June, next-fill
#  and 5-min variants > 0). The rules below are therefore
#  the brief's hypothesis as stated, not a mined winner:
#
#    R1  +45 s after the proposal block, limit buy of the
#        proposed outcome at cap 0.99, pooled
#    R2  the same at cap 0.995
#    R3  the same with no cap (1.0)
#
#  Rule: no DisputePrice before t = T + 45 s; a limit buy of
#  the proposed token at the cap, filled on the token's
#  taker-buy seconds in (t, t+120] whose VWAP is ≤ cap, at
#  their VWAP floored at the token's last trade before t −
#  5c; taker fee θ(category, month) · (1 − q) per $
#  (03_fees_month.py, measured on each month's own fills);
#  held to the chain resolution; payoff by the FINAL outcome
#  (a later dispute's flip and 50-50s included).
#
#  PASS BAR, per rule, all of:
#    1. mean net return per $: 95% CI lower bound > 0,
#       clustered by event (favorites_v2 clusters), SE
#       floored at the fair-price null SE
#    2. ≥ 50 distinct event clusters with a fill
#    3. the next-fill variant's mean > 0
#  Reported with it: the Bonferroni CI over the 3 rules, the
#  category × day CI, every fill / cost variant, lock-up,
#  return per day, capacity.
#
#  DIAGNOSTICS (no pass claim): delays +15 s / +2 min /
#  +10 min at caps 0.99 and 1.0; R3 per requester (std, nr)
#  and per category (sports, other, weather, crypto_other,
#  politics); the full test grid (test_scan.csv, 264 cells,
#  descriptive); the test-period reaction (09_summary) and
#  who-buys (06_who) tables; the losers.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e FAV_TOUCH_TEST=1 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/uma_v2/08_test.py
############################################################


import importlib.util
import os
import sys

import pandas as pd
from scipy.stats import norm

from uma_lib import DESIGN_END, RES_EDGE, STUDY, TEST_END, open_con, save
from fav_stats import cell_means, cell_ratio

RULES = [
    {"name": "R1", "delay": 45, "cap": 0.99, "group": "all"},
    {"name": "R2", "delay": 45, "cap": 0.995, "group": "all"},
    {"name": "R3", "delay": 45, "cap": 1.0, "group": "all"},
]

# diagnostics: reported out of sample, no pass claim
DIAGNOSTICS = (
    [{"name": f"S{d}_{c}", "delay": d, "cap": c, "group": "all"} for d in (15, 120, 600) for c in (0.99, 1.0)]
    + [{"name": f"R3_{g}", "delay": 45, "cap": 1.0, "group": g}
       for g in ("std", "nr", "sports", "other", "weather", "crypto_other", "politics")]
)

TEST_DAYS = (TEST_END - DESIGN_END) / 86400

# the pass bar
MIN_CLUSTERS = 50

# the bought price behind each return (the null-SE floor)
QCOL = {"r": "q", "r0": "q", "r_raw": "q120", "r_nxt": "q_v3", "r300": "q_v2"}








############################################################
# load_script
############################################################
#
# A numbered script of the study as a module (their names
# start with a digit, so no plain import).
#
# Used by:
#   - main (below)
############################################################

def load_script(name):
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), f"{STUDY}/{name}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod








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
    w = f"delay = {rule['delay']} AND cap = {rule['cap']} AND q IS NOT NULL"
    if rule["group"] in ("std", "nr", "old"):
        w += f" AND req = '{rule['group']}'"
    elif rule["group"] != "all":
        w += f" AND category = '{rule['group']}'"
    return w








############################################################
# rule_stats
############################################################
#
# One rule on the test `tr`: triggers, fills, clusters,
# bought price, win / loss / 50-50 rates, fee, the primary
# return with its event-clustered CI (null-SE floor), the
# Bonferroni CI over `k` rules and the day-clustered CI,
# every variant, lock-up, return per day of locked capital,
# capacity per day, the pass flag.
#
# Used by:
#   - main (below)
############################################################

def rule_stats(con, rule, k):
    w = rule_where(rule)
    trig = w.replace(" AND q IS NOT NULL", "")
    out = {**rule, **con.execute(f"""
        SELECT count(*) FILTER (WHERE {trig}) AS n_trig, count(*) FILTER (WHERE {w}) AS n_fill,
               avg(q) FILTER (WHERE {w}) AS q_mean, avg(win) FILTER (WHERE {w}) AS win_rate,
               avg((win = 0)::INT) FILTER (WHERE {w}) AS loss_rate, avg((win = 0.5)::INT) FILTER (WHERE {w}) AS half_rate,
               avg(theta * (1 - q)) FILTER (WHERE {w}) AS fee_mean,
               quantile_cont(lock_h, 0.5) FILTER (WHERE {w}) AS lock_p50_h,
               quantile_cont(lock_h, 0.9) FILTER (WHERE {w}) AS lock_p90_h,
               sum(cap_1h) FILTER (WHERE {w}) / {TEST_DAYS} AS cap_usd_day, median(cap_1h) FILTER (WHERE {w}) AS cap_p50
        FROM tr
    """).df().iloc[0].to_dict()}
    z_bonf = abs(norm.ppf(0.025 / k))
    for col, cl, tag in (("r", "cluster", "r"), ("r", "cluster_day", "r_day"), ("r0", "cluster", "r0"),
                         ("r_raw", "cluster", "r_raw"), ("r_nxt", "cluster", "r_nxt"), ("r300", "cluster", "r300")):
        d = cell_means(con, [], col, w, cluster=cl, null_q=QCOL[col])
        if d.empty:
            continue
        d = d.iloc[0]
        out[tag], out[f"{tag}_lo"], out[f"{tag}_hi"] = d["mean"], d["lo"], d["hi"]
        if tag == "r":
            out["n_clusters"], out["r_se"] = d.n_clusters, d.se
            out["r_lo_bonf"], out["r_hi_bonf"] = d["mean"] - z_bonf * d.se, d["mean"] + z_bonf * d.se
    d = cell_ratio(con, [], "r", "greatest(lock_h, 1.0 / 60) / 24", w)
    if not d.empty:
        out["r_per_day"], out["r_per_day_lo"], out["r_per_day_hi"] = d.ratio.iloc[0], d.lo.iloc[0], d.hi.iloc[0]
    out["pass"] = bool(out.get("r_lo", -1) > 0 and out.get("n_clusters", 0) >= MIN_CLUSTERS and out.get("r_nxt", -1) > 0)
    return out








############################################################
# main
############################################################
#
# The one test run: test-period entries and paths (05),
# who buys (06), the reaction tables (09), then the rules,
# the diagnostics, the full grid and the losers.
#
# Used by:
#   - run by hand (docker run line in the header), ONCE
############################################################

def main():
    if os.environ.get("FAV_TOUCH_TEST") != "1":
        sys.exit("08_test.py touches the test period: run it once, with FAV_TOUCH_TEST=1")


    # STEP 1: the test period's paths, entries, buyers, reaction
    # ==========================================================
    for name in ("05_reaction.py", "06_who.py"):
        mod = load_script(name)
        sys.argv = [name, "test"]
        mod.main()
    con = open_con()
    load_script("09_summary.py").reaction(con, "test")


    # STEP 2: the registered rules, the diagnostics, the full grid
    # ============================================================
    design = load_script("07_design.py")
    design.build_trades(con, "test", RES_EDGE, "'T'")
    save(pd.DataFrame([rule_stats(con, r, len(RULES)) for r in RULES]), "test_rules")
    save(pd.DataFrame([rule_stats(con, r, 1) for r in DIAGNOSTICS]), "test_diagnostics")
    save(design.scan(con, TEST_DAYS), "test_scan", echo=False)
    save(design.losers(con), "test_losers", echo=False)








if __name__ == "__main__":
    main()
