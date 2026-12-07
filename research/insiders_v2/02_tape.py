############################################################
#  [*] 02_tape — the compact tape of one era
#
#  The ONE heavy pass per era over the shared tape view
#  (trades_v for v1, trades_v2 for v2). It writes:
#
#    cache/tape_<era>/b=<k>/*.parquet — every fill of the
#        non-updown markets, re-keyed (insiders_common
#        header: mid, wid = hash(address), epoch, block, li,
#        flags, usd, tok, price, fee, cwid), hash-bucketed
#        by market (k = mid % N_BUCKETS) so every later pass
#        holds one bucket in memory
#    cache/entries_<era>.parquet — per (wallet, market) of
#        ALL markets, up/down included: first fill, fills,
#        USD — the wallet-history building block (age,
#        markets entered before a signal). v1 reads it off
#        the shared wallet_market cache instead of the tape
#    cache/addresses_v1.parquet — wid → address of every V1
#        wallet, for the case studies only (V2 wallets are
#        looked up there, few at a time)
#
#  V2 fees: the V2 exchanges charge the OrderFilled fee in
#  USDC both ways; the V1 contracts (still used for a few
#  fills after the switch) took a BUY's fee in tokens worth
#  fee · price — `fee` is stored in USD either way (as in
#  analytics/fees.py). cwid is the taker wallet on a maker
#  row (the export's counterparty), NULL on v1.
#
#    python3 /research/insiders_v2/02_tape.py v1|v2
############################################################


import os
import shutil
import sys

from insiders_common import (
    study_connect, log, save, MARKETS_PATH, TAPE_DIR, CACHE, N_BUCKETS, WALLET_MARKET_PATH,
)

ENTRIES_PATH = {"v1": f"{CACHE}/entries_v1.parquet", "v2": f"{CACHE}/entries_v2.parquet"}

# INS_BLOCKS="lo,hi": smoke-test mode — only that block
# window of the era's view (with INS_CACHE pointing at a
# scratch cache); v1 entries then come off the tape too
BLOCKS = os.environ.get("INS_BLOCKS")
ADDRESSES_PATH = {"v1": f"{CACHE}/addresses_v1.parquet", "v2": f"{CACHE}/addresses_v2.parquet"}








############################################################
# block_window
############################################################
#
# The smoke-test block filter on a view alias — TRUE in a
# normal run, "alias.block >= lo AND alias.block < hi" when
# INS_BLOCKS is set (block is the view's raw column, so
# parquet row groups are pruned).
#
# Used by:
#   - write_tape, write_entries (below)
############################################################

def block_window(alias):
    if not BLOCKS:
        return "TRUE"
    lo, hi = (int(x) for x in BLOCKS.split(","))
    return f"{alias}.block >= {lo} AND {alias}.block < {hi}"








############################################################
# write_tape
############################################################
#
# Streams the era's view through the market table into the
# hive-partitioned compact tape (an existing one is
# replaced). Rows of markets the table does not know are
# dropped — the table is the union of both market lists,
# so none are expected (the summary counts them).
#
# Used by:
#   - main (below)
############################################################

def write_tape(con, era):
    out = TAPE_DIR[era]
    if os.path.isdir(out):
        shutil.rmtree(out)
    src = "trades_v" if era == "v1" else "trades_v2"
    fee = "0" if era == "v1" else "CASE WHEN t.exchange IN (1, 2) AND t.direction = 'BUY' THEN t.fee * t.price ELSE t.fee END"
    cwid = "NULL" if era == "v1" else "CASE WHEN t.role = 'maker' AND t.counterparty <> '' THEN hash(t.counterparty) END"
    con.execute(f"""
        COPY (
            SELECT m.mid, hash(t.address) AS wid, t.epoch::INTEGER AS epoch, t.block::INTEGER AS block,
                   t.log_index::INTEGER AS li,
                   ((t.role = 'maker')::INTEGER + 2 * (t.direction = 'BUY')::INTEGER
                    + 4 * (t.side = 'token1')::INTEGER)::UTINYINT AS flags,
                   t.usd::FLOAT AS usd, t.tok::FLOAT AS tok, t.price::DOUBLE AS price, ({fee})::FLOAT AS fee,
                   ({cwid})::UBIGINT AS cwid, m.mid % {N_BUCKETS} AS b
            FROM {src} t
            JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
            WHERE NOT m.updown AND {block_window('t')}
        ) TO '{out}' (FORMAT parquet, PARTITION_BY (b), COMPRESSION zstd)
    """)








