############################################################
#  [*] 07_targets_chain — fetch targets after the catalog
#
#  The catalog ends at block 86,395,537 (2026-05-04); every
#  later crypto up/down market exists only on chain. This
#  writes cache/targets_chain.csv — creation block ranges to
#  hand to 03_fetch_creation.py — in two parts:
#
#    known   — creation clusters of the chain-only markets
#              discovery already stored (cache/chain.csv:
#              created_block runs with gaps ≤ 5 blocks), one
#              target per cluster (optionally every cluster
#              of every day, or only SAMPLE_SLOTS per day)
#    blind   — days discovery has not reached: for every
#              sampled slot S the creation moment is
#              S − LEAD (the catalog's lead time, see
#              05_creation_rule.py), mapped to a block by
#              interpolating cache/anchors.jsonl, ± PAD
#              blocks (two ≤ 100-block targets)
#
#  and cache/targets_resolution_chain.csv: every block of
#  each RESOLUTION_DAYS day (UTC, + 10 minutes) in 100-block
#  targets — whole days of resolution reports, for matching
#  the outcomes of accounts the registry does not know. The
#  days sample each account generation the census found:
#  the August overlap of old and new accounts (08-10), the
#  32-account weeks (08-25) and the current 24 (09-26).
#
#  and cache/targets_resolution_4h.csv: the few blocks after
#  every 4h boundary (00/04/…/20 UTC + the resolution delay)
#  from FIRST_4H_DAY to the head — each holds the resolution
#  of every series' market ending there, 6 windows a day per
#  4h account (one resolution day gives a 4h account only 6).
#
#  SAMPLE_SLOTS are UTC 00:00 and 12:00 window starts: both
#  are 4h boundaries, so every 5m, 15m and 4h series creates
#  a market in that one moment — the census of the creating
#  accounts, twice a day.
#
#    argv: [all]  — `all` = every known cluster (not only
#                   the sampled slots)
############################################################


import json
import sys

import numpy as np
import pandas as pd

CACHE = "/research/updown_identify/cache"

LEAD = 86_056
SAMPLE_SLOTS = (0, 12 * 3600)
PAD = 100
FIRST_DAY = "2026-05-04"
RESOLUTION_DAYS = ["2026-08-10", "2026-08-25", "2026-09-26"]
FIRST_4H_DAY = "2026-08-07"








############################################################
# anchors
############################################################
#
# (blocks, timestamps) arrays for np.interp: the fetched
# anchors plus every (resolved_block, resolved_epoch) pair
# of the two Postgres exports (dense where discovery ran).
#
# Used by:
#   - main (below)
############################################################

def anchors():
    a = pd.read_json(f"{CACHE}/anchors.jsonl", lines=True)[["block", "ts"]]
    pairs = []
    for name in ("catalog.csv", "chain.csv"):
        d = pd.read_csv(f"{CACHE}/{name}", usecols=["resolved_block", "resolved_epoch"]).dropna()
        pairs.append(d.rename(columns={"resolved_block": "block", "resolved_epoch": "ts"}))
    x = pd.concat([a, *pairs]).drop_duplicates("block").sort_values("block")
    return x.block.values.astype(float), x.ts.values.astype(float)








############################################################
# known_clusters
############################################################
#
# The chain-only markets' creation blocks → clusters (gap
# ≤ 5 blocks) with their first block, last block and an
# interpolated creation time.
#
# Used by:
#   - main (below)
############################################################

def known_clusters(bb, tt):
    ch = pd.read_csv(f"{CACHE}/chain.csv", usecols=["created_block"]).dropna()
    b = np.sort(ch.created_block.astype("int64").unique())
    cid = np.concatenate([[0], np.cumsum(np.diff(b) > 5)])
    g = pd.DataFrame({"b": b, "c": cid}).groupby("c").b.agg(b0="min", b1="max", n="size")
    g["ts"] = np.interp(g.b0, bb, tt)
    return g.reset_index(drop=True)








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    every = "all" in sys.argv[1:]
    bb, tt = anchors()
    known = known_clusters(bb, tt)


    # STEP 1: the sampled slots of every day after the catalog
    # ========================================================
    head_ts = tt.max()
    days = pd.date_range(FIRST_DAY, pd.to_datetime(head_ts - LEAD, unit="s").floor("D"), freq="D")
    slots = [int(d.timestamp()) + s for d in days for s in SAMPLE_SLOTS]
    slots = [s for s in slots if s - LEAD < head_ts]


    # STEP 2: known clusters — the one nearest each sampled
    # creation moment (or all of them), else a blind window
    # =====================================================
    rows = []
    for s in slots:
        t = s - LEAD
        near = known[(known.ts - t).abs() < 120]
        if len(near):
            for r in near.itertuples():
                rows.append({"key": f"k:{r.b0}", "slot": s, "from_block": int(r.b0) - 1, "to_block": int(r.b1) + 1})
            continue
        est = int(round(np.interp(t, tt, bb)))
        for a in (est - PAD, est):
            rows.append({"key": f"b:{s}:{a}", "slot": s, "from_block": a, "to_block": a + PAD - 1})
    if every:
        for r in known.itertuples():
            rows.append({"key": f"k:{r.b0}", "slot": None, "from_block": int(r.b0) - 1, "to_block": int(r.b1) + 1})
    out = pd.DataFrame(rows).drop_duplicates("key")
    out.to_csv(f"{CACHE}/targets_chain.csv", index=False)
    print(f"slots: {len(slots)}, targets: {len(out)} "
          f"({out.key.str.startswith('k:').sum()} known clusters, {out.key.str.startswith('b:').sum()} blind)")


    # STEP 3: whole days of resolution blocks — the Sep 26
    # blocks keep their first-run keys (d:<first block>)
    # ====================================================
    res = []
    for day in reversed(RESOLUTION_DAYS):
        d0 = pd.Timestamp(day, tz="UTC").timestamp()
        b0 = int(np.interp(d0, tt, bb)) - 50
        b1 = int(np.interp(d0 + 86400 + 600, tt, bb)) + 50
        res += [{"key": f"d:{a}", "from_block": a, "to_block": min(a + PAD - 1, b1)} for a in range(b0, b1, PAD)]
        print(f"resolution day {day}: blocks {b0} → {b1}")
    res = pd.DataFrame(res).drop_duplicates("key")
    res.to_csv(f"{CACHE}/targets_resolution_chain.csv", index=False)
    print(f"resolution targets: {len(res)}")


    # STEP 4: the blocks after every 4h boundary since the
    # August account generations appeared
    # ====================================================
    t0 = pd.Timestamp(FIRST_4H_DAY, tz="UTC").timestamp()
    bounds = np.arange(t0, tt.max() - 600, 14400)
    rows4 = []
    for b in bounds:
        est = int(np.interp(b + 25, tt, bb))
        rows4.append({"key": f"q:{int(b)}", "from_block": est - 40, "to_block": est + 59})
    pd.DataFrame(rows4).to_csv(f"{CACHE}/targets_resolution_4h.csv", index=False)
    print(f"4h-boundary resolution targets: {len(rows4)}")








if __name__ == "__main__":
    main()
