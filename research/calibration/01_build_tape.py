############################################################
#  [*] calibration/01_build_tape — the study's compact tape
#
#  The ONE pass over trades_v. Keeps only role='maker' rows
#  (one per maker fill at the maker's limit price — the
#  market-level price series) and compresses them to one row
#  per (market, second), the fills split by the side the
#  TAKER took:
#
#    a (ask) — maker short token1 → the taker bought token1
#              (or sold token2): what buying token1 cost
#    b (bid) — maker long token1  → the taker sold token1
#              (or bought token2)
#
#  Outputs (cache/, gitignored):
#    markets.parquet   — markets_v + integer id `mkt` +
#                        epoch end/created + per-market tape
#                        stats (t0, t_last, fills, USD vol)
#    tape/b=NN.parquet — per (mkt, epoch): n_a, tok_a, pt_a,
#                        n_b, tok_b, pt_b, usd; sorted by
#                        (mkt, epoch) in 32 hash buckets
#                        (mkt % 32), so later passes hold one
#                        bucket in memory at a time
#  pt = Σ p1·tok, so VWAP(p1) = pt / tok on any slice.
#
#  Resumable: a finished stage is skipped on rerun (delete
#  cache/ to rebuild from scratch). 02_build_snapshots.py
#  reads everything written here. Smoke test on the first
#  months of tape: add -e CALIB_CACHE=/research/calibration/
#  cache/smoke -e CALIB_MAX_BLOCK=48000000 -e CALIB_RESULTS=
#  /research/calibration/cache/smoke/results to every script.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/01_build_tape.py
############################################################


import glob
import os
import shutil
import time

from calib_lib import CACHE, MARKETS_PATH, MAX_BLOCK, N_BUCKETS, TAPE_DIR, open_con

# unaggregated maker fills, partitioned by bucket — scratch
RAW_DIR = f"{CACHE}/raw_fills"
RAW_DONE = f"{RAW_DIR}/_DONE"
MK_PATH = f"{CACHE}/markets_base.parquet"








############################################################
# build_market_ids
############################################################
#
# One row per market with a stable integer id (row number
# over condition_id), the dates as UTC epochs, win1 as a
# DOUBLE (it is DECIMAL(2,1) in markets_v) and the study's
# own up/down window label `ud_h` / length `ud_sec`.
#
# ud_h exists because markets_v.updown_horizon only parses
# '-updown-<h>-' slugs: the 5k 'up-or-down-15m-<epoch>'
# slugs of Sep–Oct 2025, the 32k hourly candles ("Bitcoin
# Up or Down - June 7, 7 PM ET") and the 5k daily "Up or
# Down on <date>?" markets all come back NULL there. Here
# they become 15m / 1h / 1d; the ~300 rest (quarterly etc.)
# stay 'other'.
#
# A condition_id appearing twice keeps its lowest market_id
# row, so the id join can never fan a fill out into two
# markets.
#
# Used by:
#   - main (below)
############################################################

