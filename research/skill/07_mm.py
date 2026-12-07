############################################################
#  [*] 07_mm — Q4: market makers vs directional forecasters
#
#  Wallet style from PRIOR data only (as of each window
#  start), from the prior table's sums:
#
#    maker_share = maker notional / turnover
#    two_sided   = 1 − Σ_m |long1 − short1 notional| / turnover
#                  (0 = every market traded one way, 1 = long
#                  and short notional balanced per market)
#    hold        = Σ_m |net token1| / Σ shares traded (share of
#                  traded shares carried into resolution)
#
#  Types (thresholds fixed on the feature distributions, not
#  on outcomes):
#    mm          — maker_share ≥ 0.5, two_sided ≥ 0.5,
#                  hold ≤ 0.35, ≥ 20 prior markets
#    directional — two_sided < 0.25 and hold ≥ 0.5
#    mixed       — everything else
#
#  Per type, next-window outcomes split PnL into the round-
#  trip gain (fixed when a position is exited — spread
#  capture / trading) and the CARRIED part (net position held
#  to resolution × (win1 − entry VWAP)): only the carried
#  part is information about the OUTCOME that a signal could
#  copy; carried ROI = carried PnL / carried capital. Writes:
#
#    results/q4_types_<uni>.csv       — style snapshot per
#                                       window
#    results/q4_persistence_<uni>.csv — IC per type × score ×
#                                       window
#    results/q4_carried_<uni>.csv     — D1 / D10 next-window
#                                       outcomes per type ×
#                                       score, with CIs and the
#                                       carried / round-trip split
############################################################


import os

import numpy as np
import pandas as pd

from skill_common import save_csv, WINDOWS, HOLDOUT_START
from wf_lib import WF_DIR, compute_scores, load_prior, load_next, wallet_outcomes, group_sums, boot_groups

MIN_UNITS = 10
MIN_NEXT_UNITS = 5
TYPES = ["mm", "mixed", "directional"]
TYPE_SCORES = ["eb_edge", "eb_roi", "maker_roi", "taker_roi", "eb_taker_roi", "edge_usd", "pnl"]








############################################################
# wallet_style
############################################################
#
# The three style features and the rule-based type of every
# wallet of a prior table.
#
# Used by:
#   - main (below), 09_export.py
############################################################

def wallet_style(p):
    st = pd.DataFrame(index=p.index)
    st["maker_share"] = p.usd_mk / p.U
    st["two_sided"] = 1 - p.abs_l / p.U
    st["hold"] = np.where(p.SH > 0, p.abs_tok1 / p.SH, np.nan)
    mm = (st.maker_share >= 0.5) & (st.two_sided >= 0.5) & (st.hold <= 0.35) & (p.n_mkts >= 20)
    directional = (st.two_sided < 0.25) & (st.hold >= 0.5)
    st["type"] = np.select([mm, directional], ["mm", "directional"], "mixed")
    return st








############################################################
# rank_ic
############################################################
#
# Spearman correlation of two aligned Series (NaN when fewer
# than 30 pairs).
#
# Used by:
#   - main (below)
############################################################

def rank_ic(a, b):
    m = a.notna() & b.notna() & np.isfinite(a) & np.isfinite(b)
    if m.sum() < 30:
        return np.nan
    return np.corrcoef(a[m].rank(), b[m].rank())[0, 1]








############################################################
# main
############################################################
#
# Walks the windows of both universes: style → type; per
# type the IC of the type-relevant scores and the pooled
# next-window D1 / D10 outcomes (block bootstrap per
# period).
#
# Used by:
#   - manual runs (Q4 of FINDINGS.md)
############################################################

