############################################################
#  [*] calibration/02_build_snapshots — prices at anchors
#
#  Reads the compact tape of 01_build_tape.py and writes the
#  two small caches every analysis script iterates on:
#
#    snapshots.parquet — one row per (market, anchor): the
#      market's token1-equivalent price at anchor time t
#      (maker VWAP over [t-w, t), split into ask / bid
#      fills, plus the last fill before t), what traded in
#      [t, t+w) right after (execution + capacity for the
#      strategy), and USD volume before t (all-time and
#      trailing 24h)
#    pricebins.parquet — maker fills per (market, taker
#      side, time-to-last-trade bucket, 1-cent p1 bin):
#      the trade-level (volume-weighted) view
#
#  Anchor families (t = anchor time, w = window width):
#
#    T1h..T7d  t = t_last - h        w = 1h   (descriptive:
#              T is the last trade, i.e. future information)
#    L10..L90  t = t0 + f·(t_last-t0) w = 5% of life
#    E0..E7d   t = end_date - h      w = 1h   (tradable:
#              the schedule is known in advance)
#    W100..W10 t = end - f·H         w = 10% of H (crypto
#              up/down only, H = the window length; W100 =
#              the window opens)
#
#  Only anchors with t0 < t <= t_last are kept (the market
#  had traded before t and still trades at t), so every row
#  has a last-fill price.
#
#  Mechanics: per bucket, prefix sums over the (mkt, epoch)
#  tape, then ASOF joins find the prefix at t-24h, t-w, t,
#  t+w — any window is a difference of two prefixes.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/02_build_snapshots.py
############################################################


import os
import shutil
import time

from calib_lib import CACHE, MARKETS_PATH, N_BUCKETS, PRICEBINS_PATH, SNAPSHOTS_PATH, TAPE_DIR, open_con

SNAP_PARTS = f"{CACHE}/snap_parts"
BIN_PARTS = f"{CACHE}/bin_parts"

HOUR, DAY = 3600, 86400

# (anchor, SQL for t, SQL for w) — columns of the market row
ANCHORS = [
    ("T1h", f"t_last - {HOUR}", f"{HOUR}"),
    ("T6h", f"t_last - {6 * HOUR}", f"{HOUR}"),
    ("T24h", f"t_last - {DAY}", f"{HOUR}"),
    ("T3d", f"t_last - {3 * DAY}", f"{HOUR}"),
    ("T7d", f"t_last - {7 * DAY}", f"{HOUR}"),
    ("L10", "t0 + 0.10 * (t_last - t0)", "greatest(0.05 * (t_last - t0), 1)"),
    ("L25", "t0 + 0.25 * (t_last - t0)", "greatest(0.05 * (t_last - t0), 1)"),
    ("L50", "t0 + 0.50 * (t_last - t0)", "greatest(0.05 * (t_last - t0), 1)"),
    ("L75", "t0 + 0.75 * (t_last - t0)", "greatest(0.05 * (t_last - t0), 1)"),
    ("L90", "t0 + 0.90 * (t_last - t0)", "greatest(0.05 * (t_last - t0), 1)"),
    ("E0", "end_epoch", f"{HOUR}"),
    ("E1h", f"end_epoch - {HOUR}", f"{HOUR}"),
    ("E6h", f"end_epoch - {6 * HOUR}", f"{HOUR}"),
    ("E24h", f"end_epoch - {DAY}", f"{HOUR}"),
    ("E3d", f"end_epoch - {3 * DAY}", f"{HOUR}"),
    ("E7d", f"end_epoch - {7 * DAY}", f"{HOUR}"),
    ("W100", "end_epoch - 1.0 * h_sec", "0.1 * h_sec"),
    ("W50", "end_epoch - 0.5 * h_sec", "0.1 * h_sec"),
    ("W20", "end_epoch - 0.2 * h_sec", "0.1 * h_sec"),
    ("W10", "end_epoch - 0.1 * h_sec", "0.1 * h_sec"),
]

# time-to-last-trade buckets of pricebins (upper edges, s)
TB_EDGES = [300, HOUR, 6 * HOUR, DAY, 3 * DAY, 7 * DAY, 30 * DAY]








############################################################
# load_prefix
############################################################
#
# One tape bucket → temp table `tc` with per-market running
# (inclusive) sums in DOUBLE. The prefix of the last row
# with epoch < x is "everything that traded before x".
#
# Used by:
#   - snapshot_bucket (below)
############################################################

