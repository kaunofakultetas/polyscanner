############################################################
#  [*] uma_v2/02_proposals — every proposal, mapped to its
#      market
#
#  The oracle identifies a request by (requester, ancillary
#  data, request timestamp). One request carries at most one
#  ProposePrice, optionally one DisputePrice, and a Settle;
#  after a dispute the adapter re-requests (a new request_ts
#  for the same question), so a question can carry several
#  proposals. Price semantics of the UMA CTF adapter, checked
#  on 847,889 settled binary questions with zero mismatches
#  (04_describe.py repeats the check per requester):
#  1 → token1 (answer1, "Yes") wins, 0 → token2 wins,
#  0.5 → 50-50; int256-min ("ignore", < IGNORE_BELOW) drops
#  the request.
#
#  Mapping to markets:
#    std / old — ancillary_hash IS the adapter's question_id
#                (question_ids.csv → condition_id)
#    nr        — nothing matches by hash: the ancillary title
#                ("q: title: <X>, description: …") is matched
#                to the question text of neg-risk markets,
#                kept only when exactly ONE traded market
#                with that text was alive at the question's
#                first proposal (first fill ≤ proposal ≤ its
#                chain resolution); ambiguous matches dropped
#
#  Outputs: cache/proposals.parquet (one row per proposal
#  event, with its request's dispute / settle, the question's
#  request count and rank, and the market: mkt, category,
#  win1, payout, res_epoch, clusters) and
#  results/match_rates.csv.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/uma_v2/02_proposals.py
############################################################


import os

from uma_lib import MARKETS_PATH, OO_GLOB, PROPS_PATH, QID_PATH, REQUESTERS, open_con, save








############################################################
# build_requests
############################################################
#
# The oracle events → temp table `rq`, one row per request
# that had a proposal: the proposal (block, time, proposer,
# price, liveness end, ancillary head), the request's
# dispute (first one: time, disputer) and settle (last one:
# time, price), and per question the number of requests and
# this request's rank by time.
#
# Used by:
#   - main (below)
############################################################

def build_requests(con):
    req = " ".join(f"WHEN '{a}' THEN '{n}'" for a, n in REQUESTERS.items())
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE ev AS
        SELECT *, CASE requester {req} END AS req FROM read_parquet('{OO_GLOB}')
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE rq AS
        WITH p AS (
            SELECT req, ancillary_hash, request_ts,
                   arg_min(block, block * 100000 + log_index) AS block,
                   arg_min(log_index, block * 100000 + log_index) AS log_index,
                   arg_min(tx, block * 100000 + log_index) AS tx,
                   arg_min(block_ts, block * 100000 + log_index) AS block_ts,
                   arg_min(proposer, block * 100000 + log_index) AS proposer,
                   arg_min(price, block * 100000 + log_index) AS price,
                   arg_min(expiration_ts, block * 100000 + log_index) AS expiration_ts,
                   arg_min(ancillary_head, block * 100000 + log_index) AS ancillary_head,
                   count(*) AS n_propose
            FROM ev WHERE event = 'propose' GROUP BY ALL
        ), d AS (
            SELECT req, ancillary_hash, request_ts, min(block_ts) AS dispute_ts,
                   arg_min(disputer, block) AS disputer, count(*) AS n_dispute
            FROM ev WHERE event = 'dispute' GROUP BY ALL
        ), s AS (
            SELECT req, ancillary_hash, request_ts, max(block_ts) AS settle_ts, arg_max(price, block) AS settle_price
            FROM ev WHERE event = 'settle' GROUP BY ALL
        )
        SELECT p.*, d.dispute_ts, d.disputer, coalesce(d.n_dispute, 0) AS n_dispute, s.settle_ts, s.settle_price,
               count(*) OVER (PARTITION BY p.req, p.ancillary_hash) AS n_req,
               row_number() OVER (PARTITION BY p.req, p.ancillary_hash ORDER BY p.block_ts, p.request_ts) AS req_rank,
               min(p.block_ts) OVER (PARTITION BY p.req, p.ancillary_hash) AS first_prop_ts
        FROM p LEFT JOIN d USING (req, ancillary_hash, request_ts) LEFT JOIN s USING (req, ancillary_hash, request_ts)
    """)








############################################################
# build_mapping
############################################################
#
# Question → condition_id as temp table `qmap` (req,
# ancillary_hash, condition_id, match): by hash for the
# std / old adapters; for nr by the exact ancillary title
# among neg-risk markets traded at the first proposal, kept
# only when unique. Also returns the nr matching outcome
# counts per question (no title / no text match / no traded
# market alive / unique / ambiguous).
#
# Used by:
#   - main (below)
############################################################

def build_mapping(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE qid AS
        SELECT * FROM read_csv('{QID_PATH}', header = false,
            columns = {{'qid': 'VARCHAR', 'condition_id': 'VARCHAR', 'neg_risk': 'VARCHAR', 'nr_id': 'VARCHAR', 'question': 'VARCHAR'}})
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE qn AS
        SELECT req, ancillary_hash, min(first_prop_ts) AS first_prop_ts,
               any_value(regexp_extract(ancillary_head, '^q: title: (.*?), description:', 1)) AS title
        FROM rq WHERE req = 'nr' GROUP BY 1, 2
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE nr_match AS
        WITH cand AS (
            SELECT q.question, q.condition_id, mk.first_epoch, mk.res_epoch
            FROM qid q JOIN read_parquet('{MARKETS_PATH}') mk USING (condition_id)
            WHERE q.neg_risk = 't'
        ), txt AS (
            SELECT DISTINCT question FROM qid WHERE neg_risk = 't'
        ), j AS (
            SELECT qn.ancillary_hash, qn.title, c.condition_id,
                   c.first_epoch IS NOT NULL AND qn.first_prop_ts >= c.first_epoch
                       AND qn.first_prop_ts <= coalesce(c.res_epoch, 9e12) AS alive
            FROM qn LEFT JOIN cand c ON c.question = qn.title AND qn.title <> ''
        )
        SELECT j.ancillary_hash, any_value(j.title) AS title,
               count(*) FILTER (WHERE alive) AS n_alive,
               any_value(condition_id) FILTER (WHERE alive) AS condition_id,
               bool_or(t.question IS NOT NULL) AS has_text
        FROM j LEFT JOIN txt t ON t.question = j.title
        GROUP BY 1
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE qmap AS
        SELECT DISTINCT rq.req, rq.ancillary_hash, q.condition_id, 'hash' AS match
        FROM rq JOIN qid q ON q.qid = lower(rq.ancillary_hash)
        WHERE rq.req IN ('std', 'old')
        UNION ALL
        SELECT 'nr', ancillary_hash, condition_id, 'title' FROM nr_match WHERE n_alive = 1
    """)
    return con.execute("""
        SELECT CASE WHEN coalesce(title, '') = '' THEN 'no_title' WHEN NOT has_text THEN 'no_text_match'
                    WHEN n_alive = 0 THEN 'no_traded_market_alive' WHEN n_alive = 1 THEN 'unique'
                    ELSE 'ambiguous' END AS nr_outcome, count(*) AS n_questions
        FROM nr_match GROUP BY 1 ORDER BY 2 DESC
    """).df()








