############################################################
#  [*] 15_time_to_identify — when is a market identified?
#
#  Assembles results/time_to_identify.csv from the result
#  tables of the other steps: per method × horizon, the time
#  of identification relative to the window START (negative
#  = before the window opens) and the held-out accuracy.
#
#    registry        at creation: −LEAD (05_creation_rule)
#    elimination     at creation, when one account of a slot
#                    is unknown (14_validate_identify)
#    outcome_match   a NEW account: its first market resolves
#                    LEAD + H + delay after its first
#                    creation; declared after the median / p90
#                    number of windows (11_outcome_match,
#                    LR ≥ 1000, 54 candidates) — the time is
#                    counted from the window start of the
#                    account's first market
#    comovement      a single market: accuracy at each τ into
#                    its window (12_comovement, TEST, single)
############################################################


import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/updown_identify")
from identify_common import HORIZON_S, RESULTS  # noqa: E402








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    rows = []
    lead = pd.read_csv(f"{RESULTS}/creation_lead.csv")
    acc = pd.read_csv(f"{RESULTS}/creation_accuracy.csv")


    # STEP 1: registry and elimination — at creation
    # ==============================================
    for h in HORIZON_S:
        med = float(lead[(lead.period == "test") & (lead.horizon == h)].p50.iloc[0])
        a = acc[(acc.horizon == h) & (acc.asset != "all")]
        rows.append({"method": "registry", "horizon": h, "seconds_from_start_median": -med,
                     "accuracy_series": float((a.series_ok * a.n).sum() / a.n.sum()),
                     "accuracy_exact": float((a.all_ok * a.n).sum() / a.n.sum()), "note": "at creation"})
    try:
        el = pd.read_csv(f"{RESULTS}/identify_elimination.csv")
        for r in el.itertuples():
            med = float(lead[(lead.period == "test") & (lead.horizon == r.horizon)].p50.iloc[0])
            rows.append({"method": "slot_elimination", "horizon": r.horizon, "seconds_from_start_median": -med,
                         "accuracy_series": r.accuracy_when_applies, "accuracy_exact": np.nan,
                         "note": f"applies to {r.applies:.1%} of single-account rotations"})
    except FileNotFoundError:
        pass


    # STEP 2: outcome matching — a new account's first label
    # ======================================================
    dec = pd.read_csv(f"{RESULTS}/outcome_declare.csv")
    for r in dec[(dec.candidates == "all") & (dec.lr == 1000)].itertuples():
        H = HORIZON_S[r.horizon]
        rows.append({"method": "outcome_match", "horizon": r.horizon,
                     "seconds_from_start_median": r.windows_med * H + 25,
                     "seconds_from_start_p90": r.windows_p90 * H + 25,
                     "accuracy_series": r.accuracy, "accuracy_exact": np.nan,
                     "note": f"new account; declared in {r.declared:.1%} of runs; from its first window start"})


    # STEP 3: co-movement — one market, τ into its window
    # ===================================================
    cm = pd.read_csv(f"{RESULTS}/comove_accuracy.csv")
    cm = cm[(cm.period == "test") & (cm.rule == "single")]
    s = cm.groupby(["horizon", "tau"])[["with_fills", "correct"]].sum().reset_index()
    for r in s.itertuples():
        rows.append({"method": "comovement", "horizon": r.horizon, "seconds_from_start_median": r.tau,
                     "accuracy_series": r.correct / max(r.with_fills, 1), "accuracy_exact": np.nan,
                     "note": "one market, TRAIN-chosen statistic"})
    out = pd.DataFrame(rows)
    out.to_csv(f"{RESULTS}/time_to_identify.csv", index=False)
    pd.set_option("display.width", 250)
    print(out.to_string())








if __name__ == "__main__":
    main()
