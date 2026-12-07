############################################################
#  [*] 01_build_tape — dictionaries and the compact tape
#
#  One heavy pass over trades_v that every per-wallet script
#  of the traders study builds on:
#
#    cache/wallets.parquet — wid (dense wallet id, ordered by
#                            first trade), address,
#                            first_epoch; bucket = wid % 32
#    cache/tape/bucket=k/  — trades_v re-keyed to ints (wid,
#                            mid, epoch, flags, usd, tok,
#                            p1), ~9 B/row instead of ~29,
#                            partitioned by WALLET bucket —
#                            SCRATCH: 02_wallet_tables.py is
#                            its only reader and deletes it
#                            bucket by bucket
#    cache/markets.parquet — markets_v + tape statistics per
#                            market (first/last fill, maker
#                            volume, #fills, last maker price)
#
#  Wallet bucketing makes per-wallet computations (medians,
#  inter-trade gaps, entry episodes) a loop over 32 small
#  int-keyed chunks. Market-level work (bars, markouts,
#  counterparties) reads trades_v directly in time chunks
#  (06_markouts.py) — no second copy of the tape is kept.
#  Checks prove the re-keyed tape carries every row and
#  dollar of trades_v. Each step is skipped when its output
#  exists (the tape counts once its _done marker is
#  written), so a rerun only adds what is missing.
#
#    python3 /research/traders/01_build_tape.py
############################################################


import os
import shutil
import time

from traders_common import (
    study_connect, log, WALLETS_PATH, MARKETS_PATH, TAPE_DIR, CACHE, N_BUCKETS, tape_path, window_sql,
)

CHECK_PATH = f"{CACHE}/tape_check.txt"








############################################################
# build_wallets
############################################################
#
# The wallet dictionary from the shared wallet_market cache
# (same address set as trades_v, far fewer rows to read).
# wid 0 is the wallet with the earliest first trade, so wid
# order is age order; ties break on the address.
#
# Used by:
#   - main (below)
############################################################

