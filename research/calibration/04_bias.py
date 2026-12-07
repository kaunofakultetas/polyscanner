############################################################
#  [*] calibration/04_bias — Q2/Q3/Q5: where the price errs
#
#  Favorite-longshot bias, price-level effects, heterogeneity
#  and the answer1 ("Yes") bias, all on the snapshot panels
#  of 02_build_snapshots.py plus the trade-level price bins:
#
#    flb_returns.csv  — return per $1 of buying token1 /
#                       token2 at each price bin of the
#                       bought token (scope × anchor ×
#                       neg-risk), event-clustered CIs
#    het_slope.csv    — calibration slope / intercept and
#                       longshot / favorite returns per
#                       level of period, ex-ante and
#                       lifetime volume tier, age tier,
#                       neg-risk and answer type
#    trend.csv        — the same per calendar quarter, plus
#                       early-vs-late differences (is the
#                       bias being arbitraged away?)
#    yes_bias.csv     — answer1 overpricing mean(p1 - win1)
#                       and answer1-vs-answer2 at the SAME
#                       price bin
#    trade_flb.csv    — volume-weighted taker return per $
#                       buying token1 (ask fills) or token2
#                       (bid fills) per price bin and time-
#                       to-last-trade bucket (trade_flb_all:
#                       all buckets pooled)
#    taker_flow.csv   — share of taker notional that buys
#                       answer1, per price bin
#
#  A snapshot is expanded into its two tokens: buying token1
#  at q = p1 pays win1/q - 1 per $1, buying token2 at
#  q = 1 - p1 pays (1-win1)/q - 1 (no costs here — costs
#  live in 05_strategy.py). Every snapshot table carries a
#  `src` column: 'any' (full coverage: window VWAP, else the
#  last fill), 'mid' (windows where takers traded both ways,
#  priced at the window's two-sided mid) and 'pit' (the same
#  rows at the point-in-time mid: last ask + last bid before
#  t). Price noise fakes FLB patterns through regression to
#  the mean, and window averaging fakes under-confidence, so
#  a bias only counts if it survives in 'pit'.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/04_bias.py
############################################################


import numpy as np
import pandas as pd

from calib_lib import (CENSOR_EPOCH, MARKETS_PATH, PRICE_EDGES, PRICEBINS_PATH, cluster_means, load_panel, open_con,
                       period_of, price_bin, recal_fit, save)

# anchors the bias tables are cut at
MAIN_ANCHORS = ["T24h", "T7d", "L50", "E24h"]
UPDOWN_ANCHORS = ["W50", "W20"]

# lifetime maker USD volume tiers and age-at-snapshot tiers
VOL_EDGES = [0, 1e3, 1e4, 1e5, 1e6, np.inf]
VOL_NAMES = ["<1k", "1k-10k", "10k-100k", "100k-1M", "1M+"]
AGE_EDGES = [0, 86400, 7 * 86400, 30 * 86400, np.inf]
AGE_NAMES = ["<1d", "1-7d", "7-30d", "30d+"]

# the tails used as one-number FLB summaries
LONGSHOT, FAVORITE = 0.10, 0.90








############################################################
# tokens
############################################################
#
# Expands snapshot rows into one row per (market, token):
# token 1 bought at q = p, token 2 at q = 1 - p, with the
# bought token's win indicator and the gross return per $1.
# Rows at q = 0 are dropped (no price to buy at).
#
# Used by:
#   - flb_rows, tail_stats, yes_bias (below)
############################################################

def tokens(d):
    t1 = d.assign(token=1, q=d.p, win=d.y)
    t2 = d.assign(token=2, q=1 - d.p, win=1 - d.y)
    t = pd.concat([t1, t2], ignore_index=True)
    t = t[t.q > 0]
    t["ret"] = t.win / t.q - 1
    t["gap"] = t.win - t.q
    k, lab = price_bin(t.q)
    return t.assign(qbin=k, qbin_label=lab)








############################################################
# flb_rows
############################################################
#
# Mean return per $1 and mean gap (win - q) per bought-token
# price bin, split by `by`, with event-clustered CIs.
#
# Used by:
#   - main (below)
############################################################

