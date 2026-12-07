############################################################
#  [*] skill_common — shared helpers of the skill study
#
#  Paths, the walk-forward calendar and the small numeric
#  helpers every script of research/skill needs. The
#  pipeline, in order:
#
#    00_explore.py      — sizes and sanity facts
#    01_markets.py      — one row per market (resolution
#                         proxy = last trade) → cache/markets
#    02_wallet_month.py — trade-level pass: one row per
#                         (wallet, market, trade month) with
#                         maker/taker PnL legs → cache/wmm/
#    03_wm.py           — lifetime (wallet, market) rows of
#                         resolved markets → cache/wm_p*
#    04_distribution.py — Q1 outcomes, concentration
#    05_luck.py         — Q2 skill vs luck (nulls, FDR)
#    06a_windows.py     — walk-forward prior / next tables
#    06b_walkforward.py — Q3 out-of-sample score horse race
#    07_mm.py           — Q4 market makers vs forecasters
#    08_category.py     — Q5 category specialization
#    09_export.py       — Q6 production score, top wallets
#
#  wf_lib.py holds the scores and bootstrap machinery the
#  walk-forward scripts share.
#
#  Time is integer epoch SECONDS (UTC). A market "resolves"
#  (for no-lookahead purposes) at its LAST TRADE on the tape;
#  a score as of time T may only use markets whose last
#  trade is < T.
############################################################


import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/common")
from research_common import connect, CUTOVER_EPOCH  # noqa: E402,F401

STUDY = "/research/skill"

# SKILL_CACHE / SKILL_RESULTS redirect a whole run (e.g. a
# smoke test of the pipeline on the first months only)
CACHE = os.environ.get("SKILL_CACHE", f"{STUDY}/cache")
RESULTS = os.environ.get("SKILL_RESULTS", f"{STUDY}/results")
MARKETS_PATH = f"{CACHE}/markets.parquet"
WMM_DIR = f"{CACHE}/wmm"
WM_GLOB = f"{CACHE}/wm_p*.parquet"
WALLET_MARKET_PATH = "/research/common/cache/wallet_market.parquet"

# 03_wm.py writes both universes into the same partition
# files; this code tells them apart
UNI_CODE = {"rest": 0, "updown": 1}

# Tape starts 2022-11-21; the V1 era ends at the cutover
TAPE_START = 1669000000
TAPE_END = CUTOVER_EPOCH

# The market snapshot's resolutions stop at ~2026-04-16:
# no market whose last trade is later is resolved in it
# (98–100% of markets ending before 04-13 are). So the
# last window is effectively 2026-04-01 → 04-16, and every
# outcome is measured on markets resolved by then.
RES_SNAPSHOT_END = 1776297600  # 2026-04-16 00:00 UTC

# Walk-forward calendar: quarter starts (UTC). Window k is
# [WINDOWS[k], WINDOWS[k+1]); the last one is cut at the
# cutover (2026-04-28), so 2026Q2 is a stub (see above).
WINDOWS = [
    ("2023Q1", 1672531200), ("2023Q2", 1680307200), ("2023Q3", 1688169600), ("2023Q4", 1696118400),
    ("2024Q1", 1704067200), ("2024Q2", 1711929600), ("2024Q3", 1719792000), ("2024Q4", 1727740800),
    ("2025Q1", 1735689600), ("2025Q2", 1743465600), ("2025Q3", 1751328000), ("2025Q4", 1759276800),
    ("2026Q1", 1767225600), ("2026Q2", 1775001600),
]
WINDOW_END = CUTOVER_EPOCH

# Final hold-out: every variant is chosen on windows
# starting before HOLDOUT_START, then scored ONCE on
# 2026Q1 + the 2026Q2 stub
HOLDOUT_START = 1767225600  # 2026-01-01

# The two universes are never pooled (brief rule 6)
UNIVERSES = ("updown", "rest")








