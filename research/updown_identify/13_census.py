############################################################
#  [*] 13_census — the creating accounts after the catalog
#
#  The registry of 05_creation_rule.py was learned on the
#  catalog overlap (April 2026). After the catalog every
#  market exists only on chain, so this checks out of sample
#  whether the registry still holds, and labels the accounts
#  it does not know:
#
#    census   — the preparations of the UTC 00:00 / 12:00
#               window slots (every series creates a market
#               there) from 2026-05-04 to the chain head
#               (cache/creation_chain.parquet): per slot, the
#               accounts seen and whether the registry knows
#               them
#    horizon  — of every reporting account on each fetched
#               resolution day (cache/resolution_chain.jsonl,
#               whole UTC days): the median gap between its
#               consecutive resolutions (one market per slot
#               → the gap IS the horizon); the majority over
#               days labels the account
#    asset    — its resolved outcomes that day vs the 1m
#               Binance proxy of every candidate (7 assets +
#               50 spot pairs + 11 USD-M TradFi perpetuals),
#               over the windows every compared candidate has
#               klines for — per day, and pooled per account
#               over the whole days, the blocks after every 4h
#               boundary since 08-07 (cache/resolution_4h
#               .jsonl: 6 more windows a day for 4h accounts)
#               and the census markets discovery already
#               resolved (chain.csv, May → July). For registry
#               accounts this re-validates the registry months
#               after it was learned, for new ones it labels
#               them
#
#  The reporter of a resolution IS the account that created
#  the market (checked on the census markets that resolved on
#  a fetched day). Writes
#
#    results/census_daily.csv      accounts per census slot
#    results/census_accounts.csv   one row per census account
#                                  (first / last slot seen)
#    results/census_labels.csv     one row per (reporting
#                                  account, resolution day):
#                                  horizon, asset, margin,
#                                  agreement, runner-up
#    results/census_pooled.csv     one row per account over
#                                  all its resolved windows
#    results/registry_full.csv     the registry to ship, with
#                                  validity periods
############################################################


import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/updown_identify")
from identify_common import ASSETS, CACHE, RESULTS, SYMBOLS, Klines, eps_for, proxy_move  # noqa: E402

LEAD = 86_064
RES_DELAY = 25

# horizons a resolver account could run (1h / 1d included so
# a new kind of series would show up, not be forced into 5m)
CADENCES = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}

