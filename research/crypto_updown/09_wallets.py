############################################################
#  [*] 09_wallets — who trades the up/down markets?
#
#  Q4 of the study. Wallet-level accounting (every row of a
#  wallet is its own fill, so nothing is double counted per
#  wallet; the market-wide total of wallet volume is twice
#  the matched notional). Three aggregates:
#
#    cache/wallet_ph.parquet    wallet_market ⋈ the mapped
#        markets per (address, period, horizon): markets,
#        trades, volume, maker volume, PnL on resolved
#        markets = Σ cash + win1·Σ tok1
#    cache/wallet_role.parquet  the fill cache per (address,
#        maker, period, horizon): volume, PnL, and when in
#        the window the volume trades (pre-open / first 90%
#        / last 10% / after the end) and at what prices
#        (share of volume at p1 ≤ 0.1 or ≥ 0.9)
#    cache/wallet_fees.parquet  per (address, period, horizon):
#        taker notional and the taker fee it would have paid
#        under the dated fee schedule of 11_fees (a model —
#        the tape has no fee column; maker rebates unknown)
#    cache/wallet_pickoff.parquet  per address: taker volume
#        1…10 s after an FV jump (07_latency events) in the
#        jump direction — stale-quote pick-offs
#
#  then concentration, the top wallets (PnL with a day-
#  clustered bootstrap CI over their markets), PnL by
#  volume rank and the maker-vs-taker split. PnL is GROSS
#  of taker fees and maker rebates (not on the tape).
#
#  Outputs: results/q4_concentration.csv, q4_top_wallets.csv,
#  q4_rank_buckets.csv, q4_role_pnl.csv, q4_pickoff.csv,
#  q4_style_profile.csv
############################################################


import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (CACHE, FILLS, MARKETS_PATH, RESULTS, TEST_END, TRAIN_END,  # noqa: E402
                           cluster_bootstrap, fee_schedule, fee_sql, study_connect)

TOP_N = 50
RANKS = [(1, 10), (11, 100), (101, 1000), (1001, 10000), (10001, 10**9)]








############################################################
# build_aggregates
############################################################
#
# The three cached aggregates (skipped when present; each
# is one scan of its source).
#
# Used by:
#   - main (below)
############################################################

