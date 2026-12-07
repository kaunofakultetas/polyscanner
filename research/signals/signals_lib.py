############################################################
#  [*] signals/signals_lib — shared helpers of the study
#
#  "Does the flow of skilled / informed wallets predict
#  outcomes beyond the market price?" Paths, the strict
#  time split, the skill-tier definitions and the metric /
#  bootstrap helpers every script of the study uses.
#
#  Pipeline (each stage reads the caches of the previous):
#
#    01_markets.py  — market table (int ids, tape stats),
#                     wallet dictionary (int ids, first seen)
#    02_fills.py    — the ONE heavy tape pass: every fill of
#                     the sample markets, bucketed by market
#    03_skill.py    — point-in-time weekly skill snapshots
#                     + the persistence scan that fixed V0
#    04_features.py — decision points + point-in-time
#                     features (per-market prefix sums,
#                     probes by searchsorted)
#    05_models.py   — price baseline vs logit vs LightGBM
#    06_backtest.py — trading backtest on the test period
#    07_decay.py    — how fast price absorbs skilled flow
#    08_robustness.py — skill-set variants, fresh-price
#                     slices, walk-forward by half-year
#    09_freshness.py — the gains by price staleness / month
#
#  Time split (decision time t, market resolution proxy
#  T = the market's last trade):
#
#    train  T < 2025-07-01                (label known)
#    valid  t >= 2025-07-01, T < 2026-01-01
#    test   t >= 2026-01-01, T < cutover  (model choices
#           are never made on it)
#
#  Rows whose market straddles a boundary (t before it, T
#  after it) are purged, so no market sits in two splits.
#  crypto_updown (family U) trains before 2025-11-01 and
#  validates on Nov–Dec 2025 instead — it barely exists
#  before mid-2025; its test period is the same.
#
#  Clustering unit is the EVENT (event_id, else the market):
#  the markets of one neg-risk event are mechanically tied
#  (exactly one wins), so market clustering would overstate
#  precision there.
############################################################


import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/common")
from research_common import connect, CUTOVER_EPOCH  # noqa: E402

STUDY = "/research/signals"

# SIG_CACHE / SIG_MAX_BLOCK / SIG_RESULTS: smoke-test mode —
# a separate cache dir and a block cap on the tape pass
CACHE = os.environ.get("SIG_CACHE", f"{STUDY}/cache")
RESULTS = os.environ.get("SIG_RESULTS", f"{STUDY}/results")
MAX_BLOCK = int(os.environ.get("SIG_MAX_BLOCK", "0"))

# SIG_THREADS: cores for DuckDB and LightGBM (the brief's
# budget is 2; a debug run next to a heavy stage uses 1)
THREADS = int(os.environ.get("SIG_THREADS", "2"))

MARKETS_PATH = f"{CACHE}/markets.parquet"
WALLETS_PATH = f"{CACHE}/wallets.parquet"
WM_PATH = f"{CACHE}/wm_resolved.parquet"
SKILL_PATHS = {dom: f"{CACHE}/skill_weekly_{dom}.parquet" for dom in ("main", "ud")}
FILLS_DIR = f"{CACHE}/fills"
FEATURES_DIR = f"{CACHE}/features"
DECAY_DIR = f"{CACHE}/decay"

# the fill tape is hash-bucketed by integer market id, so
# every later pass holds one bucket in memory at a time
N_BUCKETS = 32

# crypto_updown is hash-sampled: 1 in UPDOWN_SAMPLE markets
# (by mkt) — its 2026 volume dwarfs the rest of the tape
UPDOWN_SAMPLE = 8

HOUR, DAY, WEEK = 3600, 86400, 7 * 86400

TRAIN_END = 1751328000  # 2025-07-01 00:00 UTC
VALID_END = 1767225600  # 2026-01-01 00:00 UTC
TEST_END = CUTOVER_EPOCH

# crypto_updown barely exists before mid-2025 (~2k markets
# resolved before TRAIN_END), so its family trains before
# 2025-11-01 and validates on Nov–Dec 2025 — same test period
U_TRAIN_END = 1761955200  # 2025-11-01 00:00 UTC

# a last trade this close to the cutover may just be the
# tape ending — its T-anchors are unknown
CENSOR_EPOCH = CUTOVER_EPOCH - 3 * DAY

