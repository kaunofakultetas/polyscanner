############################################################
#  [*] 09_export — Q6: the production score as of the cutover
#
#  Builds the prior table as of the cutover (every market
#  resolved before it — the snapshot's resolutions stop at
#  ~2026-04-16) with 06a_windows.build_prior, computes the
#  recommended score (RECOMMENDED, chosen on the "select"
#  windows of 06b) and exports the top wallets per universe
#  with their activity, PnL, category focus and MM-ness:
#
#    results/top_wallets_rest.csv, top_wallets_updown.csv
#    results/q6_score_params_<uni>.csv — σ²_pool per turnover
#        stratum (the fallback variance of the score) and the
#        score quantiles, i.e. the production parameters
############################################################


import importlib
import os

import numpy as np
import pandas as pd

from skill_common import study_connect, save_csv, CACHE, CUTOVER_EPOCH
from wf_lib import EB_STRATA, WF_DIR, compute_scores, load_prior

wf = importlib.import_module("06a_windows")
mm = importlib.import_module("07_mm")

# tstat_roi_g = cluster-robust t of ROI, floored by the
# fair-price model variance, only where the price-anchored
# edge is > 0 (drops off-tape cash artifacts); chosen on the
# "select" windows of both universes (FINDINGS.md §4)
RECOMMENDED = "tstat_roi_g"
MIN_UNITS = 10
TOP_N = 1000
CATEGORIES = ["sports", "politics", "crypto_other", "economics", "weather", "culture", "other", "crypto_updown"]








############################################################
# score_params
############################################################
#
# The production parameters of tstat_roi per turnover
# stratum (wf_lib.EB_STRATA): σ²_pool, the median per-
# dollar² residual variance of wallets with ≥ 5 units (the
# fallback variance of wf_lib.ratio_variance), plus the
# eligible wallets' score quantiles for calibrating API
# thresholds.
#
# Used by:
#   - main (below)
############################################################

def score_params(p, sc, uni):
    x = p.P / p.U
    resid = np.maximum(p.PP - 2 * x * p.PU + x * x * p.UU, 0)
    s2 = resid / p.UU
    s = np.searchsorted(EB_STRATA, p.U.values, side="right") - 1
    elig = p.n_units >= MIN_UNITS
    rows = []
    for g in range(len(EB_STRATA) - 1):
        m = s == g
        ok = m & (p.n_units >= 5).values & np.isfinite(s2.values)
        t = sc[RECOMMENDED][m & elig.values].replace([np.inf, -np.inf], np.nan).dropna()
        q = t.quantile([0.5, 0.9, 0.99, 0.999]).values if len(t) else [np.nan] * 4
        rows.append(dict(universe=uni, stratum_lo=EB_STRATA[g], stratum_hi=EB_STRATA[g + 1], wallets=int(m.sum()),
                         eligible=int((m & elig.values).sum()), sigma2_pool=float(np.median(s2[ok])) if ok.sum() else np.nan,
                         t_q50=q[0], t_q90=q[1], t_q99=q[2], t_q999=q[3]))
    return pd.DataFrame(rows)








############################################################
# main
############################################################
#
# Final prior → scores → style → top-N table, per universe.
#
# Used by:
#   - manual runs (Q6 of FINDINGS.md)
############################################################

def main():
    con = study_connect()
    con.execute(f"CREATE TEMP TABLE wal AS SELECT wid, address FROM read_parquet('{CACHE}/wallets.parquet')")
    for uni in ("rest", "updown"):
        if not os.path.exists(f"{WF_DIR}/prior_{uni}_final.parquet"):
            wf.build_prior(con, uni, "final", CUTOVER_EPOCH)
        p = load_prior(uni, "final").set_index("wid")
        if (p.n_units >= MIN_UNITS).sum() < 100:
            print(f"{uni}: {len(p)} wallets, too few eligible — skipped")
            continue
        sc, _ = compute_scores(p)
        save_csv(score_params(p, sc, uni), f"q6_score_params_{uni}")
        st = mm.wallet_style(p)


        # STEP 1: eligible wallets ranked by the score
        # ============================================
        elig = p.n_units >= MIN_UNITS
        s = sc.loc[elig, RECOMMENDED].replace([np.inf, -np.inf], np.nan).dropna().sort_values(ascending=False)
        ids = s.index[:TOP_N]


        # STEP 2: the export table
        # ========================
        cat_usd = p.loc[ids, [f"usd_c{c}" for c in range(8)]].values
        focus = cat_usd.argmax(1)
        addr = con.execute(f"SELECT wid, address FROM wal WHERE wid IN ({','.join(map(str, ids))})").df().set_index("wid")
        top = pd.DataFrame({
            "rank": np.arange(1, len(ids) + 1),
            "address": addr.address.reindex(ids).values,
            "score": s.iloc[: len(ids)].values,
            "edge_raw": (p.E / p.U).reindex(ids).values,
            "n_markets": p.n_mkts.reindex(ids).values,
            "n_units": p.n_units.reindex(ids).values,
            "volume_usd": p.U.reindex(ids).values,
            "pnl_usd": p.P.reindex(ids).values,
            "roi": (p.P / p.U).reindex(ids).values,
            "category_focus": [CATEGORIES[c] for c in focus],
            "category_focus_share": cat_usd.max(1) / cat_usd.sum(1),
            "maker_share": st.maker_share.reindex(ids).values,
            "two_sided": st.two_sided.reindex(ids).values,
            "hold": st.hold.reindex(ids).values,
            "style": st.type.reindex(ids).values,
            "first_trade": pd.to_datetime(p.t_first.reindex(ids).values, unit="s", utc=True),
            "last_trade": pd.to_datetime(p.t_last.reindex(ids).values, unit="s", utc=True),
        })
        save_csv(top, f"top_wallets_{uni}", show=25)
        print(f"{uni}: {int(elig.sum()):,} eligible wallets; top {len(ids)} exported; styles "
              f"{top['style'].value_counts().to_dict()}; focus {top.category_focus.value_counts().to_dict()}")








if __name__ == "__main__":
    main()
