############################################################
#  [*] favorites_v2/04b_updown — the up/down universe
#
#  Crypto up/down markets are analyzed SEPARATELY from
#  everything else: their own fee schedule, a window end
#  known to the second, a resolution ~1 minute after it, and
#  the known late-window stale-price trap (calibration: the
#  "buy the late favorite" rule was a stale-signal mirage).
#  So the signal is the same point-in-time two-sided mid as
#  04_triggers.py with a tighter freshness (UD_FRESH), and
#  the entry is again ONLY the fills after the trigger.
#
#  Rules: bins 5 [.95,.97) 6 [.97,.99) 7 [.99, 1] of the
#  favorite's mid × condition, first second per market:
#    last60    — s in [end - 60, end): the final minute
#    after_end — s ≥ end: the window is over, the outcome is
#                fixed by the oracle price, resolution is
#                pending (the certainty discount proper)
#
#  Entry (token k, from s+1 on): q15 (taker-buy VWAP over
#  (s, s+15], primary), q60 (over (s, s+60]), q_nxt (next
#  buy second, any delay) with its lag. Capacity: USD of
#  token-k taker buys in (s, s+300] at all prices (usd_5m)
#  and at per-second VWAP ≤ the entry + 1c (cap_5m; entry =
#  q15 floored at q_sig - fav_stats.FLOOR).
#
#  Only tape seconds within ±UD_SPAN of the window end are
#  read; the machinery is trig_lib.py (numpy per bucket). Periods and the FAV_TOUCH_TEST gate as in
#  04_triggers.py. Output: cache/ud_<period>[FAV_TRIG_TAG]/
#  b=NN.parquet.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/04b_updown.py design
############################################################


import os
import sys
import time

import numpy as np

from fav_lib import CACHE, DESIGN_END, MARKETS_PATH, N_BUCKETS, RES_EDGE, TAPE_DIR, TEST_END, open_con
from fav_stats import FLOOR
from trig_lib import entries, first_per_market, load_bucket, mid, prepare, write_frame

UD_FRESH = 60
UD_SPAN = 600

# bins 5 / 6 / 7 by low edge
LO_EDGES = np.array([0.95, 0.97, 0.99])

CONDS = ["last60", "after_end"]








############################################################
# load_universe
############################################################
#
# The up/down markets with a known window end as temp table
# `um` (mkt, ud_end) — the bucket join.
#
# Used by:
#   - main (below)
############################################################

def load_universe(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE um AS
        SELECT mkt, ud_end FROM read_parquet('{MARKETS_PATH}')
        WHERE category = 'crypto_updown' AND ud_end IS NOT NULL AND ud_sec IS NOT NULL
    """)








############################################################
# bucket_triggers
############################################################
#
# One bucket → its up/down triggers. Same construction as
# 04_triggers.bucket_triggers on the ±UD_SPAN slice of the
# tape around each window end: candidates per bin and
# condition, the first one per (market, bin, condition),
# entries from trig_lib.entries.
#
# Used by:
#   - main (below)
############################################################

def bucket_triggers(con, k, cap_epoch, keep_from, keep_to, out):
    files = [f"{TAPE_DIR['v1']}/b={k:02d}.parquet"]
    if os.path.exists(f"{TAPE_DIR['v2']}/b={k:02d}.parquet"):
        files.append(f"{TAPE_DIR['v2']}/b={k:02d}.parquet")
    t = prepare(load_bucket(con, files,
                            f"t.epoch < {cap_epoch} AND t.epoch >= u.ud_end - {UD_SPAN} AND t.epoch < u.ud_end + {UD_SPAN}",
                            join="JOIN um u USING (mkt)", extra=", u.ud_end"))


    # STEP 1: signal, bin and the two conditions per row
    # ==================================================
    mid1, token, q_sig = mid(t, UD_FRESH)
    ep, end = t["epoch"], t["ud_end"].astype(np.int64)
    valid = np.isfinite(mid1) & (q_sig >= LO_EDGES[0]) & (ep < keep_to)
    b = 4 + np.searchsorted(LO_EDGES, np.nan_to_num(q_sig), side="right")
    masks = {"last60": valid & (ep >= end - 60) & (ep < end), "after_end": valid & (ep >= end)}


    # STEP 2: the first qualifying second per (market, bin, condition)
    # ================================================================
    idx, cond = [], []
    for c in CONDS:
        first = first_per_market(t, np.flatnonzero(masks[c]), b)
        first = first[ep[first] >= keep_from]
        idx.append(first)
        cond.append(np.full(len(first), c))
    idx, cond = np.concatenate(idx), np.concatenate(cond)


    # STEP 3: entry windows, next fill and capacity → out
    # ===================================================
    e = entries(t, idx, token[idx], q_sig[idx], (15, 60), 300, FLOOR)
    write_frame({
        "mkt": t["mkt"][idx], "bin": b[idx], "cond": cond, "token": token[idx], "s": ep[idx], "ud_end": end[idx],
        "q_sig": q_sig[idx], "lva": t["va"][t["la"][idx]], "lvb": t["vb"][t["lb"][idx]],
        "tok15": e["tok_15"], "q15": e["q_15"], "q60": e["q_60"],
        "q_nxt": e["q_nxt"], "nxt_lag": e["nxt_lag"], "usd_5m": e["usd_cap"], "cap_5m": e["cap"], "cap_th": e["cap_th"],
    }, out)
    return len(idx), t["n"]








############################################################
# main
############################################################
#
# Every bucket for the period on the command line
# (resumable); the test period needs FAV_TOUCH_TEST=1.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    period = sys.argv[1]
    if period == "design":
        cap_epoch, keep_from, keep_to = DESIGN_END, 0, DESIGN_END
    elif period == "test" and os.environ.get("FAV_TOUCH_TEST") == "1":
        cap_epoch, keep_from, keep_to = RES_EDGE, DESIGN_END, TEST_END
    else:
        sys.exit("the test period runs only with FAV_TOUCH_TEST=1")
    out_dir = f"{CACHE}/ud_{period}{os.environ.get('FAV_TRIG_TAG', '')}"
    os.makedirs(out_dir, exist_ok=True)
    con = open_con()
    load_universe(con)
    t = time.time()
    for k in range(N_BUCKETS):
        out = f"{out_dir}/b={k:02d}.parquet"
        if os.path.exists(out):
            continue
        n, rows = bucket_triggers(con, k, cap_epoch, keep_from, keep_to, out)
        print(f"{period}: bucket {k:2d} → {n:,} triggers from {rows:,} tape seconds ({time.time() - t:.0f}s)", flush=True)








if __name__ == "__main__":
    main()
