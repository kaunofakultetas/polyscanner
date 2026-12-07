############################################################
#  [*] calibration/calib_lib — shared helpers of the study
#
#  Paths, the time split, price bins and the statistics
#  every calibration script needs: event-clustered means
#  with CIs, a Poisson bootstrap over events for ratio
#  statistics (ECE), and the logistic recalibration fit
#  (calibration slope / intercept) with clustered errors.
#
#  Pipeline: 01_build_tape.py (the one tape scan) →
#  02_build_snapshots.py → 02c_point_prices.py build the
#  caches (02b_check_snapshots.py verifies them against
#  trades_v); 03_calibration.py, 04_bias.py, 05_strategy.py
#  and 05b_execution.py read them through load_panel;
#  07_summary.py and 06_charts.py read only results/.
#
#  Clustering unit is the EVENT (event_id; a market with no
#  event is its own cluster): outcomes of the markets of one
#  neg-risk event are mechanically dependent (exactly one
#  "Yes" wins), so market-level clustering would overstate
#  precision there.
############################################################


import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/common")
import research_common
from research_common import connect, CUTOVER_EPOCH

# this study never reads the shared wallet_market cache, and
# connect() fails on a half-written one (while the shared
# build runs) — point it at nothing so it is not registered
research_common.WALLET_MARKET_PATH = "/nonexistent/wallet_market.parquet"

STUDY = "/research/calibration"

# CALIB_CACHE / CALIB_MAX_BLOCK: smoke-test mode — a separate
# cache dir and a block cap on the one tape scan
CACHE = os.environ.get("CALIB_CACHE", f"{STUDY}/cache")
MAX_BLOCK = int(os.environ.get("CALIB_MAX_BLOCK", "0"))
RESULTS = os.environ.get("CALIB_RESULTS", f"{STUDY}/results")

# the per-(market, second) maker tape, hash-bucketed by market
TAPE_DIR = f"{CACHE}/tape"
N_BUCKETS = 32

MARKETS_PATH = f"{CACHE}/markets.parquet"
SNAPSHOTS_PATH = f"{CACHE}/snapshots.parquet"
PRICEBINS_PATH = f"{CACHE}/pricebins.parquet"
POINTS_PATH = f"{CACHE}/points.parquet"

# rules are chosen only on markets resolved before this,
# then tested once on decisions from here to the cutover
SPLIT_EPOCH = 1751328000  # 2025-07-01 00:00 UTC

# The sample's right edge. markets.parquet's resolutions stop
# before the tape does: ≥ 97% of markets whose last trade is
# in a week up to 2026-04-06 are resolved, 34% for the week of
# 04-13 and 0% after — resolving later than the catalog
# snapshot, not unresolvable. Keeping those weeks would keep
# only the fast resolvers, so markets whose last trade is at
# or after RESOLUTION_EDGE are dropped. It also covers the
# tape end (a last trade near the cutover may just be where
# the tape stops), which alone would need cutover - 3 days.
RESOLUTION_EDGE = 1776038400  # 2026-04-13 00:00 UTC
CENSOR_EPOCH = min(CUTOVER_EPOCH - 3 * 86400, RESOLUTION_EDGE)

# calibration bins: 5c wide in the body, finer in the tails
# where the favorite-longshot action is
PRICE_EDGES = np.array([0, .01, .02, .05, .10, .15, .20, .25, .30, .35, .40, .45, .50,
                        .55, .60, .65, .70, .75, .80, .85, .90, .95, .98, .99, 1.0000001])

# every price is clipped here before logit / log-loss
P_CLIP = 0.001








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

def open_con():
    os.makedirs(f"{CACHE}/tmp", exist_ok=True)
    return connect(threads=2, memory="8GB", temp=f"{CACHE}/tmp")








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
#   - 03_calibration.py, 04_bias.py, 05_strategy.py,
#     05b_execution.py, 07_summary.py
############################################################

def save(df, name, echo=True):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=False)
    if echo:
        with pd.option_context("display.width", 250, "display.max_columns", 40, "display.max_rows", 400):
            print(f"\n== {name} ({len(df)} rows)")
            print(df.round(4).to_string(index=False))








