############################################################
#  [*] favorites_v2/01_markets — the study's market table
#
#  One row per market of BOTH eras: the V1 catalog
#  (markets_v: event, slug, scheduled end_date) merged with
#  the production view (markets_v2: category, chain
#  resolution and its exact time, the up/down window), with
#  a stable integer id `mkt` for the tape buckets and the
#  cluster labels every statistic groups on.
#
#  What is knowable at decision time, and what is not:
#    sched_end — the scheduled end: the up/down window end,
#                else the catalog end_date, else the date /
#                time written in the question (q_end, an
#                approximation, see below). KNOWABLE.
#    res_epoch — the exact on-chain resolution time; only
#                for resolutions from 2026-04-02 on. EX POST:
#                lock-up measurement only, never a rule input.
#
#  Clusters (see fav_lib's header): `cluster` = up/down
#  window end, else catalog event, else neg-risk market id,
#  else category × resolution hour; `cluster_day` =
#  category × resolution (or last-trade) day.
#
#  Output: cache/markets.parquet. Prints the coverage table
#  and the q_end accuracy check against the catalog end.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/01_markets.py
############################################################


import os

from fav_lib import CACHE, MARKETS_PATH, open_con

# Month names → the question-date parser. Questions write
# dates as "on July 11", "on July 29, 9AM ET", "from
# August 21 to August 28, 2026": the LAST month-day of the
# text is taken as the scheduled day, a clock time after it
# (ET) as the exact end. Date-only questions end at the
# close of that day in ET (04:00 UTC next day, EDT) — most
# such questions (daily temperature, closing prices) settle
# on that day's data. EDT (UTC-4) is used throughout: the
# parsed markets are chain-discovered (2026-04-20 → 10-10).
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"








############################################################
# build_markets
############################################################
#
# The merge, in one COPY. A condition_id appearing twice in
# either source keeps one row (lowest id), so a join on it
# can never fan out. Up/down windows:
#
#   ud_h   — markets_v2's horizon (5m / 15m / 4h), else the
#            calibration study's slug rules (V1 catalog:
#            '-updown-<h>-<epoch>', hourly '-<h>am-et'
#            candles, daily 'up or down on'), else the
#            chain question "<Asset> Up or Down - June 22,
#            5AM ET" → 1h
#   ud_end — markets_v2's window end, else the catalog
#            end_date (= the window end for catalog up/down
#            markets), else the parsed hourly question
#
# Used by:
#   - main (below)
############################################################

