############################################################
#  [*] 06a_windows — walk-forward inputs: prior ingredients
#      as of each window start, and next-window outcomes
#
#  For every window k ≥ 1 of skill_common.WINDOWS (start T):
#
#    cache/wf/prior_<uni>_<k>.parquet — one row per wallet,
#        the SUFFICIENT STATISTICS of every candidate score,
#        computed ONLY from markets whose last trade (t_res)
#        is < T — no lookahead by construction. Unit-level
#        sums (units = (wallet, cluster)) feed the cluster-
#        robust variance of ROI and edge; decayed copies use
#        weights 0.5^((T − t_res)/h), h = 90 / 365 days.
#    cache/wf/pcat_rest_<k>.parquet — the same core sums per
#        (wallet, category), rest universe only (Q5)
#    cache/wf/next_<uni>_<k>.parquet — DECISION-TIME outcome:
#        one row per (wallet, cluster, category) of the fills
#        the wallet made INSIDE window k, on markets that
#        resolved (valued at the eventual resolution —
#        resolutions stop at the snapshot, ~2026-04-16, so
#        the 2026Q2 stub only holds markets resolved by then)
#    cache/wf/rnext_<uni>_<k>.parquet — RESOLUTION-WINDOW
#        outcome (robustness), one row per wallet: lifetime
#        PnL of the markets whose t_res falls inside window k
#    cache/wf/prior_<uni>_final.parquet — the prior as of the
#        cutover, scored by 09_export.py
#
#  Per-row edge numerators (all exact given win1):
#    e_usd = win1·l_usd − lp_usd = Σ long1·(win1 − p1)·usd
#    e_log = win1·gl − glp       (log-score gradient edge)
#    e_z   = win1·zl − zlp       (standardized edge)
#  and the net position's entry VWAP p_net, splitting
#  pnl = g_rt (round-trip gain) + carried (net position ×
#  (win1 − p_net)).
#
#  Heavy DuckDB work (one query at a time); ~2–5 min per
#  window. Resumable: existing files are skipped.
############################################################


import os
import sys
import time

from skill_common import study_connect, wm_sql, CACHE, CUTOVER_EPOCH, WINDOWS, WINDOW_END, WMM_DIR

WF_DIR = f"{CACHE}/wf"
DAY = 86400

# p_net: long1 VWAP when net long token1, short1 VWAP when
# net short, clipped to [0, 1]
P_NET_SQL = """least(greatest(CASE WHEN tok1 > 0
                     THEN CASE WHEN shl > 0 THEN pl / shl ELSE 0.5 END
                     ELSE CASE WHEN sh - shl > 0 THEN ps / (sh - shl) ELSE 0.5 END END, 0), 1)"""

# p̄: the long1-notional-weighted entry price of a (wallet,
# market) row, clipped to [0, 1] — the fair-price win
# probability behind the model variance of its edge
P_BAR_SQL = "least(greatest(CASE WHEN l_usd <> 0 THEN lp_usd / l_usd ELSE 0.5 END, 0), 1)"








############################################################
# build_prior
############################################################
#
# The per-wallet sufficient statistics as of T. Two
# aggregations joined on wid: unit-level moments (for the
# cluster-robust variances, the equal-weighted unit t-stat
# and the decayed EB sums) and market-level sums (wins,
# edges, maker/taker split, MM-ness, category volumes).
# Also the MODEL variances under fair prices, which do not
# depend on realized outcomes (a lucky streak of wins has
# ~0 empirical variance, never ~0 model variance):
#
#   VE = Σ_m l_usd² · p̄(1−p̄)        Var of the edge sum
#   VP = Σ_m tok1² · p_net(1−p_net)   Var of the PnL sum
#
# (decayed copies weight each market by w², matching the
# decayed ratio estimators). Sums are stored as FLOAT
# (disk budget; wf_lib.load_prior widens them back to
# float64 before any variance arithmetic).
#
# Used by:
#   - main (below), 09_export.py (the as-of-cutover table)
############################################################

