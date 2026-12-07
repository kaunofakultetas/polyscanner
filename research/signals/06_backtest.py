############################################################
#  [*] signals/06_backtest — trading the model and the flow
#
#  Daily-scan (R family) backtest, and the same machinery on
#  the crypto_updown U family. At each decision row:
#
#    buy token1 when  q − (p_last + 1c) > θ
#    buy token2 when  (1−q) − (1 − p_last + 1c) > θ
#
#  p_last = the last maker fill before t (the trigger sees
#  nothing after t); q = the model re-anchored on p_last
#  (reanchor — its adjustment over its own price baseline,
#  applied to the last print). Execution (exec=post) pays the VWAP at
#  which takers actually bought / sold token1 in [t, t+1h),
#  so the spread and any drift right after t are paid; the
#  fee is charged on top (cost per share = c·(1 + fee)). No
#  fill on that side in the hour = no trade. One bet per
#  market (the first trigger), held to resolution.
#  Sensitivity exec=pre pays the trigger price itself.
#  crypto_updown (U) uses exec=last only: the trigger price,
#  capacity = maker USD of the last 5 minutes (a fixed hour
#  after t runs past a 5–15 minute window's resolution,
#  where prices sit at 0/1).
#
#  Sizing: fractional Kelly on a FLAT bankroll B (no
#  compounding, so bets are comparable across the period):
#  stake = min(κ·(q − c)/(1 − c)·B, CAP_BET·B,
#  CAP_LIQ·side USD of the post window).
#
#  The flow-following rules (flat stake, same execution and
#  costs): buy the side the skilled set net-bought over the
#  last 24h when |flow| >= X (top and top1 sets), or the
#  side more skilled wallets currently hold when
#  |#long − #short| >= X. Benchmarks bench_token1 / _token2
#  buy that side on EVERY tradable row — the cost of simply
#  trading at these prices.
#
#  Freshness: a row is only tradable when the market's last
#  maker fill before t is at most `fresh` seconds old (5 min
#  headline; 1h and none as sensitivity).
#
#  Two post-hoc corrections, both after test runs, both
#  methodological (no parameter was tuned on test): (1) the
#  freshness filter; (2) the trigger. The first runs (kept
#  as results/backtest_*_naive.csv) compared q with the POST
#  window's price — future information — so they selected
#  exactly the markets whose price then collapsed and lost
#  60–80% on valid and test alike. Now the trigger uses only
#  the last fill before t and the post window only prices
#  the execution.
#
#  θ / X are chosen on VALID (at fee 1%), then applied once
#  to TEST; the full grid is reported as sensitivity.
#  Uncertainty: event-clustered Poisson bootstrap of ROI and
#  PnL. Outputs results/backtest_*.csv.
#
#  LightGBM needs libgomp.so.1, which the research image
#  lacks: lib/libgomp.so.1 links to the copy scikit-learn
#  vendors inside the image, hence the LD_LIBRARY_PATH.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -e LD_LIBRARY_PATH=/research/signals/lib \
#      -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/06_backtest.py
############################################################


import importlib
import time

import numpy as np
import pandas as pd

from signals_lib import CACHE, DAY, cluster_index, logit, open_con, save

models = importlib.import_module("05_models")

BANK = 100_000.0
KELLY = 0.25
CAP_BET = 0.02
CAP_LIQ = 0.10
FLAT = 0.005

THETAS = [0.02, 0.05, 0.10, 0.15]
FEES = [0.0, 0.01, 0.02, 0.03]
SLIPS = [0.0, 0.01]
FLOW_X = {"fl_top_24h": [500.0, 2_000.0, 10_000.0], "fl_top1_24h": [500.0, 2_000.0, 10_000.0], "cnt_top": [2.0, 5.0, 10.0],
          "bench_token1": [0.5], "bench_token2": [0.5]}
MIN_SIDE_USD = 20.0
HALF_SPREAD = 0.01

# (freshness cap s, execution mode) grids per family; the
# first is the headline
CONFIGS = {"R": [(300, "post"), (3600, "post"), (None, "post"), (300, "pre")], "U": [(300, "last"), (None, "last")]}

STRAT_MODELS = ["gb_flow", "gb_meta", "lr_flow", "recal"]








############################################################
# load_rows
############################################################
#
# The decision rows of one family (valid + test) with the
# model predictions of 05_models.py and the execution /
# flow columns the strategies need.
#
# Used by:
#   - main (below)
############################################################

