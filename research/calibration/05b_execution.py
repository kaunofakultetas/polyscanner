############################################################
#  [*] calibration/05b_execution — what a taker really paid
#
#  05_strategy.py prices a trade at the pre-registered
#  q + h (q = maker VWAP of the pre window [t-w, t)) and
#  reports the post-window VWAP [t, t+w) as a variant. The
#  two bracket the truth badly when prices move fast (the
#  up/down windows): the pre-window VWAP is up to 0.1·H
#  stale — a favorite's price has usually drifted toward
#  the outcome by t — while the post-window VWAP already
#  contains information that arrived after t.
#
#  This script re-prices the SAME portfolios (rules fixed in
#  results/strategy_rules.csv, one position per market,
#  earliest anchor) at the ask observed around t, from the
#  per-second tape:
#
#    prev_ask — VWAP of the last second before t in which
#               takers bought this token (the most recent
#               traded ask)
#    next_ask — VWAP of the first second at or after t (and
#               before t + w) in which takers bought it:
#               the fill a taker would have joined
#
#  No extra half-spread is added: these ARE taker prices.
#  Taker fee f of notional as before. Outputs:
#  results/strategy_execution.csv (family × sample × rule
#  (or the whole portfolio) × exec × fee: n, mean net return
#  with event-clustered CI, hit, median staleness / latency
#  of the fill used) and
#  results/strategy_equity_exec.csv (test-period daily
#  equity of every variant, $1 per trade, with max DD).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/05b_execution.py
############################################################


import importlib.util

import numpy as np
import pandas as pd

from calib_lib import N_BUCKETS, RESULTS, SPLIT_EPOCH, STUDY, TAPE_DIR, cluster_means, open_con, save

spec = importlib.util.spec_from_file_location("strategy", f"{STUDY}/05_strategy.py")
strategy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(strategy)








############################################################
# portfolios
############################################################
#
# Rebuilds the train and test portfolios of every family
# exactly as 05_strategy.py does: same panel, same train-only
# spread proxy, the saved rules, earliest anchor per market.
#
# Used by:
#   - main (below)
############################################################

def portfolios(con):
    t = strategy.load_trades(con)
    rules = pd.read_csv(f"{RESULTS}/strategy_rules.csv")
    updown = t.category == "crypto_updown"
    tm = strategy.spread_proxy(t[~updown].copy(), (t[~updown].t_last < SPLIT_EPOCH).to_numpy())
    tu = strategy.spread_proxy(t[updown].copy(), (t[updown].t_last < strategy.UPDOWN_SPLIT).to_numpy())
    splits = {"main": (tm, SPLIT_EPOCH), "main_relaxed": (tm, SPLIT_EPOCH), "updown": (tu, strategy.UPDOWN_SPLIT)}
    out = []
    for fam, (pan, split) in splits.items():
        r = rules[rules.family == fam]
        if r.empty:
            continue
        for sample, part in (("train", pan[pan.t_last < split]), ("test", pan[pan.t >= split])):
            x = strategy.apply_rules(part, r)
            x = x.assign(order=x.anchor.map(strategy.ANCHOR_ORDER)).sort_values(["mkt", "order", "rule"]).drop_duplicates("mkt")
            out.append(x.assign(family=fam, sample=sample))
    return pd.concat(out, ignore_index=True)








############################################################
# ask_around_t
############################################################
#
# For every trade (mkt, t, w, token): the taker-buy VWAP of
# the token in the last tape second before t and in the
# first second in [t, t + w), with their times. Token 1 buys
# are the ask side (pt_a / tok_a); token 2 buys are the bid
# side of token1, priced 1 - pt_b / tok_b. Two ASOF joins
# per bucket and side.
#
# Used by:
#   - main (below)
############################################################

