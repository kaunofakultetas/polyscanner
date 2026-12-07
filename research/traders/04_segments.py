############################################################
#  [*] 04_segments — wallet archetypes, clustering, results
#
#  Rule-based archetypes (first matching rule wins, RULES
#  below — the same thresholds go into the production spec)
#  validated against an unsupervised clustering (k-means on
#  standardized log features of wallets with >= 10 fills,
#  k chosen by silhouette), then per archetype: wallets,
#  volume share, resolved PnL (total, per wallet, maker vs
#  taker, updown vs other — event-bootstrap CIs), and who
#  wins / who loses.
#
#    cache/wallet_archetypes.parquet — wid, address,
#                                      archetype, tags
#    results/seg_*.csv, results/wallet_features_*.csv
#
#    python3 /research/traders/04_segments.py
############################################################


import time

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from traders_common import (
    study_connect, log, save, cluster_bootstrap, FEATURES_PATH, ARCHETYPES_PATH, MARKETS_PATH, WALLETS_PATH,
    RESULTS, UPDOWN,
)

# Archetype rules in priority order. Each is (name, rule,
# plain-English definition); the rule is evaluated on the
# feature frame and the first match labels the wallet.
RULES = [
    ("market_maker",
     lambda f: (f.n_trades >= 1000) & (f.maker_share >= 0.75) & (f.two_sided_share >= 0.5) & (f.round_trip_ratio >= 0.25),
     ">= 1000 fills, >= 75% of volume as maker, both directions in >= 50% of markets, round-trip ratio >= 0.25"),
    ("hft_updown_bot",
     lambda f: (f.share_crypto_updown >= 0.8) & (f.n_trades >= 5000) & (f.trades_per_active_day >= 100)
               & (f.hour_entropy >= 0.85),
     ">= 80% of volume in crypto up/down, >= 5000 fills, >= 100 fills per active day, trades around the clock "
     "(UTC-hour entropy >= 0.85)"),
    ("arbitrageur",
     lambda f: ((f.set_share >= 0.3) & (f.n_set_events >= 5))
               | ((f.both_outcomes_share >= 0.5) & (f.n_markets >= 20) & (f.hold_ratio < 0.3)),
     ">= 30% of volume in neg-risk set trades (>= 3 outcomes of one event within 1h) over >= 5 events, "
     "or buys both outcomes in >= 50% of >= 20 markets and ends mostly flat"),
    ("insider_like",
     lambda f: (f.n_markets <= 10) & (f.span_days <= 60) & (f.max_longshot_win >= 10000)
               & (f.max_longshot_win >= 0.5 * f.pnl.clip(lower=0)),
     "<= 10 markets within <= 60 days, one won longshot position (held-side VWAP < 20c, non-updown) worth >= $10k "
     "that makes >= half of the wallet's profit (ex post)"),
    ("pro_trader",
     lambda f: (f.n_trades >= 5000) & (f.usd_vol >= 100_000) & (f.hour_entropy >= 0.85),
     ">= 5000 fills, >= $100k volume, trades around the clock (UTC-hour entropy >= 0.85): algorithmic / "
     "professional flow that is not a pure market maker"),
    ("whale",
     lambda f: (f.usd_vol >= 1_000_000) | ((f.med_trade_usd >= 2000) & (f.n_trades >= 20)),
     ">= $1M lifetime volume, or median fill >= $2k over >= 20 fills"),
    ("updown_retail",
     lambda f: f.share_crypto_updown >= 0.8,
     ">= 80% of volume in crypto up/down (not a bot)"),
    ("category_specialist",
     lambda f: (f.n_markets >= 20) & (f.top_category_share >= 0.9) & ~f.top_category.isin(["other", "crypto_updown"]),
     ">= 20 markets, >= 90% of volume in one named non-updown category (sports, politics, crypto_other, economics, "
     "weather, culture)"),
    ("active_retail",
     lambda f: (f.n_markets >= 20) | (f.usd_vol >= 10000),
     ">= 20 markets or >= $10k volume, no stronger pattern"),
    ("casual",
     lambda f: pd.Series(True, index=f.index),
     "everyone else: < 20 markets and < $10k volume"),
]