def build_aggregates(con):
    mk_sql = f"""SELECT mk, condition_id, horizon, horizon_s, start_epoch, end_epoch, win1, resolved,
                        CASE WHEN start_epoch < {TRAIN_END} THEN 'train' ELSE 'test' END AS period
                 FROM read_parquet('{MARKETS_PATH}') WHERE start_epoch < {TEST_END}"""


    # STEP 1: wallet_market ⋈ markets
    # ===============================
    if not os.path.exists(f"{CACHE}/wallet_ph.parquet"):
        con.execute(f"""
            COPY (
                SELECT w.address, m.period, m.horizon, count(*) AS n_markets, sum(w.n_trades) AS n_trades,
                       sum(w.usd_vol) AS usd_vol, sum(w.usd_maker) AS usd_maker,
                       sum(w.cash + m.win1 * w.tok1) FILTER (WHERE m.resolved) AS pnl,
                       sum(w.usd_vol) FILTER (WHERE m.resolved) AS usd_vol_resolved,
                       min(w.first_epoch) AS first_epoch, max(w.last_epoch) AS last_epoch
                FROM wallet_market w JOIN ({mk_sql}) m USING (condition_id)
                GROUP BY ALL
            ) TO '{CACHE}/wallet_ph.parquet' (FORMAT parquet)
        """)
        print("wallet_ph built", flush=True)


    # STEP 2: role split and timing profile from the fills
    # (cash / tok1 rebuilt from long1, side1, usd, tok)
    # ====================================================
    if not os.path.exists(f"{CACHE}/wallet_role.parquet"):
        con.execute(f"""
            COPY (
                WITH f AS (
                    SELECT f.address, f.maker, m.period, m.horizon, f.usd, f.p1, m.resolved, m.win1,
                           CASE WHEN f.side1 THEN -f.long1 * f.usd ELSE f.long1 * (f.usd - f.tok) END AS cash,
                           f.long1 * f.tok AS tok1,
                           CASE WHEN f.epoch < m.start_epoch THEN 'pre'
                                WHEN f.epoch < m.start_epoch + 0.9 * m.horizon_s THEN 'early'
                                WHEN f.epoch < m.end_epoch THEN 'late' ELSE 'post' END AS phase
                    FROM read_parquet('{FILLS}/*.parquet') f JOIN ({mk_sql}) m USING (mk)
                )
                SELECT address, maker, period, horizon, count(*) AS n, sum(usd) AS usd,
                       sum(cash + win1 * tok1) FILTER (WHERE resolved) AS pnl,
                       sum(usd) FILTER (WHERE resolved) AS usd_resolved,
                       sum(usd) FILTER (WHERE phase = 'pre') AS usd_pre,
                       sum(usd) FILTER (WHERE phase = 'early') AS usd_early,
                       sum(usd) FILTER (WHERE phase = 'late') AS usd_late,
                       sum(usd) FILTER (WHERE phase = 'post') AS usd_post,
                       sum(usd) FILTER (WHERE p1 <= 0.1 OR p1 >= 0.9) AS usd_extreme
                FROM f GROUP BY ALL
            ) TO '{CACHE}/wallet_role.parquet' (FORMAT parquet)
        """)
        print("wallet_role built", flush=True)


    # STEP 3: estimated taker fees per (address, period,
    # horizon) under the dated fee schedule (11_fees) — the
    # tape carries no fee column, so this is a model: every
    # taker fill pays fee_rate(token price, trade day)
    # =====================================================
    if not os.path.exists(f"{CACHE}/wallet_fees.parquet") and os.path.exists(f"{RESULTS}/fees_daily.csv"):
        rate = fee_sql(fee_schedule())
        con.execute(f"""
            COPY (
                WITH f AS (
                    SELECT f.address, m.period, m.horizon, f.usd, f.epoch // 86400 AS day,
                           CASE WHEN f.side1 THEN f.p1 ELSE 1 - f.p1 END AS pt
                    FROM read_parquet('{FILLS}/*.parquet') f JOIN ({mk_sql}) m USING (mk)
                    WHERE NOT f.maker
                )
                SELECT address, period, horizon, sum(usd) AS usd_taker, sum(usd * ({rate})) AS fee_est
                FROM f GROUP BY ALL
            ) TO '{CACHE}/wallet_fees.parquet' (FORMAT parquet)
        """)
        print("wallet_fees built", flush=True)


    # STEP 4: taker pick-offs after FV jumps
    # ======================================
    if not os.path.exists(f"{CACHE}/wallet_pickoff.parquet") and os.path.exists(f"{CACHE}/q2_events.parquet"):
        con.execute(f"""
            COPY (
                SELECT f.address, e.period, e.horizon, count(*) AS n_pickoff, sum(f.usd) AS usd_pickoff
                FROM read_parquet('{FILLS}/*.parquet') f
                JOIN read_parquet('{CACHE}/q2_events.parquet') e
                  ON f.mk = e.mk AND f.epoch BETWEEN e.epoch + 1 AND e.epoch + 10 AND f.long1 = e.sign
                WHERE NOT f.maker
                GROUP BY ALL
            ) TO '{CACHE}/wallet_pickoff.parquet' (FORMAT parquet)
        """)
        print("wallet_pickoff built", flush=True)








############################################################
# concentration
############################################################
#
# Share of wallet volume of the top 1 / 10 / 100 / 1000
# wallets, the wallet count and the Herfindahl index, per
# period × horizon (and ALL horizons).
#
# Used by:
#   - main (below)
############################################################

def concentration(ph):
    rows = []
    groups = [((p, h), g) for (p, h), g in ph.groupby(["period", "horizon"])]
    groups += [((p, "ALL"), g) for p, g in ph.groupby("period")]
    for (p, h), g in groups:
        v = g.groupby("address").usd_vol.sum().sort_values(ascending=False).values
        tot = v.sum()
        rows.append((p, h, len(v), tot / 2, *(v[:n].sum() / tot for n in (1, 10, 100, 1000)),
                     ((v / tot) ** 2).sum()))
    return pd.DataFrame(rows, columns=["period", "horizon", "n_wallets", "matched_usd", "top1", "top10",
                                       "top100", "top1000", "hhi"])








