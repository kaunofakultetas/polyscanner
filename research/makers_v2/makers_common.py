############################################################
#  [*] makers_v2/makers_common — shared helpers
#
#  "Where does providing liquidity (resting limit orders,
#  the maker side) earn money after adverse selection on
#  Polymarket, how much per $ and per day, and is there a
#  segment where a systematic market maker would be
#  profitable?" Paths, periods, the compact tape encoding,
#  the segment dimensions, the markout references and the
#  clustered statistics every script needs.
#
#  Pipeline (each stage reads the caches of the previous):
#
#    01_markets.py  — study market table: int ids, payoff,
#                     category, event cluster, scheduled
#                     end, the up/down sample flag
#    02_wallets.py  — wallet dictionary (V1 ∪ V2 address →
#                     int id), first-seen time, the V1
#                     archetype as of the switch
#    03_tape.py v1|v2 — the ONE pass per era over the tape:
#                     maker fills (V1 also taker fills) of
#                     the non-updown markets and the up/down
#                     sample, bucketed by market, sorted
#    04_fees.py     — the V2 fee each role paid, design
#                     months (makers ~0, takers θ·(1−p))
#    05_engine.py v1|v2 — per bucket: the reference prices
#                     of every fill second, then the maker
#                     markout cubes, the per-wallet table and
#                     the per-counterparty table; the TEST
#                     window only with MAKERS_TOUCH_TEST=1
#    06_tiers.py    — point-in-time taker tiers per (wallet,
#                     month): informedness t-score + class
#    07_q1.py       — Q1: spread vs adverse selection by
#                     segment and by counterparty (design)
#    08_q2.py       — Q2: who earns it — concentration, top
#                     makers vs the rest, persistence
#    09_q3_design.py — Q3: the systematic maker by segment,
#                     the scan and the candidate rules
#    10_test.py     — the ONE pre-registered test run
#
#  Periods (fill time t):
#
#    design   V1 tape (t < CUTOVER_EPOCH) + V2 to DESIGN_END;
#             horizons censored at DESIGN_END, resolution
#             metrics only for markets resolved before it
#             (no market outcome is shared with the test)
#    test     V2, DESIGN_END <= t < TEST_END, markets
#             resolved by RES_EDGE — touched once
#
#  The compact tape (cache/tape_<era>/b=<k>/*.parquet, k =
#  mid % N_BUCKETS, sorted by mid, epoch): mid, epoch,
#  flags, usd, tok, price (the traded token's), fee (USD,
#  V2), wid (wallet id, 02_wallets) and cwid (V2 maker rows:
#  the TAKER wallet of the match). `flags` packs:
#
#    bit 0 (1) — role = 'maker'
#    bit 1 (2) — direction = 'BUY'
#    bit 2 (4) — side = 'token1'
#    bit 3 (8) — reference only: a fill of the other era
#                (the 2 days around the switch), used for
#                prices and volume, never evaluated
#
#  Maker position convention: a maker fill leaves the maker
#  long1 = ±1 token1-equivalent at p1 (token1 price). The
#  maker is then LONG one token at q = p1 (long1 = +1) or
#  1 − p1 (long1 = −1); "per $" is per $ of that position,
#  q · tok — the same position whether it was booked as a
#  BUY of No or a SELL of Yes (raw notional, the fill's own
#  usd, is kept as usd_raw).
#
#  Event clustering (CIs, distinct-event counts): the
#  catalog event, else the neg-risk market, else category
#  × resolution hour (chain-discovered binary markets carry
#  no event; the markets of one game resolve together);
#  up/down by window end. Category × resolution day is the
#  robustness check.
############################################################


import os
import sys

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

sys.path.insert(0, "/research/common")
from research_common import connect, CUTOVER_EPOCH, CUTOVER_BLOCK, WALLET_MARKET_PATH  # noqa: E402,F401

STUDY = "/research/makers_v2"

# MAKERS_CACHE / MAKERS_RESULTS / MAKERS_BUCKETS:
# smoke-test mode — a separate cache and results folder,
# and a bucket subset ("0,1") for the per-bucket stages
CACHE = os.environ.get("MAKERS_CACHE", f"{STUDY}/cache")
RESULTS = os.environ.get("MAKERS_RESULTS", f"{STUDY}/results")
ONLY_BUCKETS = os.environ.get("MAKERS_BUCKETS")
TMP = f"{CACHE}/tmp"

# hard cap on DuckDB's spill (the host disk is shared with
# the production database and the parallel studies)
MAX_SPILL = os.environ.get("MAKERS_MAX_SPILL", "4GB")