# Secondary tags (several may apply) — behaviors that cut
# across archetypes. hp_* = cost share of the wallet's HELD
# positions by entry price (held_price_profile)
TAGS = {
    "tag_longshot_bettor": lambda f: (f.hp_lt10 >= 0.5) & (f.n_markets >= 5),
    "tag_favorite_grinder": lambda f: (f.hp_ge90 >= 0.6) & (f.n_markets >= 10),
    "tag_bot_like": lambda f: (f.hour_entropy >= 0.95) & (f.trades_per_active_day >= 100) & (f.n_trades >= 1000),
    "tag_holder": lambda f: (f.hold_share >= 0.8) & (f.n_resolved >= 5),
    "tag_negrisk_heavy": lambda f: (f.negrisk_share >= 0.7) & (f.n_markets >= 5),
}

# log-scaled and plain features of the clustering
CLUSTER_LOG = ["usd_vol", "n_trades", "n_markets", "active_days", "med_trade_usd", "trades_per_active_day", "span_days"]
CLUSTER_PLAIN = ["maker_share", "two_sided_share", "round_trip_ratio", "hold_share", "share_crypto_updown",
                 "cat_entropy", "hour_entropy", "burstiness", "hp_lt10", "hp_ge90", "negrisk_share"]
CLUSTER_MIN_TRADES = 10
CLUSTER_PER_ARCH = 20_000
K_RANGE = range(4, 15)

# entry-price buckets of held positions (held_price_profile)
HELD_BUCKETS = [("hp_lt10", 0.0, 0.1), ("hp_10_30", 0.1, 0.3), ("hp_30_70", 0.3, 0.7), ("hp_70_90", 0.7, 0.9),
                ("hp_ge90", 0.9, 1.01)]
HELD_COLS = [name for name, _, _ in HELD_BUCKETS]

# the feature columns this script loads (the full table is
# ~130 columns; loading all of them would not fit the budget)
LOAD_COLS = sorted(set(CLUSTER_LOG + CLUSTER_PLAIN + [
    "wid", "address", "usd_maker", "usd_crypto_updown", "usd_resolved", "pnl", "pnl_updown", "pnl_other",
    "pnl_maker", "pnl_taker", "n_resolved", "set_share", "n_set_events", "both_outcomes_share", "hold_ratio",
    "max_longshot_win", "top_category_share", "share_crypto_updown", "hold_share", "roi", "top_category"]) - set(HELD_COLS))

# the columns of the CSV extracts (results/, kept small)
EXTRACT_COLS = [
    "address", "archetype", "first_month", "span_days", "active_days", "active_months", "n_markets", "n_events",
    "n_trades", "usd_vol", "med_trade_usd", "p90_trade_usd", "maker_share", "two_sided_share", "round_trip_ratio",
    "both_outcomes_share", "hold_share", "share_crypto_updown", "top_category", "top_category_share",
    "cat_entropy", "hour_entropy", "peak_hour_utc", "weekend_share", "trades_per_active_day", "burstiness",
    "negrisk_share", "set_share", "eff_markets", "hp_lt10", "hp_ge90", "n_resolved", "pnl", "pnl_maker",
    "pnl_updown", "pnl_other", "roi", "pnl_per_vol", "win_rate", "upnl"]








############################################################
# held_price_profile
############################################################
#
# Per wallet: the cost share of its HELD positions by entry
# price — every (wallet, market) with a net position of at
# least one token at the end, priced at the VWAP of the held
# direction (vwap_long1 for net long token1, 1 - vwap_short1
# for net long token2) and weighted by |tok1| times that
# price. Unlike the features' px_* (which count a sale of a
# 5c token as a 95c purchase of its complement) this
# separates longshot bettors from favorite grinders. From
# the shared wallet_market cache.
#
# Used by:
#   - main (below)
############################################################

def held_price_profile(con):
    shares = ", ".join(f"coalesce(sum(stake) FILTER (WHERE q >= {lo} AND q < {hi}), 0) / sum(stake) AS {name}"
                       for name, lo, hi in HELD_BUCKETS)
    return con.execute(f"""
        SELECT w.wid, {shares}, sum(stake) AS held_cost
        FROM (
            SELECT address, CASE WHEN tok1 > 0 THEN vwap_long1 ELSE 1 - vwap_short1 END AS q,
                   abs(tok1) * CASE WHEN tok1 > 0 THEN vwap_long1 ELSE 1 - vwap_short1 END AS stake
            FROM wallet_market
            WHERE abs(tok1) >= 1
        ) x
        JOIN read_parquet('{WALLETS_PATH}') w USING (address)
        WHERE x.q IS NOT NULL AND x.stake > 0
        GROUP BY w.wid
    """).df()