def load_rows(con, fam):
    df = models.load_panel(con, fam, sets=("top", "top1", "bot"))
    df = df[df.split.isin(["valid", "test"])]
    preds = pd.read_parquet(f"{CACHE}/preds_{fam}.parquet")
    df["cnt_top"] = df.nl_top - df.ns_top
    df["p_last"] = df.p_last.fillna(df.p)
    # benchmarks: buy token1 (token2) on every tradable row
    df["bench_token1"], df["bench_token2"] = 1.0, -1.0
    keep = ["rid", "mkt", "t", "t_last", "y", "cluster", "category", "ud_h", "split", "p", "p_last", "stale", "post_ask",
            "post_bid", "post_ask_usd", "post_bid_usd", "vol_5m", "fl_top_24h", "fl_top1_24h", "cnt_top",
            "bench_token1", "bench_token2"]
    d = df[keep].merge(preds.drop(columns=["split"]), on="rid").sort_values(["t", "mkt"]).reset_index(drop=True)
    return reanchor(d)








############################################################
# reanchor
############################################################
#
# Moves every model's opinion onto the LAST print. The
# models see the brief's p (prior-hour maker VWAP), which
# lags the last fill in fast markets — traded as is, their
# biggest disagreements are bets that the price reverts to
# its hour average after a fresh move (they lose). The
# model's own adjustment, logit(q) − logit(recal(p)), is
# kept and applied to recal(p_last):
#
#   q' = sigmoid(a + b·logit(p_last) + logit(q) − logit(recal(p)))
#
# a, b are the split's recal line, recovered exactly from
# the predictions (logit(recal) is linear in logit(p)).
# Only information before t is used.
#
# Used by:
#   - load_rows (above)
############################################################

def reanchor(d):
    for split, g in d.groupby("split"):
        b, a = np.polyfit(logit(g.p.to_numpy()), logit(g.recal.to_numpy()), 1)
        base = a + b * logit(g.p_last.to_numpy())
        for m in STRAT_MODELS:
            adj = logit(g[m].to_numpy()) - logit(g.recal.to_numpy())
            d.loc[g.index, m] = 1 / (1 + np.exp(-(base + adj)))
    return d








############################################################
# exec_prices
############################################################
#
# Per row and side (1 = buy token1, 2 = buy token2): the
# TRIGGER cost the decision sees at t — the last maker fill
# ± a 1-cent half-spread, i.e. only information before t —
# the EXECUTION cost actually paid, and the side's USD
# capacity. Execution by mode: "post" = the side VWAP of
# [t, t+1h) (spread and post-t drift included), "pre" = the
# trigger price itself (assumes the last print is still
# there), "last" (U) = like pre with the last 5 minutes'
# maker volume as capacity. Slippage added, fee on top.
#
# The trigger must never be the post-window price: comparing
# q with a FUTURE price selects exactly the markets that
# moved against q (the bug of the first runs).
#
# Used by:
#   - bets_model, bets_flow (below)
############################################################

def exec_prices(d, fee, slip, mode):
    t1 = (d.p_last.to_numpy() + HALF_SPREAD + slip) * (1 + fee)
    t2 = (1 - d.p_last.to_numpy() + HALF_SPREAD + slip) * (1 + fee)
    if mode == "post":
        c1 = (d.post_ask.to_numpy() + slip) * (1 + fee)
        c2 = (1 - d.post_bid.to_numpy() + slip) * (1 + fee)
    else:
        c1, c2 = t1, t2
    if mode == "last":
        liq1 = liq2 = d.vol_5m.to_numpy()
    else:
        liq1, liq2 = d.post_ask_usd.to_numpy(), d.post_bid_usd.to_numpy()
    return t1, t2, c1, c2, liq1, liq2








############################################################
# bets_model
############################################################
#
# The model strategy's bets: per row the side with the
# larger TRIGGER edge (q vs the pre-t price), kept when it
# exceeds θ and the side can execute; the Kelly stake is
# sized at the trigger price with both caps; the bet then
# pays the execution cost. First trigger per market only.
#
# Used by:
#   - main, grid (below)
############################################################

def bets_model(d, qcol, theta, fee, slip, mode="post"):
    q = d[qcol].to_numpy()
    t1, t2, c1, c2, liq1, liq2 = exec_prices(d, fee, slip, mode)
    e1, e2 = q - t1, (1 - q) - t2
    side1 = np.nan_to_num(e1, nan=-9) >= np.nan_to_num(e2, nan=-9)
    edge = np.where(side1, e1, e2)
    trig = np.where(side1, t1, t2)
    cost = np.where(side1, c1, c2)
    qs = np.where(side1, q, 1 - q)
    liq = np.where(side1, liq1, liq2)
    ok = (edge > theta) & (trig > 0) & (trig < 1) & (cost > 0) & (cost < 1) & (liq >= MIN_SIDE_USD)
    b = d[ok].assign(side1=side1[ok], edge=edge[ok], trig=trig[ok], cost=cost[ok], qs=qs[ok], liq=liq[ok])
    b = b.drop_duplicates("mkt", keep="first")
    kelly = KELLY * (b.qs - b.trig) / (1 - b.trig) * BANK
    b["stake"] = np.minimum.reduce([kelly.to_numpy(), np.full(len(b), CAP_BET * BANK), CAP_LIQ * b.liq.to_numpy()])
    return settle(b)








