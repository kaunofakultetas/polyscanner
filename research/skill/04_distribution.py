############################################################
#  [*] 04_distribution — Q1: who wins, who loses, who funds whom
#
#  Wallet-level outcomes on RESOLVED, non-straddling markets
#  (03_wm.py's lifetime rows via wm_sql), crypto_updown and
#  the rest never pooled. Writes to results/:
#
#    q1_summary.csv        — per universe: wallets, share
#                            profitable (a census, no CI —
#                            see main), PnL quantiles, pooled
#                            ROI (cluster-bootstrap CI), the
#                            ROI denominators compared
#    q1_tiers_<dim>.csv    — "who funds whom": net PnL, ROI
#                            and share profitable per tier of
#                            volume / #markets / maker share /
#                            cohort (first-fill date), with
#                            95% CIs from a bootstrap over
#                            market clusters
#    q1_lorenz.csv         — Lorenz curves of profits (among
#                            winners) and losses (among
#                            losers) + volume
#    q1_concentration.csv  — Gini and top-k shares
#    q1_category.csv       — the same headline per category
#                            of the rest universe
#
#  ROI denominators: `usd` (turnover, every fill of the
#  wallet) is the primary one — it is defined for every
#  wallet, including split-and-sell shorts and pure makers
#  whose BUY notional is ~0; `usd_buy` (the brief's default,
#  money put in) is reported beside it.
############################################################


import numpy as np
import pandas as pd

from skill_common import study_connect, save_csv, cluster_bootstrap_ci, wm_sql

VOL_TIERS = [0, 100, 1_000, 10_000, 100_000, 1_000_000, 10_000_000, np.inf]
VOL_LABELS = ["<$100", "$100-1k", "$1k-10k", "$10k-100k", "$100k-1M", "$1M-10M", ">$10M"]
MKT_TIERS = [0, 2, 5, 10, 30, 100, 300, 1000, np.inf]
MKT_LABELS = ["1", "2-4", "5-9", "10-29", "30-99", "100-299", "300-999", "1000+"]
MAKER_TIERS = [-0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 1.01]
MAKER_LABELS = ["<5%", "5-25%", "25-50%", "50-75%", "75-95%", ">95%"]
COHORT_TIERS = [0, 1704067200, 1735689600, 1751328000, 1767225600, np.inf]
COHORT_LABELS = ["<=2023", "2024", "2025H1", "2025H2", "2026"]
CATEGORIES = ["sports", "politics", "crypto_other", "economics", "weather", "culture", "other", "crypto_updown"]
N_BOOT = 300








############################################################
# wallet_table
############################################################
#
# One row per wallet of the universe: #markets, #clusters,
# turnover, buy notional, maker notional, PnL (all and
# maker-only), #winning markets, first/last fill.
#
# Used by:
#   - main (below)
############################################################

def wallet_table(con, uni):
    return con.execute(f"""
        SELECT wid, count(*) AS n_mkts, count(DISTINCT cid) AS n_clusters,
               sum(usd) AS usd, sum(usd_buy) AS usd_buy, sum(usd_mk) AS usd_mk,
               sum(pnl) AS pnl, sum(pnl_mk) AS pnl_mk,
               count(*) FILTER (WHERE pnl > 0) AS n_win,
               min(t_first) AS t_first, max(t_last) AS t_last
        FROM {wm_sql(uni)}
        GROUP BY wid
    """).df()








############################################################
# tier_table
############################################################
#
# "Who funds whom" along one wallet dimension: per tier the
# wallet count, share profitable, Σ turnover, Σ PnL, pooled
# ROI (Σpnl/Σusd) and maker share, with 95% CIs of Σ PnL and
# ROI from a Poisson bootstrap over market clusters (the
# tier's per-cluster sums are resampled jointly for all
# tiers, so the tiers stay a closed system in every draw).
#
# Used by:
#   - main (below)
############################################################

