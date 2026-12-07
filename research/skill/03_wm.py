############################################################
#  [*] 03_wm — lifetime (wallet, market) rows of resolved markets
#
#  Folds the monthly cache (cache/wmm/) into one row per
#  (wid, mid) over the wallet's whole life in the market,
#  keeps only RESOLVED, non-straddling markets and writes
#  N_PARTS files split by market-id range:
#
#    cache/wm_p00.parquet … wm_p<N-1>.parquet
#
#  The fold is nearly 1:1 (~200M monthly rows → ~153M
#  pairs), far beyond an 8GB hash table, so it runs one
#  mid range at a time. mid is numbered in t_res order
#  (01_markets.py) and each file is sorted by (t_res, mid),
#  so the files together are t_res-sorted and a walk-forward
#  "resolved before T" set prunes to a prefix of row groups.
#  Both universes share the files; `uni` (skill_common.
#  UNI_CODE) tells them apart — read them via wm_sql(uni).
#
#  Adds the per-row PnL (exact, token1-equivalent):
#
#    pnl    = cash + win1·tok1        (all fills)
#    pnl_mk = cash_mk + win1·tok1_mk  (maker fills only)
#
#  plus int keys for the market's cluster (cid) and
#  category (cat, index into CATEGORIES). Also writes
#  cache/clusters.parquet (cid ↔ cluster string).
#
#  Disk budget: only the columns later steps read are kept
#  (OUT_COLUMNS); the PnL legs, turnover and edge numerators
#  stay DOUBLE, the rest is FLOAT. `python3 03_wm.py
#  compact` rewrites partitions built by an older, wider
#  schema into this one in place.
############################################################


import glob
import os
import sys
import time

import pandas as pd

from skill_common import study_connect, wm_sql, CACHE, WALLET_MARKET_PATH

CATEGORIES = ["sports", "politics", "crypto_other", "economics", "weather", "culture", "other", "crypto_updown"]
N_PARTS = 16

# The partition schema, as SELECT expressions over the fold
# `f` (every sum below is also a column of the old, wider
# schema, so `compact` reuses the same list)
OUT_COLUMNS = """
    wid, mid, uni, cid, cat, t_res, win1, n,
    usd, usd_mk::FLOAT AS usd_mk, usd_buy::FLOAT AS usd_buy, sh::FLOAT AS sh,
    cash, tok1, pnl, pnl_mk::FLOAT AS pnl_mk, l_usd, lp_usd,
    zl::FLOAT AS zl, zlp::FLOAT AS zlp, gl::FLOAT AS gl, glp::FLOAT AS glp,
    shl::FLOAT AS shl, pl::FLOAT AS pl, ps::FLOAT AS ps, t_first, t_last
"""








############################################################
# fold_partition
############################################################
#
# One mid range [lo, hi) of the monthly cache folded to
# lifetime (wid, mid) rows, written as partition i.
#
# Used by:
#   - main (below)
############################################################

def fold_partition(con, i, lo, hi):
    con.execute(f"""
        COPY (
            WITH f AS (
                SELECT
                    w.wid, w.mid, k.uni, k.cid, k.cat, k.t_res, k.win1::TINYINT AS win1,
                    sum(w.n)::INTEGER AS n,
                    sum(w.usd) AS usd, sum(w.usd_mk) AS usd_mk, sum(w.usd_buy) AS usd_buy, sum(w.sh) AS sh,
                    sum(w.cash) AS cash, sum(w.tok1) AS tok1,
                    sum(w.cash) + k.win1 * sum(w.tok1) AS pnl,
                    sum(w.cash_mk) + k.win1 * sum(w.tok1_mk) AS pnl_mk,
                    sum(w.l_usd) AS l_usd, sum(w.lp_usd) AS lp_usd,
                    sum(w.zl) AS zl, sum(w.zlp) AS zlp, sum(w.gl) AS gl, sum(w.glp) AS glp,
                    sum(w.shl) AS shl, sum(w.pl) AS pl, sum(w.ps) AS ps,
                    min(w.t_first) AS t_first, max(w.t_last) AS t_last
                FROM wmm w JOIN mk k ON k.mid = w.mid
                WHERE w.mid >= {lo} AND w.mid < {hi}
                GROUP BY w.wid, w.mid, k.uni, k.cid, k.cat, k.t_res, k.win1
            )
            SELECT {OUT_COLUMNS} FROM f ORDER BY t_res, mid
        ) TO '{CACHE}/wm_p{i:02d}.parquet' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)
    """)








