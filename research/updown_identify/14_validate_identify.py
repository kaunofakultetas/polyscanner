############################################################
#  [*] 14_validate_identify — identify.py on held-out truth
#
#  Runs the production function itself (identify.py, pure
#  python) end to end on the catalog overlap's TEST markets
#  (windows starting on/after SPLIT), with only what
#  production would have:
#
#    registry path — REGISTRY learned on TRAIN only
#                    (results/creation_registry.csv), starts
#                    from SequenceTracker fed in chain order
#    elimination   — every TEST market re-sent from a fresh,
#                    unknown account (a rotation: the old
#                    account stays in the registry but stops
#                    creating), the batch = all preparations
#                    within ±30 s: is it the one missing
#                    series?
#    fallback path — every series account treated as UNKNOWN
#                    in turn: horizon from its creation
#                    cadence (history = its previous TEST
#                    creations), asset from (a) its first n
#                    resolved TEST windows against the 1m
#                    Binance proxies of all candidates
#                    (learn_account / outcome_match) and (b)
#                    the live price path of each of its TEST
#                    markets with fills at τ seconds into the
#                    window (asset_from_prices with the
#                    COMOVE_MARGIN rule, 1s klines — why
#                    identify() does not use it)
#
#  Writes
#
#    results/identify_registry.csv   per horizon × asset:
#                                    n, exact match share
#    results/identify_elimination.csv per horizon: applies,
#                                    correct when it applies
#    results/identify_fallback.csv   outcome-match labels per
#                                    account and n windows
#    results/identify_comove.csv     live co-movement per
#                                    horizon × τ: declared,
#                                    accuracy (asset_from_prices)
############################################################


import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/updown_identify")
import identify as ident  # noqa: E402
from identify_common import ASSETS, CACHE, HORIZON_S, RESULTS, SYMBOLS, Klines, proxy_move, sigma_1m, wilson  # noqa: E402

SPLIT = 1776816000
NS = [5, 10, 20, 30, 50]
TAUS = {"5m": [15, 30, 60, 120], "15m": [15, 30, 60, 120, 300], "4h": [60, 300, 900, 1800]}
SAMPLE_PER_CELL = 150

# the ratio rule the co-movement check declares at
COMOVE_MARGIN = 3.0








############################################################
# kline_callables
############################################################
#
# price(candidate, t) / sigma(candidate, t) / proxy(candidate,
# start, end) → (up, move bp) closures over research Klines —
# the stand-ins for production's Binance feed that
# identify.py expects.
#
# Used by:
#   - main (below)
############################################################

