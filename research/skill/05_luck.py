############################################################
#  [*] 05_luck — Q2: is the cross-section of wallets more
#      dispersed than chance?
#
#  Unit of observation: a wallet's position in one market
#  CLUSTER (an event, or for crypto_updown one end-minute),
#  so correlated sibling markets count once. Per unit
#  r_u = pnl_u / usd_u (units under $1 turnover dropped);
#  per wallet t = mean(r_u) / (sd(r_u)/√n), n ≥ 10 units.
#
#  The real t-distribution is compared with two nulls:
#
#    A  "entry-price" simulation — every position carried
#       into resolution is a FAIR bet at the wallet's own
#       entry VWAP: W* ~ Bernoulli(p_net), drawn with ONE
#       uniform per market shared by all wallets (comonotone
#       coupling keeps opposite sides of a market opposite),
#       pnl* = G_rt + tok1·(W* − p_net). The round-trip gain
#       G_rt (cash locked in by exits) is held fixed, so A
#       tests FORECASTING skill given the trading gains.
#    B  Fama–French bootstrap — each wallet's unit returns
#       are demeaned (zero skill imposed) and clusters are
#       resampled with shared Poisson(1) weights, so the
#       null keeps each wallet's return shape and the
#       cross-wallet correlation; the statistic is the mean
#       (on the t scale via the observed SE). B tests TOTAL
#       skill, round-trip gains included.
#
#  From per-wallet two-sided p-values (B_SIMS draws):
#  Storey π0 (λ = 0.5), and Barras–Scaillet–Wermers shares
#  of skilled / unskilled wallets π± = S±(γ) − π0·γ/2 and
#  FDR+(γ) = π0·(γ/2) / S+(γ), per activity stratum. Writes:
#
#    results/q2_luck_<uni>.csv   — per stratum × null
#    results/q2_tdist_<uni>.csv  — real vs null t histograms
############################################################


import time

import numpy as np
import pandas as pd

from skill_common import study_connect, save_csv, wm_sql

MIN_UNITS = 10
MIN_UNIT_USD = 1.0
B_SIMS = 200
STRATA = [10, 20, 50, 100, 300, 1000, 10**9]
STRATA_LABELS = ["10-19", "20-49", "50-99", "100-299", "300-999", "1000+"]
GAMMAS = [0.05, 0.10, 0.20, 0.40]
T_BINS = np.linspace(-12, 12, 97)








############################################################
# load_units
############################################################
#
# Fetches the rows of eligible units (≥ $1 turnover) of
# eligible wallets (≥ MIN_UNITS such units), ordered by
# (wid, cid) so units are contiguous runs, with the net
# position's entry VWAP p_net (long1 VWAP when net long
# token1, short1 VWAP when net short) and the round-trip
# gain g_rt = cash + p_net·tok1 computed in SQL. Returns
# densely indexed row- and unit-level numpy arrays
# (float32 per row: ~25 bytes × ~60M rows).
#
# Used by:
#   - main (below)
############################################################

def load_units(con, uni):
    a = con.execute(f"""
        WITH wm AS (SELECT * FROM {wm_sql(uni)}),
        u AS (SELECT wid, cid FROM wm GROUP BY 1, 2 HAVING sum(usd) >= {MIN_UNIT_USD}),
        okw AS (SELECT wid FROM u GROUP BY 1 HAVING count(*) >= {MIN_UNITS}),
        r AS (
            SELECT wm.wid, wm.mid, wm.cid, wm.pnl, wm.usd, wm.cash, wm.tok1,
                   least(greatest(CASE WHEN wm.tok1 > 0
                                       THEN CASE WHEN wm.shl > 0 THEN wm.pl / wm.shl ELSE 0.5 END
                                       ELSE CASE WHEN wm.sh - wm.shl > 0 THEN wm.ps / (wm.sh - wm.shl) ELSE 0.5 END
                                  END, 0), 1) AS p_net
            FROM wm JOIN okw USING (wid) SEMI JOIN u USING (wid, cid)
        )
        SELECT wid, mid, cid, pnl::FLOAT AS pnl, usd::FLOAT AS usd, tok1::FLOAT AS tok1,
               p_net::FLOAT AS p_net, (cash + p_net * tok1)::FLOAT AS g_rt
        FROM r ORDER BY wid, cid
    """).fetchnumpy()
    a = {k: np.asarray(v) for k, v in a.items()}


    # STEP 1: units are runs of equal (wid, cid)
    # ==========================================
    new_unit = np.ones(len(a["wid"]), dtype=bool)
    new_unit[1:] = (a["wid"][1:] != a["wid"][:-1]) | (a["cid"][1:] != a["cid"][:-1])
    u_of_row = np.cumsum(new_unit) - 1
    first = np.flatnonzero(new_unit)


    # STEP 2: dense wallet / cluster / market indices
    # ===============================================
    wids, w_of_unit = np.unique(a["wid"][first], return_inverse=True)
    _, c_of_unit = np.unique(a["cid"][first], return_inverse=True)
    _, m_of_row = np.unique(a["mid"], return_inverse=True)

    return dict(
        wids=wids, w_of_unit=w_of_unit.astype(np.int32), c_of_unit=c_of_unit.astype(np.int32),
        u_of_row=u_of_row.astype(np.int32), m_of_row=m_of_row.astype(np.int32),
        u_usd=np.bincount(u_of_row, weights=a["usd"]),
        u_pnl=np.bincount(u_of_row, weights=a["pnl"]),
        g_rt=a["g_rt"], tok1=a["tok1"], p_net=a["p_net"],
        rt_share=np.abs(a["g_rt"]).sum() / max(np.abs(a["pnl"]).sum(), 1e-9),
    )