def ask_around_t(con, trades):
    con.register("tr", trades[["mkt", "t", "w", "token"]].drop_duplicates())
    parts = []
    for k in range(N_BUCKETS):
        for tok, cond, price in ((1, "tok_a > 0", "pt_a / tok_a"), (2, "tok_b > 0", "1 - pt_b / tok_b")):
            parts.append(con.execute(f"""
                WITH x AS (
                    SELECT mkt, epoch, {price} AS q FROM read_parquet('{TAPE_DIR}/b={k:02d}.parquet') WHERE {cond}
                ), s AS (
                    SELECT * FROM tr WHERE token = {tok} AND mkt % {N_BUCKETS} = {k}
                )
                SELECT s.mkt, s.t, s.token, p.q AS q_prev, s.t - p.epoch AS prev_age,
                       CASE WHEN n.epoch < s.t + s.w THEN n.q END AS q_next,
                       CASE WHEN n.epoch < s.t + s.w THEN n.epoch - s.t END AS next_lag
                FROM s
                ASOF LEFT JOIN x p ON s.mkt = p.mkt AND s.t > p.epoch
                ASOF LEFT JOIN x n ON s.mkt = n.mkt AND s.t <= n.epoch
            """).df())
    return pd.concat(parts, ignore_index=True)








############################################################
# exec_rows
############################################################
#
# One set of trades (a family's portfolio, or one rule's
# trades) under every execution variant × fee: n, the share
# of trades that had such a fill, mean net return with
# event-clustered CI, hit rate, mean fill price, median
# staleness / latency, PnL; plus, when `curve` is set, the
# daily equity of each variant ($1 per trade, booked on
# t_last) with its max drawdown.
#
# Used by:
#   - main (below)
############################################################

def exec_rows(s, tag, curve):
    rows, curves = [], []
    for fee in (0.0, 0.01, 0.02):
        variants = {
            "pre_vwap+h (registered)": (s, s.win / np.minimum(s.q + s.hs, 1) - 1 - fee, s.t - s.t, s.q),
            "prev_ask": (s[s.q_prev.notna()], None, s.prev_age, s.q_prev),
            "next_ask": (s[s.q_next.notna()], None, s.next_lag, s.q_next),
        }
        for name, (x, r, lag, price) in variants.items():
            if len(x) == 0:
                continue
            if r is None:
                r = x.win / price.loc[x.index].clip(0.001, 1) - 1 - fee
            c = cluster_means(x.assign(_r=r), [], "_r").iloc[0]
            rows.append({**tag, "exec": name, "fee": fee, "n": len(x), "share_of_trades": len(x) / len(s),
                         "mean_r": c["mean"], "lo": c.lo, "hi": c.hi, "hit": x.win.mean(),
                         "mean_price": price.loc[x.index].mean(), "median_lag_s": lag.loc[x.index].median(), "pnl": r.sum()})
            if curve:
                day = pd.to_datetime(x.t_last, unit="s", utc=True).dt.floor("D")
                e = r.groupby(day).sum().sort_index().cumsum()
                curves.append(pd.DataFrame({"family": tag["family"], "exec": name, "fee": fee, "day": e.index,
                                            "equity": e.to_numpy(), "max_dd": (e.cummax().clip(lower=0) - e).max()}))
    return rows, curves








############################################################
# main
############################################################
#
# Portfolios → ask around t → net returns per execution
# variant and fee, next to the pre-registered q + h: per
# family portfolio (rule = "portfolio") and per rule; the
# equity curves for the test portfolios.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    p = portfolios(con)
    p = p.merge(ask_around_t(con, p), on=["mkt", "t", "token"], how="left")
    rows, curves = [], []
    rules = pd.read_csv(f"{RESULTS}/strategy_rules.csv")
    desc = {(r.family, r.rule): f"{r.group} {r.anchor} buy token{r.token} q∈[{r.q_lo:.2f},{r.q_hi:.2f})" for r in rules.itertuples()}
    for (fam, sample), s in p.groupby(["family", "sample"]):
        units = [("portfolio", s)] + [(k, s[s.rule == k]) for k in sorted(s.rule.unique())]
        for rule, x in units:
            tag = {"family": fam, "sample": sample, "rule": rule, "desc": desc.get((fam, rule), "")}
            r, c = exec_rows(x, tag, curve=(rule == "portfolio" and sample == "test"))
            rows.extend(r)
            curves.extend(c)
    save(pd.DataFrame(rows), "strategy_execution")
    save(pd.concat(curves, ignore_index=True), "strategy_equity_exec", echo=False)








if __name__ == "__main__":
    main()
