############################################################
#  [*] 06_markouts — markouts by role / archetype, and the
#  informedness score with two out-of-sample tests
#
#  Reads the per-wallet markout sums written by
#  05_market_pass.py (mo = long1 * (P_h - p1) at +5m / +1h /
#  +1d from later maker fills, and at resolution; see there)
#  and produces:
#
#    mo_curves.csv            — markout by role × group ×
#                               fill size × price paid
#    mo_by_archetype.csv      — markout by archetype × role
#                               × category group
#    mo_score_validation.csv  — the out-of-sample tests
#    mo_top_informed_wallets.csv, cache/wallet_informedness
#
#  Informedness score: the t-statistic ACROSS MARKETS of a
#  wallet's per-market mean taker markout (fills of one
#  market share one price path, so markets are the unit).
#  Two out-of-sample designs, each cutting wallets into
#  formation-score deciles and measuring every decile's
#  later taker markouts and resolution edge (bp of $) with a
#  bootstrap over WALLETS:
#
#    calendar — formation = fills before SPLIT_EPOCH (2026),
#               evaluation = fills after it
#    fresh    — formation = a wallet's first week on the
#               tape, evaluation = everything after it
#
#  The PnL-based alternative bases only count markets that
#  stopped trading inside the formation window (resk /
#  rese), so no score sees its evaluation period.
#  Everything is read from 05's per-wallet sums (split by
#  post / early), so this step never re-reads the tape; an
#  event-clustered version would need a second tape pass,
#  dropped to protect the shared disk.
#
#    python3 /research/traders/06_markouts.py
############################################################


import numpy as np
import pandas as pd

from traders_common import (
    study_connect, log, save, cluster_bootstrap, CACHE, ARCHETYPES_PATH,
)

MO_DIR = f"{CACHE}/markouts"
DECILES_PATH = f"{MO_DIR}/score_deciles.parquet"
INFORMED_PATH = f"{CACHE}/wallet_informedness.parquet"

# formation bases of the two designs, and the measures the
# evaluation reports
BASES = ["5m", "1h", "1d", "resk"]
FRESH_BASES = ["5m", "1h", "1d", "rese"]
MEASURES = ["5m", "1h", "1d", "res"]

# formation taker fills and distinct markets a wallet needs
# to be scored
MIN_SCORE_FILLS = 20
MIN_SCORE_MARKETS = 5
MIN_FRESH_FILLS = 10
MIN_FRESH_MARKETS = 3








############################################################
# decile_columns
############################################################
#
# Scores one formation frame (per-wallet fill counts and
# market-level moments nm / sm / sm2 per basis) with the
# t-statistic ACROSS MARKETS of the wallet's per-market
# mean markout, and cuts the qualifying wallets of each
# category group into deciles. Returns {prefix + basis:
# Int64 deciles} and {"t_" + prefix + basis: scores}.
#
# Used by:
#   - formation_deciles (below)
############################################################

def decile_columns(w, bases, prefix, min_fills, min_markets, has_eval):
    cols = {}
    for x in bases:
        n = w[f"n_{x}"].fillna(0)
        nm = w[f"nm_{x}"].fillna(0)
        mean = w[f"sm_{x}"] / nm.where(nm > 0)
        var = (w[f"sm2_{x}"] / nm.where(nm > 0) - mean ** 2).clip(lower=1e-8) * nm / (nm - 1).where(nm > 1)
        score = mean / np.sqrt(var / nm)
        dec = pd.Series(pd.NA, index=w.index, dtype="Int64")
        for grp in ("other", "updown"):
            ok = (n >= min_fills) & (nm >= min_markets) & has_eval & (w.grp == grp) & score.notna()
            if ok.sum() >= 100:
                dec[ok] = pd.qcut(score[ok].rank(method="first"), 10, labels=False).astype("Int64")
        cols[f"t_{prefix}{x}"] = score
        cols[f"{prefix}{x}"] = dec
    return cols








############################################################
# formation_deciles
############################################################
#
# Scores every (wallet, grp) on its formation taker fills in
# both designs — calendar (fills before the split, d_*;
# needs a later taker fill to be evaluated) and fresh (fills
# of the wallet's first week, fd_*; needs a later fill) —
# and writes one row per scored (wallet, grp).
#
# Used by:
#   - main (below)
############################################################

