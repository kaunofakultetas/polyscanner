############################################################
#  [*] favorites_v2/04c_anatomy — the certainty discount,
#      described (NOT a rule)
#
#  Who buys the near-certain token, how long before the
#  on-chain resolution, at what price, and what did it earn?
#  Every taker buy of a token at q ≥ 0.90 in a market with
#  an exact chain resolution time is bucketed by the TIME
#  LEFT TO RESOLUTION — ex post information, so this table
#  describes the discount and its capacity; it is never a
#  rule input (the tradable versions are 04_triggers.py /
#  04b_updown.py, which only use knowable triggers).
#
#  Per (group, period, bought-price bin, time-to-resolution
#  bucket): taker USD spent, payoff, USD-weighted return per
#  $ (zero fee and with the design fee model), the share of
#  USD that lost (and that hit a 50/50 payout), USD-weighted
#  hours to resolution → return per day of locked capital,
#  and USD per calendar day (the flow there is to take). CIs
#  cluster by event (ratio estimator over per-market sums).
#
#  Periods: V1 (buys from 2026-04-02 — the first exact
#  chain resolution times — to the 04-28 switch, on the V1
#  tape) and V2d (the switch → DESIGN_END - 10 days,
#  resolved before DESIGN_END), as in 05_design.py. The test
#  months are added only by 06_test.py (FAV_TOUCH_TEST=1).
#
#  Outputs: cache/anatomy_<period>.parquet (per market and
#  cell) and results/anatomy_<period>.csv.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/04c_anatomy.py design
############################################################


import os
import sys
import time

import pandas as pd

from fav_lib import CACHE, DESIGN_END, MARKETS_PATH, N_BUCKETS, RES_EDGE, RES_TIME_FROM, TAPE_DIR, TEST_END, open_con, save
from fav_stats import build_fee_model, cell_ratio
from research_common import CUTOVER_EPOCH

V2D_END = DESIGN_END - 10 * 86400

# time-to-resolution bucket edges, hours (up/down: minutes
# matter, so its first edges are 1 and 5 minutes)
TTR_EDGES = [0, 1 / 60, 5 / 60, 1 / 6, 1, 3, 6, 24, 72, 1e9]
TTR_LABELS = ["<1m", "1-5m", "5-10m", "10m-1h", "1-3h", "3-6h", "6-24h", "1-3d", ">3d"]
TTR_ORDER = ["after_res"] + TTR_LABELS

# bought-price bins
Q_EDGES = [0.90, 0.95, 0.97, 0.99, 0.995, 1.0000001]
Q_LABELS = ["0.90-0.95", "0.95-0.97", "0.97-0.99", "0.990-0.995", "0.995-1"]








############################################################
# sql_bucket
############################################################
#
# CASE expression mapping `x` onto `edges` → `labels`.
#
# Used by:
#   - bucket_cells (below)
############################################################

def sql_bucket(x, edges, labels):
    parts = " ".join(f"WHEN {x} < {hi} THEN '{lab}'" for hi, lab in zip(edges[1:], labels))
    return f"CASE {parts} END"








############################################################
# bucket_cells
############################################################
#
# One tape bucket → per (market, cell) sums of every taker
# buy at q ≥ 0.90 (those at or after the market's chain
# resolution land in the 'after_res' bucket — the payout is
# then fixed and redeemable, so a winner bought below $1 is
# riskless and a loser bought at all is a pure loss):
# token1 buys are the ask side (q = va, USD pt_a), token2
# buys the bid side (q = 1 - vb, USD tok_b - pt_b). Kept:
# USD, tokens, payoff (win · tokens), USD · hours left, the
# 1c price bin (for the fee model).
#
# Used by:
#   - main (below)
############################################################

def bucket_cells(con, k, period):
    files = [f"{TAPE_DIR['v1']}/b={k:02d}.parquet"]
    if os.path.exists(f"{TAPE_DIR['v2']}/b={k:02d}.parquet"):
        files.append(f"{TAPE_DIR['v2']}/b={k:02d}.parquet")
    if period == "design":
        keep = f"""((t.epoch >= {RES_TIME_FROM} AND t.epoch < {CUTOVER_EPOCH} AND m.res_epoch >= {RES_TIME_FROM})
                    OR (t.epoch >= {CUTOVER_EPOCH} AND t.epoch < {V2D_END} AND m.res_epoch < {DESIGN_END}))"""
        per = f"CASE WHEN t.epoch < {CUTOVER_EPOCH} THEN 'V1' ELSE 'V2d' END"
    else:
        keep = f"t.epoch >= {DESIGN_END} AND t.epoch < {TEST_END} AND m.res_epoch <= {RES_EDGE}"
        per = "'T'"
    ttr = sql_bucket("h", TTR_EDGES, TTR_LABELS)
    qb = sql_bucket("q", Q_EDGES, Q_LABELS)
    return con.execute(f"""
        WITH x AS (
            SELECT t.mkt, t.epoch, m.res_epoch, m.category, m.ud_h,
                   CASE WHEN m.payout = '[1, 1]' THEN 0.5 ELSE m.win1 END AS win1,
                   {per} AS period, t.tok_a::DOUBLE AS tok_a, t.pt_a::DOUBLE AS pt_a,
                   t.tok_b::DOUBLE AS tok_b, t.pt_b::DOUBLE AS pt_b
            FROM read_parquet({files}) t JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
            WHERE m.res_epoch IS NOT NULL AND (m.win1 IS NOT NULL OR m.payout = '[1, 1]')
              AND {keep}
        ), s AS (
            SELECT mkt, period, category, ud_h, (res_epoch - epoch) / 3600.0 AS h, pt_a / tok_a AS q,
                   tok_a AS tok, pt_a AS usd, win1 AS win
            FROM x WHERE tok_a > 0 AND pt_a / tok_a >= 0.90
            UNION ALL
            SELECT mkt, period, category, ud_h, (res_epoch - epoch) / 3600.0, 1 - pt_b / tok_b,
                   tok_b, tok_b - pt_b, 1 - win1
            FROM x WHERE tok_b > 0 AND 1 - pt_b / tok_b >= 0.90
        )
        SELECT mkt, period,
               CASE WHEN category = 'crypto_updown' THEN 'updown_' || coalesce(ud_h, 'other') ELSE category END AS grp,
               {qb} AS qbin, least(floor(q * 100), 99)::INTEGER AS pbin,
               -- a buy at or after the chain resolution: the payout is already fixed on chain
               CASE WHEN h <= 0 THEN 'after_res' ELSE {ttr} END AS ttr,
               sum(usd) AS usd, sum(tok) AS tok, sum(win * tok) AS payoff, sum(usd * h) AS usd_h,
               sum(((win = 0)::INT) * usd) AS usd_lost, sum(((win = 0.5)::INT) * usd) AS usd_half, count(*) AS n_secs
        FROM s GROUP BY ALL
    """).df()








