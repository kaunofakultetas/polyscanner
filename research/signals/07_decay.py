############################################################
#  [*] signals/07_decay — how fast price absorbs skilled flow
#
#  Event study over the decay probes of 04_features.py: a 10%
#  hash sample of the taker fills of the skilled set (top,
#  and top without market-maker-like wallets) and of the
#  bottom set, and a disjoint 1% control sample of all taker
#  fills. For a fill of
#  direction long1 at price p_fill, with the market price
#  p_0 strictly before it and p_h at +h:
#
#    drift(h)     = long1 · (p_h − p_0)      price move since
#    remaining(h) = long1 · (y − p_h)        edge a follower
#                                            entering at +h
#                                            still has (per
#                                            share, before
#                                            costs)
#    own          = long1 · (y − p_fill)     the trader's edge
#
#  absorbed(h) = 1 − remaining(h) / own; the half-life is
#  the latency at which a follower keeps half of the
#  skilled trader's own edge (log-time interpolation). All
#  per share in probability points, trade-weighted and
#  USD-weighted, with event-clustered bootstrap CIs.
#
#  Only fills with 0.03 < p_0 < 0.97 (something left to
#  absorb). crypto_updown is reported separately.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/07_decay.py
############################################################


import numpy as np
import pandas as pd

from signals_lib import DECAY_DIR, MARKETS_PATH, TRAIN_END, VALID_END, cluster_index, open_con, save

H = [60, 300, 900, 3600, 21600, 86400]
H_LABEL = {60: "1m", 300: "5m", 900: "15m", 3600: "1h", 21600: "6h", 86400: "24h"}
SIZE_EDGES = [0, 100, 1_000, 10_000, np.inf]








############################################################
# load_events
############################################################
#
# The decay probes joined to their market, with the event
# group label, the period of the fill and the size bucket.
# A fill can be in several groups (top ⊃ topnomm), so the
# frame is long: one row per (fill, group).
#
# Used by:
#   - main (below)
############################################################

def load_events(con):
    ev = con.execute(f"""
        SELECT e.*, m.win1 AS y, m.category, m.t_last, coalesce(m.event_id, m.condition_id) AS cluster
        FROM read_parquet('{DECAY_DIR}/*.parquet') e JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE e.p_0 > 0.03 AND e.p_0 < 0.97
    """).df()
    ev["domain"] = np.where(ev.category == "crypto_updown", "crypto_updown", "main")
    ev["period"] = np.select([ev.epoch < TRAIN_END, ev.epoch < VALID_END], ["train", "valid"], "test")
    ev["size"] = pd.cut(ev.usd, SIZE_EDGES, right=False, labels=["<100", "100-1k", "1k-10k", ">=10k"]).astype(str)
    sk = ev.sampled
    parts = [ev[sk & (ev.in_top == 1)].assign(group="top"), ev[sk & (ev.in_topnomm == 1)].assign(group="topnomm"),
             ev[sk & (ev.in_bot == 1)].assign(group="bot"), ev[ev.ctl].assign(group="control")]
    return pd.concat(parts, ignore_index=True)








############################################################
# curve
############################################################
#
# One decay curve: per horizon the mean drift, remaining
# edge and absorbed share (weights w = 1 or USD), the own
# edge, and event-bootstrap CIs; plus the half-life. The
# p_h of a market that stopped trading before +h is its
# last price (a follower could not trade any more; the edge
# left is then y − last price, mostly ~0).
#
# Used by:
#   - main (below)
############################################################

def curve(g, weight, B=300, seed=5):
    w = np.ones(len(g)) if weight == "trade" else g.usd.to_numpy()
    s = g.long1.to_numpy().astype(float)
    y = g.y.to_numpy()
    own = s * (y - g.p1.to_numpy())
    cols = {"own": own}
    for h in H:
        ph = g[f"p_{h}"].fillna(g.p_0).to_numpy()
        cols[f"drift_{h}"] = s * (ph - g.p_0.to_numpy())
        cols[f"rem_{h}"] = s * (y - ph)
    codes, k = cluster_index(g.cluster)
    sw = np.bincount(codes, weights=w, minlength=k)
    sums = {c: np.bincount(codes, weights=w * v, minlength=k) for c, v in cols.items()}
    rng = np.random.default_rng(seed)
    reps = {c: np.empty(B) for c in cols}
    for b in range(B):
        pw = rng.poisson(1.0, k)
        tot = (pw * sw).sum()
        for c in cols:
            reps[c][b] = (pw * sums[c]).sum() / tot
    est = {c: sums[c].sum() / sw.sum() for c in cols}
    out = {"n": len(g), "events": k, "own": est["own"], "own_lo": np.percentile(reps["own"], 2.5),
           "own_hi": np.percentile(reps["own"], 97.5)}
    for h in H:
        lab = H_LABEL[h]
        out[f"drift_{lab}"] = est[f"drift_{h}"]
        out[f"rem_{lab}"] = est[f"rem_{h}"]
        out[f"rem_{lab}_lo"] = np.percentile(reps[f"rem_{h}"], 2.5)
        out[f"rem_{lab}_hi"] = np.percentile(reps[f"rem_{h}"], 97.5)
        out[f"absorbed_{lab}"] = 1 - est[f"rem_{h}"] / est["own"] if est["own"] > 0 else np.nan
    out["half_life_s"] = half_life(est)
    return out








############################################################
# half_life
############################################################
#
# The latency at which remaining edge = own / 2, by linear
# interpolation in log(seconds) between the probe horizons
# (0 s = the own fill). NaN when the own edge is not
# positive; > 24h when half of it is still left at +24h.
#
# Used by:
#   - curve (above)
############################################################

def half_life(est):
    own = est["own"]
    if not own > 0:
        return np.nan
    xs = [np.log(1.0)] + [np.log(h) for h in H]
    rs = [own] + [est[f"rem_{h}"] for h in H]
    for i in range(1, len(rs)):
        if rs[i] <= own / 2:
            f = (rs[i - 1] - own / 2) / (rs[i - 1] - rs[i]) if rs[i - 1] != rs[i] else 1.0
            return float(np.exp(xs[i - 1] + f * (xs[i] - xs[i - 1])))
    return np.inf








if __name__ == "__main__":
    con = open_con()
    ev = load_events(con)
    print(ev.groupby(["domain", "group"]).size().to_string(), flush=True)
    rows = []
    for (dom, grp), g in ev.groupby(["domain", "group"]):
        for weight in ["trade", "usd"]:
            rows.append({"domain": dom, "group": grp, "slice": "all", "weight": weight, **curve(g, weight)})
        for per, h in g.groupby("period"):
            rows.append({"domain": dom, "group": grp, "slice": f"period={per}", "weight": "trade", **curve(h, "trade")})
        for sz, h in g.groupby("size"):
            rows.append({"domain": dom, "group": grp, "slice": f"size={sz}", "weight": "trade", **curve(h, "trade")})
        open24 = g[g.t_last - g.epoch > 86400]
        rows.append({"domain": dom, "group": grp, "slice": "open>24h", "weight": "trade", **curve(open24, "trade")})
        if dom == "main":
            for cat, h in g.groupby("category"):
                if len(h) >= 2000:
                    rows.append({"domain": dom, "group": grp, "slice": f"cat={cat}", "weight": "trade", **curve(h, "trade")})
    save(pd.DataFrame(rows), "decay")
