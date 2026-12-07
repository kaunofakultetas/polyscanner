############################################################
#  [*] 11_outcome_match — a series' asset from its outcomes
#
#  The fallback for a smart account the registry does not
#  know yet (a new series, a rotated account): once a few of
#  its markets have resolved, compare their outcomes with the
#  Binance proxy outcome of every candidate asset over the
#  same windows. The true asset agrees ~97-99.9% of the time
#  (crypto_updown FINDINGS §2), a wrong one far less.
#
#  Per candidate c the log-likelihood of n resolved windows
#
#    L_c = Σ_w log(ε(m_c,w) + (1 − 2ε(m_c,w))·[y_w = proxy_c,w])
#
#  (windows with a missing proxy are skipped), where m_c,w is
#  the size of candidate c's Binance move in that window:
#  tiny moves are coin flips between the proxy and the
#  resolving feed, big ones decisive. The ε table per move
#  bin (identify_common.MOVE_BINS) is 1 − the true asset's
#  agreement on TRAIN (results/outcome_eps.csv). The series
#  is declared c* = argmax L_c once L_c* − L_second ≥ log(LR). Evaluated on the truth windows (start ≥ SPLIT =
#  TEST) with 1m klines only — the feed production would
#  keep — against two candidate sets: `seven` (the 7 listed
#  assets: a rotated account of a known asset) and `all`
#  (+ 50 other large Binance USDT pairs where Binance has
#  them: a brand-new asset).
#
#  Writes
#
#    results/outcome_agreement.csv  true series × candidate
#                                   agreement (TEST)
#    results/outcome_accuracy.csv   accuracy of argmax L over
#                                   n consecutive windows
#    results/outcome_declare.csv    the sequential rule: share
#                                   declared, accuracy, windows
#                                   and hours to declaration
############################################################


import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/updown_identify")
from identify_common import (ASSETS, CACHE, MOVE_BINS, RESULTS, SYMBOLS, Klines, eps_for,  # noqa: E402
                             proxy_move, wilson)

SPLIT = 1776816000

# the 50 extra candidates of 09_binance.py (spot USDT pairs)
EXTRA = [
    "ADA", "LINK", "AVAX", "LTC", "TRX", "DOT", "BCH", "SUI", "TON", "SHIB", "PEPE", "XLM", "HBAR",
    "NEAR", "APT", "ARB", "OP", "UNI", "AAVE", "ETC", "FIL", "ATOM", "ICP", "WIF", "BONK", "ENA",
    "TAO", "ZEC", "SEI", "TIA", "INJ", "WLD", "ONDO", "FET", "RENDER", "PAXG", "TRUMP", "PENGU",
    "VIRTUAL", "POL", "ALGO", "JUP", "CRV", "LDO", "PUMP", "XAUT", "MNT", "KAS", "FLOKI", "WLFI",
]

NS = [1, 2, 3, 5, 8, 12, 20, 30, 50]
LRS = [100, 1000, 10000]








############################################################
# candidate_proxies
############################################################
#
# The windows table w (start, end) → {candidate: (proxy_up,
# move bp) arrays} from 1m klines; candidates without data
# over the span are dropped.
#
# Used by:
#   - main (below)
############################################################

def candidate_proxies(w):
    t0, t1 = int(w.start.min()), int(w.end.max())
    out = {}
    for c in ASSETS + EXTRA:
        market, symbol = SYMBOLS.get(c, ("spot", f"{c}USDT"))
        k = Klines(symbol, "1m", t0, t1)
        p, m = proxy_move(k, w.start.values, w.end.values)
        if np.isfinite(p).mean() > 0.5:
            out[c] = (p, m)
    return out








############################################################
# loglik
############################################################
#
# (windows × candidates) matrix of per-window log-likelihood
# contributions: log(1 − ε) on agreement, log ε on
# disagreement with ε from each candidate's move size (eps
# table), 0 where the proxy is missing.
#
# Used by:
#   - main (below)
############################################################

