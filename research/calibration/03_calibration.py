############################################################
#  [*] calibration/03_calibration — Q1: calibration by horizon
#
#  Is the token1-equivalent price p1 a calibrated forecast of
#  win1? For every scope (all non-crypto-up/down markets
#  pooled, each category, each crypto up/down horizon — the
#  latter are never pooled with the rest) and every anchor
#  of snapshots.parquet:
#
#    calib_curve.csv  — price bin → realized frequency with
#                       event-clustered 95% CIs, and the gap
#                       (realized - price) with its own CI
#    calib_scores.csv — Brier (and the base-rate Brier it
#                       should beat), log-loss, ECE (Poisson
#                       bootstrap over events), the Murphy
#                       decomposition, and the logistic
#                       recalibration slope / intercept
#    calib_scores_balanced.csv — the same on a balanced
#                       panel (markets priced at ALL of
#                       T1h..T7d), so horizons compare the
#                       same markets
#    calib_scores_stop.csv — split by how trading stopped
#                       relative to end_date (on schedule /
#                       early / late): T-anchors condition on
#                       the future stop time, which biases
#                       early-stopping markets
#    sample_stop_summary.csv — per category: traded, used
#                       and post-edge markets, resolved share,
#                       stop-type shares, win1 per stop type
#    calib_noise_check.csv — slope / tail gaps on identical
#                       rows priced by last fill, point-in-
#                       time mid, window VWAP and window mid
#                       (bounce flattens slopes, averaging
#                       steepens them; pit_mid is neither)
#
#  Reads cache/markets.parquet + cache/snapshots.parquet
#  (02_build_snapshots.py).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/03_calibration.py
############################################################


import numpy as np
import pandas as pd

from calib_lib import (CENSOR_EPOCH, MARKETS_PATH, P_CLIP, cluster_means, ece_bootstrap, load_panel, open_con,
                       price_bin, recal_fit, save)

# descriptive anchors per scope family
MAIN_ANCHORS = ["T1h", "T6h", "T24h", "T3d", "T7d", "L10", "L25", "L50", "L75", "L90", "E24h", "E3d", "E7d"]
UPDOWN_ANCHORS = ["W100", "W50", "W20", "W10", "L10", "L50", "L90"]
BALANCED = ["T1h", "T6h", "T24h", "T3d", "T7d"]

# end_date vs last trade: beyond one day either way counts
STOP_SLACK = 86400








############################################################
# scopes
############################################################
#
# The (scope name, row mask) pairs one anchor panel is cut
# into: pooled non-up/down, each category, and each up/down
# horizon group.
#
# Used by:
#   - main (below)
############################################################

def scopes(df):
    out = [("all_ex_updown", df.category != "crypto_updown")]
    for c in sorted(df.category.unique()):
        if c != "crypto_updown":
            out.append((c, df.category == c))
    for g in sorted(df.group.unique()):
        if g.startswith("updown_"):
            out.append((g, df.group == g))
    return out








############################################################
# curve_rows
############################################################
#
# One calibration curve: per price bin the mean price, the
# realized frequency and the gap (y - p), both with event-
# clustered CIs.
#
# Used by:
#   - main (below)
############################################################

def curve_rows(d):
    d = d.assign(bin=price_bin(d.p)[0], bin_label=price_bin(d.p)[1], gap=d.y - d.p)
    y = cluster_means(d, ["bin", "bin_label"], "y")
    p = d.groupby("bin", observed=True).p.mean().rename("p_mean").reset_index()
    g = cluster_means(d, ["bin"], "gap")[["bin", "mean", "lo", "hi"]].rename(columns={"mean": "gap", "lo": "gap_lo", "hi": "gap_hi"})
    out = y.rename(columns={"mean": "y_mean", "lo": "y_lo", "hi": "y_hi"}).drop(columns="se").merge(p, on="bin").merge(g, on="bin")
    return out[["bin", "bin_label", "n", "n_clusters", "p_mean", "y_mean", "y_lo", "y_hi", "gap", "gap_lo", "gap_hi"]]








############################################################
# score_row
############################################################
#
# Every scalar score of one (scope, anchor) panel: Brier and
# log-loss with clustered CIs, the base-rate Brier and the
# skill score against it, ECE with bootstrap CI, Murphy's
# reliability / resolution / uncertainty over the same bins,
# the share of rows priced by a window VWAP (vs last fill),
# and the recalibration slope / intercept.
#
# Used by:
#   - main (below)
############################################################