############################################################
# assign_archetypes
############################################################
#
# The primary label (first matching rule of RULES) and the
# secondary tags of every wallet. NaN features fail every
# comparison, so a wallet with no resolved markets simply
# cannot match a rule that needs one.
#
# Used by:
#   - main (below)
############################################################

def assign_archetypes(f):
    label = pd.Series(pd.NA, index=f.index, dtype="object")
    for name, rule, _ in RULES:
        hit = rule(f).fillna(False).astype(bool) & label.isna()
        label[hit] = name
    out = pd.DataFrame({"wid": f.wid, "address": f.address, "archetype": label})
    for tag, rule in TAGS.items():
        out[tag] = rule(f).fillna(False).astype(bool)
    return out








############################################################
# archetype_summary
############################################################
#
# One row per archetype: wallets, volume shares (all /
# updown / other), maker share, resolved PnL total and per
# wallet, share of profitable wallets, PnL per $ of resolved
# volume, maker vs taker PnL, updown vs other PnL.
#
# Used by:
#   - main (below)
############################################################

def archetype_summary(f):
    tot_vol, tot_upd = f.usd_vol.sum(), f.usd_crypto_updown.sum()
    g = f.groupby("archetype")
    s = pd.DataFrame({
        "wallets": g.size(),
        "wallet_share": g.size() / len(f),
        "vol_share": g.usd_vol.sum() / tot_vol,
        "vol_share_updown": g.usd_crypto_updown.sum() / tot_upd,
        "vol_share_other": (g.usd_vol.sum() - g.usd_crypto_updown.sum()) / (tot_vol - tot_upd),
        "maker_share": g.usd_maker.sum() / g.usd_vol.sum(),
        "pnl_total": g.pnl.sum(),
        "pnl_updown": g.pnl_updown.sum(),
        "pnl_other": g.pnl_other.sum(),
        "pnl_maker": g.pnl_maker.sum(),
        "pnl_taker": g.pnl_taker.sum(),
        "pnl_per_wallet_mean": g.pnl.mean(),
        "pnl_per_wallet_median": g.pnl.median(),
        "share_profitable": g.apply(lambda x: (x.pnl > 0).mean(), include_groups=False),
        "pnl_per_usd_bp": g.pnl.sum() / g.usd_resolved.sum() * 1e4,
        "median_markets": g.n_markets.median(),
        "median_fills": g.n_trades.median(),
        "median_span_days": g.span_days.median(),
    })
    return s.reset_index().sort_values("vol_share", ascending=False)








############################################################
# population_overview
############################################################
#
# The shape of the whole population: wallets, volume and
# resolved PnL by lifetime fill-count bucket, and how
# concentrated volume, profits and losses are (share held
# by the top 0.1% / 1% / 10% of wallets on each measure).
#
# Used by:
#   - main (below)
############################################################

def population_overview(f):
    b = pd.cut(f.n_trades, [0, 1, 10, 100, 1000, 10000, 1e12], labels=["1", "2-10", "11-100", "101-1k", "1k-10k", "10k+"])
    g = f.groupby(b, observed=True)
    by_size = pd.DataFrame({
        "wallets": g.size(), "wallet_share": g.size() / len(f),
        "vol_share": g.usd_vol.sum() / f.usd_vol.sum(),
        "pnl_total": g.pnl.sum(), "share_profitable": g.apply(lambda x: (x.pnl > 0).mean(), include_groups=False),
        "median_vol": g.usd_vol.median(), "median_pnl": g.pnl.median(),
    }).reset_index().rename(columns={"n_trades": "fills_bucket"})
    rows = []
    for name, v in [("volume", f.usd_vol), ("profits", f.pnl.clip(lower=0)), ("losses", (-f.pnl).clip(lower=0))]:
        s = np.sort(v.to_numpy())[::-1]
        tot = s.sum()
        for q in [0.001, 0.01, 0.1]:
            rows.append({"measure": name, "top_share_of_wallets": q, "share_of_total": s[:max(1, int(len(s) * q))].sum() / tot})
        rows.append({"measure": name, "top_share_of_wallets": "n>0", "share_of_total": float((s > 0).sum())})
    return by_size, pd.DataFrame(rows)








############################################################
# feature_quantiles
############################################################
#
# p10 / p50 / p90 / p99 of the main features over all
# wallets and over wallets with >= 10 fills (the one-shot
# majority otherwise hides every distribution).
#
# Used by:
#   - main (below)
############################################################

