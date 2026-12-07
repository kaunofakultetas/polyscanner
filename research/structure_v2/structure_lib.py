############################################################
#  [*] structure_v2/structure_lib — shared helpers of the study
#
#  Paths, the design / test split, the per-study DuckDB
#  budget and the statistics every script needs: event-
#  clustered means with CIs and a results writer.
#
#  The question of the study: are there STRUCTURAL
#  mispricings — between related markets (neg-risk sets,
#  nested date / strike / line ladders) or in a market's
#  early life — large enough to trade after the fee on
#  every leg and a realistic, delayed execution?
#
#  Pipeline (each script reads only what earlier ones
#  wrote; run_all.sh runs it end to end):
#    01_markets.py        — market dictionary (V1 catalog +
#                           markets_v2), neg-risk set keys
#    02_tape.py           — compact maker tape per (market,
#                           second), V1 from trades_v, V2
#                           from trades_v2
#    03_fees.py           — the V2 taker fee schedule
#    04_families.py       — nested ladders from questions
#    05_group_tape.py     — the tape re-bucketed by set /
#                           family
#    06_sets.py, 07_…     — Q1 engine and tables
#    08_ladders.py, 09_…  — Q2 engine and tables
#    10_early_tape.py, 11_early.py — Q3
#    12_arbitrageurs.py   — Q1 who trades sets
#    13_test.py           — the one pre-registered test
#  fees_lib.py turns 03's schedule into a fee per token.
#
#  Clustering unit is the EVENT: the neg-risk set for
#  set-level statistics, the family for ladders, and for
#  single markets event_id, else the neg-risk set, else
#  (category, resolution day) — V2 chain-only markets carry
#  no event, so their same-day markets share a cluster.
#
#  Time split (every rule is chosen on DESIGN only, then
#  evaluated once on TEST):
#    DESIGN — the V1 tape (2022-11-21 → 2026-04-28) and the
#             V2 tape up to 2026-07-01
#    TEST   — V2 decisions 2026-07-01 → 2026-10-01, on
#             markets resolved by 2026-10-10 (the export)
############################################################


import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/common")
import research_common
from research_common import connect, CUTOVER_EPOCH

# this study never reads the shared wallet_market cache
# through the view (it reads the parquet directly when it
# needs it) — keep connect() from registering it
research_common.WALLET_MARKET_PATH = "/nonexistent/wallet_market.parquet"
WALLET_MARKET_FILE = "/research/common/cache/wallet_market.parquet"

STUDY = "/research/structure_v2"
CACHE = os.environ.get("STRUCT_CACHE", f"{STUDY}/cache")
RESULTS = os.environ.get("STRUCT_RESULTS", f"{STUDY}/results")

MARKETS_PATH = f"{CACHE}/markets.parquet"
FEES_PATH = f"{CACHE}/fee_schedule.parquet"
FAMILIES_PATH = f"{CACHE}/families.parquet"

# the per-(market, second) maker tape, one folder per era,
# hash-bucketed by market (mkt % N_BUCKETS)
N_BUCKETS = 32


# the V2 switch: V1 fills end just before, V2 starts at
# block 86,128,697 (2026-04-28 11:57 UTC)
V2_START = 1777377420

# design / test split (UTC epochs)
TEST_START = 1782864000     # 2026-07-01
TEST_END = 1790812800       # 2026-10-01
RESOLVE_BY = 1791590400     # 2026-10-10: the V2 export's resolutions

# the V1 catalog's resolution edge (calibration FINDINGS
# §1): markets whose last V1 fill is later may resolve
# after the catalog snapshot — their win1 then comes from
# markets_v2 (chain), which covers them
V1_RESOLUTION_EDGE = 1776038400  # 2026-04-13








############################################################
# open_con
############################################################
#
# The study's DuckDB connection — always inside the shared
# per-study budget (2 threads, 8 GB), spilling to cache/tmp,
# UTC session time zone (every epoch / date_trunc in the
# study is UTC).
#
# Used by:
#   - every script of the study
############################################################

def open_con(threads=2, memory="8GB"):
    os.makedirs(f"{CACHE}/tmp", exist_ok=True)
    con = connect(threads=threads, memory=memory, temp=f"{CACHE}/tmp")
    con.execute("SET TimeZone = 'UTC'")
    con.execute("SET max_temp_directory_size = '10GB'")
    return con








############################################################
# tape_dir
############################################################
#
# The compact maker tape folder of an era (02_tape.py).
#
# Used by:
#   - 02_tape.py, 05_group_tape.py, 10_early_tape.py
############################################################

def tape_dir(era):
    return f"{CACHE}/tape_{era}"








############################################################
# stats_rel
############################################################
#
# An era's per-market tape stats (02_tape.py) as a SQL
# relation — an empty one with the same columns before that
# era's tape is built, so joins against it still run.
#
# Used by:
#   - 06_sets.py, 08_ladders.py
############################################################

def stats_rel(era):
    path = f"{CACHE}/tape_stats_{era}.parquet"
    if os.path.exists(path):
        return f"read_parquet('{path}')"
    return "(SELECT NULL::INTEGER AS mkt, NULL::BIGINT AS t0, NULL::BIGINT AS t_last, NULL::DOUBLE AS p_last WHERE false)"








############################################################
# log
############################################################
#
# Timestamped progress line, flushed (docker logs buffer
# otherwise).
#
# Used by:
#   - every script of the study
############################################################

def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)








############################################################
# save
############################################################
#
# Writes one results table as results/<name>.csv (rounded to
# 6 decimals to keep the folder small) and echoes it, so the
# console log of a run shows every number that lands in the
# findings.
#
# Used by:
#   - every analysis script of the study
############################################################

def save(df, name, echo=True, max_rows=200):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=False)
    if echo:
        with pd.option_context("display.width", 250, "display.max_columns", 50, "display.max_rows", max_rows,
                               "display.max_colwidth", 60):
            print(f"\n== {name} ({len(df)} rows)")
            print(df.head(max_rows).round(4).to_string(index=False), flush=True)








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
# `w` is an optional weight column (a $-weighted mean is a
# return per $ staked); a group with a single cluster gets
# se = NaN. Returns one row per group (sorted by `by`): n,
# n_clusters, mean, se, lo, hi. Same estimator as the
# calibration study's, so CIs are comparable.
#
# Used by:
#   - every analysis script of the study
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
# recal_fit
############################################################
#
# Logistic recalibration  logit P(y=1) = a + b · logit(p)
# with event-clustered (CR1) covariance — the calibration
# study's estimator (calibration/calib_lib.py), so slopes
# are comparable. b > 1: prices too timid (favorite-longshot
# bias); a < 0: token1 overpriced at p = 0.5. Plain Newton-
# Raphson (statsmodels does not import under the image's
# pandas 3). Returns a dict with a, b, their SEs, and n.
#
# Used by:
#   - 11_early.py
############################################################

def recal_fit(p, y, cluster, clip=0.001):
    y = np.asarray(y, dtype=float)
    nan = {"a": np.nan, "a_se": np.nan, "b": np.nan, "b_se": np.nan, "n": len(y)}
    if len(y) < 50 or y.min() == y.max():
        return nan
    pc = np.clip(np.asarray(p, dtype=float), clip, 1 - clip)
    X = np.column_stack([np.ones(len(y)), np.log(pc / (1 - pc))])


    # STEP 1: Newton-Raphson from the identity map (a=0, b=1)
    # =======================================================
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