MARKETS_PATH = f"{CACHE}/markets.parquet"
WALLETS_PATH = f"{CACHE}/wallets.parquet"
FEES_PATH = f"{CACHE}/fees.parquet"
TIERS_PATH = f"{CACHE}/tiers.parquet"
TAPE_DIR = {"v1": f"{CACHE}/tape_v1", "v2": f"{CACHE}/tape_v2"}

# engine outputs, one folder per (era, window): cubes A
# (market-state dims) and B (flow dims), the per-(maker,
# market, month, band) wallet table, the takers'
# informedness observations, the V2 counterparty table
OUT_KINDS = ("cube_a", "cube_b", "wallet", "obs", "taker")

# markets are spread over this many tape buckets (mid % N)
N_BUCKETS = 32

# Periods (UTC epochs)
DESIGN_END = 1782864000   # 2026-07-01 00:00 — design ends, test starts
TEST_END = 1790812800     # 2026-10-01 00:00 — last test fill before this
RES_EDGE = 1791648000     # 2026-10-10 16:00 — the markets_v2 / trades_v2 export
V1_HALF = 1751328000      # 2025-07-01 00:00 — V1a / V1b split (stability)

# reference fills kept on each side of a window edge: the
# other era's fills around the switch, the days before the
# test window (pre-fill mids, prior-24h volume)
MARGIN = 2 * 86400

# the up/down universe is sampled: 1 market in UD_SAMPLE
# (hash of the condition id) — its makers face the Binance
# latency race and are always reported separately
UD_SAMPLE = 8
UPDOWN = "crypto_updown"
CATEGORIES = ["sports", "politics", "culture", "economics", "crypto_other", "weather", "other"]

# markout horizons (s) and the freshness of a two-sided mid
# (both the last ask and the last bid fill at most this old)
# (keys are SQL-safe: m1 = +1 min, m5, h1 = +1 h, d1 = +1 day)
HORIZONS = {"m1": 60, "m5": 300, "h1": 3600, "d1": 86400}
FRESH = int(os.environ.get("MAKERS_FRESH", 1800))
OUT_TAG = os.environ.get("MAKERS_OUT_TAG", "")
FRESH_UD = 60

# the flag bits of the compact tape
F_MAKER, F_BUY, F_TOK1, F_REF = 1, 2, 4, 8

# informedness score of a taker (06_tiers): observations
# are (market, month) mean +1h markouts per $; t = mean ·
# √n / √(var + TAU²), scored with ≥ MIN_OBS observations
# and ≥ MIN_FILLS fills
TAU = 0.05
MIN_OBS = 5
MIN_FILLS = 20


# Segment dimensions — bucket edges (left-closed). The
# engine writes the bucket index; labels are for reports.

# q: the price of the token the maker is long after the fill
Q_EDGES = [0.05, 0.10, 0.20, 0.35, 0.50, 0.65, 0.80, 0.90, 0.95, 0.99]
Q_LABELS = ["<.05", ".05-.10", ".10-.20", ".20-.35", ".35-.50", ".50-.65", ".65-.80", ".80-.90", ".90-.95",
            ".95-.99", ">=.99"]

# ttr: seconds to the resolution (ex post): 0 = after it,
# 1..8 by these edges, 9 = unresolved by the period's edge
TTR_EDGES = [60, 600, 3600, 3 * 3600, 86400, 7 * 86400, 30 * 86400]
TTR_LABELS = ["after_res", "<1m", "1-10m", "10m-1h", "1-3h", "3-24h", "1-7d", "7-30d", ">30d", "unresolved"]

# tte: seconds to the SCHEDULED end (ex ante; for sports
# with a catalog end it is the game start, so "after_end"
# = in play): 0 = after it, 1..5, 6 = unknown. Up/down uses
# its own second-scale edges around the window close.
TTE_EDGES = [3600, 6 * 3600, 86400, 7 * 86400]
TTE_LABELS = ["after_end", "0-1h", "1-6h", "6-24h", "1-7d", ">7d", "unknown"]
TTE_EDGES_UD = [30, 60, 120, 300, 900, 3600]
TTE_LABELS_UD = ["after_close", "0-30s", "30-60s", "1-2m", "2-5m", "5-15m", "15-60m", ">1h", "unknown"]

# age: seconds since the market's first fill
AGE_EDGES = [3600, 6 * 3600, 86400, 7 * 86400, 30 * 86400]
AGE_LABELS = ["<1h", "1-6h", "6-24h", "1-7d", "7-30d", ">30d"]