def load_prefix(con, k):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE tc AS
        SELECT mkt, epoch,
               (pt_a + pt_b) / nullif(tok_a + tok_b, 0) AS p1_sec,
               sum(n_a + n_b) OVER w AS c_n,
               sum(tok_a::DOUBLE) OVER w AS c_ta, sum(pt_a::DOUBLE) OVER w AS c_pa,
               sum(tok_b::DOUBLE) OVER w AS c_tb, sum(pt_b::DOUBLE) OVER w AS c_pb,
               sum(usd::DOUBLE) OVER w AS c_usd
        FROM read_parquet('{TAPE_DIR}/b={k:02d}.parquet')
        WINDOW w AS (PARTITION BY mkt ORDER BY epoch ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
    """)








############################################################
# anchor_sql
############################################################
#
# The UNION ALL that turns every market of bucket k into its
# anchor rows (mkt, anchor, t, w), keeping t0 < t <= t_last.
# h_sec is the up/down window length (markets.ud_sec, from
# 01_build_tape.py); NULL for every other market, which
# drops their W anchors.
#
# Used by:
#   - snapshot_bucket (below)
############################################################

def anchor_sql(k):
    m = f"""
        (SELECT mkt, t0, t_last, end_epoch, ud_sec AS h_sec
         FROM read_parquet('{MARKETS_PATH}') WHERE mkt % {N_BUCKETS} = {k} AND t0 IS NOT NULL)
    """
    parts = [f"SELECT mkt, '{a}' AS anchor, ({t})::BIGINT AS t, ({w})::BIGINT AS w, t0, t_last FROM {m}" for a, t, w in ANCHORS]
    return f"SELECT mkt, anchor, t, w FROM ({' UNION ALL '.join(parts)}) WHERE t > t0 AND t <= t_last"








############################################################
# snapshot_bucket
############################################################
#
# All anchors of one bucket: four ASOF lookups into the
# prefix table (at t-24h, t-w, t, t+w), differenced into
# the pre window [t-w, t), the post window [t, t+w), the
# trailing-24h and all-time USD before t, and the last fill
# before t. Negative float residue from differencing is
# clamped to 0.
#
# Used by:
#   - main (below)
############################################################

def snapshot_bucket(con, k):
    load_prefix(con, k)
    con.execute(f"CREATE OR REPLACE TEMP TABLE an AS {anchor_sql(k)}")
    con.execute(f"""
        COPY (
            WITH l AS (
                SELECT *, t - {DAY} AS x0, t - w AS x1, t AS x2, t + w AS x3 FROM an
            ), j AS (
                SELECT l.mkt, l.anchor, l.t, l.w,
                       coalesce(c0.c_usd, 0) AS u0,
                       coalesce(c1.c_n, 0) AS n1, coalesce(c1.c_ta, 0) AS ta1, coalesce(c1.c_pa, 0) AS pa1,
                       coalesce(c1.c_tb, 0) AS tb1, coalesce(c1.c_pb, 0) AS pb1,
                       c2.epoch AS last_epoch, c2.p1_sec AS last_p1,
                       coalesce(c2.c_n, 0) AS n2, coalesce(c2.c_ta, 0) AS ta2, coalesce(c2.c_pa, 0) AS pa2,
                       coalesce(c2.c_tb, 0) AS tb2, coalesce(c2.c_pb, 0) AS pb2, coalesce(c2.c_usd, 0) AS u2,
                       coalesce(c3.c_n, 0) AS n3, coalesce(c3.c_ta, 0) AS ta3, coalesce(c3.c_pa, 0) AS pa3,
                       coalesce(c3.c_tb, 0) AS tb3, coalesce(c3.c_pb, 0) AS pb3
                FROM l
                ASOF LEFT JOIN tc c0 ON l.mkt = c0.mkt AND l.x0 > c0.epoch
                ASOF LEFT JOIN tc c1 ON l.mkt = c1.mkt AND l.x1 > c1.epoch
                ASOF LEFT JOIN tc c2 ON l.mkt = c2.mkt AND l.x2 > c2.epoch
                ASOF LEFT JOIN tc c3 ON l.mkt = c3.mkt AND l.x3 > c3.epoch
            )
            SELECT mkt, anchor, t::INTEGER AS t, w::INTEGER AS w,
                   last_epoch::INTEGER AS last_epoch, last_p1::FLOAT AS last_p1,
                   (n2 - n1)::INTEGER AS pre_n,
                   greatest(ta2 - ta1, 0)::FLOAT AS pre_tok_a, greatest(pa2 - pa1, 0)::FLOAT AS pre_pt_a,
                   greatest(tb2 - tb1, 0)::FLOAT AS pre_tok_b, greatest(pb2 - pb1, 0)::FLOAT AS pre_pt_b,
                   (n3 - n2)::INTEGER AS post_n,
                   greatest(ta3 - ta2, 0)::FLOAT AS post_tok_a, greatest(pa3 - pa2, 0)::FLOAT AS post_pt_a,
                   greatest(tb3 - tb2, 0)::FLOAT AS post_tok_b, greatest(pb3 - pb2, 0)::FLOAT AS post_pt_b,
                   u2::FLOAT AS usd_cum, greatest(u2 - u0, 0)::FLOAT AS usd_24h
            FROM j
        ) TO '{SNAP_PARTS}/b={k:02d}.parquet.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{SNAP_PARTS}/b={k:02d}.parquet.part", f"{SNAP_PARTS}/b={k:02d}.parquet")








############################################################
# pricebin_bucket
############################################################
#
# The trade-level view of one bucket: each (mkt, second)
# row splits into its ask part (the taker bought token1 at
# VWAP pt_a/tok_a) and its bid part (the taker sold token1 /
# bought token2), binned by 1-cent p1 (pc = 0..99) and by
# time-to-last-trade bucket tb (0: <5m, 1: <1h, 2: <6h,
# 3: <24h, 4: <3d, 5: <7d, 6: <30d, 7: older).
#
# Used by:
#   - main (below)
############################################################

def pricebin_bucket(con, k):
    tb = "CASE " + " ".join(f"WHEN m.t_last - x.epoch < {e} THEN {i}" for i, e in enumerate(TB_EDGES)) + f" ELSE {len(TB_EDGES)} END"
    con.execute(f"""
        COPY (
            WITH x AS (
                SELECT * FROM read_parquet('{TAPE_DIR}/b={k:02d}.parquet')
            ), s AS (
                SELECT x.mkt, 'a' AS side, ({tb})::TINYINT AS tb, n_a AS n, tok_a AS tok, pt_a AS pt, pt_a / tok_a AS p
                FROM x JOIN read_parquet('{MARKETS_PATH}') m USING (mkt) WHERE tok_a > 0
                UNION ALL
                SELECT x.mkt, 'b' AS side, ({tb})::TINYINT AS tb, n_b AS n, tok_b AS tok, pt_b AS pt, pt_b / tok_b AS p
                FROM x JOIN read_parquet('{MARKETS_PATH}') m USING (mkt) WHERE tok_b > 0
            )
            SELECT mkt, side, tb, least(greatest(floor(100 * p), 0), 99)::TINYINT AS pc,
                   sum(n)::INTEGER AS n, sum(tok)::FLOAT AS tok, sum(pt)::FLOAT AS pt
            FROM s GROUP BY ALL
        ) TO '{BIN_PARTS}/b={k:02d}.parquet.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{BIN_PARTS}/b={k:02d}.parquet.part", f"{BIN_PARTS}/b={k:02d}.parquet")








############################################################
# main
############################################################
#
# Bucket by bucket (resumable: finished parts are kept),
# then each part set is merged into its single cache file
# and the parts are deleted.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    os.makedirs(SNAP_PARTS, exist_ok=True)
    os.makedirs(BIN_PARTS, exist_ok=True)
    t = time.time()


    # STEP 1: per-bucket snapshot and price-bin parts
    # ===============================================
    for k in range(N_BUCKETS):
        if not os.path.exists(f"{SNAP_PARTS}/b={k:02d}.parquet"):
            snapshot_bucket(con, k)
        if not os.path.exists(f"{BIN_PARTS}/b={k:02d}.parquet"):
            pricebin_bucket(con, k)
        print(f"bucket {k:2d} done ({time.time() - t:.0f}s)", flush=True)


    # STEP 2: merge the parts into the two cache files
    # ================================================
    con.execute(f"COPY (SELECT * FROM read_parquet('{SNAP_PARTS}/*.parquet') ORDER BY mkt, anchor) TO '{SNAPSHOTS_PATH}' (FORMAT parquet, COMPRESSION zstd)")
    con.execute(f"COPY (SELECT * FROM read_parquet('{BIN_PARTS}/*.parquet')) TO '{PRICEBINS_PATH}' (FORMAT parquet, COMPRESSION zstd)")
    shutil.rmtree(SNAP_PARTS)
    shutil.rmtree(BIN_PARTS)
    for path in (SNAPSHOTS_PATH, PRICEBINS_PATH):
        n = con.execute(f"SELECT count(*) FROM '{path}'").fetchone()[0]
        print(f"{os.path.basename(path)}: {n:,} rows, {os.path.getsize(path) / 1e6:.0f} MB ({time.time() - t:.0f}s)")








if __name__ == "__main__":
    main()
