############################################################
#  [*] favorites_v2/03_fees — the V2 taker fee schedule
#
#  Every V2-era OrderFilled carries the fee its signer paid.
#  The V2 exchanges charge it in USDC both ways (on top of a
#  BUY, out of a SELL); the V1 exchanges (exchange 1, 2) took
#  a BUY's fee in tokens, worth fee · price (the production
#  rule of analytics/fees.py). Fee per $ of notional is
#  measured on TAKER rows of the DESIGN months only
#  (CUTOVER → DESIGN_END) — the test run re-measures it on
#  its own months (06_test.py) — per group (category; up/down
#  split by window) × direction × the traded token's price
#  in 1c bins.
#
#  It also checks what the cost model rests on:
#    - makers pay (almost) nothing
#    - the fee's shape in price: fee / (tok · p · (1 - p))
#      and fee / (tok · min(p, 1 - p)) per group — whichever
#      is flat is the exchange's formula
#    - how many markets charge no fee at all
#
#  Outputs: results/fee_schedule.csv (group × direction ×
#  1c bin: n, usd, fee, rate, share charged),
#  results/fee_shape.csv (formula check), results/
#  fee_roles.csv (maker vs taker).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/03_fees.py
############################################################


import os
import sys

from fav_lib import DESIGN_END, MARKETS_PATH, open_con, save
from research_common import CUTOVER_EPOCH

# FAV_FEE_FROM / FAV_FEE_TO / FAV_FEE_TAG: the test run
# re-measures the schedule on the test months under its own
# file names (06_test.py)
FEE_FROM = int(os.environ.get("FAV_FEE_FROM", CUTOVER_EPOCH))
FEE_TO = int(os.environ.get("FAV_FEE_TO", DESIGN_END))
TAG = os.environ.get("FAV_FEE_TAG", "")








############################################################
# build_fee_cells
############################################################
#
# The ONE grouped pass over trades_v2 of the period: temp
# table `fc` with one row per (group, market, role,
# direction, exchange, 1c price bin) — fills, notional,
# tokens, fee in USD, fills that paid a fee. Everything but
# the shape check is derived from it.
#
# Used by:
#   - main (below)
############################################################

def build_fee_cells(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE fc AS
        WITH f AS (
            SELECT CASE WHEN m.category = 'crypto_updown' THEN 'updown_' || coalesce(m.ud_h, 'other') ELSE m.category END AS grp,
                   t.condition_id, t.role, t.direction, t.exchange, least(floor(t.price * 100), 99)::INTEGER AS pbin,
                   t.usd, t.tok,
                   CASE WHEN t.exchange IN (1, 2) AND t.direction = 'BUY' THEN t.fee * t.price ELSE t.fee END AS fee_usd
            FROM trades_v2 t JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
            WHERE t.epoch >= {FEE_FROM} AND t.epoch < {FEE_TO} AND t.usd > 0 AND t.tok > 0
        )
        SELECT grp, condition_id, role, direction, exchange, pbin, count(*) AS n, sum(usd) AS usd, sum(tok) AS tok,
               sum(fee_usd) AS fee, count(*) FILTER (WHERE fee_usd > 0) AS n_charged
        FROM f GROUP BY ALL
    """)








############################################################
# main
############################################################
#
# Fee cells → the result tables; the formula check runs on
# a 1% Bernoulli sample of the period's charged taker fills.
#
# Used by:
#   - run by hand (docker run line in the header)
#   - 06_test.py (re-measured on the test months)
############################################################

def main():
    con = open_con()
    build_fee_cells(con)


    # STEP 1: who pays — makers vs takers, per exchange
    # =================================================
    save(con.execute("""
        SELECT role, exchange, sum(n) n, sum(usd) usd, sum(fee) fee, sum(fee) / sum(usd) rate,
               sum(n_charged) / sum(n) share_charged
        FROM fc GROUP BY 1, 2 ORDER BY 1, 2
    """).df(), f"fee_roles{TAG}")


    # STEP 2: the schedule — taker rows, group × direction × 1c bin
    # =============================================================
    save(con.execute("""
        SELECT grp, direction, pbin, sum(n) n, sum(usd) usd, sum(fee) fee, sum(fee) / sum(usd) rate,
               sum(n_charged) / sum(n) share_charged
        FROM fc WHERE role = 'taker' GROUP BY 1, 2, 3
        UNION ALL
        SELECT 'all_non_updown', direction, pbin, sum(n), sum(usd), sum(fee), sum(fee) / sum(usd), sum(n_charged) / sum(n)
        FROM fc WHERE role = 'taker' AND grp NOT LIKE 'updown_%' GROUP BY 2, 3
        ORDER BY 1, 2, 3
    """).df(), f"fee_schedule{TAG}", echo=False)


    # STEP 3: fee-free markets — share of taker $ in markets that charged nothing
    # ===========================================================================
    save(con.execute("""
        WITH mm AS (
            SELECT grp, condition_id, sum(usd) usd, sum(fee) fee FROM fc WHERE role = 'taker' GROUP BY 1, 2
        )
        SELECT grp, count(*) n_markets, avg((fee = 0)::INT) share_markets_free,
               sum(usd) FILTER (WHERE fee = 0) / sum(usd) share_usd_free, sum(fee) / sum(usd) rate
        FROM mm GROUP BY 1 ORDER BY 2 DESC
    """).df(), f"fee_free_markets{TAG}")


    # STEP 4: the formula — which normalization is flat in price
    # ==========================================================
    save(con.execute(f"""
        WITH x AS (
            SELECT CASE WHEN m.category = 'crypto_updown' THEN 'updown_' || coalesce(m.ud_h, 'other') ELSE m.category END AS grp,
                   t.direction, least(floor(t.price * 10), 9)::INTEGER AS decile,
                   CASE WHEN t.exchange IN (1, 2) AND t.direction = 'BUY' THEN t.fee * t.price ELSE t.fee END AS fee_usd,
                   t.tok, t.price, t.usd
            FROM trades_v2 t JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
            WHERE t.epoch >= {FEE_FROM} AND t.epoch < {FEE_TO} AND t.role = 'taker' AND t.fee > 0
              AND t.price > 0.001 AND t.price < 0.999 AND t.tok > 0 AND random() < 0.01
        )
        SELECT grp, direction, decile, count(*) n,
               median(fee_usd / (tok * price * (1 - price))) k_pq_p50,
               quantile_cont(fee_usd / (tok * price * (1 - price)), 0.1) k_pq_p10,
               quantile_cont(fee_usd / (tok * price * (1 - price)), 0.9) k_pq_p90,
               median(fee_usd / (tok * least(price, 1 - price))) k_min_p50,
               median(fee_usd / usd) k_usd_p50
        FROM x GROUP BY 1, 2, 3 ORDER BY 1, 2, 3
    """).df(), f"fee_shape{TAG}")








if __name__ == "__main__":
    if FEE_FROM >= DESIGN_END and os.environ.get("FAV_TOUCH_TEST") != "1":
        sys.exit("test-month fees run only with FAV_TOUCH_TEST=1")
    main()