############################################################
# write_proposals
############################################################
#
# rq × qmap × the favorites_v2 market table →
# proposals.parquet (one row per proposal event).
#
# Used by:
#   - main (below)
############################################################

def write_proposals(con):
    con.execute(f"""
        COPY (
            SELECT rq.* EXCLUDE (ancillary_head),
                   regexp_extract(rq.ancillary_head, '^q: title: (.*?), description:', 1) AS title,
                   qm.condition_id, qm.match,
                   mk.mkt, mk.category, mk.question, mk.neg_risk, mk.win1, mk.payout, mk.res_epoch,
                   mk.first_epoch, mk.last_epoch, mk.cluster, mk.cluster_day, mk.sched_end
            FROM rq
            LEFT JOIN qmap qm USING (req, ancillary_hash)
            LEFT JOIN read_parquet('{MARKETS_PATH}') mk ON mk.condition_id = qm.condition_id
            ORDER BY rq.block_ts
        ) TO '{PROPS_PATH}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{PROPS_PATH}.part", PROPS_PATH)








############################################################
# main
############################################################
#
# Requests → mapping → proposals.parquet → match rates.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    build_requests(con)
    nr = build_mapping(con)
    write_proposals(con)
    save(nr, "match_nr_outcomes")
    save(con.execute(f"""
        SELECT req, count(*) AS n_proposals, count(DISTINCT ancillary_hash) AS n_questions,
               count(condition_id) AS n_mapped, count(mkt) AS n_in_market_table,
               count(*) FILTER (WHERE first_epoch IS NOT NULL) AS n_traded,
               count(*) FILTER (WHERE first_epoch IS NOT NULL AND category <> 'crypto_updown') AS n_traded_non_updown,
               count(*) FILTER (WHERE n_dispute > 0) AS n_disputed,
               count(*) FILTER (WHERE req_rank > 1) AS n_reproposals
        FROM read_parquet('{PROPS_PATH}') GROUP BY 1 ORDER BY 2 DESC
    """).df(), "match_rates")








if __name__ == "__main__":
    main()
