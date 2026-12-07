############################################################
#  [*] signals/01_markets — market table, wallet dictionary
#
#  Builds the three small-to-medium caches everything else
#  joins against, all from markets_v and the shared
#  wallet_market cache (no tape scan here):
#
#    markets.parquet     — one row per market: integer id
#                          `mkt`, resolution, category, the
#                          up/down window label, epochs of
#                          creation / scheduled end, and the
#                          tape stats t0 (first fill), t_last
#                          (last fill = the resolution-time
#                          proxy), fills, maker USD volume
#    wallets.parquet     — one row per wallet: integer id
#                          `wid`, first-ever fill (for the
#                          "new wallet" flag), lifetime size
#    wm_resolved.parquet — wallet_market restricted to
#                          resolved markets, with int ids,
#                          the exact PnL and the market's
#                          t_last: the input of the skill
#                          snapshots (unsorted — 03_skill.py
#                          aggregates it, order is irrelevant)
#
#  Also writes results/universe.csv (markets, resolved
#  markets, fills and maker volume per category × year of
#  the last trade).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/01_markets.py
############################################################


import os
import time

from signals_lib import CACHE, MARKETS_PATH, WALLETS_PATH, WM_PATH, open_con, save








############################################################
# build_markets
############################################################
#
# One row per condition_id (a duplicated condition_id keeps
# its lowest market_id row, so an id join can never fan a
# fill out into two markets). Tape stats come from the
# wallet_market cache: t0 / t_last are the min / max fill
# epochs over all wallets, n_fills counts maker rows only
# (one per maker fill = the market-level count), usd_maker
# is the market's USD volume.
#
# ud_h: markets_v.updown_horizon only parses '-updown-<h>-'
# slugs; the 'up-or-down-15m-<epoch>' slugs, the hourly
# "... Up or Down - June 7, 7 PM ET" candles and the daily
# "Up or Down on <date>" markets come back NULL there and
# are recovered here as 15m / 1h / 1d.
#
# Used by:
#   - main (below)
############################################################

def build_markets(con):
    con.execute(f"""
        COPY (
            WITH m AS (
                SELECT
                    (row_number() OVER (ORDER BY condition_id) - 1)::INTEGER AS mkt,
                    condition_id, market_id, event_id, question, slug,
                    neg_risk, category, resolved, win1::DOUBLE AS win1,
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
            ),
            s AS (
                SELECT condition_id,
                       min(first_epoch) AS t0, max(last_epoch) AS t_last,
                       sum(n_maker) AS n_fills, sum(usd_maker) AS usd_maker,
                       count(*) AS n_wallets
                FROM wallet_market
                GROUP BY condition_id
            )
            SELECT m.*, s.t0, s.t_last, coalesce(s.n_fills, 0) AS n_fills,
                   coalesce(s.usd_maker, 0) AS usd_maker, coalesce(s.n_wallets, 0) AS n_wallets
            FROM m LEFT JOIN s USING (condition_id)
        ) TO '{MARKETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# build_wallets
############################################################
#
# One row per wallet with an integer id `wid` (dense, in
# order of the wallet's first-ever fill) and lifetime stats.
# first_epoch is the wallet's first fill on the whole tape —
# the "new wallet" flag of a later fill compares against it
# (known at fill time: it is in the past).
#
# Used by:
#   - main (below)
############################################################

def build_wallets(con):
    con.execute(f"""
        COPY (
            SELECT (row_number() OVER (ORDER BY min(first_epoch), address) - 1)::INTEGER AS wid,
                   address,
                   min(first_epoch) AS first_epoch,
                   max(last_epoch) AS last_epoch,
                   count(*) AS n_markets,
                   sum(n_trades) AS n_trades,
                   sum(n_maker) AS n_maker,
                   sum(usd_vol) AS usd_vol
            FROM wallet_market
            GROUP BY address
        ) TO '{WALLETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# build_wm_resolved
############################################################
#
# wallet_market ∩ resolved markets, re-keyed to (wid, mkt),
# with the exact token1-equivalent PnL (cash + win1·tok1)
# and the market's t_last (03_skill.py turns it into the
# moment the outcome counts as known).
#
# Used by:
#   - main (below)
############################################################

def build_wm_resolved(con):
    con.execute(f"""
        COPY (
            SELECT w.wid, m.mkt, m.t_last::INTEGER AS t_res, m.category,
                   (x.cash + m.win1 * x.tok1) AS pnl,
                   x.usd_vol, x.n_trades, x.n_maker, x.usd_maker,
                   coalesce(x.usd_long1, 0) AS usd_long1, coalesce(x.usd_short1, 0) AS usd_short1,
                   x.first_epoch::INTEGER AS first_epoch
            FROM wallet_market x
            JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
            JOIN read_parquet('{WALLETS_PATH}') w USING (address)
            WHERE m.resolved
        ) TO '{WM_PATH}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 1000000)
    """)








############################################################
# universe_table
############################################################
#
# Markets / resolved markets / maker fills / maker USD per
# category × year of the last fill — the size of every
# slice the study later splits by.
#
# Used by:
#   - main (below)
############################################################

def universe_table(con):
    return con.execute(f"""
        SELECT category, year(to_timestamp(t_last)) AS year,
               count(*) AS markets, count(*) FILTER (WHERE resolved) AS resolved,
               sum(n_fills) AS maker_fills, round(sum(usd_maker) / 1e6, 1) AS maker_usd_m,
               sum(n_fills) FILTER (WHERE resolved) AS resolved_fills
        FROM read_parquet('{MARKETS_PATH}')
        WHERE t_last IS NOT NULL
        GROUP BY ALL ORDER BY category, year
    """).df()








if __name__ == "__main__":
    os.makedirs(CACHE, exist_ok=True)
    con = open_con()
    for name, fn, path in [("markets", build_markets, MARKETS_PATH),
                           ("wallets", build_wallets, WALLETS_PATH),
                           ("wm_resolved", build_wm_resolved, WM_PATH)]:
        if os.path.exists(path):
            print(f"{name}: cached")
            continue
        t = time.time()
        fn(con)
        n = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
        print(f"{name}: {n:,} rows in {time.time() - t:.0f}s", flush=True)
    save(universe_table(con), "universe")
