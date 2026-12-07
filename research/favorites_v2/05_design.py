############################################################
#  [*] favorites_v2/05_design — the design scan (no test)
#
#  Every rule of 04_triggers.py (non-up/down) and
#  04b_updown.py (up/down) on the DESIGN period only:
#
#    V1a — V1 tape, triggers before 2025-07-01
#    V1b — V1 tape, 2025-07-01 → the 2026-04-28 switch
#    V2d — V2 chain tape, switch → DESIGN_END - 10 days
#
#  Censoring mirrors the test: V2d triggers stop 10 days
#  before DESIGN_END and need a chain resolution before it;
#  V1 triggers need a resolution before DESIGN_END (no
#  test-period outcome is ever used here). Markets still
#  unresolved at the edge are counted, not silently lost.
#
#  Costs: the V2 taker fee schedule measured on the design
#  months (03_fees.py) for every era — V1 mostly charged no
#  fee, so the zero-fee return r0 is reported next to it.
#  Fills: the 2-min VWAP floored at 5c below the signal
#  (primary, see fav_stats.FLOOR), the raw VWAP, the next
#  fill and the 5-min VWAP.
#
#  Per cell (group × bin × condition × half, plus the pooled
#  design): triggers, share with a fill, trades, clusters,
#  mean bought price, win rate, mean net return per $ with
#  its event-clustered CI (also clustered by category × day),
#  zero-fee and fill-variant returns (fav_stats.build_trades:
#  the floored primary, raw VWAP, optimistic bound, next
#  fill, 5-min VWAP), loss and 50/50 shares,
#  exact lock-up p50 / p90 (hours), return per day of locked
#  capital (Σ r / Σ lock-up days, clustered CI) and capacity
#  (USD/day of taker buys within +1c of the bin in the first
#  hour after the trigger, summed over the cell's trades).
#
#  The test candidates follow fixed criteria (`candidates`):
#  pooled CI > 0 under both clusterings, positive in V2d and
#  in every populated V1 half, robust to the fill variant.
#
#  Outputs: results/design_scan.csv, design_candidates.csv,
#  design_decomposition.csv (mid → last ask → real fill →
#  fee), design_nofill.csv, design_unresolved.csv,
#  design_losers.csv, and the same for up/down
#  (design_updown*.csv).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/favorites_v2/05_design.py
############################################################


import numpy as np
import pandas as pd

from fav_lib import CACHE, DESIGN_END, MARKETS_PATH, V1_HALF, open_con, save
from fav_stats import build_fee_model, build_trades, cell_means, cell_ratio, post_paths
from research_common import CUTOVER_EPOCH

TAPE_START = 1669000000  # 2022-11-21, the first V1 fill
V2D_END = DESIGN_END - 10 * 86400

# days of calendar time per half — the capacity denominator
DAYS = {"V1a": (V1_HALF - TAPE_START) / 86400, "V1b": (CUTOVER_EPOCH - V1_HALF) / 86400,
        "V2d": (V2D_END - CUTOVER_EPOCH) / 86400}
DAYS["design"] = sum(DAYS.values())

# selection thresholds (see candidates)
MIN_CLUSTERS, MIN_HALF = 100, 30

# the bought price behind each return column — the null-SE
# floor of fav_stats.cell_means (no floor for the stale /
# ask views, which are not tradable fills)
QCOL = {"r": "q", "r0": "q", "r_raw": "q_raw", "r_excl": "q_raw", "r_nxt": "q_v3", "r300": "q_v2",
        "r_f02": "q", "r_f10": "q", "r_mid": None, "r_ask": None}

DESIGN_WHERE = f"""
    (t.s < {CUTOVER_EPOCH} AND (m.res_epoch IS NULL OR m.res_epoch < {DESIGN_END}))
    OR (t.s >= {CUTOVER_EPOCH} AND t.s < {V2D_END} AND m.res_epoch < {DESIGN_END})
"""








############################################################
# pooled
############################################################
#
# Runs a cell statistic over the four key sets of the scan
# — (grp, bin, cond, half), (bin, cond, half) as grp 'all',
# and both again pooled over the design halves as half
# 'design' — and stacks the results.
#
# Used by:
#   - scan (below)
############################################################