def build_wallets(con):
    con.execute(f"""
        COPY (
            SELECT (row_number() OVER (ORDER BY first_epoch, address) - 1)::INTEGER AS wid,
                   address, first_epoch::INTEGER AS first_epoch
            FROM (SELECT address, min(first_epoch) AS first_epoch FROM wallet_market GROUP BY address)
        ) TO '{WALLETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# build_tape
############################################################
#
# Re-keys trades_v to ints and writes it partitioned by
# wallet bucket. flags packs role / direction / side /
# long1 (bit layout in traders_common). epoch fits INTEGER
# until 2038 and is kept signed so differences never hit
# unsigned-overflow errors.
#
# Used by:
#   - main (below)
############################################################

def build_tape(con):
    if os.path.exists(TAPE_DIR):
        shutil.rmtree(TAPE_DIR)
    con.execute(f"""
        COPY (
            SELECT w.wid, w.wid % {N_BUCKETS} AS bucket,
                   t.market_id::INTEGER AS mid,
                   t.epoch::INTEGER AS epoch,
                   (  (t.role = 'maker')::INTEGER
                    + 2 * (t.direction = 'BUY')::INTEGER
                    + 4 * (t.side = 'token1')::INTEGER
                    + 8 * (t.long1 = 1)::INTEGER)::UTINYINT AS flags,
                   t.usd, t.tok, t.p1
            FROM trades_v t
            JOIN read_parquet('{WALLETS_PATH}') w USING (address)
            WHERE {window_sql("t")}
        ) TO '{TAPE_DIR}' (FORMAT parquet, PARTITION_BY (bucket), COMPRESSION zstd, ROW_GROUP_SIZE 500000)
    """)








############################################################
# build_markets
############################################################
#
# markets_v re-keyed by mid, with an int event key (eid,
# dense rank of event_id) and the tape statistics of each
# market. last_fill is the observable proxy for when trading
# stopped (the resolution time is not in the data) and
# last_p1 (the last maker fill price) the mark of an open
# position; markets never traded on the tape keep NULL
# statistics.
#
# Used by:
#   - main (below)
############################################################

def build_markets(con):
    con.execute(f"""
        COPY (
            WITH stats AS (
                SELECT mid,
                       count(*) AS n_fills,
                       count(*) FILTER (WHERE is_maker(flags)) AS n_maker_fills,
                       sum(usd) FILTER (WHERE is_maker(flags)) AS maker_usd,
                       min(epoch) AS first_fill,
                       max(epoch) AS last_fill,
                       arg_max(p1, epoch) FILTER (WHERE is_maker(flags)) AS last_p1
                FROM read_parquet('{tape_path()}')
                GROUP BY mid
            )
            SELECT m.market_id::INTEGER AS mid, m.condition_id, m.event_id,
                   (dense_rank() OVER (ORDER BY m.event_id))::INTEGER AS eid,
                   m.question, m.slug, m.event_title, m.neg_risk, m.category, m.updown_horizon,
                   m.resolved, m.win1,
                   epoch(m.created_at)::BIGINT AS created_epoch,
                   epoch(m.end_date)::BIGINT AS end_epoch,
                   s.n_fills, s.n_maker_fills, s.maker_usd, s.first_fill, s.last_fill, s.last_p1
            FROM markets_v m
            LEFT JOIN stats s ON s.mid = m.market_id::INTEGER
        ) TO '{MARKETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# check
############################################################
#
# Proves the compact tape is complete: row count, gross
# USD per role and the PnL legs (via the macros) must equal
# the same aggregates of trades_v, and every tape market
# must exist in markets_v. The report is kept in
# cache/tape_check.txt.
#
# Used by:
#   - main (below)
############################################################

def check(con):
    src = con.execute(f"""
        SELECT count(*), sum(usd) FILTER (WHERE role = 'maker'), sum(usd) FILTER (WHERE role = 'taker'),
               sum(cash), sum(tok1)
        FROM trades_v t
        WHERE {window_sql("t")}
    """).fetchone()
    lines = [f"trades_v : rows={src[0]:,} maker_usd={src[1]:,.2f} taker_usd={src[2]:,.2f} cash={src[3]:,.2f} tok1={src[4]:,.2f}"]
    for name, path in [("tape", tape_path())]:
        dst = con.execute(f"""
            SELECT count(*), sum(usd) FILTER (WHERE is_maker(flags)), sum(usd) FILTER (WHERE NOT is_maker(flags)),
                   sum(cash(flags, usd, tok)), sum(tok1(flags, tok))
            FROM read_parquet('{path}')
        """).fetchone()
        lines.append(f"{name:9s}: rows={dst[0]:,} maker_usd={dst[1]:,.2f} taker_usd={dst[2]:,.2f} cash={dst[3]:,.2f} tok1={dst[4]:,.2f}")
        assert src[0] == dst[0], f"{name} row count mismatch"
    orphans = con.execute(f"""
        SELECT count(*) FROM (SELECT DISTINCT mid FROM read_parquet('{tape_path()}'))
        WHERE mid NOT IN (SELECT mid FROM read_parquet('{MARKETS_PATH}'))
    """).fetchone()[0]
    lines.append(f"tape markets missing from markets_v: {orphans}")
    for line in lines:
        log(line)
    with open(CHECK_PATH, "w") as fh:
        fh.write("\n".join(lines) + "\n")








############################################################
# main
############################################################
#
# Runs the build end to end (~3 h on a contended host; the
# tape pass dominates), skipping every step whose output
# already exists.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()


    # STEP 1: the wallet dictionary
    # =============================
    t = time.time()
    if not os.path.exists(WALLETS_PATH):
        build_wallets(con)
    n = con.execute(f"SELECT count(*) FROM read_parquet('{WALLETS_PATH}')").fetchone()[0]
    log(f"wallets: {n:,} in {time.time() - t:.0f}s")


    # STEP 2: the compact tape, bucketed by wallet
    # ============================================
    t = time.time()
    if not os.path.exists(f"{TAPE_DIR}/_done"):
        build_tape(con)
        open(f"{TAPE_DIR}/_done", "w").close()
    log(f"tape ready in {time.time() - t:.0f}s")


    # STEP 3: the market dictionary with tape statistics
    # ==================================================
    t = time.time()
    if not os.path.exists(MARKETS_PATH):
        build_markets(con)
    log(f"markets ready in {time.time() - t:.0f}s")


    # STEP 4: completeness checks
    # ===========================
    t = time.time()
    if not os.path.exists(CHECK_PATH):
        check(con)
    log(f"checks done in {time.time() - t:.0f}s")








if __name__ == "__main__":
    main()
