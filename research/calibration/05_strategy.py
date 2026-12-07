############################################################
#  [*] calibration/05_strategy — Q4: tradable rules, one test
#
#  Pre-registered rule search on markets resolved BEFORE
#  2025-07-01 (SPLIT_EPOCH), then ONE evaluation on
#  decisions from 2025-07-01 to the cutover.
#
#  Decision times are only anchors known in advance:
#    E7d / E3d / E24h / E6h — end_date - h (non-up/down)
#    W100 / W50 / W20 / W10 — up/down window-relative
#  A market enters at t only if it still traded at t
#  (t <= last trade — "not resolved yet") and had a fresh
#  price (a fill within MAX_STALE before t).
#
#  Signal s = maker VWAP of p1 over [t-1h, t), else the last
#  fill. Buying token1 at q = s or token2 at q = 1-s fills at
#  q + h (h = half-spread proxy, measured on TRAIN as the
#  median (ask VWAP - bid VWAP)/2 per group × price bin,
#  floored at half a tick) and pays a taker fee f of
#  notional:   r = win / (q + h) - 1 - f   per $1 staked.
#
#  Selection (train only; FEE_SELECT = 1%): a cell (group ×
#  anchor × token × bought-price bin) is kept when n >= 100
#  markets, >= 50 events, clustered t >= 3, mean r >= 2%,
#  and r > 0 in BOTH train halves (before / after
#  2025-01-01). Adjacent kept bins merge into one rule.
#  Up/down groups mostly have no pre-split history (5m, 15m
#  and 4h markets start after 2025-07); they get a
#  SECONDARY split (select before 2026-02-01, test after),
#  reported separately. The strict primary scan keeps no
#  cell, so an EXPLORATORY family main_relaxed (same split
#  and criteria but t >= 2) was registered on train before
#  the test was touched — its test result is informative,
#  not a pre-registered claim.
#
#  Outputs: strategy_cells.csv (every scanned cell, train),
#  strategy_rules.csv (selected rules, train stats),
#  strategy_test.csv (per rule + portfolio, test, once),
#  strategy_costs.csv (cost sensitivity), strategy_equity.csv
#  (daily equity curve), strategy_trades.csv (test trades).
#
#  The test period is only evaluated with CALIB_TOUCH_TEST=1;
#  without it the script stops after selection, so the rule
#  search can be debugged without ever looking at the test.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e CALIB_TOUCH_TEST=1 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/05_strategy.py
############################################################


import os

import numpy as np
import pandas as pd

from calib_lib import CENSOR_EPOCH, SPLIT_EPOCH, cluster_means, load_panel, open_con, save

MAIN_ANCHORS = ["E7d", "E3d", "E24h", "E6h"]
UPDOWN_ANCHORS = ["W100", "W50", "W20", "W10"]

# earlier anchor first: one trade per market in a portfolio
ANCHOR_ORDER = {a: i for i, a in enumerate(MAIN_ANCHORS + UPDOWN_ANCHORS)}

# bought-token price bins of the rule grid (q outside
# [0.02, 0.98) is never traded: ticks and fees dominate)
Q_EDGES = np.array([0.02, 0.05, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95, 0.98])

# a price older than this at t is not a price
MAX_STALE = 6 * 3600

# half-spread floor: half a 1c tick (0.1c tick below 4c / above 96c)
HS_FLOOR, HS_FLOOR_TAIL = 0.005, 0.0005

FEE_SELECT = 0.01
TRAIN_HALF = 1735689600       # 2025-01-01: the two train halves
UPDOWN_SPLIT = 1769904000     # 2026-02-01: secondary split for up/down

# selection thresholds (MIN_HALF: markets per train half);
# RELAXED_T drives the exploratory main_relaxed family
MIN_N, MIN_CLUSTERS, MIN_T, MIN_RET, MIN_HALF = 100, 50, 3.0, 0.02, 30
RELAXED_T = 2.0

# capacity-limited sizing: stake = min(STAKE_CAP, CAP_SHARE ×
# USD that takers actually spent on the token in [t, t+w))
STAKE_CAP, CAP_SHARE = 1000.0, 0.2

TOUCH_TEST = os.environ.get("CALIB_TOUCH_TEST") == "1"








