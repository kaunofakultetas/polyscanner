############################################################
#  [*] wf_lib — candidate skill scores and the out-of-sample
#      evaluation machinery of the walk-forward (Q3–Q6)
#
#  Scores are pure functions of the per-wallet sufficient
#  statistics 06a_windows.py writes (cache/wf/prior_*), so
#  the production system can compute exactly the same thing
#  from running sums. Evaluation helpers take a wallet →
#  group assignment and a next-window (wallet, cluster)
#  table, and return pooled ROI / edge / PnL per group with
#  95% CIs from a bootstrap over market clusters.
#
#  Cluster bootstrap on blocks: every cluster id is hashed
#  into one of N_BLOCKS fixed random blocks (the same block
#  in every window, so an event spanning windows is always
#  resampled as one); blocks get Poisson(1) weights. Blocks
#  of whole independent clusters give the same variance of a
#  total as resampling clusters, with tiny matrices.
#
#  Used by:
#    06b_walkforward.py, 07_mm.py, 08_category.py, 09_export.py
############################################################


import warnings

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from skill_common import CACHE

WF_DIR = f"{CACHE}/wf"
N_BLOCKS = 2000
N_BOOT = 400
EB_STRATA = [0, 1e3, 1e4, 1e5, 1e6, np.inf]

# The scan: every score evaluated below (FINDINGS.md quotes
# this count for the multiple-testing caveat)
SCORES = [
    "pnl", "roi", "roi_buy", "winrate", "edge_usd", "edge_sh", "log_edge", "z_edge",
    "tstat_eq", "tstat_roi", "tstat_edge", "tstat_roi_g", "eb_roi", "eb_edge", "eb_edge_z",
    "eb_roi_365", "eb_roi_90", "eb_edge_365",
    "pv_roi_1k", "pv_roi_10k", "pv_roi_100k", "pv_edge_10k", "sig_skill", "maker_roi", "taker_roi", "eb_taker_roi",
]








############################################################
# block_of
############################################################
#
# Fixed pseudo-random block of each cluster id (Knuth
# multiplicative hash — reproducible, no state).
#
# Used by:
#   - load_next (below) — the `blk` column group_sums reads
############################################################

def block_of(cid):
    return ((np.asarray(cid).astype(np.uint64) * np.uint64(2654435761)) % np.uint64(4294967296) % np.uint64(N_BLOCKS)).astype(np.int64)








############################################################
# load_prior
############################################################
#
# One window's prior table: one row per wallet, the
# sufficient statistics as of the window start. The sums
# are stored as FLOAT and widened to float64 here, before
# any variance arithmetic (PP − 2x·PU + x²·UU cancels).
#
# Used by:
#   - 06b_walkforward.py, 07_mm.py, 08_category.py,
#     09_export.py
############################################################

def load_prior(uni, k):
    p = pd.read_parquet(f"{WF_DIR}/prior_{uni}_{k}.parquet")
    return p.astype({c: "float64" for c in p.columns if p[c].dtype == np.float32})








############################################################
# load_next
############################################################
#
# One window's decision-time outcome table (fills made
# inside the window, valued at resolution): one row per
# (wallet, cluster, category) with n_mkts, turnover, PnL,
# maker legs, edge numerator, round-trip gain and c_cost,
# the capital of the net positions carried into resolution
# (per market |tok1| × the entry price of the side held),
# so carried ROI = (pnl − g_rt) / c_cost is what a copier of
# the final positions would have earned at the wallet's own
# prices. Adds `blk`, the bootstrap block of the cluster.
#
# Used by:
#   - 06b_walkforward.py, 07_mm.py, 08_category.py
############################################################

def load_next(uni, k):
    nx = pd.read_parquet(f"{WF_DIR}/next_{uni}_{k}.parquet")
    nx = nx.astype({c: "float64" for c in nx.columns if nx[c].dtype == np.float32})
    nx["blk"] = block_of(nx.cid.values)
    return nx








############################################################
# load_rnext
############################################################
#
# One window's resolution-window outcome (robustness): one
# row per wallet — lifetime PnL of the markets whose last
# trade falls inside the window — indexed by wid, with roi
# and edge ratios.
#
# Used by:
#   - 06b_walkforward.robustness_rnext
############################################################

def load_rnext(uni, k):
    o = pd.read_parquet(f"{WF_DIR}/rnext_{uni}_{k}.parquet").set_index("wid")
    o["roi"] = o.pnl / o.usd
    o["edge"] = o.e_usd / o.usd
    return o








############################################################
# fit_normal_normal
############################################################
#
# Marginal ML of x_i ~ N(μ, τ² + v_i): μ profiled out as the
# 1/(τ²+v)-weighted mean, log τ² searched on [1e-10,
# 10·Var(x)]. Returns (μ, τ²).
#
# Used by:
#   - eb_shrink (below), 08_category.hier_shrink
############################################################