# weekly skill snapshots start on a Monday 00:00 UTC; the
# snapshot of week k holds what was known at its start
WEEK0 = 1668988800  # 2022-11-21 00:00 UTC, the tape's first day

# probabilities are clipped here before logit / log-loss
P_CLIP = 0.005

# a wallet whose first fill on the tape is younger than this
# at fill time is a "new wallet"
NEW_AGE = 7 * DAY

# a taker row (= one taker order's aggregate fill) at least
# this big is a "whale" trade
WHALE_USD = 5_000

# Skill tiers — absolute cuts on skill = Σ pnl_cap / (Σ vol
# + V0), per skill domain (main = outside crypto_updown,
# ud = crypto_updown), frozen from each domain's TRAINING
# wallet-week quantiles printed by 03_skill.py (results/
# skill_thresholds.csv). Eligible = n >= N_MIN resolved
# markets of the domain (the only rows skill_weekly holds).
# `active` = the 99th percentile of resolved-market trades.
SKILL_CUTS = {
    "main": {"q05": -0.003972, "q90": 0.000302, "q95": 0.001257, "q99": 0.017704, "active": 1390},
    "ud": {"q05": -0.019475, "q90": 0.002159, "q95": 0.00674, "q99": 0.035332, "active": 18694},
}

# market-maker-like: mostly maker volume AND trading both
# sides of the same markets (two_share = 2·Σmin(long,short)
# / Σvol)
MM_MAKER = 0.6
MM_TWO = 0.5








############################################################
# cut
############################################################
#
# SQL for one tier cut that depends on the fill's skill
# domain (column dom: 1 = crypto_updown market, else 0).
#
# Used by:
#   - SETS (below)
############################################################

def cut(name):
    return f"(CASE WHEN dom = 1 THEN {SKILL_CUTS['ud'][name]} ELSE {SKILL_CUTS['main'][name]} END)"








# the skilled-wallet sets every flow feature is computed
# for (SQL over the labeled fill columns; NULL skill = not
# eligible = in no set)
SETS = {
    "top": f"skill >= {cut('q95')}",
    "top1": f"skill >= {cut('q99')}",
    "top10": f"skill >= {cut('q90')}",
    "topnomm": f"skill >= {cut('q95')} AND NOT (maker_share >= {MM_MAKER} AND two_share >= {MM_TWO})",
    "topnoact": f"skill >= {cut('q95')} AND w_trades < {cut('active')}",
    "bot": f"skill <= {cut('q05')}",
}








############################################################
# open_con
############################################################
#
# The study's DuckDB connection — always inside the shared
# per-study budget (2 threads, 8 GB), spilling to cache/tmp.
#
# Used by:
#   - every script of the study
############################################################

def open_con(threads=THREADS, memory="8GB"):
    os.makedirs(f"{CACHE}/tmp", exist_ok=True)
    return connect(threads=threads, memory=memory, temp=f"{CACHE}/tmp")








############################################################
# load_dims
############################################################
#
# The dimension tables every bucket pass joins against,
# loaded ONCE per script into DuckDB temp tables:
#
#   wal — wid → first fill epoch on the tape
#   mdm — mkt → skill domain (1 = crypto_updown, else 0)
#   skw — the dense weekly skill snapshots of both domains
#         (wid, wk, dom)
#
# Used by:
#   - 04_features.py
############################################################