############################################################
# load_trades
############################################################
#
# The tradable panel: anchor rows with a live market and a
# fresh signal price, expanded to (market, anchor, token)
# with the bought price q, the win flag, the bin, the
# measured half-spread of the pre window (NaN unless both
# sides traded) and the capacity actually traded right
# after t: USD that takers spent buying THIS token in
# [t, t+w), plus the post-window VWAP of those buys.
#
# Used by:
#   - main (below)
#   - 05b_execution.py (portfolios)
############################################################

def load_trades(con):
    df = load_panel(con, MAIN_ANCHORS + UPDOWN_ANCHORS, "(m.category = 'crypto_updown') = (s.anchor LIKE 'W%')")
    df = df[(df.stale <= MAX_STALE) & (df.t <= df.t_last)]


    # STEP 1: pre-window ask / bid VWAP → half-spread
    # ===============================================
    pa = np.where(df.pre_tok_a > 0, df.pre_pt_a / df.pre_tok_a.where(df.pre_tok_a > 0, 1), np.nan)
    pb = np.where(df.pre_tok_b > 0, df.pre_pt_b / df.pre_tok_b.where(df.pre_tok_b > 0, 1), np.nan)
    df["hs_obs"] = np.clip((pa - pb) / 2, 0, 0.1)


    # STEP 2: one row per bought token
    # ================================
    t1 = df.assign(token=1, q=df.p, win=df.y, cap=df.post_pt_a,
                   q_post=np.where(df.post_tok_a > 0, df.post_pt_a / df.post_tok_a.where(df.post_tok_a > 0, 1), np.nan))
    t2 = df.assign(token=2, q=1 - df.p, win=1 - df.y, cap=df.post_tok_b - df.post_pt_b,
                   q_post=np.where(df.post_tok_b > 0, 1 - df.post_pt_b / df.post_tok_b.where(df.post_tok_b > 0, 1), np.nan))
    t = pd.concat([t1, t2], ignore_index=True)
    t = t[(t.q >= Q_EDGES[0]) & (t.q < Q_EDGES[-1])]
    t["qbin"] = np.searchsorted(Q_EDGES, t.q, side="right") - 1
    t["qlabel"] = [f"{Q_EDGES[k]:.2f}-{Q_EDGES[k + 1]:.2f}" for k in t.qbin]
    return t.reset_index(drop=True)








############################################################
# spread_proxy
############################################################
#
# The half-spread h per (group, bin), measured on TRAIN rows
# only (so the cost model is part of the pre-registration),
# floored at half a tick; a (group, bin) without train
# history falls back to the train median of its bin across
# groups, then to 1c.
#
# Used by:
#   - main (below)
#   - 05b_execution.py (portfolios)
############################################################

def spread_proxy(t, train_mask):
    train = t[train_mask]
    m = train.groupby(["group", "qbin"]).hs_obs.median().rename("hs").reset_index()
    fallback = train.groupby("qbin").hs_obs.median()
    t = t.merge(m, on=["group", "qbin"], how="left")
    t["hs"] = t.hs.fillna(t.qbin.map(fallback)).fillna(0.01)
    floor = np.where((t.q < 0.04) | (t.q > 0.96), HS_FLOOR_TAIL, HS_FLOOR)
    t["hs"] = np.maximum(t.hs, floor)
    return t








############################################################
# returns
############################################################
#
# Net return per $1 of each token row for half-spread h and
# fee f:  r = win / (q + h) - 1 - f.
#
# Used by:
#   - scan_cells, cost_grid, run_family (below)
############################################################

def returns(t, h, fee):
    return t.win / np.minimum(t.q + h, 1.0) - 1 - fee








############################################################
# scan_cells
############################################################
#
# Every (group, anchor, token, bin) cell of a training slice
# with its net return at the pre-registered costs: pooled
# mean with event-clustered SE, the two half-sample means,
# and the keep/drop decision.
#
# The t-stat divides by max(clustered SE, null SE). A
# favorite bucket (q ~ 0.97) that happened to have no loser
# in-sample has an empirical SE near 0 and a t of 20+; the
# null SE — the spread of r if the token won exactly at its
# break-even rate q_be = (q + h)·(1 + f) — is what a single
# loss would have cost, and keeps such cells honest:
#
#   se_null = sqrt( Σ q_be (1 - q_be) / (q + h)² ) / n
#
# Used by:
#   - run_family (below)
############################################################