############################################################
# load_panel
############################################################
#
# Snapshot rows of the given anchors joined to their market
# (and to points.parquet when it exists), restricted to
# resolved markets whose last trade is before CENSOR_EPOCH
# (the 2026-04-13 resolution edge), with the derived columns
# every analysis uses:
#
#   p_vwap  — maker VWAP of p1 over the pre window [t-w, t)
#             (NaN when nothing traded in it)
#   p       — p_vwap, else the last fill before t
#   p_mid   — (ask VWAP + bid VWAP) / 2 of the pre window, only
#             when takers traded both ways in it: a bounce-free
#             mid proxy (a single fill sits at the bid or the
#             ask, and that noise flattens calibration slopes)
#   p_pit   — point-in-time mid: (last ask fill + last bid
#             fill before t) / 2, same rows as p_mid (both
#             inside the window); free of the time-averaging
#             that makes window prices look under-confident
#             (02c_point_prices.py). NaN without points.parquet
#   stale   — seconds from the last fill before t to t
#   y       — win1 (1.0 = token1 won)
#   group   — category; crypto_updown split by the study's
#             window label ud_h ("updown_15m", "updown_1h",
#             "updown_1d", "updown_other")
#   cluster — event_id (condition_id when there is none), as
#             integer codes
#   atype   — answer labels: yes_no / up_down / over_under /
#             other (team or candidate names)
#
# Used by:
#   - 03_calibration.py, 04_bias.py, 05_strategy.py (and
#     05b_execution.py through 05_strategy.load_trades)
############################################################

def load_panel(con, anchors, extra_where="TRUE"):
    a = ", ".join(f"'{x}'" for x in anchors)
    pts = os.path.exists(POINTS_PATH)
    df = con.execute(f"""
        SELECT s.*, m.category, m.ud_h, m.ud_sec, m.neg_risk, m.win1 AS y, nullif(m.event_id, '') AS event_id, m.condition_id,
               m.t0, m.t_last, m.end_epoch, m.created_epoch, m.usd AS usd_life, m.n_fills,
               lower(trim(m.answer1)) AS a1, lower(trim(m.answer2)) AS a2
               {", pt.ask_p1, pt.ask_epoch, pt.bid_p1, pt.bid_epoch" if pts else ""}
        FROM read_parquet('{SNAPSHOTS_PATH}') s JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        {f"LEFT JOIN read_parquet('{POINTS_PATH}') pt USING (mkt, anchor)" if pts else ""}
        WHERE m.resolved AND m.t_last < {CENSOR_EPOCH} AND s.anchor IN ({a}) AND ({extra_where})
    """).df()


    # STEP 1: prices — window VWAP, else the last fill; plus
    # the window mid and the point-in-time mid when takers
    # traded both ways in the window
    # ======================================================
    tok = df.pre_tok_a + df.pre_tok_b
    df["p_vwap"] = np.where(tok > 0, (df.pre_pt_a + df.pre_pt_b) / tok.where(tok > 0, 1), np.nan)
    df["p"] = df.p_vwap.fillna(df.last_p1).clip(0, 1)
    df["stale"] = df.t - df.last_epoch
    both = (df.pre_tok_a > 0) & (df.pre_tok_b > 0)
    df["p_mid"] = np.where(both, (df.pre_pt_a / df.pre_tok_a.where(both, 1) + df.pre_pt_b / df.pre_tok_b.where(both, 1)) / 2, np.nan)
    if "ask_p1" in df:
        # the LEFT JOIN yields nullable ints (pd.NA) — compare as floats
        pc = {c: df[c].astype("float64") for c in ("ask_p1", "ask_epoch", "bid_p1", "bid_epoch")}
        fresh = (pc["ask_epoch"] >= df.t - df.w) & (pc["bid_epoch"] >= df.t - df.w)
        df["p_pit"] = np.where(fresh, (pc["ask_p1"] + pc["bid_p1"]) / 2, np.nan)
    else:
        df["p_pit"] = np.nan


    # STEP 2: grouping labels
    # =======================
    df["group"] = np.where(df.category == "crypto_updown", "updown_" + df.ud_h.fillna("other"), df.category)
    # integer codes: every clustered statistic groups on this
    df["cluster"] = pd.factorize(df.event_id.astype("string").fillna(df.condition_id.astype("string")))[0]
    pair = df.a1 + "|" + df.a2
    df["atype"] = np.select([pair == "yes|no", pair == "up|down", pair == "over|under"], ["yes_no", "up_down", "over_under"], "other")
    return df








############################################################
# price_bin
############################################################
#
# Maps prices to the PRICE_EDGES bins; returns the bin index
# and a readable label ("0.05-0.10"). Prices of exactly 1.0
# land in the last bin (the top edge is 1.0000001).
#
# Used by:
#   - 03_calibration.py, 04_bias.py
############################################################