def build_markets(con):
    con.execute(f"""
        COPY (
            WITH v AS (
                SELECT condition_id, event_id, slug, question, category, neg_risk, win1::DOUBLE AS win1,
                       end_date, updown_horizon, lower(trim(answer1)) AS a1, lower(trim(answer2)) AS a2
                FROM markets_v
                QUALIFY row_number() OVER (PARTITION BY condition_id ORDER BY market_id) = 1
            ), m2 AS (
                SELECT * FROM markets_v2
                QUALIFY row_number() OVER (PARTITION BY condition_id ORDER BY market_pk) = 1
            ), j AS (
                SELECT
                    coalesce(m2.condition_id, v.condition_id) AS condition_id,
                    coalesce(nullif(m2.category, ''), v.category, 'other') AS category,
                    coalesce(nullif(m2.question, ''), v.question, '') AS question,
                    coalesce(v.slug, '') AS slug,
                    nullif(v.event_id, '') AS event_id,
                    nullif(m2.neg_risk_market_id, '') AS nr_id,
                    coalesce(m2.neg_risk, v.neg_risk, false) AS neg_risk,
                    coalesce(nullif(m2.source, ''), 'catalog') AS source,
                    coalesce(m2.win1, v.win1) AS win1,
                    m2.payout,
                    epoch(m2.resolved_at)::BIGINT AS res_epoch,
                    epoch(v.end_date)::BIGINT AS end_epoch,
                    epoch(m2.first_at)::BIGINT AS first_epoch,
                    epoch(m2.last_at)::BIGINT AS last_epoch,
                    m2.maker_volume_usd AS vol_usd,
                    v.a1, v.a2,
                    nullif(m2.updown_horizon, '') AS h_v2, nullif(v.updown_horizon, '') AS h_v1,
                    epoch(m2.updown_end)::BIGINT AS ud_end_v2
                FROM m2 FULL OUTER JOIN v ON m2.condition_id = v.condition_id
            ), u AS (
                SELECT *,
                    CASE
                        WHEN category <> 'crypto_updown' THEN NULL
                        WHEN h_v2 IS NOT NULL THEN h_v2
                        WHEN h_v1 IS NOT NULL THEN h_v1
                        WHEN regexp_matches(slug, '(updown|up-or-down)-[0-9]+[mh]-[0-9]{{9,}}')
                            THEN regexp_extract(slug, '(updown|up-or-down)-([0-9]+[mh])-', 2)
                        WHEN regexp_matches(slug, '-[0-9]{{1,2}}-?(am|pm)-et(-candle)?$') THEN '1h'
                        WHEN question ILIKE '%up or down on %' THEN '1d'
                        WHEN regexp_matches(question, 'Up or Down - ({MONTHS}) [0-9]{{1,2}}, [0-9]{{1,2}}(AM|PM) ET$') THEN '1h'
                        ELSE 'other'
                    END AS ud_h,
                    -- the hourly chain question names the window START in ET
                    CASE WHEN category = 'crypto_updown' AND ud_end_v2 IS NULL AND slug = ''
                              AND regexp_matches(question, 'Up or Down - ({MONTHS}) [0-9]{{1,2}}, [0-9]{{1,2}}(AM|PM) ET$')
                         THEN epoch(strptime(regexp_extract(question, '- (({MONTHS}) [0-9]{{1,2}}), ', 1) || ' '
                                             || year(to_timestamp(first_epoch)), '%B %d %Y'))::BIGINT
                              + 3600 * ((regexp_extract(question, ', ([0-9]{{1,2}})(AM|PM) ET$', 1)::INT % 12)
                                        + CASE regexp_extract(question, '(AM|PM) ET$', 1) WHEN 'PM' THEN 12 ELSE 0 END)
                              + 4 * 3600 + 3600
                    END AS ud_end_q,
                    -- question date: the last "<Month> <day>" and an optional ", <h>[:mm]AM|PM ET" after it
                    regexp_extract(question, '.*({MONTHS}) ([0-9]{{1,2}})([^0-9]|$)', 1) AS q_mon,
                    regexp_extract(question, '.*({MONTHS}) ([0-9]{{1,2}})([^0-9]|$)', 2) AS q_day,
                    regexp_extract(question, '.*({MONTHS}) [0-9]{{1,2}}(, 20[0-9]{{2}})?, ([0-9]{{1,2}})(:([0-9]{{2}}))?(AM|PM) ET', 3) AS q_hr,
                    regexp_extract(question, '.*({MONTHS}) [0-9]{{1,2}}(, 20[0-9]{{2}})?, ([0-9]{{1,2}})(:([0-9]{{2}}))?(AM|PM) ET', 5) AS q_min,
                    regexp_extract(question, '.*({MONTHS}) [0-9]{{1,2}}(, 20[0-9]{{2}})?, ([0-9]{{1,2}})(:([0-9]{{2}}))?(AM|PM) ET', 6) AS q_ampm
                FROM j
            ), q AS (
                SELECT *,
                    CASE WHEN q_mon <> '' AND first_epoch IS NOT NULL
                         THEN epoch(try_strptime(q_mon || ' ' || q_day || ' ' || year(to_timestamp(first_epoch)), '%B %d %Y'))::BIGINT
                    END AS q_day0
                FROM u
            ), r AS (
                SELECT *,
                    -- a parsed day more than 30 days before the first trade is next year's
                    CASE WHEN q_day0 IS NULL THEN NULL
                         WHEN q_day0 < first_epoch - 30 * 86400
                         THEN epoch(to_timestamp(q_day0) + INTERVAL 1 YEAR)::BIGINT
                         ELSE q_day0 END AS q_day1
                FROM q
            )
            SELECT
                (row_number() OVER (ORDER BY condition_id) - 1)::INTEGER AS mkt,
                condition_id, category, question, slug, event_id, nr_id, neg_risk, source, win1, payout,
                res_epoch, end_epoch, first_epoch, last_epoch, vol_usd, a1, a2, ud_h,
                CASE ud_h WHEN '5m' THEN 300 WHEN '15m' THEN 900 WHEN '1h' THEN 3600
                          WHEN '4h' THEN 14400 WHEN '1d' THEN 86400 END AS ud_sec,
                CASE WHEN category = 'crypto_updown' THEN coalesce(ud_end_v2, end_epoch, ud_end_q) END AS ud_end,
                CASE WHEN q_day1 IS NULL THEN NULL
                     WHEN q_hr <> '' THEN q_day1 + 3600 * ((q_hr::INT % 12) + CASE q_ampm WHEN 'PM' THEN 12 ELSE 0 END)
                                          + 60 * coalesce(nullif(q_min, '')::INT, 0) + 4 * 3600
                     ELSE q_day1 + 86400 + 4 * 3600 END AS q_end
            FROM r
        ) TO '{MARKETS_PATH}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{MARKETS_PATH}.part", MARKETS_PATH)








############################################################
# add_labels
############################################################
#
# Second pass over the written table: the knowable
# scheduled end `sched_end` (window end → catalog end →
# question end) with its source, and the two cluster
# labels. Rewrites markets.parquet in place.
#
# Used by:
#   - main (below)
############################################################

def add_labels(con):
    con.execute(f"""
        COPY (
            SELECT *,
                coalesce(ud_end, end_epoch, q_end) AS sched_end,
                CASE WHEN ud_end IS NOT NULL THEN 'window' WHEN end_epoch IS NOT NULL THEN 'catalog'
                     WHEN q_end IS NOT NULL THEN 'question' END AS sched_src,
                CASE WHEN category = 'crypto_updown' AND ud_end IS NOT NULL THEN 'w' || ud_end
                     WHEN event_id IS NOT NULL THEN 'e' || event_id
                     WHEN nr_id IS NOT NULL THEN 'n' || nr_id
                     WHEN res_epoch IS NOT NULL THEN 'h' || category || (res_epoch // 3600)
                     ELSE 'm' || condition_id END AS cluster,
                category || (coalesce(res_epoch, last_epoch, 0) // 86400) AS cluster_day
            FROM read_parquet('{MARKETS_PATH}')
        ) TO '{MARKETS_PATH}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{MARKETS_PATH}.part", MARKETS_PATH)








############################################################
# report
############################################################
#
# Coverage per category × source (resolution, exact time,
# scheduled end and its source), the up/down labels, and
# how close the question-date parse lands to the catalog
# end_date where a market has both (the parse's accuracy
# check — it is only ever used where no catalog end exists).
#
# Used by:
#   - main (below)
############################################################

def report(con):
    m = f"read_parquet('{MARKETS_PATH}')"
    with_cov = con.execute(f"""
        SELECT category, source, count(*) n, count(win1) n_win1, count(res_epoch) n_res_time,
               count(sched_end) n_sched, count(*) FILTER (WHERE sched_src = 'question') n_sched_q,
               count(DISTINCT cluster) n_clusters
        FROM {m} GROUP BY 1, 2 ORDER BY 3 DESC
    """).df()
    print(with_cov.to_string(index=False))
    print(con.execute(f"""
        SELECT ud_h, count(*) n, count(ud_end) n_end, count(res_epoch) n_res FROM {m}
        WHERE category = 'crypto_updown' GROUP BY 1 ORDER BY 2 DESC
    """).df().to_string(index=False))
    print(con.execute(f"""
        SELECT category, count(*) n,
               round(quantile_cont((q_end - end_epoch) / 3600, 0.1), 1) p10_h,
               round(quantile_cont((q_end - end_epoch) / 3600, 0.5), 1) p50_h,
               round(quantile_cont((q_end - end_epoch) / 3600, 0.9), 1) p90_h,
               round(avg((abs(q_end - end_epoch) <= 12 * 3600)::INT), 3) share_within_12h
        FROM {m} WHERE q_end IS NOT NULL AND end_epoch IS NOT NULL AND category <> 'crypto_updown'
        GROUP BY 1 ORDER BY 2 DESC
    """).df().to_string(index=False))








############################################################
# main
############################################################
#
# Builds and labels markets.parquet, then prints coverage.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    os.makedirs(CACHE, exist_ok=True)
    con = open_con()
    build_markets(con)
    add_labels(con)
    report(con)








if __name__ == "__main__":
    main()
