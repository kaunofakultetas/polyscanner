############################################################
#  [*] 10_production_rules — archetypes from WalletMarket
#  aggregates only, checked against the research labels
#
#  Production's WalletStats is rebuilt from WalletMarket
#  (per wallet × market sums: n_trades, n_maker, usd_vol,
#  usd_maker, usd_buy, cash, tok1, usd/tok/ptok per token1
#  direction, first_at, last_at) — no per-fill data, so the
#  research rules' hour entropy, fills per ACTIVE day,
#  median fill and both-outcome buys are unavailable. This
#  script defines PROD_RULES over WalletMarket-computable
#  features only (substitutes: fills per day of the active
#  SPAN, mean fill = usd_vol / n_trades, no hour-entropy
#  gate, set trades as the only arbitrage evidence, whale
#  size gate on the MEAN fill at $5k instead of the median
#  at $2k — the value that best matches the research label)
#  and measures how often they reproduce 04_segments.py's
#  labels (per-archetype recall / precision, by wallets and
#  by volume).
#
#    results/prod_confusion.csv, prod_agreement.csv,
#    prod_agreement_total.csv
#
#    python3 /research/traders/10_production_rules.py
############################################################


import pandas as pd

from traders_common import study_connect, save, log, FEATURES_PATH, ARCHETYPES_PATH

# The production rules, first match wins. Every input is a
# WalletMarket aggregate (see FINDINGS.md, production spec)
PROD_RULES = [
    ("market_maker",
     lambda f: (f.n_trades >= 1000) & (f.maker_share >= 0.75) & (f.two_sided_share >= 0.5) & (f.round_trip_ratio >= 0.25)),
    ("hft_updown_bot",
     lambda f: (f.share_crypto_updown >= 0.8) & (f.n_trades >= 5000) & (f.fills_per_span_day >= 100)),
    ("arbitrageur",
     lambda f: (f.set_share >= 0.3) & (f.n_set_events >= 5)),
    ("insider_like",
     lambda f: (f.n_markets <= 10) & (f.span_days <= 60) & (f.max_longshot_win >= 10000)
               & (f.max_longshot_win >= 0.5 * f.pnl.clip(lower=0))),
    ("pro_trader",
     lambda f: (f.n_trades >= 5000) & (f.usd_vol >= 100_000)),
    ("whale",
     lambda f: (f.usd_vol >= 1_000_000) | ((f.mean_trade_usd >= 5000) & (f.n_trades >= 20))),
    ("updown_retail",
     lambda f: f.share_crypto_updown >= 0.8),
    ("category_specialist",
     lambda f: (f.n_markets >= 20) & (f.top_category_share >= 0.9) & ~f.top_category.isin(["other", "crypto_updown"])),
    ("active_retail",
     lambda f: (f.n_markets >= 20) | (f.usd_vol >= 10000)),
    ("casual",
     lambda f: pd.Series(True, index=f.index)),
]

COLS = ["wid", "n_trades", "maker_share", "two_sided_share", "round_trip_ratio", "share_crypto_updown", "span_days",
        "set_share", "n_set_events", "n_markets", "max_longshot_win", "pnl", "usd_vol", "mean_trade_usd",
        "top_category_share", "top_category"]








############################################################
# prod_labels
############################################################
#
# The first matching PROD_RULES name per wallet.
#
# Used by:
#   - main (below)
############################################################

def prod_labels(f):
    label = pd.Series(pd.NA, index=f.index, dtype="object")
    for name, rule in PROD_RULES:
        label[rule(f).fillna(False).astype(bool) & label.isna()] = name
    return label








############################################################
# main
############################################################
#
# Features → production labels → confusion and agreement.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    study_connect()
    f = pd.read_parquet(FEATURES_PATH, columns=COLS)
    f["fills_per_span_day"] = f.n_trades / f.span_days.clip(lower=1.0)
    f = f.merge(pd.read_parquet(ARCHETYPES_PATH, columns=["wid", "archetype"]), on="wid")
    f["prod"] = prod_labels(f)
    conf = pd.crosstab(f.archetype, f["prod"])
    save(conf.reset_index(), "prod_confusion")
    rows = []
    for a in sorted(set(f.archetype) | set(f["prod"])):
        tp = (f.archetype == a) & (f["prod"] == a)
        rows.append({"archetype": a, "research_wallets": int((f.archetype == a).sum()),
                     "prod_wallets": int((f["prod"] == a).sum()),
                     "recall": tp.sum() / max((f.archetype == a).sum(), 1),
                     "precision": tp.sum() / max((f["prod"] == a).sum(), 1),
                     "recall_vol": f.usd_vol[tp].sum() / max(f.usd_vol[f.archetype == a].sum(), 1e-9)})
    save(pd.DataFrame(rows), "prod_agreement")
    same = f.archetype == f["prod"]
    log(f"agreement: {same.mean():.4f} of wallets, {f.usd_vol[same].sum() / f.usd_vol.sum():.4f} of volume")
    save(pd.DataFrame([{"wallet_agreement": same.mean(), "volume_agreement": f.usd_vol[same].sum() / f.usd_vol.sum()}]),
         "prod_agreement_total")








if __name__ == "__main__":
    main()