def scan_cells(t, half_epoch, min_t=MIN_T):
    qe = np.minimum(t.q + t.hs, 1.0)
    qbe = np.minimum(qe * (1 + FEE_SELECT), 1.0)
    t = t.assign(r=returns(t, t.hs, FEE_SELECT), half=np.where(t.t < half_epoch, "A", "B"), v0=qbe * (1 - qbe) / qe ** 2)
    keys = ["group", "anchor", "token", "qbin", "qlabel"]
    c = cluster_means(t, keys, "r")
    v0 = t.groupby(keys).v0.agg(["sum", "size"]).reset_index()
    c = c.merge(v0, on=keys)
    c["se_null"] = np.sqrt(c["sum"]) / c["size"]
    c = c.drop(columns=["sum", "size"])
    c["t_stat"] = c["mean"] / np.maximum(c.se, c.se_null)
    h = t.groupby(keys + ["half"]).r.agg(["mean", "size"]).unstack("half")
    h.columns = [f"{a}_{b}" for a, b in h.columns]
    c = c.merge(h.reset_index(), on=keys, how="left")
    for col in ("mean_A", "mean_B", "size_A", "size_B"):
        if col not in c:
            c[col] = np.nan
    c["keep"] = ((c.n >= MIN_N) & (c.n_clusters >= MIN_CLUSTERS) & (c.t_stat >= min_t) & (c["mean"] >= MIN_RET)
                 & (c.mean_A > 0) & (c.mean_B > 0) & (c.size_A >= MIN_HALF) & (c.size_B >= MIN_HALF))
    return c








############################################################
# merge_rules
############################################################
#
# Kept cells → rules: adjacent kept bins of the same
# (group, anchor, token) merge into one price range.
#
# Used by:
#   - run_family (below)
############################################################

def merge_rules(cells, family):
    rules = []
    for (g, a, tok), s in cells[cells.keep].sort_values("qbin").groupby(["group", "anchor", "token"]):
        run = [s.qbin.iloc[0]]
        for k in list(s.qbin.iloc[1:]) + [None]:
            if k is not None and k == run[-1] + 1:
                run.append(k)
                continue
            rules.append({"family": family, "group": g, "anchor": a, "token": tok,
                          "q_lo": Q_EDGES[run[0]], "q_hi": Q_EDGES[run[-1] + 1]})
            if k is not None:
                run = [k]
    return pd.DataFrame(rules, columns=["family", "group", "anchor", "token", "q_lo", "q_hi"])








############################################################
# apply_rules
############################################################
#
# The token rows a rule set fires on, tagged with the rule
# id; in the portfolio view only the earliest-anchor firing
# per market is kept (one position per market).
#
# Used by:
#   - run_family (below)
#   - 05b_execution.py (portfolios)
############################################################

def apply_rules(t, rules):
    if rules.empty:
        return t.iloc[:0].assign(rule=pd.Series(dtype=int))
    x = t.merge(rules[["rule", "group", "anchor", "token", "q_lo", "q_hi"]], on=["group", "anchor", "token"])
    return x[(x.q >= x.q_lo) & (x.q < x.q_hi)].copy()








############################################################
# perf
############################################################
#
# Performance of a set of $1 trades: mean net return with
# event-clustered CI, hit rate, total PnL, the daily equity
# curve on resolution days (t_last), its max drawdown, daily
# Sharpe (annualized), the peak capital tied up in open
# positions, and the capacity actually traded after t
# (median USD of takers buying the same token in [t, t+w)),
# plus the PnL of capacity-limited stakes
# min(STAKE_CAP, CAP_SHARE · capacity) and their total.
#
# Used by:
#   - run_family, cost_grid (below)
############################################################