def build_prior(con, uni, k, T):
    out = f"{WF_DIR}/prior_{uni}_{k}.parquet"
    con.execute(f"""
        COPY (
            WITH r0 AS (
                SELECT *, win1 * l_usd - lp_usd AS e_usd, win1 * gl - glp AS e_log, win1 * zl - zlp AS e_z,
                       {P_NET_SQL} AS p_net, {P_BAR_SQL} AS p_bar,
                       pow(0.5, ({T} - t_res) / {365 * DAY}) AS w365,
                       pow(0.5, ({T} - t_res) / {90 * DAY}) AS w90
                FROM {wm_sql(uni)}
                WHERE t_res < {T}
            ),
            r AS (
                SELECT *, cash + p_net * tok1 AS g_rt,
                       l_usd * l_usd * p_bar * (1 - p_bar) AS ve,
                       tok1 * tok1 * p_net * (1 - p_net) AS vp
                FROM r0
            ),
            u AS (
                SELECT wid, cid, sum(pnl) AS p, sum(usd) AS v, sum(e_usd) AS e,
                       sum(w365 * pnl) AS p365, sum(w365 * usd) AS v365, max(w365) AS n365,
                       sum(w90 * pnl) AS p90, sum(w90 * usd) AS v90, max(w90) AS n90
                FROM r GROUP BY 1, 2
            ),
            wu AS (
                SELECT wid, count(*) AS n_units,
                       sum(p) AS P, sum(v) AS U, sum(p * p) AS PP, sum(p * v) AS PU, sum(v * v) AS UU,
                       sum(e) AS E, sum(e * e) AS EE, sum(e * v) AS EU,
                       sum((v >= 1)::INT)::BIGINT AS n_r,
                       sum(CASE WHEN v >= 1 THEN p / v ELSE 0 END) AS R1,
                       sum(CASE WHEN v >= 1 THEN (p / v) * (p / v) ELSE 0 END) AS R2,
                       sum(n365) AS N365, sum(p365) AS P365, sum(v365) AS U365,
                       sum(p365 * p365) AS PP365, sum(p365 * v365) AS PU365, sum(v365 * v365) AS UU365,
                       sum(n90) AS N90, sum(p90) AS P90, sum(v90) AS U90,
                       sum(p90 * p90) AS PP90, sum(p90 * v90) AS PU90, sum(v90 * v90) AS UU90
                FROM u GROUP BY 1
            ),
            wm AS (
                SELECT wid, count(*) AS n_mkts, sum((pnl > 0)::INT)::BIGINT AS wins,
                       sum((abs(pnl) >= 0.01)::INT)::BIGINT AS n_decided,
                       sum(usd_buy) AS usd_buy, sum(sh) AS SH, sum(e_log) AS ELOG, sum(e_z) AS EZ,
                       sum(usd_mk) AS usd_mk, sum(pnl_mk) AS pnl_mk, sum(n)::BIGINT AS n_fills,
                       sum(abs(l_usd)) AS abs_l, sum(abs(tok1)) AS abs_tok1, sum(g_rt) AS g_rt,
                       min(t_first) AS t_first, max(t_last) AS t_last, sum(w365 * e_usd) AS E365,
                       sum(least(pnl, usd)) AS PC, sum(ve) AS VE, sum(vp) AS VP, sum(w365 * w365 * ve) AS VE365,
                       sum(w365 * w365 * vp) AS VP365, sum(w90 * w90 * vp) AS VP90,
                       {", ".join(f"sum(usd * (cat = {c})::INT) AS usd_c{c}" for c in range(8))}
                FROM r GROUP BY 1
            ),
            j AS (SELECT * FROM wu JOIN wm USING (wid))
            SELECT wid, n_units, n_r, n_mkts, wins, n_decided, n_fills, t_first, t_last,
                   COLUMNS(* EXCLUDE (wid, n_units, n_r, n_mkts, wins, n_decided, n_fills, t_first, t_last))::FLOAT
            FROM j
        ) TO '{out}.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.tmp", out)








############################################################
# build_prior_cat
############################################################
#
# Core sums per (wallet, category) as of T for the
# specialization question (Q5): unit moments for ROI / edge
# EB within the category, the model variance VE of the
# edge (as in build_prior), #markets, wins.
#
# Used by:
#   - main (below)
############################################################

def build_prior_cat(con, k, T):
    out = f"{WF_DIR}/pcat_rest_{k}.parquet"
    con.execute(f"""
        COPY (
            WITH u AS (
                SELECT wid, cat, cid, count(*) AS m, sum((pnl > 0)::INT)::BIGINT AS w,
                       sum(pnl) AS p, sum(usd) AS v, sum(win1 * l_usd - lp_usd) AS e,
                       sum(l_usd * l_usd * {P_BAR_SQL} * (1 - {P_BAR_SQL})) AS ve
                FROM {wm_sql("rest")}
                WHERE t_res < {T}
                GROUP BY 1, 2, 3
            )
            SELECT wid, cat, count(*) AS n_units, sum(m)::BIGINT AS n_mkts, sum(w)::BIGINT AS wins,
                   sum(p) AS P, sum(v) AS U, sum(p * p) AS PP, sum(p * v) AS PU, sum(v * v) AS UU,
                   sum(e) AS E, sum(e * e) AS EE, sum(e * v) AS EU, sum(ve) AS VE
            FROM u GROUP BY 1, 2
        ) TO '{out}.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.tmp", out)








############################################################
# build_next
############################################################
#
# Decision-time outcomes of window k: the wallet's fills
# with epoch in [T, T_next) — read from the monthly cache —
# on resolved, non-straddling markets of the universe,
# valued at resolution. Windows are whole calendar
# quarters, so selecting cache months by their YYYYMM code
# is exact. Per (wid, mid) first (p_net and the carried
# capital c_cost = |tok1| × entry price of the side held are
# per-market quantities), then folded to one row per (wid,
# cid, cat) — the grain every reader needs — to keep the
# cache small.
#
# Used by:
#   - main (below)
############################################################

def build_next(con, uni, k, T, T_next):
    out = f"{WF_DIR}/next_{uni}_{k}.parquet"
    m0 = int(time.strftime("%Y%m", time.gmtime(T)))
    m1 = int(time.strftime("%Y%m", time.gmtime(T_next - 1)))
    con.execute(f"""
        COPY (
            WITH r AS (
                SELECT w.wid, w.mid, k.cid, k.cat, k.win1,
                       sum(w.usd) AS usd, sum(w.usd_mk) AS usd_mk, sum(w.sh) AS sh,
                       sum(w.cash) AS cash, sum(w.tok1) AS tok1, sum(w.cash_mk) AS cash_mk, sum(w.tok1_mk) AS tok1_mk,
                       sum(w.l_usd) AS l_usd, sum(w.lp_usd) AS lp_usd,
                       sum(w.shl) AS shl, sum(w.pl) AS pl, sum(w.ps) AS ps
                FROM read_parquet('{WMM_DIR}/*.parquet') w
                JOIN mk k ON k.mid = w.mid
                WHERE w.month BETWEEN {m0} AND {m1} AND k.universe = '{uni}'
                GROUP BY 1, 2, 3, 4, 5
            ),
            m AS (
                SELECT wid, cid, cat, usd, usd_mk, win1, tok1,
                       cash + win1 * tok1 AS pnl, cash_mk + win1 * tok1_mk AS pnl_mk,
                       win1 * l_usd - lp_usd AS e_usd, {P_NET_SQL} AS p_net, cash
                FROM r
            )
            SELECT wid, cid, cat, count(*)::INTEGER AS n_mkts,
                   sum(usd) AS usd, sum(usd_mk)::FLOAT AS usd_mk, sum(pnl) AS pnl, sum(pnl_mk)::FLOAT AS pnl_mk,
                   sum(e_usd) AS e_usd, sum(cash + p_net * tok1)::FLOAT AS g_rt,
                   sum(abs(tok1) * CASE WHEN tok1 > 0 THEN p_net ELSE 1 - p_net END)::FLOAT AS c_cost
            FROM m GROUP BY 1, 2, 3
        ) TO '{out}.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.tmp", out)








############################################################
# build_rnext
############################################################
#
# Resolution-window outcomes of window k: lifetime rows of
# the markets whose last trade falls in [T, T_next), folded
# straight to ONE ROW PER WALLET (the robustness check only
# needs per-wallet ICs and top-decile sums, no bootstrap).
#
# Used by:
#   - main (below)
############################################################

def build_rnext(con, uni, k, T, T_next):
    out = f"{WF_DIR}/rnext_{uni}_{k}.parquet"
    con.execute(f"""
        COPY (
            SELECT wid, count(*)::INTEGER AS n_mkts, count(DISTINCT cid)::INTEGER AS n_units,
                   sum(usd) AS usd, sum(pnl) AS pnl, sum(win1 * l_usd - lp_usd) AS e_usd
            FROM {wm_sql(uni)}
            WHERE t_res >= {T} AND t_res < {T_next}
            GROUP BY 1
        ) TO '{out}.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.tmp", out)








############################################################
# add_pc
############################################################
#
# Adds PC = Σ_m min(pnl, usd) (the numerator of the
# research/signals production score, live as
# WalletStats.skill_score) to prior files built before
# build_prior computed it, joined on wid; files that
# already carry PC are left alone.
#
# Used by:
#   - main (below), phase "pc"
############################################################

def add_pc(con, uni, k, T):
    path = f"{WF_DIR}/prior_{uni}_{k}.parquet"
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()]
    if "PC" in cols:
        return
    con.execute(f"""
        COPY (
            SELECT p.*, coalesce(c.PC, 0)::FLOAT AS PC
            FROM read_parquet('{path}') p
            LEFT JOIN (SELECT wid, sum(least(pnl, usd)) AS PC FROM {wm_sql(uni)} WHERE t_res < {T} GROUP BY 1) c
            USING (wid)
        ) TO '{path}.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{path}.tmp", path)








############################################################
# main
############################################################
#
# Builds every missing file, window by window, both
# universes, in two phases so the big caches can be freed
# early (disk budget): "next" reads only the monthly cache
# (cache/wmm/ can be deleted once it is done), "prior"
# reads only the lifetime rows (wm_p* can be deleted once
# it and 04/05 are done) and also writes the as-of-cutover
# prior 09_export.py scores. `python3 06a_windows.py next`
# or `… prior` runs one phase; no argument runs both.
#
# Used by:
#   - manual runs (step 6a of the pipeline; ~1–2h, resumable)
############################################################

def main():
    os.makedirs(WF_DIR, exist_ok=True)
    phases = sys.argv[1:] or ["next", "prior"]
    con = study_connect()
    con.execute(f"""
        CREATE TEMP TABLE mk AS
        SELECT m.mid, m.universe, m.win1, c.cid,
               (list_position(['sports', 'politics', 'crypto_other', 'economics', 'weather', 'culture', 'other',
                               'crypto_updown'], m.category) - 1)::TINYINT AS cat
        FROM skill_markets m JOIN read_parquet('{CACHE}/clusters.parquet') c USING (cluster)
        WHERE m.resolved AND NOT m.straddle
    """)
    t = time.time()
    starts = [s for _, s in WINDOWS] + [WINDOW_END]
    jobs = []
    for k in range(1, len(WINDOWS)):
        T, T_next = starts[k], starts[k + 1]
        for uni in ("rest", "updown"):
            if "next" in phases:
                jobs.append((f"next_{uni}_{k}", lambda uni=uni, k=k, T=T, T_next=T_next: build_next(con, uni, k, T, T_next)))
            if "prior" in phases:
                jobs.append((f"prior_{uni}_{k}", lambda uni=uni, k=k, T=T: build_prior(con, uni, k, T)))
                jobs.append((f"rnext_{uni}_{k}", lambda uni=uni, k=k, T=T, T_next=T_next: build_rnext(con, uni, k, T, T_next)))
                if uni == "rest":
                    jobs.append((f"pcat_rest_{k}", lambda k=k, T=T: build_prior_cat(con, k, T)))
    if "prior" in phases:
        for uni in ("rest", "updown"):
            jobs.append((f"prior_{uni}_final", lambda uni=uni: build_prior(con, uni, "final", CUTOVER_EPOCH)))

    if "pc" in phases:
        for uni in ("rest", "updown"):
            for k in list(range(1, len(WINDOWS))) + ["final"]:
                T = CUTOVER_EPOCH if k == "final" else starts[k]
                if os.path.exists(f"{WF_DIR}/prior_{uni}_{k}.parquet"):
                    add_pc(con, uni, k, T)
                    print(f"PC added to prior_{uni}_{k} [{time.time() - t:.0f}s]", flush=True)

    for name, job in jobs:
        path = f"{WF_DIR}/{name}.parquet"
        if os.path.exists(path):
            continue
        s = time.time()
        job()
        n = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
        print(f"{name}: {n:,} rows [{time.time() - s:.0f}s, total {time.time() - t:.0f}s]", flush=True)








if __name__ == "__main__":
    main()