############################################################
# wallet_ci
############################################################
#
# Day-clustered bootstrap CI of each listed wallet's total
# PnL over its resolved markets (per-market PnL rows from
# wallet_market; the CI scales the mean by the market count).
#
# Used by:
#   - main (below)
############################################################

def wallet_ci(con, addresses):
    con.register("addr", pd.DataFrame({"address": addresses}))
    per = con.execute(f"""
        SELECT w.address, m.start_epoch // 86400 AS day, w.cash + m.win1 * w.tok1 AS pnl
        FROM wallet_market w JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
        WHERE m.resolved AND m.start_epoch < {TEST_END} AND w.address IN (SELECT address FROM addr)
    """).df()
    out = {}
    for a, g in per.groupby("address"):
        mean, lo, hi = cluster_bootstrap(g.pnl.values, g.day.values)
        out[a] = (len(g) * lo, len(g) * hi)
    return out








############################################################
# main
############################################################
#
# Builds the aggregates, then the result tables.
#
# Used by:
#   - run_all.sh (step 9)
############################################################

def main():
    con = study_connect()
    build_aggregates(con)
    ph = pd.read_parquet(f"{CACHE}/wallet_ph.parquet")
    role = pd.read_parquet(f"{CACHE}/wallet_role.parquet")
    pick = pd.read_parquet(f"{CACHE}/wallet_pickoff.parquet") if os.path.exists(f"{CACHE}/wallet_pickoff.parquet") else None


    # STEP 1: concentration
    # =====================
    conc = concentration(ph)
    conc.to_csv(f"{RESULTS}/q4_concentration.csv", index=False)
    print(conc.to_string())


    # STEP 2: per-wallet totals and the top wallets by volume
    # and by |PnL|, with their role mix, timing and pick-offs
    # =======================================================
    w = ph.groupby("address").agg(usd_vol=("usd_vol", "sum"), usd_maker=("usd_maker", "sum"),
                                  n_markets=("n_markets", "sum"), pnl=("pnl", "sum"),
                                  usd_vol_resolved=("usd_vol_resolved", "sum"),
                                  first_epoch=("first_epoch", "min"), last_epoch=("last_epoch", "max"))
    for per in ("train", "test"):
        s = ph[ph.period == per].groupby("address")[["usd_vol", "pnl"]].sum()
        w[f"usd_vol_{per}"], w[f"pnl_{per}"] = s.usd_vol, s.pnl
    r = role.groupby(["address", "maker"])[["usd", "pnl"]].sum().unstack("maker")
    w["pnl_maker"], w["pnl_taker"] = r[("pnl", True)], r[("pnl", False)]
    tim = role.groupby("address")[["usd", "usd_pre", "usd_early", "usd_late", "usd_post", "usd_extreme"]].sum()
    for c in ("usd_pre", "usd_early", "usd_late", "usd_post", "usd_extreme"):
        w[f"share_{c[4:]}"] = tim[c] / tim.usd
    if pick is not None:
        taker_usd = role[~role.maker].groupby("address").usd.sum()
        w["share_pickoff_of_taker"] = pick.groupby("address").usd_pickoff.sum() / taker_usd
    fees = pd.read_parquet(f"{CACHE}/wallet_fees.parquet") if os.path.exists(f"{CACHE}/wallet_fees.parquet") else None
    w["fee_est"] = fees.groupby("address").fee_est.sum() if fees is not None else np.nan
    w = w.fillna({"pnl": 0.0, "fee_est": 0.0}).sort_values("usd_vol", ascending=False)
    # net of the modelled taker fees (maker rebates unknown)
    w["pnl_net"] = w.pnl - w.fee_est
    w["vol_rank"] = np.arange(1, len(w) + 1)
    w["maker_share"] = w.usd_maker / w.usd_vol
    w["pnl_per_usd"] = w.pnl / w.usd_vol_resolved
    top = pd.concat([w.head(TOP_N).assign(list="top_volume"),
                     w.sort_values("pnl", ascending=False).head(25).assign(list="top_pnl"),
                     w.sort_values("pnl").head(25).assign(list="bottom_pnl")])
    ci = wallet_ci(con, list(top.index.unique()))
    top["pnl_lo"] = [ci.get(a, (np.nan, np.nan))[0] for a in top.index]
    top["pnl_hi"] = [ci.get(a, (np.nan, np.nan))[1] for a in top.index]
    top.reset_index().to_csv(f"{RESULTS}/q4_top_wallets.csv", index=False)
    cols = ["list", "vol_rank", "usd_vol", "maker_share", "n_markets", "pnl", "pnl_lo", "pnl_hi", "pnl_per_usd",
            "fee_est", "pnl_net", "pnl_maker", "pnl_taker", "share_late", "share_extreme"] + (["share_pickoff_of_taker"] if pick is not None else [])
    print(top[cols].head(60).to_string())


    # STEP 3: PnL by volume-rank bucket
    # =================================
    rows = []
    for lo, hi in RANKS:
        g = w[(w.vol_rank >= lo) & (w.vol_rank <= hi)]
        rows.append((f"{lo}-{hi if hi < 10**9 else 'max'}", len(g), g.usd_vol.sum(), g.usd_vol.sum() / w.usd_vol.sum(),
                     g.maker_share.mean(), g.pnl.sum(), g.pnl.sum() / g.usd_vol_resolved.sum(), (g.pnl > 0).mean(),
                     g.pnl_train.sum(), g.pnl_test.sum(), g.fee_est.sum(), g.pnl_net.sum(), (g.pnl_net > 0).mean()))
    rb = pd.DataFrame(rows, columns=["vol_rank", "n_wallets", "usd_vol", "vol_share", "mean_maker_share", "pnl",
                                     "pnl_per_usd", "share_profitable", "pnl_train", "pnl_test", "fee_est",
                                     "pnl_net", "share_profitable_net"])
    rb.to_csv(f"{RESULTS}/q4_rank_buckets.csv", index=False)
    print(rb.to_string())


    # STEP 4: maker vs taker PnL across all wallets (zero-sum
    # before fees: the two sides must cancel exactly)
    # =======================================================
    rp = role.groupby(["period", "horizon", "maker"]).agg(usd=("usd", "sum"), pnl=("pnl", "sum"),
                                                          usd_resolved=("usd_resolved", "sum")).reset_index()
    rp["pnl_per_usd"] = rp.pnl / rp.usd_resolved
    rp.to_csv(f"{RESULTS}/q4_role_pnl.csv", index=False)
    print(rp.to_string())


    # STEP 5: stale-quote pick-offs — their share of 5m/15m
    # taker volume, and who takes them; plus the timing /
    # price profile of the top-100 volume wallets vs the rest
    # =======================================================
    if pick is None:
        return
    rows = []
    tk = role[~role.maker & role.horizon.isin(["5m", "15m"])].groupby("period").usd.sum()
    for per, g in pick.groupby("period"):
        rows.append(("all_wallets", per, g.address.nunique(), g.usd_pickoff.sum(), g.usd_pickoff.sum() / tk[per],
                     np.nan, np.nan))
    by_w = pick.groupby("address").usd_pickoff.sum().sort_values(ascending=False)
    for n in (10, 100):
        top_pk = by_w.head(n).index
        rows.append((f"top{n}_pickoff_wallets", "all", n, by_w.head(n).sum(), by_w.head(n).sum() / by_w.sum(),
                     w.pnl.reindex(top_pk).sum(), (w.pnl.reindex(top_pk) > 0).mean()))
    po = pd.DataFrame(rows, columns=["group", "period", "n_wallets", "usd_pickoff", "share", "pnl", "share_profitable"])
    po.to_csv(f"{RESULTS}/q4_pickoff.csv", index=False)
    print(po.to_string())
    prof = []
    for name, idx in (("top100_volume", w.index[:100]), ("rest", w.index[100:])):
        s = tim.reindex(idx).sum()
        prof.append((name, len(idx), *(s[c] / s.usd for c in ("usd_pre", "usd_early", "usd_late", "usd_post", "usd_extreme"))))
    prof = pd.DataFrame(prof, columns=["group", "n_wallets", "share_pre", "share_early", "share_late", "share_post",
                                       "share_extreme"])
    prof.to_csv(f"{RESULTS}/q4_style_profile.csv", index=False)
    print(prof.to_string())








if __name__ == "__main__":
    main()
