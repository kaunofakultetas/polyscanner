############################################################
#  [*] 02_targets — the truth table and the fetch targets
#
#  Reads the two Postgres exports of 01_truth.sh and writes
#
#    cache/truth.parquet  — one row per catalog market of the
#        crypto resolver that discovery saw being prepared
#        (created_block set): asset, horizon, window [start,
#        end) from the slug, question_id, created_block and
#        the chain resolution (resolved_block / _epoch,
#        winning_index). The ground truth of every method.
#    cache/targets_creation.csv — the block ranges holding
#        those preparations, one target per run of creation
#        blocks (gap ≤ 5 blocks) per window start, padded by
#        1 block; ordered so that PILOT_DAY comes first (a
#        pilot fetch of ~290 targets covers every horizon).
#    cache/targets_resolution.csv — the block ranges holding
#        the PILOT_DAY windows' resolutions (runs of
#        resolved_block, gap ≤ 5), for the reporter check
#    results/truth_coverage.csv — markets per horizon × asset
#
#  Slug → window follows research/crypto_updown/01_markets.py:
#  <a>-updown-<5m|15m|4h>-<epoch>, epoch = window start.
############################################################


import os

import numpy as np
import pandas as pd

STUDY = "/research/updown_identify"
CACHE = f"{STUDY}/cache"
RESULTS = f"{STUDY}/results"

HORIZON_S = {"5m": 300, "15m": 900, "4h": 14400}

# the pilot day fetched first (UTC)
PILOT_DAY = "2026-04-15"








############################################################
# load_truth
############################################################
#
# catalog.csv → the truth table (only rows with a chain
# creation block and a parseable slug).
#
# Used by:
#   - main (below)
############################################################

def load_truth():
    c = pd.read_csv(f"{CACHE}/catalog.csv", dtype={"question_id": str, "oracle": str})
    p = c.slug.str.extract(r"^([a-z]+)-updown-(5m|15m|4h)-(\d+)$")
    c["asset"] = p[0].str.upper()
    c["horizon"] = p[1]
    c["start"] = pd.to_numeric(p[2], errors="coerce")
    c = c[c.created_block.notna() & c.start.notna()].copy()
    c["start"] = c.start.astype("int64")
    c["end"] = c.start + c.horizon.map(HORIZON_S)
    c["created_block"] = c.created_block.astype("int64")
    cols = ["condition_id", "question_id", "slug", "asset", "horizon", "start", "end", "created_block",
            "winning_index", "resolved_block", "resolved_epoch", "resolution_source"]
    return c[cols].sort_values(["start", "horizon", "asset"]).reset_index(drop=True)








############################################################
# creation_targets
############################################################
#
# Per window start: the distinct creation blocks, split into
# runs wherever two consecutive blocks are more than 5 apart
# (a late straggler gets its own small target instead of a
# 150-block range), each run padded by one block.
#
# Used by:
#   - main (below)
############################################################

def creation_targets(t):
    rows = []
    for start, blocks in t.groupby("start").created_block:
        b = np.sort(blocks.unique())
        cuts = np.flatnonzero(np.diff(b) > 5) + 1
        for run in np.split(b, cuts):
            rows.append({"key": f"{start}:{run[0]}", "start": start,
                         "from_block": int(run[0]) - 1, "to_block": int(run[-1]) + 1})
    out = pd.DataFrame(rows)
    day = pd.to_datetime(out.start, unit="s").dt.strftime("%Y-%m-%d")
    out["pilot"] = day == PILOT_DAY
    return out.sort_values(["pilot", "start"], ascending=[False, True])








############################################################
# resolution_targets
############################################################
#
# The pilot day's resolution blocks → runs (gap ≤ 5 blocks)
# padded by one block, one target each.
#
# Used by:
#   - main (below)
############################################################

def resolution_targets(t):
    day = pd.to_datetime(t.start, unit="s").dt.strftime("%Y-%m-%d")
    b = np.sort(t[(day == PILOT_DAY) & t.resolved_block.notna()].resolved_block.astype("int64").unique())
    cuts = np.flatnonzero(np.diff(b) > 5) + 1
    return pd.DataFrame([{"key": f"r:{run[0]}", "from_block": int(run[0]) - 1, "to_block": int(run[-1]) + 1}
                         for run in np.split(b, cuts)])








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    os.makedirs(RESULTS, exist_ok=True)
    t = load_truth()
    t.to_parquet(f"{CACHE}/truth.parquet", index=False)
    print(f"truth markets: {len(t):,}; windows {pd.to_datetime(t.start.min(), unit='s')} → "
          f"{pd.to_datetime(t.start.max(), unit='s')}")
    cov = t.groupby(["horizon", "asset"]).agg(n=("condition_id", "size"),
                                              resolved=("winning_index", lambda s: s.notna().sum()))
    cov.reset_index().to_csv(f"{RESULTS}/truth_coverage.csv", index=False)
    print(cov.unstack("asset").to_string())

    targets = creation_targets(t)
    targets[["key", "start", "from_block", "to_block"]].to_csv(f"{CACHE}/targets_creation.csv", index=False)
    span = targets.to_block - targets.from_block + 1
    print(f"creation targets: {len(targets):,} ({targets.pilot.sum()} on the pilot day), "
          f"blocks per target: median {span.median():.0f}, max {span.max()}")

    res = resolution_targets(t)
    res.to_csv(f"{CACHE}/targets_resolution.csv", index=False)
    print(f"resolution targets (pilot day): {len(res)}")








if __name__ == "__main__":
    main()
