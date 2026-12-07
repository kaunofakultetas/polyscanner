############################################################
#  [*] favorites_v2/07_summary — the tables of the findings
#
#  Reads only results/*.csv (written by 03-06) and prints /
#  saves the compact tables the FINDINGS text quotes, so
#  every reported number traces back to a script:
#
#    summary_fees      — taker BUY fee per $ by group and
#                        price band (design months) + makers
#    summary_q1 / q2   — the design scan's headline cells:
#                        pooled design and V2d, per group,
#                        bins 1-4 (favorites) / 5-7 (near
#                        certainty), every condition
#    summary_updown    — the up/down universe, same layout
#    summary_losers    — why near-certain favorites lost:
#                        reversal seen by the market (last
#                        mid before resolution < 0.5), late
#                        surprise (≥ 0.9), in between, 50/50
#    summary_anatomy   — the certainty discount by time to
#                        resolution (V2d), non-up/down and
#                        up/down 5m / 15m
#    summary_test      — the pre-registered test, when run
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/07_summary.py
############################################################


import os

import numpy as np
import pandas as pd

from fav_lib import RESULTS, save

BANDS = [(0.0, 0.10), (0.10, 0.50), (0.50, 0.70), (0.70, 0.80), (0.80, 0.90), (0.90, 0.95),
         (0.95, 0.97), (0.97, 0.99), (0.99, 1.0)]

SCAN_COLS = ["grp", "cond", "bin", "half", "n_fill", "r_clusters", "q_mean", "win_rate", "loss_rate", "fee_mean",
             "r", "r_lo", "r_hi", "r_day_lo", "r0", "r_excl", "r_raw", "r_nxt", "r300", "lock_p50_h", "lock_p90_h",
             "r_per_day", "r_per_day_lo", "r_per_day_hi", "cap_usd_day"]








############################################################
# read
############################################################
#
# results/<name>.csv as a DataFrame, or None when that
# script has not run yet.
#
# Used by:
#   - main (below)
############################################################

def read(name):
    path = f"{RESULTS}/{name}.csv"
    return pd.read_csv(path) if os.path.exists(path) else None








############################################################
# fee_bands
############################################################
#
# The 1c fee schedule folded into price bands: Σ fee / Σ
# notional of taker BUYs per group and band, the share of
# fills charged, and the fill count.
#
# Used by:
#   - main (below)
############################################################

def fee_bands(sched):
    s = sched[sched.direction == "BUY"].copy()
    p = s.pbin / 100
    s["band"] = np.select([(p >= lo) & (p < hi) for lo, hi in BANDS], [f"{lo:.2f}-{hi:.2f}" for lo, hi in BANDS], "")
    s["n_charged"] = s.share_charged * s.n
    g = s.groupby(["grp", "band"]).agg(n=("n", "sum"), usd=("usd", "sum"), fee=("fee", "sum"), n_charged=("n_charged", "sum"))
    g["rate"] = g.fee / g.usd
    g["share_charged"] = g.n_charged / g.n
    return g.reset_index()[["grp", "band", "n", "usd", "rate", "share_charged"]]








############################################################
# loser_kinds
############################################################
#
# design_losers → per (group, bin): losers, and the share
# that the market saw coming (its last mid before the chain
# resolution < 0.5), that stayed priced as favorites to the
# end (≥ 0.9 — a late upset or a resolution surprise), the
# in-between, and 50/50 payouts; plus the median lock-up.
#
# Used by:
#   - main (below)
############################################################

def loser_kinds(lo):
    lo = lo.drop_duplicates(["mkt", "token"]).copy()
    kind = np.select([lo.win == 0.5, lo.last_after < 0.5, lo.last_after >= 0.9], ["half", "reversal", "surprise"], "between")
    lo["kind"] = np.where(lo.last_after.isna() & (lo.win == 0), "no_fill_after", kind)
    t = lo.groupby(["grp", "bin", "kind"]).size().unstack(fill_value=0)
    t["n_losers"] = t.sum(axis=1)
    t["lock_p50_h"] = lo.groupby(["grp", "bin"]).lock_h.median()
    return t.reset_index()








############################################################
# main
############################################################
#
# Every summary whose inputs exist.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    sched, roles = read("fee_schedule"), read("fee_roles")
    if sched is not None:
        save(fee_bands(sched), "summary_fees")
    if roles is not None:
        save(roles, "summary_fee_roles")
    scan = read("design_scan")
    if scan is not None:
        top = scan[scan.half.isin(["design", "V2d"])]
        save(top[top.bin <= 4][SCAN_COLS].sort_values(["grp", "cond", "bin", "half"]), "summary_q1")
        save(top[top.bin >= 5][SCAN_COLS].sort_values(["grp", "cond", "bin", "half"]), "summary_q2")
    ud = read("design_updown")
    if ud is not None:
        save(ud[ud.half.isin(["design", "V2d", "V1b"])][SCAN_COLS].sort_values(["grp", "cond", "bin", "half"]), "summary_updown")
    lo = read("design_losers")
    if lo is not None and len(lo):
        save(loser_kinds(lo), "summary_losers")
    an = read("anatomy_design")
    if an is not None:
        keep = an.grp.isin(["non_updown", "sports", "weather", "crypto_other", "other", "updown_5m", "updown_15m"])
        save(an[keep & (an.period == "V2d") & (an.qbin != "0.90-0.95")], "summary_anatomy")
    for name in ("test_rules", "test_diagnostics"):
        d = read(name)
        if d is not None:
            save(d, f"summary_{name}")








if __name__ == "__main__":
    main()
