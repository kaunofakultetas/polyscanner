############################################################
#  [*] uma_v2/07_design — the rule scan on the design period
#
#  Rule: after a ProposePrice for outcome Y (0 / 1 only), if
#  no DisputePrice came before the decision time t = T +
#  delay, place a LIMIT buy of Y at cap c (05_reaction.py:
#  it fills on the token's taker-buy seconds after t whose
#  VWAP ≤ c); hold to the chain resolution.
#
#    fill  q   — the 2-min limit-filled VWAP, floored at the
#                token's last trade before t − 5c (no credit
#                for stale-ask windfalls far below the
#                market's own last price)
#    cost  φ   — θ(category, month) · (1 − q) per $ notional
#                (03_fees_month.py), charged on top of the buy
#    r         = win / (q · (1 + φ)) − 1, win = 1 / 0 / 0.5
#                by the market's FINAL chain outcome (flips
#                after a later dispute and 50-50s included)
#
#  Variants: r0 (no fee), r_raw (no floor), r_nxt (the next
#  limit-filled second ≤ 10 min, floored), r300 (5-min VWAP).
#  Cells: delay (15 / 45 / 120 / 600 s) × cap (0.95 … 1.0)
#  × group (all, requester std / nr, each category) = 240.
#
#  Inclusion: design proposals (V2 switch → 2026-07-01) on
#  markets resolved by DESIGN_RES_EDGE (a ~10-day tail, as
#  the test), resolution after t. Halves for the stability
#  bar: D1 = before 2026-06-01, D2 = June.
#
#  Selection (fixed before the scan was looked at): a cell
#  is a test candidate when
#    1. pooled: ≥ 100 event clusters, the event-clustered CI
#       lower bound > 0 AND the category × day one (both
#       with the fair-price null-SE floor)
#    2. r > 0 in D1 and in D2, each with ≥ 30 clusters
#    3. r_nxt > 0 and r300 > 0
#
#  Outputs: results/design_rules.csv (every cell),
#  design_candidates.csv, design_losers.csv (filled design
#  trades that did not win: why — disputed later, flipped,
#  50-50).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/uma_v2/07_design.py
############################################################


import numpy as np
import pandas as pd

from uma_lib import CACHE, DESIGN_END, DESIGN_RES_EDGE, PROPS_PATH, THETA_PATH, open_con, save
from fav_stats import cell_means, cell_ratio

D2_START = 1780272000  # 2026-06-01 00:00 UTC
DESIGN_DAYS = (DESIGN_END - 1777377000) / 86400

MIN_CLUSTERS, MIN_HALF = 100, 30

# the bought price behind each return (the null-SE floor)
QCOL = {"r": "q", "r0": "q", "r_raw": "q120", "r_nxt": "q_v3", "r300": "q_v2"}








############################################################
# build_trades
############################################################
#
# entries_<period> × proposals × θ → temp table `tr`: one
# row per (proposal, delay, cap) with a fill or not, the
# payoff, the fee rate, every return variant, the lock-up
# (hours, t → resolution), the period half and the
# clusters. Rows where a dispute preceded t, or the market
# had resolved by t, are excluded.
#
# Used by:
#   - main (below)
#   - 08_test.py
############################################################

