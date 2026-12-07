############################################################
#  [*] favorites_v2/fav_stats — the per-trade table and the
#      clustered cell statistics, in SQL
#
#  The trigger tables run to tens of millions of rows, so
#  every scan statistic is computed inside DuckDB: a trade
#  table `tr` (one row per trigger, with its payoff, fee,
#  returns under each fill and the lock-up), then per cell
#  the clustered mean / ratio with CR1 standard errors
#  (the same estimators as fav_lib.cluster_means /
#  cluster_ratio, written as two-level GROUP BYs).
#
#  Payoff per $1 staked on token k bought at q with fee
#  rate φ (fee $ per $ notional, charged on top of a V2
#  BUY):  r = win / (q · (1 + φ)) - 1,  win = 1 / 0 / 0.5
#  (a [1, 1] payout pays half to both tokens — a real loss
#  for a favorite buyer, never dropped).
#
#  Used by:
#    - 05_design.py, 06_test.py
############################################################


import numpy as np
import pandas as pd

from fav_lib import MARKETS_PATH, RESULTS, TAPE_DIR, V1_HALF
from research_common import CUTOVER_EPOCH

# a fee cell needs this many taker fills to stand alone;
# thinner ones borrow the group's 5c bin, then the pooled
# non-up/down bin, then the group's overall BUY rate
FEE_MIN_N = 300

# Price improvement below the signal that a fill may claim.
# A token-weighted VWAP of the buys after s inherits stale
# asks swept far below fair (2.6-8.7% of V1 trades fill > 5c
# under the signal, and those carry the whole positive mean
# of the raw VWAP); a strategy executing at its own trigger
# cannot count on them, nor on drops that happen after it
# has bought. So every fill is floored at q_sig - FLOOR.
FLOOR = 0.05

# the next-fill variant must come within this many seconds
NEXT_MAX = {"main": 3600, "ud": 60}








############################################################
# build_fee_model
############################################################
#
# results/fee_schedule<tag>.csv (03_fees.py) → temp table
# `fee_model` (grp, pbin, rate): the taker BUY fee per $ of
# notional for every group and 1c bin of the bought token's
# price, smoothed as FEE_MIN_N says. `grp` is the category,
# 'updown_<h>' for up/down windows.
#
# Used by:
#   - 05_design.py, 06_test.py
############################################################

