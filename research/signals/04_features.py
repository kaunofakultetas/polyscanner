############################################################
#  [*] signals/04_features — decision points + features
#
#  Builds the point-in-time dataset of the study. Decision
#  point families (t = decision time):
#
#    T  t = t_last − {1h, 6h, 24h}   (the brief's anchors;
#       DESCRIPTIVE: t_last is future information, so age and
#       time-to-end must not be used with them — they would
#       leak when trading stops; censored markets skipped)
#    R  one scan per calendar day at a random second of the
#       day (same for every market that day), every market
#       open at it (t0 < t < t_last) — the real-time
#       population, the family the backtest trades
#    U  crypto_updown only (the 1-in-UPDOWN_SAMPLE sample):
#       t = end − {0.5, 0.2} × the window length
#
#  Features use ONLY fills before t, each fill labeled with
#  the skill snapshot of its own week (load_bucket, DuckDB).
#  The rest is vectorized numpy per market sub-chunk of a
#  bucket: fills → per (wallet, market) running position →
#  set states (in set × sign of position) → per-second
#  aggregates → per-market prefix sums → probes of the last
#  second strictly before t, t−5m, t−1h, t−6h, t−24h and
#  t+1h (the post window, kept ONLY for execution / capacity
#  in the backtest) → windowed differences. A probe is a
#  searchsorted on the packed (market << 32 | second) key.
#
#  The same loop writes the decay probes for 07_decay.py: a
#  10% sample of the skilled / bottom sets' taker fills and
#  a 1% control sample of all taker fills, with the market
#  price just before them and at +1m … +24h.
#
#  Outputs (cache/): decisions.parquet, features/b=NN.parquet,
#  decay/b=NN.parquet. A finished bucket is skipped on rerun.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/04_features.py
############################################################


import math
import os
import time

import numpy as np
import pandas as pd

from signals_lib import (CACHE, CENSOR_EPOCH, DAY, DECAY_DIR, FEATURES_DIR, HOUR, MARKETS_PATH, N_BUCKETS, SETS,
                         TEST_END, UPDOWN_SAMPLE, WEEK0, WHALE_USD, load_bucket, load_dims, logit, open_con)

DECISIONS_PATH = f"{CACHE}/decisions.parquet"

# probe offsets relative to t (the prefix of the last second
# strictly before t + dt)
OFFSETS = {"now": 0, "m5": -300, "h1": -HOUR, "h6": -6 * HOUR, "h24": -DAY, "post": HOUR}

# decay probe horizons (s after the fill)
DECAY_H = [60, 300, 900, HOUR, 6 * HOUR, DAY]

# decay samples (by a hash of the fill): skilled / bottom-set
# taker fills kept at EVENT_SHARE, all taker fills at
# CONTROL_SHARE as the baseline (disjoint hash ranges)
EVENT_SHARE = 0.10
CONTROL_SHARE = 0.01

# a numpy sub-chunk holds about this many fills
PART_ROWS = 5_000_000

# the per-second aggregates every prefix sum runs over
BASE_COLS = ["n_mk", "tok_mk", "pt_mk", "usd_mk", "tok_a", "pt_a", "usd_a", "tok_b", "pt_b", "usd_b",
             "usd_all", "ofi", "whale", "n_whale", "newf", "newt", "swf", "tf_top"]
SET_COLS = [f"{c}_{j}" for j in SETS for c in ("fl", "vo", "dl", "ds", "dp")]








############################################################
# build_decisions
############################################################
#
# All decision points of the three families as one table
# (rid, mkt, fam, anchor, t). The R scan second of each day
# comes from a seeded RNG, so a rerun reproduces it.
#
# Used by:
#   - main (below)
############################################################

