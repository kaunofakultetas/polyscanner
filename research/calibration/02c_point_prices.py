############################################################
#  [*] calibration/02c_point_prices — prices AT t, not over
#      the window before it
#
#  The snapshot prices of 02_build_snapshots.py are averages
#  over [t-w, t). An average of a moving price is a biased
#  forecast of the price at t: conditional on the window
#  average, the end-of-window price lies further out (for a
#  Brownian path, E[B_1 | ∫B] = 1.5·∫B), so window-averaged
#  prices look under-confident (calibration slope > 1)
#  whenever the price moves within the window — the up/down
#  windows and the last hour before resolution above all. A
#  single last fill has the opposite problem (bid/ask bounce
#  flattens the slope).
#
#  This pass adds, for every snapshot row, the most recent
#  fill of EACH taker side before t: the last second with
#  ask fills (takers bought token1-equivalent) and the last
#  second with bid fills, with their prices and times. Their
#  average, when both are inside the pre window, is a
#  point-in-time mid ("pit_mid") — no time-averaging, no
#  one-sided bounce.
#
#  Output: cache/points.parquet (mkt, anchor, ask_p1,
#  ask_epoch, bid_p1, bid_epoch); calib_lib.load_panel joins
#  it. Same per-bucket ASOF machinery and resumability as
#  02_build_snapshots.py.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/02c_point_prices.py
############################################################


import os
import shutil
import time

from calib_lib import CACHE, N_BUCKETS, POINTS_PATH, SNAPSHOTS_PATH, TAPE_DIR, open_con

PARTS = f"{CACHE}/point_parts"








############################################################
# point_bucket
############################################################
#
# One bucket: the bucket's snapshot rows ASOF-joined to its
# ask-side and bid-side tape seconds (strictly before t).
#
# Used by:
#   - main (below)
############################################################

def point_bucket(con, k):
    out = f"{PARTS}/b={k:02d}.parquet"
    con.execute(f"""
        COPY (
            WITH s AS (
                SELECT mkt, anchor, t FROM read_parquet('{SNAPSHOTS_PATH}') WHERE mkt % {N_BUCKETS} = {k}
            ), x AS (
                SELECT mkt, epoch, tok_a, pt_a, tok_b, pt_b FROM read_parquet('{TAPE_DIR}/b={k:02d}.parquet')
            ), a AS (
                SELECT mkt, epoch, pt_a / tok_a AS p FROM x WHERE tok_a > 0
            ), b AS (
                SELECT mkt, epoch, pt_b / tok_b AS p FROM x WHERE tok_b > 0
            )
            SELECT s.mkt, s.anchor, a.p::FLOAT AS ask_p1, a.epoch::INTEGER AS ask_epoch,
                   b.p::FLOAT AS bid_p1, b.epoch::INTEGER AS bid_epoch
            FROM s
            ASOF LEFT JOIN a ON s.mkt = a.mkt AND s.t > a.epoch
            ASOF LEFT JOIN b ON s.mkt = b.mkt AND s.t > b.epoch
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.part", out)








############################################################
# main
############################################################
#
# All buckets (finished parts are kept on rerun), then one
# merged file; the parts are deleted.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    os.makedirs(PARTS, exist_ok=True)
    t = time.time()
    for k in range(N_BUCKETS):
        if not os.path.exists(f"{PARTS}/b={k:02d}.parquet"):
            point_bucket(con, k)
        print(f"bucket {k:2d} done ({time.time() - t:.0f}s)", flush=True)
    con.execute(f"COPY (SELECT * FROM read_parquet('{PARTS}/*.parquet') ORDER BY mkt, anchor) TO '{POINTS_PATH}' (FORMAT parquet, COMPRESSION zstd)")
    shutil.rmtree(PARTS)
    n = con.execute(f"SELECT count(*), count(ask_p1), count(bid_p1) FROM '{POINTS_PATH}'").fetchone()
    print(f"points.parquet: {n[0]:,} rows ({n[1]:,} with an ask, {n[2]:,} with a bid) in {time.time() - t:.0f}s")








if __name__ == "__main__":
    main()
