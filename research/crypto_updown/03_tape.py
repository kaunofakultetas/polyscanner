############################################################
#  [*] 03_tape — extract the fills of the mapped markets
#
#  One pass over trades_v, month by month (the tape is
#  time-ordered: ~1M-row row groups of ~1 day each, so the
#  epoch bounds prune it), keeping every row — maker AND
#  taker — of the markets in cache/markets.parquet:
#
#    cache/fills/<YYYY-MM>.parquet  (month of WINDOW START)
#      mk, epoch, block, log_index, maker, address,
#      p1, long1, side1, usd, tok
#
#  sorted by (mk, block, log_index), 500k-row row groups,
#  so one market or one horizon/asset mk range is a cheap
#  range read. cash / tok1 (the PnL legs) are not stored:
#    tok1 = long1 * tok
#    cash = side1 ? -long1 * usd : long1 * (usd - tok)
#
#  Also writes cache/market_stats.parquet (per-market fill
#  counts, volume, first/last fill) and the monthly tape
#  coverage table results/coverage_tape.csv.
#
#  A month's fills are taken from [first window start − 3
#  days, last window end + 7 days]: markets are listed ~24h
#  (hourly ~48h) before their window, and the few hourly
#  ones listed weeks early barely trade that early. The
#  total is compared with the unbounded count (FINDINGS).
############################################################


import os
import sys
import time

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (CACHE, FILLS, MARKETS_PATH, RESULTS, TEST_END,  # noqa: E402
                           study_connect)








############################################################
# extract_month
############################################################
#
# Writes cache/fills/<month>.parquet for the markets whose
# window starts in `month`. Skips months already written
# (a .part file is renamed only on success, so a crash
# never leaves a truncated month behind).
#
# Used by:
#   - main (below)
############################################################

def extract_month(con, month):
    out = f"{FILLS}/{month}.parquet"
    if os.path.exists(out):
        return
    lo, hi = con.execute(f"""
        SELECT min(start_epoch) - 3 * 86400, max(end_epoch) + 7 * 86400
        FROM read_parquet('{MARKETS_PATH}') WHERE month = '{month}'
    """).fetchone()
    t = time.time()
    con.execute(f"""
        COPY (
            SELECT m.mk, t.epoch::INTEGER AS epoch, t.block::INTEGER AS block, t.log_index::INTEGER AS log_index,
                   t.role = 'maker' AS maker, t.address, t.p1, t.long1::TINYINT AS long1,
                   t.side = 'token1' AS side1, t.usd, t.tok
            FROM trades_v t
            JOIN (SELECT mk, condition_id FROM read_parquet('{MARKETS_PATH}') WHERE month = '{month}') m
              USING (condition_id)
            WHERE t.epoch BETWEEN {lo} AND {min(hi, TEST_END + 86400)}
            ORDER BY m.mk, t.block, t.log_index
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)
    """)
    os.replace(f"{out}.part", out)
    n = con.execute(f"SELECT count(*) FROM read_parquet('{out}')").fetchone()[0]
    print(f"{month}: {n:,} fills in {time.time() - t:.0f}s", flush=True)








############################################################
# main
############################################################
#
# Extracts every month with windows before the cutover,
# then derives the per-market stats and coverage tables.
#
# Used by:
#   - run_all.sh (step 3)
############################################################

def main():
    con = study_connect()
    os.makedirs(FILLS, exist_ok=True)


    # STEP 1: the fill files, one month at a time
    # ===========================================
    months = [r[0] for r in con.execute(f"""
        SELECT DISTINCT month FROM read_parquet('{MARKETS_PATH}')
        WHERE start_epoch < {TEST_END} ORDER BY 1
    """).fetchall()]
    for month in months:
        extract_month(con, month)


    # STEP 2: per-market stats (maker rows = market volume;
    # last fill = the observable resolution-time proxy)
    # =====================================================
    con.execute(f"""
        COPY (
            SELECT mk, count(*) FILTER (WHERE maker) AS n_maker, count(*) FILTER (WHERE NOT maker) AS n_taker,
                   coalesce(sum(usd) FILTER (WHERE maker), 0) AS usd_maker,
                   coalesce(sum(tok) FILTER (WHERE maker), 0) AS tok_maker,
                   min(epoch) AS first_epoch, max(epoch) AS last_epoch,
                   count(DISTINCT address) AS n_wallets
            FROM read_parquet('{FILLS}/*.parquet') GROUP BY mk
        ) TO '{CACHE}/market_stats.parquet' (FORMAT parquet)
    """)


    # STEP 3: monthly coverage — markets, markets with any
    # maker fill, fills and maker notional per horizon/asset
    # ======================================================
    cov = con.execute(f"""
        SELECT m.family, m.horizon, m.asset, m.month,
               count(*) AS n_markets, count(*) FILTER (WHERE m.resolved) AS n_resolved,
               count(s.mk) AS n_traded, coalesce(sum(s.n_maker), 0) AS n_maker_fills,
               coalesce(sum(s.n_taker), 0) AS n_taker_fills, coalesce(sum(s.usd_maker), 0) AS usd_maker,
               median(s.usd_maker) AS median_usd_maker_per_market
        FROM read_parquet('{MARKETS_PATH}') m LEFT JOIN read_parquet('{CACHE}/market_stats.parquet') s USING (mk)
        WHERE m.start_epoch < {TEST_END}
        GROUP BY ALL ORDER BY m.family, m.horizon, m.asset, m.month
    """).df()
    cov.to_csv(f"{RESULTS}/coverage_tape.csv", index=False)
    tot = cov[["n_maker_fills", "n_taker_fills", "usd_maker"]].sum()
    print(f"extracted: {int(tot.n_maker_fills):,} maker + {int(tot.n_taker_fills):,} taker fills, "
          f"${tot.usd_maker / 1e9:.2f}B maker notional")
    print(cov.groupby(["horizon", "month"])[["n_markets", "n_traded", "usd_maker"]].sum().to_string())








if __name__ == "__main__":
    main()
