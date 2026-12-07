############################################################
#  [*] uma_v2/06_who — who buys the proposed outcome, and
#      how fast
#
#  For every tradable proposal of the period (0/1 outcome,
#  traded non-up/down market), the TAKER rows of trades_v2
#  in its market from T - 5 min to T + 30 min (T = the
#  proposal block's time) that went long the proposed token
#  (long1 = +1 for token1, -1 for token2: a buy of it or a
#  sell of the other), aggregated per (proposal, wallet):
#  first / last offset to T, fills, USD, token-equivalent
#  amount and VWAP. The wallet is the order signer (a proxy
#  wallet); the proposer is the oracle-side address, so an
#  equal address is reported but a proposer trading through
#  a separate proxy would not show.
#
#  Summaries (results/who_<period>_*.csv):
#    latency   — per proposal, the first post-proposal buyer:
#                share of proposals bought within 5 / 15 / 30
#                / 60 / 300 / 1800 s, and the offset quantiles
#    wallets   — the wallets taking the post-proposal flow
#                ((T, T+10 min]): their USD share (top 1 / 10
#                / 50), proposals touched, median latency and
#                VWAP paid; whether they are the proposer
#    prices    — USD-weighted price paid by offset bucket,
#                before and after the proposal
#
#  Periods: `design`; `test` only with FAV_TOUCH_TEST=1.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/uma_v2/06_who.py design
############################################################


import os
import sys

from uma_lib import CACHE, DESIGN_END, DESIGN_START, PROPS_PATH, TEST_END, open_con, save

# the offset buckets (seconds from the proposal block)
BUCKETS = [(-300, 0), (0, 5), (5, 15), (15, 30), (30, 60), (60, 300), (300, 600), (600, 1800)]








############################################################
# build_who
############################################################
#
# The per-(proposal, wallet) aggregate of the taker rows
# long the proposed token around the proposal → `out`.
#
# Used by:
#   - main (below)
############################################################

def build_who(con, t_from, t_to, out):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE pw AS
        SELECT block, log_index, condition_id, block_ts AS T, CASE WHEN price = 1 THEN 1 ELSE -1 END AS want,
               proposer, category, req
        FROM read_parquet('{PROPS_PATH}')
        WHERE mkt IS NOT NULL AND first_epoch IS NOT NULL AND category <> 'crypto_updown'
          AND price IN (0, 1) AND block_ts >= {t_from} AND block_ts < {t_to}
    """)
    con.execute(f"""
        COPY (
            WITH x AS (
                -- the long-k position's USD: tokens × the proposed token's price (a sell of
                -- the other token reports its own USD, not this)
                SELECT p.block, p.log_index, p.category, p.req, p.proposer, t.address, t.epoch - p.T AS off, t.tok,
                       t.tok * CASE WHEN p.want = 1 THEN t.p1 ELSE 1 - t.p1 END AS usd_k
                FROM trades_v2 t JOIN pw p ON t.condition_id = p.condition_id
                WHERE t.role = 'taker' AND t.long1 = p.want AND t.epoch > p.T - 300 AND t.epoch <= p.T + 1800
                  AND t.epoch >= {t_from - 300} AND t.epoch < {t_to + 1800}
            )
            SELECT block, log_index, category, req, address, bool_or(address = proposer) AS is_proposer,
                   min(off) AS first_off, max(off) AS last_off, count(*) AS n_fills,
                   sum(usd_k) AS usd, sum(tok) AS tok, sum(usd_k) / sum(tok) AS vwap,
                   {", ".join(f"sum(CASE WHEN off > {a} AND off <= {b} THEN usd_k ELSE 0 END) AS usd_{a if a >= 0 else 'm' + str(-a)}_{b}"
                              for a, b in BUCKETS)}
            FROM x GROUP BY ALL
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.part", out)








############################################################
# summarize
############################################################
#
# who_<period>.parquet → the latency, wallet and price
# tables.
#
# Used by:
#   - main (below)
############################################################

def summarize(con, path, period):
    w = f"read_parquet('{path}')"
    n_props = con.execute("SELECT count(*) FROM pw").fetchone()[0]


    # STEP 1: latency of the first buyer after the proposal
    # =====================================================
    save(con.execute(f"""
        WITH f AS (
            SELECT block, log_index, min(first_off) FILTER (WHERE last_off > 0) AS first_after
            FROM {w} GROUP BY 1, 2
        )
        SELECT {n_props} AS n_proposals,
               {", ".join(f"count(*) FILTER (WHERE first_after <= {s}) / {n_props} AS bought_within_{s}s" for s in (5, 15, 30, 60, 300, 1800))},
               quantile_cont(first_after, 0.1) AS first_p10, quantile_cont(first_after, 0.5) AS first_p50,
               quantile_cont(first_after, 0.9) AS first_p90
        FROM f WHERE first_after IS NOT NULL
    """).df(), f"who_{period}_latency")


    # STEP 2: the wallets that take the post-proposal flow
    # ====================================================
    after = " + ".join(f"usd_{a}_{b}" for a, b in BUCKETS if a >= 0 and b <= 600)
    save(con.execute(f"""
        WITH a AS (
            SELECT address, count(*) AS n_proposals, sum({after}) AS usd_10m, median(first_off) AS med_first_off,
                   sum(vwap * ({after})) / nullif(sum({after}), 0) AS vwap_10m, bool_or(is_proposer) AS ever_proposer
            FROM {w} WHERE last_off > 0 AND first_off <= 600 GROUP BY 1
        ), r AS (SELECT *, row_number() OVER (ORDER BY usd_10m DESC) AS rk, sum(usd_10m) OVER () AS tot FROM a)
        SELECT rk, address, n_proposals, usd_10m, usd_10m / tot AS share, sum(usd_10m) OVER (ORDER BY rk) / tot AS cum_share,
               med_first_off, vwap_10m, ever_proposer
        FROM r WHERE rk <= 50 ORDER BY rk
    """).df(), f"who_{period}_wallets")


    # STEP 3: what the buyers paid, by offset bucket
    # ==============================================
    cols = [f"usd_{a if a >= 0 else 'm' + str(-a)}_{b}" for a, b in BUCKETS]
    save(con.execute(f"""
        SELECT {", ".join(f"sum({c}) AS {c}" for c in cols)},
               sum(usd) FILTER (WHERE is_proposer) / sum(usd) AS proposer_usd_share,
               count(DISTINCT address) AS n_wallets
        FROM {w}
    """).df(), f"who_{period}_flow")








############################################################
# main
############################################################
#
# The period on the command line (test: FAV_TOUCH_TEST=1).
#
# Used by:
#   - run by hand (docker run line in the header)
#   - 08_test.py (test period)
############################################################

def main():
    period = sys.argv[1]
    if period == "design":
        t_from, t_to = DESIGN_START, DESIGN_END
    elif period == "test" and os.environ.get("FAV_TOUCH_TEST") == "1":
        t_from, t_to = DESIGN_END, TEST_END
    else:
        sys.exit("the test period runs only with FAV_TOUCH_TEST=1")
    con = open_con()
    path = f"{CACHE}/who_{period}.parquet"
    build_who(con, t_from, t_to, path)
    summarize(con, path, period)








if __name__ == "__main__":
    main()
