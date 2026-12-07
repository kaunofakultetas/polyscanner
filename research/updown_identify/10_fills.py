############################################################
#  [*] 10_fills — maker fills of the truth markets (V1 tape)
#
#  The price co-movement method (12_comovement.py) needs the
#  market-level price path of each truth market: its
#  role='maker' fills (one per maker fill, at the maker's
#  limit price — the brief's market-level rule) inside
#  [start − PRE, end). The V1 tape covers the truth markets
#  whose window ends before the cutover (2026-04-28 11:50);
#  later truth windows (≈ 6 days) are left out.
#
#  One bounded pass over trades_v (the tape is time-ordered,
#  so the epoch range prunes row groups), written as
#
#    cache/fills.parquet — mk (int, truth row), epoch,
#        block, log_index, p1 (token1 = Up price), usd
#
#  sorted by (mk, block, log_index).
############################################################


import os
import sys
import time

sys.path.insert(0, "/research/common")
from research_common import CUTOVER_EPOCH, connect  # noqa: E402

CACHE = "/research/updown_identify/cache"
PRE = 300








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    out = f"{CACHE}/fills.parquet"
    if os.path.exists(out):
        print("fills.parquet exists")
        return
    con = connect(threads=2, memory="8GB", temp=f"{CACHE}/tmp")


    # STEP 1: the truth markets the tape can cover
    # ============================================
    con.execute(f"""
        CREATE TEMP TABLE m AS
        SELECT row_number() OVER (ORDER BY start, horizon, asset)::INTEGER - 1 AS mk, condition_id, start, "end"
        FROM read_parquet('{CACHE}/truth.parquet')
        WHERE "end" <= {CUTOVER_EPOCH}
    """)
    lo, hi, n = con.execute('SELECT min(start) - 300, max("end"), count(*) FROM m').fetchone()
    print(f"markets on the tape: {n:,}")
    con.execute(f"COPY m TO '{CACHE}/fills_markets.parquet' (FORMAT parquet)")


    # STEP 2: one pass over the tape's epoch range
    # ============================================
    t = time.time()
    con.execute(f"""
        COPY (
            SELECT m.mk, t.epoch::INTEGER AS epoch, t.block::INTEGER AS block, t.log_index::INTEGER AS log_index,
                   t.p1, t.usd
            FROM trades_v t JOIN m USING (condition_id)
            WHERE t.epoch BETWEEN {lo} AND {hi} AND t.role = 'maker'
              AND t.epoch >= m.start - {PRE} AND t.epoch < m."end"
            ORDER BY m.mk, t.block, t.log_index
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)
    """)
    os.replace(f"{out}.part", out)
    rows = con.execute(f"SELECT count(*), count(DISTINCT mk) FROM read_parquet('{out}')").fetchone()
    print(f"maker fills: {rows[0]:,} in {rows[1]:,} markets ({time.time() - t:.0f}s)")








if __name__ == "__main__":
    main()