def kline_callables(t0, t1, candidates):
    k1s, k1m = {}, {}
    for c in candidates:
        market, symbol = SYMBOLS.get(c, ("spot", f"{c}USDT"))
        k1m[c] = Klines(symbol, "1m", t0, t1)
        if c in ASSETS:
            k1s[c] = Klines(symbol, "1s", t0, t1) if market == "spot" else k1m[c]
    sig_cache = {}

    def price(c, t):
        k = k1s.get(c)
        v = float(k.before(t)) if k is not None else np.nan
        return None if not np.isfinite(v) else v

    def sigma(c, t):
        key = (c, int(t) // 60)
        if key not in sig_cache:
            v = float(sigma_1m(k1m[c], np.array([t]))[0])
            sig_cache[key] = None if not np.isfinite(v) or v <= 0 else v
        return sig_cache[key]

    def proxy(c, s, e):
        up, move = proxy_move(k1m[c], np.array([s]), np.array([e]))
        return None if not np.isfinite(up[0]) else (int(up[0]), float(move[0]))

    return price, sigma, proxy, [c for c in candidates if np.isfinite(k1m[c].c).any()]








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    reg = pd.read_csv(f"{RESULTS}/creation_registry.csv")
    registry = {r.sender: (r.asset, r.horizon) for r in reg.itertuples()}
    d = pd.read_parquet(f"{CACHE}/creation_catalog.parquet")
    d = d[d.asset.notna()].sort_values(["block", "log_index"]).reset_index(drop=True)
    test = d[d.start >= SPLIT].copy()


    # STEP 1: registry path, starts from the SequenceTracker
    # ======================================================
    tracker = ident.SequenceTracker()
    starts = {}
    out = []
    for r in test.itertuples():
        if r.sender in registry:
            s, flag, updates = tracker.add(r.sender, registry[r.sender][1], r.condition_id, r.ts)
            starts[r.condition_id] = (s, flag)
            starts.update(updates)
    for r in test.itertuples():
        res = ident.identify(r.ts, r.sender, registry=registry, start=starts.get(r.condition_id))
        out.append({"horizon": r.horizon, "asset": r.asset, "flagged": res is not None and res.confidence < 0.5,
                    "series_ok": res is not None and (res.asset, res.horizon) == (r.asset, r.horizon),
                    "ok": res is not None and (res.asset, res.horizon, res.start, res.end)
                    == (r.asset, r.horizon, int(r.start), int(r.end))})
    o = pd.DataFrame(out)
    tab = o.groupby(["horizon", "asset"]).agg(n=("ok", "size"), series_ok=("series_ok", "sum"), ok=("ok", "sum"),
                                              flagged=("flagged", "sum"),
                                              ok_unflagged=("ok", lambda x: x[~o.loc[x.index, "flagged"]].sum())).reset_index()
    tot = tab.drop(columns=["horizon", "asset"]).sum()
    tab = pd.concat([tab, pd.DataFrame([{"horizon": "all", "asset": "all", **tot.to_dict()}])], ignore_index=True)
    tab["series_accuracy"] = tab.series_ok / tab.n
    tab["exact_accuracy"] = tab.ok / tab.n
    tab["exact_accuracy_unflagged"] = tab.ok_unflagged / (tab.n - tab.flagged)
    tab[["exact_lo", "exact_hi"]] = [wilson(k, n) for k, n in zip(tab.ok, tab.n)]
    tab[["series_lo", "series_hi"]] = [wilson(k, n) for k, n in zip(tab.series_ok, tab.n)]
    tab.to_csv(f"{RESULTS}/identify_registry.csv", index=False)
    print(tab.to_string())


    # STEP 1.5: slot elimination — each market re-sent from a
    # fresh account; its batch = the preparations within ±30 s
    # with this one's sender replaced
    # ========================================================
    order = np.argsort(test.ts.values)
    ts_sorted = test.ts.values[order]
    senders = test.sender.values
    rows = []
    for i, r in enumerate(test.itertuples()):
        if r.sender not in registry:
            continue
        lo, hi = np.searchsorted(ts_sorted, [r.ts - 30, r.ts + 30 + 1])
        batch = [("0xrotated" if j == i else senders[j], int(test.ts.values[j])) for j in order[lo:hi]]
        res = ident.identify(r.ts, "0xrotated", registry=registry, batch=batch, start=starts.get(r.condition_id))
        rows.append({"horizon": r.horizon, "applies": res is not None,
                     "ok": res is not None and (res.asset, res.horizon, res.start) == (r.asset, r.horizon, int(r.start))})
    el = pd.DataFrame(rows)
    et = el.groupby("horizon").agg(n=("ok", "size"), applies=("applies", "mean"), correct=("ok", "sum"),
                                   n_applies=("applies", "sum")).reset_index()
    et["accuracy_when_applies"] = et.correct / et.n_applies.clip(lower=1)
    et.to_csv(f"{RESULTS}/identify_elimination.csv", index=False)
    print(et.to_string())


    # STEP 2: fallback — each account as unknown: cadence +
    # outcome matching over its first n resolved windows
    # =====================================================
    extra = ["ADA", "LINK", "AVAX", "LTC", "TRX", "DOT", "BCH", "SUI", "TON", "SHIB", "PEPE", "XLM", "HBAR",
             "NEAR", "APT", "ARB", "OP", "UNI", "AAVE", "ETC", "FIL", "ATOM", "ICP", "WIF", "BONK", "ENA",
             "TAO", "ZEC", "SEI", "TIA", "INJ", "WLD", "ONDO", "FET", "RENDER", "PAXG", "TRUMP", "PENGU",
             "VIRTUAL", "POL", "ALGO", "JUP", "CRV", "LDO", "PUMP", "XAUT", "MNT", "KAS", "FLOKI", "WLFI"]
    price, sigma, proxy, cands = kline_callables(int(test.start.min()) - 7200, int(test.end.max()) + 60,
                                                 ASSETS + extra)
    print(f"candidates: {len(cands)}")
    rows = []
    for sender, g in test.groupby("sender"):
        g = g.sort_values("start")
        res = g[g.winning_index.notna()]
        for n in NS:
            wins = [(int(a), int(b), int(w == 0)) for a, b, w in
                    zip(res.start.values[:n], res.end.values[:n], res.winning_index.values[:n])]
            lab = ident.learn_account(g.ts.tolist()[:n + 1], wins, cands, proxy)
            rows.append({"sender": sender, "asset": g.asset.iloc[0], "horizon": g.horizon.iloc[0], "n": n,
                         "label_asset": lab[0] if lab else None, "label_horizon": lab[1] if lab else None,
                         "margin": lab[2] if lab else np.nan,
                         "ok": bool(lab) and lab[0] == g.asset.iloc[0] and lab[1] == g.horizon.iloc[0]})
    fb = pd.DataFrame(rows)
    fb.to_csv(f"{RESULTS}/identify_fallback.csv", index=False)
    print(fb.groupby(["horizon", "n"]).agg(labelled=("label_asset", lambda s: s.notna().mean()),
                                           correct=("ok", "mean")).to_string())


    # STEP 3: live co-movement through identify() — a sample
    # of TEST markets with fills, per horizon × τ
    # ======================================================
    fm = pd.read_parquet(f"{CACHE}/fills_markets.parquet")
    fills = pd.read_parquet(f"{CACHE}/fills.parquet", columns=["mk", "epoch", "p1"])
    t2 = test.merge(fm[["mk", "condition_id"]], on="condition_id")
    t2 = t2[t2.mk.isin(fills.mk.unique())]
    samp = t2.sample(frac=1, random_state=7).groupby(["horizon", "asset"]).head(SAMPLE_PER_CELL // 7 + 1)
    by_mk = {k: list(zip(v.epoch.values, v.p1.values)) for k, v in fills[fills.mk.isin(samp.mk)].groupby("mk")}
    rows = []
    for r in samp.itertuples():
        f = by_mk.get(r.mk, [])
        for tau in TAUS[r.horizon]:
            now = int(r.start) + tau
            res = ident.asset_from_prices([x for x in f if x[0] < now], int(r.start), int(r.end), ASSETS, price, sigma)
            declared = res is not None and res[1] >= COMOVE_MARGIN
            rows.append({"horizon": r.horizon, "asset": r.asset, "tau": tau, "declared": declared,
                         "ok": declared and res[0] == r.asset})
    cm = pd.DataFrame(rows)
    s = cm.groupby(["horizon", "tau"]).agg(n=("ok", "size"), declared=("declared", "mean"),
                                          correct=("ok", "sum"), n_decl=("declared", "sum")).reset_index()
    s["accuracy_declared"] = s.correct / s.n_decl.clip(lower=1)
    s.to_csv(f"{RESULTS}/identify_comove.csv", index=False)
    print(s.to_string())








if __name__ == "__main__":
    main()