def tier_table(wal, rows, col, edges, labels, uni, name):
    tier_of_wallet = pd.cut(wal[col].fillna(0), edges, labels=False, right=False)
    tier_arr = np.zeros(wal.wid.max() + 1, dtype=np.int64)
    tier_arr[wal.wid.values] = tier_of_wallet.values
    t_row = tier_arr[rows["wid"]]
    n_t, n_c = len(labels), rows["cid"].max() + 1

    sums_p = np.bincount(t_row * n_c + rows["cid"], weights=rows["pnl"], minlength=n_t * n_c).reshape(n_t, n_c)
    sums_u = np.bincount(t_row * n_c + rows["cid"], weights=rows["usd"], minlength=n_t * n_c).reshape(n_t, n_c)
    rng = np.random.default_rng(5)
    bp, br = [], []
    for _ in range(N_BOOT // 50):
        w = rng.poisson(1.0, (50, n_c)).astype(np.float32)
        p, u = sums_p @ w.T, sums_u @ w.T
        bp.append(p)
        br.append(p / np.maximum(u, 1e-9))
    bp, br = np.hstack(bp), np.hstack(br)

    g = wal.assign(tier=tier_of_wallet).groupby("tier")
    out = pd.DataFrame({
        "universe": uni, "dim": col, "tier": labels,
        "wallets": g.size().reindex(range(n_t)).values,
        "share_profitable": g.apply(lambda d: (d.pnl > 0).mean()).reindex(range(n_t)).values,
        "usd_bn": g.usd.sum().reindex(range(n_t)).values / 1e9,
        "pnl_m": sums_p.sum(1) / 1e6,
        "pnl_lo_m": np.quantile(bp, 0.025, axis=1) / 1e6,
        "pnl_hi_m": np.quantile(bp, 0.975, axis=1) / 1e6,
        "roi": sums_p.sum(1) / np.maximum(sums_u.sum(1), 1e-9),
        "roi_lo": np.quantile(br, 0.025, axis=1),
        "roi_hi": np.quantile(br, 0.975, axis=1),
        "maker_share": (g.usd_mk.sum() / g.usd.sum()).reindex(range(n_t)).values,
        "median_pnl": g.pnl.median().reindex(range(n_t)).values,
    })
    save_csv(out, f"q1_tiers_{name}_{uni}")
    return out








############################################################
# lorenz_and_gini
############################################################
#
# Lorenz curve (200 points) and Gini of a nonnegative
# vector, plus the shares held by the top 0.1% / 1% / 10%
# of holders and by the top 10 / 100 / 1000 wallets.
#
# Used by:
#   - main (below)
############################################################

def lorenz_and_gini(x, what, uni):
    x = np.sort(np.asarray(x, dtype=float))
    n, total = len(x), x.sum()
    cum = np.cumsum(x) / total
    gini = 1 - 2 * np.sum(cum - x / total / 2) / n
    grid = np.linspace(0, 1, 201)
    idx = np.clip((grid * n).astype(int) - 1, 0, n - 1)
    curve = pd.DataFrame({"universe": uni, "what": what, "pop_share": grid, "value_share": np.where(grid == 0, 0, cum[idx])})
    desc = x[::-1]
    top = {f"top{p}pct": desc[: max(1, int(n * p / 100))].sum() / total for p in (0.1, 1, 10)}
    top.update({f"top{k}": desc[:k].sum() / total for k in (10, 100, 1000)})
    return curve, dict(universe=uni, what=what, n=n, total_m=total / 1e6, gini=gini, **top)








############################################################
# main
############################################################
#
# Per universe: wallet table → summary with bootstrap CI →
# tier tables → Lorenz/Gini; then the per-category
# headline of the rest universe.
#
# Used by:
#   - manual runs (Q1 of FINDINGS.md)
############################################################

def main():
    con = study_connect()
    summaries, curves, conc = [], [], []

    for uni in ("rest", "updown"):


        # STEP 1: the wallet table and the row arrays the
        # bootstraps resample
        # ===============================================
        wal = wallet_table(con, uni)
        if len(wal) < 1000:
            print(f"{uni}: only {len(wal)} wallets, skipped")
            continue
        rows = con.execute(f"SELECT wid, cid, pnl, usd FROM {wm_sql(uni)}").df()
        rows = {c: rows[c].values for c in rows.columns}
        _, rows["cid"] = np.unique(rows["cid"], return_inverse=True)


        # STEP 2: headline summary. The share profitable is a
        # census of realized PnL and gets no CI: a cluster
        # bootstrap of "share of wallets with Σ > 0" is biased
        # (dropping a cluster flips a longshot winner far more
        # often than a many-small-losses loser); how much of it
        # is luck is Q2's question (05_luck.py)
        # =====================================================
        roi_all = cluster_bootstrap_ci(rows["pnl"], rows["cid"], den=rows["usd"], n_boot=N_BOOT)
        big = wal[wal.usd >= 1000]
        q = wal.pnl.quantile([0.01, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99]).values
        wal_roi = wal.pnl / wal.usd
        summaries.append(dict(
            universe=uni, wallets=len(wal), usd_bn=wal.usd.sum() / 1e9, pnl_sum_m=wal.pnl.sum() / 1e6,
            share_profitable=(wal.pnl > 0).mean(), share_pnl_zero=(wal.pnl.abs() < 0.005).mean(),
            share_profitable_vol1k=(big.pnl > 0).mean(), wallets_vol1k=len(big),
            share_pnl_gt_1k=(wal.pnl > 1000).mean(), share_pnl_lt_minus_1k=(wal.pnl < -1000).mean(),
            gross_profit_m=wal.pnl.clip(lower=0).sum() / 1e6, gross_loss_m=wal.pnl.clip(upper=0).sum() / 1e6,
            pnl_q01=q[0], pnl_q10=q[1], pnl_q25=q[2], pnl_median=q[3], pnl_q75=q[4], pnl_q90=q[5], pnl_q99=q[6],
            roi_median=wal_roi.median(), roi_median_vol1k=(big.pnl / big.usd).median(),
            roi_buy_median=(wal.pnl / wal.usd_buy.where(wal.usd_buy > 0)).median(),
            pooled_roi=roi_all[0], pooled_roi_lo=roi_all[1], pooled_roi_hi=roi_all[2],
            share_no_buy=(wal.usd_buy <= 0).mean(),
            median_markets=wal.n_mkts.median(), maker_share=wal.usd_mk.sum() / wal.usd.sum(),
        ))


        # STEP 3: who funds whom — tiers along four wallet
        # dimensions
        # ================================================
        wal["maker_frac"] = wal.usd_mk / wal.usd
        tier_table(wal, rows, "usd", VOL_TIERS, VOL_LABELS, uni, "volume")
        tier_table(wal, rows, "n_mkts", MKT_TIERS, MKT_LABELS, uni, "markets")
        tier_table(wal, rows, "maker_frac", MAKER_TIERS, MAKER_LABELS, uni, "maker")
        tier_table(wal, rows, "t_first", COHORT_TIERS, COHORT_LABELS, uni, "cohort")


        # STEP 4: concentration of profits, losses, volume
        # ================================================
        for what, x in (("profits", wal.pnl[wal.pnl > 0]), ("losses", -wal.pnl[wal.pnl < 0]), ("volume", wal.usd)):
            c, s = lorenz_and_gini(x, what, uni)
            curves.append(c)
            conc.append(s)
        del rows

    save_csv(pd.DataFrame(summaries), "q1_summary")
    save_csv(pd.concat(curves), "q1_lorenz", show=5)
    save_csv(pd.DataFrame(conc), "q1_concentration")


    # STEP 5: per-category headline inside the rest universe
    # (a wallet counts once per category it traded)
    # ======================================================
    cat = con.execute(f"""
        WITH w AS (
            SELECT cat, wid, sum(pnl) AS pnl, sum(usd) AS usd, sum(usd_mk) AS usd_mk, count(*) AS n_mkts
            FROM {wm_sql("rest")} GROUP BY 1, 2
        )
        SELECT cat, count(*) AS wallets, avg((pnl > 0)::INT) AS share_profitable,
               sum(usd) / 1e9 AS usd_bn, sum(pnl) / 1e6 AS pnl_sum_m,
               sum(pnl) FILTER (WHERE pnl > 0) / 1e6 AS gross_profit_m,
               sum(usd_mk) / sum(usd) AS maker_share,
               sum(pnl) FILTER (WHERE usd >= 1e6) / 1e6 AS pnl_whales_m,
               sum(pnl) FILTER (WHERE usd < 1e4) / 1e6 AS pnl_small_m,
               median(n_mkts) AS median_markets
        FROM w GROUP BY 1 ORDER BY usd_bn DESC
    """).df()
    cat["category"] = [CATEGORIES[c] for c in cat.cat]
    save_csv(cat.drop(columns="cat"), "q1_category")








if __name__ == "__main__":
    main()