def main():
    for uni in ("rest", "updown"):
        snap, pers, acc = [], [], {}
        for k in range(1, len(WINDOWS)):
            if not os.path.exists(f"{WF_DIR}/prior_{uni}_{k}.parquet"):
                continue
            p = load_prior(uni, k).set_index("wid")
            if (p.n_units >= MIN_UNITS).sum() < 200:
                continue
            period = "holdout" if WINDOWS[k][1] >= HOLDOUT_START else "select"
            sc, _ = compute_scores(p)
            st = wallet_style(p)
            nx = load_next(uni, k)
            out = wallet_outcomes(nx)
            active = out[out.n_units >= MIN_NEXT_UNITS]
            elig = p.n_units >= MIN_UNITS


            # STEP 1: style snapshot of the eligible wallets
            # ==============================================
            for t in TYPES:
                m = elig & (st.type == t)
                pp = p[m]
                snap.append(dict(universe=uni, window=WINDOWS[k][0], type=t, wallets=int(m.sum()),
                                 usd_share=pp.U.sum() / p.U[elig].sum(), usd_bn=pp.U.sum() / 1e9,
                                 pnl_m=pp.P.sum() / 1e6, roi=pp.P.sum() / pp.U.sum(), edge=pp.E.sum() / pp.U.sum(),
                                 maker_share=pp.usd_mk.sum() / pp.U.sum(),
                                 maker_roi=pp.pnl_mk.sum() / max(pp.usd_mk.sum(), 1e-9),
                                 taker_roi=(pp.P.sum() - pp.pnl_mk.sum()) / max(pp.U.sum() - pp.usd_mk.sum(), 1e-9),
                                 roundtrip_pnl_m=pp.g_rt.sum() / 1e6, carried_pnl_m=(pp.P.sum() - pp.g_rt.sum()) / 1e6,
                                 median_mkts=pp.n_mkts.median(), median_two_sided=st.two_sided[m].median(),
                                 median_hold=st.hold[m].median(), share_profitable=(pp.P > 0).mean()))


            # STEP 2: persistence inside each type
            # ====================================
            for t in TYPES:
                m = elig & (st.type == t)
                for s_name in TYPE_SCORES:
                    s = sc.loc[m, s_name].replace([np.inf, -np.inf], np.nan).dropna()
                    if len(s) < 100:
                        continue
                    a = s.reindex(active.index).dropna()
                    o = active.reindex(a.index)
                    pers.append(dict(universe=uni, window=WINDOWS[k][0], period=period, type=t, score=s_name,
                                     n=len(s), n_ic=len(a), ic_roi=rank_ic(a, o.roi), ic_edge=rank_ic(a, o.edge),
                                     ic_taker_roi=rank_ic(a, (o.pnl - o.pnl_mk) / (o.usd - o.usd_mk)),
                                     ic_maker_roi=rank_ic(a, o.pnl_mk / o.usd_mk),
                                     ic_carried_roi=rank_ic(a, (o.pnl - o.g_rt) / o.c_cost)))
                    dec = pd.Series(pd.qcut(s.rank(method="first"), 10, labels=False).values, index=s.index)
                    sums = group_sums(nx, dec, 10)
                    key = (t, s_name, period)
                    if key not in acc:
                        acc[key] = {c: v.copy() for c, v in sums.items()}
                    else:
                        for c, v in sums.items():
                            acc[key][c] += v
            print(f"{uni} {WINDOWS[k][0]} done", flush=True)
        if not snap:
            continue
        save_csv(pd.DataFrame(snap), f"q4_types_{uni}", show=60)
        save_csv(pd.DataFrame(pers), f"q4_persistence_{uni}", show=20)


        # STEP 3: pooled D1 / D10 outcomes per type, with the
        # carried / round-trip split
        # ===================================================
        rows = []
        for (t, s_name, period), sums in acc.items():
            res, spread = boot_groups(sums)
            for d in (0, 9):
                r = res.iloc[d]
                rows.append(dict(type=t, score=s_name, period=period, decile=d + 1, usd_m=r.usd / 1e6, pnl_m=r.pnl / 1e6,
                                 roi=r.roi, roi_lo=r.roi_lo, roi_hi=r.roi_hi, edge=r.edge, edge_lo=r.edge_lo,
                                 edge_hi=r.edge_hi, roundtrip_pnl_m=(r.pnl - r.carried_pnl) / 1e6,
                                 carried_pnl_m=r.carried_pnl / 1e6, carried_roi=r.carried_roi,
                                 maker_share=r.maker_share, maker_roi=r.maker_roi, taker_roi=r.taker_roi,
                                 roi_spread=spread["roi_spread"], roi_spread_lo=spread["roi_spread_lo"],
                                 roi_spread_hi=spread["roi_spread_hi"]))
        save_csv(pd.DataFrame(rows).sort_values(["period", "type", "score", "decile"]), f"q4_carried_{uni}", show=80)








if __name__ == "__main__":
    main()
