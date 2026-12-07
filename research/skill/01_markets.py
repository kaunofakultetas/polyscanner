############################################################
#  [*] 01_markets — the market and wallet dimension tables
#
#  Builds the two small dimension tables every later script
#  joins against, with dense integer keys so the big
#  (wallet, market, month) cache stays compact:
#
#    cache/markets.parquet — one row per traded market: mid,
#        condition_id, category, universe (updown | rest),
#        win1, resolved, t_first / t_res (first / LAST trade
#        on the V1 tape = the resolution-time proxy), volume
#        (maker-side), n_wallets, the bootstrap cluster and
#        the `straddle` flag
#    cache/wallets.parquet — wid ↔ address
#
#  Clusters (the resampling unit for CIs): the event for the
#  rest universe (neg-risk siblings and a game's lines move
#  together); for crypto_updown the scheduled end minute —
#  BTC/ETH/SOL/XRP windows closing together share one move.
#
#  `straddle`: the market also has fills AFTER the cutover
#  block in the raw tape. Its V1-only PnL is incomplete
#  (positions closed on V2 look held to resolution), so the
#  study drops it from every resolved-PnL table. Reading the
#  raw file past the cutover is a data-quality flag only —
#  no V2 row is ever used as a trade.
############################################################


import time

from skill_common import study_connect, CACHE, MARKETS_PATH, WALLET_MARKET_PATH
from research_common import CUTOVER_BLOCK

WALLETS_PATH = f"{CACHE}/wallets.parquet"








############################################################
# build_markets
############################################################
#
# One pass over wallet_market (per-market activity, 177.7M
# rows → ~1M groups) joined to markets_v, plus the tiny
# post-cutover scan for the straddle flag.
#
# Used by:
#   - main (below)
############################################################

def build_markets(con):
    con.execute(f"""
        CREATE TEMP TABLE straddle AS
        SELECT DISTINCT condition_id
        FROM read_parquet('/download/users.parquet')
        WHERE block_number >= {CUTOVER_BLOCK}
    """)
    con.execute(f"""
        COPY (
            WITH act AS (
                SELECT condition_id,
                       min(first_epoch) AS t_first, max(last_epoch) AS t_res,
                       count(*) AS n_wallets, sum(n_trades) AS n_fills,
                       sum(usd_maker) AS volume, sum(usd_vol) AS gross_vol
                FROM read_parquet('{WALLET_MARKET_PATH}')
                GROUP BY 1
            )
            SELECT
                (row_number() OVER (ORDER BY a.t_res, a.condition_id))::INTEGER AS mid,
                a.condition_id, m.market_id, m.event_id, m.question, m.slug, m.category,
                m.updown_horizon, coalesce(m.neg_risk, false) AS neg_risk,
                CASE WHEN m.category = 'crypto_updown' THEN 'updown' ELSE 'rest' END AS universe,
                coalesce(m.resolved, false) AS resolved, m.win1,
                epoch(m.end_date)::BIGINT AS t_end, epoch(m.created_at)::BIGINT AS t_created,
                a.t_first, a.t_res, a.n_wallets, a.n_fills, a.volume, a.gross_vol,
                s.condition_id IS NOT NULL AS straddle,
                m.condition_id IS NULL AS no_meta,
                CASE WHEN m.category = 'crypto_updown'
                     THEN 'end:' || (epoch(m.end_date)::BIGINT // 60)::VARCHAR
                     ELSE 'ev:' || coalesce(m.event_id, a.condition_id) END AS cluster
            FROM act a
            LEFT JOIN markets_v m USING (condition_id)
            LEFT JOIN straddle s USING (condition_id)
        ) TO '{MARKETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# build_wallets
############################################################
#
# Dense wallet ids, ordered by address so reruns reproduce
# the same wid for the same wallet.
#
# Used by:
#   - main (below)
############################################################

def build_wallets(con):
    con.execute(f"""
        COPY (
            SELECT (row_number() OVER (ORDER BY address))::INTEGER AS wid, address
            FROM (SELECT DISTINCT address FROM read_parquet('{WALLET_MARKET_PATH}'))
        ) TO '{WALLETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# main
############################################################
#
# Builds both tables and prints the per-universe summary
# (how many markets are resolved, straddling, missing their
# metadata) that FINDINGS.md quotes.
#
# Used by:
#   - manual runs (step 1 of the pipeline)
############################################################

def main():
    con = study_connect()
    t = time.time()
    build_markets(con)
    print(f"markets built [{time.time() - t:.0f}s]")
    build_wallets(con)
    print(f"wallets built [{time.time() - t:.0f}s]")

    print(con.execute(f"""
        SELECT universe, count(*) AS markets, count(*) FILTER (WHERE resolved) AS resolved,
               count(*) FILTER (WHERE resolved AND straddle) AS resolved_straddle,
               count(*) FILTER (WHERE no_meta) AS no_meta,
               count(DISTINCT cluster) FILTER (WHERE resolved AND NOT straddle) AS clusters,
               sum(volume) FILTER (WHERE resolved AND NOT straddle) / 1e9 AS resolved_vol_bn,
               sum(volume) / 1e9 AS vol_bn
        FROM read_parquet('{MARKETS_PATH}') GROUP BY 1 ORDER BY 1
    """).df().to_string(index=False))
    print(con.execute(f"SELECT count(*) AS wallets FROM read_parquet('{WALLETS_PATH}')").df().to_string(index=False))








if __name__ == "__main__":
    main()