def flb_rows(t, by):
    r = cluster_means(t, by + ["qbin", "qbin_label"], "ret").rename(columns={"mean": "ret", "se": "ret_se", "lo": "ret_lo", "hi": "ret_hi"})
    g = cluster_means(t, by + ["qbin"], "gap")[by + ["qbin", "mean", "lo", "hi"]].rename(columns={"mean": "gap", "lo": "gap_lo", "hi": "gap_hi"})
    q = t.groupby(by + ["qbin"], observed=True).q.mean().rename("q_mean").reset_index()
    return r.merge(q, on=by + ["qbin"]).merge(g, on=by + ["qbin"])








############################################################
# tail_stats
############################################################
#
# One-number bias summaries of a panel slice: calibration
# slope/intercept, the mean return of buying the longshot
# token (q < 0.10) and the favorite token (q > 0.90), each
# with a clustered CI.
#
# Used by:
#   - main (below)
############################################################

def tail_stats(d):
    f = recal_fit(d.p.to_numpy(), d.y.to_numpy(), d.cluster.to_numpy())
    out = {"n": len(d), "slope": f["b"], "slope_se": f["b_se"], "intercept": f["a"], "intercept_se": f["a_se"]}
    t = tokens(d)
    for name, mask in (("longshot", t.q < LONGSHOT), ("favorite", t.q > FAVORITE)):
        s = t[mask]
        if len(s) >= 30 and s.cluster.nunique() > 1:
            c = cluster_means(s, [], "ret").iloc[0]
            out.update({f"{name}_n": len(s), f"{name}_ret": c["mean"], f"{name}_lo": c.lo, f"{name}_hi": c.hi})
    return out








############################################################
# add_tiers
############################################################
#
# The heterogeneity dimensions of a panel: calendar period
# and quarter of the snapshot time, volume tiers, age tier
# (time since the first fill at the snapshot). Two volume
# tiers: pre_vol_tier = maker USD traded BEFORE t (ex ante,
# the one to use) and vol_tier = lifetime USD (ex post: a
# longshot that comes in draws its biggest volume after the
# snapshot, so high lifetime volume selects surprises and
# fakes over-confidence — kept only to show that).
#
# Used by:
#   - main (below)
############################################################

def add_tiers(d):
    d = d.copy()
    d["period"] = period_of(d.t)
    q = pd.to_datetime(d.t, unit="s", utc=True)
    d["quarter"] = q.dt.year.astype(str) + "Q" + q.dt.quarter.astype(str)
    d["vol_tier"] = pd.cut(d.usd_life.fillna(0), VOL_EDGES, labels=VOL_NAMES, right=False).astype(str)
    d["pre_vol_tier"] = pd.cut(d.usd_cum.fillna(0), VOL_EDGES, labels=VOL_NAMES, right=False).astype(str)
    d["age_tier"] = pd.cut((d.t - d.t0).clip(lower=0), AGE_EDGES, labels=AGE_NAMES, right=False).astype(str)
    d["neg_risk_s"] = np.where(d.neg_risk, "neg_risk", "binary")
    return d








############################################################
# yes_bias
############################################################
#
# The answer1 question two ways: (1) the mean overpricing of
# token1, mean(p1 - win1), per scope × answer type ×
# neg-risk; (2) at the SAME bought-token price bin, the win
# rate of answer1 minus that of answer2 (clustered SE of
# each, combined as independent — the two samples are
# different markets at each bin).
#
# Used by:
#   - main (below)
############################################################