############################################################
# wallet_t
############################################################
#
# Per-wallet t-statistic of unit returns r, optionally
# weighted (bootstrap weights). NaN when fewer than 3
# weighted units or zero dispersion.
#
# Used by:
#   - main, null_entry_price (below)
############################################################

def wallet_t(r, w_of_unit, n_w, wt=None):
    wt = np.ones_like(r) if wt is None else wt
    n = np.bincount(w_of_unit, weights=wt, minlength=n_w)
    s1 = np.bincount(w_of_unit, weights=wt * r, minlength=n_w)
    s2 = np.bincount(w_of_unit, weights=wt * r * r, minlength=n_w)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = s1 / n
        var = (s2 - n * mean**2) / (n - 1)
        t = mean / np.sqrt(var / n)
    t[(n < 3) | ~(var > 1e-18)] = np.nan
    return t, n








############################################################
# null_entry_price
############################################################
#
# Null A. One uniform per market per draw, shared by every
# wallet in it; each row's net position resolves in the
# wallet's favour with probability = its own entry VWAP.
# Returns per-wallet exceedance counts and the pooled null
# t histogram per stratum.
#
# Used by:
#   - main (below)
############################################################

def null_entry_price(d, t_real, stratum, seed=1):
    rng = np.random.default_rng(seed)
    n_w, n_m = len(d["wids"]), d["m_of_row"].max() + 1
    ge = np.zeros(n_w)
    ge_abs = np.zeros(n_w)
    hist = np.zeros((len(STRATA_LABELS), len(T_BINS) - 1))
    for b in range(B_SIMS):
        u = rng.random(n_m, dtype=np.float32)
        win = (u[d["m_of_row"]] < d["p_net"]).astype(np.float32)
        pnl_star = d["g_rt"] + d["tok1"] * (win - d["p_net"])
        r = np.bincount(d["u_of_row"], weights=pnl_star, minlength=len(d["u_usd"])) / d["u_usd"]
        t_null, _ = wallet_t(r, d["w_of_unit"], n_w)
        ge += t_null >= t_real
        ge_abs += np.abs(t_null) >= np.abs(t_real)
        for s in range(len(STRATA_LABELS)):
            x = t_null[stratum == s]
            hist[s] += np.histogram(np.clip(x[~np.isnan(x)], T_BINS[0], T_BINS[-1] - 1e-9), T_BINS)[0]
        if b % 50 == 0:
            print(f"    null A draw {b}", flush=True)
    return ge, ge_abs, hist








############################################################
# null_bootstrap
############################################################
#
# Null B. Unit returns demeaned per wallet; Poisson(1)
# weights per cluster shared across wallets; the statistic
# is the resampled MEAN standardized by the wallet's
# OBSERVED standard error (a percentile bootstrap of the
# mean on the t scale). The bootstrap-t itself is badly
# miscalibrated for small, skewed samples like these (a
# longshot book of −1s and rare big wins); the mean is
# first-order correct. Same outputs as null_entry_price.
#
# Used by:
#   - main (below)
############################################################

def null_bootstrap(d, r, t_real, stratum, seed=2):
    rng = np.random.default_rng(seed)
    n_w, n_c = len(d["wids"]), d["c_of_unit"].max() + 1
    n = np.bincount(d["w_of_unit"], minlength=n_w)
    mean = np.bincount(d["w_of_unit"], weights=r, minlength=n_w) / n
    e = r - mean[d["w_of_unit"]]
    with np.errstate(invalid="ignore", divide="ignore"):
        se_obs = np.sqrt(np.bincount(d["w_of_unit"], weights=e * e, minlength=n_w) / (n - 1) / n)
    ge = np.zeros(n_w)
    ge_abs = np.zeros(n_w)
    hist = np.zeros((len(STRATA_LABELS), len(T_BINS) - 1))
    for b in range(B_SIMS):
        wt = rng.poisson(1.0, n_c).astype(np.float64)[d["c_of_unit"]]
        with np.errstate(invalid="ignore", divide="ignore"):
            m_star = np.bincount(d["w_of_unit"], weights=wt * e, minlength=n_w) / np.bincount(
                d["w_of_unit"], weights=wt, minlength=n_w)
            t_null = m_star / se_obs
        ge += np.nan_to_num(t_null, nan=-np.inf) >= t_real
        ge_abs += np.abs(np.nan_to_num(t_null, nan=0.0)) >= np.abs(t_real)
        for s in range(len(STRATA_LABELS)):
            x = t_null[stratum == s]
            hist[s] += np.histogram(np.clip(x[~np.isnan(x)], T_BINS[0], T_BINS[-1] - 1e-9), T_BINS)[0]
        if b % 50 == 0:
            print(f"    null B draw {b}", flush=True)
    return ge, ge_abs, hist