def price_bin(p):
    k = np.clip(np.searchsorted(PRICE_EDGES, np.asarray(p, dtype=float), side="right") - 1, 0, len(PRICE_EDGES) - 2)
    labels = np.array([f"{PRICE_EDGES[i]:.2f}-{min(PRICE_EDGES[i + 1], 1.0):.2f}" for i in range(len(PRICE_EDGES) - 1)])
    return k, labels[k]








############################################################
# period_of
############################################################
#
# Calendar period label of an epoch: 2022-23 (2022 is only
# six weeks of tape), 2024, 2025H1, 2025H2, 2026 (Jan → the
# April 28 cutover). The 2025H1/H2 border is SPLIT_EPOCH.
#
# Used by:
#   - 04_bias.py
############################################################

def period_of(epoch):
    e = np.asarray(epoch, dtype=float)
    cuts = [1704067200, 1735689600, SPLIT_EPOCH, 1767225600]  # 2024-01-01, 2025-01-01, 2025-07-01, 2026-01-01
    names = np.array(["2022-23", "2024", "2025H1", "2025H2", "2026"])
    return names[np.searchsorted(cuts, e, side="right")]








############################################################
# cluster_means
############################################################
#
# Mean of column `y` per group `by` with an event-clustered
# (CR1 sandwich) standard error and a 95% normal CI:
#
#   mean = Σ w·y / Σ w
#   var  = G/(G-1) · Σ_g ( Σ_{i∈g} w_i (y_i - mean) )² / (Σ w)²
#
# `w` is an optional weight column (volume weighting); a
# group with a single cluster gets se = NaN. Returns one row
# per group (sorted by `by`): n, n_clusters, mean, se, lo, hi.
#
# All sums are np.bincount over integer codes (group, and
# group × cluster "pair"), which is ~20× faster than pandas
# group-by + merge on panels of a million rows.
#
# Used by:
#   - 03_calibration.py, 04_bias.py, 05_strategy.py,
#     05b_execution.py
############################################################

def cluster_means(df, by, y, cluster="cluster", w=None):
    by = list(by)
    if len(df) == 0:
        return pd.DataFrame(columns=by + ["n", "n_clusters", "mean", "se", "lo", "hi"])
    yv = df[y].to_numpy(dtype=float)
    wv = df[w].to_numpy(dtype=float) if w else np.ones(len(df))


    # STEP 1: integer codes — group, and (group, cluster) pair
    # ========================================================
    if by:
        grp = df.groupby(by, observed=True, sort=True)
        g = grp.ngroup().to_numpy()
        out = grp.size().reset_index()[by]
    else:
        g = np.zeros(len(df), dtype=np.int64)
        out = pd.DataFrame(index=[0])
    cl = pd.factorize(df[cluster])[0].astype(np.int64)
    pair = pd.factorize(g.astype(np.int64) * (cl.max() + 1) + cl)[0]
    pg = np.zeros(pair.max() + 1, dtype=np.int64)
    pg[pair] = g
    ng = len(out)


    # STEP 2: group totals and the clustered residual sums
    # ====================================================
    SW = np.bincount(g, weights=wv, minlength=ng)
    SWY = np.bincount(g, weights=wv * yv, minlength=ng)
    mean = SWY / SW
    sw_p = np.bincount(pair, weights=wv)
    swy_p = np.bincount(pair, weights=wv * yv)
    rss = np.bincount(pg, weights=(swy_p - sw_p * mean[pg]) ** 2, minlength=ng)
    G = np.bincount(pg, minlength=ng).astype(float)


    # STEP 3: mean, CR1 standard error, normal 95% CI
    # ===============================================
    se = np.where(G > 1, np.sqrt(rss * G / np.maximum(G - 1, 1)) / SW, np.nan)
    out = out.assign(n=np.bincount(g, minlength=ng), n_clusters=G.astype(int), mean=mean, se=se)
    out["lo"] = out["mean"] - 1.96 * out.se
    out["hi"] = out["mean"] + 1.96 * out.se
    return out.reset_index(drop=True)








############################################################
# ece_bootstrap
############################################################
#
# Expected calibration error over PRICE_EDGES bins,
#
#   ECE = Σ_b (n_b / N) · | mean(y)_b - mean(p)_b |,
#
# with a Poisson bootstrap over clusters (each event gets a
# Poisson(1) weight per replicate — the streaming-friendly
# version of resampling events). Works on per-(cluster,bin)
# sums, so 1M markets × 200 replicates stays cheap.
#
# Raw ECE is biased UP by sampling noise (|noise| > 0 even
# when calibrated), badly so in small bins, so the function
# also returns the bootstrap bias-corrected value
# 2·ECE - mean(boot) and the basic-bootstrap interval
# [2·ECE - q97.5, 2·ECE - q2.5] around it.
# Returns (ece, ece_bc, lo, hi).
#
# Used by:
#   - 03_calibration.py
############################################################

