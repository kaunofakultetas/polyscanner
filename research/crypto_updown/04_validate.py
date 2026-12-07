############################################################
#  [*] 04_validate — does Binance reproduce the resolutions?
#
#  Before any fair-value work: rebuild every resolved
#  market's outcome from Binance klines and compare it with
#  the market's win1. Several reference rules are scored so
#  the one that matches the (unseen) resolution source best
#  is used downstream:
#
#    updown 5m/15m/4h (and the 2025 15m slugs):
#      1s_last    close(start⁻) → close(end⁻)   last trade
#                 strictly before each boundary second
#      1s_first   open(start)  → open(end)
#      1s_lag±L   1s_last with both boundaries shifted L s
#      1s_meanK   mean of the last K 1s closes before each
#                 boundary (a smoothed, aggregated feed)
#      1m_candle  1m open at start → 1m close before end
#    hourly: 1m_candle (the Binance 1h candle) + 1s rules
#    daily:  noonET  close of the 12:00 ET 1m candle on D
#                    vs the same candle on D-1 (strict >)
#            utcday / etday  day-candle open → close
#
#  Up iff close ≥ open (ties Up) except noonET (strict).
#  Writes results/validation_agreement.csv (every rule),
#  validation_by_move.csv (agreement vs |move| for the main
#  rule), validation_by_month.csv and validation_noise.csv
#  (the reference noise s implied by the misses, used by
#  the fair value in 06_fairvalue.py).
############################################################


import sys
import zoneinfo
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from scipy.stats import norm

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (RESULTS, SYMBOLS, TEST_END, DenseSeries, load_markets,  # noqa: E402
                           wilson)

ET = zoneinfo.ZoneInfo("America/New_York")

LAGS = [-5, -3, -2, -1, 1, 2, 3, 5]

# windows of months before this are TRAIN (see TRAIN_END)
TRAIN_MONTH = "2026-02"

# the rule each family is judged by downstream
MAIN_RULE = {"updown": "1s_mean3", "updown_old": "1s_mean3", "hourly": "1m_candle", "daily": "noonET"}








############################################################
# daily_boundaries
############################################################
#
# For daily markets (end = noon ET of day D): the epoch of
# 00:00 UTC of D, 00:00 UTC of D+1, 00:00 ET of D and
# 00:00 ET of D+1 — the day-candle alternatives.
#
# Used by:
#   - rule_predictions (below)
############################################################

def daily_boundaries(end_epochs):
    out = []
    for e in end_epochs:
        d = datetime.fromtimestamp(int(e), ET).date()
        utc0 = int(datetime(d.year, d.month, d.day, tzinfo=zoneinfo.ZoneInfo("UTC")).timestamp())
        et0 = int(datetime(d.year, d.month, d.day, tzinfo=ET).timestamp())
        et1 = int((datetime(d.year, d.month, d.day, tzinfo=ET) + timedelta(days=1)).timestamp())
        out.append((utc0, utc0 + 86400, et0, et1))
    return np.array(out, dtype=np.int64).reshape(-1, 4)








############################################################
# rule_predictions
############################################################
#
# {rule: (open, close)} reference prices for one asset's
# markets under every candidate rule that applies to the
# family; NaN where Binance data is missing.
#
# Used by:
#   - main (below)
############################################################

def rule_predictions(m, s1, s60):
    fam = m.family.iloc[0]
    st, en = m.start_epoch.values, m.end_epoch.values
    rules = {}
    if fam in ("updown", "updown_old", "hourly"):
        rules["1s_last"] = (s1.before(st), s1.before(en))
        rules["1s_first"] = (s1.first(st), s1.first(en))
        for lag in LAGS:
            rules[f"1s_lag{lag:+d}"] = (s1.before(st + lag), s1.before(en + lag))
        # smoothed boundaries: an aggregated feed (Chainlink
        # Data Streams) behaves like an average of recent prints
        for k in (3, 5, 10):
            rules[f"1s_mean{k}"] = (np.mean([s1.before(st - j) for j in range(k)], axis=0),
                                    np.mean([s1.before(en - j) for j in range(k)], axis=0))
        rules["1m_candle"] = (s60.first(st), s60.before(en))
    if fam == "daily":
        b = daily_boundaries(en)
        # start = noon ET of D-1 (DST-correct, from 01_markets)
        rules["noonET"] = (s60.before(st + 60), s60.before(en + 60))
        rules["noonET_prevclose"] = (s60.before(st), s60.before(en))
        rules["utcday"] = (s60.first(b[:, 0]), s60.before(b[:, 1]))
        rules["etday"] = (s60.first(b[:, 2]), s60.before(b[:, 3]))
    return rules








############################################################
# noise_mle
############################################################
#
# Grid MLE of the reference noise s (bp) from agreement
# flags and Binance moves: P(agree | r) = Φ(|r| / s).
#
# Used by:
#   - main (below)
############################################################

