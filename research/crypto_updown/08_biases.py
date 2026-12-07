############################################################
#  [*] 08_biases — structural biases of up/down pricing
#
#  Q3 of the study: is 'Up' mispriced at the window open,
#  and do outcomes depend on time of day, asset, horizon or
#  the previous window — beyond what the price says?
#
#    open bias  p_open = the last maker fill before the
#               window starts (the f = 0 panel checkpoint,
#               at most max(10s, H/10) old) vs the outcome:
#               mean(p_open - y) > 0 ⇔ Up overpriced
#    base rate  P(Up) per horizon × asset × period
#    hour / dow P(Up) and p_open by ET hour and weekday of
#               the window start
#    momentum   the previous window of the same asset and
#               horizon (it ends exactly at this start):
#               P(Up | prev Up) - P(Up | prev Down) and the
#               residual E[y - p_open | prev] (is it priced?)
#
#  CIs are day-clustered bootstraps (a UTC day's windows
#  share one volatility regime; assets co-move).
#
#  Outputs: results/q3_open_bias.csv, q3_hour.csv,
#  q3_dow.csv, q3_momentum.csv
############################################################


import sys
import zoneinfo

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (CACHE, RESULTS, TEST_END, TRAIN_END, cluster_bootstrap,  # noqa: E402
                           cluster_bootstrap_diff, load_markets, logloss)

ET = zoneinfo.ZoneInfo("America/New_York")
PANEL_PATH = f"{CACHE}/panel.parquet"








############################################################
# open_table
############################################################
#
# One row per resolved window: outcome, p_open (NaN when
# the last pre-window fill is too old), ET hour / weekday,
# period, day cluster, and the previous window's outcome.
#
# Used by:
#   - main (below)
############################################################

def open_table():
    mk = load_markets()
    mk = mk[mk.resolved & (mk.start_epoch < TEST_END)].copy()
    p = pd.read_parquet(PANEL_PATH, columns=["mk", "f", "p_last", "age_last", "horizon_s"])
    p = p[p.f == 0]
    p["p_open"] = p.p_last.where(p.age_last <= np.maximum(10, p.horizon_s / 10))
    mk = mk.merge(p[["mk", "p_open"]], on="mk", how="left")
    mk["y"] = mk.win1.astype(float)
    mk["period"] = np.where(mk.start_epoch < TRAIN_END, "train", "test")
    mk["day"] = mk.start_epoch // 86400
    et = pd.to_datetime(mk.start_epoch, unit="s", utc=True).dt.tz_convert(ET)
    mk["hour_et"], mk["dow"] = et.dt.hour, et.dt.dayofweek


    # STEP 1: the previous contiguous window of the same
    # asset / horizon (it must end exactly at this start)
    # ===================================================
    mk = mk.sort_values(["asset", "horizon", "start_epoch"])
    grp = mk.groupby(["asset", "horizon"])
    prev_end, prev_y = grp.end_epoch.shift(1), grp.y.shift(1)
    mk["y_prev"] = prev_y.where(prev_end == mk.start_epoch)
    return mk








############################################################
# summarize
############################################################
#
# Base rate, open price, open bias and log-loss of p_open
# vs a coin flip for one group of windows, with CIs.
#
# Used by:
#   - main (below)
############################################################

def summarize(g):
    up, up_lo, up_hi = cluster_bootstrap(g.y.values, g.day.values)
    h = g[g.p_open.notna()]
    if len(h) >= 50:
        po = h.p_open.mean()
        b, b_lo, b_hi = cluster_bootstrap((h.p_open - h.y).values, h.day.values)
        dll, d_lo, d_hi = cluster_bootstrap(logloss(h.p_open.values, h.y.values) - np.log(2), h.day.values)
    else:
        po = b = b_lo = b_hi = dll = d_lo = d_hi = np.nan
    return pd.Series({"n": len(g), "p_up": up, "p_up_lo": up_lo, "p_up_hi": up_hi, "n_open": len(h),
                      "mean_p_open": po, "bias": b, "bias_lo": b_lo, "bias_hi": b_hi,
                      "d_logloss_vs_half": dll, "dll_lo": d_lo, "dll_hi": d_hi})








############################################################
# main
############################################################
#
# The open-bias, hour, weekday and momentum tables.
#
# Used by:
#   - run_all.sh (step 8)
############################################################

def main():
    mk = open_table()
    print(f"resolved windows: {len(mk):,}, with an open price: {mk.p_open.notna().sum():,}")


    # STEP 1: open bias by horizon × asset × period (and the
    # pooled horizon × period rows, asset = ALL)
    # ======================================================
    rows = [summarize(g).rename((h, a, p)) for (h, a, p), g in mk.groupby(["horizon", "asset", "period"])]
    rows += [summarize(g).rename((h, "ALL", p)) for (h, p), g in mk.groupby(["horizon", "period"])]
    ob = pd.DataFrame(rows)
    ob.index = pd.MultiIndex.from_tuples(ob.index, names=["horizon", "asset", "period"])
    ob.reset_index().to_csv(f"{RESULTS}/q3_open_bias.csv", index=False)
    print(ob.xs("ALL", level="asset").to_string())


    # STEP 2: ET hour and weekday (5m/15m pooled per horizon)
    # =======================================================
    for key, name in (("hour_et", "q3_hour"), ("dow", "q3_dow")):
        rows = [summarize(g).rename((h, p, v)) for (h, p, v), g in
                mk[mk.horizon.isin(["5m", "15m", "1h"])].groupby(["horizon", "period", key])]
        t = pd.DataFrame(rows)
        t.index = pd.MultiIndex.from_tuples(t.index, names=["horizon", "period", key])
        t.reset_index().to_csv(f"{RESULTS}/{name}.csv", index=False)
    print(t.reset_index().to_string())


    # STEP 3: momentum — outcome and residual conditional on
    # the previous window's outcome
    # ======================================================
    mo = []
    for (h, p), g in mk[mk.y_prev.notna()].groupby(["horizon", "period"]):
        for prev in (0.0, 1.0):
            s = g[g.y_prev == prev]
            up, lo, hi = cluster_bootstrap(s.y.values, s.day.values)
            q = s[s.p_open.notna()]
            res, rlo, rhi = cluster_bootstrap((q.y - q.p_open).values, q.day.values) if len(q) > 50 else (np.nan,) * 3
            mo.append((h, p, prev, len(s), up, lo, hi, len(q), q.p_open.mean(), res, rlo, rhi))
        # P(Up | prev Up) - P(Up | prev Down), and the same for
        # the residual y - p_open (is the momentum priced?)
        d, lo, hi = cluster_bootstrap_diff(g.y.values, (g.y_prev == 1).values, g.day.values)
        q = g[g.p_open.notna()]
        r, rlo, rhi = (cluster_bootstrap_diff((q.y - q.p_open).values, (q.y_prev == 1).values, q.day.values)
                       if len(q) > 50 else (np.nan,) * 3)
        mo.append((h, p, "diff", len(g), d, lo, hi, len(q), np.nan, r, rlo, rhi))
    mo = pd.DataFrame(mo, columns=["horizon", "period", "prev", "n", "p_up", "lo", "hi", "n_open",
                                   "mean_p_open", "resid_y_minus_p", "resid_lo", "resid_hi"])
    mo.to_csv(f"{RESULTS}/q3_momentum.csv", index=False)
    print(mo.to_string())








if __name__ == "__main__":
    main()