def pooled(fn, keys, **kw):
    out = []
    for by in (keys, [k for k in keys if k != "grp"]):
        for drop_half in (False, True):
            b = [k for k in by if not (drop_half and k == "half")]
            d = fn(by=b, **kw)
            if "grp" not in b:
                d["grp"] = "all"
            if "half" not in b:
                d["half"] = "design"
            out.append(d)
    return pd.concat(out, ignore_index=True)








############################################################
# scan
############################################################
#
# The full cell table of `tr` for `keys` (grp, bin, cond,
# half): plain aggregates with GROUPING SETS, the clustered
# means of r / r0 / r_nxt / r300 (event clusters; r also by
# category × day), and the per-day ratio on the exact
# lock-up subset. Rows on settled markets (post_res) are
# excluded here and counted in `post_res_n`.
#
# Used by:
#   - main (below)
############################################################

def scan(con, keys, cap_col):
    filt = "q IS NOT NULL AND NOT post_res"


    # STEP 1: plain aggregates per cell
    # =================================
    sets = []
    for by in (keys, [k for k in keys if k != "grp"]):
        sets.append("(" + ", ".join(by) + ")")
        sets.append("(" + ", ".join(k for k in by if k != "half") + ")")
    plain = con.execute(f"""
        SELECT coalesce(grp, 'all') AS grp, bin, cond, coalesce(half, 'design') AS half,
               count(*) FILTER (WHERE NOT post_res) AS n_trig,
               count(*) FILTER (WHERE post_res) AS post_res_n,
               count(*) FILTER (WHERE {filt}) AS n_fill,
               avg(q) FILTER (WHERE {filt}) AS q_mean,
               avg(q_sig) FILTER (WHERE {filt}) AS q_sig_mean,
               avg(win) FILTER (WHERE {filt}) AS win_rate,
               avg((win = 0)::INT) FILTER (WHERE {filt}) AS loss_rate,
               avg((win = 0.5)::INT) FILTER (WHERE {filt}) AS half_rate,
               avg(fee_rate) FILTER (WHERE {filt}) AS fee_mean,
               count(lock_h) FILTER (WHERE {filt}) AS n_exact,
               quantile_cont(lock_h, 0.5) FILTER (WHERE {filt}) AS lock_p50_h,
               quantile_cont(lock_h, 0.9) FILTER (WHERE {filt}) AS lock_p90_h,
               quantile_cont(lock_px_h, 0.5) FILTER (WHERE {filt}) AS lock_px_p50_h,
               sum({cap_col}) FILTER (WHERE {filt}) AS cap_sum,
               median({cap_col}) FILTER (WHERE {filt}) AS cap_p50
        FROM tr
        GROUP BY GROUPING SETS ({", ".join(sets)})
    """).df()
    plain["cap_usd_day"] = plain.cap_sum / plain.half.map(DAYS)


    # STEP 2: clustered means — returns under each fill and cost
    # ==========================================================
    k = ["grp", "bin", "cond", "half"]
    stats = []
    for col, cl, tag in (("r", "cluster", "r"), ("r", "cluster_day", "r_day"), ("r0", "cluster", "r0"),
                         ("r_raw", "cluster", "r_raw"), ("r_excl", "cluster", "r_excl"),
                         ("r_nxt", "cluster", "r_nxt"), ("r300", "cluster", "r300"),
                         ("r_f02", "cluster", "r_f02"), ("r_f10", "cluster", "r_f10")):
        d = pooled(lambda by, **kw: cell_means(con, by, col, filt, cluster=cl, null_q=QCOL[col]), keys)
        d = d.rename(columns={"mean": tag, "se": f"{tag}_se", "lo": f"{tag}_lo", "hi": f"{tag}_hi",
                              "n": f"{tag}_n", "n_clusters": f"{tag}_clusters"})
        keep = k + [tag, f"{tag}_lo", f"{tag}_hi"] + ([f"{tag}_n", f"{tag}_clusters", f"{tag}_se"] if tag == "r" else [])
        stats.append(d[keep])


    # STEP 3: return per day of locked capital (exact lock-up only)
    # =============================================================
    d = pooled(lambda by, **kw: cell_ratio(con, by, "r", "greatest(lock_h, 1.0 / 60) / 24", f"{filt} AND lock_h IS NOT NULL"), keys)
    d = d.rename(columns={"ratio": "r_per_day", "lo": "r_per_day_lo", "hi": "r_per_day_hi", "n": "n_day"})
    stats.append(d[k + ["n_day", "r_per_day", "r_per_day_lo", "r_per_day_hi"]])
    out = plain
    for d in stats:
        out = out.merge(d, on=k, how="left")
    return out.sort_values(k).reset_index(drop=True)








