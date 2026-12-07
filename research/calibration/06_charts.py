############################################################
#  [*] calibration/06_charts — the figures of FINDINGS.md
#
#  Static light-mode PNGs drawn only from results/*.csv (so
#  a chart never shows a number the tables do not hold):
#
#    fig_calibration_gap.png — realized minus price per price
#                              bin, small multiples by scope,
#                              three anchors per panel
#    fig_flb_returns.png     — return per $1 by bought-token
#                              price, answer1 vs answer2,
#                              binary vs neg-risk panels
#    fig_slope_trend.png     — calibration slope per quarter
#    fig_equity.png          — test-period equity curves of
#                              the pre-registered portfolios,
#                              registered vs realistic fills
#
#  Palette: the dataviz reference instance (categorical
#  slots 1-3 in fixed order, which validate all-pairs; gray
#  reference lines; hairline grid). Every panel carries a
#  legend and ≤ 3 series.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/06_charts.py
############################################################


import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from calib_lib import PRICE_EDGES, RESULTS

SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]
INK, INK2, MUTED, GRID, BASE, SURFACE = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#fcfcfb"

GAP_SCOPES = ["all_ex_updown", "sports", "politics", "crypto_other", "weather", "other"]
GAP_ANCHORS = ["T24h", "E24h", "L50"]

# a calibration bin is only drawn with this many markets;
# MIDS places the (broken) line of a thin bin on the axis
GAP_MIN_N = 100
MIDS = (PRICE_EDGES[:-1] + np.minimum(PRICE_EDGES[1:], 1.0)) / 2








############################################################
# style_axes
############################################################
#
# The shared chrome: surface fill, hairline grid behind the
# data, muted ticks, no top/right spines.
#
# Used by:
#   - every figure function (below)
############################################################

def style_axes(ax, title=None):
    ax.set_facecolor(SURFACE)
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(BASE)
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.xaxis.label.set_color(INK2)
    ax.yaxis.label.set_color(INK2)
    if title:
        ax.set_title(title, color=INK, fontsize=10, loc="left")








############################################################
# band
############################################################
#
# One series: a 2px line with markers and its 95% CI as a
# translucent band of the same hue.
#
# Used by:
#   - every figure function (below)
############################################################

def band(ax, x, y, lo, hi, color, label):
    ax.fill_between(x, lo, hi, color=color, alpha=0.15, linewidth=0)
    ax.plot(x, y, color=color, linewidth=2, marker="o", markersize=4, label=label)








############################################################
# fig_calibration_gap
############################################################
#
# Realized frequency minus mean price per price bin (points
# of probability), per scope, for three anchors, on the
# point-in-time mid by default (liquid rows; the noise- and
# averaging-free price). Zero = calibrated in that bin.
#
# Used by:
#   - main (below)
############################################################

def fig_calibration_gap(out, src="pit"):
    c = pd.read_csv(f"{RESULTS}/calib_curve.csv")
    c = c[c.src == src]
    fig, axes = plt.subplots(2, 3, figsize=(13, 7), sharex=True, facecolor="white")
    for ax, scope in zip(axes.flat, GAP_SCOPES):
        style_axes(ax, scope)
        ax.axhline(0, color=BASE, linewidth=1)
        for color, a in zip(SERIES, GAP_ANCHORS):
            # every bin on the axis, NaN where thin: the line breaks
            # instead of drawing a straight segment across the gap
            s = c[(c.scope == scope) & (c.anchor == a)].set_index("bin").reindex(range(len(MIDS)))
            thin = ~(s.n >= GAP_MIN_N)
            s.loc[thin, ["gap", "gap_lo", "gap_hi"]] = np.nan
            if (~thin).any():
                x = s.p_mean.where(~thin, pd.Series(MIDS, index=s.index))
                band(ax, x, 100 * s.gap, 100 * s.gap_lo, 100 * s.gap_hi, color, a)
        ax.set_ylim(-15, 15)
        ax.legend(fontsize=8, frameon=False, labelcolor=INK2)
    for ax in axes[1]:
        ax.set_xlabel("price of token1 (p1)")
    for ax in axes[:, 0]:
        ax.set_ylabel("realized − price (pp)")
    fig.suptitle(f"Calibration gap by price bin, {src} price (95% CI, event-clustered)", color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)








############################################################
# fig_flb_returns
############################################################
#
# Return per $1 of buying the token at its price, answer1 vs
# answer2, pooled non-up/down at E24h (a tradable anchor),
# binary and neg-risk panels, on the point-in-time mid by
# default. The zero line is break-even before costs.
#
# Used by:
#   - main (below)
############################################################

