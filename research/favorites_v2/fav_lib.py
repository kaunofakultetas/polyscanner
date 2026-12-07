############################################################
#  [*] favorites_v2/fav_lib — shared helpers of the study
#
#  "Is buying the near-certain side profitable after the
#  real fee schedule, at real fills — and what are its
#  capacity and return per day of locked capital?"
#
#  Paths, the period split, the statistics every script
#  needs (event-clustered means and ratio estimators with
#  CIs) and the fee model measured from the V2 chain fills.
#
#  Pipeline: 01_markets.py (study market table) →
#  02_tape.py (per-second maker tape, V1 and V2) →
#  03_fees.py (V2 taker fee schedule) → 04_triggers.py
#  (rule entries at real fills) → 05_design.py (design
#  scan) → 06_test.py (the one pre-registered test run).
#
#  Clustering unit is the EVENT: the catalog event_id, else
#  the neg-risk market id (one neg-risk event = one winner),
#  else — chain-discovered binary markets carry no event —
#  category × resolution hour (markets of one game resolve
#  together), up/down windows by their end time (all assets
#  of one window move together). A second, coarser cluster
#  (category × resolution day) is the conservative check.
############################################################


import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/common")
import research_common
from research_common import connect, CUTOVER_EPOCH

# this study never reads the shared wallet_market cache —
# point it at nothing so connect() does not register it
research_common.WALLET_MARKET_PATH = "/nonexistent/wallet_market.parquet"

STUDY = "/research/favorites_v2"
CACHE = f"{STUDY}/cache"
RESULTS = f"{STUDY}/results"

MARKETS_PATH = f"{CACHE}/markets.parquet"

# per-(market, second) maker tapes, hash-bucketed by market
TAPE_DIR = {"v1": f"{CACHE}/tape_v1", "v2": f"{CACHE}/tape_v2"}
N_BUCKETS = 32

# Periods. DESIGN = the V1 tape + V2 up to DESIGN_END;
# TEST = V2 decisions DESIGN_END → TEST_END on markets
# resolved by RES_EDGE (the markets_v2 export), touched once.
DESIGN_END = 1782864000   # 2026-07-01 00:00 UTC
TEST_END = 1790812800     # 2026-10-01 00:00 UTC
RES_EDGE = 1791648000     # 2026-10-10 16:00 UTC — last resolution in markets_v2

# resolved_at exists only for resolutions from here on (the
# production chain pipeline); earlier lock-ups are proxies
RES_TIME_FROM = 1775088000  # 2026-04-02 00:00 UTC

# the V1 design period is split in two halves for the
# "positive in both halves" bar: before / after 2025-07-01
V1_HALF = 1751328000








############################################################
# open_con
############################################################
#
# The study's DuckDB connection — always inside the shared
# per-study budget (2 threads, 8 GB), spilling to cache/tmp
# with a spill cap (the host disk once nearly filled up with
# research spills).
#
# Used by:
#   - every script of the study
############################################################

def open_con():
    os.makedirs(f"{CACHE}/tmp", exist_ok=True)
    con = connect(threads=2, memory="8GB", temp=f"{CACHE}/tmp")
    con.execute("SET max_temp_directory_size='40GB'")
    con.execute("SET TimeZone = 'UTC'")
    return con








############################################################
# save
############################################################
#
# Writes one results table as results/<name>.csv (rounded to
# 6 decimals to keep the folder small) and echoes it, so the
# console log of a run shows every number of the findings.
#
# Used by:
#   - 03_fees.py, 05_design.py, 06_test.py
############################################################

def save(df, name, echo=True):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=False)
    if echo:
        with pd.option_context("display.width", 250, "display.max_columns", 40, "display.max_rows", 500):
            print(f"\n== {name} ({len(df)} rows)")
            print(df.round(4).to_string(index=False))








############################################################
# cluster_means
############################################################
#
# Mean of column `y` per group `by` with a clustered (CR1
# sandwich) standard error and a 95% normal CI:
#
#   mean = Σ y / n
#   var  = G/(G-1) · Σ_g ( Σ_{i∈g} (y_i - mean) )² / n²
#
# A group with a single cluster gets se = NaN. Returns one
# row per group (sorted by `by`): n, n_clusters, mean, se,
# lo, hi. Sums are np.bincount over integer codes, which is
# much faster than pandas group-by + merge on big panels.
#
# Used by:
#   - 05_design.py, 06_test.py
############################################################

def cluster_means(df, by, y, cluster="cluster"):
    by = list(by)
    if len(df) == 0:
        return pd.DataFrame(columns=by + ["n", "n_clusters", "mean", "se", "lo", "hi"])
    yv = df[y].to_numpy(dtype=float)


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
    N = np.bincount(g, minlength=ng).astype(float)
    mean = np.bincount(g, weights=yv, minlength=ng) / N
    rp = np.bincount(pair, weights=yv - mean[g])
    rss = np.bincount(pg, weights=rp ** 2, minlength=ng)
    G = np.bincount(pg, minlength=ng).astype(float)


    # STEP 3: mean, CR1 standard error, normal 95% CI
    # ===============================================
    se = np.where(G > 1, np.sqrt(rss * G / np.maximum(G - 1, 1)) / N, np.nan)
    out = out.assign(n=N.astype(int), n_clusters=G.astype(int), mean=mean, se=se)
    out["lo"] = out["mean"] - 1.96 * out.se
    out["hi"] = out["mean"] + 1.96 * out.se
    return out.reset_index(drop=True)








############################################################
# cluster_ratio
############################################################
#
# Ratio estimator R = Σ y / Σ x per group (return per day of
# locked capital: Σ net PnL / Σ capital-days) with a
# clustered delta-method SE — the residuals e = y - R·x are
# summed per cluster:
#
#   var(R) = G/(G-1) · Σ_g ( Σ_{i∈g} e_i )² / (Σ x)²
#
# Returns one row per group: n, n_clusters, ratio, se, lo,
# hi.
#
# Used by:
#   - 05_design.py, 06_test.py
############################################################

def cluster_ratio(df, by, y, x, cluster="cluster"):
    by = list(by)
    if len(df) == 0:
        return pd.DataFrame(columns=by + ["n", "n_clusters", "ratio", "se", "lo", "hi"])
    yv = df[y].to_numpy(dtype=float)
    xv = df[x].to_numpy(dtype=float)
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
    SX = np.bincount(g, weights=xv, minlength=ng)
    R = np.bincount(g, weights=yv, minlength=ng) / SX
    ep = np.bincount(pair, weights=yv - R[g] * xv)
    rss = np.bincount(pg, weights=ep ** 2, minlength=ng)
    G = np.bincount(pg, minlength=ng).astype(float)
    se = np.where(G > 1, np.sqrt(rss * G / np.maximum(G - 1, 1)) / SX, np.nan)
    out = out.assign(n=np.bincount(g, minlength=ng), n_clusters=G.astype(int), ratio=R, se=se)
    out["lo"] = out.ratio - 1.96 * out.se
    out["hi"] = out.ratio + 1.96 * out.se
    return out.reset_index(drop=True)
