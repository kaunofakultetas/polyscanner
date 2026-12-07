############################################################
#  [*] traders_common — shared helpers of the traders study
#
#  "Who trades on Polymarket?" — paths, time splits, the
#  compact tape encoding and the small statistics helpers
#  every script of the study needs. Pipeline:
#
#    01_build_tape.py      — wallet/market dictionaries and
#                            the compact int tape, bucketed
#                            by wallet (cache/tape/)
#    02_wallet_tables.py   — per (wallet, market) table and
#                            per-wallet activity profile
#    03_wallet_features.py — the wallet feature table
#    04_segments.py        — archetypes + clustering + PnL
#    05_counterparty.py    — who profits from whom
#    06_markouts.py        — markouts and informedness
#    07_insiders.py        — insider / anomaly patterns
#    08_lifecycle.py       — cohorts, churn, concentration
#
#  The compact tape is trades_v re-keyed to dense ints: wid
#  (wallet id, 0 = oldest first trade), mid (the gamma
#  market id, markets_v.market_id::INT), epoch, flags, usd,
#  tok, p1. `flags` packs the view's string columns:
#
#    bit 0 (1) — role = 'maker'
#    bit 1 (2) — direction = 'BUY'
#    bit 2 (4) — side = 'token1'
#    bit 3 (8) — long1 = +1
#
#  The SQL macros registered by study_connect() rebuild the
#  view's PnL legs (cash, tok1) from these bits with the
#  exact CASE logic of research_common.trades_v.
############################################################


import os
import sys

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

sys.path.insert(0, "/research/common")
from research_common import connect, CUTOVER_EPOCH, CUTOVER_BLOCK  # noqa: E402,F401

STUDY = "/research/traders"

# TRADERS_CACHE / TRADERS_RESULTS / TRADERS_BLOCKS: smoke-test
# mode — a separate cache and results folder and a block
# window "lo,hi" on the one tape pass (01_build_tape.py)
CACHE = os.environ.get("TRADERS_CACHE", f"{STUDY}/cache")
RESULTS = os.environ.get("TRADERS_RESULTS", f"{STUDY}/results")
BLOCK_WINDOW = os.environ.get("TRADERS_BLOCKS")
TMP = f"{CACHE}/tmp"

# hard cap on DuckDB's spill in TMP (the coordinator's
# disk rule: 4 GB, the whole cache under 8 GB)
MAX_SPILL = os.environ.get("TRADERS_MAX_SPILL", "4GB")

WALLETS_PATH = f"{CACHE}/wallets.parquet"
MARKETS_PATH = f"{CACHE}/markets.parquet"
TAPE_DIR = f"{CACHE}/tape"
MTAPE_DIR = f"{CACHE}/mtape"
WM_DIR = f"{CACHE}/wm"
ACTIVITY_PATH = f"{CACHE}/wallet_activity.parquet"
WALLET_MONTH_PATH = f"{CACHE}/wallet_month.parquet"
FIRST30_PATH = f"{CACHE}/wallet_first30.parquet"
EPISODES_DIR = f"{CACHE}/insider"
FEATURES_PATH = f"{CACHE}/wallet_features.parquet"
ARCHETYPES_PATH = f"{CACHE}/wallet_archetypes.parquet"
BARS_DIR = f"{CACHE}/bars"
MARKOUTS_DIR = f"{CACHE}/markouts"

# wallets are spread over this many tape buckets (wid % N)
N_BUCKETS = 32

# markets are spread over this many market-tape buckets
# (mid % N)
N_MB = 16

# Time splits. Scores are designed on data before
# SPLIT_EPOCH and validated after it; the insider rule is
# tuned before DESIGN_END, checked on DESIGN_END → SPLIT
# and touched once on SPLIT → cutover (the env overrides
# exist for smoke tests on a short block window only)
DESIGN_END = int(os.environ.get("TRADERS_DESIGN_END", 1751328000))  # 2025-07-01 00:00 UTC
SPLIT_EPOCH = int(os.environ.get("TRADERS_SPLIT_EPOCH", 1767225600))  # 2026-01-01 00:00 UTC
TAPE_END = CUTOVER_EPOCH