############################################################
# bets_flow
############################################################
#
# A flow-following rule: side = sign of the rule's column
# (net skilled flow over 24h, or #long − #short skilled
# wallets) when |value| >= X; flat stake (capped by the
# same capacity rule); first trigger per market.
#
# Used by:
#   - main, grid (below)
############################################################

def bets_flow(d, fcol, x, fee, slip, mode="post"):
    fl = d[fcol].to_numpy()
    side1 = fl > 0
    _, _, c1, c2, liq1, liq2 = exec_prices(d, fee, slip, mode)
    cost = np.where(side1, c1, c2)
    liq = np.where(side1, liq1, liq2)
    ok = (np.abs(fl) >= x) & np.isfinite(cost) & (cost > 0) & (cost < 1) & (liq >= MIN_SIDE_USD)
    b = d[ok].assign(side1=side1[ok], cost=cost[ok], liq=liq[ok])
    b = b.drop_duplicates("mkt", keep="first")
    b["edge"] = np.nan
    b["stake"] = np.minimum(FLAT * BANK, CAP_LIQ * b.liq.to_numpy())
    return settle(b)








############################################################
# settle
############################################################
#
# Resolution PnL of a bet frame: shares = stake / cost, the
# bet side wins when y (token1 won) matches side1.
#
# Used by:
#   - bets_model, bets_flow (above)
############################################################

def settle(b):
    win = np.where(b.side1, b.y, 1 - b.y)
    b = b.assign(win=win)
    b["pnl"] = b.stake / b.cost * win - b.stake
    return b








############################################################
# summarize
############################################################
#
# One row of strategy statistics: bets, markets, staked,
# PnL, ROI with event-bootstrap CIs, hit rate, mean
# execution cost and trigger price (model strategies), the
# per-share edge mean(win − cost) with its CI (dollar ROI of
# flat stakes is dominated by cheap contracts; the per-share
# edge weighs every bet equally),
# max drawdown of the equity curve (bets booked at their
# market's last trade), daily Sharpe (annualized, PnL per
# resolution day / BANK), turnover per 30 days, and the
# capacity = Σ side USD that traded in the post windows.
#
# Used by:
#   - main, grid (below)
############################################################