############################################################
# compact
############################################################
#
# Rewrites every existing partition into OUT_COLUMNS
# (row order kept), via a .tmp file and a rename.
#
# Used by:
#   - `python3 03_wm.py compact`
############################################################

def compact(con):
    for path in sorted(glob.glob(f"{CACHE}/wm_p*.parquet")):
        con.execute(f"""
            COPY (SELECT {OUT_COLUMNS} FROM read_parquet('{path}'))
            TO '{path}.tmp' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)
        """)
        os.replace(f"{path}.tmp", path)
        print(f"compacted {os.path.basename(path)}: {os.path.getsize(path) / 1e6:.0f} MB", flush=True)








############################################################
# main
############################################################
#
# Reconciles the monthly cache with the shared
# wallet_market totals first, then folds one mid range per
# query, then prints per-universe row counts and the PnL
# closure: Σ pnl over all wallets of a universe must be ~0
# (every fill has a counterparty on the tape).
#
# Used by:
#   - manual runs (step 3 of the pipeline)
############################################################

def main():
    con = study_connect()
    t = time.time()
    if sys.argv[1:] == ["compact"]:
        compact(con)
        return


    # STEP 1: the monthly cache must reproduce the shared
    # wallet_market cache (same tape, same PnL legs) —
    # skipped when SKILL_CACHE redirects to a partial cache
    # =====================================================
    if "SKILL_CACHE" not in os.environ:
        a = con.execute(f"""
            SELECT sum(n_trades) AS n, sum(n_maker) AS n_mk, sum(usd_vol) AS usd, sum(cash) AS cash, sum(tok1) AS tok1
            FROM read_parquet('{WALLET_MARKET_PATH}')
        """).df().assign(src="wallet_market")
        b = con.execute("""
            SELECT sum(n) AS n, sum(n_mk) AS n_mk, sum(usd) AS usd, sum(cash) AS cash, sum(tok1) AS tok1 FROM wmm
        """).df().assign(src="wmm")
        print(pd.concat([a, b]).to_string(index=False), f"[{time.time() - t:.0f}s]", flush=True)


    # STEP 2: resolved markets with their int keys, and the
    # mid ranges holding equal shares of the monthly rows
    # =====================================================
    cats = ", ".join(f"'{c}'" for c in CATEGORIES)
    con.execute(f"""
        CREATE TEMP TABLE mk AS
        SELECT mid, cluster, t_res, win1,
               CASE universe WHEN 'rest' THEN 0 ELSE 1 END::TINYINT AS uni,
               (dense_rank() OVER (ORDER BY cluster))::INTEGER AS cid,
               (list_position([{cats}], category) - 1)::TINYINT AS cat
        FROM skill_markets
        WHERE resolved AND NOT straddle
    """)
    con.execute(f"COPY (SELECT DISTINCT cid, cluster FROM mk) TO '{CACHE}/clusters.parquet' (FORMAT parquet)")
    q = con.execute(f"""
        SELECT approx_quantile(w.mid, [{", ".join(str(i / N_PARTS) for i in range(1, N_PARTS))}])
        FROM wmm w SEMI JOIN mk USING (mid)
    """).fetchone()[0]
    edges = [0] + sorted(set(int(x) for x in q)) + [2**31 - 1]
    for f in glob.glob(f"{CACHE}/wm_p*.parquet"):
        os.remove(f)


    # STEP 3: one fold per mid range
    # ==============================
    for i, (lo, hi) in enumerate(zip(edges[:-1], edges[1:])):
        fold_partition(con, i, lo, hi)
        print(f"part {i}: mid [{lo}, {hi}) [{time.time() - t:.0f}s]", flush=True)


    # STEP 4: per-universe size and PnL closure
    # =========================================
    for uni in ("rest", "updown"):
        print(uni, con.execute(f"""
            SELECT count(*) AS rows, count(DISTINCT wid) AS wallets, count(DISTINCT mid) AS markets,
                   sum(pnl) / 1e6 AS pnl_sum_m, sum(usd) / 1e9 AS usd_bn, sum(pnl_mk) / 1e6 AS maker_pnl_m
            FROM {wm_sql(uni)}
        """).df().to_string(index=False), flush=True)








if __name__ == "__main__":
    main()
