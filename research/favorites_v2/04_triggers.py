############################################################
#  [*] favorites_v2/04_triggers — rule entries at real fills
#
#  Every rule of the study is a FIRST-PASSAGE trigger on the
#  tape, evaluated causally (only fills at or before the
#  trigger second s), and entered at the fills that came
#  AFTER s — never at the signal price (the calibration
#  study's late up/down favorite was a stale-signal mirage).
#
#  Signal: the point-in-time two-sided mid of token1,
#    mid1(s) = (last ask VWAP + last bid VWAP) / 2, both
#    seconds at most MID_FRESH old at s;
#  the favorite token k is the side with mid ≥ 0.5 and its
#  signal price q_sig = mid1 or 1 - mid1.
#
#  Rule = price bin of q_sig × condition (one position per
#  market and rule: the first second that qualifies):
#    bins:  1 [.70,.80) 2 [.80,.85) 3 [.85,.90) 4 [.90,.95)
#           5 [.95,.97) 6 [.97,.99) 7 [.99, 1]
#    conds: first     — no extra condition
#           stable30  — token k never traded below the bin's
#                       low edge − 3c in the last 30 min, and
#                       its last fill at or before s − 30 min
#                       was above that too (the price has been
#                       there for 30 min, not just printed)
#           pre_end24 — within 24 h before the scheduled end
#                       (window / catalog / question end)
#           after_end — at or after the scheduled end
#           at_e24    — the calibration study's E−24h anchor:
#                       the first fresh mid in the hour after
#                       scheduled end − 24 h (one position per
#                       market, in whatever bin it is)
#
#  Entry (token k, from s+1 on):
#    q120  — taker-buy VWAP of token k over (s, s+120]
#            (the primary fill)
#    q300  — the same over (s, s+300]  (sensitivity)
#    q_nxt — the first later second with token-k buys, any
#            delay (sensitivity), with its lag
#  Capacity: USD of token-k taker buys in (s, s+1h], all
#  prices (usd_1h) and at per-second VWAP ≤ the entry + 1c
#  (cap_1h — "within +1c of the entry"; entry = q120
#  floored at q_sig - fav_stats.FLOOR, threshold cap_th).
#
#  Universe: every market but crypto up/down (a separate
#  universe — its own fee schedule and the late-window
#  stale-price trap; 04b_updown.py). The V1 and V2 tapes are
#  read as ONE continuous tape, so a market crossing the
#  2026-04-28 exchange switch keeps its history. The
#  machinery (prefix sums, forward fills, window bounds) is
#  trig_lib.py, numpy over one sorted bucket at a time.
#
#  Periods: `design` reads tape rows before DESIGN_END only;
#  `test` (FAV_TOUCH_TEST=1 only) reads everything and keeps
#  triggers in [DESIGN_END, TEST_END). Output:
#  cache/trig_<period>[FAV_TRIG_TAG]/b=NN.parquet (the tag
#  keeps exploratory runs apart from the real one).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/04_triggers.py design
############################################################


import os
import sys
import time

import numpy as np

from fav_lib import CACHE, DESIGN_END, MARKETS_PATH, N_BUCKETS, RES_EDGE, TAPE_DIR, TEST_END, open_con
from fav_stats import FLOOR
from trig_lib import entries, first_per_market, last_index, load_bucket, mid, prepare, write_frame

# a side's last fill older than this at s is not a quote
MID_FRESH = 1800

# bin low edges (bin b = 1..7)
LO_EDGES = np.array([0.70, 0.80, 0.85, 0.90, 0.95, 0.97, 0.99])

# stable30: the look-back and the slack below the bin's edge
STABLE_SECS, STABLE_SLACK = 1800, 0.03

CONDS = ["first", "stable30", "pre_end24", "after_end", "at_e24"]








############################################################
# load_universe
############################################################
#
# The non-up/down markets as temp table `mk` (the bucket
# filter) and their scheduled end as a dense array indexed
# by mkt (NaN where unknown).
#
# Used by:
#   - main (below)
############################################################

