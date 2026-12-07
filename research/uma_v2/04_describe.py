############################################################
#  [*] uma_v2/04_describe — what a proposal is worth as
#      information
#
#  Descriptive, over every proposal of the study window
#  (DESIGN_START → TEST_END, both periods reported apart):
#
#    describe_semantics — settle price vs the market's chain
#        outcome per requester (the 1 → token1 / 0 → token2
#        / 0.5 → 50-50 reading, checked, not assumed)
#    describe_liveness  — proposal → liveness end, → settle,
#        → the market's on-chain resolution (the lock-up a
#        buyer at the proposal faces), undisputed vs disputed
#    describe_disputes  — dispute rate per requester ×
#        category × period, time to dispute, and how often
#        the final outcome differs from the disputed (and
#        from an undisputed) proposal: the flip rate
#
#  Universe: proposals mapped to a traded, non-up/down market
#  (up/down windows are out of scope). Re-proposals after a
#  dispute are their own rows (req_rank > 1).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/uma_v2/04_describe.py
############################################################


from uma_lib import DESIGN_END, DESIGN_START, IGNORE_BELOW, PROPS_PATH, TEST_END, open_con, save








############################################################
# load
############################################################
#
# proposals.parquet → temp table `pr` with the derived
# labels: period (design / test / other), proposed and final
# outcome (token1 / token2 / half / ignore), flip (final ≠
# proposed), disputed, and the three lags in seconds.
#
# Used by:
#   - main (below)
############################################################

def load(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE pr AS
        SELECT *,
            CASE WHEN block_ts >= {DESIGN_START} AND block_ts < {DESIGN_END} THEN 'design'
                 WHEN block_ts >= {DESIGN_END} AND block_ts < {TEST_END} THEN 'test' ELSE 'other' END AS period,
            CASE WHEN price < {IGNORE_BELOW} THEN 'ignore' WHEN price = 1 THEN 'token1' WHEN price = 0 THEN 'token2'
                 WHEN price = 0.5 THEN 'half' ELSE 'other' END AS proposed,
            CASE WHEN payout = '[1, 1]' THEN 'half' WHEN win1 = 1 THEN 'token1' WHEN win1 = 0 THEN 'token2' END AS final,
            CASE WHEN settle_price < {IGNORE_BELOW} THEN 'ignore' WHEN settle_price = 1 THEN 'token1'
                 WHEN settle_price = 0 THEN 'token2' WHEN settle_price = 0.5 THEN 'half' END AS settled,
            n_dispute > 0 AS disputed,
            expiration_ts - block_ts AS liveness_s,
            settle_ts - block_ts AS to_settle_s,
            res_epoch - block_ts AS to_res_s,
            dispute_ts - block_ts AS to_dispute_s
        FROM read_parquet('{PROPS_PATH}')
        WHERE first_epoch IS NOT NULL AND category <> 'crypto_updown'
    """)








############################################################
# main
############################################################
#
# The three descriptive tables.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    load(con)


    # STEP 1: settle price vs the chain outcome, per requester
    # ========================================================
    save(con.execute("""
        SELECT req, settled, final, count(*) AS n FROM pr
        WHERE settled IS NOT NULL AND final IS NOT NULL GROUP BY ALL ORDER BY 1, 2, 3
    """).df(), "describe_semantics")


    # STEP 2: liveness and lock-up (seconds), undisputed vs disputed
    # ==============================================================
    q = lambda c: ", ".join(f"quantile_cont({c}, {p}) AS {c}_p{int(p * 100)}" for p in (0.1, 0.5, 0.9, 0.99))
    save(con.execute(f"""
        SELECT req, period, disputed, count(*) AS n, {q('liveness_s')}, {q('to_settle_s')}, {q('to_res_s')}
        FROM pr WHERE period <> 'other' AND proposed IN ('token1', 'token2', 'half') AND final IS NOT NULL
        GROUP BY ALL ORDER BY ALL
    """).df(), "describe_liveness")
    save(con.execute(f"""
        SELECT category, period, count(*) AS n, quantile_cont(liveness_s, 0.5) AS liveness_p50,
               quantile_cont(to_res_s, 0.5) AS to_res_p50, quantile_cont(to_res_s, 0.9) AS to_res_p90
        FROM pr WHERE period <> 'other' AND NOT disputed AND proposed IN ('token1', 'token2') AND final IS NOT NULL
        GROUP BY ALL ORDER BY ALL
    """).df(), "describe_liveness_category")


    # STEP 3: disputes and flips
    # ==========================
    save(con.execute("""
        SELECT req, category, period, count(*) AS n_proposals,
               avg(disputed::INT) AS dispute_rate,
               quantile_cont(to_dispute_s, 0.5) FILTER (WHERE disputed) AS to_dispute_p50,
               count(*) FILTER (WHERE disputed AND final IS NOT NULL) AS n_disputed_resolved,
               avg((final <> proposed)::INT) FILTER (WHERE disputed AND final IS NOT NULL) AS flip_rate_disputed,
               avg((final <> proposed)::INT) FILTER (WHERE NOT disputed AND final IS NOT NULL) AS flip_rate_undisputed,
               count(*) FILTER (WHERE NOT disputed AND final IS NOT NULL AND final <> proposed) AS n_flip_undisputed,
               avg((proposed = 'half')::INT) AS half_proposal_rate,
               avg((proposed = 'ignore')::INT) AS ignore_proposal_rate
        FROM pr WHERE period <> 'other'
        GROUP BY GROUPING SETS ((req, category, period), (req, period), (period))
        ORDER BY ALL
    """).df(), "describe_disputes")
    save(con.execute("""
        SELECT req, period, proposed, final, req_rank > 1 AS reproposal, count(*) AS n
        FROM pr WHERE disputed AND period <> 'other' GROUP BY ALL ORDER BY ALL
    """).df(), "describe_dispute_outcomes")








if __name__ == "__main__":
    main()