def fit_normal_normal(x, v):
    def nll(lt):
        t2 = np.exp(lt)
        w = 1 / (t2 + v)
        mu = (w * x).sum() / w.sum()
        return 0.5 * (np.log(t2 + v).sum() + (w * (x - mu) ** 2).sum())
    r = minimize_scalar(nll, bounds=(np.log(1e-10), np.log(max(np.var(x), 1e-9) * 10)), method="bounded")
    t2 = float(np.exp(r.x))
    w = 1 / (t2 + v)
    return float((w * x).sum() / w.sum()), t2








############################################################
# eb_shrink
############################################################
#
# Normal–normal empirical Bayes: x_i | θ_i ~ N(θ_i, v_i),
# θ_i ~ N(μ_s, τ²_s) within strata s of prior turnover.
# (μ, τ²) by marginal maximum likelihood, x ~ N(μ, τ² + v),
# on x winsorized at 0.5/99.5% (profile likelihood in
# log τ², bounded 1-D search). Unlike DerSimonian–Laird's
# 1/v weights, the ML weights 1/(τ² + v) are capped at 1/τ²,
# so wallets whose variance estimate is tiny by chance
# cannot inflate τ². Returns the posterior means and the
# per-stratum (μ, τ²) table (quoted in the production spec);
# with want_sd also the posterior sd √(τ²v/(τ²+v)) (mean /
# sd ranks by confidence that the true edge is positive).
#
# Used by:
#   - compute_scores (below), 08_category.py
############################################################

def eb_shrink(x, v, strat_val, name="eb", want_sd=False):
    x = np.asarray(x, dtype=float)
    v = np.maximum(np.asarray(v, dtype=float), 1e-8)
    s = np.searchsorted(EB_STRATA, np.asarray(strat_val, dtype=float), side="right") - 1
    out = np.full(len(x), np.nan)
    sd = np.full(len(x), np.nan)
    params = []
    for g in range(len(EB_STRATA) - 1):
        m = (s == g) & np.isfinite(x) & np.isfinite(v)
        if m.sum() < 30:
            continue
        xs, vs = x[m], v[m]
        lo, hi = np.quantile(xs, [0.005, 0.995])
        xw = np.clip(xs, lo, hi)
        mu, tau2 = fit_normal_normal(xw, vs)
        out[m] = mu + tau2 / (tau2 + vs) * (xs - mu)
        sd[m] = np.sqrt(tau2 * vs / (tau2 + vs))
        params.append(dict(score=name, stratum_lo=EB_STRATA[g], stratum_hi=EB_STRATA[g + 1],
                           n=int(m.sum()), mu=mu, tau2=tau2, tau=np.sqrt(tau2), median_v=np.median(vs)))
    if want_sd:
        return out, sd, params
    return out, params








############################################################
# ratio_variance
############################################################
#
# Cluster-robust sampling variance of a ratio estimator
# x = Σp_u / Σv_u over n units, from the unit moments
# PP = Σp², PU = Σp·v, UU = Σv²:
#
#   v_own  = (PP − 2x·PU + x²·UU) / U² · n/(n−1)
#   v_pool = σ²_pool · UU / U²   (σ²_pool = median per-
#            dollar² residual variance of wallets with ≥ 5
#            units in the same turnover stratum)
#   v      = (n·v_own + K·v_pool) / (n + K),  K = 5
#
# so one-unit wallets fall back to the pooled variance.
# Callers floor it with the fair-price model variance (VE /
# VP of the prior table): with binary payoffs a short lucky
# streak has v_own ≈ 0, which alone would switch shrinkage
# off exactly for the luckiest small wallets.
#
# Used by:
#   - compute_scores (below), 08_category.py
############################################################