def load_dims(con):
    paths = ", ".join(f"'{p}'" for p in SKILL_PATHS.values())
    con.execute(f"CREATE OR REPLACE TEMP TABLE wal AS SELECT wid, first_epoch FROM read_parquet('{WALLETS_PATH}')")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE mdm AS
        SELECT mkt, (category = 'crypto_updown')::TINYINT AS dom FROM read_parquet('{MARKETS_PATH}')
    """)
    con.execute(f"CREATE OR REPLACE TEMP TABLE skw AS SELECT * FROM read_parquet([{paths}])")








############################################################
# load_bucket
############################################################
#
# One bucket of the fill tape as temp table `f`, every fill
# labeled POINT-IN-TIME: the wallet's skill snapshot of the
# fill's week in the market's domain (built from outcomes
# known before that week started — never later
# information), its maker / two-sided profile and trade
# count from the same snapshot, the new-wallet flag, and
# one 0/1 column per skilled set of SETS (in_<name>).
#
# Used by:
#   - 04_features.py
############################################################

def load_bucket(con, b):
    flags = ",\n".join(f"coalesce({sql}, FALSE)::TINYINT AS in_{name}" for name, sql in SETS.items())
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE f AS
        SELECT *, {flags}
        FROM (
            SELECT x.mkt, x.epoch, x.wid, x.maker, x.long1, x.usd, x.tok, x.p1, md.dom,
                   s.skill, s.maker_share, s.two_share, s.n_trades AS w_trades,
                   (x.epoch - wl.first_epoch < {NEW_AGE})::TINYINT AS new
            FROM read_parquet('{FILLS_DIR}/b={b}/*.parquet') x
            JOIN wal wl ON wl.wid = x.wid
            JOIN mdm md ON md.mkt = x.mkt
            LEFT JOIN skw s ON s.wid = x.wid AND s.wk = (x.epoch - {WEEK0}) // {WEEK} AND s.dom = md.dom
        )
    """)








############################################################
# save
############################################################
#
# Writes one results table as results/<name>.csv (rounded to
# 6 decimals to keep the folder small) and echoes it, so the
# console log of a run shows every number that lands in
# FINDINGS.md.
#
# Used by:
#   - every script of the study that produces a table
############################################################

def save(df, name, echo=True):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=False)
    if echo:
        with pd.option_context("display.width", 250, "display.max_columns", 60, "display.max_rows", 500):
            print(f"\n== {name} ({len(df)} rows)")
            print(df.round(4).to_string(index=False))
        sys.stdout.flush()








############################################################
# logit
############################################################
#
# Clipped log-odds — every price and every model output goes
# through P_CLIP first, so a 0/1 print never becomes ±inf.
#
# Used by:
#   - 04_features.py, 05_models.py, 06_backtest.py,
#     08_robustness.py
############################################################

def logit(p):
    p = np.clip(np.asarray(p, dtype=float), P_CLIP, 1 - P_CLIP)
    return np.log(p / (1 - p))








############################################################
# row_losses
############################################################
#
# Per-row log-loss and Brier score of probabilities q for
# binary outcomes y (q clipped like every price). Returned
# per row so the bootstrap can resample clusters of them.
#
# Used by:
#   - metric_table (below)
#   - 08_robustness.py — delta_row
############################################################

def row_losses(y, q):
    q = np.clip(np.asarray(q, dtype=float), P_CLIP, 1 - P_CLIP)
    y = np.asarray(y, dtype=float)
    ll = -(y * np.log(q) + (1 - y) * np.log(1 - q))
    br = (q - y) ** 2
    return ll, br








############################################################
# auc
############################################################
#
# Rank AUC (Mann-Whitney) with average ranks for ties —
# sklearn-free so it runs inside the bootstrap loop cheaply.
# NaN when one class is missing.
#
# Used by:
#   - metric_table (below)
############################################################

def auc(y, q):
    y = np.asarray(y, dtype=float)
    n1 = y.sum()
    n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return np.nan
    r = pd.Series(np.asarray(q, dtype=float)).rank(method="average").to_numpy()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)








############################################################
# cluster_index
############################################################
#
# Maps the cluster labels of the rows to 0..K-1 and returns
# (codes, K) — the bootstrap draws Poisson(1) weights per
# cluster and gathers them per row through the codes.
#
# Used by:
#   - paired_delta (below)
#   - 05_models.py — flow_by_price
#   - 06_backtest.py — summarize
#   - 07_decay.py — curve
############################################################

def cluster_index(clusters):
    codes, uniq = pd.factorize(pd.Series(clusters).astype("string"))
    return codes, len(uniq)








############################################################
# paired_delta
############################################################
#
# The headline statistic: mean per-row loss difference
# (model − baseline; negative = the model is better) with a
# cluster bootstrap CI. Poisson(1) weights per cluster (the
# event), B replicates; the CI is the percentile interval,
# the p-value the share of replicates on the wrong side.
# Also returns the relative change of the mean loss.
#
# Used by:
#   - metric_table (below)
#   - 08_robustness.py — delta_row
############################################################

