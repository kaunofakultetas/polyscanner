############################################################
#  [*] 16_burst_tiebreak — the ambiguous starts, resolved live
#
#  identify.SequenceTracker flags ~0.3% of markets (creation
#  catch-up bursts, clashes, gaps) whose start is unclear
#  between neighbouring slots. identify.resolve_start breaks
#  the tie once trading starts: a market follows the fair
#  value of ITS window only while that window runs. This
#  validates it on every flagged catalog market the V1 tape
#  covers (windows ending before the cutover), TRAIN and TEST
#  alike (nothing is fitted):
#
#    candidates — the flagged start r and r − 3H … r + H
#    fills      — the market's maker fills in [r − 4H, r + 2H)
#                 from one bounded tape pass (trades_v)
#    decision   — resolve_start with the fills up to tau =
#                 10 / 30 / 60 / 120 s into the market's TRUE
#                 window (the moment the FV service needs the
#                 answer; the rule itself never sees the truth:
#                 every candidate is scored on the same fills)
#
#  Also runs the same rule on a random sample of UNFLAGGED
#  markets (it must return their round() start). Writes
#
#    results/burst_tiebreak.csv  per group (flagged /
#                                unflagged sample) × tau:
#                                n, decided, correct
############################################################


import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/common")
sys.path.insert(0, "/research/updown_identify")
import identify as ident  # noqa: E402
from identify_common import CACHE, HORIZON_S, RESULTS, SYMBOLS, Klines, sigma_1m, wilson  # noqa: E402
from research_common import CUTOVER_EPOCH, connect  # noqa: E402

TAUS = [10, 30, 60, 120]
UNFLAGGED_SAMPLE = 300








############################################################
# flagged_markets
############################################################
#
# Every catalog market in chain order through the registry's
# SequenceTracker → the flagged ones (plus a random sample of
# unflagged ones) with their round()-based start r, their
# true start and horizon.
#
# Used by:
#   - main (below)
############################################################

def flagged_markets():
    reg = pd.read_csv(f"{RESULTS}/creation_registry.csv")
    registry = {r.sender: (r.asset, r.horizon) for r in reg.itertuples()}
    d = pd.read_parquet(f"{CACHE}/creation_catalog.parquet")
    d = d[d.asset.notna() & d.sender.isin(registry)].sort_values(["block", "log_index"]).reset_index(drop=True)
    tracker = ident.SequenceTracker()
    starts, flags = {}, {}
    for r in d.itertuples():
        s, flag, updates = tracker.add(r.sender, registry[r.sender][1], r.condition_id, r.ts)
        starts[r.condition_id], flags[r.condition_id] = s, flag
        for cid, (s2, f2) in updates.items():
            starts[cid], flags[cid] = s2, f2
    d["r"] = d.condition_id.map(starts)
    d["flagged"] = d.condition_id.map(flags)
    d = d[d.end <= CUTOVER_EPOCH]
    unflagged = d[~d.flagged].sample(UNFLAGGED_SAMPLE, random_state=7)
    return pd.concat([d[d.flagged], unflagged])








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    m = flagged_markets()
    m["H"] = m.horizon.map(HORIZON_S)
    print(f"flagged on the tape: {m.flagged.sum()}, unflagged sample: {(~m.flagged).sum()}", flush=True)


    # STEP 1: their maker fills over [r − 4H, r + 2H)
    # ===============================================
    con = connect(threads=2, memory="8GB", temp=f"{CACHE}/tmp")
    con.register("mk", m[["condition_id", "r", "H"]])
    lo, hi = int((m.r - 4 * m.H).min()), int((m.r + 2 * m.H).max())
    f = con.execute(f"""
        SELECT t.condition_id, t.epoch, t.p1
        FROM trades_v t JOIN mk USING (condition_id)
        WHERE t.epoch BETWEEN {lo} AND {hi} AND t.role = 'maker'
          AND t.epoch >= mk.r - 4 * mk.H AND t.epoch < mk.r + 2 * mk.H
    """).df()
    fills = {k: list(zip(v.epoch.values, v.p1.values)) for k, v in f.groupby("condition_id")}
    print(f"fills: {len(f):,}", flush=True)


    # STEP 2: the Binance callables resolve_start expects
    # ===================================================
    series = {}
    for a in m.asset.unique():
        market, symbol = SYMBOLS[a]
        k1m = Klines(symbol, "1m", lo - 7200, hi + 60)
        series[a] = (Klines(symbol, "1s", lo - 7200, hi + 60) if market == "spot" else k1m, k1m)

    def price(a, t):
        v = float(series[a][0].before(t))
        return v if np.isfinite(v) else None

    def sigma(a, t):
        v = float(sigma_1m(series[a][1], np.array([t]))[0])
        return v if np.isfinite(v) and v > 0 else None


    # STEP 3: the rule per market and tau
    # ===================================
    rows = []
    for r in m.itertuples():
        cands = [int(r.r + j * r.H) for j in (-3, -2, -1, 0, 1)]
        for tau in TAUS:
            res = ident.resolve_start(fills.get(r.condition_id, []), cands, r.horizon, r.asset, price, sigma,
                                      int(r.start) + tau)
            rows.append({"group": "flagged" if r.flagged else "unflagged", "horizon": r.horizon, "tau": tau,
                         "decided": res is not None, "correct": res is not None and res[0] == int(r.start),
                         "round_correct": int(r.r) == int(r.start)})
    o = pd.DataFrame(rows)
    t = o.groupby(["group", "tau"]).agg(n=("correct", "size"), decided=("decided", "sum"), correct=("correct", "sum"),
                                        round_correct=("round_correct", "sum")).reset_index()
    t["accuracy"] = t.correct / t.n
    t[["lo", "hi"]] = [wilson(k, n) for k, n in zip(t.correct, t.n)]
    t.to_csv(f"{RESULTS}/burst_tiebreak.csv", index=False)
    print(t.to_string())








if __name__ == "__main__":
    main()