def fig_flb_returns(out, anchor="E24h", src="pit"):
    f = pd.read_csv(f"{RESULTS}/flb_returns.csv")
    f = f[(f.scope == "all_ex_updown") & (f.anchor == anchor) & (f.src == src) & (f.n >= 50)]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), sharey=True, facecolor="white")
    for ax, nr in zip(axes, ("binary", "neg_risk")):
        style_axes(ax, f"{nr} markets — buy at {anchor} ({src} price)")
        ax.axhline(0, color=BASE, linewidth=1)
        for color, tok in zip(SERIES, (1, 2)):
            s = f[(f.neg_risk_s == nr) & (f.token == tok)].sort_values("q_mean")
            band(ax, s.q_mean, 100 * s.ret, 100 * s.ret_lo, 100 * s.ret_hi, color, f"buy token{tok} (answer{tok})")
        ax.set_xlabel("price paid for the token")
        ax.set_ylim(-60, 40)
        ax.legend(fontsize=8, frameon=False, labelcolor=INK2)
    axes[0].set_ylabel("return per $1 before costs (%)")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)








############################################################
# fig_slope_trend
############################################################
#
# Calibration slope per quarter (1 = calibrated, > 1 =
# favorite-longshot bias) at L50 (mid-life, the anchor with
# the most liquid quarters) for three scopes, quarters with
# at least 300 markets, on the point-in-time mid by default.
#
# Used by:
#   - main (below)
############################################################

def fig_slope_trend(out, anchor="L50", src="pit"):
    t = pd.read_csv(f"{RESULTS}/trend.csv")
    t = t[(t.anchor == anchor) & (t.src == src) & (t.n >= 300)]
    fig, ax = plt.subplots(figsize=(10, 4.2), facecolor="white")
    style_axes(ax, f"Calibration slope b per quarter at {anchor}, {src} price (95% CI)")
    ax.axhline(1, color=BASE, linewidth=1)
    quarters = sorted(t.quarter.unique())
    pos = {q: i for i, q in enumerate(quarters)}
    for color, scope in zip(SERIES, ("all_ex_updown", "sports", "crypto_other")):
        s = t[t.scope == scope].sort_values("quarter")
        x = s.quarter.map(pos)
        band(ax, x, s.slope, s.slope - 1.96 * s.slope_se, s.slope + 1.96 * s.slope_se, color, scope)
    ax.set_xticks(range(len(quarters)))
    ax.set_xticklabels(quarters, rotation=45, fontsize=8)
    ax.set_ylabel("slope b of logit(win) on logit(price)")
    ax.legend(fontsize=8, frameon=False, labelcolor=INK2)
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)








############################################################
# fig_equity
############################################################
#
# The single out-of-sample run: cumulative PnL of $1 per
# trade, booked on resolution day, per family — the
# pre-registered execution (pre-window VWAP + measured
# half-spread) against the realistic one (the next traded
# ask at or after t), both at a 1% taker fee, plus the next
# ask without fee. From strategy_equity_exec.csv (05b).
#
# Used by:
#   - main (below)
############################################################

def fig_equity(out):
    path = f"{RESULTS}/strategy_equity_exec.csv"
    if not os.path.exists(path):
        return
    e = pd.read_csv(path, parse_dates=["day"])
    fams = list(e.family.unique())
    lines = [("pre_vwap+h (registered)", 0.01, "registered: pre-window VWAP + h, 1% fee"),
             ("next_ask", 0.01, "next traded ask, 1% fee"), ("next_ask", 0.0, "next traded ask, no fee")]
    fig, axes = plt.subplots(1, len(fams), figsize=(6.5 * len(fams), 4.2), squeeze=False, facecolor="white")
    for ax, fam in zip(axes[0], fams):
        style_axes(ax, f"{fam}: test-period equity ($1 per trade)")
        ax.axhline(0, color=BASE, linewidth=1)
        for color, (ex, fee, label) in zip(SERIES, lines):
            s = e[(e.family == fam) & (e["exec"] == ex) & (e.fee == fee)].sort_values("day")
            ax.plot(s.day, s.equity, color=color, linewidth=2, label=label)
        ax.set_ylabel("cumulative PnL ($)")
        ax.legend(fontsize=8, frameon=False, labelcolor=INK2)
        ax.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)








############################################################
# main
############################################################
#
# Draws every figure into results/.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    fig_calibration_gap(f"{RESULTS}/fig_calibration_gap.png")
    fig_flb_returns(f"{RESULTS}/fig_flb_returns.png")
    fig_slope_trend(f"{RESULTS}/fig_slope_trend.png")
    fig_equity(f"{RESULTS}/fig_equity.png")
    print("figures written to", RESULTS)








if __name__ == "__main__":
    main()