# the 50 extra spot candidates and the USD-M TradFi perps of
# 09_binance.py
EXTRA = [
    "ADA", "LINK", "AVAX", "LTC", "TRX", "DOT", "BCH", "SUI", "TON", "SHIB", "PEPE", "XLM", "HBAR",
    "NEAR", "APT", "ARB", "OP", "UNI", "AAVE", "ETC", "FIL", "ATOM", "ICP", "WIF", "BONK", "ENA",
    "TAO", "ZEC", "SEI", "TIA", "INJ", "WLD", "ONDO", "FET", "RENDER", "PAXG", "TRUMP", "PENGU",
    "VIRTUAL", "POL", "ALGO", "JUP", "CRV", "LDO", "PUMP", "XAUT", "MNT", "KAS", "FLOKI", "WLFI",
]
FUTURES = ["XAU", "XAG", "TSLA", "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "COIN", "MSTR"]

TOPIC_REPORT = "0xc50439cd283e6353c0e168fc9138df7f9d5ef15bd02cc0e63cb80f5e474b2e27"








############################################################
# decode_resolutions
############################################################
#
# resolution JSONL → one row per CTF ConditionResolution of
# the crypto resolver: condition_id, question_id, ts, block,
# up (payout vector [1, 0]), reporter (topic1 of the
# resolver's report event just before it in the same
# transaction).
#
# Used by:
#   - main (below)
############################################################

def decode_resolutions(path):
    rows = []
    if not os.path.exists(path):
        return pd.DataFrame(columns=["condition_id", "question_id", "ts", "block", "up", "reporter"])
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            logs = sorted(r["logs"], key=lambda l: (int(l["blockNumber"], 16), int(l["logIndex"], 16)))
            last_report = {}
            for l in logs:
                h = l["transactionHash"]
                if l["topics"][0] == TOPIC_REPORT:
                    last_report[h] = "0x" + l["topics"][1][-40:].lower()
                    continue
                d = l["data"][2:]
                payouts = [int(d[i:i + 64], 16) for i in range(192, len(d), 64)]
                rows.append({"condition_id": "0x" + l["topics"][1][2:].lower(),
                             "question_id": "0x" + l["topics"][3][2:].lower(),
                             "ts": int(l["blockTimestamp"], 16), "block": int(l["blockNumber"], 16),
                             "up": float(payouts == [1, 0]) if payouts in ([1, 0], [0, 1]) else np.nan,
                             "reporter": last_report.get(h)})
    return pd.DataFrame(rows).drop_duplicates("condition_id")








############################################################
# cadence_horizon
############################################################
#
# Sorted resolution times of one account on one day → the
# horizon whose length is nearest the median gap (None if
# the median is more than 20% off every horizon).
#
# Used by:
#   - main (below)
############################################################

def cadence_horizon(ts):
    gaps = np.diff(np.sort(ts))
    if len(gaps) == 0:
        return None, np.nan
    med = float(np.median(gaps))
    name = min(CADENCES, key=lambda h: abs(med - CADENCES[h]))
    return (name if abs(med - CADENCES[name]) <= 0.2 * CADENCES[name] else None), med








############################################################
# match_asset
############################################################
#
# One account's resolved windows (start, end, up) → the
# log-likelihood of every candidate over the windows EVERY
# compared candidate has klines for (a candidate covering
# < 90% of the windows is dropped — a likelihood over fewer
# windows would look better), each window weighted by the
# candidate's move size (the TRAIN ε table of
# 11_outcome_match.py): the best and second-best candidate,
# the margin (nats) and both agreement rates.
#
# Used by:
#   - main (below)
############################################################

def match_asset(w, klines, eps):
    prox = {c: proxy_move(k, w.start.values, w.end.values) for c, k in klines.items()}
    prox = {c: pm for c, pm in prox.items() if np.isfinite(pm[0]).mean() >= 0.9}
    if len(prox) < 2:
        return None
    P = np.column_stack([pm[0] for pm in prox.values()])
    E = eps_for(np.column_stack([pm[1] for pm in prox.values()]), eps)
    common = np.isfinite(P).all(axis=1)
    if common.sum() < 3:
        return None
    hit = P[common] == w.up.values[common][:, None]
    ll = np.where(hit, np.log(1 - E[common]), np.log(E[common])).sum(axis=0)
    names = list(prox)
    order = np.argsort(-ll)
    return {"asset_match": names[order[0]], "second": names[order[1]],
            "margin_nats": float(ll[order[0]] - ll[order[1]]),
            "agreement": float(hit[:, order[0]].mean()), "agreement_second": float(hit[:, order[1]].mean()),
            "n_windows": int(common.sum()), "n_candidates": len(names)}








############################################################
# candidate_klines
############################################################
#
# {candidate: Klines(1m)} over [t0, t1] for every candidate
# with data there.
#
# Used by:
#   - main (below)
############################################################

def candidate_klines(t0, t1):
    out = {}
    for cand in ASSETS + EXTRA + FUTURES:
        market, symbol = SYMBOLS.get(cand, ("um" if cand in FUTURES else "spot", f"{cand}USDT"))
        k = Klines(symbol, "1m", t0, t1)
        if np.isfinite(k.c).any():
            out[cand] = k
    return out








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    pd.set_option("display.width", 250)
    reg = pd.read_csv(f"{RESULTS}/creation_registry.csv")[["sender", "asset", "horizon"]]
    known = dict(zip(reg.sender, zip(reg.asset, reg.horizon)))
    cen = pd.read_parquet(f"{CACHE}/creation_chain.parquet")
    cen["slot"] = (np.round((cen.ts + LEAD) / 300) * 300).astype("int64")
    cen["slot_utc"] = pd.to_datetime(cen.slot, unit="s").dt.strftime("%Y-%m-%d %H:%M")
    cen["known"] = cen.sender.isin(known)


    # STEP 1: per census slot — markets, accounts, known ones
    # =======================================================
    daily = cen.groupby("slot_utc").agg(markets=("condition_id", "size"), accounts=("sender", "nunique"),
                                        known_markets=("known", "sum")).reset_index()
    daily["known_accounts"] = cen[cen.known].groupby("slot_utc").sender.nunique().reindex(daily.slot_utc).fillna(0).values
    daily.to_csv(f"{RESULTS}/census_daily.csv", index=False)
    acc = cen.groupby("sender").agg(first_slot=("slot_utc", "min"), last_slot=("slot_utc", "max"),
                                    census_slots=("slot", "nunique"), markets=("condition_id", "size")).reset_index()
    acc["registry"] = acc.sender.map(lambda s: "/".join(known[s]) if s in known else "")
    acc.to_csv(f"{RESULTS}/census_accounts.csv", index=False)
    print(f"census: {len(daily)} slots, {len(acc)} accounts ({acc.registry.ne('').sum()} in the registry)")


    # STEP 2: the resolution days — reporter = creator check
    # ======================================================
    res = decode_resolutions(f"{CACHE}/resolution_chain.jsonl")
    res = res[res.reporter.notna()].copy()
    res["day"] = pd.to_datetime(res.ts, unit="s").dt.strftime("%Y-%m-%d")
    both = cen.merge(res[["condition_id", "reporter"]], on="condition_id")
    print(f"resolutions: {len(res):,} on days {sorted(res.day.unique())}; census markets among them: "
          f"{len(both)}, reporter == creator: {(both.reporter == both.sender).mean():.4f}")


    # STEP 3: per (reporter, day) — horizon from the cadence,
    # windows, asset by outcome matching
    # =======================================================
    eps = pd.read_csv(f"{RESULTS}/outcome_eps.csv").eps.values
    rows = []
    for day, g_day in res.groupby("day"):
        if len(g_day) < 500:
            continue
        d0 = int(pd.Timestamp(day, tz="UTC").timestamp())
        klines = candidate_klines(d0 - 86400, d0 + 2 * 86400)
        print(f"{day}: {g_day.reporter.nunique()} reporters, {len(klines)} candidates with klines", flush=True)
        for rep, g in g_day.groupby("reporter"):
            h, med = cadence_horizon(g.ts.values)
            row = {"reporter": rep, "day": day, "resolutions": len(g), "median_gap_s": med, "horizon": h,
                   "registry": "/".join(known[rep]) if rep in known else ""}
            if h is not None:
                H = CADENCES[h]
                w = g[g.up.notna()].copy()
                w["end"] = (np.round((w.ts - RES_DELAY) / H) * H).astype("int64")
                w["start"] = w.end - H
                m = match_asset(w.drop_duplicates("start"), klines, eps)
                if m:
                    row.update(m)
            rows.append(row)
    lab = pd.DataFrame(rows)
    lab["registry_confirmed"] = [(r == f"{a}/{h}") if r else np.nan
                                 for r, a, h in zip(lab.registry, lab.get("asset_match"), lab.horizon)]
    lab.to_csv(f"{RESULTS}/census_labels.csv", index=False)
    print(lab.sort_values(["day", "horizon", "asset_match"]).to_string())


    # STEP 4: pooled per account — every resolved window of
    # the account: whole days, 4h boundaries, and the census
    # markets discovery resolved (chain.csv)
    # ======================================================
    hz = lab[lab.horizon.notna()].groupby("reporter").horizon.agg(lambda x: x.mode().iloc[0]).to_dict()
    for r, (a, h) in known.items():
        hz.setdefault(r, h)
    r4 = decode_resolutions(f"{CACHE}/resolution_4h.jsonl")
    allres = pd.concat([res, r4[r4.reporter.notna()]]).drop_duplicates("condition_id")
    allres["H"] = allres.reporter.map(hz).map(CADENCES)
    allres = allres[allres.H.notna() & allres.up.notna()]
    allres["end"] = (np.round((allres.ts - RES_DELAY) / allres.H) * allres.H).astype("int64")
    allres["start"] = allres.end - allres.H.astype("int64")
    wins = [allres.rename(columns={"reporter": "sender"})[["sender", "start", "end", "up"]]]
    ch = pd.read_csv(f"{CACHE}/chain.csv", usecols=["condition_id", "winning_index"]).dropna()
    c = cen[["condition_id", "sender", "ts"]].merge(ch, on="condition_id")
    c["H"] = c.sender.map(hz).map(CADENCES)
    c = c[c.H.notna()]
    c["start"] = (np.round((c.ts + LEAD) / c.H) * c.H).astype("int64")
    c["end"] = c.start + c.H.astype("int64")
    c["up"] = (c.winning_index == 0).astype(float)
    wins.append(c[["sender", "start", "end", "up"]])
    w = pd.concat(wins).drop_duplicates(["sender", "start"])
    klines = candidate_klines(int(w.start.min()) - 3600, int(w.end.max()) + 3600)
    prow = []
    for sender, g in w.groupby("sender"):
        m = match_asset(g, klines, eps) or {}
        prow.append({"sender": sender, "horizon": hz.get(sender), "windows": len(g),
                     "first_window": pd.to_datetime(g.start.min(), unit="s"),
                     "last_window": pd.to_datetime(g.start.max(), unit="s"),
                     "registry": "/".join(known[sender]) if sender in known else "", **m})
    pooled = pd.DataFrame(prow)
    pooled["registry_confirmed"] = [(r == f"{a}/{h}") if r else np.nan
                                    for r, a, h in zip(pooled.registry, pooled.get("asset_match"), pooled.horizon)]
    pooled.to_csv(f"{RESULTS}/census_pooled.csv", index=False)
    print(pooled.sort_values(["horizon", "asset_match"]).to_string())


    # STEP 5: the registry to ship — the catalog accounts with
    # their census validity, plus every newer account labelled
    # decisively (pooled margin ≥ ln 1000)
    # ========================================================
    first_last = acc.set_index("sender")[["first_slot", "last_slot"]]
    old = reg.merge(first_last, left_on="sender", right_index=True, how="left").assign(
        source="catalog slugs (2026-04 truth)")
    good = pooled[(pooled.registry == "") & (pooled.margin_nats >= np.log(1000)) & pooled.horizon.notna()]
    new = (good.rename(columns={"asset_match": "asset"})[["sender", "asset", "horizon", "margin_nats", "windows"]]
           .merge(first_last, left_on="sender", right_index=True, how="left")
           .assign(source="outcome match on chain resolutions (13_census)"))
    full = pd.concat([old, new], ignore_index=True)
    full.to_csv(f"{RESULTS}/registry_full.csv", index=False)
    print(full.to_string())








if __name__ == "__main__":
    main()
