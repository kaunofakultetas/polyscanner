############################################################
#  [*] 03_tape — the compact tape of one era
#
#  The ONE heavy pass per era over the shared tape view
#  (trades_v for v1, trades_v2 for v2). It writes
#  cache/tape_<era>/b=<k>.parquet (k = mid % N_BUCKETS),
#  each bucket sorted by (mid, epoch), columns as in the
#  makers_common header:
#
#    v1  every fill (maker AND taker rows — the taker rows
#        feed the takers' informedness history) of the
#        non-updown markets and the up/down sample; plus
#        the V2 maker fills of the first MARGIN after the
#        switch, flagged reference-only (bit 3), so V1
#        markouts near the switch see the later prices
#    v2  every MAKER fill of the same markets (the maker
#        row's counterparty IS the taker, so V2 taker rows
#        add nothing a maker study needs; 04_fees reads the
#        taker fees off trades_v2 itself); plus the V1
#        maker fills of the last MARGIN before the switch,
#        reference-only (pre-fill mids, prior-24h volume)
#
#  V2 fees: the V2 exchanges charge the OrderFilled fee in
#  USDC both ways; the V1 contracts (still used for a few
#  fills after the switch) took a BUY's fee in tokens worth
#  fee · price — `fee` is stored in USD either way (as in
#  analytics/fees.py). V1 rows carry fee 0 (no fee on the
#  tape; V1 makers paid none).
#
#    python3 /research/makers_v2/03_tape.py v1|v2
############################################################


import glob
import os
import shutil
import sys

from makers_common import (
    study_connect, log, save, buckets, tape_path, MARKETS_PATH, WALLETS_PATH, TAPE_DIR, N_BUCKETS,
    CUTOVER_EPOCH, CUTOVER_BLOCK, MARGIN, F_REF,
)








############################################################
# source_sql
############################################################
#
# The SELECT of one era's rows in compact form: the era's
# own rows (v1: maker and taker, v2: maker) plus the other
# era's maker rows inside MARGIN of the switch, flagged
# F_REF. Markets: non-updown, or in the up/down sample.
#
# Used by:
#   - write_partitioned (below)
############################################################

def source_sql(era):
    keep = "(NOT m.updown OR m.ud_sample)"
    v1 = f"""
        SELECT m.mid, t.epoch::INTEGER AS epoch,
               ((t.role = 'maker')::INTEGER + 2 * (t.direction = 'BUY')::INTEGER + 4 * (t.side = 'token1')::INTEGER
                {{ref}})::UTINYINT AS flags,
               t.usd::FLOAT AS usd, t.tok::FLOAT AS tok, t.price::FLOAT AS price, 0::FLOAT AS fee,
               w.wid, NULL::INTEGER AS cwid
        FROM trades_v t
        JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
        JOIN read_parquet('{WALLETS_PATH}') w ON w.address = t.address
        WHERE {keep} {{where}}
    """
    v2 = f"""
        SELECT m.mid, t.epoch::INTEGER AS epoch,
               (1 + 2 * (t.direction = 'BUY')::INTEGER + 4 * (t.side = 'token1')::INTEGER {{ref}})::UTINYINT AS flags,
               t.usd::FLOAT AS usd, t.tok::FLOAT AS tok, t.price::FLOAT AS price,
               (CASE WHEN t.exchange IN (1, 2) AND t.direction = 'BUY' THEN t.fee * t.price ELSE t.fee END)::FLOAT
                   AS fee,
               w.wid, c.wid AS cwid
        FROM trades_v2 t
        JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
        JOIN read_parquet('{WALLETS_PATH}') w ON w.address = t.address
        LEFT JOIN read_parquet('{WALLETS_PATH}') c ON c.address = t.counterparty
        WHERE t.role = 'maker' AND {keep} {{where}}
    """
    if era == "v1":
        own = v1.format(ref="", where="")
        other = v2.format(ref=f"+ {F_REF}", where=f"AND t.epoch < {CUTOVER_EPOCH + MARGIN}")
    else:
        own = v2.format(ref="", where="")
        # the raw block column prunes users.parquet row groups
        # (epoch is a cast in the view); 90k blocks ≈ 2.1 days
        other = v1.format(ref=f"+ {F_REF}", where=f"AND t.role = 'maker' AND t.block >= {CUTOVER_BLOCK - 90000} "
                                                  f"AND t.epoch >= {CUTOVER_EPOCH - MARGIN}")
    return f"{own} UNION ALL {other}"








############################################################
# write_partitioned
############################################################
#
# Streams the era's rows into a hive-partitioned scratch
# folder (tape_<era>/b=<k>/…, unsorted), replacing any
# earlier tape of the era.
#
# Used by:
#   - main (below)
############################################################

def write_partitioned(con, era):
    out = TAPE_DIR[era]
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    con.execute(f"""
        COPY (SELECT *, mid % {N_BUCKETS} AS b FROM ({source_sql(era)}))
        TO '{out}' (FORMAT parquet, PARTITION_BY (b), COMPRESSION zstd)
    """)








############################################################
# sort_bucket
############################################################
#
# Rewrites one scratch partition as the sorted bucket file
# tape_<era>/b=<k>.parquet (sorted runs of mid / epoch
# compress far better and let the engine read one market
# block at a time), then drops the scratch folder.
#
# Used by:
#   - main (below)
############################################################

def sort_bucket(con, era, b):
    part = f"{TAPE_DIR[era]}/b={b}"
    if not glob.glob(f"{part}/*.parquet"):
        return
    con.execute(f"""
        COPY (SELECT mid, epoch, flags, usd, tok, price, fee, wid, cwid FROM read_parquet('{part}/*.parquet')
              ORDER BY mid, epoch)
        TO '{tape_path(era, b)}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)
    """)
    shutil.rmtree(part)








############################################################
# main
############################################################
#
# Partitioned write → per-bucket sort → a summary of what
# landed on disk (rows by role / reference flag, maker USD,
# markets) for the findings' data section.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    era = sys.argv[1]
    con = study_connect()


    # STEP 1: the era's rows, partitioned by market bucket
    # ====================================================
    log(f"{era}: writing the partitioned tape")
    write_partitioned(con, era)


    # STEP 2: sort every bucket by (mid, epoch)
    # =========================================
    for b in buckets():
        sort_bucket(con, era, b)
    log(f"{era}: buckets sorted")


    # STEP 3: what landed on disk
    # ===========================
    summary = con.execute(f"""
        SELECT is_ref(flags) AS ref, is_maker(flags) AS maker, count(*) AS rows, sum(usd) AS usd,
               count(DISTINCT mid) AS markets, min(epoch) AS first_epoch, max(epoch) AS last_epoch,
               sum(fee) AS fee_usd, count(*) FILTER (WHERE cwid IS NULL) AS no_cwid
        FROM read_parquet('{tape_path(era)}')
        GROUP BY 1, 2 ORDER BY 1, 2
    """).df()
    save(summary, f"tape_summary_{era}")
    size = sum(os.path.getsize(p) for p in glob.glob(tape_path(era))) / 1e9
    log(f"{era}: tape {summary.rows.sum():,} rows, {size:.2f} GB")








if __name__ == "__main__":
    main()
