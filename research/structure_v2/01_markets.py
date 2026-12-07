############################################################
#  [*] structure_v2/01_markets — the study's market dictionary
#
#  One row per market seen in EITHER source — the V1 catalog
#  (markets_v, 1.02M) and the production market table
#  (markets_v2, 2.58M, every market that traded) — with a
#  stable integer id `mkt` and everything the analyses need:
#
#    question, slug, event_id, event_title — text (catalog
#        first; V2-era chain-only markets carry only the
#        question, no slug / event)
#    neg_risk, set_key — the neg-risk set: the NegRisk
#        adapter's market id when known; a V1 market without
#        one inherits it from another market of its event,
#        else 'ev:<event_id>' (no event holds two adapter
#        ids, checked in 00 exploration)
#    category — the production category (identical to the
#        research CATEGORY_SQL wherever both exist)
#    answer1 / answer2 — catalog outcome labels (NULL for
#        chain-only markets); atype — yes_no / over_under /
#        up_down / teams / other, from the labels, else from
#        the question form (atype_q, agreement reported)
#    win1 — 1.0 token1 won / 0.0 token2 won (catalog, else
#        chain; the two never disagree), payout vector
#    resolved_epoch — exact chain resolution time (V2 era;
#        NULL for most V1 markets — use the last fill)
#    end_epoch — scheduled end (catalog only)
#    t0_prod / tl_prod — first / last fill per production
#
#  02_tape.py adds the tape-based first / last fill per era.
#
#  Output: cache/markets.parquet; results/markets_summary.csv
#  and markets_atype_check.csv.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/01_markets.py
############################################################


import os

from structure_lib import CACHE, MARKETS_PATH, V2_START, log, open_con, save

# question-form outcome type for markets without catalog
# answer labels; checked against the labels where both exist
ATYPE_Q_SQL = r"""
    CASE
        WHEN neg_risk                                                   THEN 'yes_no'
        WHEN regexp_matches(lower(question), '(o/u [0-9]|over/under [0-9])') THEN 'over_under'
        WHEN lower(question) LIKE '%up or down%'                        THEN 'up_down'
        WHEN regexp_matches(lower(question), '^spread: ')                THEN 'teams'
        WHEN regexp_matches(lower(question), '^will ')                   THEN 'yes_no'
        WHEN regexp_matches(lower(question), ' by (january|february|march|april|may|june|july|august|september|october|november|december)')
             AND right(trim(question), 1) = '?'                          THEN 'yes_no'
        WHEN regexp_matches(question, ' vs\.? ') AND right(trim(question), 1) <> '?' THEN 'teams'
        ELSE 'other'
    END
"""








############################################################
# build_markets
############################################################
#
# The FULL OUTER JOIN of catalog and production rows, the
# neg-risk set key, the outcome types and the integer id.
# A condition_id that appears twice in the catalog keeps its
# lowest market_id row, so no join can ever fan a fill out
# into two markets.
#
# Used by:
#   - main (below)
############################################################