############################################################
# summarize
############################################################
#
# Per-market cell sums → the anatomy table: USD-weighted
# return per $ with and without the fee model (clustered
# ratio over markets), lost / 50-50 USD shares, mean hours
# to resolution, return per day of locked capital, USD per
# calendar day. Groups: each category, 'non_updown' pooled,
# each up/down window.
#
# Used by:
#   - main (below)
############################################################

def summarize(con, cells, days):
    con.register("cells_df", cells)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE an AS
        SELECT c.*, mk.cluster, c.usd * f.rate AS fee_usd
        FROM cells_df c JOIN read_parquet('{MARKETS_PATH}') mk USING (mkt)
        LEFT JOIN fee_model f ON f.grp = c.grp AND f.pbin = c.pbin
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE an2 AS
        SELECT grp, period, qbin, ttr, mkt, cluster, sum(usd) usd, sum(payoff) payoff, sum(fee_usd) fee_usd,
               sum(usd_h) usd_h, sum(usd_lost) usd_lost, sum(usd_half) usd_half
        FROM an GROUP BY ALL
        UNION ALL
        SELECT 'non_updown', period, qbin, ttr, mkt, cluster, sum(usd), sum(payoff), sum(fee_usd),
               sum(usd_h), sum(usd_lost), sum(usd_half)
        FROM an WHERE grp NOT LIKE 'updown_%' GROUP BY ALL
    """)
    by = ["grp", "period", "qbin", "ttr"]
    base = con.execute("""
        SELECT grp, period, qbin, ttr, count(*) n_markets, count(DISTINCT cluster) n_clusters, sum(usd) usd,
               sum(usd_lost) / sum(usd) lost_share, sum(usd_half) / sum(usd) half_share,
               sum(usd_h) / sum(usd) hours_mean
        FROM an2 GROUP BY ALL
    """).df()
    r0 = cell_ratio(con, by, "payoff - usd", "usd", table="an2").rename(
        columns={"ratio": "ret0", "lo": "ret0_lo", "hi": "ret0_hi"})
    rf = cell_ratio(con, by, "payoff - usd - fee_usd", "usd + fee_usd", table="an2").rename(
        columns={"ratio": "ret_fee", "lo": "ret_fee_lo", "hi": "ret_fee_hi"})
    rd = cell_ratio(con, by, "payoff - usd - fee_usd", "usd_h / 24", table="an2").rename(
        columns={"ratio": "ret_per_day", "lo": "ret_per_day_lo", "hi": "ret_per_day_hi"})
    out = base.merge(r0[by + ["ret0", "ret0_lo", "ret0_hi"]], on=by).merge(
        rf[by + ["ret_fee", "ret_fee_lo", "ret_fee_hi"]], on=by).merge(
        rd[by + ["ret_per_day", "ret_per_day_lo", "ret_per_day_hi"]], on=by)
    out["usd_per_day"] = out.usd / out.period.map(days)
    out["ttr_order"] = out.ttr.map({lab: i for i, lab in enumerate(TTR_ORDER)})
    return out.sort_values(["grp", "period", "qbin", "ttr_order"]).drop(columns="ttr_order")








############################################################
# main
############################################################
#
# All buckets for the period on the command line, then the
# summary. The test period needs FAV_TOUCH_TEST=1 and the
# test fee schedule (FAV_FEE_TAG=_test, 06_test.py).
#
# Used by:
#   - run by hand (docker run line in the header)
#   - 06_test.py (test period)
############################################################

def main():
    period = sys.argv[1]
    if period == "test" and os.environ.get("FAV_TOUCH_TEST") != "1":
        sys.exit("the test period runs only with FAV_TOUCH_TEST=1")
    con = open_con()
    build_fee_model(con, "_test" if period == "test" else "")
    t = time.time()
    path = f"{CACHE}/anatomy_{period}{os.environ.get('FAV_TRIG_TAG', '')}.parquet"
    if not os.path.exists(path):
        parts = []
        for k in range(N_BUCKETS):
            parts.append(bucket_cells(con, k, period))
            print(f"{period}: bucket {k:2d} ({time.time() - t:.0f}s)", flush=True)
        pd.concat(parts, ignore_index=True).to_parquet(path)
    cells = pd.read_parquet(path)
    if period == "design":
        days = {"V1": (CUTOVER_EPOCH - RES_TIME_FROM) / 86400, "V2d": (V2D_END - CUTOVER_EPOCH) / 86400}
    else:
        days = {"T": (TEST_END - DESIGN_END) / 86400}
    save(summarize(con, cells, days), f"anatomy_{period}", echo=False)








if __name__ == "__main__":
    main()