def formation_deciles(con):
    def formation(cond, bases):
        sums = ", ".join(f"sum(n_{x}) FILTER (WHERE {cond}) AS n_{x}, sum(nm_{x}) FILTER (WHERE {cond}) AS nm_{x}, "
                         f"sum(sm_{x}) FILTER (WHERE {cond}) AS sm_{x}, sum(sm2_{x}) FILTER (WHERE {cond}) AS sm2_{x}"
                         for x in bases)
        return con.execute(f"""
            SELECT wid, grp, {sums},
                   coalesce(sum(n) FILTER (WHERE post), 0) AS n_post,
                   coalesce(sum(n) FILTER (WHERE NOT early), 0) AS n_late
            FROM read_parquet('{MO_DIR}/mo_*.parquet')
            WHERE NOT maker
            GROUP BY wid, grp
        """).df()

    cal = formation("NOT post", BASES)
    fresh = formation("early", FRESH_BASES)
    out = cal[["wid", "grp"]].copy()
    out = out.assign(**decile_columns(cal, BASES, "d_", MIN_SCORE_FILLS, MIN_SCORE_MARKETS, cal.n_post > 0))
    fr = fresh[["wid", "grp"]].assign(**decile_columns(fresh, FRESH_BASES, "fd_", MIN_FRESH_FILLS, MIN_FRESH_MARKETS,
                                                       fresh.n_late > 0))
    out = out.merge(fr, on=["wid", "grp"], how="outer")
    keys = [f"d_{x}" for x in BASES] + [f"fd_{x}" for x in FRESH_BASES]
    out = out[out[keys].notna().any(axis=1)]
    out.to_parquet(DECILES_PATH, index=False)
    return out








############################################################
# eval_sums
############################################################
#
# Per (wallet, grp): the evaluation-window taker sums of
# every measure for both designs, straight from 05's
# per-wallet markout files — calendar = fills after the
# split (post), fresh = fills after the wallet's first week
# (NOT early). One aggregation, no tape re-read.
#
# Used by:
#   - validation_table (below)
############################################################

def eval_sums(con):
    cols = ", ".join(f"sum({c}_{h}) FILTER (WHERE {cond}) AS {p}{c}_{h}"
                     for p, cond in [("c_", "post"), ("f_", "NOT early")]
                     for h in MEASURES for c in ("n", "usd", "dmo"))
    return con.execute(f"""
        SELECT wid, grp, {cols}
        FROM read_parquet('{MO_DIR}/mo_*.parquet')
        WHERE NOT maker AND (post OR NOT early)
        GROUP BY wid, grp
    """).df()








############################################################
# validation_table
############################################################
#
# Per (design, grp, basis, decile): the evaluation-window
# dollar markout per $ (bp) at each horizon and at
# resolution, with a Poisson bootstrap over WALLETS (the
# per-wallet sums carry no event key; wallets of one decile
# share events, so these CIs are somewhat too narrow — the
# decile ordering, not the width, is the evidence).
#
# Used by:
#   - main (below)
############################################################

def validation_table(con, dec):
    ev = eval_sums(con)
    rows = []
    for design, prefix, p, bases in [("calendar", "d_", "c_", BASES), ("fresh", "fd_", "f_", FRESH_BASES)]:
        for x in bases:
            k = f"{prefix}{x}"
            part = dec[["wid", "grp", k]].dropna().merge(ev, on=["wid", "grp"])
            for (grp, d), g in part.groupby(["grp", k]):
                row = {"design": design, "grp": grp, "basis": x, "decile": int(d), "wallets": len(g),
                       "fills": g[f"{p}n_1h"].sum(), "usd": g[f"{p}usd_1h"].sum()}
                for h in MEASURES:
                    pt, lo, hi = cluster_bootstrap(g[f"{p}dmo_{h}"].fillna(0), g[f"{p}usd_{h}"].fillna(0), g.wid, n_boot=300)
                    row.update({f"bp_{h}": pt * 1e4, f"bp_{h}_lo": lo * 1e4, f"bp_{h}_hi": hi * 1e4})
                rows.append(row)
    return pd.DataFrame(rows).sort_values(["design", "grp", "basis", "decile"])








############################################################
# archetype_markouts
############################################################
#
# Markouts by archetype × role × category group: dollar
# markout per $ traded (bp) and mean price-point markout
# per fill (cents), for every horizon and at resolution.
#
# Used by:
#   - main (below)
############################################################

def archetype_markouts(con):
    cols = ", ".join(f"sum(dmo_{h}) / sum(usd_{h}) * 1e4 AS bp_{h}, sum(mo_{h}) / sum(n_{h}) * 100 AS c_{h}"
                     for h in MEASURES)
    return con.execute(f"""
        SELECT a.archetype, CASE WHEN mo.maker THEN 'maker' ELSE 'taker' END AS role, mo.grp,
               sum(mo.n) AS fills, sum(mo.usd) AS usd, {cols}
        FROM read_parquet('{MO_DIR}/mo_*.parquet') mo
        JOIN read_parquet('{ARCHETYPES_PATH}') a USING (wid)
        GROUP BY ALL
        ORDER BY grp, role, archetype
    """).df()