def build_fee_model(con, tag=""):
    sched = pd.read_csv(f"{RESULTS}/fee_schedule{tag}.csv")
    con.register("sched_df", sched[sched.direction == "BUY"])
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE fee_model AS
        WITH s AS (SELECT grp, pbin, n, usd, fee FROM sched_df),
        g AS (SELECT DISTINCT grp FROM s WHERE grp <> 'all_non_updown'),
        grid AS (SELECT g.grp, b.pbin FROM g CROSS JOIN range(100) b(pbin)),
        b5 AS (SELECT grp, pbin // 5 AS p5, sum(n) n, sum(fee) / sum(usd) rate FROM s GROUP BY 1, 2),
        tot AS (SELECT grp, sum(fee) / sum(usd) rate FROM s GROUP BY 1)
        SELECT grid.grp, grid.pbin,
               coalesce(CASE WHEN c.n >= {FEE_MIN_N} THEN c.fee / c.usd END,
                        CASE WHEN f5.n >= {FEE_MIN_N} THEN f5.rate END,
                        CASE WHEN a.n >= {FEE_MIN_N} THEN a.fee / a.usd END,
                        tot.rate) AS rate
        FROM grid
        LEFT JOIN s c ON c.grp = grid.grp AND c.pbin = grid.pbin
        LEFT JOIN b5 f5 ON f5.grp = grid.grp AND f5.p5 = grid.pbin // 5
        LEFT JOIN s a ON a.grp = 'all_non_updown' AND a.pbin = grid.pbin
        LEFT JOIN tot ON tot.grp = grid.grp
    """)








############################################################
# build_trades
############################################################
#
# Trigger files → temp table `tr`: one row per trigger of a
# resolved market, with
#
#   grp, cluster, cluster_day, half (V1a / V1b / V2d / T),
#   win, lock_h (exact chain lock-up, hours; NULL before
#   2026-04-02), lock_px_h (proxy: last fill of the market
#   on either tape − s, for the per-$ day count where the
#   exact time is missing), post_res (trigger after the
#   chain resolution — trading on a settled market),
#   q      — the primary fill: the 2-min VWAP (up/down:
#            15 s) floored at q_sig - FLOOR
#   r      — net return at q with the fee model (PRIMARY)
#   r0     — the same without fee
#   r_raw  — the raw, unfloored VWAP (the windfall check)
#   r_excl — raw VWAP, trades with a fill below the floor
#            dropped: the optimistic bound
#   r_nxt  — the next fill (within NEXT_MAX), floored
#   r300   — the 5-min VWAP (up/down: 60 s), floored
#   (NULL when that fill does not exist)
#   r_mid  — at the signal mid itself (the stale-price view)
#   r_ask  — at the last traded ask before s (zero fee both)
#   r_f02 / r_f10 — the primary with a 2c / 10c floor
#
# `where` is the period's inclusion rule (censoring at the
# period's resolution edge); `ud` switches to the up/down
# trigger layout (q15 primary, q60 / q_nxt variants).
#
# Used by:
#   - 05_design.py, 06_test.py
############################################################

def build_trades(con, trig_glob, where, ud=False, test_from=None):
    q1, q2 = ("q15", "q60") if ud else ("q120", "q300")
    nxt_max = NEXT_MAX["ud" if ud else "main"]
    grp = "'updown_' || coalesce(m.ud_h, 'other')" if ud else "m.category"
    half = (f"CASE WHEN t.s >= {test_from} THEN 'T' " if test_from else "CASE ") + \
        f"WHEN t.s < {V1_HALF} THEN 'V1a' WHEN t.s < {CUTOVER_EPOCH} THEN 'V1b' ELSE 'V2d' END"
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE tr AS
        WITH st AS (
            SELECT mkt, max(t_last) AS t_last FROM read_parquet(['{TAPE_DIR['v1']}/stats.parquet',
                                                                 '{TAPE_DIR['v2']}/stats.parquet'], union_by_name = true)
            GROUP BY 1
        ), t AS (
            SELECT t.*, {grp} AS grp, m.cluster, m.cluster_day, m.res_epoch, m.category, m.neg_risk, m.sched_src,
                   CASE WHEN m.payout = '[1, 1]' THEN 0.5 WHEN t.token = 1 THEN m.win1 ELSE 1 - m.win1 END AS win,
                   {half} AS half,
                   (m.res_epoch - t.s) / 3600.0 AS lock_h,
                   (st.t_last - t.s) / 3600.0 AS lock_px_h,
                   coalesce(t.s >= m.res_epoch, false) AS post_res
            FROM read_parquet('{trig_glob}') t
            JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
            LEFT JOIN st USING (mkt)
            WHERE (m.win1 IS NOT NULL OR m.payout = '[1, 1]') AND ({where})
        ), f AS (
            SELECT t.*,
                   -- greatest() skips NULLs: an unfilled trigger must stay unfilled
                   CASE WHEN t.{q1} IS NOT NULL THEN greatest(t.{q1}, t.q_sig - {FLOOR}) END AS q,
                   CASE WHEN t.{q2} IS NOT NULL THEN greatest(t.{q2}, t.q_sig - {FLOOR}) END AS q_v2,
                   CASE WHEN t.nxt_lag <= {nxt_max} AND t.q_nxt IS NOT NULL
                        THEN greatest(t.q_nxt, t.q_sig - {FLOOR}) END AS q_v3
            FROM t
        )
        SELECT f.*, f1.rate AS fee_rate, f.{q1} AS q_raw,
               -- the edge decomposition: at the signal mid, at the last traded ask before s
               f.win / f.q_sig - 1 AS r_mid,
               f.win / CASE WHEN f.token = 1 THEN f.lva ELSE 1 - f.lvb END - 1 AS r_ask,
               f.win / (f.q * (1 + f1.rate)) - 1 AS r,
               f.win / f.q - 1 AS r0,
               f.win / (f.{q1} * (1 + f0.rate)) - 1 AS r_raw,
               CASE WHEN f.{q1} >= f.q_sig - {FLOOR} THEN f.win / (f.{q1} * (1 + f0.rate)) - 1 END AS r_excl,
               f.win / (f.q_v3 * (1 + f3.rate)) - 1 AS r_nxt,
               f.win / (f.q_v2 * (1 + f2.rate)) - 1 AS r300,
               -- floor sensitivity: 2c and 10c of claimable price improvement (fee at q's bin)
               CASE WHEN f.{q1} IS NOT NULL THEN f.win / (greatest(f.{q1}, f.q_sig - 0.02) * (1 + f1.rate)) - 1 END AS r_f02,
               CASE WHEN f.{q1} IS NOT NULL THEN f.win / (greatest(f.{q1}, f.q_sig - 0.10) * (1 + f1.rate)) - 1 END AS r_f10
        FROM f
        LEFT JOIN fee_model f1 ON f1.grp = f.grp AND f1.pbin = least(floor(f.q * 100), 99)::INT
        LEFT JOIN fee_model f0 ON f0.grp = f.grp AND f0.pbin = least(floor(f.{q1} * 100), 99)::INT
        LEFT JOIN fee_model f2 ON f2.grp = f.grp AND f2.pbin = least(floor(f.q_v2 * 100), 99)::INT
        LEFT JOIN fee_model f3 ON f3.grp = f.grp AND f3.pbin = least(floor(f.q_v3 * 100), 99)::INT
    """)