def build_market_ids(con):
    con.execute(f"""
        COPY (
            WITH m AS (
                SELECT
                    (row_number() OVER (ORDER BY condition_id) - 1)::INTEGER AS mkt,
                    condition_id, market_id, event_id, question, slug, event_slug,
                    neg_risk, closed, category, updown_horizon, resolved, win1::DOUBLE AS win1,
                    answer1, answer2, gamma_volume,
                    epoch(end_date)::BIGINT AS end_epoch,
                    epoch(created_at)::BIGINT AS created_epoch,
                    CASE
                        WHEN category <> 'crypto_updown' THEN NULL
                        WHEN coalesce(updown_horizon, '') <> '' THEN updown_horizon
                        WHEN regexp_matches(slug, '(updown|up-or-down)-[0-9]+[mh]-[0-9]{{9,}}')
                            THEN regexp_extract(slug, '(updown|up-or-down)-([0-9]+[mh])-', 2)
                        WHEN regexp_matches(slug, '-[0-9]{{1,2}}-?(am|pm)-et(-candle)?$') THEN '1h'
                        WHEN question ILIKE '%up or down on %' THEN '1d'
                        ELSE 'other'
                    END AS ud_h
                FROM markets_v
                QUALIFY row_number() OVER (PARTITION BY condition_id ORDER BY market_id) = 1
            )
            SELECT *,
                   CASE ud_h WHEN '5m' THEN 300 WHEN '15m' THEN 900 WHEN '1h' THEN 3600
                             WHEN '4h' THEN 14400 WHEN '1d' THEN 86400 END AS ud_sec
            FROM m
        ) TO '{MK_PATH}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{MK_PATH}.part", MK_PATH)








############################################################
# write_raw_fills
############################################################
#
# The single heavy scan: every maker fill of the clean tape
# joined to its integer market id and written, unaggregated,
# into 32 bucket partitions. Streaming (a hash join against
# 1M markets + a partitioned write), so it fits the 8 GB
# budget; the aggregation happens per bucket afterwards.
# `bid` is the maker's long1 = +1 (the taker SOLD token1).
#
# Used by:
#   - main (below)
############################################################

def write_raw_fills(con):
    if os.path.exists(RAW_DIR):
        shutil.rmtree(RAW_DIR)
    cap = f"AND t.block < {MAX_BLOCK}" if MAX_BLOCK else ""
    con.execute(f"""
        COPY (
            SELECT
                m.mkt,
                t.epoch::INTEGER AS epoch,
                t.p1::FLOAT AS p1,
                t.tok::FLOAT AS tok,
                t.usd::FLOAT AS usd,
                t.long1 = 1 AS bid,
                (m.mkt % {N_BUCKETS})::INTEGER AS b
            FROM trades_v t
            JOIN read_parquet('{MK_PATH}') m USING (condition_id)
            WHERE t.role = 'maker' {cap}
        ) TO '{RAW_DIR}' (FORMAT parquet, PARTITION_BY (b), COMPRESSION zstd)
    """)
    open(RAW_DONE, "w").close()








############################################################
# aggregate_bucket
############################################################
#
# One bucket of raw fills → one row per (mkt, epoch) with
# the ask/bid split, sorted by (mkt, epoch). The sums stay
# FLOAT on disk (VWAP precision ~1e-7 is plenty); anything
# that accumulates them (cumulative sums) must use DOUBLE.
#
# Used by:
#   - main (below)
############################################################

def aggregate_bucket(con, k):
    out = f"{TAPE_DIR}/b={k:02d}.parquet"
    con.execute(f"""
        COPY (
            SELECT
                mkt, epoch,
                count(*) FILTER (WHERE NOT bid)::INTEGER AS n_a,
                coalesce(sum(tok) FILTER (WHERE NOT bid), 0)::FLOAT AS tok_a,
                coalesce(sum(p1 * tok) FILTER (WHERE NOT bid), 0)::FLOAT AS pt_a,
                count(*) FILTER (WHERE bid)::INTEGER AS n_b,
                coalesce(sum(tok) FILTER (WHERE bid), 0)::FLOAT AS tok_b,
                coalesce(sum(p1 * tok) FILTER (WHERE bid), 0)::FLOAT AS pt_b,
                sum(usd)::FLOAT AS usd
            FROM read_parquet('{RAW_DIR}/b={k}/*.parquet')
            GROUP BY mkt, epoch
            ORDER BY mkt, epoch
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.part", out)








############################################################
# write_markets
############################################################
#
# markets_base + per-market tape stats → markets.parquet:
# t0 / t_last (first / last maker fill, the last one being
# the resolution-time proxy), fill and second counts, USD
# and token volume, lifetime VWAP. Markets that never traded
# keep NULL stats.
#
# Used by:
#   - main (below)
############################################################

def write_markets(con):
    con.execute(f"""
        COPY (
            WITH s AS (
                SELECT mkt,
                       sum(n_a + n_b) AS n_fills, count(*) AS n_secs,
                       min(epoch) AS t0, max(epoch) AS t_last,
                       sum(usd) AS usd, sum(tok_a + tok_b) AS tok,
                       sum(pt_a + pt_b) / nullif(sum(tok_a + tok_b), 0) AS vwap1
                FROM read_parquet('{TAPE_DIR}/*.parquet')
                GROUP BY mkt
            )
            SELECT m.*, s.* EXCLUDE (mkt)
            FROM read_parquet('{MK_PATH}') m LEFT JOIN s USING (mkt)
            ORDER BY mkt
        ) TO '{MARKETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# main
############################################################
#
# Runs the stages in order, skipping what already exists,
# and deletes the raw scratch partitions at the end.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    con.execute("SET TimeZone = 'UTC'")
    os.makedirs(TAPE_DIR, exist_ok=True)
    t = time.time()


    # STEP 1: market ids
    # ==================
    if not os.path.exists(MK_PATH):
        build_market_ids(con)
    print(f"markets_base: {con.execute(f"SELECT count(*) FROM '{MK_PATH}'").fetchone()[0]:,} rows ({time.time() - t:.0f}s)", flush=True)


    # STEP 2: the one pass over trades_v
    # ==================================
    if not os.path.exists(RAW_DONE) and len(glob.glob(f"{TAPE_DIR}/b=*.parquet")) < N_BUCKETS:
        write_raw_fills(con)
        print(f"raw fills written ({time.time() - t:.0f}s)", flush=True)


    # STEP 3: per-bucket (mkt, second) aggregation
    # ============================================
    for k in range(N_BUCKETS):
        if not os.path.exists(f"{TAPE_DIR}/b={k:02d}.parquet"):
            aggregate_bucket(con, k)
            print(f"bucket {k:2d} done ({time.time() - t:.0f}s)", flush=True)


    # STEP 4: per-market stats, then drop the scratch
    # ===============================================
    write_markets(con)
    if os.path.exists(RAW_DIR):
        shutil.rmtree(RAW_DIR)
    n = con.execute(f"SELECT count(*), sum(n_fills), count(t0) FROM '{MARKETS_PATH}'").fetchone()
    rows = con.execute(f"SELECT count(*) FROM read_parquet('{TAPE_DIR}/*.parquet')").fetchone()[0]
    print(f"markets.parquet: {n[0]:,} markets, {n[2]:,} traded, {n[1]:,} maker fills → {rows:,} (mkt, second) rows ({time.time() - t:.0f}s)")








if __name__ == "__main__":
    main()
