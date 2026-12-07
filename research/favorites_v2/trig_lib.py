############################################################
#  [*] favorites_v2/trig_lib — first-passage machinery in
#      numpy, over one sorted tape bucket
#
#  A bucket of the per-second maker tape (both eras, one
#  continuous tape) is loaded once, sorted by (mkt, epoch),
#  into flat numpy arrays. Everything a rule needs is then a
#  vectorized pass over them:
#
#    key        — mkt << 32 | epoch: one sorted int64, so a
#                 window (s, s+h] of a market is the index
#                 range (i, searchsorted(key[i] + h)]
#    ms         — the index of each row's market start
#    va / vb    — that second's ask / bid VWAP of p1 (NaN if
#                 the side did not trade)
#    la / lb    — index of the last ask / bid second at or
#                 before the row (-1: none in this market)
#    C*         — prefix sums (DOUBLE) of tok / Σp1·tok per
#                 side: a window sum is C[j] - C[i]
#
#  The ask side (taker bought token1) is what buying token1
#  cost; the bid side priced at 1 - p1 is what buying token2
#  cost (USD tok_b - pt_b). 04_triggers.py and 04b_updown.py
#  build their rules on these helpers.
############################################################


import os

import numpy as np
import pandas as pd








############################################################
# load_bucket
############################################################
#
# One bucket of the tape files → dict of numpy arrays, one
# row per (mkt, second), sorted. `where` filters rows (the
# period cap, the universe semi-join) and may reference
# columns of `join` (a table joined USING (mkt)), whose
# `extra` columns come along. NULLs are refused: fetchnumpy
# returns them as masked arrays whose fill is not NaN.
#
# Used by:
#   - 04_triggers.py, 04b_updown.py
############################################################

def load_bucket(con, files, where, join="", extra=""):
    t = con.execute(f"""
        SELECT t.mkt, t.epoch {extra},
               sum(t.tok_a)::DOUBLE AS tok_a, sum(t.pt_a)::DOUBLE AS pt_a,
               sum(t.tok_b)::DOUBLE AS tok_b, sum(t.pt_b)::DOUBLE AS pt_b
        FROM read_parquet({files}) t {join}
        WHERE {where}
        GROUP BY ALL
        ORDER BY t.mkt, t.epoch
    """).fetchnumpy()
    for k, v in t.items():
        if np.ma.isMaskedArray(v) and v.mask.any():
            raise ValueError(f"load_bucket: NULLs in column {k} — coalesce them in SQL")
    return {k: np.asarray(v) for k, v in t.items()}








############################################################
# prepare
############################################################
#
# Adds the derived arrays (see the header) to a loaded
# bucket in place: key, market start index ms, VWAPs, the
# last ask / bid indices and the four prefix sums.
#
# Used by:
#   - 04_triggers.py, 04b_updown.py
############################################################

def prepare(t):
    n = len(t["mkt"])
    t["n"] = n
    t["mkt"] = t["mkt"].astype(np.int64)
    t["epoch"] = t["epoch"].astype(np.int64)
    t["key"] = (t["mkt"] << 32) | t["epoch"]
    starts = np.flatnonzero(np.r_[True, t["mkt"][1:] != t["mkt"][:-1]])
    t["ms"] = np.repeat(starts, np.diff(np.r_[starts, n]))
    with np.errstate(invalid="ignore", divide="ignore"):
        t["va"] = np.where(t["tok_a"] > 0, t["pt_a"] / t["tok_a"], np.nan)
        t["vb"] = np.where(t["tok_b"] > 0, t["pt_b"] / t["tok_b"], np.nan)
    t["la"] = last_index(t["tok_a"] > 0, t["ms"])
    t["lb"] = last_index(t["tok_b"] > 0, t["ms"])
    for name, col in (("CTA", "tok_a"), ("CPA", "pt_a"), ("CTB", "tok_b"), ("CPB", "pt_b")):
        t[name] = np.cumsum(t[col])
    return t








############################################################
# last_index
############################################################
#
# For every row, the index of the last row at or before it
# (same market) where `mask` holds, else -1 — a forward fill
# of row indices that restarts at each market.
#
# Used by:
#   - prepare (above), 04_triggers.stable_rows
############################################################

def last_index(mask, ms):
    idx = np.where(mask, np.arange(len(mask)), -1)
    np.maximum.accumulate(idx, out=idx)
    return np.where(idx >= ms, idx, -1)








############################################################
# mid
############################################################
#
# The point-in-time two-sided mid of token1 per row: the
# mean of the last ask and last bid VWAP when both are at
# most `fresh` seconds old, else NaN. Returns (mid1, token,
# q_sig): the favorite token (1 if mid1 ≥ 0.5) and its
# signal price.
#
# Used by:
#   - 04_triggers.py, 04b_updown.py
############################################################

def mid(t, fresh):
    la, lb, ep = t["la"], t["lb"], t["epoch"]
    ok = (la >= 0) & (lb >= 0)
    ok &= (ep - t["epoch"][np.maximum(la, 0)] <= fresh) & (ep - t["epoch"][np.maximum(lb, 0)] <= fresh)
    mid1 = np.where(ok, (t["va"][np.maximum(la, 0)] + t["vb"][np.maximum(lb, 0)]) / 2, np.nan)
    token = np.where(mid1 >= 0.5, 1, 2)
    q_sig = np.where(mid1 >= 0.5, mid1, 1 - mid1)
    return mid1, token, q_sig