def yes_bias(d, scope, anchor):
    rows = []
    d = d.assign(over1=d.p - d.y)
    for keys, s in d.groupby(["atype", "neg_risk_s"]):
        if len(s) < 200:
            continue
        c = cluster_means(s, [], "over1").iloc[0]
        rows.append({"scope": scope, "anchor": anchor, "atype": keys[0], "neg_risk": keys[1], "qbin_label": "ALL",
                     "n": len(s), "diff": c["mean"], "lo": c.lo, "hi": c.hi, "measure": "mean(p1 - win1)"})
        t = tokens(s)
        g = cluster_means(t.assign(g=t.win - t.q), ["qbin", "qbin_label", "token"], "g")
        w = g.pivot_table(index=["qbin", "qbin_label"], columns="token", values=["mean", "se", "n"])
        for (qb, lab), r in w.iterrows():
            if r[("n", 1)] >= 50 and r[("n", 2)] >= 50:
                diff = r[("mean", 1)] - r[("mean", 2)]
                se = np.sqrt(r[("se", 1)] ** 2 + r[("se", 2)] ** 2)
                rows.append({"scope": scope, "anchor": anchor, "atype": keys[0], "neg_risk": keys[1], "qbin_label": lab,
                             "n": int(r[("n", 1)] + r[("n", 2)]), "diff": diff, "lo": diff - 1.96 * se, "hi": diff + 1.96 * se,
                             "measure": "gap(answer1) - gap(answer2) at same price"})
    return rows








############################################################
# trade_level
############################################################
#
# The volume-weighted view from pricebins.parquet: for each
# 1-cent bin of maker fills, the TAKER's return per $ —
# ask fills (taker bought token1 at p1): Σ win1·tok / Σ pt;
# bid fills (taker bought token2 at 1-p1):
# Σ (1-win1)·tok / Σ (tok - pt). DuckDB first reduces the
# bins to (scope, event, time bucket, token, price bin)
# sums; as a weighted mean of the unit return with weight
# = cost, cluster_means then gives the event-clustered
# ratio CI directly. Written per time bucket (trade_flb)
# and pooled over buckets (trade_flb_all), plus the share
# of taker $ buying token1 per p1 bin (taker_flow).
#
# Used by:
#   - main (below)
############################################################

def trade_level(con):


    # STEP 1: 1-cent p1 bin → bought-token price bin, per side
    # ========================================================
    pc = np.arange(100)
    lut = pd.DataFrame({"pc": pc, "qbin1": price_bin((pc + 0.5) / 100)[0], "qbin2": price_bin(1 - (pc + 0.5) / 100)[0]})
    con.register("lut", lut)


    # STEP 2: cost / payoff per (scope, event, bucket, token, bin)
    # ============================================================
    df = con.execute(f"""
        SELECT CASE WHEN m.category = 'crypto_updown' THEN 'updown_' || coalesce(m.ud_h, 'other') ELSE 'all_ex_updown' END AS scope,
               coalesce(nullif(m.event_id, ''), m.condition_id) AS cluster,
               coalesce(lower(trim(m.answer1)) = 'yes', FALSE) AS yes1,
               b.tb, CASE b.side WHEN 'a' THEN 1 ELSE 2 END AS token,
               CASE b.side WHEN 'a' THEN l.qbin1 ELSE l.qbin2 END AS qbin, l.qbin1 AS p1bin,
               sum(CASE b.side WHEN 'a' THEN b.pt ELSE b.tok - b.pt END) AS cost,
               sum(CASE b.side WHEN 'a' THEN m.win1 * b.tok ELSE (1 - m.win1) * b.tok END) AS payoff
        FROM read_parquet('{PRICEBINS_PATH}') b
        JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        JOIN lut l ON l.pc = b.pc
        WHERE m.resolved AND m.t_last < {CENSOR_EPOCH}
        GROUP BY ALL
        HAVING sum(CASE b.side WHEN 'a' THEN b.pt ELSE b.tok - b.pt END) > 0
    """).df()
    labels = price_bin(np.array([(e + f) / 2 for e, f in zip(PRICE_EDGES[:-1], PRICE_EDGES[1:])]))[1]
    df["qbin_label"] = labels[df.qbin]
    df["tb_label"] = df.tb.map({0: "<5m", 1: "5m-1h", 2: "1-6h", 3: "6-24h", 4: "1-3d", 5: "3-7d", 6: "7-30d", 7: "30d+"})
    df["unit"] = df.payoff / df.cost - 1


    # STEP 3: taker return per $ by bin (volume-weighted)
    # ===================================================
    flb = cluster_means(df, ["scope", "tb", "tb_label", "token", "qbin", "qbin_label"], "unit", w="cost")
    flb = flb.merge(df.groupby(["scope", "tb", "token", "qbin"]).cost.sum().rename("usd").reset_index(), on=["scope", "tb", "token", "qbin"])
    save(flb, "trade_flb", echo=False)
    allt = cluster_means(df, ["scope", "token", "qbin", "qbin_label"], "unit", w="cost")
    allt = allt.merge(df.groupby(["scope", "token", "qbin"]).cost.sum().rename("usd").reset_index(), on=["scope", "token", "qbin"])
    save(allt, "trade_flb_all", echo=False)


    # STEP 4: taker flow — share of taker $ buying token1
    # ===================================================
    df["p1bin_label"] = labels[df.p1bin]
    flow = df.groupby(["scope", "yes1", "p1bin", "p1bin_label", "token"]).cost.sum().unstack("token").fillna(0).reset_index()
    flow["share_buy1"] = flow[1] / (flow[1] + flow[2])
    save(flow.rename(columns={1: "usd_buy1", 2: "usd_buy2"}), "taker_flow", echo=False)