def build_decisions(con):
    rng = np.random.default_rng(20260927)
    days = pd.DataFrame({"day": np.arange(WEEK0 // DAY, TEST_END // DAY + 1)})
    days["t"] = days.day * DAY + rng.integers(0, DAY, len(days))
    con.register("days_df", days)
    con.execute(f"""
        COPY (
            WITH m AS (
                SELECT mkt, t0, t_last, end_epoch, category,
                       CASE ud_h WHEN '5m' THEN 300 WHEN '15m' THEN 900 WHEN '1h' THEN 3600
                                 WHEN '4h' THEN 14400 WHEN '1d' THEN 86400 END AS h_sec
                FROM read_parquet('{MARKETS_PATH}')
                WHERE resolved AND n_fills > 0 AND t0 IS NOT NULL
            ),
            tf AS (
                SELECT mkt, 'T' AS fam, a.anchor, (t_last - a.h)::BIGINT AS t
                FROM m, (VALUES ('T1h', 3600), ('T6h', 21600), ('T24h', 86400)) a(anchor, h)
                WHERE category <> 'crypto_updown' AND t_last < {CENSOR_EPOCH} AND t_last - a.h > t0
            ),
            rf AS (
                SELECT m.mkt, 'R' AS fam, 'R' AS anchor, d.t::BIGINT AS t
                FROM m JOIN days_df d ON d.t > m.t0 AND d.t < m.t_last
                WHERE m.category <> 'crypto_updown' AND d.t < {TEST_END}
            ),
            uf AS (
                SELECT mkt, 'U' AS fam, a.anchor, (end_epoch - a.f * h_sec)::BIGINT AS t
                FROM m, (VALUES ('U50', 0.5), ('U20', 0.2)) a(anchor, f)
                WHERE category = 'crypto_updown' AND mkt % {UPDOWN_SAMPLE} = 0 AND h_sec IS NOT NULL
                  AND end_epoch - a.f * h_sec > t0 AND end_epoch - a.f * h_sec < t_last
                  AND end_epoch - a.f * h_sec < {TEST_END}
            )
            SELECT (row_number() OVER (ORDER BY mkt, fam, anchor, t) - 1)::INTEGER AS rid, *
            FROM (SELECT * FROM tf UNION ALL SELECT * FROM rf UNION ALL SELECT * FROM uf)
        ) TO '{DECISIONS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# fetch_part
############################################################
#
# One market sub-chunk of the labeled bucket table `f` as
# numpy arrays (skill NaN when the wallet is not eligible).
#
# Used by:
#   - bucket_features (below)
############################################################

def fetch_part(con, part, n_parts):
    ins = ", ".join(f"in_{j}" for j in SETS)
    return con.execute(f"""
        SELECT mkt, epoch, wid, maker::TINYINT AS maker, long1, usd, tok, p1,
               coalesce(skill, 'NaN'::FLOAT) AS skill, new, {ins}
        FROM f WHERE (mkt // {N_BUCKETS}) % {n_parts} = {part}
    """).fetchnumpy()








############################################################
# fill_states
############################################################
#
# Per fill and skilled set j, the fill's DELTAS of "wallets
# of set j now long / short" (dl_j / ds_j) and of "net
# token1 position of set j" (dp_j), in the fills' original
# order. A wallet's state in a market is in_j·sign(pos) with
# pos its running token1 position there (tokens; |pos| <= 1
# counts as flat); each delta compares the state after this
# fill with the state after the wallet's PREVIOUS fill in
# the market, so per-market prefix sums of the deltas are
# exact counts / positions at any t — including when a
# wallet's tier changes between two of its fills. One
# lexsort by (wallet, market, second, tie-breaks) orders
# every wallet-market's fills; group starts reset the lags.
#
# Used by:
#   - bucket_features (below)
############################################################

def fill_states(a):
    n = len(a["mkt"])
    o = np.lexsort((a["p1"], a["usd"], a["long1"], a["maker"], a["epoch"], a["mkt"], a["wid"]))
    wid, mkt = a["wid"][o], a["mkt"][o]
    start = np.ones(n, dtype=bool)
    start[1:] = (wid[1:] != wid[:-1]) | (mkt[1:] != mkt[:-1])
    grp = np.cumsum(start) - 1


    # STEP 1: running position per (wallet, market)
    # =============================================
    dtok = a["long1"][o].astype(np.float64) * a["tok"][o]
    pos = np.cumsum(dtok)
    pos -= (pos - dtok)[start][grp]
    sgn = np.sign(pos) * (np.abs(pos) > 1)


    # STEP 2: per set — state, lag within the group, deltas
    # back in the original fill order
    # =====================================================
    out = {}
    for j in SETS:
        inj = a[f"in_{j}"][o].astype(np.float64)
        st, pw = inj * sgn, inj * pos
        pst, ppw = np.roll(st, 1), np.roll(pw, 1)
        pst[start] = 0.0
        ppw[start] = 0.0
        for name, v in [("dl", (st == 1).astype(np.float32) - (pst == 1)),
                        ("ds", (st == -1).astype(np.float32) - (pst == -1)),
                        ("dp", pw - ppw)]:
            arr = np.empty(n, dtype=np.float64)
            arr[o] = v
            out[f"{name}_{j}"] = arr
    return out








############################################################
# second_table
############################################################
#
# The per-(market, second) aggregates of one sub-chunk and
# their per-market running sums (in place, DOUBLE). The
# maker rows carry the price series (a = ask side: the maker
# was short token1, i.e. the taker BOUGHT token1; b = bid
# side), taker rows the order-flow imbalance, whale and
# new-wallet flow; all rows of a set's wallets carry its
# flow / volume. Returns the sorted packed keys, p_sec (the
# second's maker VWAP — the "last price" once a probe lands
# on it) and the cumulative columns.
#
# Used by:
#   - bucket_features (below)
############################################################

def second_table(a, s):
    key = (a["mkt"].astype(np.int64) << 32) | a["epoch"].astype(np.int64)
    uk, sid = np.unique(key, return_inverse=True)
    ns = len(uk)


    # STEP 1: per-second sums
    # =======================
    mk = a["maker"] == 1
    tk = ~mk
    usd, tok, p1 = a["usd"].astype(np.float64), a["tok"].astype(np.float64), a["p1"].astype(np.float64)
    flow = a["long1"] * usd
    ask, bid = mk & (a["long1"] == -1), mk & (a["long1"] == 1)
    whale = tk & (usd >= WHALE_USD)
    new = a["new"] == 1

    def agg(w):
        return np.bincount(sid, weights=w, minlength=ns)

    cols = {
        "n_mk": agg(mk), "tok_mk": agg(tok * mk), "pt_mk": agg(p1 * tok * mk), "usd_mk": agg(usd * mk),
        "tok_a": agg(tok * ask), "pt_a": agg(p1 * tok * ask), "usd_a": agg(usd * ask),
        "tok_b": agg(tok * bid), "pt_b": agg(p1 * tok * bid), "usd_b": agg(usd * bid),
        "usd_all": agg(usd), "ofi": agg(flow * tk), "whale": agg(flow * whale), "n_whale": agg(whale),
        "newf": agg(flow * new), "newt": agg(flow * (new & tk)),
        "swf": agg(np.nan_to_num(np.clip(a["skill"], -0.5, 0.5)) * flow),
        "tf_top": agg(flow * ((a["in_top"] == 1) & tk)),
    }
    for j in SETS:
        inj = a[f"in_{j}"] == 1
        cols[f"fl_{j}"] = agg(flow * inj)
        cols[f"vo_{j}"] = agg(usd * inj)
        for c in ("dl", "ds", "dp"):
            cols[f"{c}_{j}"] = agg(s[f"{c}_{j}"])
    tk_mk = cols["tok_mk"]
    p_sec = np.where(tk_mk > 0, cols["pt_mk"] / np.where(tk_mk > 0, tk_mk, 1), np.nan)


    # STEP 2: running sums per market (keys are sorted by
    # market, then second)
    # ===================================================
    umkt = uk >> 32
    mstart = np.ones(ns, dtype=bool)
    mstart[1:] = umkt[1:] != umkt[:-1]
    gidx = np.cumsum(mstart) - 1
    for c, v in cols.items():
        cs = np.cumsum(v)
        cs -= (cs - v)[mstart][gidx]
        cols[c] = cs
    return uk, p_sec, cols








############################################################
# probe
############################################################
#
# The prefix of the last second strictly before x in market
# mkt, for arrays of (mkt, x): searchsorted on the packed
# keys, then a same-market check (no fill before x → zeros,
# NaN price / epoch). Returns {"c_epoch", "p_sec", col...}.
#
# Used by:
#   - bucket_features, decay_probes (below)
############################################################

def probe(uk, p_sec, cols, mkt, x, names):
    pk = (mkt.astype(np.int64) << 32) | x.astype(np.int64)
    idx = np.searchsorted(uk, pk, side="left") - 1
    ic = np.maximum(idx, 0)
    ok = (idx >= 0) & ((uk[ic] >> 32) == mkt)
    out = {"c_epoch": np.where(ok, (uk[ic] & 0xFFFFFFFF).astype(np.float64), np.nan),
           "p_sec": np.where(ok, p_sec[ic], np.nan)}
    for c in names:
        out[c] = np.where(ok, cols[c][ic], 0.0)
    return out








############################################################
# window_features
############################################################
#
# The feature frame of one set of decision points from their
# probes P[(column, offset)]. Naming: <what>_<win> with win
# in 5m / 1h / 24h / open (since the market's first fill);
# post_* describe [t, t+1h) and are for the backtest's
# execution only, never model inputs.
#
# Used by:
#   - bucket_features (below)
############################################################

def window_features(d, P):
    def c(col, off):
        return P[(col, off)]

    def win(col, off):
        return c(col, "now") - c(col, off)

    def vwap(pt, tok, a, b):
        tk = c(tok, a) - c(tok, b)
        return np.where(tk > 0.5, (c(pt, a) - c(pt, b)) / np.where(tk > 0.5, tk, 1), np.nan)

    f = {"rid": d.rid.to_numpy()}


    # STEP 1: prices — hour VWAP, else the last fill; spread
    # and staleness; momentum from the last prints
    # ======================================================
    p_last = c("p_sec", "now")
    f["p_vwap1h"] = vwap("pt_mk", "tok_mk", "now", "h1")
    f["p_vwap5m"] = vwap("pt_mk", "tok_mk", "now", "m5")
    f["p_last"] = p_last
    f["p"] = np.clip(np.where(np.isnan(f["p_vwap1h"]), p_last, f["p_vwap1h"]), 0, 1)
    f["stale"] = d.t.to_numpy() - c("c_epoch", "now")
    f["ask1h"] = vwap("pt_a", "tok_a", "now", "h1")
    f["bid1h"] = vwap("pt_b", "tok_b", "now", "h1")
    for off, name in [("h1", "1h"), ("h6", "6h"), ("h24", "24h")]:
        f[f"mom_{name}"] = logit(p_last) - logit(c("p_sec", off))


    # STEP 2: activity — maker volume / fills, all-row volume
    # =======================================================
    for off, name in [("m5", "5m"), ("h1", "1h"), ("h24", "24h")]:
        f[f"vol_{name}"] = win("usd_mk", off)
    f["vol_open"] = c("usd_mk", "now")
    f["nfill_24h"] = win("n_mk", "h24")
    f["nfill_open"] = c("n_mk", "now")
    f["all_24h"] = win("usd_all", "h24")
    f["all_open"] = c("usd_all", "now")


    # STEP 3: flows — taker imbalance, whales, new wallets,
    # skill-weighted, and per skilled set
    # =====================================================
    for col in ["ofi", "swf", "tf_top", "whale", "newf", "newt"]:
        for off, name in [("m5", "5m"), ("h1", "1h"), ("h24", "24h")]:
            f[f"{col}_{name}"] = win(col, off)
        f[f"{col}_open"] = c(col, "now")
    f["n_whale_open"] = c("n_whale", "now")
    for j in SETS:
        for off, name in [("m5", "5m"), ("h1", "1h"), ("h24", "24h")]:
            f[f"fl_{j}_{name}"] = win(f"fl_{j}", off)
        f[f"fl_{j}_open"] = c(f"fl_{j}", "now")
        f[f"vo_{j}_24h"] = win(f"vo_{j}", "h24")
        f[f"vo_{j}_open"] = c(f"vo_{j}", "now")
        f[f"nl_{j}"] = np.rint(c(f"dl_{j}", "now"))
        f[f"ns_{j}"] = np.rint(c(f"ds_{j}", "now"))
        f[f"pos_{j}"] = c(f"dp_{j}", "now")


    # STEP 4: the post window [t, t+1h) — execution prices
    # and capacity for the backtest only
    # ====================================================
    f["post_ask"] = vwap("pt_a", "tok_a", "post", "now")
    f["post_bid"] = vwap("pt_b", "tok_b", "post", "now")
    f["post_ask_usd"] = c("usd_a", "post") - c("usd_a", "now")
    f["post_bid_usd"] = c("usd_b", "post") - c("usd_b", "now")
    f["post_p_last"] = c("p_sec", "post")
    return pd.DataFrame(f)








############################################################
# decay_events
############################################################
#
# The fills whose aftermath 07_decay.py measures, from one
# sub-chunk: taker rows of the top / bottom sets in the
# EVENT_SHARE hash sample, and all taker rows in the
# CONTROL_SHARE hash sample (flag ctl) as the baseline.
#
# Used by:
#   - bucket_features (below)
############################################################

def decay_events(a):
    h = (a["epoch"].astype(np.int64) * 2654435761 + a["wid"].astype(np.int64) * 40503 + a["mkt"]) % 10000
    tk = a["maker"] == 0
    sk = (a["in_top"] == 1) | (a["in_bot"] == 1)
    ctl = tk & (h >= 10000 - int(CONTROL_SHARE * 10000))
    keep = (tk & sk & (h < int(EVENT_SHARE * 10000))) | ctl
    cols = ["mkt", "epoch", "wid", "long1", "usd", "p1", "in_top", "in_topnomm", "in_bot", "skill"]
    ev = pd.DataFrame({c: a[c][keep] for c in cols})
    ev["ctl"] = ctl[keep]
    ev["sampled"] = (h[keep] < int(EVENT_SHARE * 10000))
    return ev








############################################################
# bucket_features
############################################################
#
# One bucket end to end: label the fills in DuckDB, then per
# market sub-chunk (about PART_ROWS fills each) the numpy
# states → second table → probes of the chunk's decision
# points → feature frame, plus the decay events and their
# price probes.
#
# Used by:
#   - main (below)
############################################################

def bucket_features(con, b, dec):
    load_bucket(con, b)
    rows = con.execute("SELECT count(*) FROM f").fetchone()[0]
    n_parts = max(1, math.ceil(rows / PART_ROWS))
    feats, evs = [], []
    for part in range(n_parts):


        # STEP 1: the chunk's fills → states → prefix table
        # =================================================
        a = fetch_part(con, part, n_parts)
        s = fill_states(a)
        uk, p_sec, cols = second_table(a, s)
        ev = decay_events(a)
        del a, s


        # STEP 2: features of the chunk's decision points
        # ===============================================
        d = dec[(dec.mkt % N_BUCKETS == b) & ((dec.mkt // N_BUCKETS) % n_parts == part)].reset_index(drop=True)
        P = {}
        for off, dt in OFFSETS.items():
            for k, v in probe(uk, p_sec, cols, d.mkt.to_numpy(), d.t.to_numpy() + dt, BASE_COLS + SET_COLS).items():
                P[(k, off)] = v
        feats.append(d.merge(window_features(d, P), on="rid"))


        # STEP 3: decay probes — price before the fill, +h after
        # ======================================================
        for hz in [0] + DECAY_H:
            ev[f"p_{hz}"] = probe(uk, p_sec, cols, ev.mkt.to_numpy(), ev.epoch.to_numpy() + hz, [])["p_sec"].astype("float32")
        evs.append(ev)
        del uk, p_sec, cols
    con.execute("DROP TABLE f")
    out = pd.concat(feats, ignore_index=True)
    for col in out.columns:
        if out[col].dtype == np.float64:
            out[col] = out[col].astype("float32")
    return out, pd.concat(evs, ignore_index=True).assign(b=b)








if __name__ == "__main__":
    os.makedirs(FEATURES_DIR, exist_ok=True)
    os.makedirs(DECAY_DIR, exist_ok=True)
    con = open_con()
    if not os.path.exists(DECISIONS_PATH):
        build_decisions(con)
    dec = con.execute(f"SELECT * FROM read_parquet('{DECISIONS_PATH}')").df()
    print(dec.groupby(["fam", "anchor"]).size().to_string(), flush=True)
    load_dims(con)
    # SIG_BUCKETS=0,1 limits the run to those buckets (smoke test)
    only = os.environ.get("SIG_BUCKETS")
    for b in [int(x) for x in only.split(",")] if only else range(N_BUCKETS):
        path = f"{FEATURES_DIR}/b={b:02d}.parquet"
        if os.path.exists(path):
            continue
        t = time.time()
        feats, ev = bucket_features(con, b, dec)
        ev.to_parquet(f"{DECAY_DIR}/b={b:02d}.parquet", index=False)
        feats.to_parquet(path, index=False)
        print(f"bucket {b:02d}: {len(feats):,} decision rows, {len(ev):,} decay fills in {time.time() - t:.0f}s", flush=True)