def score_row(d):
    pc = d.p.clip(P_CLIP, 1 - P_CLIP)
    d = d.assign(se=(d.p - d.y) ** 2, ll=-(d.y * np.log(pc) + (1 - d.y) * np.log(1 - pc)))


    # STEP 1: proper scores with clustered CIs
    # ========================================
    b = cluster_means(d, [], "se").iloc[0]
    ll = cluster_means(d, [], "ll").iloc[0]
    base = d.y.mean()
    brier_clim = base * (1 - base)


    # STEP 2: ECE and the Murphy decomposition over bins
    # ==================================================
    ece, ece_bc, ece_lo, ece_hi = ece_bootstrap(d.p.to_numpy(), d.y.to_numpy(), d.cluster.to_numpy())
    k = price_bin(d.p)[0]
    bins = d.assign(k=k).groupby("k").agg(n=("y", "size"), yb=("y", "mean"), pb=("p", "mean"))
    rel = (bins.n * (bins.pb - bins.yb) ** 2).sum() / len(d)
    res = (bins.n * (bins.yb - base) ** 2).sum() / len(d)


    # STEP 3: logistic recalibration
    # ==============================
    f = recal_fit(d.p.to_numpy(), d.y.to_numpy(), d.cluster.to_numpy())
    return {
        "n": len(d), "n_clusters": int(b.n_clusters), "vwap_share": d.p_vwap.notna().mean(),
        "median_stale_h": d.stale.median() / 3600, "base_rate": base, "mean_p": d.p.mean(),
        "brier": b["mean"], "brier_lo": b.lo, "brier_hi": b.hi, "brier_clim": brier_clim, "bss": 1 - b["mean"] / brier_clim,
        "logloss": ll["mean"], "logloss_lo": ll.lo, "logloss_hi": ll.hi,
        "ece": ece, "ece_bc": ece_bc, "ece_lo": ece_lo, "ece_hi": ece_hi, "reliability": rel, "resolution": res, "uncertainty": brier_clim,
        "slope": f["b"], "slope_lo": f["b"] - 1.96 * f["b_se"], "slope_hi": f["b"] + 1.96 * f["b_se"],
        "intercept": f["a"], "intercept_lo": f["a"] - 1.96 * f["a_se"], "intercept_hi": f["a"] + 1.96 * f["a_se"],
    }








############################################################
# noise_rows
############################################################
#
# The measurement-noise check. Price noise (a fill sits at
# the bid or the ask; a stale last fill is old news)
# attenuates the calibration slope toward 0 and, in the bin
# table, fakes "longshots underpriced / favorites overpriced"
# (regression to the mean: a market lands in the lowest bin
# partly because its fill was a low one). On the SAME rows —
# windows where takers traded both ways — slope, intercept,
# Brier and the tail gaps mean(y - p | p < 0.10) and
# mean(y - p | p > 0.90) are computed with four prices:
# last fill (bounce noise → slope too low), point-in-time
# mid (last ask + last bid before t: neither bounce nor
# averaging), window VWAP and window mid (time-averaged →
# slope too HIGH where the price moves inside the window).
# pit_mid is the reference; the others show the direction
# and size of each artifact.
#
# Used by:
#   - main (below)
############################################################

def noise_rows(d, scope, anchor):
    s = d[d.p_mid.notna() & d.p_pit.notna()]
    rows = []
    if len(s) < 500:
        return rows
    for name, col in (("last_fill", "last_p1"), ("pit_mid", "p_pit"), ("vwap", "p_vwap"), ("mid", "p_mid")):
        x = s.assign(p=s[col].clip(0, 1))
        x = x.assign(gap=x.y - x.p, se=(x.p - x.y) ** 2)
        f = recal_fit(x.p.to_numpy(), x.y.to_numpy(), x.cluster.to_numpy())
        r = {"scope": scope, "anchor": anchor, "price": name, "n": len(x), "brier": x.se.mean(),
             "slope": f["b"], "slope_se": f["b_se"], "intercept": f["a"], "intercept_se": f["a_se"]}
        for tail, m in (("low", x.p < 0.10), ("high", x.p > 0.90)):
            if m.sum() >= 50:
                c = cluster_means(x[m], [], "gap").iloc[0]
                r.update({f"gap_{tail}": c["mean"], f"gap_{tail}_lo": c.lo, f"gap_{tail}_hi": c.hi, f"n_{tail}": int(m.sum())})
        rows.append(r)
    return rows








############################################################
# stop_type
############################################################
#
# How trading ended relative to the scheduled end_date:
# on_schedule (last trade within a day of it), early (more
# than a day before — typically "by <date>" questions that
# resolved when the event happened), late (more than a day
# after — resolution disputes, delayed games), no_end.
#
# Used by:
#   - main (below)
############################################################

def stop_type(d):
    gap = d.t_last - d.end_epoch
    return np.select([d.end_epoch.isna(), gap < -STOP_SLACK, gap > STOP_SLACK], ["no_end", "early", "late"], "on_schedule")








############################################################
# stop_summary
############################################################
#
# Market-level context per category (up/down per window):
# markets traded before the sample edge, how many of them
# are resolved and used, how many were dropped after the
# edge; then, among the used ones, how trading stopped
# relative to end_date (early / on-schedule / late shares,
# median stop gap) and the win1 rate by stop type — the
# T-anchor caveat: a T-anchored snapshot conditions on when
# trading stopped, and early stoppers resolve differently.
#
# Used by:
#   - main (below)
############################################################