def build_markets(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE u AS
        WITH v AS (
            SELECT condition_id, market_id, event_id, question, slug, event_title, neg_risk,
                   end_date, created_at, answer1, answer2, win1::DOUBLE AS win1, category
            FROM markets_v
            QUALIFY row_number() OVER (PARTITION BY condition_id ORDER BY market_id) = 1
        )
        SELECT
            condition_id,
            coalesce(nullif(v.question, ''), nullif(m.question, '')) AS question,
            coalesce(nullif(v.slug, ''), nullif(m.slug, '')) AS slug,
            coalesce(nullif(v.event_id, ''), nullif(m.event_id, '')) AS event_id,
            coalesce(nullif(v.event_title, ''), nullif(m.event_title, '')) AS event_title,
            coalesce(v.neg_risk, m.neg_risk, false) AS neg_risk,
            nullif(m.neg_risk_market_id, '') AS nrid,
            coalesce(nullif(m.category, ''), v.category, 'other') AS category,
            v.answer1, v.answer2,
            coalesce(v.win1, m.win1) AS win1,
            nullif(m.payout, '') AS payout,
            epoch(m.resolved_at)::BIGINT AS resolved_epoch,
            epoch(coalesce(v.end_date, m.end_date))::BIGINT AS end_epoch,
            epoch(v.created_at)::BIGINT AS created_epoch,
            m.created_block,
            epoch(m.first_at)::BIGINT AS t0_prod,
            epoch(m.last_at)::BIGINT AS tl_prod,
            m.maker_volume_usd, m.maker_fills,
            CASE WHEN v.condition_id IS NOT NULL THEN 'catalog' ELSE coalesce(nullif(m.source, ''), 'none') END AS src
        FROM v FULL OUTER JOIN markets_v2 m USING (condition_id)
    """)


    # STEP 1: the neg-risk set key — the adapter id, else the
    # id another market of the same event carries, else the
    # event itself
    # =======================================================
    con.execute("""
        CREATE OR REPLACE TEMP TABLE ev_nrid AS
        SELECT event_id, min(nrid) AS ev_nrid
        FROM u WHERE neg_risk AND nrid IS NOT NULL AND event_id IS NOT NULL
        GROUP BY 1
    """)


    # STEP 2: outcome types and the integer id
    # ========================================
    con.execute(f"""
        COPY (
            SELECT
                (row_number() OVER (ORDER BY u.condition_id) - 1)::INTEGER AS mkt,
                u.*,
                CASE WHEN u.neg_risk THEN coalesce(u.nrid, e.ev_nrid, 'ev:' || u.event_id) END AS set_key,
                CASE
                    WHEN u.answer1 IS NULL THEN NULL
                    WHEN lower(u.answer1) = 'yes' AND lower(u.answer2) = 'no' THEN 'yes_no'
                    WHEN lower(u.answer1) LIKE 'over%' AND lower(u.answer2) LIKE 'under%' THEN 'over_under'
                    WHEN lower(u.answer1) = 'up' AND lower(u.answer2) = 'down' THEN 'up_down'
                    WHEN regexp_matches(lower(u.question), '(^spread: | vs[.]? )') THEN 'teams'
                    ELSE 'other'
                END AS atype_cat,
                {ATYPE_Q_SQL.replace('neg_risk', 'u.neg_risk').replace('question', 'u.question')} AS atype_q,
                u.category = 'crypto_updown' AS ud
            FROM u LEFT JOIN ev_nrid e USING (event_id)
        ) TO '{MARKETS_PATH}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{MARKETS_PATH}.part", MARKETS_PATH)








############################################################
# summarize
############################################################
#
# The sanity tables: markets per source × era × category
# (with neg-risk and resolution coverage), and how well the
# question-form outcome type matches the catalog labels.
#
# Used by:
#   - main (below)
############################################################

def summarize(con):
    m = f"read_parquet('{MARKETS_PATH}')"
    save(con.execute(f"""
        SELECT src, t0_prod >= {V2_START} AS v2_era, category,
               count(*) AS n, count(*) FILTER (WHERE neg_risk) AS n_negrisk,
               count(DISTINCT set_key) AS n_sets, count(*) FILTER (WHERE win1 IS NOT NULL) AS n_resolved,
               count(*) FILTER (WHERE resolved_epoch IS NOT NULL) AS n_resolved_at,
               count(*) FILTER (WHERE end_epoch IS NOT NULL) AS n_end, round(sum(maker_volume_usd) / 1e6, 1) AS maker_usd_m
        FROM {m}
        GROUP BY ALL ORDER BY src, v2_era, n DESC
    """).df(), "markets_summary")
    save(con.execute(f"""
        SELECT atype_cat, atype_q, count(*) AS n
        FROM {m} WHERE atype_cat IS NOT NULL AND NOT ud
        GROUP BY ALL ORDER BY n DESC
    """).df(), "markets_atype_check")








############################################################
# main
############################################################
#
# Builds the dictionary, then prints the sanity tables.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    os.makedirs(CACHE, exist_ok=True)
    con = open_con()
    build_markets(con)
    n = con.execute(f"SELECT count(*) FROM read_parquet('{MARKETS_PATH}')").fetchone()[0]
    log(f"markets.parquet: {n:,} rows")
    summarize(con)








if __name__ == "__main__":
    main()
