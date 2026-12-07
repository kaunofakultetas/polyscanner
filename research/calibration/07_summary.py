############################################################
#  [*] calibration/07_summary — the numbers FINDINGS.md quotes
#
#  Reads only results/*.csv (written by 03–05) and derives
#  the headline tables, so every figure in FINDINGS.md is
#  reproducible from a script:
#
#    summary_headline.csv — pooled non-up/down and up/down
#                           scores at the key anchors, for
#                           the full-coverage and the mid
#                           price
#    summary_trend.csv    — is a bias shrinking? Inverse-
#                           variance weighted regression of
#                           each quarterly statistic (slope b,
#                           longshot / favorite return) on
#                           time, in units per year
#    summary_periods.csv  — early (≤ 2025H1) vs late (≥ 2025H2)
#                           calibration slope per scope, with
#                           the difference and its SE
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/07_summary.py
############################################################


import numpy as np
import pandas as pd

from calib_lib import RESULTS, save

HEAD_ANCHORS = ["T1h", "T24h", "T7d", "L50", "E24h", "E7d", "W100", "W50", "W20", "W10"]
EARLY = ("2022-23", "2024", "2025H1")








############################################################
# headline
############################################################
#
# The score rows of the pooled non-up/down scope and of each
# up/down window at the headline anchors.
#
# Used by:
#   - main (below)
############################################################

def headline():
    s = pd.read_csv(f"{RESULTS}/calib_scores.csv")
    s = s[(s.scope == "all_ex_updown") | s.scope.str.startswith("updown_")]
    s = s[s.anchor.isin(HEAD_ANCHORS)]
    cols = ["scope", "anchor", "src", "n", "n_clusters", "base_rate", "mean_p", "brier", "brier_lo", "brier_hi", "bss",
            "logloss", "ece_bc", "ece_lo", "ece_hi", "slope", "slope_lo", "slope_hi", "intercept", "intercept_lo", "intercept_hi"]
    return s[cols].sort_values(["scope", "src", "anchor"])








############################################################
# wls_trend
############################################################
#
# Weighted least squares of y on x with known per-point
# standard errors: returns the slope and its SE (points are
# treated as independent — they are disjoint quarters).
#
# Used by:
#   - trend_tests (below)
############################################################

def wls_trend(x, y, se):
    ok = np.isfinite(x) & np.isfinite(y) & np.isfinite(se) & (se > 0)
    x, y, w = x[ok], y[ok], 1 / se[ok] ** 2
    if len(x) < 3:
        return np.nan, np.nan, int(len(x))
    xm = (w * x).sum() / w.sum()
    ym = (w * y).sum() / w.sum()
    sxx = (w * (x - xm) ** 2).sum()
    return (w * (x - xm) * (y - ym)).sum() / sxx, np.sqrt(1 / sxx), int(len(x))








############################################################
# trend_tests
############################################################
#
# Per (scope, anchor, src): the per-year trend of the
# quarterly calibration slope, longshot return and favorite
# return (CI half-widths → SE via /1.96), with z = trend/SE.
#
# Used by:
#   - main (below)
############################################################

def trend_tests():
    t = pd.read_csv(f"{RESULTS}/trend.csv")
    q = t.quarter.str.extract(r"(\d{4})Q(\d)").astype(int)
    t["x"] = q[0] + (q[1] - 1) / 4
    rows = []
    for (scope, anchor, src), s in t.groupby(["scope", "anchor", "src"]):
        stats = {"slope": (s.slope, s.slope_se)}
        for k in ("longshot", "favorite"):
            if f"{k}_ret" in s:
                stats[k] = (s[f"{k}_ret"], (s[f"{k}_hi"] - s[f"{k}_lo"]) / 3.92)
        for name, (y, se) in stats.items():
            b, bse, n = wls_trend(s.x.to_numpy(float), y.to_numpy(float), se.to_numpy(float))
            rows.append({"scope": scope, "anchor": anchor, "src": src, "stat": name, "n_quarters": n,
                         "first": s.quarter.min(), "last": s.quarter.max(), "trend_per_year": b, "se": bse, "z": b / bse if bse else np.nan})
    return pd.DataFrame(rows)








############################################################
# period_contrast
############################################################
#
# Early (≤ 2025H1) vs late (≥ 2025H2) calibration slope per
# scope × anchor × src, from het_slope's period levels
# pooled by inverse variance within each side.
#
# Used by:
#   - main (below)
############################################################

def period_contrast():
    h = pd.read_csv(f"{RESULTS}/het_slope.csv")
    h = h[h.dim == "period"]
    rows = []
    for (scope, anchor, src), s in h.groupby(["scope", "anchor", "src"]):
        side = {}
        for name, m in (("early", s.level.isin(EARLY)), ("late", ~s.level.isin(EARLY))):
            x = s[m & s.slope_se.notna() & (s.slope_se > 0)]
            if len(x):
                w = 1 / x.slope_se ** 2
                side[name] = ((w * x.slope).sum() / w.sum(), np.sqrt(1 / w.sum()), int(x.n.sum()))
        if len(side) == 2:
            d = side["late"][0] - side["early"][0]
            se = np.hypot(side["late"][1], side["early"][1])
            rows.append({"scope": scope, "anchor": anchor, "src": src,
                         "slope_early": side["early"][0], "se_early": side["early"][1], "n_early": side["early"][2],
                         "slope_late": side["late"][0], "se_late": side["late"][1], "n_late": side["late"][2],
                         "diff": d, "diff_se": se, "z": d / se})
    return pd.DataFrame(rows)








############################################################
# main
############################################################
#
# Writes the three summary tables.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    save(headline(), "summary_headline")
    save(trend_tests(), "summary_trend")
    save(period_contrast(), "summary_periods")








if __name__ == "__main__":
    main()