############################################################
# study_connect
############################################################
#
# The shared DuckDB connection with this study's budget
# (2 threads / 8GB, the brief's hard cap) spilling to
# cache/tmp, plus a `skill_markets` view over the market
# table once 01_markets.py has built it.
#
# Used by:
#   - every numbered script of this study
############################################################

def study_connect():
    os.makedirs(RESULTS, exist_ok=True)
    con = connect(threads=2, memory="8GB", temp=f"{CACHE}/tmp")
    if os.path.exists(MARKETS_PATH):
        con.execute(f"CREATE OR REPLACE VIEW skill_markets AS SELECT * FROM read_parquet('{MARKETS_PATH}')")
    if os.path.isdir(WMM_DIR) and os.listdir(WMM_DIR):
        con.execute(f"CREATE OR REPLACE VIEW wmm AS SELECT * FROM read_parquet('{WMM_DIR}/*.parquet')")
    return con








############################################################
# wm_sql
############################################################
#
# SQL subquery over one universe's lifetime (wallet,
# market) rows (03_wm.py's partition files, t_res-sorted
# across files). Filters on t_res pushed through it still
# prune row groups.
#
# Used by:
#   - 03_wm.py, 04_distribution.py, 05_luck.py,
#     06a_windows.py
############################################################

def wm_sql(uni):
    return f"(SELECT * FROM read_parquet('{WM_GLOB}') WHERE uni = {UNI_CODE[uni]})"








############################################################
# window_of
############################################################
#
# Maps epoch seconds (scalar or array) to the index of the
# walk-forward window containing them: -1 before 2023Q1,
# len(WINDOWS)-1 for the 2026Q2 stub and anything later.
#
# Used by:
#   - 05_walkforward.py, 06_mm_vs_forecasters.py,
#     07_category.py
############################################################

def window_of(epoch):
    starts = np.array([s for _, s in WINDOWS])
    return np.searchsorted(starts, np.asarray(epoch), side="right") - 1








############################################################
# save_csv
############################################################
#
# Writes a result table to results/<name>.csv and echoes it
# (floats rounded for the log only — the CSV keeps full
# precision) so every run leaves a readable transcript.
#
# Used by:
#   - every numbered script of this study
############################################################

def save_csv(df, name, show=40):
    path = f"{RESULTS}/{name}.csv"
    df.to_csv(path, index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 40, "display.max_rows", show):
        print(f"\n== {name} ({len(df)} rows) → {path}")
        print(df.head(show).round(4).to_string(index=False))








############################################################
# cluster_bootstrap_ci
############################################################
#
# Percentile CI of a ratio statistic sum(num)/sum(den) (or
# a plain mean when den is None) under a bootstrap over
# CLUSTERS: each cluster (a market or an event) is one
# resampling unit, drawn with Poisson(1) weights, so
# correlated outcomes inside a cluster move together.
# Inputs are per-row arrays plus the row's cluster code.
#
# Used by:
#   - 03_distribution.py, 05_walkforward.py,
#     06_mm_vs_forecasters.py, 07_category.py, 08_export.py
############################################################

def cluster_bootstrap_ci(num, clusters, den=None, n_boot=500, alpha=0.05, seed=7):
    num = np.asarray(num, dtype=float)
    codes, inv = np.unique(np.asarray(clusters), return_inverse=True)
    num_c = np.bincount(inv, weights=num, minlength=len(codes))
    den_c = np.bincount(inv, weights=np.ones_like(num) if den is None else np.asarray(den, dtype=float), minlength=len(codes))
    point = num_c.sum() / den_c.sum()

    rng = np.random.default_rng(seed)
    stats = np.empty(n_boot)
    for b in range(n_boot):
        w = rng.poisson(1.0, len(codes))
        stats[b] = (w @ num_c) / max(w @ den_c, 1e-12)
    lo, hi = np.quantile(stats, [alpha / 2, 1 - alpha / 2])
    return point, lo, hi