# liq: the market's maker USD over the prior 24 h
LIQ_EDGES = [1e3, 1e4, 1e5, 1e6]
LIQ_LABELS = ["<1k", "1k-10k", "10k-100k", "100k-1M", ">=1M"]

# size: the maker fill's own USD
SIZE_EDGES = [10, 100, 1e3, 1e4]
SIZE_LABELS = ["<10", "10-100", "100-1k", "1k-10k", ">=10k"]

# gap: seconds since the market's previous maker-fill
# second (6 = the first fill)
GAP_EDGES = [3, 10, 60, 600, 3600]
GAP_LABELS = ["<=2s", "3-10s", "10-60s", "1-10m", "10-60m", ">1h", "first"]

# mv: the mid's move over the prior minute, signed for the
# maker (+ = toward the maker's position), cents
MV_EDGES = [-0.02, -0.005, 0.005, 0.02]
MV_LABELS = ["<=-2c", "-2..-0.5c", "flat", "0.5..2c", ">=2c", "n/a"]








############################################################
# study_connect
############################################################
#
# The study's DuckDB connection inside the brief's budget
# (2 threads, 8 GB), spilling to cache/tmp under a hard
# spill cap, UTC timestamps, with the compact-tape macros:
#
#   is_maker(f), is_buy(f), is_tok1(f), is_ref(f) — booleans
#   long1(f)     — +1 = long token1 (BUY token1 / SELL token2)
#   p1(f, price) — the token1-equivalent price
#
# Used by:
#   - every numbered script of this study
############################################################

def study_connect(threads=int(os.environ.get("MAKERS_THREADS", 2)), memory="8GB"):
    os.makedirs(RESULTS, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    # numpy / scipy thread pools obey the same cap
    threadpool_limits(limits=threads)
    con = connect(threads=threads, memory=memory, temp=TMP)
    con.execute("SET TimeZone = 'UTC'")
    con.execute(f"SET max_temp_directory_size = '{MAX_SPILL}'")
    con.execute(f"CREATE OR REPLACE MACRO is_maker(f) AS (f & {F_MAKER}) <> 0")
    con.execute(f"CREATE OR REPLACE MACRO is_buy(f) AS (f & {F_BUY}) <> 0")
    con.execute(f"CREATE OR REPLACE MACRO is_tok1(f) AS (f & {F_TOK1}) <> 0")
    con.execute(f"CREATE OR REPLACE MACRO is_ref(f) AS (f & {F_REF}) <> 0")
    con.execute("CREATE OR REPLACE MACRO long1(f) AS CASE WHEN is_buy(f) = is_tok1(f) THEN 1 ELSE -1 END")
    con.execute("CREATE OR REPLACE MACRO p1(f, price) AS CASE WHEN is_tok1(f) THEN price ELSE 1 - price END")
    return con








############################################################
# buckets
############################################################
#
# The market buckets a per-bucket stage processes: all of
# them, or the MAKERS_BUCKETS smoke-test subset.
#
# Used by:
#   - 03_tape.py, 05_engine.py, 10_test.py
############################################################

def buckets():
    if ONLY_BUCKETS:
        return [int(x) for x in ONLY_BUCKETS.split(",")]
    return list(range(N_BUCKETS))








############################################################
# tape_path
############################################################
#
# One bucket of an era's compact tape (03_tape.py writes
# cache/tape_<era>/b=<k>.parquet, sorted by mid, epoch), or
# the glob of all of them.
#
# Used by:
#   - 03_tape.py, 04_fees.py, 05_engine.py
############################################################

def tape_path(era, bucket=None):
    if bucket is None:
        return f"{TAPE_DIR[era]}/b=*.parquet"
    return f"{TAPE_DIR[era]}/b={bucket}.parquet"








############################################################
# out_dir
############################################################
#
# The folder of one engine output kind for an era and a
# window ("design" / "test"): cache/out_<era>_<window>/
# <kind>/ (consolidated parquet parts inside); MAKERS_OUT_TAG
# suffixes the folder for robustness reruns (e.g. "_f60"
# with MAKERS_FRESH=60).
#
# Used by:
#   - 05_engine.py, 06_tiers.py, 07_q1.py … 10_test.py
############################################################

def out_dir(era, window, kind):
    return f"{CACHE}/out_{era}_{window}{OUT_TAG}/{kind}"








############################################################
# out_glob
############################################################
#
# The read glob of one engine output kind (see out_dir).
#
# Used by:
#   - 06_tiers.py, 07_q1.py … 10_test.py
############################################################

def out_glob(era, window, kind):
    return f"{out_dir(era, window, kind)}/*.parquet"








############################################################
# save
############################################################
#
# Writes one results table as results/<name>.csv (floats
# rounded to 6 decimals to keep the folder small) and echoes
# it, so the console log of a run shows every number that
# lands in the findings.
#
# Used by:
#   - every numbered script of this study
############################################################

def save(df, name, echo=True, index=False, max_rows=200):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=index)
    if echo:
        with pd.option_context("display.width", 260, "display.max_columns", 80, "display.max_rows", max_rows):
            print(f"\n== {name} ({len(df)} rows)", flush=True)
            print(df.head(max_rows).round(5).to_string(index=index), flush=True)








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
# bucket_sql
############################################################
#
# SQL CASE expression that maps `expr` to the index of the
# left-closed bucket among `edges` (0 below the first edge,
# len(edges) at or above the last). NULL stays NULL.
#
# Used by:
#   - 05_engine.py (every segment dimension)
############################################################