############################################################
# curves
############################################################
#
# The size × price markout curves summed over chunks.
#
# Used by:
#   - main (below)
############################################################

def curves(con):
    cols = ", ".join(f"sum(dmo_{h}) / sum(usd_{h}) * 1e4 AS bp_{h}, sum(mo_{h}) / sum(n_{h}) * 100 AS c_{h}"
                     for h in MEASURES)
    return con.execute(f"""
        SELECT CASE WHEN maker THEN 'maker' ELSE 'taker' END AS role, grp, size_b, price_b,
               sum(n) AS fills, sum(usd) AS usd, {cols}
        FROM read_parquet('{MO_DIR}/curve_*.parquet')
        GROUP BY ALL
        ORDER BY role, grp, size_b, price_b
    """).df()








############################################################
# wallet_scores
############################################################
#
# The production-style informedness score of every wallet
# with enough non-updown taker fills and markets (all
# history): fills, markets, mean per-market markout at +1h
# and +1d (cents), the across-market t-statistics, and the
# dollar edges (bp of $ traded) at +1h / +1d / resolution,
# with address and archetype.
#
# Used by:
#   - main (below)
############################################################

def wallet_scores(con):
    tstat = lambda x: (f"(s.sm_{x} / s.nm_{x}) / sqrt(greatest(s.sm2_{x} / s.nm_{x} - power(s.sm_{x} / s.nm_{x}, 2), 1e-8)"  # noqa: E731
                       f" * s.nm_{x} / greatest(s.nm_{x} - 1, 1) / s.nm_{x})")
    return con.execute(f"""
        WITH s AS (
            SELECT wid, sum(n_1h) AS n, sum(usd_1h) AS usd,
                   sum(nm_1h) AS nm_1h, sum(sm_1h) AS sm_1h, sum(sm2_1h) AS sm2_1h,
                   sum(nm_1d) AS nm_1d, sum(sm_1d) AS sm_1d, sum(sm2_1d) AS sm2_1d,
                   sum(dmo_1h) AS dmo_1h, sum(dmo_1d) AS dmo_1d, sum(usd_1d) AS usd_1d,
                   sum(dmo_res) AS dmo_res, sum(usd_res) AS usd_res
            FROM read_parquet('{MO_DIR}/mo_*.parquet')
            WHERE NOT maker AND grp = 'other'
            GROUP BY wid
            HAVING sum(n_1h) >= {MIN_SCORE_FILLS} AND sum(nm_1h) >= {MIN_SCORE_MARKETS}
        )
        SELECT s.wid, a.address, a.archetype, s.n, s.nm_1h AS markets, s.usd,
               s.sm_1h / s.nm_1h * 100 AS mo_1h_c, {tstat("1h")} AS t_1h,
               s.sm_1d / nullif(s.nm_1d, 0) * 100 AS mo_1d_c, CASE WHEN s.nm_1d > 1 THEN {tstat("1d")} END AS t_1d,
               s.dmo_1h / s.usd * 1e4 AS bp_1h, s.dmo_1d / nullif(s.usd_1d, 0) * 1e4 AS bp_1d,
               s.dmo_res / nullif(s.usd_res, 0) * 1e4 AS bp_res, s.dmo_res AS pnl_res_taker
        FROM s JOIN read_parquet('{ARCHETYPES_PATH}') a USING (wid)
        ORDER BY t_1h DESC
    """).df()








############################################################
# main
############################################################
#
# Curves and archetype markouts from 05's sums; formation
# deciles → validation; wallet scores.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()


    # STEP 1: descriptive markout tables
    # ==================================
    save(curves(con), "mo_curves")
    save(archetype_markouts(con), "mo_by_archetype")


    # STEP 2: formation deciles of both designs
    # =========================================
    dec = formation_deciles(con)
    log(f"scored (wallet, grp): calendar {dec.d_1h.notna().sum():,} on 1h, {dec.d_resk.notna().sum():,} on resk; "
        f"fresh {dec.fd_1h.notna().sum():,} on 1h, {dec.fd_rese.notna().sum():,} on rese")


    # STEP 3: out-of-sample validation from the per-wallet sums
    # =========================================================
    save(validation_table(con, dec), "mo_score_validation")


    # STEP 4: the wallet scores
    # =========================
    scores = wallet_scores(con)
    scores.to_parquet(INFORMED_PATH, index=False)
    save(scores.head(300), "mo_top_informed_wallets", echo=False)
    log(f"scored wallets: {len(scores):,}; t_1h >= 3: {(scores.t_1h >= 3).sum():,}")








if __name__ == "__main__":
    main()
