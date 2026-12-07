############################################################
#  [*] structure_v2/02_tape — the compact maker tape per era
#
#  ONE pass over an era's tape (v1 = trades_v, v2 =
#  trades_v2). Keeps only role='maker' rows of non-up/down
#  markets — one row per maker fill at the maker's limit
#  price, the market-level price series (brief rule 1) — and
#  compresses them to one row per (market, second), the
#  fills split by the side the TAKER took:
#
#    a (ask) — maker short token1 → the taker bought token1
#              (or sold token2): what BUYING token1 cost
#    b (bid) — maker long token1  → the taker sold token1
#              (or bought token2): what SELLING token1 paid,
#              i.e. buying token2 cost 1 - p1
#
#  Per (mkt, epoch): n_a, tok_a, pt_a (Σ p1·tok), hi_a (the
#  highest ask p1 paid in that second — a sweep's worst
#  price), n_b, tok_b, pt_b, lo_b (the lowest bid p1), usd.
#  VWAP(p1) = pt / tok on any slice.
#
#  Outputs (cache/, gitignored):
#    tape_<era>/b=NN.parquet — sorted by (mkt, epoch), 32
#        hash buckets (mkt % 32): later passes hold one
#        bucket in memory at a time
#    tape_stats_<era>.parquet — per market: t0 / t_last
#        (first / last maker fill), fills, seconds, USD, and
#        p_last (token1 price of the last second)
#    blockmap_<era>.parquet — first fill time per 50 blocks
#
#  Resumable: a finished bucket is skipped on rerun; the raw
#  scratch partitions are deleted at the end.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/02_tape.py v1
#    (… 02_tape.py v2 once the V2 export is complete)
############################################################


import os
import shutil
import sys
import time

from structure_lib import CACHE, MARKETS_PATH, N_BUCKETS, log, open_con, tape_dir

# the era's source view (research_common STEP 2 / STEP 4)
SOURCE = {"v1": "trades_v", "v2": "trades_v2"}








############################################################
# write_raw_fills
############################################################
#
# The single heavy scan: every maker fill of a non-up/down
# market joined to its integer id and written, unaggregated,
# into 32 bucket partitions. Streaming (a hash join against
# the 2.7M-row dictionary + a partitioned write), so it fits
# the 8 GB budget; aggregation happens per bucket afterwards.
# `bid` is the maker's long1 = +1 (the taker SOLD token1).
#
# Used by:
#   - main (below)
############################################################

