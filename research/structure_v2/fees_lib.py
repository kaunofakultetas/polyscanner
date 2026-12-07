############################################################
#  [*] structure_v2/fees_lib — the taker fee per token bought
#
#  Every basket / ladder / single-market trade of the study
#  is a taker trade on each leg and pays the V2 taker fee
#  on each leg. The engines (06, 08) are fee-free; the
#  reports and the test charge fees from their prices. 03_fees.py measures the schedule from
#  trades_v2 taker fills (fee / usd per category × price
#  bin of the token bought) into cache/fee_schedule.parquet;
#  this module turns it into a vectorized
#
#    fee_per_token(q, category) — $ fee for buying ONE token
#                                 at price q (= rate(q) · q)
#
#  by linear interpolation of the rate between bin mid-
#  points (flat beyond the end bins). Before the schedule
#  exists (the V2 export lands in stages) a STAND-IN is
#  used — rate(q) = 2% · (1 − q) / sqrt(max(q, 0.05) / 0.5),
#  i.e. ~1% at 0.5, ~0.2% at 0.9, ~6% at 0.05, the shape the
#  brief quotes — and every caller prints that it did.
############################################################


import os

import numpy as np
import pandas as pd

from structure_lib import FEES_PATH

_SCHED = {}








############################################################
# load_schedule
############################################################
#
# The measured schedule as {category: (mid prices, rates)}
# plus an 'all' row, cached per process; None when 03_fees
# has not run yet.
#
# Used by:
#   - fee_per_token (below)
############################################################

def load_schedule():
    if "s" not in _SCHED:
        if os.path.exists(FEES_PATH):
            df = pd.read_parquet(FEES_PATH)
            _SCHED["s"] = {c: (g.q_mid.to_numpy(), g.rate.to_numpy()) for c, g in df.sort_values("q_mid").groupby("category")}
        else:
            _SCHED["s"] = None
    return _SCHED["s"]








############################################################
# schedule_source
############################################################
#
# "measured" or "stand-in" — printed by every script that
# applies fees, so a log always says which costs it used.
#
# Used by:
#   - 07_sets_report.py, 09_ladders_report.py, 11_early.py
############################################################

def schedule_source():
    return "measured" if load_schedule() else "stand-in"








############################################################
# fee_per_token
############################################################
#
# $ fee of buying one token at price q (array) in markets of
# `category` (a category without its own measured curve
# uses the pooled 'all' curve). q is clipped to [0.001,
# 0.999].
#
# Used by:
#   - 07_sets_report.py (leg_sums), 09_ladders_report.py
#     (pair_returns), 11_early.py (rule_trades) — and through
#     them 13_test.py
############################################################

def fee_per_token(q, category="all"):
    q = np.clip(np.asarray(q, dtype=float), 0.001, 0.999)
    s = load_schedule()
    if s is None:
        rate = 0.02 * (1 - q) / np.sqrt(np.maximum(q, 0.05) / 0.5)
    else:
        mid, r = s.get(category, s["all"])
        rate = np.interp(q, mid, r)
    return rate * q