def ece_bootstrap(p, y, cluster, reps=200, seed=7):
    k, _ = price_bin(p)
    d = pd.DataFrame({"c": pd.factorize(np.asarray(cluster))[0], "k": k, "p": p, "y": y})
    a = d.groupby(["c", "k"], sort=False).agg(sp=("p", "sum"), sy=("y", "sum"), n=("p", "size")).reset_index()
    ak, ac, asp, asy, an = (a[c].to_numpy() for c in ("k", "c", "sp", "sy", "n"))
    nb = len(PRICE_EDGES) - 1


    # STEP 1: the point estimate
    # ==========================
    def ece_of(wt):
        sp = np.bincount(ak, weights=wt * asp, minlength=nb)
        sy = np.bincount(ak, weights=wt * asy, minlength=nb)
        return np.abs(sy - sp).sum() / (wt * an).sum()

    est = ece_of(np.ones(len(a)))


    # STEP 2: Poisson(1) weights per cluster, per replicate
    # =====================================================
    rng = np.random.default_rng(seed)
    G = ac.max() + 1
    boots = np.array([ece_of(rng.poisson(1.0, G)[ac].astype(float)) for _ in range(reps)])
    return est, 2 * est - boots.mean(), 2 * est - np.percentile(boots, 97.5), 2 * est - np.percentile(boots, 2.5)








############################################################
# recal_fit
############################################################
#
# Logistic recalibration  logit P(y=1) = a + b · logit(p)
# with event-clustered (CR1) covariance. b is the
# calibration slope: b > 1 means prices are too timid
# (favorites underpriced, longshots overpriced — the
# favorite-longshot bias), b < 1 means prices are too
# extreme; a is the tilt toward token1 at p = 0.5 (a < 0:
# answer1 overpriced). A perfectly calibrated price has
# a = 0, b = 1.
#
# Plain Newton-Raphson in numpy: statsmodels 0.14.5 does not
# import under the image's pandas 3 (deprecate_kwarg API
# change), and a 2-parameter logit needs nothing more.
# Returns a dict with a, b, their SEs, and n.
#
# Used by:
#   - 03_calibration.py, 04_bias.py
############################################################

def recal_fit(p, y, cluster):
    y = np.asarray(y, dtype=float)
    if len(y) < 50 or y.min() == y.max():
        return {"a": np.nan, "a_se": np.nan, "b": np.nan, "b_se": np.nan, "n": len(y)}
    pc = np.clip(np.asarray(p, dtype=float), P_CLIP, 1 - P_CLIP)
    X = np.column_stack([np.ones(len(y)), np.log(pc / (1 - pc))])


    # STEP 1: Newton-Raphson from the identity map (a=0, b=1)
    # =======================================================
    # A degenerate slice (every price clipped to the same end,
    # or perfectly separated outcomes) has no finite fit:
    # singular Hessian or runaway coefficients → NaN.
    nan = {"a": np.nan, "a_se": np.nan, "b": np.nan, "b_se": np.nan, "n": len(y)}
    beta = np.array([0.0, 1.0])
    try:
        for _ in range(50):
            mu = 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))
            H = (X * (mu * (1 - mu))[:, None]).T @ X
            step = np.linalg.solve(H, X.T @ (y - mu))
            beta = beta + step
            if np.abs(step).max() < 1e-10:
                break
    except np.linalg.LinAlgError:
        return nan
    if not np.all(np.isfinite(beta)) or np.abs(beta).max() > 50:
        return nan


    # STEP 2: CR1 cluster sandwich around the Hessian
    # ===============================================
    mu = 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))
    H = (X * (mu * (1 - mu))[:, None]).T @ X
    g = pd.factorize(np.asarray(cluster))[0]
    G = g.max() + 1
    s = np.column_stack([np.bincount(g, weights=X[:, j] * (y - mu), minlength=G) for j in range(2)])
    try:
        Hinv = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return nan
    V = Hinv @ (s.T @ s) @ Hinv * G / max(G - 1, 1)
    se = np.sqrt(np.diag(V))
    return {"a": beta[0], "a_se": se[0], "b": beta[1], "b_se": se[1], "n": len(y)}
