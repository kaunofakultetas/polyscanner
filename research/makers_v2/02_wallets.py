############################################################
#  [*] 02_wallets — wallet dictionary and V1 archetype
#
#  Every address that ever filled (V1 tape via the shared
#  wallet_market cache, V2 chain tape) gets a dense int id
#  `wid` in order of its first fill, so the compact tape
#  carries 4-byte ids instead of 42-byte strings. Per
#  wallet:
#
#    first_epoch  its first fill anywhere (V1 or V2)
#    v2_fills     its V2 fill count (all roles)
#    archetype    the research/traders production rule
#                 cascade (FINDINGS spec A) on its V1
#                 history, i.e. AS OF THE SWITCH — 'new_v2'
#                 for wallets first seen after it. Simplified:
#                 no arbitrageur / insider_like branch (they
#                 need set events and held-price history),
#                 and round_trip_ratio is the USD version
#                 Σ min($long1, $short1) / Σ max(…) — the
#                 shared cache has no token legs per side
#    v1_*         the cascade's inputs (descriptive)
#
#    cache/wallets.parquet, results/wallets_archetypes.csv
#
#    python3 /research/makers_v2/02_wallets.py
############################################################


from makers_common import study_connect, log, save, MARKETS_PATH, WALLETS_PATH, WALLET_MARKET_PATH, UPDOWN








############################################################
# main
############################################################
#
# V1 per-wallet features off wallet_market (one pass over
# the 178M-row cache) → the archetype; V2 first fill and
# fill count per address (one pass over trades_v2's address
# column); union → dense ids → cache/wallets.parquet.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()


    # STEP 1: V1 per-wallet features as of the switch
    # ===============================================
    log("V1 wallet features from wallet_market")
    # ONE grouped pass per (wallet, category) — referencing
    # the 178M-row join twice would materialize it
    con.execute(f"""
        CREATE TEMP TABLE ac AS
        SELECT w.address, coalesce(m.category, 'other') AS category, sum(w.n_trades) AS n_trades,
               sum(w.usd_vol) AS usd_vol, count(*) AS n_markets, sum(w.usd_maker) AS usd_maker,
               sum((coalesce(w.usd_long1, 0) > 0 AND coalesce(w.usd_short1, 0) > 0)::INTEGER) AS n_two,
               sum(least(coalesce(w.usd_long1, 0), coalesce(w.usd_short1, 0))) AS rt_min,
               sum(greatest(coalesce(w.usd_long1, 0), coalesce(w.usd_short1, 0))) AS rt_max,
               min(w.first_epoch) AS v1_first, max(w.last_epoch) AS v1_last
        FROM read_parquet('{WALLET_MARKET_PATH}') w
        LEFT JOIN (SELECT condition_id, category FROM read_parquet('{MARKETS_PATH}')) m USING (condition_id)
        GROUP BY 1, 2
    """)
    con.execute(f"""
        CREATE TEMP TABLE v1 AS
        WITH agg AS (
            SELECT address, sum(n_trades) AS n_trades, sum(usd_vol) AS usd_vol, sum(n_markets) AS n_markets,
                   sum(usd_maker) / nullif(sum(usd_vol), 0) AS maker_share,
                   coalesce(sum(usd_vol) FILTER (WHERE category = '{UPDOWN}'), 0) / nullif(sum(usd_vol), 0)
                       AS updown_share,
                   sum(n_two) / sum(n_markets) AS two_sided_share,
                   sum(rt_min) / nullif(sum(rt_max), 0) AS round_trip_ratio,
                   max(usd_vol) FILTER (WHERE category NOT IN ('other', '{UPDOWN}')) AS top_usd,
                   min(v1_first) AS v1_first, max(v1_last) AS v1_last
            FROM ac GROUP BY 1
        )
        SELECT *, top_usd / nullif(usd_vol, 0) AS top_cat_share, (v1_last - v1_first) / 86400.0 AS span_days
        FROM agg
    """)
    con.execute("DROP TABLE ac")
    log(f"V1 wallets: {con.execute('SELECT count(*) FROM v1').fetchone()[0]:,}")


    # STEP 2: V2 first fill and fill count per address
    # ================================================
    log("V2 addresses from trades_v2")
    con.execute("""
        CREATE TEMP TABLE v2 AS
        SELECT address, min(epoch) AS v2_first, count(*) AS v2_fills
        FROM trades_v2 GROUP BY 1
    """)
    log(f"V2 wallets: {con.execute('SELECT count(*) FROM v2').fetchone()[0]:,}")


    # STEP 3: union → archetype → dense ids in first-fill order
    # =========================================================
    con.execute(f"""
        COPY (
            WITH u AS (
                SELECT coalesce(v1.address, v2.address) AS address, v1.*, v2.v2_first, coalesce(v2.v2_fills, 0) AS v2_fills
                FROM v1 FULL OUTER JOIN v2 USING (address)
            )
            SELECT (row_number() OVER (ORDER BY least(coalesce(v1_first, v2_first), coalesce(v2_first, v1_first)),
                                       address) - 1)::INTEGER AS wid,
                   address,
                   least(coalesce(v1_first, v2_first), coalesce(v2_first, v1_first))::BIGINT AS first_epoch,
                   v2_fills,
                   CASE
                       WHEN n_trades IS NULL THEN 'new_v2'
                       WHEN n_trades >= 1000 AND maker_share >= 0.75 AND two_sided_share >= 0.5
                            AND round_trip_ratio >= 0.25 THEN 'market_maker'
                       WHEN updown_share >= 0.8 AND n_trades >= 5000
                            AND n_trades / greatest(span_days, 1) >= 100 THEN 'hft_updown_bot'
                       WHEN n_trades >= 5000 AND usd_vol >= 100000 THEN 'pro_trader'
                       WHEN usd_vol >= 1000000 OR (usd_vol / n_trades >= 5000 AND n_trades >= 20) THEN 'whale'
                       WHEN updown_share >= 0.8 THEN 'updown_retail'
                       WHEN n_markets >= 20 AND top_cat_share >= 0.9 THEN 'category_specialist'
                       WHEN n_markets >= 20 OR usd_vol >= 10000 THEN 'active_retail'
                       ELSE 'casual'
                   END AS archetype,
                   n_trades AS v1_trades, usd_vol AS v1_usd, n_markets AS v1_markets, maker_share AS v1_maker_share,
                   updown_share AS v1_updown_share, two_sided_share AS v1_two_sided, round_trip_ratio AS v1_round_trip
            FROM u
        ) TO '{WALLETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)


    # STEP 4: what the archetypes look like
    # =====================================
    summary = con.execute(f"""
        SELECT archetype, count(*) AS wallets, sum(v1_usd) / 1e9 AS v1_usd_b, median(v1_trades) AS median_v1_trades,
               avg(v1_maker_share) AS mean_maker_share, sum(v2_fills) / 1e6 AS v2_fills_m,
               count(*) FILTER (WHERE v2_fills > 0) AS active_v2
        FROM read_parquet('{WALLETS_PATH}') GROUP BY 1 ORDER BY v2_fills_m DESC
    """).df()
    save(summary, "wallets_archetypes")








if __name__ == "__main__":
    main()
