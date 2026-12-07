############################################################
#  [*] 08_q2 — Q2: who earns the maker side (design)
#
#  From the engine's per-(maker wallet, event, period, band)
#  tables. Periods: P1 = 2025-07 → 12 and P2 = 2026-01 → the
#  switch (V1, fee-free makers), P3 = V2 design (switch →
#  07-01, makers pay ~0). Universes: non-updown ("main") and
#  the up/down sample, never pooled.
#
#    q2_concentration   makers, maker $, net PnL, the top
#                       10 / 100 / 1000 makers' share of $
#                       and of PnL, Gini, share profitable
#    q2_top_vs_rest     makers ranked EX ANTE by the previous
#                       period's maker $ (top 10 / 100 / 1000
#                       / the rest / new) → this period's per-$
#                       economics, event-clustered CIs; also
#                       the period's own top 100 (ex post)
#    q2_by_archetype    maker economics by the maker's V1
#                       archetype as of the switch
#    q2_persistence     makers with ≥ MIN_USD resolved maker
#                       $ in ≥ MIN_EVENTS events of period A,
#                       ranked by A's net resolution return
#                       (and by A's +1h markout) into
#                       quintiles → period B's return per
#                       quintile; Spearman of A vs B across
#                       wallets eligible in both
#
#    python3 /research/makers_v2/08_q2.py
############################################################


import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from makers_common import study_connect, log, save, out_glob, WALLETS_PATH
from report_lib import cell_moments, moment_stats

# eligibility of a maker for the persistence ranking
MIN_USD = 10_000
MIN_EVENTS = 20

# the per-$ economics reported per group (report_lib.RATIOS)
ECON = ["rr_net", "rs_h1", "es", "lrs_h1"]

SUMS = ("sum(usd) AS usd, sum(usd_raw) AS usd_raw, sum(r_usd) AS r_usd, sum(r_rs) AS r_rs, "
        "sum(r_fee) AS r_fee, sum(h1_usd) AS h1_usd, sum(h1_rs) AS h1_rs, sum(e_usd) AS e_usd, "
        "sum(e_es) AS e_es, sum(h1_lusd) AS h1_lusd, sum(h1_lrs) AS h1_lrs, sum(n) AS n")








############################################################
# register
############################################################
#
# Temp table `wp`: the wallet tables of `windows` (keyed by
# wallet, event, category, Q2 period, band) with the period
# label and the universe of every row.
#
# Used by:
#   - main (below), 10_test.py
############################################################