# the last trade of a market this close to the tape end may
# just be the tape ending, not the market closing
CENSOR_EPOCH = CUTOVER_EPOCH - 3 * 86400

# Entry episodes (02 extracts them, 07 analyses them): a
# wallet's BUY fills of one token within EPISODE_S of its
# first buy of that token; kept when the VWAP paid is at
# most EP_MAX_Q and the stake at least EP_MIN_STAKE; the
# running stake is timed at each SIGNALS threshold
EPISODE_S = 86400
EP_MAX_Q = 0.5
EP_MIN_STAKE = 50
SIGNALS = [1000, 5000]

# a wallet's first FIRST_S seconds (08's churn analysis)
FIRST_S = 30 * 86400

# category groups kept apart everywhere (brief rule 6)
UPDOWN = "crypto_updown"
CATEGORIES = ["sports", "crypto_updown", "crypto_other", "weather", "politics", "culture", "economics", "other"]

# the flag bits of the compact tape
F_MAKER, F_BUY, F_TOK1, F_LONG1 = 1, 2, 4, 8








############################################################
# study_connect
############################################################
#
# The study's DuckDB connection inside the shared per-study
# budget (2 threads, 8 GB — the brief's hard cap), spilling
# to cache/tmp, with the compact-tape macros registered:
#
#   is_maker(f), is_buy(f), is_tok1(f) — booleans
#   long1(f)                           — +1 / -1
#   cash(f, usd, tok), tok1(f, tok)    — the PnL legs,
#                                        same CASEs as
#                                        trades_v
#
# Used by:
#   - every numbered script of this study
############################################################

def study_connect(threads=int(os.environ.get("TRADERS_THREADS", 2)), memory="8GB"):
    os.makedirs(RESULTS, exist_ok=True)
    # numpy / scikit-learn / statsmodels thread pools obey
    # the same cap (run.sh also sets OMP/BLAS env vars)
    threadpool_limits(limits=threads)
    con = connect(threads=threads, memory=memory, temp=TMP)
    # month / day bucketing of to_timestamp() must be UTC
    con.execute("SET TimeZone = 'UTC'")
    # the host disk is shared with the production database:
    # a query that would spill more than this fails instead
    con.execute(f"SET max_temp_directory_size = '{MAX_SPILL}'")
    con.execute(f"CREATE OR REPLACE MACRO is_maker(f) AS (f & {F_MAKER}) <> 0")
    con.execute(f"CREATE OR REPLACE MACRO is_buy(f) AS (f & {F_BUY}) <> 0")
    con.execute(f"CREATE OR REPLACE MACRO is_tok1(f) AS (f & {F_TOK1}) <> 0")
    con.execute(f"CREATE OR REPLACE MACRO long1(f) AS CASE WHEN (f & {F_LONG1}) <> 0 THEN 1 ELSE -1 END")
    con.execute("""
        CREATE OR REPLACE MACRO cash(f, usd, tok) AS
            CASE WHEN is_tok1(f)
                 THEN CASE WHEN is_buy(f) THEN -usd ELSE usd END
                 ELSE CASE WHEN is_buy(f) THEN tok - usd ELSE usd - tok END
            END
    """)
    con.execute("CREATE OR REPLACE MACRO tok1(f, tok) AS long1(f) * tok")
    return con








############################################################
# window_sql
############################################################
#
# The smoke-test block filter on a trades_v alias — TRUE in
# a normal run, "alias.block >= lo AND alias.block < hi"
# when TRADERS_BLOCKS="lo,hi" is set (block is the view's
# uncast column, so parquet row groups are pruned).
#
# Used by:
#   - 01_build_tape.py (build_tape, check)
############################################################

def window_sql(alias):
    if not BLOCK_WINDOW:
        return "TRUE"
    lo, hi = (int(x) for x in BLOCK_WINDOW.split(","))
    return f"{alias}.block >= {lo} AND {alias}.block < {hi}"








############################################################
# tape_path
############################################################
#
# Glob of the compact tape: one bucket (wid % N_BUCKETS) or
# all of them. 01_build_tape.py writes the hive layout
# tape/bucket=<k>/*.parquet.
#
# Used by:
#   - 02_wallet_tables.py, 06_markouts.py, 07_insiders.py
############################################################

