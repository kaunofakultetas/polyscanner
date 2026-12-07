############################################################
#  [*] uma_v2/09_summary — the tables of the findings
#
#  reaction_<period> — per bucket of the proposed token's
#      last price BEFORE the proposal block (its age, the
#      win rate), how fast the market reprices: the share of
#      proposals whose token trades at ≥ 0.99 within 5 / 15 /
#      60 / 600 s, the median time to that, the median price
#      at +45 s / +10 min, and the taker USD that buys the
#      token in (T, T+1m], (T+1m, T+10m], (T+10m, T+1h]
#  reaction_offsets_<period> — the share of proposals whose
#      token's last trade is still < 0.99 / < 0.995 at each
#      offset, and the share with any trade in each window
#
#  Reads cache/paths_<period>.parquet and proposals.parquet
#  only. 08_test.py runs it for the test period.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/uma_v2/09_summary.py design
############################################################


import os
import sys

from uma_lib import CACHE, PROPS_PATH, open_con, save

OFFSETS = [-60, 0, 5, 15, 30, 45, 60, 120, 300, 600, 1800, 3600]








############################################################
# reaction
############################################################
#
# The two reaction tables of one period (see the header).
#
# Used by:
#   - main (below)
#   - 08_test.py
############################################################

def reaction(con, period):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE rp AS
        SELECT a.*, pr.category, pr.req,
               CASE WHEN pr.payout = '[1, 1]' THEN 0.5 WHEN a.token = 1 THEN pr.win1 ELSE 1 - pr.win1 END AS win
        FROM read_parquet('{CACHE}/paths_{period}.parquet') a JOIN read_parquet('{PROPS_PATH}') pr USING (block, log_index)
        WHERE pr.win1 IS NOT NULL OR pr.payout = '[1, 1]'
    """)
    bucket = """CASE WHEN p_0 IS NULL THEN '6 no trade before' WHEN p_0 < 0.5 THEN '5 <0.50' WHEN p_0 < 0.9 THEN '4 0.50-0.90'
                     WHEN p_0 < 0.97 THEN '3 0.90-0.97' WHEN p_0 < 0.99 THEN '2 0.97-0.99' WHEN p_0 < 0.995 THEN '1 0.990-0.995'
                     ELSE '0 >=0.995' END"""
    save(con.execute(f"""
        SELECT {bucket} AS pre_price, count(*) AS n, count(*) / sum(count(*)) OVER () AS share,
               avg(win) AS win_rate, median(age_0) / 60 AS pre_age_min_p50,
               {", ".join(f"avg((t990 <= {s})::INT) AS reach99_{s}s" for s in (5, 15, 60, 600))},
               median(t990) AS t99_p50_s, median(p_45) AS p45_p50, median(p_600) AS p600_p50,
               avg((usd_0_60 > 0)::INT) AS any_buy_1m, sum(usd_0_60) AS usd_0_60, sum(usd_60_600) AS usd_60_600,
               sum(usd_600_3600) AS usd_600_3600
        FROM rp GROUP BY 1 ORDER BY 1
    """).df(), f"reaction_{period}")
    # the offset columns are named p_<seconds>, negative ones too: always quote them
    cols = ", ".join(f'avg(("p_{o}" < 0.99)::INT) FILTER (WHERE "p_{o}" IS NOT NULL) AS below99_{o if o >= 0 else "m" + str(-o)}'
                     for o in OFFSETS)
    save(con.execute(f"SELECT {cols}, count(*) AS n FROM rp").df(), f"reaction_offsets_{period}")








############################################################
# main
############################################################
#
# The reaction tables for the period on the command line
# (test: FAV_TOUCH_TEST=1).
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    period = sys.argv[1]
    if period == "test" and os.environ.get("FAV_TOUCH_TEST") != "1":
        sys.exit("the test period runs only with FAV_TOUCH_TEST=1")
    reaction(open_con(), period)








if __name__ == "__main__":
    main()