def register(con, windows):
    files = ", ".join(f"'{out_glob(era, window, 'wallet')}'" for era, window in windows)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wp AS
        SELECT wid, eid, cat, band, 'P' || period AS period, CASE WHEN cat LIKE 'ud_%' THEN 'updown' ELSE 'main' END AS uni,
               n, usd, usd_raw, fee, r_usd, r_rs, r_fee, h1_usd, h1_rs, e_usd, e_es, h1_lusd, h1_lrs
        FROM read_parquet([{files}])
    """)








############################################################
# group_stats
############################################################
#
# Per group of a wallet-table relation `src` (columns: the
# group keys, eid and the wallet metrics): $, events, net
# PnL, and every ECON ratio with its event-clustered
# linearized 95% CI — computed in DuckDB (report_lib's
# cluster moments; no event-level rows reach pandas).
#
# Used by:
#   - top_vs_rest, by_archetype, persistence (below)
############################################################

def group_stats(con, src, keys):
    m = cell_moments(con, src, keys, ECON, base=["n", "usd", "usd_raw", "pnl", "r_usd"], null=False, risk=())
    return moment_stats(m, ECON, risk=())








############################################################
# wallet_src
############################################################
#
# The wallet-table relation of one period × universe with
# a group column from `grp_sql` (joined tables in `joins`).
#
# Used by:
#   - top_vs_rest, persistence (below)
############################################################

def wallet_src(period, uni, grp_sql, joins=""):
    return f"""(SELECT {grp_sql} AS grp, p.wid, p.eid, p.n, p.usd, p.usd_raw, p.r_rs - p.r_fee AS pnl, p.r_usd, p.r_rs,
                       p.r_fee, p.h1_usd, p.h1_rs, p.e_usd, p.e_es, p.h1_lusd, p.h1_lrs
                FROM wp p {joins} WHERE p.period = '{period}' AND p.uni = '{uni}')"""








############################################################
# concentration
############################################################
#
# Per period × universe from the per-wallet totals: makers,
# $, net PnL, top-k shares of $ and of PnL, the PnL of the
# top-100 makers by $ vs everyone else, Gini of maker $, the
# share of eligible makers in profit.
#
# Used by:
#   - main (below)
############################################################

def concentration(wt):
    rows = []
    for (period, uni), g in wt.groupby(["period", "uni"]):
        g = g.sort_values("usd", ascending=False)
        pnl = g.r_rs - g.r_fee
        x = np.sort(g.usd.to_numpy())
        gini = 1 - 2 * np.sum(np.cumsum(x) / x.sum()) / len(x) + 1 / len(x)
        elig = g[g.r_usd >= MIN_USD]
        row = {"period": period, "uni": uni, "makers": len(g), "usd": g.usd.sum(), "pnl_net": pnl.sum(),
               "rr_net": pnl.sum() / g.r_usd.sum(), "gini_usd": gini,
               "eligible": len(elig), "eligible_profitable": ((elig.r_rs - elig.r_fee) > 0).mean()}
        for k in (10, 100, 1000):
            top = g.head(k)
            row[f"top{k}_usd_share"] = top.usd.sum() / g.usd.sum()
            row[f"top{k}_pnl"] = (top.r_rs - top.r_fee).sum()
            row[f"top{k}_rr_net"] = (top.r_rs - top.r_fee).sum() / top.r_usd.sum()
        rest = g.iloc[100:]
        row["rest_rr_net"] = (rest.r_rs - rest.r_fee).sum() / rest.r_usd.sum()
        by_pnl = pnl.sort_values(ascending=False)
        row["top100_by_pnl_share_of_profit"] = by_pnl.head(100).clip(lower=0).sum() / by_pnl.clip(lower=0).sum()
        rows.append(row)
    return pd.DataFrame(rows)








############################################################
# top_vs_rest
############################################################
#
# Makers ranked by maker $ in period A (ex ante) → their
# economics in period B, by rank group; plus period B's own
# top 100 by $ (ex post) for comparison.
#
# Used by:
#   - main (below), 10_test.py
############################################################

def top_vs_rest(con, wt, pairs):
    out = []
    for a, b in pairs:
        for uni in ("main", "updown"):
            con.execute(f"""
                CREATE OR REPLACE TEMP TABLE rk AS
                SELECT wid, row_number() OVER (ORDER BY usd DESC, wid) AS r
                FROM (SELECT wid, sum(usd) AS usd FROM wp WHERE period = '{a}' AND uni = '{uni}' GROUP BY wid)
            """)
            grp = ("CASE WHEN rk.r <= 10 THEN 'top10' WHEN rk.r <= 100 THEN 'top11-100' WHEN rk.r <= 1000 "
                   "THEN 'top101-1000' WHEN rk.r IS NOT NULL THEN 'rest' ELSE 'new_in_B' END")
            src = wallet_src(b, uni, grp, "LEFT JOIN rk USING (wid)")
            res = group_stats(con, src, ["grp"])
            res = res.merge(con.execute(f"SELECT grp, count(DISTINCT wid) AS wallets FROM {src} GROUP BY 1").df(),
                            on="grp")
            res["A"], res["B"], res["uni"], res["rank_basis"] = a, b, uni, "ex ante (A's $)"
            out.append(res)
            con.execute(f"""
                CREATE OR REPLACE TEMP TABLE rk AS
                SELECT wid, row_number() OVER (ORDER BY usd DESC, wid) AS r
                FROM (SELECT wid, sum(usd) AS usd FROM wp WHERE period = '{b}' AND uni = '{uni}' GROUP BY wid)
            """)
            src = wallet_src(b, uni, "CASE WHEN rk.r <= 100 THEN 'B_top100' ELSE 'B_rest' END",
                             "LEFT JOIN rk USING (wid)")
            res = group_stats(con, src, ["grp"])
            res["A"], res["B"], res["uni"], res["rank_basis"] = a, b, uni, "ex post (B's $)"
            out.append(res)
    return pd.concat(out, ignore_index=True)








############################################################
# by_archetype
############################################################
#
# Maker economics per period × universe by the maker's V1
# archetype as of the switch (new_v2 = first seen after).
#
# Used by:
#   - main (below)
############################################################

def by_archetype(con):
    src = f"""(SELECT p.period, p.uni, coalesce(w.archetype, 'new_v2') AS archetype, p.wid, p.eid, p.n, p.usd,
                       p.usd_raw, p.r_rs - p.r_fee AS pnl, p.r_usd, p.r_rs, p.r_fee, p.h1_usd, p.h1_rs, p.e_usd,
                       p.e_es, p.h1_lusd, p.h1_lrs
                FROM wp p LEFT JOIN read_parquet('{WALLETS_PATH}') w USING (wid))"""
    res = group_stats(con, src, ["period", "uni", "archetype"])
    wallets = con.execute(f"SELECT period, uni, archetype, count(DISTINCT wid) AS wallets FROM {src} GROUP BY ALL").df()
    return res.merge(wallets, on=["period", "uni", "archetype"])








############################################################
# persistence
############################################################
#
# Eligible makers of period A in quintiles of A's net
# resolution return per $ (basis "rr") or of A's +1h
# markout per $ (basis "h1") → period B's economics per
# quintile (event-clustered), and the Spearman correlation
# of the A and B per-wallet values among wallets eligible
# in both (wallet-bootstrap CI).
#
# Used by:
#   - main (below), 10_test.py
############################################################

def persistence(con, wt, pairs, seed=11):
    out, corr = [], []
    wt = wt.assign(rr_net=(wt.r_rs - wt.r_fee) / wt.r_usd.where(wt.r_usd > 0),
                   h1=wt.h1_rs / wt.h1_usd.where(wt.h1_usd > 0))
    for a, b in pairs:
        for uni in ("main", "updown"):
            ga = wt[(wt.period == a) & (wt.uni == uni) & (wt.r_usd >= MIN_USD) & (wt.events >= MIN_EVENTS)]
            gb = wt[(wt.period == b) & (wt.uni == uni)].set_index("wid")
            for basis, col in (("rr", "rr_net"), ("h1", "h1")):
                g = ga[ga[col].notna()]
                if len(g) < 50:
                    continue
                q = pd.qcut(g[col].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
                quint = pd.DataFrame({"wid": g.wid.to_numpy(), "quintile": q.to_numpy()})
                con.register("quint", quint)
                src = wallet_src(b, uni, "qn.quintile", "JOIN quint qn USING (wid)")
                res = group_stats(con, src, ["grp"]).rename(columns={"grp": "quintile"})
                res["wallets_A"] = res.quintile.map(quint.quintile.value_counts())
                res["wallets_in_B"] = res.quintile.map(
                    con.execute(f"SELECT grp, count(DISTINCT wid) AS w FROM {src} GROUP BY 1").df().set_index("grp").w)
                res["A_value"] = res.quintile.map(g.groupby(q.to_numpy())[col].median())
                res["A"], res["B"], res["uni"], res["basis"] = a, b, uni, basis
                out.append(res)
                con.unregister("quint")
                both = g.set_index("wid")[[col]].join(gb[gb.r_usd >= MIN_USD / 4][["rr_net", "h1"]], rsuffix="_B",
                                                       how="inner")
                yb = both[f"{col}_B"].dropna()
                xa = both.loc[yb.index, col]
                if len(yb) >= 30:
                    rho = spearmanr(xa, yb).statistic
                    rng = np.random.default_rng(seed)
                    boots = [spearmanr(xa.iloc[i], yb.iloc[i]).statistic
                             for i in (rng.integers(0, len(yb), len(yb)) for _ in range(500))]
                    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
                    corr.append({"A": a, "B": b, "uni": uni, "basis": basis, "wallets": len(yb), "spearman": rho,
                                 "lo": lo, "hi": hi})
    return pd.concat(out, ignore_index=True), pd.DataFrame(corr)








############################################################
# wallet_totals
############################################################
#
# Per (wallet, period, universe) totals of `wp`, with the
# event count.
#
# Used by:
#   - main (below), 10_test.py
############################################################

def wallet_totals(con):
    return con.execute(f"""
        SELECT wid, period, uni, {SUMS}, count(DISTINCT eid) AS events FROM wp GROUP BY ALL
    """).df()








############################################################
# main
############################################################
#
# The design wallet tables → the four Q2 tables.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    register(con, [("v1", "design"), ("v2", "design")])
    wt = wallet_totals(con)
    log(f"wallet-period-universe rows: {len(wt):,}")
    save(concentration(wt), "q2_concentration")
    save(top_vs_rest(con, wt, [("P1", "P2"), ("P2", "P3")]), "q2_top_vs_rest", max_rows=60)
    save(by_archetype(con), "q2_by_archetype", max_rows=80)
    res, corr = persistence(con, wt, [("P1", "P2"), ("P2", "P3"), ("P1", "P3")])
    save(res, "q2_persistence", max_rows=80)
    save(corr, "q2_persistence_corr")








if __name__ == "__main__":
    main()