def noise_mle(g, grid):
    if len(g) == 0:
        return np.nan
    a = np.abs(g.ret_bp.values)[:, None]
    p = np.clip(norm.cdf(a / grid[None, :]), 1e-9, 1 - 1e-9)
    ll = np.where(g.agree.values[:, None], np.log(p), np.log(1 - p)).sum(axis=0)
    return float(grid[ll.argmax()])








############################################################
# main
############################################################
#
# Scores every rule per (family, horizon, asset), then
# breaks the main rule down by move size and by month.
#
# Used by:
#   - run_all.sh (step 4)
############################################################

def main():
    mk = load_markets()
    mk = mk[mk.resolved & (mk.start_epoch < TEST_END)]
    rows, detail = [], []


    # STEP 1: per asset, every applicable rule's outcome
    # ==================================================
    for asset in SYMBOLS:
        s1, s60 = DenseSeries(asset, "1s"), DenseSeries(asset, "1m")
        for (fam, hor), m in mk[mk.asset == asset].groupby(["family", "horizon"]):
            y = m.win1.values == 1.0
            for rule, (po, pc) in rule_predictions(m, s1, s60).items():
                ok = ~np.isnan(po) & ~np.isnan(pc)
                if not ok.any():
                    continue
                up = (pc > po) if rule.startswith("noonET") else (pc >= po)
                agree = (up == y)[ok]
                rows.append((fam, hor, asset, rule, int(ok.sum()), int(agree.sum()), len(m)))
                if rule == MAIN_RULE[fam] or (asset == "HYPE" and rule == "1m_candle"):
                    detail.append(pd.DataFrame({
                        "family": fam, "horizon": hor, "asset": asset, "rule": rule,
                        "month": m.month.values[ok], "ret_bp": 1e4 * np.log(pc[ok] / po[ok]),
                        "agree": agree}))
        del s1, s60
        print(f"{asset}: done", flush=True)


    # STEP 2: agreement table with Wilson intervals
    # =============================================
    t = pd.DataFrame(rows, columns=["family", "horizon", "asset", "rule", "n", "n_agree", "n_resolved"])
    t["rate"] = t.n_agree / t.n
    t["lo"], t["hi"] = wilson(t.n_agree, t.n)
    t["coverage"] = t.n / t.n_resolved
    t.to_csv(f"{RESULTS}/validation_agreement.csv", index=False)
    main_t = t[t.apply(lambda r: r.rule == MAIN_RULE[r.family] or (r.asset == "HYPE" and r.rule == "1m_candle"), axis=1)]
    print(main_t.to_string())
    pivot = t.groupby(["family", "horizon", "rule"])[["n", "n_agree"]].sum()
    pivot["rate"] = pivot.n_agree / pivot.n
    print(pivot.to_string())


    # STEP 3: the main rule vs |move| and by month
    # ============================================
    d = pd.concat(detail, ignore_index=True)
    edges = [0, 0.5, 1, 2, 5, 10, 20, 50, np.inf]
    d["move_bp"] = pd.cut(d.ret_bp.abs(), edges, right=False)
    by_move = d.groupby(["family", "horizon", "move_bp"], observed=True).agree.agg(["size", "sum"]).reset_index()
    by_move["rate"] = by_move["sum"] / by_move["size"]
    by_move["lo"], by_move["hi"] = wilson(by_move["sum"], by_move["size"])
    by_move.to_csv(f"{RESULTS}/validation_by_move.csv", index=False)
    print(by_move.to_string())
    by_month = d.groupby(["family", "horizon", "asset", "month"]).agree.agg(["size", "sum"]).reset_index()
    by_month["rate"] = by_month["sum"] / by_month["size"]
    by_month.to_csv(f"{RESULTS}/validation_by_month.csv", index=False)
    print(by_month[by_month.rate < 0.97].to_string())


    # STEP 4: the implied reference noise — if the resolving
    # feed = Binance move + N(0, s²), P(agree | r) = Φ(|r|/s);
    # s (bp) by grid MLE per family/horizon/asset on TRAIN
    # windows only (it feeds the FV of the rules); assets
    # without TRAIN windows get the pooled TRAIN value
    # ========================================================
    grid = np.arange(0.05, 6.0, 0.05)
    tr = d[d.month < TRAIN_MONTH]
    pooled = {k: noise_mle(g, grid) for k, g in tr.groupby(["family", "horizon"])}
    noise = []
    for (fam, hor, asset), g in d.groupby(["family", "horizon", "asset"]):
        t = tr[(tr.family == fam) & (tr.horizon == hor) & (tr.asset == asset)]
        s = noise_mle(t, grid) if len(t) >= 1000 else pooled.get((fam, hor), np.nan)
        noise.append((fam, hor, asset, len(t), s, noise_mle(g, grid)))
    noise = pd.DataFrame(noise, columns=["family", "horizon", "asset", "n_train", "noise_bp", "noise_bp_all"])
    noise.to_csv(f"{RESULTS}/validation_noise.csv", index=False)
    print(noise.to_string())








if __name__ == "__main__":
    main()