############################################################
# first_per_market
############################################################
#
# Row indices (sorted) → the first one per (market, group)
# where `group` is a small int per row (the price bin).
# Rows are sorted by (mkt, epoch), so the first occurrence
# in index order is the earliest second.
#
# Used by:
#   - 04_triggers.py, 04b_updown.py
############################################################

def first_per_market(t, rows, group):
    if len(rows) == 0:
        return rows
    _, first = np.unique(t["mkt"][rows] * 16 + group[rows], return_index=True)
    return rows[np.sort(first)]








############################################################
# window_end
############################################################
#
# Index of the last row of the same market with epoch ≤
# epoch[i] + secs (≥ i, since secs ≥ 0).
#
# Used by:
#   - entries (below)
############################################################

def window_end(t, idx, secs):
    return np.searchsorted(t["key"], t["key"][idx] + secs, side="right") - 1








############################################################
# entries
############################################################
#
# The entry and capacity of triggers at rows `idx` buying
# token `token` (1 / 2 per trigger) at signal price q_sig,
# from s+1 on:
#
#   tok_<h>, q_<h> — tokens bought and taker-buy VWAP over
#                    (s, s+h] for each h in `horizons`
#   q_nxt, nxt_lag — VWAP of the first later second with
#                    token buys (same market, any delay)
#   usd_cap        — USD of token buys over (s, s+cap_secs]
#   cap            — the same at per-second VWAP ≤ the entry
#                    + 1c: entry = the first horizon's VWAP
#                    floored at q_sig - floor (q_sig when it
#                    had no fill), the threshold rounded UP
#                    to a 0.5c grid so the prefix sums are
#                    built once per distinct threshold
#   cap_th         — that threshold
#
# Returns a dict of arrays aligned with idx.
#
# Used by:
#   - 04_triggers.py, 04b_updown.py
############################################################

def entries(t, idx, token, q_sig, horizons, cap_secs, floor):
    out = {}
    one = token == 1
    for h in horizons:
        j = window_end(t, idx, h)
        dt1, dp1 = t["CTA"][j] - t["CTA"][idx], t["CPA"][j] - t["CPA"][idx]
        dt2, dp2 = t["CTB"][j] - t["CTB"][idx], t["CPB"][j] - t["CPB"][idx]
        tok = np.where(one, dt1, dt2)
        with np.errstate(invalid="ignore", divide="ignore"):
            q = np.where(one, dp1 / dt1, 1 - dp2 / dt2)
        # prefix-sum differences of float sums: treat dust as no fill
        ok = tok > 1e-6
        out[f"tok_{h}"] = np.where(ok, tok, np.nan)
        out[f"q_{h}"] = np.where(ok, q, np.nan)


    # STEP 1: the next fill of the token, any delay
    # =============================================
    nq, nlag = np.full(len(idx), np.nan), np.full(len(idx), np.nan)
    for tk, col, price in ((1, "tok_a", lambda r: t["va"][r]), (2, "tok_b", lambda r: 1 - t["vb"][r])):
        sel = token == tk
        buys = np.flatnonzero(t[col] > 0)
        if len(buys) == 0 or not sel.any():
            continue
        pos = np.searchsorted(buys, idx[sel], side="right")
        has = pos < len(buys)
        nxt = buys[np.minimum(pos, len(buys) - 1)]
        has &= t["mkt"][nxt] == t["mkt"][idx[sel]]
        nq[sel] = np.where(has, price(nxt), np.nan)
        nlag[sel] = np.where(has, t["epoch"][nxt] - t["epoch"][idx[sel]], np.nan)
    out["q_nxt"], out["nxt_lag"] = nq, nlag


    # STEP 2: capacity over (s, s+cap_secs], all prices and ≤ entry + 1c
    # ==================================================================
    j = window_end(t, idx, cap_secs)
    usd2 = t["tok_b"] - t["pt_b"]
    out["usd_cap"] = np.where(one, t["CPA"][j] - t["CPA"][idx], (t["CTB"][j] - t["CTB"][idx]) - (t["CPB"][j] - t["CPB"][idx]))
    q0 = out[f"q_{horizons[0]}"]
    entry = np.where(np.isnan(q0), q_sig, np.maximum(q0, q_sig - floor))
    cap_th = np.minimum(np.ceil((entry + 0.01) * 200 - 1e-9) / 200, 1.0)
    cap = np.full(len(idx), np.nan)
    for th in np.unique(cap_th):
        sel = cap_th == th
        p1 = np.cumsum(np.where(t["va"] <= th + 1e-9, t["pt_a"], 0.0))
        p2 = np.cumsum(np.where(1 - t["vb"] <= th + 1e-9, usd2, 0.0))
        cap[sel] = np.where(one[sel], p1[j[sel]] - p1[idx[sel]], p2[j[sel]] - p2[idx[sel]])
    out["cap"], out["cap_th"] = cap, cap_th
    return out








############################################################
# write_frame
############################################################
#
# A dict of equal-length arrays → zstd parquet via a .part
# rename (a crashed run never leaves a half file behind).
#
# Used by:
#   - 04_triggers.py, 04b_updown.py
############################################################

def write_frame(cols, out):
    pd.DataFrame(cols).to_parquet(f"{out}.part", compression="zstd", index=False)
    os.replace(f"{out}.part", out)