############################################################
# nofill_check
############################################################
#
# Selection on fill availability: triggers with NO taker buy
# in the primary window are dropped from the returns. If
# those were systematically the losers (buyers vanish when
# the favorite is about to fail), the filled trades would
# look better than the rule really is — compare win rate
# minus signal price for filled vs unfilled triggers.
#
# Used by:
#   - main (below)
############################################################

def nofill_check(con):
    return con.execute("""
        SELECT grp, bin, cond, q IS NOT NULL AS filled, count(*) n, avg(q_sig) q_sig, avg(win) win_rate,
               avg(win - q_sig) gap
        FROM tr WHERE NOT post_res
        GROUP BY ALL ORDER BY ALL
    """).df()








############################################################
# unresolved
############################################################
#
# Triggers of the design period whose market had NO usable
# resolution by DESIGN_END (no payout yet, or a non-0/1/½
# payout) — the censoring the inclusion rule imposes, per
# group, bin and condition.
#
# Used by:
#   - main (below)
############################################################

def unresolved(con, trig_glob, ud):
    grp = "'updown_' || coalesce(m.ud_h, 'other')" if ud else "m.category"
    return con.execute(f"""
        SELECT {grp} AS grp, t.bin, t.cond,
               count(*) n_trig,
               count(*) FILTER (WHERE NOT ((m.win1 IS NOT NULL OR m.payout = '[1, 1]')
                                           AND (m.res_epoch IS NULL OR m.res_epoch < {DESIGN_END}))) AS n_unresolved
        FROM read_parquet('{trig_glob}') t JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE t.s < {V2D_END}
        GROUP BY ALL ORDER BY ALL
    """).df()








############################################################
# decomposition
############################################################
#
# Where the favorite-longshot premium goes, per cell of
# `keys` (pooled design and V2d): the zero-fee return of
# buying at the signal mid and at the last traded ask before
# the trigger — over ALL triggers — then, over the filled
# ones, the same two and the real (floored) fill without and
# with the fee. Event-clustered means.
#
# Used by:
#   - main (below)
############################################################

def decomposition(con, keys):
    out = None
    for col, w, tag in (("r_mid", "TRUE", "mid_all"), ("r_ask", "TRUE", "ask_all"), ("r_mid", "q IS NOT NULL", "mid_filled"),
                        ("r_ask", "q IS NOT NULL", "ask_filled"), ("r0", "q IS NOT NULL", "fill_nofee"),
                        ("r", "q IS NOT NULL", "fill_fee")):
        d = pooled(lambda by, **kw: cell_means(con, by, col, f"({w}) AND NOT post_res", null_q=QCOL[col]), keys)
        d = d[d.half.isin(["design", "V2d"])].rename(columns={"mean": tag, "lo": f"{tag}_lo", "hi": f"{tag}_hi", "n": f"n_{tag}"})
        d = d[["grp", "bin", "cond", "half", f"n_{tag}", tag, f"{tag}_lo", f"{tag}_hi"]]
        out = d if out is None else out.merge(d, on=["grp", "bin", "cond", "half"], how="outer")
    return out.sort_values(["grp", "cond", "bin", "half"])








############################################################
# candidates
############################################################
#
# The design-only selection, fixed before any V2 design
# number was looked at. A cell (group × bin × condition) is
# a test candidate when, on the PRIMARY return r (floored
# 2-min VWAP, V2 fee schedule):
#
#   1. pooled design: ≥ MIN_CLUSTERS event clusters, the
#      event-clustered CI lower bound > 0 AND the
#      category × day clustered lower bound > 0
#   2. V2d (the fee-charging regime the test runs in):
#      ≥ MIN_HALF clusters and r > 0
#   3. every V1 half with ≥ MIN_HALF clusters: r > 0
#   4. fill robustness: r_nxt > 0 and r300 > 0 pooled
#
# Returns every pooled cell with its criteria flags.
#
# Used by:
#   - main (below)
############################################################