def load_universe(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE mk AS
        SELECT mkt, sched_end FROM read_parquet('{MARKETS_PATH}') WHERE category <> 'crypto_updown'
    """)
    # NULL → NaN in SQL: fetchnumpy hands NULLs back as masked
    # arrays, and their fill value is not NaN
    m = con.execute("SELECT mkt, coalesce(sched_end::DOUBLE, 'NaN'::DOUBLE) AS sched_end FROM mk").fetchnumpy()
    sched = np.full(int(m["mkt"].max()) + 1, np.nan)
    sched[m["mkt"]] = np.asarray(m["sched_end"], dtype=float)
    return sched








############################################################
# stable_rows
############################################################
#
# The stable30 flag per row: for the row's token k and bin
# b (threshold X = low edge − STABLE_SLACK), the last fill
# of token k below X came strictly BEFORE the market's last
# fill at or before s − STABLE_SECS (which must exist) —
# i.e. nothing traded below X since then, that fill
# included. Token 1 trades below X when the second's lowest
# p1 is < X, token 2 when its highest p1 is > 1 − X.
#
# Used by:
#   - bucket_triggers (below)
############################################################

def stable_rows(t, valid, token, b):
    ip = np.searchsorted(t["key"], t["key"] - STABLE_SECS, side="right") - 1
    has_prev = ip >= t["ms"]
    lo, hi = np.fmin(t["va"], t["vb"]), np.fmax(t["va"], t["vb"])
    stable = np.zeros(t["n"], dtype=bool)
    for k in range(1, len(LO_EDGES) + 1):
        x = LO_EDGES[k - 1] - STABLE_SLACK
        for tk in (1, 2):
            sel = valid & has_prev & (b == k) & (token == tk)
            if not sel.any():
                continue
            below = lo < x if tk == 1 else hi > 1 - x
            last_below = last_index(below, t["ms"])
            stable[sel] = last_below[sel] < ip[sel]
    return stable








############################################################
# bucket_triggers
############################################################
#
# One bucket → its rule triggers with entry fills and
# capacity, written to `out`. Every tape second with a fresh
# two-sided mid and a favorite at ≥ 0.70 is a candidate for
# its price bin under each condition it satisfies; the
# earliest candidate per (market, bin, condition) is the
# trigger, kept if it falls in [keep_from, keep_to).
#
# Used by:
#   - main (below)
############################################################

def bucket_triggers(con, k, sched, cap_epoch, keep_from, keep_to, out):
    files = [f"{TAPE_DIR['v1']}/b={k:02d}.parquet"]
    if os.path.exists(f"{TAPE_DIR['v2']}/b={k:02d}.parquet"):
        files.append(f"{TAPE_DIR['v2']}/b={k:02d}.parquet")
    t = prepare(load_bucket(con, files, f"t.epoch < {cap_epoch} AND t.mkt IN (SELECT mkt FROM mk)"))


    # STEP 1: signal, bin and the five conditions per row
    # ===================================================
    mid1, token, q_sig = mid(t, MID_FRESH)
    ep = t["epoch"]
    valid = np.isfinite(mid1) & (q_sig >= LO_EDGES[0]) & (ep < keep_to)
    b = np.searchsorted(LO_EDGES, np.nan_to_num(q_sig), side="right")
    end = sched[t["mkt"]]
    known = np.isfinite(end)
    masks = {
        "first": valid,
        "stable30": valid & stable_rows(t, valid, token, b),
        "pre_end24": valid & known & (ep >= end - 86400) & (ep < end),
        "after_end": valid & known & (ep >= end),
        "at_e24": valid & known & (ep >= end - 86400) & (ep < end - 86400 + 3600),
    }


    # STEP 2: the first qualifying second per (market, bin, condition)
    # ================================================================
    idx, cond = [], []
    for c in CONDS:
        # a fixed anchor takes one position per market, whatever its bin
        group = np.zeros(t["n"], dtype=np.int64) if c == "at_e24" else b
        first = first_per_market(t, np.flatnonzero(masks[c]), group)
        first = first[ep[first] >= keep_from]
        idx.append(first)
        cond.append(np.full(len(first), c))
    idx, cond = np.concatenate(idx), np.concatenate(cond)


    # STEP 3: entry windows, next fill and capacity → out
    # ===================================================
    e = entries(t, idx, token[idx], q_sig[idx], (120, 300), 3600, FLOOR)
    la, lb = t["la"][idx], t["lb"][idx]
    write_frame({
        "mkt": t["mkt"][idx], "bin": b[idx], "cond": cond, "token": token[idx], "s": ep[idx],
        "q_sig": q_sig[idx], "lva": t["va"][la], "lvb": t["vb"][lb],
        "t0": ep[t["ms"][idx]], "sched_end": end[idx],
        "tok120": e["tok_120"], "q120": e["q_120"], "q300": e["q_300"],
        "q_nxt": e["q_nxt"], "nxt_lag": e["nxt_lag"], "usd_1h": e["usd_cap"], "cap_1h": e["cap"], "cap_th": e["cap_th"],
    }, out)
    return len(idx), t["n"]








############################################################
# main
############################################################
#
# Runs every bucket for the period given on the command
# line (resumable: finished buckets are skipped). The test
# period refuses to run without FAV_TOUCH_TEST=1.
#
# Used by:
#   - run by hand (docker run line in the header)
#   - 06_test.py (the one test run, through the same CLI)
############################################################

def main():
    period = sys.argv[1]
    if period == "design":
        cap_epoch, keep_from, keep_to = DESIGN_END, 0, DESIGN_END
    elif period == "test" and os.environ.get("FAV_TOUCH_TEST") == "1":
        cap_epoch, keep_from, keep_to = RES_EDGE, DESIGN_END, TEST_END
    else:
        sys.exit("the test period runs only with FAV_TOUCH_TEST=1")
    out_dir = f"{CACHE}/trig_{period}{os.environ.get('FAV_TRIG_TAG', '')}"
    os.makedirs(out_dir, exist_ok=True)
    con = open_con()
    sched = load_universe(con)
    t = time.time()
    for k in range(N_BUCKETS):
        out = f"{out_dir}/b={k:02d}.parquet"
        if os.path.exists(out):
            continue
        n, rows = bucket_triggers(con, k, sched, cap_epoch, keep_from, keep_to, out)
        print(f"{period}: bucket {k:2d} → {n:,} triggers from {rows:,} tape seconds ({time.time() - t:.0f}s)", flush=True)








if __name__ == "__main__":
    main()