def feature_quantiles(f):
    cols = CLUSTER_LOG + CLUSTER_PLAIN + ["pnl", "roi", "set_share", "both_outcomes_share", "hold_ratio"]
    rows = []
    for name, sub in [("all", f), ("fills>=10", f[f.n_trades >= 10])]:
        q = sub[cols].quantile([0.1, 0.5, 0.9, 0.99]).T
        q.columns = ["p10", "p50", "p90", "p99"]
        rows.append(q.assign(population=name, mean=sub[cols].mean()).reset_index().rename(columns={"index": "feature"}))
    return pd.concat(rows, ignore_index=True)








############################################################
# hour_profile
############################################################
#
# Share of each archetype's fills per UTC hour and weekday
# (from the histogram columns of the feature table).
#
# Used by:
#   - main (below)
############################################################

def hour_profile(con, labels):
    con.register("labels_hp", labels[["wid", "archetype"]])
    hours = ", ".join(f"sum(h{h:02d}) AS h{h:02d}" for h in range(24))
    days = ", ".join(f"sum(d{d}) AS d{d}" for d in range(7))
    p = con.execute(f"""
        SELECT l.archetype, sum(f.n_trades) AS fills, {hours}, {days}
        FROM read_parquet('{FEATURES_PATH}') f JOIN labels_hp l USING (wid)
        GROUP BY l.archetype
    """).df()
    share = p.filter(regex=r"^[hd]\d").div(p.fills, axis=0)
    return pd.concat([p[["archetype", "fills"]], share], axis=1)








############################################################
# archetype_pnl_ci
############################################################
#
# Resolved PnL per archetype and category group with a
# Poisson bootstrap over EVENTS (all wallets' PnL in one
# event share its outcome, so events are the independent
# unit). Built from the shared wallet_market cache (keyed
# by address / condition_id) joined to the labels.
#
# Used by:
#   - main (below)
############################################################

def archetype_pnl_ci(con, labels):
    con.register("labels_df", labels[["wid", "archetype"]])
    ev = con.execute(f"""
        SELECT l.archetype, CASE WHEN m.category = '{UPDOWN}' THEN 'updown' ELSE 'other' END AS grp, m.eid,
               sum(x.cash + m.win1 * x.tok1) AS pnl, sum(x.usd_vol) AS usd
        FROM wallet_market x
        JOIN read_parquet('{WALLETS_PATH}') w ON w.address = x.address
        JOIN labels_df l ON l.wid = w.wid
        JOIN read_parquet('{MARKETS_PATH}') m ON m.condition_id = x.condition_id
        WHERE m.resolved
        GROUP BY ALL
    """).df()
    rows = []
    for (a, grp), g in ev.groupby(["archetype", "grp"]):
        pt, lo, hi = cluster_bootstrap(g.pnl, np.ones(len(g)), g.eid, n_boot=400)
        bp, bp_lo, bp_hi = cluster_bootstrap(g.pnl, g.usd, g.eid, n_boot=400)
        rows.append({"archetype": a, "grp": grp, "events": len(g), "pnl": g.pnl.sum(),
                     "pnl_lo": lo * len(g), "pnl_hi": hi * len(g), "usd": g.usd.sum(),
                     "bp": bp * 1e4, "bp_lo": bp_lo * 1e4, "bp_hi": bp_hi * 1e4})
    return pd.DataFrame(rows)








############################################################
# cluster_validate
############################################################
#
# The unsupervised check: k-means on standardized features
# (log1p of the size/activity features, NaN → column
# median) of wallets with enough fills, sampled STRATIFIED
# by archetype (at most CLUSTER_PER_ARCH each) so the small
# professional groups are not drowned by retail. Two fits:
# k picked by silhouette (on a 20k subsample) and k = the
# number of archetypes. Returns the per-k scores, and per
# fit the archetype × cluster crosstab, the cluster
# profiles (feature medians), each archetype's share in its
# modal cluster, and ARI / NMI between the two labelings.
#
# Used by:
#   - main (below)
############################################################