def stop_summary(con):
    return con.execute(f"""
        WITH m AS (
            SELECT CASE WHEN category = 'crypto_updown' THEN 'updown_' || coalesce(ud_h, 'other') ELSE category END AS grp,
                   *, t_last - end_epoch AS gap, resolved AND t_last < {CENSOR_EPOCH} AS used
            FROM read_parquet('{MARKETS_PATH}') WHERE t0 IS NOT NULL
        )
        SELECT grp,
               count(*) FILTER (WHERE t_last < {CENSOR_EPOCH}) AS n_traded_before_edge,
               count(*) FILTER (WHERE used) AS n_used,
               avg(resolved::INT) FILTER (WHERE t_last < {CENSOR_EPOCH}) AS share_resolved,
               count(*) FILTER (WHERE t_last >= {CENSOR_EPOCH}) AS n_after_edge,
               avg((gap < -{STOP_SLACK})::INT) FILTER (WHERE used) AS share_early,
               avg((abs(gap) <= {STOP_SLACK})::INT) FILTER (WHERE used) AS share_on_schedule,
               avg((gap > {STOP_SLACK})::INT) FILTER (WHERE used) AS share_late,
               median(gap / 3600.0) FILTER (WHERE used) AS median_gap_h,
               avg(win1) FILTER (WHERE used AND gap < -{STOP_SLACK}) AS win1_early,
               avg(win1) FILTER (WHERE used AND abs(gap) <= {STOP_SLACK}) AS win1_on_schedule,
               avg(win1) FILTER (WHERE used AND gap > {STOP_SLACK}) AS win1_late,
               median((t_last - t0) / 3600.0) FILTER (WHERE used) AS median_life_h,
               median(n_fills) FILTER (WHERE used) AS median_fills,
               median(usd) FILTER (WHERE used) AS median_usd,
               sum(usd) FILTER (WHERE used) AS total_usd
        FROM m GROUP BY 1 ORDER BY 3 DESC
    """).df()








############################################################
# main
############################################################
#
# Loads the anchor panels, then walks scope × anchor and
# writes the result tables.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    save(stop_summary(con), "sample_stop_summary")
    curves, scores, balanced, stops, noise = [], [], [], [], []


    # STEP 1: curves and scores per scope × anchor × price source
    # ===========================================================
    for anchors, family in ((MAIN_ANCHORS, "main"), (UPDOWN_ANCHORS, "updown")):
        df = load_panel(con, anchors, "m.category = 'crypto_updown'" if family == "updown" else "m.category <> 'crypto_updown'")
        df["stop"] = stop_type(df)
        for scope, mask in scopes(df):
            if (family == "updown") != scope.startswith("updown_"):
                continue
            for a in anchors:
                d = df[mask & (df.anchor == a)]
                if len(d) < 200:
                    continue
                print(f"{scope:16s} {a:5s} n={len(d):>8,}", flush=True)


                # STEP 1.1: 'any' = window VWAP else last fill; 'vwap' = rows with a window VWAP only;
                # 'mid' = two-sided windows priced at the window mid; 'pit' = the same rows at the
                # point-in-time mid (no time-averaging)
                mid = d[d.p_mid.notna()]
                pit = d[d.p_pit.notna()]
                for src, ds in (("any", d), ("vwap", d[d.p_vwap.notna()]), ("mid", mid.assign(p=mid.p_mid.clip(0, 1))),
                                ("pit", pit.assign(p=pit.p_pit.clip(0, 1)))):
                    if len(ds) < 200:
                        continue
                    curves.append(curve_rows(ds).assign(scope=scope, anchor=a, src=src))
                    scores.append({"scope": scope, "anchor": a, "src": src, **score_row(ds)})


                # STEP 1.2: the noise ladder, then the stop-type split
                noise.extend(noise_rows(d, scope, a))
                for s in ("on_schedule", "early", "late"):
                    ds = d[d.stop == s]
                    if len(ds) >= 200 and family == "main":
                        stops.append({"scope": scope, "anchor": a, "stop": s, "share": len(ds) / len(d),
                                      "win1_rate": ds.y.mean(), **score_row(ds)})


        # STEP 2: the balanced T-anchor panel
        # ===================================
        if family == "main":
            t = df[df.anchor.isin(BALANCED)]
            full = t.groupby("mkt").anchor.nunique()
            t = t[t.mkt.isin(full[full == len(BALANCED)].index)]
            for scope, mask in scopes(t):
                if scope.startswith("updown_"):
                    continue
                for a in BALANCED:
                    d = t[mask & (t.anchor == a)]
                    if len(d) >= 200:
                        balanced.append({"scope": scope, "anchor": a, **score_row(d)})


    # STEP 3: write the tables
    # ========================
    cols = ["scope", "anchor", "src"]
    save(pd.concat(curves)[cols + [c for c in curves[0].columns if c not in cols]], "calib_curve", echo=False)
    save(pd.DataFrame(scores), "calib_scores")
    save(pd.DataFrame(balanced), "calib_scores_balanced")
    save(pd.DataFrame(stops), "calib_scores_stop")
    save(pd.DataFrame(noise), "calib_noise_check")








if __name__ == "__main__":
    main()