def write_raw_fills(con, era, raw):
    if os.path.exists(raw):
        shutil.rmtree(raw)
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
            FROM {SOURCE[era]} t
            JOIN (SELECT mkt, condition_id FROM read_parquet('{MARKETS_PATH}') WHERE NOT ud) m USING (condition_id)
            WHERE t.role = 'maker'
        ) TO '{raw}' (FORMAT parquet, PARTITION_BY (b), COMPRESSION zstd)
    """)
    open(f"{raw}/_DONE", "w").close()








############################################################
# aggregate_bucket
############################################################
#
# One bucket of raw fills → one row per (mkt, epoch) with
# the ask/bid split, sorted by (mkt, epoch). Sums stay FLOAT
# on disk (VWAP precision ~1e-7 is plenty); anything that
# accumulates them must cast to DOUBLE first.
#
# Used by:
#   - main (below)
############################################################

def aggregate_bucket(con, raw, out_dir, k):
    out = f"{out_dir}/b={k:02d}.parquet"
    if os.path.exists(out):
        return
    con.execute(f"""
        COPY (
            SELECT
                mkt, epoch,
                count(*) FILTER (WHERE NOT bid)::INTEGER AS n_a,
                coalesce(sum(tok) FILTER (WHERE NOT bid), 0)::FLOAT AS tok_a,
                coalesce(sum(p1 * tok) FILTER (WHERE NOT bid), 0)::FLOAT AS pt_a,
                max(p1) FILTER (WHERE NOT bid)::FLOAT AS hi_a,
                count(*) FILTER (WHERE bid)::INTEGER AS n_b,
                coalesce(sum(tok) FILTER (WHERE bid), 0)::FLOAT AS tok_b,
                coalesce(sum(p1 * tok) FILTER (WHERE bid), 0)::FLOAT AS pt_b,
                min(p1) FILTER (WHERE bid)::FLOAT AS lo_b,
                sum(usd)::FLOAT AS usd
            FROM read_parquet('{raw}/b={k}/*.parquet')
            GROUP BY mkt, epoch
            ORDER BY mkt, epoch
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.part", out)








############################################################
# write_stats
############################################################
#
# Per-market tape statistics of the era: first / last maker
# fill (t0 / t_last), fill and second counts, USD volume,
# the last second's token1 VWAP (p_last).
#
# Used by:
#   - main (below)
############################################################

def write_stats(con, era, out_dir):
    path = f"{CACHE}/tape_stats_{era}.parquet"
    con.execute(f"""
        COPY (
            SELECT mkt, min(epoch) AS t0, max(epoch) AS t_last,
                   sum(n_a + n_b)::BIGINT AS n_fills, count(*)::BIGINT AS n_secs, sum(usd::DOUBLE) AS usd,
                   arg_max(coalesce((pt_a + pt_b) / nullif(tok_a + tok_b, 0), hi_a, lo_b), epoch) AS p_last
            FROM read_parquet('{out_dir}/*.parquet')
            GROUP BY mkt ORDER BY mkt
        ) TO '{path}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{path}.part", path)
    return con.execute(f"SELECT count(*), sum(n_fills), sum(n_secs), sum(usd) FROM read_parquet('{path}')").fetchone()








############################################################
# write_blockmap
############################################################
#
# Block → time for the era: the first fill epoch of every
# 50-block bucket (~100 s). The chain-only V2 markets carry
# only their creation BLOCK; 06_sets.py interpolates it here
# to know when a neg-risk leg existed.
#
# Used by:
#   - main (below)
############################################################

def write_blockmap(con, era):
    path = f"{CACHE}/blockmap_{era}.parquet"
    con.execute(f"""
        COPY (SELECT block // 50 * 50 AS block, min(epoch) AS epoch FROM {SOURCE[era]} GROUP BY 1 ORDER BY 1)
        TO '{path}.part' (FORMAT parquet)
    """)
    os.replace(f"{path}.part", path)








############################################################
# main
############################################################
#
# Runs the stages of one era in order, skipping finished
# buckets, and deletes the raw scratch at the end.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    era = sys.argv[1]
    con = open_con()
    raw = f"{CACHE}/raw_{era}"
    out_dir = tape_dir(era)
    os.makedirs(out_dir, exist_ok=True)
    t = time.time()


    # STEP 1: the heavy scan (skipped when the raw partitions
    # or every bucket already exist)
    # =======================================================
    done = all(os.path.exists(f"{out_dir}/b={k:02d}.parquet") for k in range(N_BUCKETS))
    if not done and not os.path.exists(f"{raw}/_DONE"):
        write_raw_fills(con, era, raw)
        log(f"{era}: raw fills written ({time.time() - t:.0f}s)")


    # STEP 2: per-bucket aggregation
    # ==============================
    for k in range(N_BUCKETS):
        aggregate_bucket(con, raw, out_dir, k)
    log(f"{era}: {N_BUCKETS} buckets aggregated ({time.time() - t:.0f}s)")


    # STEP 3: per-market stats, then drop the scratch
    # ===============================================
    n_mk, n_fills, n_secs, usd = write_stats(con, era, out_dir)
    log(f"{era}: {n_mk:,} markets, {n_fills:,} maker fills in {n_secs:,} market-seconds, ${usd / 1e9:.2f}B")
    if os.path.exists(raw):
        shutil.rmtree(raw)
    if not os.path.exists(f"{CACHE}/blockmap_{era}.parquet"):
        write_blockmap(con, era)








if __name__ == "__main__":
    main()
