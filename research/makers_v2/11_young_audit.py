############################################################
#  [*] 11_young_audit — what the young-market longshot
#  fills are (post-test audit of R1–R4)
#
#  R1–R4 (10_test.py) are resting maker orders on the cheap
#  side (the token the maker ends up long costs < 10c, i.e.
#  bids at 0–10c or asks at 90–100c) in markets less than
#  an hour past their first fill. They passed the one-shot
#  test with returns of +86% to +318% per $ of position.
#  This audit asks where that comes from, on the V2 tape
#  (design and test windows; the V1 tape was deleted after
#  its engine pass), per maker fill of non-updown markets
#  with q < 0.10 and age < 1 h:
#
#    by_payoff     what the maker's token paid: won (1),
#                  lost (0), a 50-50 void (0.5)
#    by_category   per category
#    by_minute     minutes since the market's first fill
#    by_levels     the taker sweep's price levels (one
#                  taker, one second) the fill sat in
#    makers /      concentration: the top 1 / 10 / 100
#    takers        wallets' share of the PnL, distinct
#                  wallets, and the takers' V1 archetype /
#                  tier as of the fill month (06_tiers)
#    top_markets   the 25 markets with the most maker PnL
#                  (question text, no addresses)
#    by_relation   PnL between related wallets: self or
#                  "sibling" pairs (first fills < 60 s
#                  apart), "reciprocal" pairs (each the
#                  other's maker in the window), and the
#                  "clean" rest
#    rules_clean   R1, R2, R4 on all fills and on the clean
#                  fills (event-clustered bootstrap)
#
#  PnL = Σ tok · (payoff − q) for the maker's long token,
#  net of the maker fee; per $ = / Σ tok · q.
#
#    results/young_*.csv
#
#    python3 /research/makers_v2/11_young_audit.py
############################################################


import pandas as pd

from makers_common import (
    study_connect, log, save, tape_path, cluster_bootstrap, MARKETS_PATH, WALLETS_PATH, TIERS_PATH, DESIGN_END,
    TEST_END, CUTOVER_EPOCH, RES_EDGE,
)

# the audited cell: maker long a token below Q_MAX in a
# market younger than AGE_MAX seconds
Q_MAX = 0.10
AGE_MAX = 3600

# two wallets whose first fills are this close are taken
# for siblings (one owner)
SIBLING_S = 60