############################################################
# fdr_table
############################################################
#
# Storey π0 and the BSW skilled / unskilled shares for one
# stratum under one null, plus the plain "share of |t| > 2"
# comparison (real vs the null's pooled share) and the
# cross-sectional mean / SD of t, real vs null (t clipped to
# the histogram range ±12 for both, so they compare).
#
# Used by:
#   - main (below)
############################################################

def fdr_table(t_real, ge, ge_abs, hist_s, uni, null, label):
    p_two = (1 + ge_abs) / (1 + B_SIMS)
    p_one = (1 + ge) / (1 + B_SIMS)
    n = len(t_real)
    pi0 = min(1.0, (p_two > 0.5).mean() / 0.5)
    centers = (T_BINS[:-1] + T_BINS[1:]) / 2
    null_gt2 = hist_s[centers > 2].sum() / hist_s.sum()
    null_lt2 = hist_s[centers < -2].sum() / hist_s.sum()
    dens = hist_s / hist_s.sum()
    null_mean = (dens * centers).sum()
    t_clip = np.clip(t_real, T_BINS[0], T_BINS[-1])
    row = dict(universe=uni, null=null, stratum=label, wallets=n, pi0=pi0,
               real_share_t_gt2=(t_real > 2).mean(), null_share_t_gt2=null_gt2,
               real_share_t_lt_m2=(t_real < -2).mean(), null_share_t_lt_m2=null_lt2,
               sd_t_real=t_clip.std(), sd_t_null=np.sqrt((dens * (centers - null_mean) ** 2).sum()),
               mean_t_real=t_clip.mean(), mean_t_null=null_mean,
               median_t=np.median(t_real), share_p1_lt_01=(p_one < 0.01).mean())
    for g in GAMMAS:
        s_pos = ((p_two < g) & (t_real > 0)).mean()
        s_neg = ((p_two < g) & (t_real < 0)).mean()
        row[f"pi_plus_{g}"] = s_pos - pi0 * g / 2
        row[f"pi_minus_{g}"] = s_neg - pi0 * g / 2
        row[f"fdr_plus_{g}"] = min(1.0, pi0 * g / 2 / s_pos) if s_pos > 0 else np.nan
    return row








############################################################
# main
############################################################
#
# Per universe: units → real t → both nulls → per-stratum
# FDR table and t histograms.
#
# Used by:
#   - manual runs (Q2 of FINDINGS.md)
############################################################

def main():
    con = study_connect()
    for uni in ("rest", "updown"):
        t0 = time.time()
        d = load_units(con, uni)
        n_w = len(d["wids"])
        if n_w < 1000:
            print(f"{uni}: only {n_w} eligible wallets, skipped")
            continue
        r = d["u_pnl"] / d["u_usd"]
        t_real, n_units = wallet_t(r, d["w_of_unit"], n_w)
        stratum = np.searchsorted(STRATA, n_units, side="right") - 1
        print(f"{uni}: {n_w} wallets, {len(r)} units, {len(d['u_of_row'])} rows, round-trip share of |pnl| "
              f"{d['rt_share']:.3f} [{time.time() - t0:.0f}s]", flush=True)

        ga, ga_abs, ha = null_entry_price(d, t_real, stratum)
        print(f"  null A done [{time.time() - t0:.0f}s]", flush=True)
        gb, gb_abs, hb = null_bootstrap(d, r, t_real, stratum)
        print(f"  null B done [{time.time() - t0:.0f}s]", flush=True)

        rows, hists = [], []
        valid = ~np.isnan(t_real)
        for s, label in enumerate(STRATA_LABELS + ["all"]):
            m = valid & ((stratum == s) if label != "all" else True)
            if m.sum() < 50:
                continue
            for null, ge, ge_abs, h in (("A_entry_price", ga, ga_abs, ha), ("B_bootstrap", gb, gb_abs, hb)):
                hs = h[s] if label != "all" else h.sum(0)
                rows.append(fdr_table(t_real[m], ge[m], ge_abs[m], hs, uni, null, label))
                hists.append(pd.DataFrame({"universe": uni, "null": null, "stratum": label,
                                           "t_lo": T_BINS[:-1], "t_hi": T_BINS[1:], "null_density": hs / hs.sum()}))
            real_h = np.histogram(np.clip(t_real[m], T_BINS[0], T_BINS[-1] - 1e-9), T_BINS)[0]
            hists.append(pd.DataFrame({"universe": uni, "null": "real", "stratum": label,
                                       "t_lo": T_BINS[:-1], "t_hi": T_BINS[1:], "null_density": real_h / real_h.sum()}))
        save_csv(pd.DataFrame(rows), f"q2_luck_{uni}")
        save_csv(pd.concat(hists).rename(columns={"null_density": "density"}), f"q2_tdist_{uni}", show=3)
        del d








if __name__ == "__main__":
    main()