def summarize(b, B=400, seed=3):
    if len(b) == 0:
        return {"bets": 0}
    codes, k = cluster_index(b.cluster)
    sp = np.bincount(codes, weights=b.pnl.to_numpy(), minlength=k)
    ss = np.bincount(codes, weights=b.stake.to_numpy(), minlength=k)
    se = np.bincount(codes, weights=(b.win - b.cost).to_numpy(), minlength=k)
    sn = np.bincount(codes, minlength=k).astype(float)
    rng = np.random.default_rng(seed)
    roi, pnl, eps = np.empty(B), np.empty(B), np.empty(B)
    for i in range(B):
        w = rng.poisson(1.0, k)
        pnl[i] = (w * sp).sum()
        roi[i] = pnl[i] / max((w * ss).sum(), 1e-9)
        eps[i] = (w * se).sum() / max((w * sn).sum(), 1e-9)
    eq = b.sort_values("t_last").pnl.cumsum().to_numpy()
    dd = float(np.max(np.maximum.accumulate(np.concatenate([[0.0], eq])) - np.concatenate([[0.0], eq])))
    daily = b.groupby(b.t_last // DAY).pnl.sum() / BANK
    span = max((b.t_last.max() - b.t.min()) / DAY, 1)
    days = np.arange(int(b.t.min() // DAY), int(b.t_last.max() // DAY) + 1)
    daily = daily.reindex(days, fill_value=0.0)
    return {"bets": len(b), "events": k, "staked": b.stake.sum(), "pnl": b.pnl.sum(),
            "pnl_lo": np.percentile(pnl, 2.5), "pnl_hi": np.percentile(pnl, 97.5),
            "roi": b.pnl.sum() / b.stake.sum(), "roi_lo": np.percentile(roi, 2.5), "roi_hi": np.percentile(roi, 97.5),
            "p_roi_le0": float(np.mean(roi <= 0)), "hit": b.win.mean(), "mean_cost": b.cost.mean(),
            "edge_share": (b.win - b.cost).mean(), "edge_share_lo": np.percentile(eps, 2.5),
            "edge_share_hi": np.percentile(eps, 97.5),
            "mean_trig": b.trig.mean() if "trig" in b else np.nan,
            "mean_edge": b.edge.mean(), "max_dd": dd, "sharpe": daily.mean() / daily.std() * np.sqrt(365) if daily.std() > 0 else np.nan,
            "turnover_30d": b.stake.sum() / BANK / span * 30, "capacity_usd": b.liq.sum()}








############################################################
# grid
############################################################
#
# Every strategy × parameter × cost combination on one
# split: the model strategies over STRAT_MODELS × THETAS,
# the flow rules over FLOW_X, each at every (freshness,
# execution) config / fee / slippage (100 bootstrap
# replicates — the grid is the sensitivity table, the
# headline rows use 400).
#
# Used by:
#   - main (below)
############################################################

def grid(d, split, fam):
    rows = []
    for fresh, mode in CONFIGS[fam]:
        f = d if fresh is None else d[d.stale <= fresh]
        for fee in FEES:
            for slip in SLIPS:
                for m in STRAT_MODELS:
                    for th in THETAS:
                        s = summarize(bets_model(f, m, th, fee, slip, mode), B=100)
                        rows.append({"fam": fam, "split": split, "fresh": fresh or 0, "exec": mode, "strategy": f"model:{m}",
                                     "param": th, "fee": fee, "slip": slip, **s})
                for fc, xs in FLOW_X.items():
                    for x in xs:
                        s = summarize(bets_flow(f, fc, x, fee, slip, mode), B=100)
                        rows.append({"fam": fam, "split": split, "fresh": fresh or 0, "exec": mode, "strategy": f"flow:{fc}",
                                     "param": x, "fee": fee, "slip": slip, **s})
    return pd.DataFrame(rows)








############################################################
# pick
############################################################
#
# The pre-registered choice per strategy: the parameter with
# the highest VALID PnL at fee 1%, no extra slippage, the
# family's headline (freshness, execution) config (ties →
# the stricter parameter). Returns {strategy: param}.
#
# Used by:
#   - main (below)
############################################################

def pick(gv, fresh, mode):
    g = gv[(gv.fresh == (fresh or 0)) & (gv.exec == mode) & (gv.fee == 0.01) & (gv.slip == 0.0) & (gv.bets > 0)]
    out = {}
    for s, h in g.groupby("strategy"):
        h = h.sort_values(["pnl", "param"], ascending=[False, False])
        out[s] = float(h.param.iloc[0])
    return out








if __name__ == "__main__":
    con = open_con()
    summ, grids, equity = [], [], []
    for fam in ["R", "U"]:
        t = time.time()
        d = load_rows(con, fam)
        gv = grid(d[d.split == "valid"], "valid", fam)
        gt = grid(d[d.split == "test"], "test", fam)
        grids += [gv, gt]
        fresh, mode = CONFIGS[fam][0]
        chosen = pick(gv, fresh, mode)
        print(f"{fam}: chosen on valid {chosen}", flush=True)
        te = d[(d.split == "test") & (d.stale <= (fresh or np.inf))]
        for s, param in chosen.items():
            kind, name = s.split(":")
            for fee in FEES:
                b = (bets_model(te, name, param, fee, 0.0, mode) if kind == "model"
                     else bets_flow(te, name, param, fee, 0.0, mode))
                summ.append({"fam": fam, "strategy": s, "param": param, "fresh": fresh or 0, "exec": mode, "fee": fee,
                             **summarize(b)})
                if fee == 0.01 and len(b):
                    e = b.sort_values("t_last")[["t_last", "pnl", "stake"]].assign(fam=fam, strategy=s)
                    e["cum_pnl"] = e.pnl.cumsum()
                    e["date"] = pd.to_datetime(e.t_last, unit="s").dt.date
                    equity.append(e.groupby(["fam", "strategy", "date"]).agg(cum_pnl=("cum_pnl", "last"), staked=("stake", "sum")).reset_index())
        print(f"{fam} backtest in {time.time() - t:.0f}s", flush=True)
    save(pd.DataFrame(summ), "backtest_summary")
    save(pd.concat(grids, ignore_index=True), "backtest_grid", echo=False)
    save(pd.concat(equity, ignore_index=True), "backtest_equity", echo=False)