def perf(x, r_col="r"):
    if len(x) == 0:
        return {"n": 0}
    c = cluster_means(x.assign(_r=x[r_col]), [], "_r").iloc[0]
    day = pd.to_datetime(x.t_last, unit="s", utc=True).dt.floor("D")
    daily = x.groupby(day)[r_col].sum().sort_index()
    eq = daily.cumsum()
    dd = (eq.cummax().clip(lower=0) - eq).max()
    span = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    dfull = daily.reindex(span, fill_value=0)
    sharpe = dfull.mean() / dfull.std() * np.sqrt(365) if dfull.std() > 0 else np.nan


    # STEP 1: peak open exposure ($1 per open position)
    # =================================================
    ev = pd.concat([pd.Series(1.0, index=x.t.values), pd.Series(-1.0, index=x.t_last.values)]).sort_index()
    peak = ev.cumsum().max()
    stake = np.minimum(STAKE_CAP, CAP_SHARE * x.cap.clip(lower=0))
    return {
        "n": len(x), "n_clusters": int(c.n_clusters), "mean_r": c["mean"], "lo": c.lo, "hi": c.hi,
        "hit": (x.win > 0).mean(), "mean_q": x.q.mean(), "pnl": x[r_col].sum(), "max_dd": dd,
        "sharpe_daily_ann": sharpe, "peak_open": peak, "pnl_over_peak": x[r_col].sum() / peak,
        "cap_median_usd": x.cap.median(), "cap_p25_usd": x.cap.quantile(0.25), "share_cap_zero": (x.cap <= 0).mean(),
        "capped_stake_usd": stake.sum(), "capped_pnl_usd": (stake * x[r_col]).sum(),
    }








############################################################
# cost_grid
############################################################
#
# The same trades re-priced over a grid of flat half-spreads
# and fees, plus two execution variants: the pre-registered
# measured half-spread, and the realized post-window VWAP of
# takers buying that token (rows without one are dropped).
#
# Used by:
#   - run_family (below)
############################################################

def cost_grid(x, label):
    rows = []
    for fee in (0.0, 0.01, 0.02):
        for h in (0.0, 0.005, 0.01, 0.02):
            rows.append({"set": label, "exec": f"flat_h={h}", "fee": fee, **perf(x.assign(r=returns(x, h, fee)))})
        rows.append({"set": label, "exec": "measured_h", "fee": fee, **perf(x.assign(r=returns(x, x.hs, fee)))})
        y = x[x.q_post.notna()]
        rows.append({"set": label, "exec": "post_vwap", "fee": fee,
                     **perf(y.assign(r=y.win / y.q_post.clip(0.001, 1) - 1 - fee))})
    return rows








############################################################
# run_family
############################################################
#
# One pre-registered experiment: select on `train`, then
# evaluate once on `test`. Returns the scanned cells, the
# rules, per-rule and portfolio test rows, the cost grid,
# the daily equity curves and the portfolio trades.
#
# Used by:
#   - main (below)
############################################################