def cluster_validate(f):
    s = f[f.n_trades >= CLUSTER_MIN_TRADES]
    s = s.sample(frac=1.0, random_state=11)
    s = s[s.groupby("archetype").cumcount() < CLUSTER_PER_ARCH]
    x = pd.concat([np.log1p(s[CLUSTER_LOG].clip(lower=0)), s[CLUSTER_PLAIN]], axis=1)
    x = x.fillna(x.median())
    z = StandardScaler().fit_transform(x)
    rng = np.random.default_rng(3)
    sub = rng.choice(len(z), min(20000, len(z)), replace=False)
    scores = []
    for k in K_RANGE:
        km = KMeans(n_clusters=k, n_init=4, random_state=5).fit(z)
        scores.append({"k": k, "inertia": km.inertia_, "silhouette": silhouette_score(z[sub], km.labels_[sub])})
    scores = pd.DataFrame(scores)
    best = int(scores.sort_values("silhouette", ascending=False).k.iloc[0])
    fits = {}
    for name, k in [("silhouette", best), ("k_archetypes", s.archetype.nunique())]:
        km = KMeans(n_clusters=k, n_init=8, random_state=5).fit(z)
        lab = s.assign(cluster=km.labels_)
        cross = pd.crosstab(lab.archetype, lab.cluster)
        profile = lab.groupby("cluster")[CLUSTER_LOG + CLUSTER_PLAIN].median()
        profile["wallets"] = lab.groupby("cluster").size()
        profile["top_archetype"] = cross.idxmax(axis=0)
        profile["top_archetype_share"] = cross.max(axis=0) / cross.sum(axis=0)
        purity = (cross.max(axis=1) / cross.sum(axis=1)).rename("share_in_top_cluster")
        agree = {"fit": name, "k": k, "ari": adjusted_rand_score(lab.archetype, lab.cluster),
                 "nmi": normalized_mutual_info_score(lab.archetype, lab.cluster), "wallets": len(lab)}
        fits[name] = (cross.reset_index(), profile.reset_index(), purity.reset_index(), agree)
    return scores, fits








############################################################
# main
############################################################
#
# Labels → summary tables → clustering check → CSV extracts.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    t = time.time()
    f = pd.read_parquet(FEATURES_PATH, columns=LOAD_COLS)
    held = held_price_profile(con)
    f = f.merge(held, on="wid", how="left")
    log(f"features: {len(f):,} wallets, held-price profile for {len(held):,}, in {time.time() - t:.0f}s")


    # STEP 1: rule-based archetypes
    # =============================
    labels = assign_archetypes(f)
    labels.to_parquet(ARCHETYPES_PATH, index=False)
    f = f.merge(labels.drop(columns=["address"]), on="wid")
    save(pd.DataFrame([{"archetype": n, "definition": d} for n, _, d in RULES]), "seg_rules", echo=False)


    # STEP 2: population overview and per-archetype results
    # =====================================================
    by_size, conc = population_overview(f)
    save(by_size, "seg_population_by_size")
    save(conc, "seg_population_concentration")
    save(feature_quantiles(f), "seg_feature_quantiles", echo=False)
    save(archetype_summary(f), "seg_archetypes")
    save(hour_profile(con, labels), "seg_hour_profile", echo=False)
    save(archetype_pnl_ci(con, labels), "seg_archetype_pnl_ci")
    tags = f.groupby("archetype")[list(TAGS)].mean().reset_index()
    save(tags, "seg_tags_by_archetype")


    # STEP 3: unsupervised validation
    # ===============================
    t = time.time()
    scores, fits = cluster_validate(f)
    save(scores, "seg_kmeans_scores")
    for name, (cross, profile, purity, agree) in fits.items():
        save(cross, f"seg_cluster_crosstab_{name}")
        save(profile, f"seg_cluster_profiles_{name}")
        save(purity, f"seg_archetype_cluster_purity_{name}")
    save(pd.DataFrame([agree for *_, agree in fits.values()]), "seg_cluster_agreement")
    log(f"clustering in {time.time() - t:.0f}s")


    # STEP 4: CSV extracts of the feature table
    # =========================================
    ex = [c for c in EXTRACT_COLS if c not in ["archetype"] + HELD_COLS]
    full = (pd.read_parquet(FEATURES_PATH, columns=["wid"] + ex).merge(labels[["wid", "archetype"]], on="wid")
            .merge(held[["wid"] + HELD_COLS], on="wid", how="left"))
    sample = full[full.wid % 100 == 7]
    top = pd.concat([full.nlargest(500, "usd_vol"), full.nlargest(250, "pnl"), full.nsmallest(250, "pnl")]).drop_duplicates("wid")
    for frame, name in [(sample, "wallet_features_sample1pct"), (top, "wallet_features_top")]:
        frame[EXTRACT_COLS].to_csv(f"{RESULTS}/{name}.csv", index=False, float_format="%.5g")
    log(f"extracts written: sample {len(sample):,} rows, top {len(top):,} rows")








if __name__ == "__main__":
    main()
