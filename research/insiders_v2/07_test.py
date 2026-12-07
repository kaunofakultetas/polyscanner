############################################################
#  [*] 07_test — the ONE pre-registered test run
#
#  PRE-REGISTRATION — frozen 2026-10-11 18:13 UTC from
#  06_design.py's results/design_winners.csv, BEFORE this
#  script's one run on the test window (an INS_DRYRUN run
#  on the validation window had checked the code). Nothing
#  below may change after it has.
#
#  Test sample: V2 signal fills 2026-07-01 00:00 ≤ t <
#  2026-10-01 00:00 UTC in non-updown markets resolved by
#  the export (2026-10-10 16:00 UTC); payoff 1 / 0, 0.5 for
#  a 50-50 resolution.
#
#  Follow trade (identical to design / validation): one $1
#  bet per (market, token) at the rule's FIRST flag in the
#  test window; entry = VWAP of the buy-side maker fills of
#  the flagged token in [t + 30 s, t + 630 s) (none → no bet,
#  counted in the fill rate); cost = the taker fee per $ of
#  notional measured on chain for the category × price
#  decile in the bet's own month; held to resolution.
#
#  Rules (K = 7) — per family the variant with the highest
#  worse-of-two (design, validation) net return at +30 s,
#  F1 being the traders study's flag unchanged:
#
#    R1 F1  fresh wallet (≤ 7 days, ≤ 2 prior markets) whose
#           entry episode crosses $1k at VWAP ≤ 20c
#           (design −32.1% [−44.7, −19.1]; validation
#           +35.2% [−9.7, +85.5])
#    R2 F5  wallet with a +1h-markout t ≥ 2 as of t (≥ 5
#           observations, ≥ 20 fills) enters a market (first
#           fill there ≤ 1h old) with a taker buy ≥ $2k at ≤
#           90c, prior-24h maker USD ≤ $50k
#           (−0.2% [−2.7, +2.2]; +0.6% [−2.3, +3.8])
#    R3 F3  a wallet's first-ever fill is a taker buy ≥ $20k
#           at ≤ 90c (−0.4% [−10.7, +11.1]; +3.4% [−16.7,
#           +21.7])
#    R4 F2  a taker buy sweeps ≥ 3c, is ≥ 100% of the prior
#           24h maker USD, which is ≤ $2k, ending at 35–90c
#           (−4.7% [−6.0, −3.5]; −3.7% [−6.4, −0.7])
#    R5 F4r one wallet's ≥ 3 taker buys of a ≤ 35c token
#           total ≥ $10k within 6h, price up ≥ 3c over 6h
#           (−6.7% [−16.5, +3.2]; −0.5% [−18.0, +17.6])
#    R6 F5w a wallet with a won longshot (≥ $1k at ≤ 20c)
#           public before t buys ≥ $5k at ≤ 35c
#           (−7.3% [−13.2, −1.3]; −4.9% [−14.2, +5.0])
#    R7 F4  ≥ 5 distinct wallets bought a ≤ 35c token for ≥
#           $2k over 24h, price up ≥ 3c over 24h
#           (−9.5% [−12.5, −6.4]; −8.5% [−15.7, −1.2])
#
#  Bar: a rule PASSES iff the event-clustered Poisson-
#  bootstrap 95% CI of its mean net return per $ at +30 s
#  has lower bound > 0 AND ≥ 30 distinct events have a
#  filled bet. It SURVIVES MULTIPLE TESTING iff it passes
#  and its (1 − 0.05 / K) CI lower bound is > 0 too.
#
#  Reported, never used to rescue a rule: +2 min / +10 min
#  entries, the all-side maker VWAP entry, the next-fill
#  entry (≤ 1h), the design fee schedule, CIs clustered by
#  category × resolution day, the per-month split, capacity
#  (buy-side USD within 2c of the entry over the window),
#  the excess over the test period's price-matched baseline,
#  and the traders study's longshot-episode table (fresh vs
#  not) on the test months.
#
#    results/test_results.csv, test_by_month.csv,
#    test_episodes.csv, test_bets.csv
#
#    python3 /research/insiders_v2/07_test.py
############################################################


