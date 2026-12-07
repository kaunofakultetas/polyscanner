############################################################
#  [*] uma_v2/uma_lib — shared helpers of the UMA study
#
#  "After a UMA ProposePrice, before the on-chain resolution:
#  is buying the proposed outcome at real fills profitable
#  after the real fee — and is anything left once the bots
#  that watch the oracle have traded?"
#
#  The study reuses research/favorites_v2: its market table
#  (cache/markets.parquet: category, win1, payout, the exact
#  chain resolution time res_epoch, clusters), its per-second
#  maker tapes (cache/tape_v1, tape_v2), the numpy tape
#  machinery (trig_lib) and the clustered SQL statistics
#  (fav_stats.cell_means / cell_ratio, null-SE floor).
#
#  Pipeline: 01_fetch.py (the oracle events, the
#  coordinator's) → 02_proposals.py (proposal → market) →
#  03_fees_month.py (θ per category × month) →
#  04_describe.py (liveness, disputes, flips) →
#  05_reaction.py (the token's price path around each
#  proposal + rule entries) → 06_who.py (who buys after a
#  proposal) → 07_design.py (rule scan) → 08_test.py (the one
#  pre-registered test).
############################################################


import os
import sys

import pandas as pd

sys.path.insert(0, "/research/favorites_v2")
sys.path.insert(0, "/research/common")
import research_common
from research_common import connect

# this study never reads the shared wallet_market cache
research_common.WALLET_MARKET_PATH = "/nonexistent/wallet_market.parquet"

STUDY = "/research/uma_v2"
CACHE = f"{STUDY}/cache"
RESULTS = f"{STUDY}/results"

OO_GLOB = f"{CACHE}/oo/*.parquet"
QID_PATH = f"{CACHE}/question_ids.csv"
PROPS_PATH = f"{CACHE}/proposals.parquet"
PATHS_PATH = f"{CACHE}/paths.parquet"
ENTRIES_PATH = f"{CACHE}/entries.parquet"
WHO_PATH = f"{CACHE}/who.parquet"
THETA_PATH = f"{RESULTS}/fee_theta_month.csv"

# the favorites_v2 caches this study reads
FAV = "/research/favorites_v2"
MARKETS_PATH = f"{FAV}/cache/markets.parquet"
TAPE_DIR = {"v1": f"{FAV}/cache/tape_v1", "v2": f"{FAV}/cache/tape_v2"}
N_BUCKETS = 32

# Periods (UTC). DESIGN = proposals from the V2 switch to
# DESIGN_END, resolved by DESIGN_RES_EDGE; TEST = proposals
# DESIGN_END → TEST_END, resolved by RES_EDGE (the markets_v2
# export) — the same ~10-day resolution tail in both.
DESIGN_START = 1777377000   # 2026-04-28 11:50, the V1 → V2 switch
DESIGN_END = 1782864000     # 2026-07-01 00:00
DESIGN_RES_EDGE = 1783699200  # 2026-07-10 16:00
TEST_END = 1790812800       # 2026-10-01 00:00
RES_EDGE = 1791648000       # 2026-10-10 16:00

# the oracle requesters Polymarket uses
REQUESTERS = {
    "0x65070be91477460d8a7aeeb94ef92fe056c2f2a7": "std",  # the UMA CTF adapter
    "0x69c47de9d4d3dad79590d61b9e05918e03775f24": "nr",   # the neg-risk side
    "0x6a9d222616c90fca5754cd1333cfd9b7fb6a4f74": "old",  # the older adapter (OOv2)
}

# UMA's "ignore" price (int256 min / 1e18): the request is
# dropped (too early, unresolvable), not an outcome
IGNORE_BELOW = -1.0








############################################################
# open_con
############################################################
#
# The study's DuckDB connection inside the per-study budget
# (2 threads, 8 GB), spilling to cache/tmp with a cap.
#
# Used by:
#   - every script of the study
############################################################

def open_con():
    os.makedirs(f"{CACHE}/tmp", exist_ok=True)
    con = connect(threads=2, memory="8GB", temp=f"{CACHE}/tmp")
    con.execute("SET max_temp_directory_size='30GB'")
    con.execute("SET TimeZone = 'UTC'")
    return con








############################################################
# save
############################################################
#
# One results table as results/<name>.csv (6 decimals),
# echoed so the run log shows every reported number.
#
# Used by:
#   - every script of the study that writes results
############################################################

def save(df, name, echo=True):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=False)
    if echo:
        with pd.option_context("display.width", 250, "display.max_columns", 40, "display.max_rows", 500):
            print(f"\n== {name} ({len(df)} rows)")
            print(df.round(4).to_string(index=False))