def paired_delta(loss_model, loss_base, clusters, B=500, seed=7):
    d = np.asarray(loss_model, dtype=float) - np.asarray(loss_base, dtype=float)
    codes, k = cluster_index(clusters)
    rng = np.random.default_rng(seed)


    # STEP 1: per-cluster sums, so each replicate is a K-sized
    # weighted sum instead of a row-level resample
    # ========================================================
    sd = np.bincount(codes, weights=d, minlength=k)
    sb = np.bincount(codes, weights=np.asarray(loss_base, dtype=float), minlength=k)
    sn = np.bincount(codes, minlength=k).astype(float)


    # STEP 2: Poisson bootstrap over clusters
    # =======================================
    reps, rel = np.empty(B), np.empty(B)
    for b in range(B):
        w = rng.poisson(1.0, k)
        n = (w * sn).sum()
        reps[b] = (w * sd).sum() / n
        rel[b] = (w * sd).sum() / (w * sb).sum()
    est = d.mean()
    return {
        "delta": est,
        "lo": np.percentile(reps, 2.5),
        "hi": np.percentile(reps, 97.5),
        "rel": est / np.mean(loss_base),
        "rel_lo": np.percentile(rel, 2.5),
        "rel_hi": np.percentile(rel, 97.5),
        "p_boot": float(np.mean(reps >= 0)) if est < 0 else float(np.mean(reps <= 0)),
    }








############################################################
# calib_stats
############################################################
#
# Calibration of probabilities q: the logistic recalibration
# slope / intercept (y ~ a + b·logit(q); b = 1, a = 0 is
# perfect) and the expected calibration error over 10
# equal-count bins.
#
# Used by:
#   - metric_table (below)
############################################################

def calib_stats(y, q):
    from sklearn.linear_model import LogisticRegression

    y = np.asarray(y, dtype=float)
    q = np.asarray(q, dtype=float)
    x = logit(q).reshape(-1, 1)
    if y.min() == y.max():
        return np.nan, np.nan, np.nan
    lr = LogisticRegression(C=1e6, max_iter=200).fit(x, y)
    bins = pd.qcut(pd.Series(q).rank(method="first"), 10, labels=False).to_numpy()
    g = pd.DataFrame({"y": y, "q": q, "b": bins}).groupby("b").agg(y=("y", "mean"), q=("q", "mean"), n=("y", "size"))
    ece = float((g.n * (g.y - g.q).abs()).sum() / g.n.sum())
    return float(lr.coef_[0, 0]), float(lr.intercept_[0]), ece








############################################################
# metric_table
############################################################
#
# One row of metrics per (group, model): n rows / markets,
# log-loss, Brier, AUC, calibration, and — for every model
# but the baseline — the paired Δ log-loss and Δ Brier vs
# the baseline with cluster-bootstrap CIs. `preds` maps the
# model name to its probability column in df.
#
# Used by:
#   - 05_models.py — report
############################################################

def metric_table(df, preds, base, group_cols, B=300):
    rows = []
    for key, g in df.groupby(group_cols, dropna=False) if group_cols else [("all", df)]:
        if len(g) < 200 or g.y.nunique() < 2:
            continue
        ll_b, br_b = row_losses(g.y, g[preds[base]])
        for name, col in preds.items():
            ll, br = row_losses(g.y, g[col])
            slope, icpt, ece = calib_stats(g.y, g[col])
            r = dict(zip(group_cols, key if isinstance(key, tuple) else (key,))) if group_cols else {"group": "all"}
            r.update({"model": name, "n": len(g), "n_mkt": g.mkt.nunique(), "base_rate": g.y.mean(),
                      "logloss": ll.mean(), "brier": br.mean(), "auc": auc(g.y, g[col]),
                      "cal_slope": slope, "cal_icpt": icpt, "ece": ece})
            if name != base:
                dl = paired_delta(ll, ll_b, g.cluster, B=B)
                db = paired_delta(br, br_b, g.cluster, B=B, seed=11)
                r.update({"d_ll": dl["delta"], "d_ll_lo": dl["lo"], "d_ll_hi": dl["hi"], "d_ll_rel": dl["rel"],
                          "d_ll_p": dl["p_boot"], "d_brier": db["delta"], "d_brier_lo": db["lo"], "d_brier_hi": db["hi"]})
            rows.append(r)
    return pd.DataFrame(rows)