import os
import sys

import numpy as np
import pandas as pd

from insiders_common import (
    study_connect, log, save, derive, rule_mask, first_bets, follow_frame, follow_stats, capacity, load_fees,
    fee_rate, cluster_bootstrap, CACHE, MARKETS_PATH, CUTOVER_EPOCH, DESIGN_END, TEST_END, RES_EDGE, DELAYS,
)

PROBES_V2 = f"{CACHE}/probes_v2.parquet"

# INS_DRYRUN=1 (with INS_RESULTS pointing at a scratch
# folder): the same code on the VALIDATION window instead,
# to prove the script before its one real run
WINDOW = (CUTOVER_EPOCH, DESIGN_END) if os.environ.get("INS_DRYRUN") else (DESIGN_END, TEST_END)

# (id, family, params) — frozen at pre-registration (header)
RULES = [
    ("R1", "F1", {"kind": "ep1k", "qmax": 0.20}),
    ("R2", "F5", {"score": "mo", "tmin": 2, "zmin": 2000, "vmax": 50000, "qmin": 0, "qmax": 0.9, "enter": True}),
    ("R3", "F3", {"zmin": 20000, "qmax": 0.9}),
    ("R4", "F2", {"imp": 0.03, "share": 1.0, "vmax": 2000, "qmin": 0.35, "qmax": 0.9}),
    ("R5", "F4r", {"nmin": 3, "umin": 10000, "dmin": 0.03, "qmax": 0.35}),
    ("R6", "F5w", {"zmin": 5000, "qmax": 0.35}),
    ("R7", "F4", {"h": 24, "nmin": 5, "umin": 2000, "dmin": 0.03, "qmax": 0.35}),
]

# the pass bar (header)
MIN_EVENTS = 30
ALPHA = 0.05








############################################################
# load_test
############################################################
#
# Every test-window probe of a market resolved by the
# export, with the derived rule inputs and the follow
# economics at the bet month's own fee schedule; plus the
# same frame priced at the design schedule (sensitivity).
#
# Used by:
#   - main (below)
############################################################

def load_test(con, fees):
    df = con.execute(f"""
        SELECT * FROM read_parquet('{PROBES_V2}')
        WHERE epoch >= {WINDOW[0]} AND epoch < {WINDOW[1]} AND payoff IS NOT NULL
          AND (res_epoch IS NULL OR res_epoch <= {RES_EDGE})
    """).df()
    df = derive(df)
    df["fee_period"] = pd.to_datetime(df.epoch, unit="s").dt.strftime("%Y-%m")
    live = follow_frame(df, fees)
    design = follow_frame(df.assign(fee_period="design"), fees)
    return live, design








############################################################
# baseline
############################################################
#
# The test period's price-matched benchmark: net return at
# +30 s of every taker buy ≥ $500 by category × entry
# decile (as in 06_design.py).
#
# Used by:
#   - main (below)
############################################################

def baseline(df):
    d0 = DELAYS[0]
    b = df[(df.kind == "taker") & (df.usd >= 500) & df[f"ret_{d0}"].notna()].copy()
    b["bin"] = np.clip(np.floor(b[f"q_ask_{d0}"] * 10), 0, 9).astype(int)
    return b.groupby(["category", "bin"]).agg(base_ret=(f"ret_{d0}", "mean"), base_n=(f"ret_{d0}", "size")).reset_index()