def ratio_variance(x, n, U, PP, PU, UU, strat_val, K=5):
    x, n, U = np.asarray(x, float), np.asarray(n, float), np.asarray(U, float)
    resid = np.maximum(np.asarray(PP) - 2 * x * np.asarray(PU) + x * x * np.asarray(UU), 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        v_own = resid / U**2 * n / np.maximum(n - 1, 1e-9)
        s2 = resid / np.asarray(UU)
    s = np.searchsorted(EB_STRATA, np.asarray(strat_val, dtype=float), side="right") - 1
    v_pool = np.full(len(x), np.nan)
    for g in range(len(EB_STRATA) - 1):
        m = s == g
        ok = m & (n >= 5) & np.isfinite(s2)
        pool = np.median(s2[ok]) if ok.sum() >= 30 else np.nanmedian(s2[n >= 5])
        v_pool[m] = pool * np.asarray(UU)[m] / U[m] ** 2
    v_own = np.where(n >= 2, v_own, 0)
    return (n * v_own + K * v_pool) / (n + K)








############################################################
# compute_scores
############################################################
#
# Every candidate score of SCORES from one prior table
# (column names as written by 06a_windows.build_prior).
# Returns (scores DataFrame indexed like `p`, EB params).
#
# Used by:
#   - 06b_walkforward.py, 07_mm.py, 09_export.py
############################################################

def compute_scores(p):
    sc = pd.DataFrame(index=p.index)
    U = p.U.values
    with np.errstate(invalid="ignore", divide="ignore"):


        # STEP 1: raw point estimates
        # ===========================
        sc["pnl"] = p.P
        sc["roi"] = p.P / p.U
        sc["roi_buy"] = np.where(p.usd_buy > 0, p.P / p.usd_buy, np.nan)
        sc["winrate"] = np.where(p.n_decided > 0, p.wins / p.n_decided, np.nan)
        sc["edge_usd"] = p.E / p.U
        sc["edge_sh"] = np.where(p.SH > 0, p.P / p.SH, np.nan)
        sc["log_edge"] = np.where(p.SH > 0, p.ELOG / p.SH, np.nan)
        sc["z_edge"] = np.where(p.SH > 0, p.EZ / p.SH, np.nan)
        mean_r = p.R1 / p.n_r
        var_r = (p.R2 - p.n_r * mean_r**2) / (p.n_r - 1)
        sc["tstat_eq"] = np.where((p.n_r >= 3) & (var_r > 0), mean_r / np.sqrt(var_r / p.n_r), np.nan)
        for v0, name in ((1e3, "1k"), (1e4, "10k"), (1e5, "100k")):
            sc[f"pv_roi_{name}"] = p.P / (p.U + v0)
        sc["pv_edge_10k"] = p.E / (p.U + 1e4)
        sc["sig_skill"] = p.PC / (p.U + 1e5)
        sc["maker_roi"] = np.where(p.usd_mk > 0, p.pnl_mk / p.usd_mk, np.nan)
        u_tk = p.U - p.usd_mk
        sc["taker_roi"] = np.where(u_tk > 0, (p.P - p.pnl_mk) / u_tk, np.nan)


        # STEP 2: variances — the empirical cluster-robust
        # blend, floored by the fair-price MODEL variance
        # (VP / U² for ROI, VE / U² for edge) so a lucky
        # streak of binary outcomes cannot fake precision
        # =================================================
        params = []
        v_roi = np.maximum(ratio_variance(sc.roi, p.n_units, U, p.PP, p.PU, p.UU, U), p.VP / p.U**2)
        v_edge = np.maximum(ratio_variance(sc.edge_usd, p.n_units, U, p.EE, p.EU, p.UU, U), p.VE / p.U**2)
        sc["tstat_roi"] = sc.roi / np.sqrt(v_roi)
        sc["tstat_edge"] = sc.edge_usd / np.sqrt(v_edge)
        sc["tstat_roi_g"] = sc.tstat_roi.where(sc.edge_usd > 0)


        # STEP 3: empirical-Bayes shrinkage
        # =================================
        sc["eb_roi"], pr = eb_shrink(sc.roi, v_roi, U, "eb_roi")
        params += pr
        sc["eb_edge"], sd, pr = eb_shrink(sc.edge_usd, v_edge, U, "eb_edge", want_sd=True)
        sc["eb_edge_z"] = sc.eb_edge / sd
        params += pr
        for h in ("365", "90"):
            x = p[f"P{h}"] / p[f"U{h}"]
            v = ratio_variance(x, p[f"N{h}"], p[f"U{h}"], p[f"PP{h}"], p[f"PU{h}"], p[f"UU{h}"], p[f"U{h}"])
            v = np.maximum(v, p[f"VP{h}"] / p[f"U{h}"] ** 2)
            sc[f"eb_roi_{h}"], pr = eb_shrink(x, v, p[f"U{h}"], f"eb_roi_{h}")
            params += pr
        x = p.E365 / p.U365
        v = np.maximum(v_edge * (p.UU365 / p.U365**2) / (p.UU / p.U**2), p.VE365 / p.U365**2)
        sc["eb_edge_365"], pr = eb_shrink(x, v, p.U365, "eb_edge_365")
        params += pr
        tk_share = np.clip(u_tk / p.U, 1e-3, 1)
        sc["eb_taker_roi"], pr = eb_shrink(sc.taker_roi, v_roi / tk_share, u_tk, "eb_taker_roi")
        params += pr
    return sc, params








############################################################
# wallet_outcomes
############################################################
#
# Per-wallet next-window totals from a next table: markets,
# units (clusters), turnover, PnL, maker PnL, edge, round-
# trip gain; with roi / edge / maker & taker ROI ratios.
#
# Used by:
#   - 06b_walkforward.py, 07_mm.py, 08_category.py
############################################################

def wallet_outcomes(nx):
    g = nx.groupby("wid")
    o = pd.DataFrame({
        "n_mkts": g.n_mkts.sum(), "n_units": g.cid.nunique(), "usd": g.usd.sum(), "pnl": g.pnl.sum(),
        "pnl_mk": g.pnl_mk.sum(), "usd_mk": g.usd_mk.sum(), "e_usd": g.e_usd.sum(), "g_rt": g.g_rt.sum(),
        "c_cost": g.c_cost.sum(),
    })
    o["roi"] = o.pnl / o.usd
    o["edge"] = o.e_usd / o.usd
    return o








############################################################
# group_sums
############################################################
#
# Per (group, block) sums of next-window pnl, usd, e_usd,
# round-trip gain, the maker legs and carried capital for a
# wallet → group map (wallets missing from the map are in
# no group; the map is gathered through a dense wid array —
# pandas reindex over ~10M rows is 20× slower). Matrices
# are (n_groups × N_BLOCKS); summing them over windows
# pools windows with shared blocks.
#
# Used by:
#   - 06b_walkforward.py, 07_mm.py, 08_category.py
############################################################

def group_sums(nx, group_of_wid, n_groups):
    cols = ("pnl", "usd", "e_usd", "g_rt", "pnl_mk", "usd_mk", "c_cost")
    if len(nx) == 0 or len(group_of_wid) == 0:
        return {c: np.zeros((n_groups, N_BLOCKS)) for c in cols}
    dense = np.full(max(int(nx.wid.max()), int(group_of_wid.index.max())) + 1, -1, dtype=np.int64)
    dense[group_of_wid.index.values] = group_of_wid.values
    g = dense[nx.wid.values]
    ok = g >= 0
    idx = g[ok] * N_BLOCKS + nx.blk.values[ok]
    return {c: np.bincount(idx, weights=nx[c].values[ok], minlength=n_groups * N_BLOCKS).reshape(n_groups, N_BLOCKS)
            for c in cols}








############################################################
# boot_groups
############################################################
#
# Point estimates and 95% CIs per group from group_sums
# matrices: Σpnl, pooled ROI = Σpnl/Σusd, pooled edge =
# Σe_usd/Σusd, and the spread (last group − first group) of
# ROI and edge, all under the same Poisson block weights;
# plus point estimates of the carried (non-round-trip) PnL
# and of the maker / taker ROI split.
#
# Used by:
#   - 06b_walkforward.py, 07_mm.py, 08_category.py
############################################################

def boot_groups(sums, seed=3):
    rng = np.random.default_rng(seed)
    w = rng.poisson(1.0, (N_BOOT, N_BLOCKS)).astype(float)
    P, U, E = sums["pnl"] @ w.T, sums["usd"] @ w.T, sums["e_usd"] @ w.T
    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        roi_b, edge_b = P / U, E / U
        pt = dict(pnl=sums["pnl"].sum(1), usd=sums["usd"].sum(1), g_rt=sums["g_rt"].sum(1))
        pt["roi"] = pt["pnl"] / pt["usd"]
        pt["edge"] = sums["e_usd"].sum(1) / pt["usd"]
        q = lambda a: (np.nanquantile(a, 0.025, axis=-1), np.nanquantile(a, 0.975, axis=-1))
        res = pd.DataFrame({
            "usd": pt["usd"], "pnl": pt["pnl"], "pnl_lo": q(P)[0], "pnl_hi": q(P)[1],
            "roi": pt["roi"], "roi_lo": q(roi_b)[0], "roi_hi": q(roi_b)[1],
            "edge": pt["edge"], "edge_lo": q(edge_b)[0], "edge_hi": q(edge_b)[1],
            "carried_pnl": pt["pnl"] - pt["g_rt"],
            "carried_roi": (pt["pnl"] - pt["g_rt"]) / sums["c_cost"].sum(1),
            "maker_share": sums["usd_mk"].sum(1) / pt["usd"],
            "maker_roi": sums["pnl_mk"].sum(1) / sums["usd_mk"].sum(1),
            "taker_roi": (pt["pnl"] - sums["pnl_mk"].sum(1)) / (pt["usd"] - sums["usd_mk"].sum(1)),
        })
        spread = dict(
            roi_spread=pt["roi"][-1] - pt["roi"][0],
            roi_spread_lo=q(roi_b[-1] - roi_b[0])[0], roi_spread_hi=q(roi_b[-1] - roi_b[0])[1],
            edge_spread=pt["edge"][-1] - pt["edge"][0],
            edge_spread_lo=q(edge_b[-1] - edge_b[0])[0], edge_spread_hi=q(edge_b[-1] - edge_b[0])[1],
        )
    return res, spread