def candidates(scan_df):
    k = ["grp", "bin", "cond"]
    pooled_rows = scan_df[scan_df.half == "design"].set_index(k)
    halves = scan_df[scan_df.half != "design"].pivot_table(index=k, columns="half", values=["r", "r_clusters"])
    out = pooled_rows[["n_fill", "r_clusters", "r", "r_lo", "r_hi", "r_day_lo", "r0", "r_raw", "r_excl", "r_nxt", "r300",
                       "win_rate", "q_mean", "lock_p50_h", "r_per_day", "cap_usd_day"]].copy()
    for h in ("V1a", "V1b", "V2d"):
        out[f"r_{h}"] = halves[("r", h)] if ("r", h) in halves else np.nan
        out[f"cl_{h}"] = halves[("r_clusters", h)] if ("r_clusters", h) in halves else 0
    out = out.fillna({f"cl_{h}": 0 for h in ("V1a", "V1b", "V2d")})
    out["c1"] = (out.r_clusters >= MIN_CLUSTERS) & (out.r_lo > 0) & (out.r_day_lo > 0)
    out["c2"] = (out.cl_V2d >= MIN_HALF) & (out.r_V2d > 0)
    out["c3"] = ((out.cl_V1a < MIN_HALF) | (out.r_V1a > 0)) & ((out.cl_V1b < MIN_HALF) | (out.r_V1b > 0))
    out["c4"] = (out.r_nxt > 0) & (out.r300 > 0)
    out["candidate"] = out.c1 & out.c2 & out.c3 & out.c4
    return out.reset_index().sort_values(["candidate", "r_lo"], ascending=[False, False])








############################################################
# losers
############################################################
#
# The tail of the near-certain bins (5-7): every filled
# design trade that did NOT win (win 0, or 0.5 on a 50/50
# payout), with its market, timing and the token's price
# path after the trigger (fav_stats.post_paths) — the
# material for "why did a ≥ 0.95 favorite lose?".
#
# Used by:
#   - main (below)
############################################################

def losers(con):
    lo = con.execute(f"""
        SELECT t.mkt, t.grp, t.bin, t.cond, t.half, t.token, t.s, t.q_sig, t.q, t.win, t.res_epoch, t.lock_h,
               t.sched_end, m.question, m.payout, m.neg_risk
        FROM tr t JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE t.bin >= 5 AND t.q IS NOT NULL AND NOT t.post_res AND t.win < 1
    """).df()
    if lo.empty:
        return lo
    first = lo.sort_values("s").drop_duplicates(["mkt", "token"])
    paths = post_paths(con, first, DESIGN_END)
    return lo.merge(paths, on=["mkt", "s", "token"], how="left")








############################################################
# main
############################################################
#
# Fee model → non-up/down trades → scan; then the same for
# the up/down universe.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    build_fee_model(con)


    # STEP 1: the non-up/down universe
    # ================================
    build_trades(con, f"{CACHE}/trig_design/*.parquet", DESIGN_WHERE)
    print(con.execute("SELECT half, count(*), count(q), count(lock_h), sum(post_res::INT) FROM tr GROUP BY 1 ORDER BY 1").df())
    main_scan = scan(con, ["grp", "bin", "cond", "half"], "cap_1h")
    save(main_scan, "design_scan", echo=False)
    save(candidates(main_scan), "design_candidates")
    save(decomposition(con, ["grp", "bin", "cond", "half"]), "design_decomposition", echo=False)
    save(nofill_check(con), "design_nofill", echo=False)
    save(unresolved(con, f"{CACHE}/trig_design/*.parquet", False), "design_unresolved", echo=False)
    save(losers(con), "design_losers", echo=False)


    # STEP 2: the up/down universe
    # ============================
    build_trades(con, f"{CACHE}/ud_design/*.parquet", DESIGN_WHERE, ud=True)
    ud_scan = scan(con, ["grp", "bin", "cond", "half"], "cap_5m")
    save(ud_scan, "design_updown", echo=False)
    save(candidates(ud_scan), "design_updown_candidates")
    save(decomposition(con, ["grp", "bin", "cond", "half"]), "design_updown_decomposition", echo=False)
    save(nofill_check(con), "design_updown_nofill", echo=False)
    save(unresolved(con, f"{CACHE}/ud_design/*.parquet", True), "design_updown_unresolved", echo=False)








if __name__ == "__main__":
    main()