############################################################
# main
############################################################
#
# Panel by panel: FLB tables, heterogeneity, trend and the
# answer1 bias; then the trade-level tables.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    flb, het, trend, yes = [], [], [], []


    # STEP 1: snapshot panels, scope by scope
    # =======================================
    for anchors, updown in ((MAIN_ANCHORS, False), (UPDOWN_ANCHORS, True)):
        df = add_tiers(load_panel(con, anchors, "m.category = 'crypto_updown'" if updown else "m.category <> 'crypto_updown'"))
        df["scope"] = df.group if updown else "all_ex_updown"
        parts = [df] if updown else [df, df.assign(scope=df.category)]
        full = pd.concat(parts, ignore_index=True)
        for (scope, a), d_all in full.groupby(["scope", "anchor"]):
            if len(d_all) < 200:
                continue
            print(f"{scope:16s} {a:5s} n={len(d_all):>8,}", flush=True)


            # STEP 1.1: 'any' = full coverage (window VWAP else last
            # fill); 'mid' = two-sided windows priced at the mid —
            # the noise-robust version (see 03's noise check)
            mid = d_all[d_all.p_mid.notna()]
            pit = d_all[d_all.p_pit.notna()]
            for src, d in (("any", d_all), ("mid", mid.assign(p=mid.p_mid.clip(0, 1))), ("pit", pit.assign(p=pit.p_pit.clip(0, 1)))):
                if len(d) < 200:
                    continue
                tag = {"scope": scope, "anchor": a, "src": src}


                # STEP 1.2: FLB by bought-token price, per token and neg-risk
                t = tokens(d)
                flb.append(flb_rows(t.assign(neg_risk_s="all"), ["neg_risk_s", "token"]).assign(**tag))
                flb.append(flb_rows(t, ["neg_risk_s", "token"]).assign(**tag))


                # STEP 1.3: heterogeneity levels
                for dim in ("period", "pre_vol_tier", "vol_tier", "age_tier", "neg_risk_s", "atype"):
                    for lev, s in d.groupby(dim):
                        if len(s) >= 200:
                            het.append({**tag, "dim": dim, "level": lev, **tail_stats(s)})


                # STEP 1.4: quarterly trend and the answer1 bias
                if scope in ("all_ex_updown", "sports", "politics", "crypto_other") or updown:
                    for qtr, s in d.groupby("quarter"):
                        if len(s) >= 200:
                            trend.append({**tag, "quarter": qtr, **tail_stats(s)})
                yes.extend({**r, "src": src} for r in yes_bias(d, scope, a))


    # STEP 2: write the snapshot tables
    # =================================
    save(pd.concat(flb, ignore_index=True), "flb_returns", echo=False)
    save(pd.DataFrame(het), "het_slope", echo=False)
    save(pd.DataFrame(trend), "trend", echo=False)
    save(pd.DataFrame(yes), "yes_bias", echo=False)


    # STEP 3: the trade-level view
    # ============================
    trade_level(con)








if __name__ == "__main__":
    main()