############################################################
# main
############################################################
#
# Each pre-registered rule: bets → capacity → stats at the
# Bonferroni level → verdict; then the sensitivities and
# the per-month split, and the bets themselves.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    if not RULES:
        sys.exit("07_test.py: the rules are not frozen yet")
    con = study_connect()
    fees = load_fees()
    live, design_fee = load_test(con, fees)
    base = baseline(live)
    k = len(RULES)
    d0 = DELAYS[0]
    log(f"test probes: {len(live):,}; {k} pre-registered rules")


    # STEP 1: the pre-registered rules, one shot
    # ==========================================
    rows, months, all_bets = [], [], []
    for rid, family, p in RULES:
        bets = first_bets(live[rule_mask(live, family, p)])
        bets = capacity(con, bets, "v2")
        row = {"id": rid, "family": family, "params": str(p),
               **follow_stats(bets, n_boot=4000, alpha_strict=ALPHA / k)}
        ok = bets[bets[f"ret_{d0}"].notna()].copy()
        if len(ok) >= 2:
            row["lo_day"], row["hi_day"] = cluster_bootstrap(ok[f"ret_{d0}"], np.ones(len(ok)), ok.eid_day,
                                                             n_boot=4000)[1:]
            ok["bin"] = np.clip(np.floor(ok[f"q_ask_{d0}"] * 10), 0, 9).astype(int)
            ok = ok.merge(base, on=["category", "bin"], how="left")
            row["excess"] = (ok[f"ret_{d0}"] - ok.base_ret).mean()
            nx = bets[f"q_ask_{d0}"].where(bets[f"q_ask_{d0}"].notna(), bets.q_next.where(bets.next_delay <= 3600))
            nx = nx.where((nx > 0) & (nx < 1))
            fx = fee_rate(fees, bets.fee_period.to_numpy(), bets.category.to_numpy(), nx.fillna(0.5).to_numpy())
            row["ret_any_fill"] = (bets.payoff / (nx * (1 + fx)) - 1).mean()
            row["n_any_fill"] = int(nx.notna().sum())
        dsg = first_bets(design_fee[rule_mask(design_fee, family, p)])
        row["ret_design_fee"] = dsg[f"ret_{d0}"].mean()
        row["passes"] = bool(row.get(f"lo_{d0}", -1) > 0 and row.get("events_filled", 0) >= MIN_EVENTS)
        row["survives_bonferroni"] = bool(row["passes"] and row.get(f"lo_strict_{d0}", -1) > 0)
        rows.append(row)
        bets["month"] = pd.to_datetime(bets.epoch, unit="s").dt.strftime("%Y-%m")
        for month, g in bets.groupby("month"):
            months.append({"id": rid, "month": month, **follow_stats(g, n_boot=1000)})
        all_bets.append(bets.assign(rule=rid))
    res = pd.DataFrame(rows)
    save(res, "test_results")
    save(pd.DataFrame(months), "test_by_month")


    # STEP 2: the traders study's table on the test months —
    # longshot episodes, fresh vs not (descriptive)
    # ======================================================
    ep = live[live.kind.isin(["ep1k", "ep5k"]) & (live.q_own <= 0.2)]
    rows = []
    for (kind, fresh), g in ep.groupby(["kind", "fresh"]):
        won = (g.payoff == 1).astype(float)
        pt, lo, hi = cluster_bootstrap(won, np.ones(len(g)), g.eid, n_boot=1000)
        rows.append({"period": "test", "kind": kind, "fresh": fresh, "episodes": len(g), "events": g.eid.nunique(),
                     "win_rate": pt, "win_lo": lo, "win_hi": hi, "vwap_paid": g.q_own.mean(),
                     "win_over_paid": pt / g.q_own.mean(), "follow_ret_30": g[f"ret_{d0}"].mean()})
    save(pd.DataFrame(rows), "test_episodes")


    # STEP 3: the bets behind the table (no addresses)
    # ================================================
    bets = pd.concat(all_bets)
    q = con.execute(f"SELECT mid, question FROM read_parquet('{MARKETS_PATH}')").df()
    bets = bets.merge(q, on="mid", how="left")
    cols = ["rule", "mid", "question", "category", "epoch", "s", "usd", "q_own", "q_pre", "q_post", "v24",
            "q_ask_30", "fee_30", "payoff", "ret_30", "ret_120", "ret_600", "cap_30", "cap_ex_self_30", "h_end",
            "h_res", "n_signals"]
    save(bets[cols], "test_bets", echo=False)








if __name__ == "__main__":
    main()