############################################################
# main
############################################################
#
# The audited fills into a temp table (one tape pass), then
# the grouped tables.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()


    # STEP 1: the audited maker fills, with payoff and window
    # =======================================================
    log("young-market cheap-side maker fills from the V2 tape")
    con.execute(f"""
        CREATE TEMP TABLE yf AS
        WITH f AS (
            SELECT t.mid, t.epoch, t.wid, t.cwid, t.tok, t.fee, long1(t.flags) AS l1, p1(t.flags, t.price) AS p1
            FROM read_parquet('{tape_path("v2")}') t
            WHERE is_maker(t.flags) AND NOT is_ref(t.flags) AND t.tok > 0 AND t.price > 0 AND t.price < 1
              AND t.epoch >= {CUTOVER_EPOCH} AND t.epoch < {TEST_END}
        )
        SELECT f.*, m.category, m.eid, m.question, m.res_t, m.payoff1,
               CASE WHEN f.l1 = 1 THEN f.p1 ELSE 1 - f.p1 END AS q,
               CASE WHEN f.l1 = 1 THEN m.payoff1 ELSE 1 - m.payoff1 END AS pay,
               f.epoch - m.first_epoch AS age,
               CASE WHEN f.epoch < {DESIGN_END} THEN 'V2d' ELSE 'test' END AS win,
               (date_part('year', to_timestamp(f.epoch)) * 100 + date_part('month', to_timestamp(f.epoch)))::INTEGER
                   AS month
        FROM f JOIN read_parquet('{MARKETS_PATH}') m USING (mid)
        WHERE NOT m.updown AND f.epoch - m.first_epoch < {AGE_MAX}
          AND CASE WHEN f.l1 = 1 THEN f.p1 ELSE 1 - f.p1 END < {Q_MAX}
          AND m.payoff1 IS NOT NULL
          AND m.res_t < CASE WHEN f.epoch < {DESIGN_END} THEN {DESIGN_END} ELSE {RES_EDGE} END
    """)
    con.execute("""
        CREATE TEMP TABLE yl AS
        SELECT *, max(lev) OVER (PARTITION BY mid, epoch, cwid, l1) AS levels
        FROM (SELECT *, dense_rank() OVER (PARTITION BY mid, epoch, cwid, l1 ORDER BY l1 * p1 DESC) AS lev FROM yf)
    """)
    n = con.execute("SELECT count(*), count(DISTINCT mid) FROM yl").fetchone()
    log(f"audited fills: {n[0]:,} in {n[1]:,} markets")
    agg = ("count(*) AS fills, count(DISTINCT mid) AS markets, count(DISTINCT eid) AS events, sum(tok * q) AS usd, "
           "sum(tok * (pay - q) - fee) AS pnl, sum(tok * (pay - q) - fee) / sum(tok * q) AS ret, avg(q) AS mean_q, "
           "sum(tok * pay) / sum(tok) AS pay_rate")


    # STEP 2: payoff, category, minute, sweep levels
    # ==============================================
    for name, key in (("young_by_payoff", "CASE WHEN pay = 1 THEN 'won' WHEN pay = 0 THEN 'lost' ELSE 'void (0.5)' END"),
                      ("young_by_category", "category"),
                      ("young_by_minute", "least(age // 600, 5) * 10"),
                      ("young_by_levels", "least(levels, 3)"),
                      ("young_by_month", "month")):
        save(con.execute(f"SELECT win, {key} AS k, {agg} FROM yl GROUP BY ALL ORDER BY 1, 2").df(), name)


    # STEP 3: who is on each side
    # ===========================
    for name, col in (("young_makers", "wid"), ("young_takers", "cwid")):
        save(con.execute(f"""
            WITH w AS (SELECT win, {col} AS w, sum(tok * (pay - q) - fee) AS pnl, sum(tok * q) AS usd, count(*) AS n
                       FROM yl GROUP BY ALL),
                 r AS (SELECT *, row_number() OVER (PARTITION BY win ORDER BY pnl DESC) AS rk FROM w)
            SELECT win, count(*) AS wallets, sum(pnl) AS pnl, sum(usd) AS usd,
                   sum(pnl) FILTER (WHERE rk <= 1) / sum(pnl) AS top1_pnl_share,
                   sum(pnl) FILTER (WHERE rk <= 10) / sum(pnl) AS top10_pnl_share,
                   sum(pnl) FILTER (WHERE rk <= 100) / sum(pnl) AS top100_pnl_share,
                   sum(n) FILTER (WHERE rk <= 10) / sum(n) AS top10_fill_share
            FROM r GROUP BY 1 ORDER BY 1
        """).df(), name)
    save(con.execute(f"""
        SELECT y.win, coalesce(w.archetype, 'new_v2') AS taker_archetype, coalesce(t.tier, 'unscored') AS taker_tier,
               {agg.replace('mid', 'y.mid').replace('eid', 'y.eid')}
        FROM yl y LEFT JOIN read_parquet('{WALLETS_PATH}') w ON w.wid = y.cwid
        LEFT JOIN read_parquet('{TIERS_PATH}') t ON t.wid = y.cwid AND NOT t.ud AND t.month = y.month
        GROUP BY ALL ORDER BY 1, pnl DESC
    """).df(), "young_by_taker_type")


    # STEP 4: the markets that carry it
    # =================================
    save(con.execute(f"""
        SELECT win, category, question, {agg.replace('count(DISTINCT mid) AS markets, ', '')}
        FROM yl GROUP BY ALL ORDER BY pnl DESC LIMIT 25
    """).df(), "young_top_markets")


    # STEP 5: related-wallet trading — a pair is "sibling"
    # when both wallets first filled within SIBLING_S of each
    # other, "reciprocal" when each was the other's maker in
    # the same window; "clean" fills are neither (nor self)
    # =======================================================
    con.execute(f"""
        CREATE TEMP TABLE pairs AS
        WITH p AS (SELECT DISTINCT win, wid, cwid FROM yl)
        SELECT p.win, p.wid, p.cwid,
               p.wid = p.cwid OR abs(a.first_epoch - b.first_epoch) < {SIBLING_S} AS sibling,
               r.wid IS NOT NULL AS reciprocal
        FROM p LEFT JOIN read_parquet('{WALLETS_PATH}') a ON a.wid = p.wid
        LEFT JOIN read_parquet('{WALLETS_PATH}') b ON b.wid = p.cwid
        LEFT JOIN p r ON r.win = p.win AND r.wid = p.cwid AND r.cwid = p.wid
    """)
    con.execute("""
        CREATE TEMP TABLE yc AS
        SELECT y.*, coalesce(pr.sibling, false) AS sibling, coalesce(pr.reciprocal, false) AS reciprocal
        FROM yl y LEFT JOIN pairs pr ON pr.win = y.win AND pr.wid = y.wid AND pr.cwid IS NOT DISTINCT FROM y.cwid
    """)
    save(con.execute(f"""
        SELECT win, CASE WHEN sibling THEN 'sibling or self' WHEN reciprocal THEN 'reciprocal' ELSE 'clean' END AS k,
               {agg}
        FROM yc GROUP BY ALL ORDER BY 1, 2
    """).df(), "young_by_relation")
    rows = []
    for rule, cat, qlo, qhi in (("R1", "sports", 0.05, 0.10), ("R2", None, 0.05, 0.10), ("R4", None, 0.0, 0.05)):
        where = f"q >= {qlo} AND q < {qhi}" + (f" AND category = '{cat}'" if cat else "")
        for subset, cond in (("all", "TRUE"), ("clean", "NOT sibling AND NOT reciprocal")):
            for win in ("V2d", "test"):
                g = con.execute(f"""
                    SELECT eid, sum(tok * (pay - q) - fee) AS pnl, sum(tok * q) AS usd FROM yc
                    WHERE win = '{win}' AND {where} AND {cond} GROUP BY 1
                """).df()
                pt, lo, hi = cluster_bootstrap(g.pnl, g.usd, g.eid)
                rows.append({"rule": rule, "subset": subset, "win": win, "events": len(g), "usd": g.usd.sum(),
                             "pnl": g.pnl.sum(), "rr_net": pt, "lo": lo, "hi": hi})
    save(pd.DataFrame(rows), "young_rules_clean")








if __name__ == "__main__":
    main()