def run_family(family, train, test, half_epoch, min_t=MIN_T):


    # STEP 1: scan and select on train
    # ================================
    cells = scan_cells(train, half_epoch, min_t).assign(family=family)
    rules = merge_rules(cells, family)
    rules.insert(1, "rule", range(len(rules)))
    print(f"[{family}] scanned {len(cells)} cells, kept {int(cells.keep.sum())}, {len(rules)} rules", flush=True)
    if rules.empty:
        return cells, rules, [], [], [], None
    desc = {r.rule: f"{r.group} {r.anchor} buy token{r.token} q∈[{r.q_lo:.2f},{r.q_hi:.2f})" for r in rules.itertuples()}


    # STEP 2: in-sample stats of each rule (for the table)
    # ====================================================
    tr = apply_rules(train, rules)
    tr["r"] = returns(tr, tr.hs, FEE_SELECT)
    rows = []
    for k, s in tr.groupby("rule"):
        rows.append({"family": family, "rule": k, "desc": desc[k], "sample": "train", **perf(s)})
    port_tr = tr.assign(order=tr.anchor.map(ANCHOR_ORDER)).sort_values(["mkt", "order", "rule"]).drop_duplicates("mkt")
    rows.append({"family": family, "rule": "portfolio", "sample": "train", **perf(port_tr)})
    if not TOUCH_TEST:
        return cells, rules, rows, [], [], None


    # STEP 3: the one test evaluation — per rule and portfolio
    # ========================================================
    te = apply_rules(test, rules)
    for fee in (0.01, 0.02):
        te[f"r_{fee}"] = returns(te, te.hs, fee)
    for k, s in te.groupby("rule"):
        rows.append({"family": family, "rule": k, "desc": desc[k], "sample": "test", **perf(s, "r_0.01"),
                     "mean_r_fee2": s["r_0.02"].mean()})
    port = te.assign(order=te.anchor.map(ANCHOR_ORDER)).sort_values(["mkt", "order", "rule"]).drop_duplicates("mkt")
    rows.append({"family": family, "rule": "portfolio", "sample": "test", **perf(port.assign(r=port["r_0.01"])),
                 "mean_r_fee2": port["r_0.02"].mean()})


    # STEP 4: cost sensitivity and the equity curve
    # =============================================
    costs = cost_grid(port, f"{family}_test_portfolio")
    day = pd.to_datetime(port.t_last, unit="s", utc=True).dt.floor("D")
    eq = port.groupby(day).agg(n=("r_0.01", "size"), pnl_fee1=("r_0.01", "sum"), pnl_fee2=("r_0.02", "sum")).sort_index()
    eq["equity_fee1"] = eq.pnl_fee1.cumsum()
    eq["equity_fee2"] = eq.pnl_fee2.cumsum()
    eq = eq.reset_index(names="day").assign(family=family)
    return cells, rules, rows, costs, [eq], port.assign(family=family)








############################################################
# main
############################################################
#
# The primary experiment (non-up/down, split 2025-07-01),
# its exploratory t >= 2 variant, and the secondary up/down
# one (split 2026-02-01), each test touched once, then all
# tables written.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    t = load_trades(con)
    updown = t.category == "crypto_updown"


    # STEP 1: primary — non-up/down, split at 2025-07-01
    # ==================================================
    main_train = ~updown & (t.t_last < SPLIT_EPOCH)
    tm = spread_proxy(t[~updown].copy(), main_train[~updown].to_numpy())
    res_main = run_family("main", tm[tm.t_last < SPLIT_EPOCH], tm[tm.t >= SPLIT_EPOCH], TRAIN_HALF)


    # STEP 1.1: exploratory — the same split with t >= 2 (registered
    # after the strict scan kept nothing, before any test look)
    res_relaxed = run_family("main_relaxed", tm[tm.t_last < SPLIT_EPOCH], tm[tm.t >= SPLIT_EPOCH], TRAIN_HALF, RELAXED_T)


    # STEP 2: secondary — up/down, split at 2026-02-01
    # ================================================
    tu = t[updown].copy()
    ud_half = int(tu[tu.t_last < UPDOWN_SPLIT].t.median()) if (tu.t_last < UPDOWN_SPLIT).any() else UPDOWN_SPLIT
    tu = spread_proxy(tu, (tu.t_last < UPDOWN_SPLIT).to_numpy())
    res_ud = run_family("updown", tu[tu.t_last < UPDOWN_SPLIT], tu[tu.t >= UPDOWN_SPLIT], ud_half)
    print(f"up/down train halves split at {pd.to_datetime(ud_half, unit='s', utc=True)}")


    # STEP 3: write
    # =============
    res = (res_main, res_relaxed, res_ud)
    save(pd.concat([r[0] for r in res], ignore_index=True), "strategy_cells", echo=False)
    save(pd.concat([r[1] for r in res], ignore_index=True), "strategy_rules")
    save(pd.DataFrame([row for r in res for row in r[2]]), "strategy_test")
    save(pd.DataFrame([row for r in res for row in r[3]]), "strategy_costs")
    eqs = [e for r in res for e in r[4]]
    if eqs:
        save(pd.concat(eqs, ignore_index=True), "strategy_equity", echo=False)
    ports = [r[5] for r in res if r[5] is not None]
    if ports:
        cols = ["family", "rule", "mkt", "condition_id", "group", "anchor", "token", "t", "t_last", "q", "hs", "win", "r_0.01", "r_0.02", "cap"]
        save(pd.concat(ports, ignore_index=True)[cols], "strategy_trades", echo=False)








if __name__ == "__main__":
    main()
