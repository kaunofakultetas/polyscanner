############################################################
#  [*] 00_explore — sizes and sanity facts for the skill study
#
#  Cheap reads of markets_v and the shared wallet_market
#  cache: how many (wallet, market) rows, wallets and
#  dollars sit in resolved vs unresolved markets per
#  category, how active wallets are, and whether the PnL
#  arithmetic closes per universe (sum of PnL over all
#  wallets of a resolved market must be ~0). Prints only;
#  the numbers feed the design of 01/02.
############################################################


import time

from skill_common import study_connect








############################################################
# main
############################################################
#
# Runs the handful of exploratory aggregates, one at a time
# (the brief's one-heavy-query rule).
#
# Used by:
#   - manual runs (python3 /research/skill/00_explore.py)
############################################################

def main():
    con = study_connect()
    t = time.time()


    # STEP 1: market counts per category × resolved
    # =============================================
    print(con.execute("""
        SELECT category, count(*) AS n, count(*) FILTER (WHERE resolved) AS n_resolved,
               count(*) FILTER (WHERE neg_risk) AS n_negrisk
        FROM markets_v GROUP BY 1 ORDER BY 2 DESC
    """).df().to_string(index=False))


    # STEP 2: wallet_market rows / wallets / volume / PnL
    # closure per category × resolved
    # ===================================================
    print(con.execute("""
        SELECT m.category, m.resolved, count(*) AS rows, count(DISTINCT w.address) AS wallets,
               sum(w.usd_vol) / 1e9 AS vol_bn,
               sum(w.cash + coalesce(m.win1, 0) * w.tok1) FILTER (WHERE m.resolved) / 1e6 AS pnl_sum_m,
               sum(w.usd_maker) / 1e9 AS maker_vol_bn
        FROM wallet_market w JOIN markets_v m USING (condition_id)
        GROUP BY 1, 2 ORDER BY 1, 2
    """).df().to_string(index=False))
    print(f"[{time.time() - t:.0f}s]")


    # STEP 3: activity distribution — resolved markets per
    # wallet, split updown vs rest
    # ====================================================
    print(con.execute("""
        WITH per AS (
            SELECT w.address, m.category = 'crypto_updown' AS updown, count(*) AS n_mkts, sum(w.usd_vol) AS vol
            FROM wallet_market w JOIN markets_v m USING (condition_id)
            WHERE m.resolved GROUP BY 1, 2
        )
        SELECT updown, count(*) AS wallets,
               quantile_cont(n_mkts, [0.5, 0.9, 0.99, 0.999]) AS q_mkts,
               count(*) FILTER (WHERE n_mkts >= 10) AS ge10, count(*) FILTER (WHERE n_mkts >= 30) AS ge30,
               count(*) FILTER (WHERE n_mkts >= 100) AS ge100, count(*) FILTER (WHERE n_mkts >= 1000) AS ge1000,
               sum(n_mkts) FILTER (WHERE n_mkts >= 30) AS rows_ge30,
               sum(n_mkts) FILTER (WHERE n_mkts >= 10) AS rows_ge10
        FROM per GROUP BY 1 ORDER BY 1
    """).df().to_string(index=False))
    print(f"[{time.time() - t:.0f}s]")


    # STEP 4: split-and-sell / zero-buy positions — how often
    # usd_buy is a useless ROI denominator
    # =======================================================
    print(con.execute("""
        SELECT m.category = 'crypto_updown' AS updown, count(*) AS rows,
               count(*) FILTER (WHERE coalesce(w.usd_buy, 0) = 0) AS no_buy,
               count(*) FILTER (WHERE coalesce(w.usd_buy, 0) < 0.5 * coalesce(w.usd_sell, 0)) AS buy_lt_half_sell,
               sum(w.usd_vol) FILTER (WHERE coalesce(w.usd_buy, 0) = 0) / sum(w.usd_vol) AS vol_share_no_buy
        FROM wallet_market w JOIN markets_v m USING (condition_id)
        WHERE m.resolved GROUP BY 1
    """).df().to_string(index=False))
    print(f"[{time.time() - t:.0f}s]")








if __name__ == "__main__":
    main()