############################################################
# cell_means
############################################################
#
# Clustered mean of the SQL expression `y` per cell (`by`
# columns) over the rows of `tr` passing `where`:
#
#   mean = Σ y / n,  se = sqrt(G/(G-1) · Σ_g (Σ_g y - n_g · mean)²) / n
#
# With `null_q` (the SQL bought price) the SE gets a floor —
# the SE the mean would have if every trade won with
# probability equal to its price (fair, independent):
#
#   se_null = sqrt(Σ (1 - q) / q) / n,   CI on max(se, se_null)
#
# Near certainty a bucket can show no loss at all (734 trades
# at 0.997, ~2 losses expected), and then the clustered SE
# is ~0 and the CI absurdly tight — the calibration study's
# null-SE floor for the same failure. Returns by…, n,
# n_clusters, mean, se (the one the CI uses), se_cl, se_null,
# lo, hi.
#
# Used by:
#   - 05_design.py, 06_test.py
############################################################

def cell_means(con, by, y, where="TRUE", cluster="cluster", table="tr", null_q=None):
    keys = ", ".join(["0 AS _k"] + list(by))
    on = ", ".join(["_k"] + list(by))
    nq = f"(1 - ({null_q})) / ({null_q})" if null_q else "0"
    d = con.execute(f"""
        WITH x AS (SELECT {keys}, {cluster} AS cl, ({y})::DOUBLE AS y, ({nq})::DOUBLE AS v0
                   FROM {table} WHERE ({where}) AND ({y}) IS NOT NULL),
        g AS (SELECT {on}, cl, count(*) AS ng, sum(y) AS sy, sum(v0) AS sv0 FROM x GROUP BY ALL),
        c AS (SELECT {on}, sum(ng) AS n, count(*) AS n_clusters, sum(sy) / sum(ng) AS mean, sum(sv0) AS sv0
              FROM g GROUP BY ALL),
        r AS (SELECT {on}, sum((g.sy - g.ng * c.mean) ^ 2) AS rss FROM g JOIN c USING ({on}) GROUP BY ALL)
        SELECT c.* EXCLUDE (_k, sv0),
               CASE WHEN c.n_clusters > 1 THEN sqrt(r.rss * c.n_clusters / (c.n_clusters - 1)) / c.n END AS se_cl,
               sqrt(c.sv0) / c.n AS se_null
        FROM c JOIN r USING ({on})
        ORDER BY ALL
    """).df()
    d["se"] = np.fmax(d.se_cl, d.se_null) if null_q else d.se_cl
    d["lo"] = d["mean"] - 1.96 * d.se
    d["hi"] = d["mean"] + 1.96 * d.se
    return d