def bucket_sql(expr, edges):
    parts = " ".join(f"WHEN {expr} < {e} THEN {i}" for i, e in enumerate(edges))
    return f"(CASE WHEN {expr} IS NULL THEN NULL {parts} ELSE {len(edges)} END)"








############################################################
# ratio_ci
############################################################
#
# Cluster-robust ratio estimate R = Σy / Σx with the
# linearized (delta-method) standard error over clusters:
#
#   var(R) = G/(G−1) · Σ_c (y_c − R·x_c)² / (Σx)²
#
# optionally floored by a null variance per cluster (`v0`,
# the variance Σy would have if every price were fair — it
# keeps a no-loss bucket from claiming a zero SE). Returns
# (R, se, G). Fast enough for scans over thousands of cells;
# reported headline numbers also get cluster_bootstrap.
#
# Used by:
#   - 07_q1.py, 08_q2.py, 09_q3_design.py, 10_test.py
############################################################

def ratio_ci(y, x, cluster, v0=None):
    frame = pd.DataFrame({"y": np.asarray(y, float), "x": np.asarray(x, float), "c": np.asarray(cluster)})
    if v0 is not None:
        frame["v0"] = np.asarray(v0, float)
    g = frame.groupby("c", sort=False).sum()
    X = g["x"].sum()
    G = len(g)
    if X <= 0 or G < 2:
        return np.nan, np.nan, G
    R = g["y"].sum() / X
    var = G / (G - 1) * ((g["y"] - R * g["x"]) ** 2).sum() / X ** 2
    if v0 is not None:
        var = max(var, g["v0"].sum() / X ** 2)
    return R, np.sqrt(var), G








############################################################
# cluster_bootstrap
############################################################
#
# Percentile bootstrap CI of a ratio statistic
# sum(num) / sum(den) with resampling over CLUSTERS (event
# ids), as a Poisson(1) bootstrap on the cluster totals:
# each replicate reweights every cluster by an independent
# Poisson(1) draw. `alpha` sets the two-sided level (0.05 →
# the 95% CI; a Bonferroni level passes alpha / K). Returns
# (point, lo, hi).
#
# Used by:
#   - 07_q1.py, 08_q2.py, 10_test.py
############################################################

def cluster_bootstrap(num, den, cluster, n_boot=2000, alpha=0.05, seed=7):
    frame = pd.DataFrame({"num": np.asarray(num, float), "den": np.asarray(den, float), "c": np.asarray(cluster)})
    g = frame.groupby("c", sort=False)[["num", "den"]].sum()
    n, d = g["num"].to_numpy(), g["den"].to_numpy()
    point = n.sum() / d.sum() if d.sum() else np.nan
    if len(g) < 2:
        return point, np.nan, np.nan
    rng = np.random.default_rng(seed)
    reps = []
    # replicates in chunks keep the weight matrix small
    # (chunk × clusters) even for 10^5 clusters
    chunk = max(1, min(n_boot, 5_000_000 // len(g)))
    for start in range(0, n_boot, chunk):
        w = rng.poisson(1.0, (min(chunk, n_boot - start), len(g)))
        dd = w @ d
        reps.append(np.where(dd > 0, (w @ n) / np.where(dd > 0, dd, 1), np.nan))
    lo, hi = np.nanpercentile(np.concatenate(reps), [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return point, lo, hi








############################################################
# label
############################################################
#
# Bucket index → its report label (NaN → "n/a").
#
# Used by:
#   - 07_q1.py, 09_q3_design.py, 10_test.py
############################################################

def label(series, labels):
    s = pd.Series(series)
    return s.map(lambda i: labels[int(i)] if pd.notna(i) and 0 <= int(i) < len(labels) else "n/a")
