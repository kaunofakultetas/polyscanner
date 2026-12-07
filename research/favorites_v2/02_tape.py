############################################################
#  [*] favorites_v2/02_tape — per-second maker tape per era
#
#  The ONE pass over each era's tape (argument `v1` reads
#  trades_v, `v2` reads trades_v2). Keeps only role='maker'
#  rows (one per maker fill at the maker's limit price — the
#  market-level price series) and compresses them to one row
#  per (market, second), split by the side the TAKER took:
#
#    a (ask) — maker short token1 → the taker bought token1
#              (or sold token2): what buying token1 cost
#    b (bid) — maker long token1  → the taker sold token1
#              (or bought token2): 1 - p1 is what buying
#              token2 cost
#
#  pt = Σ p1·tok, so a token1 buyer's VWAP on any slice is
#  pt_a / tok_a and the USD spent is pt_a; a token2 buyer's
#  VWAP is 1 - pt_b / tok_b and the USD spent tok_b - pt_b.
#
#  Outputs (cache/, gitignored):
#    tape_<era>/b=NN.parquet — per (mkt, epoch): n_a, tok_a,
#        pt_a, n_b, tok_b, pt_b; sorted by (mkt, epoch) in 32
#        hash buckets (mkt % 32), so later passes hold one
#        bucket in memory at a time
#    tape_<era>/stats.parquet — per mkt: t0, t_last (first /
#        last maker fill of the era), n_fills, n_secs
#
#  Resumable: finished buckets are skipped on rerun. The
#  unaggregated scratch is deleted at the end.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/02_tape.py v1
############################################################


import glob
import os
import shutil
import sys
import time

from fav_lib import CACHE, MARKETS_PATH, N_BUCKETS, TAPE_DIR, open_con
from research_common import CUTOVER_BLOCK

SOURCE = {"v1": "trades_v", "v2": "trades_v2"}

# The two tapes are read as one: V2 keeps only blocks from
# the exchange switch on, so a chain-decoded pre-switch fill
# in the V2 export can never double a V1 tape row
ERA_BLOCKS = {"v1": "TRUE", "v2": f"t.block >= {CUTOVER_BLOCK}"}








############################################################
# write_raw_fills
############################################################
#
# The single heavy scan: every maker fill of the era joined
# to its integer market id and written, unaggregated, into
# 32 bucket partitions (a streaming hash join + partitioned
# write, so it fits the 8 GB budget). `bid` is the maker's
# long1 = +1 (the taker SOLD token1-equivalent).
#
# Used by:
#   - main (below)
############################################################

def write_raw_fills(con, era, raw_dir):
    if os.path.exists(raw_dir):
        shutil.rmtree(raw_dir)
    con.execute(f"""
        COPY (
            SELECT
                m.mkt,
                t.epoch::INTEGER AS epoch,
                t.p1::FLOAT AS p1,
                t.tok::FLOAT AS tok,
                t.long1 = 1 AS bid,
                (m.mkt % {N_BUCKETS})::INTEGER AS b
            FROM {SOURCE[era]} t
            JOIN (SELECT mkt, condition_id FROM read_parquet('{MARKETS_PATH}')) m USING (condition_id)
            WHERE t.role = 'maker' AND t.tok > 0 AND {ERA_BLOCKS[era]}
        ) TO '{raw_dir}' (FORMAT parquet, PARTITION_BY (b), COMPRESSION zstd)
    """)
    open(f"{raw_dir}/_DONE", "w").close()








############################################################
# aggregate_bucket
############################################################
#
# One bucket of raw fills → one row per (mkt, epoch) with
# the ask/bid split, sorted by (mkt, epoch). Sums stay FLOAT
# on disk (VWAP precision ~1e-7 is plenty); anything that
# accumulates them over many seconds must cast to DOUBLE.
#
# Used by:
#   - main (below)
############################################################

def aggregate_bucket(con, raw_dir, tape_dir, k):
    out = f"{tape_dir}/b={k:02d}.parquet"
    con.execute(f"""
        COPY (
            SELECT
                mkt, epoch,
                count(*) FILTER (WHERE NOT bid)::INTEGER AS n_a,
                coalesce(sum(tok) FILTER (WHERE NOT bid), 0)::FLOAT AS tok_a,
                coalesce(sum(p1 * tok) FILTER (WHERE NOT bid), 0)::FLOAT AS pt_a,
                count(*) FILTER (WHERE bid)::INTEGER AS n_b,
                coalesce(sum(tok) FILTER (WHERE bid), 0)::FLOAT AS tok_b,
                coalesce(sum(p1 * tok) FILTER (WHERE bid), 0)::FLOAT AS pt_b
            FROM read_parquet('{raw_dir}/b={k}/*.parquet')
            GROUP BY mkt, epoch
            ORDER BY mkt, epoch
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.part", out)








############################################################
# write_stats
############################################################
#
# Per-market stats of the era's tape: first / last maker
# fill second (t_last is the V1 resolution-time proxy where
# no chain resolution time exists), fill and second counts.
#
# Used by:
#   - main (below)
############################################################

def write_stats(con, tape_dir):
    con.execute(f"""
        COPY (
            SELECT mkt, min(epoch) AS t0, max(epoch) AS t_last, sum(n_a + n_b) AS n_fills, count(*) AS n_secs
            FROM read_parquet('{tape_dir}/b=*.parquet')
            GROUP BY mkt ORDER BY mkt
        ) TO '{tape_dir}/stats.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# main
############################################################
#
# Runs the stages for the era given on the command line,
# skipping what already exists, and deletes the raw scratch.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    era = sys.argv[1]
    tape_dir, raw_dir = TAPE_DIR[era], f"{CACHE}/raw_{era}"
    os.makedirs(tape_dir, exist_ok=True)
    con = open_con()
    t = time.time()


    # STEP 1: the one pass over the era's tape
    # ========================================
    if not os.path.exists(f"{raw_dir}/_DONE") and len(glob.glob(f"{tape_dir}/b=*.parquet")) < N_BUCKETS:
        write_raw_fills(con, era, raw_dir)
        print(f"{era}: raw fills written ({time.time() - t:.0f}s)", flush=True)


    # STEP 2: per-bucket (mkt, second) aggregation
    # ============================================
    for k in range(N_BUCKETS):
        if not os.path.exists(f"{tape_dir}/b={k:02d}.parquet"):
            aggregate_bucket(con, raw_dir, tape_dir, k)
            print(f"{era}: bucket {k:2d} done ({time.time() - t:.0f}s)", flush=True)


    # STEP 3: per-market stats, then drop the scratch
    # ===============================================
    write_stats(con, tape_dir)
    if os.path.exists(raw_dir):
        shutil.rmtree(raw_dir)
    n = con.execute(f"SELECT count(*), sum(n_fills), sum(n_secs) FROM '{tape_dir}/stats.parquet'").fetchone()
    print(f"{era}: {n[0]:,} markets, {n[1]:,} maker fills → {n[2]:,} (mkt, second) rows ({time.time() - t:.0f}s)")








if __name__ == "__main__":
    main()
