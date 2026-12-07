############################################################
#  [*] signals/02_fills — the study's one heavy tape pass
#
#  Every fill (maker AND taker rows — wallet-level flow
#  needs each wallet's own fills, the market price series
#  uses the maker rows) of the sample markets, re-keyed to
#  integer ids and written unaggregated into N_BUCKETS hash
#  partitions by market (mkt % N_BUCKETS), so the feature
#  pass can hold one bucket in memory at a time:
#
#    fills/b=NN/*.parquet — mkt, epoch, wid, maker, long1,
#                           usd, tok, p1
#
#  Sample markets: every resolved market with fills, except
#  crypto_updown, which is hash-sampled (1 in
#  UPDOWN_SAMPLE by mkt) — its 2026 volume dwarfs the rest
#  of the tape and it is analysed separately anyway.
#
#  Streaming (two hash joins against small dimension tables
#  + a partitioned write), so it fits the 8 GB budget. A
#  _DONE marker makes a rerun skip the pass; delete
#  cache/fills to rebuild. Smoke test: -e SIG_MAX_BLOCK=...
#  with -e SIG_CACHE=/research/signals/cache/smoke.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/02_fills.py
############################################################


import os
import shutil
import time

from signals_lib import FILLS_DIR, MARKETS_PATH, MAX_BLOCK, N_BUCKETS, UPDOWN_SAMPLE, WALLETS_PATH, open_con

DONE = f"{FILLS_DIR}/_DONE"








############################################################
# write_fills
############################################################
#
# The single scan of trades_v. `long1` is +1 when the row
# is long token1 (BUY token1 or SELL token2); p1 is the
# token1-equivalent price; `maker` marks role = 'maker'.
# Sizes are FLOAT (the tape rounds usd/tok to cents anyway),
# epochs INTEGER (the tape ends in 2026).
#
# Used by:
#   - main (below)
############################################################

def write_fills(con):
    if os.path.exists(FILLS_DIR):
        shutil.rmtree(FILLS_DIR)
    cap = f"AND t.block < {MAX_BLOCK}" if MAX_BLOCK else ""
    con.execute(f"""
        CREATE TEMP TABLE sample_m AS
        SELECT condition_id, mkt
        FROM read_parquet('{MARKETS_PATH}')
        WHERE resolved AND n_fills > 0
          AND (category <> 'crypto_updown' OR mkt % {UPDOWN_SAMPLE} = 0)
    """)
    con.execute(f"CREATE TEMP TABLE wal AS SELECT address, wid FROM read_parquet('{WALLETS_PATH}')")
    con.execute(f"""
        COPY (
            SELECT
                m.mkt,
                t.epoch::INTEGER AS epoch,
                w.wid,
                t.role = 'maker' AS maker,
                t.long1::TINYINT AS long1,
                t.usd::FLOAT AS usd,
                t.tok::FLOAT AS tok,
                t.p1::FLOAT AS p1,
                (m.mkt % {N_BUCKETS})::INTEGER AS b
            FROM trades_v t
            JOIN sample_m m USING (condition_id)
            JOIN wal w USING (address)
            WHERE TRUE {cap}
        ) TO '{FILLS_DIR}' (FORMAT parquet, PARTITION_BY (b), COMPRESSION zstd, ROW_GROUP_SIZE 500000)
    """)
    open(DONE, "w").close()








if __name__ == "__main__":
    con = open_con()
    if os.path.exists(DONE):
        print("fills: cached")
    else:
        t = time.time()
        write_fills(con)
        print(f"fills written in {time.time() - t:.0f}s", flush=True)
    print(con.execute(f"""
        SELECT b, count(*) AS rows, count(DISTINCT mkt) AS markets
        FROM read_parquet('{FILLS_DIR}/*/*.parquet', hive_partitioning = true)
        GROUP BY b ORDER BY b
    """).df().to_string(index=False))