def tape_path(bucket=None):
    if bucket is None:
        return f"{TAPE_DIR}/*/*.parquet"
    return f"{TAPE_DIR}/bucket={bucket}/*.parquet"








############################################################
# mtape_path
############################################################
#
# Glob of the market-bucketed copy of the compact tape
# (mid % N_MB): one bucket or all of them. Same columns as
# the wallet-bucketed tape; 01_build_tape.py writes the hive
# layout mtape/mb=<k>/*.parquet.
#
# Used by:
#   - 01_build_tape.py (check), 05_counterparty.py,
#     06_markouts.py, 07_insiders.py, 08_lifecycle.py
############################################################

def mtape_path(bucket=None):
    if bucket is None:
        return f"{MTAPE_DIR}/*/*.parquet"
    return f"{MTAPE_DIR}/mb={bucket}/*.parquet"








############################################################
# wm_path
############################################################
#
# Glob of the per-(wallet, market) table written by
# 02_wallet_tables.py, one file per wallet bucket.
#
# Used by:
#   - 03_wallet_features.py, 04_segments.py, 07_insiders.py,
#     08_lifecycle.py
############################################################

def wm_path(bucket=None):
    if bucket is None:
        return f"{WM_DIR}/*.parquet"
    return f"{WM_DIR}/wm_{bucket:02d}.parquet"








############################################################
# save
############################################################
#
# Writes one results table as results/<name>.csv (floats
# rounded to 6 decimals to keep the folder small) and echoes
# it, so the console log of a run shows every number that
# lands in FINDINGS.md.
#
# Used by:
#   - every numbered script of this study
############################################################

def save(df, name, echo=True, index=False):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=index)
    if echo:
        with pd.option_context("display.width", 250, "display.max_columns", 60, "display.max_rows", 500):
            print(f"\n== {name} ({len(df)} rows)", flush=True)
            print(df.round(4).to_string(index=index), flush=True)








############################################################
# log
############################################################
#
# Timestamped progress line, flushed at once so a monitor
# tailing the container output sees it immediately.
#
# Used by:
#   - every numbered script of this study
############################################################

def log(msg):
    print(f"[{pd.Timestamp.now(tz='UTC'):%H:%M:%S}] {msg}", flush=True)








############################################################
# cluster_bootstrap
############################################################
#
# Percentile bootstrap CI of a ratio statistic
# sum(num) / sum(den) with resampling over CLUSTERS (market
# or event ids), done as a Poisson(1) bootstrap on the
# cluster totals so it stays cheap for millions of rows:
# each replicate reweights every cluster by an independent
# Poisson(1) draw. Returns (point, lo, hi).
#
# Used by:
#   - 04_segments.py, 06_markouts.py, 07_insiders.py,
#     08_lifecycle.py
############################################################

def cluster_bootstrap(num, den, cluster, n_boot=400, alpha=0.05, seed=7):
    frame = pd.DataFrame({"num": np.asarray(num, float), "den": np.asarray(den, float), "c": np.asarray(cluster)})
    g = frame.groupby("c", sort=False)[["num", "den"]].sum()
    n, d = g["num"].to_numpy(), g["den"].to_numpy()
    point = n.sum() / d.sum() if d.sum() else np.nan
    if len(g) < 2:
        return point, np.nan, np.nan
    rng = np.random.default_rng(seed)
    reps = np.empty(n_boot)
    for i in range(n_boot):
        w = rng.poisson(1.0, len(g))
        dd = (w * d).sum()
        reps[i] = (w * n).sum() / dd if dd else np.nan
    lo, hi = np.nanpercentile(reps, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return point, lo, hi








############################################################
# gini
############################################################
#
# Gini coefficient of a non-negative array (0 = everyone
# equal, 1 = one holder has everything).
#
# Used by:
#   - 08_lifecycle.py
############################################################

def gini(x):
    x = np.sort(np.asarray(x, float))
    if len(x) == 0 or x[-1] <= 0:
        return np.nan
    n = len(x)
    cum = np.cumsum(x)
    return (n + 1 - 2 * (cum / cum[-1]).sum()) / n