############################################################
# write_entries
############################################################
#
# Per (wallet, market) history of ALL markets: v2 from the
# tape view, v1 from the shared wallet_market cache (built
# from trades_v, so it is the same history without another
# 1.2B-row pass) plus its wid → address dictionary.
#
# Used by:
#   - main (below)
############################################################

def write_entries(con, era):
    if era == "v1" and not BLOCKS:
        # wallet_market is already one row per (wallet,
        # market): stream it, never materialize 178M rows
        con.execute(f"""
            COPY (
                SELECT hash(w.address) AS wid, m.mid, w.first_epoch::INTEGER AS first_epoch,
                       w.n_trades::INTEGER AS n, w.usd_vol AS usd
                FROM read_parquet('{WALLET_MARKET_PATH}') w
                JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
            ) TO '{ENTRIES_PATH[era]}' (FORMAT parquet, COMPRESSION zstd)
        """)
        con.execute(f"""
            COPY (SELECT DISTINCT hash(address) AS wid, address FROM read_parquet('{WALLET_MARKET_PATH}'))
            TO '{ADDRESSES_PATH[era]}' (FORMAT parquet, COMPRESSION zstd)
        """)
        return
    # the V2 era has ~10^9 rows over ~10^7 (wallet, market)
    # groups: no address strings in the aggregate (08_cases
    # looks up the few addresses it prints)
    con.execute(f"""
        COPY (
            SELECT hash(t.address) AS wid, m.mid, min(t.epoch)::INTEGER AS first_epoch, count(*)::INTEGER AS n,
                   sum(t.usd) AS usd
            FROM {"trades_v" if era == "v1" else "trades_v2"} t
            JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
            WHERE {block_window('t')}
            GROUP BY 1, 2
        ) TO '{ENTRIES_PATH[era]}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# main
############################################################
#
# Tape → entries → a per-bucket summary of what was written
# (rows, maker rows, maker USD) for the findings' data
# section.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    era = sys.argv[1]
    con = study_connect()


    # STEP 1: the compact tape of the non-updown markets
    # ==================================================
    log(f"{era}: writing the compact tape")
    write_tape(con, era)


    # STEP 2: per-(wallet, market) entries of every market
    # ====================================================
    log(f"{era}: writing the wallet entries")
    write_entries(con, era)


    # STEP 3: what landed on disk
    # ===========================
    summary = con.execute(f"""
        SELECT b, count(*) AS rows, count(*) FILTER (WHERE is_maker(flags)) AS maker_rows,
               sum(usd) FILTER (WHERE is_maker(flags)) AS maker_usd, count(DISTINCT mid) AS markets,
               min(epoch) AS first_epoch, max(epoch) AS last_epoch, sum(fee) AS fee_usd
        FROM read_parquet('{TAPE_DIR[era]}/*/*.parquet', hive_partitioning = true)
        GROUP BY b ORDER BY b
    """).df()
    save(summary, f"tape_summary_{era}", echo=False)
    n_e = con.execute(f"SELECT count(*), count(DISTINCT wid) FROM read_parquet('{ENTRIES_PATH[era]}')").fetchone()
    log(f"{era}: tape rows {summary.rows.sum():,} (maker {summary.maker_rows.sum():,}, "
        f"${summary.maker_usd.sum() / 1e9:.2f}B maker USD) in {summary.markets.sum():,} markets; "
        f"entries {n_e[0]:,} for {n_e[1]:,} wallets")








if __name__ == "__main__":
    main()