############################################################
# cell_ratio
############################################################
#
# Clustered ratio Σ y / Σ x per cell (return per day of
# locked capital: Σ r / Σ lock-up days), delta-method CR1
# standard error on the residuals y - R·x summed per
# cluster. Returns by…, n, n_clusters, ratio, se, lo, hi.
#
# Used by:
#   - 05_design.py, 06_test.py
############################################################

def cell_ratio(con, by, y, x, where="TRUE", cluster="cluster", table="tr"):
    keys = ", ".join(["0 AS _k"] + list(by))
    on = ", ".join(["_k"] + list(by))
    return con.execute(f"""
        WITH d AS (SELECT {keys}, {cluster} AS cl, ({y})::DOUBLE AS y, ({x})::DOUBLE AS x FROM {table}
                   WHERE ({where}) AND ({y}) IS NOT NULL AND ({x}) IS NOT NULL),
        g AS (SELECT {on}, cl, count(*) AS ng, sum(y) AS sy, sum(x) AS sx FROM d GROUP BY ALL),
        c AS (SELECT {on}, sum(ng) AS n, count(*) AS n_clusters, sum(sx) AS sx_all, sum(sy) / sum(sx) AS ratio
              FROM g GROUP BY ALL),
        r AS (SELECT {on}, sum((g.sy - c.ratio * g.sx) ^ 2) AS rss FROM g JOIN c USING ({on}) GROUP BY ALL)
        SELECT c.* EXCLUDE (_k, sx_all),
               CASE WHEN c.n_clusters > 1 THEN sqrt(r.rss * c.n_clusters / (c.n_clusters - 1)) / c.sx_all END AS se
        FROM c JOIN r USING ({on})
        ORDER BY ALL
    """).df().assign(lo=lambda d: d.ratio - 1.96 * d.se, hi=lambda d: d.ratio + 1.96 * d.se)








############################################################
# post_paths
############################################################
#
# For a (small) set of trades — DataFrame with mkt, s,
# token, res_epoch — the bought token's traded-price path
# AFTER the trigger, from both tapes: min / max traded
# price, the last traded price and its time before the
# chain resolution (or before `cap` when the resolution
# time is unknown), and fills counted. A loser whose last
# price before resolution was already low is a reversal the
# market saw coming; one still priced high at the end is a
# resolution surprise (an upset at the whistle, a dispute
# or a mis-resolution).
#
# Used by:
#   - 05_design.py, 06_test.py (loser tables)
############################################################

def post_paths(con, trades, cap):
    con.register("pp_df", trades[["mkt", "s", "token", "res_epoch"]].drop_duplicates())
    return con.execute(f"""
        WITH x AS (
            SELECT p.mkt, p.s, p.token, t.epoch,
                   CASE WHEN p.token = 1 THEN CASE WHEN t.tok_a > 0 THEN t.pt_a / t.tok_a END
                        ELSE CASE WHEN t.tok_b > 0 THEN 1 - t.pt_b / t.tok_b END END AS q_buy,
                   CASE WHEN p.token = 1 THEN CASE WHEN t.tok_b > 0 THEN t.pt_b / t.tok_b END
                        ELSE CASE WHEN t.tok_a > 0 THEN 1 - t.pt_a / t.tok_a END END AS q_sell
            FROM pp_df p
            JOIN read_parquet(['{TAPE_DIR['v1']}/b=*.parquet', '{TAPE_DIR['v2']}/b=*.parquet']) t
              ON t.mkt = p.mkt AND t.epoch > p.s AND t.epoch < coalesce(p.res_epoch, {cap})
        )
        SELECT mkt, s, token, count(*) AS n_secs_after,
               min(least(q_buy, q_sell)) AS min_after, max(greatest(q_buy, q_sell)) AS max_after,
               arg_max(coalesce((q_buy + q_sell) / 2, q_buy, q_sell), epoch) AS last_after, max(epoch) AS last_epoch
        FROM x GROUP BY ALL
    """).df()
