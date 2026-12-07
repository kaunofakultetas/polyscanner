############################################################
#  [*] 09_test_breakdown — where the test bets won and lost
#
#  DESCRIPTIVE ONLY. Reads the bets of the one-shot test
#  (results/test_bets.csv, written by 07_test.py) and splits
#  them — no new rule, no new selection, nothing here can
#  rescue a rule that failed its pre-registered bar (with
#  ~20 cells per rule, a few will look good by chance):
#
#    test_breakdown.csv — per rule × category / esports /
#        hours to the SCHEDULED end / hours to the actual
#        resolution (ex post): bets, events, win rate vs
#        entry, net return at +30 s with its event CI
#    test_decomposition.csv — per rule, per token: the
#        signal fill's own edge (payoff − its own price),
#        the follower's gross edge (payoff − entry), the
#        slippage between them, the fee, and the median
#        hours from signal to resolution
#
#    python3 /research/insiders_v2/09_test_breakdown.py
############################################################


import numpy as np
import pandas as pd

from insiders_common import study_connect, save, cluster_bootstrap, add_subcat, MARKETS_PATH, RESULTS

H_EDGES = [-1e9, 6, 24, 24 * 7, 1e12]
H_LABELS = ["<6h", "6-24h", "1-7d", ">7d"]








############################################################
# cell
############################################################
#
# One breakdown row: counts, win rate vs entry and the net
# return at +30 s with its event-clustered CI.
#
# Used by:
#   - main (below)
############################################################

def cell(g):
    f = g[g.ret_30.notna()]
    row = {"bets": len(g), "filled": len(f), "events": int(f.eid.nunique())}
    if len(f) >= 2:
        pt, lo, hi = cluster_bootstrap(f.ret_30, np.ones(len(f)), f.eid, n_boot=1000)
        row.update({"win_rate": (f.payoff == 1).mean(), "mean_entry": f.q_ask_30.mean(), "ret_30": pt, "lo_30": lo,
                    "hi_30": hi})
    return row








############################################################
# main
############################################################
#
# Test bets + market facts → the breakdown and the per-token
# decomposition.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    bets = pd.read_csv(f"{RESULTS}/test_bets.csv")
    markets = con.execute(f"SELECT mid, eid, question FROM read_parquet('{MARKETS_PATH}')").df()
    bets = add_subcat(bets.merge(markets[["mid", "eid"]], on="mid", how="left"), markets)
    bets["h_end_b"] = pd.cut(bets.h_end, H_EDGES, labels=H_LABELS).astype(str).replace("nan", "unknown")
    bets["h_res_b"] = pd.cut(bets.h_res, H_EDGES, labels=H_LABELS).astype(str).replace("nan", "unknown")


    # STEP 1: per rule × descriptor
    # =============================
    rows = []
    for rule, r in bets.groupby("rule"):
        for col in ("category", "subcat", "h_end_b", "h_res_b"):
            for key, g in r.groupby(col):
                rows.append({"rule": rule, "by": col, "value": key, **cell(g)})
    save(pd.DataFrame(rows), "test_breakdown", echo=False)


    # STEP 2: the signal's own edge vs what was left to follow
    # ========================================================
    f = bets[bets.ret_30.notna()]
    dec = f.groupby("rule").apply(lambda g: pd.Series({
        "filled": len(g), "own_price": g.q_own.mean(), "entry": g.q_ask_30.mean(), "win_rate": (g.payoff == 1).mean(),
        "own_edge": (g.payoff - g.q_own).mean(), "follower_gross_edge": (g.payoff - g.q_ask_30).mean(),
        "slippage": (g.q_ask_30 - g.q_own).mean(), "fee_per_token": (g.fee_30 * g.q_ask_30).mean(),
        "median_h_res": g.h_res.median()}), include_groups=False).reset_index()
    save(dec, "test_decomposition")








if __name__ == "__main__":
    main()