def build_trades(con, period, res_edge, half_sql):
    con.execute(f"CREATE OR REPLACE TEMP TABLE theta AS SELECT * FROM read_csv('{THETA_PATH}')")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE tr AS
        WITH e AS (
            SELECT e.*, pr.category, pr.req, pr.req_rank, pr.cluster, pr.cluster_day, pr.res_epoch, pr.n_dispute,
                   pr.question, pr.payout,
                   CASE WHEN pr.payout = '[1, 1]' THEN 0.5 WHEN e.token = 1 THEN pr.win1 ELSE 1 - pr.win1 END AS win,
                   {half_sql} AS half,
                   (pr.res_epoch - e.t) / 3600.0 AS lock_h,
                   coalesce(th.theta, 0.05) AS theta,
                   CASE WHEN e.q120 IS NOT NULL THEN greatest(e.q120, coalesce(e.ref, 0) - 0.05) END AS q,
                   CASE WHEN e.q300 IS NOT NULL THEN greatest(e.q300, coalesce(e.ref, 0) - 0.05) END AS q_v2,
                   CASE WHEN e.q_nxt IS NOT NULL THEN greatest(e.q_nxt, coalesce(e.ref, 0) - 0.05) END AS q_v3
            FROM read_parquet('{CACHE}/entries_{period}.parquet') e
            JOIN read_parquet('{PROPS_PATH}') pr USING (block, log_index)
            LEFT JOIN theta th ON th.category = pr.category AND th.month = strftime(to_timestamp(e.t), '%Y-%m')
            WHERE (pr.win1 IS NOT NULL OR pr.payout = '[1, 1]') AND pr.res_epoch <= {res_edge}
              AND e.dispute_ts > e.t AND pr.res_epoch > e.t
        )
        SELECT *,
               win / (q * (1 + theta * (1 - q))) - 1 AS r,
               win / q - 1 AS r0,
               win / (q120 * (1 + theta * (1 - q120))) - 1 AS r_raw,
               win / (q_v3 * (1 + theta * (1 - q_v3))) - 1 AS r_nxt,
               win / (q_v2 * (1 + theta * (1 - q_v2))) - 1 AS r300
        FROM e
    """)








############################################################
# scan
############################################################
#
# Every cell (delay × cap × group) of `tr`: triggers, fills,
# clusters, bought price, win / loss / 50-50 rates, fee,
# the primary return with event and day clustered CIs, the
# variants, lock-up p50 / p90 (hours), return per day of
# locked capital, capacity per calendar day; per half too.
#
# Used by:
#   - main (below)
#   - 08_test.py
############################################################

def scan(con, days):
    out = []
    groups = {"all": None, "req": "req", "category": "category"}
    for gname, gcol in groups.items():
        for split in (None, "half"):
            by = ["delay", "cap"] + ([gcol] if gcol else []) + ([split] if split else [])
            keys = ", ".join(by)
            filled = "q IS NOT NULL"
            plain = con.execute(f"""
                SELECT {keys}, count(*) AS n_trig, count(*) FILTER (WHERE {filled}) AS n_fill,
                       avg(q) FILTER (WHERE {filled}) AS q_mean, avg(win) FILTER (WHERE {filled}) AS win_rate,
                       avg((win = 0)::INT) FILTER (WHERE {filled}) AS loss_rate,
                       avg((win = 0.5)::INT) FILTER (WHERE {filled}) AS half_rate,
                       avg(theta * (1 - q)) FILTER (WHERE {filled}) AS fee_mean,
                       quantile_cont(lock_h, 0.5) FILTER (WHERE {filled}) AS lock_p50_h,
                       quantile_cont(lock_h, 0.9) FILTER (WHERE {filled}) AS lock_p90_h,
                       sum(cap_1h) FILTER (WHERE {filled}) / {days} AS cap_usd_day,
                       median(cap_1h) FILTER (WHERE {filled}) AS cap_p50
                FROM tr GROUP BY ALL
            """).df()
            for col, cl, tag in (("r", "cluster", "r"), ("r", "cluster_day", "r_day"), ("r0", "cluster", "r0"),
                                 ("r_raw", "cluster", "r_raw"), ("r_nxt", "cluster", "r_nxt"), ("r300", "cluster", "r300")):
                d = cell_means(con, by, col, f"{filled}", cluster=cl, null_q=QCOL[col])
                d = d.rename(columns={"mean": tag, "lo": f"{tag}_lo", "hi": f"{tag}_hi", "n_clusters": f"{tag}_clusters"})
                plain = plain.merge(d[by + [tag, f"{tag}_lo", f"{tag}_hi", f"{tag}_clusters"]], on=by, how="left")
            d = cell_ratio(con, by, "r", "greatest(lock_h, 1.0 / 60) / 24", filled)
            d = d.rename(columns={"ratio": "r_per_day", "lo": "r_per_day_lo", "hi": "r_per_day_hi"})
            plain = plain.merge(d[by + ["r_per_day", "r_per_day_lo", "r_per_day_hi"]], on=by, how="left")
            plain["group"] = plain[gcol] if gcol else "all"
            if not split:
                plain["half"] = "pooled"
            out.append(plain.drop(columns=[gcol] if gcol else []))
    return pd.concat(out, ignore_index=True)








############################################################
# candidates
############################################################
#
# The fixed selection (see the header) over the pooled
# cells, with the per-half returns alongside.
#
# Used by:
#   - main (below)
############################################################

def candidates(sc):
    k = ["delay", "cap", "group"]
    pooled = sc[sc.half == "pooled"].set_index(k)
    halves = sc[sc.half != "pooled"].pivot_table(index=k, columns="half", values=["r", "r_clusters"])
    out = pooled[["n_trig", "n_fill", "r_clusters", "q_mean", "win_rate", "r", "r_lo", "r_hi", "r_day_lo",
                  "r0", "r_raw", "r_nxt", "r300", "lock_p50_h", "r_per_day", "cap_usd_day"]].copy()
    for h in ("D1", "D2"):
        out[f"r_{h}"] = halves[("r", h)] if ("r", h) in halves else np.nan
        out[f"cl_{h}"] = halves[("r_clusters", h)] if ("r_clusters", h) in halves else 0
    out = out.fillna({"cl_D1": 0, "cl_D2": 0})
    out["c1"] = (out.r_clusters >= MIN_CLUSTERS) & (out.r_lo > 0) & (out.r_day_lo > 0)
    out["c2"] = (out.cl_D1 >= MIN_HALF) & (out.r_D1 > 0) & (out.cl_D2 >= MIN_HALF) & (out.r_D2 > 0)
    out["c3"] = (out.r_nxt > 0) & (out.r300 > 0)
    out["candidate"] = out.c1 & out.c2 & out.c3
    return out.reset_index().sort_values(["candidate", "r_lo"], ascending=[False, False])








############################################################
# losers
############################################################
#
# Filled trades that did not win (primary fill, every delay
# and cap — distinct proposals): why, from the proposal
# record — disputed later (after t), the proposed outcome
# flipped, or a 50-50.
#
# Used by:
#   - main (below)
#   - 08_test.py
############################################################

def losers(con):
    return con.execute("""
        SELECT block, log_index, any_value(category) AS category, any_value(req) AS req, any_value(question) AS question,
               any_value(payout) AS payout, any_value(win) AS win, min(q) AS q_min, max(q) AS q_max,
               any_value(n_dispute) > 0 AS disputed_later, any_value(lock_h) AS lock_h, count(*) AS n_cells
        FROM tr WHERE q IS NOT NULL AND win < 1
        GROUP BY 1, 2 ORDER BY q_max DESC
    """).df()








############################################################
# main
############################################################
#
# Trades → scan → candidates → losers.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    build_trades(con, "design", DESIGN_RES_EDGE, f"CASE WHEN e.t < {D2_START} THEN 'D1' ELSE 'D2' END")
    print(con.execute("SELECT delay, cap, count(*), count(q) FROM tr GROUP BY 1, 2 ORDER BY 1, 2").df())
    sc = scan(con, DESIGN_DAYS)
    save(sc, "design_rules", echo=False)
    save(candidates(sc), "design_candidates")
    save(losers(con), "design_losers", echo=False)








if __name__ == "__main__":
    main()