def loglik(y, prox, move, eps):
    e = eps_for(move, eps)
    agree = prox == y[:, None]
    ll = np.where(agree, np.log(1 - e), np.log(e))
    return np.where(np.isnan(prox), 0.0, ll)








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    t = pd.read_parquet(f"{CACHE}/truth.parquet")
    t = t[t.winning_index.notna()].copy()
    t["y"] = (t.winning_index == 0).astype(float)
    t = t.sort_values(["horizon", "asset", "start"]).reset_index(drop=True)


    # STEP 1: the proxy outcome of every candidate, per window
    # ========================================================
    wins = t[["start", "end"]].drop_duplicates().sort_values(["start", "end"]).reset_index(drop=True)
    prox = candidate_proxies(wins)
    cands = list(prox)
    print(f"candidates with klines: {len(cands)}: {' '.join(cands)}")
    P = np.column_stack([prox[c][0] for c in cands])
    M = np.column_stack([prox[c][1] for c in cands])
    key = pd.MultiIndex.from_frame(wins)
    row = key.get_indexer(pd.MultiIndex.from_frame(t[["start", "end"]]))
    t_prox, t_move = P[row], M[row]


    # STEP 2: agreement of each true series with each candidate
    # =========================================================
    train, test = t.start.values < SPLIT, t.start.values >= SPLIT
    agree = (t_prox == t.y.values[:, None]).astype(float)
    agree[np.isnan(t_prox)] = np.nan
    rows = []
    for (h, a), g in t.groupby(["horizon", "asset"]):
        idx = g.index.values
        for period, mask in (("train", train), ("test", test)):
            sel = idx[mask[idx]]
            for j, c in enumerate(cands):
                rows.append({"horizon": h, "asset": a, "period": period, "candidate": c,
                             "n": int(np.isfinite(agree[sel, j]).sum()), "agreement": np.nanmean(agree[sel, j])})
    ag = pd.DataFrame(rows)
    ag.to_csv(f"{RESULTS}/outcome_agreement.csv", index=False)
    true_ag = ag[(ag.asset == ag.candidate)]


    # STEP 2.1: the move-size ε table — the true asset's TRAIN
    # disagreement per move bin, pooled over horizons
    # ========================================================
    tj = np.array([cands.index(a) for a in t.asset])
    own_p, own_m = t_prox[np.arange(len(t)), tj], t_move[np.arange(len(t)), tj]
    ok = train & np.isfinite(own_p)
    b = np.digitize(own_m[ok], MOVE_BINS)
    dis = (own_p[ok] != t.y.values[ok])
    eps = np.clip([dis[b == i].mean() for i in range(len(MOVE_BINS) + 1)], 0.002, 0.5)
    pd.DataFrame({"move_bp_from": [0] + MOVE_BINS, "move_bp_to": MOVE_BINS + [np.inf], "eps": eps,
                  "n": [int((b == i).sum()) for i in range(len(MOVE_BINS) + 1)]}).to_csv(
        f"{RESULTS}/outcome_eps.csv", index=False)
    print("true-asset agreement:")
    print(true_ag.pivot_table(index=["horizon", "asset"], columns="period", values="agreement").round(4).to_string())
    wrong = ag[(ag.asset != ag.candidate) & (ag.period == "test")]
    print("best wrong candidate (test):")
    print(wrong.loc[wrong.groupby(["horizon", "asset"]).agreement.idxmax()].round(4).to_string())
    print(f"eps per move bin (train): {np.round(eps, 4).tolist()}")


    # STEP 3: argmax over n consecutive TEST windows, for
    # both candidate sets
    # ===================================================
    acc_rows, dec_rows = [], []
    sets = {"seven": [cands.index(c) for c in ASSETS], "all": list(range(len(cands)))}
    for (cset, cols), ((h, a), g) in ((c, x) for c in sets.items() for x in t[test].groupby(["horizon", "asset"])):
        idx = g.index.values
        ll = loglik(t.y.values[idx], t_prox[idx][:, cols], t_move[idx][:, cols], eps)
        truth_j = cols.index(cands.index(a))
        for n in NS:
            blocks = len(idx) // n
            if blocks == 0:
                continue
            s = ll[:blocks * n].reshape(blocks, n, -1).sum(axis=1)
            pred = s.argmax(axis=1)
            acc_rows.append({"candidates": cset, "horizon": h, "asset": a, "n_windows": n, "blocks": blocks,
                             "correct": int((pred == truth_j).sum())})


        # STEP 3.1: the sequential rule — accumulate windows
        # from every 50th start until the LR margin is met
        for lr in LRS:
            for s0 in range(0, len(idx) - 1, 50):
                cum = np.cumsum(ll[s0:s0 + 200], axis=0)
                top2 = np.sort(cum, axis=1)[:, -2:]
                hit = np.flatnonzero(top2[:, 1] - top2[:, 0] >= np.log(lr))
                if len(hit) == 0:
                    dec_rows.append({"candidates": cset, "horizon": h, "asset": a, "lr": lr, "declared": False})
                    continue
                k = hit[0]
                dec_rows.append({"candidates": cset, "horizon": h, "asset": a, "lr": lr, "declared": True,
                                 "windows": k + 1,
                                 "hours": (g.end.values[s0 + k] - g.start.values[s0]) / 3600,
                                 "correct": int(cum[k].argmax() == truth_j)})

    acc = pd.DataFrame(acc_rows).groupby(["candidates", "horizon", "n_windows"])[["blocks", "correct"]].sum().reset_index()
    acc["accuracy"] = acc.correct / acc.blocks
    acc[["lo", "hi"]] = [wilson(k, n) for k, n in zip(acc.correct, acc.blocks)]
    acc.to_csv(f"{RESULTS}/outcome_accuracy.csv", index=False)
    print(acc.round(4).to_string())

    dec = pd.DataFrame(dec_rows)
    summ = dec.groupby(["candidates", "horizon", "lr"]).agg(runs=("declared", "size"), declared=("declared", "mean"),
                                              correct=("correct", "sum"), n_decl=("correct", "count"),
                                              windows_med=("windows", "median"), windows_p90=("windows", lambda s: s.quantile(0.9)),
                                              hours_med=("hours", "median"), hours_p90=("hours", lambda s: s.quantile(0.9))).reset_index()
    summ["accuracy"] = summ.correct / summ.n_decl
    summ[["lo", "hi"]] = [wilson(k, n) for k, n in zip(summ.correct, summ.n_decl)]
    summ.to_csv(f"{RESULTS}/outcome_declare.csv", index=False)
    print(summ.round(4).to_string())








if __name__ == "__main__":
    main()
