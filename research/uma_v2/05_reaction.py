############################################################
#  [*] uma_v2/05_reaction — the proposed token's price path
#      around each proposal, and the rule entries
#
#  For every proposal of a 0/1 outcome (price 1 → token1,
#  0 → token2; 50-50 and "ignore" proposals are never a buy)
#  in a traded, non-up/down market, from the favorites_v2
#  per-second maker tape (both eras, one continuous tape):
#
#  paths  — the proposed token's price at fixed offsets
#           from the proposal block (−10 min … +1 h): the
#           last traded price, its age and the two-sided
#           mid (both sides ≤ 30 min old); the first time it
#           trades at ≥ 0.99 after the proposal; token buys
#           (USD) in (T, T+1m], (T+1m, T+10m], (T+10m, T+1h]
#  entries — the rule at decision time t = T + delay for
#           delay in DELAYS (we would see the block ~15 s
#           late and act ~30 s after: 45 s is the primary)
#           and a LIMIT buy at cap c for c in CAPS: it fills
#           on the token-k taker-buy seconds after t whose
#           VWAP is ≤ c — VWAP over (t, t+120] (primary),
#           (t, t+300], or the next such second (≤ 10 min).
#           The reference price is the token's last trade
#           before t, of any age (ref, ref_age; a market that
#           went quiet after its event is exactly the case
#           this rule is about), plus the two-sided mid when
#           both sides are ≤ 30 min old; 07_design.py floors
#           every fill at ref − 5c. Capacity: token buys at
#           ≤ min(c, entry + 1c) over (t, t+1h]. Whether a
#           dispute came before t (knowable: it is on chain)
#           is applied in 07_design.py.
#
#  Window sums are differences of prefix sums with a leading
#  zero (P0[n] = Σ of the first n rows), so a window of a
#  market with no earlier rows is still exact.
#
#  Periods: `design` (proposals DESIGN_START → DESIGN_END,
#  tape rows up to DESIGN_END + 1 day); `test` only with
#  FAV_TOUCH_TEST=1 (08_test.py). Outputs:
#  cache/paths_<period>.parquet, cache/entries_<period>.parquet.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/uma_v2/05_reaction.py design
############################################################


import os
import sys
import time

import numpy as np
import pandas as pd

from uma_lib import (CACHE, DESIGN_END, DESIGN_START, N_BUCKETS, PROPS_PATH, RES_EDGE, TAPE_DIR, TEST_END, open_con)
from trig_lib import load_bucket, prepare

OFFSETS = [-600, -60, -1, 0, 5, 15, 30, 45, 60, 120, 300, 600, 1800, 3600]
DELAYS = [15, 45, 120, 600]
CAPS = [0.95, 0.97, 0.98, 0.99, 0.995, 1.0]
FRESH = 1800
NEXT_MAX = 600








############################################################
# load_proposals
############################################################
#
# The tradable proposals of the period: mapped to a traded,
# non-up/down market, a 0/1 proposed outcome. Returns a
# DataFrame (mkt, T = block_ts, token, dispute_ts, …).
#
# Used by:
#   - main (below)
############################################################

def load_proposals(con, t_from, t_to):
    return con.execute(f"""
        SELECT mkt, block, log_index, block_ts AS T, CASE WHEN price = 1 THEN 1 ELSE 2 END AS token,
               coalesce(dispute_ts, 9e12)::BIGINT AS dispute_ts, req, req_rank
        FROM read_parquet('{PROPS_PATH}')
        WHERE mkt IS NOT NULL AND first_epoch IS NOT NULL AND category <> 'crypto_updown'
          AND price IN (0, 1) AND block_ts >= {t_from} AND block_ts < {t_to}
        ORDER BY mkt, block_ts
    """).df()








############################################################
# Tape
############################################################
#
# One prepared tape bucket with the lookups the study needs,
# all vectorized over arrays of (market, time) queries:
#
#   pos(m, x)        — rows of market m with epoch ≤ x, as
#                      an index into the bucket (the prefix
#                      length), plus the last such row
#   price(m, x, k)   — token k's last traded price at or
#                      before x, its age, and the two-sided
#                      mid when both sides are ≤ FRESH old
#   buys(m, a, b, k) — token-k taker buys over (a, b]:
#                      tokens, USD
#   next_buy(m, x, k)— the first later second with token-k
#                      buys: its VWAP and time
#   first_at(m, x, k, level) — first time after x token k
#                      trades (either side) at ≥ level
#   cap_usd(m, a, b, k, th) — token-k buys over (a, b] at
#                      per-second VWAP ≤ th (USD)
#
#   limit_buys(m, a, b, k, c) / next_limit_buy(m, x, k, c)
#                    — the same restricted to seconds whose
#                      token-k buy VWAP is ≤ c (a limit order
#                      at c could have taken them)
#
# Methods:
#   __init__, pos, price, buys, next_buy, limit_prefix,
#   limit_buys, next_limit_buy, first_at, cap_usd
############################################################

class Tape:

    ############################################################
    # Tape.__init__
    ############################################################
    #
    # Prefix sums with a leading zero for both sides' token
    # amounts and USD, and the per-side buy row indices.
    #
    # Used by:
    #   - bucket_rows (below)
    ############################################################

    def __init__(self, t):
        self.t = t
        z = lambda a: np.concatenate([[0.0], np.cumsum(a)])
        self.P = {"tok1": z(t["tok_a"]), "usd1": z(t["pt_a"]), "tok2": z(t["tok_b"]), "usd2": z(t["tok_b"] - t["pt_b"])}
        self.buy_rows = {1: np.flatnonzero(t["tok_a"] > 0), 2: np.flatnonzero(t["tok_b"] > 0)}
        self.hi = np.fmax(t["va"], t["vb"])
        self.lo = np.fmin(t["va"], t["vb"])
        self._cap = {}
        self._thr = {}






    ############################################################
    # Tape.pos
    ############################################################
    #
    # (n, last): n = the number of bucket rows with key ≤
    # (m, x) — the prefix index — and last = n - 1 when that
    # row is market m's, else -1.
    #
    # Used by:
    #   - every other method
    ############################################################

    def pos(self, m, x):
        n = np.searchsorted(self.t["key"], (m.astype(np.int64) << 32) | x.astype(np.int64), side="right")
        last = n - 1
        ok = (last >= 0) & (self.t["mkt"][np.maximum(last, 0)] == m)
        return n, np.where(ok, last, -1)






    ############################################################
    # Tape.price
    ############################################################
    #
    # Token k's last traded price at or before x (the more
    # recent of the last ask and last bid second), its age
    # in seconds, and the two-sided mid when both sides are
    # at most FRESH old (NaN otherwise). Token 2 is 1 - p1.
    #
    # Used by:
    #   - bucket_rows (below)
    ############################################################

    def price(self, m, x, k):
        t = self.t
        _, last = self.pos(m, x)
        safe = np.maximum(last, 0)
        la = np.where(last >= 0, t["la"][safe], -1)
        lb = np.where(last >= 0, t["lb"][safe], -1)
        at = np.where(la >= 0, t["epoch"][np.maximum(la, 0)], -10 ** 12)
        bt = np.where(lb >= 0, t["epoch"][np.maximum(lb, 0)], -10 ** 12)
        ap = np.where(la >= 0, t["va"][np.maximum(la, 0)], np.nan)
        bp = np.where(lb >= 0, t["vb"][np.maximum(lb, 0)], np.nan)
        last1 = np.where(at >= bt, ap, bp)
        age = x - np.maximum(at, bt)
        mid1 = np.where((x - at <= FRESH) & (x - bt <= FRESH), (ap + bp) / 2, np.nan)
        flip = lambda v: np.where(k == 1, v, 1 - v)
        return flip(last1), np.where(np.isfinite(last1), age, np.nan), flip(mid1)






    ############################################################
    # Tape.buys
    ############################################################
    #
    # Token-k taker buys over (a, b]: tokens and USD.
    #
    # Used by:
    #   - bucket_rows (below)
    ############################################################

    def buys(self, m, a, b, k):
        na, _ = self.pos(m, a)
        nb, _ = self.pos(m, b)
        tok = np.where(k == 1, self.P["tok1"][nb] - self.P["tok1"][na], self.P["tok2"][nb] - self.P["tok2"][na])
        usd = np.where(k == 1, self.P["usd1"][nb] - self.P["usd1"][na], self.P["usd2"][nb] - self.P["usd2"][na])
        return tok, usd






    ############################################################
    # Tape.next_buy
    ############################################################
    #
    # The first second after x with token-k buys (same
    # market): its VWAP and its time (NaN when none).
    #
    # Used by:
    #   - bucket_rows (below)
    ############################################################

    def next_buy(self, m, x, k):
        t = self.t
        n, _ = self.pos(m, x)
        q, at = np.full(len(m), np.nan), np.full(len(m), np.nan)
        for tk in (1, 2):
            sel = k == tk
            rows = self.buy_rows[tk]
            if not sel.any() or len(rows) == 0:
                continue
            p = np.searchsorted(rows, n[sel], side="left")
            r = rows[np.minimum(p, len(rows) - 1)]
            ok = (p < len(rows)) & (t["mkt"][r] == m[sel])
            price = t["va"][r] if tk == 1 else 1 - t["vb"][r]
            q[sel] = np.where(ok, price, np.nan)
            at[sel] = np.where(ok, t["epoch"][r], np.nan)
        return q, at






    ############################################################
    # Tape.limit_prefix
    ############################################################
    #
    # Prefix sums (leading zero) of token-k taker buys on the
    # seconds whose buy VWAP is ≤ c — tokens and USD — and
    # those seconds' row indices; built once per (k, c).
    #
    # Used by:
    #   - Tape.limit_buys, Tape.next_limit_buy (below)
    ############################################################

    def limit_prefix(self, tk, c):
        if (tk, c) not in self._cap:
            t = self.t
            z = lambda v: np.concatenate([[0.0], np.cumsum(v)])
            if tk == 1:
                ok = (t["tok_a"] > 0) & (t["va"] <= c + 1e-9)
                tok, usd = np.where(ok, t["tok_a"], 0.0), np.where(ok, t["pt_a"], 0.0)
            else:
                ok = (t["tok_b"] > 0) & (1 - t["vb"] <= c + 1e-9)
                tok, usd = np.where(ok, t["tok_b"], 0.0), np.where(ok, t["tok_b"] - t["pt_b"], 0.0)
            self._cap[(tk, c)] = (z(tok), z(usd), np.flatnonzero(ok))
        return self._cap[(tk, c)]






    ############################################################
    # Tape.limit_buys
    ############################################################
    #
    # Token-k taker buys over (a, b] on seconds with buy VWAP
    # ≤ c (a limit order at c could have taken them): tokens
    # and USD.
    #
    # Used by:
    #   - bucket_rows (below)
    ############################################################

    def limit_buys(self, m, a, b, k, c):
        na, _ = self.pos(m, a)
        nb, _ = self.pos(m, b)
        tok, usd = np.zeros(len(m)), np.zeros(len(m))
        for tk in (1, 2):
            sel = k == tk
            if not sel.any():
                continue
            pt, pu, _ = self.limit_prefix(tk, c)
            tok[sel] = pt[nb[sel]] - pt[na[sel]]
            usd[sel] = pu[nb[sel]] - pu[na[sel]]
        return tok, usd






    ############################################################
    # Tape.next_limit_buy
    ############################################################
    #
    # The first second after x with token-k buys at VWAP ≤ c
    # (same market): its VWAP and time (NaN when none).
    #
    # Used by:
    #   - bucket_rows (below)
    ############################################################

    def next_limit_buy(self, m, x, k, c):
        t = self.t
        n, _ = self.pos(m, x)
        q, at = np.full(len(m), np.nan), np.full(len(m), np.nan)
        for tk in (1, 2):
            sel = k == tk
            _, _, rows = self.limit_prefix(tk, c)
            if not sel.any() or len(rows) == 0:
                continue
            p = np.searchsorted(rows, n[sel], side="left")
            r = rows[np.minimum(p, len(rows) - 1)]
            ok = (p < len(rows)) & (t["mkt"][r] == m[sel])
            price = t["va"][r] if tk == 1 else 1 - t["vb"][r]
            q[sel] = np.where(ok, price, np.nan)
            at[sel] = np.where(ok, t["epoch"][r], np.nan)
        return q, at






    ############################################################
    # Tape.first_at
    ############################################################
    #
    # The first time after x that token k trades on either
    # side at ≥ level (token 2: p1 ≤ 1 - level), NaN when
    # never (in this market's rows of the bucket).
    #
    # Used by:
    #   - bucket_rows (below)
    ############################################################

    def first_at(self, m, x, k, level):
        t = self.t
        n, _ = self.pos(m, x)
        out = np.full(len(m), np.nan)
        for tk in (1, 2):
            sel = k == tk
            rows = np.flatnonzero(self.hi >= level) if tk == 1 else np.flatnonzero(self.lo <= 1 - level)
            if not sel.any() or len(rows) == 0:
                continue
            p = np.searchsorted(rows, n[sel], side="left")
            r = rows[np.minimum(p, len(rows) - 1)]
            ok = (p < len(rows)) & (t["mkt"][r] == m[sel])
            out[sel] = np.where(ok, t["epoch"][r], np.nan)
        return out






    ############################################################
    # Tape.cap_usd
    ############################################################
    #
    # Token-k taker buys over (a, b] at per-second VWAP ≤ th,
    # in USD; th is per query, on a 0.5c grid, and each
    # distinct threshold builds its prefix sums once.
    #
    # Used by:
    #   - bucket_rows (below)
    ############################################################

    def cap_usd(self, m, a, b, k, th):
        t = self.t
        na, _ = self.pos(m, a)
        nb, _ = self.pos(m, b)
        out = np.full(len(m), np.nan)
        for x in np.unique(th[np.isfinite(th)]):
            if x not in self._thr:
                z = lambda v: np.concatenate([[0.0], np.cumsum(v)])
                self._thr[x] = (z(np.where(t["va"] <= x + 1e-9, t["pt_a"], 0.0)),
                                z(np.where(1 - t["vb"] <= x + 1e-9, t["tok_b"] - t["pt_b"], 0.0)))
            p1, p2 = self._thr[x]
            sel = th == x
            out[sel] = np.where(k[sel] == 1, p1[nb[sel]] - p1[na[sel]], p2[nb[sel]] - p2[na[sel]])
        return out








############################################################
# bucket_rows
############################################################
#
# One tape bucket and its proposals → (paths, entries) as
# DataFrames (see the header).
#
# Used by:
#   - main (below)
############################################################

def bucket_rows(con, k, props, cap_epoch):
    files = [f"{TAPE_DIR['v1']}/b={k:02d}.parquet", f"{TAPE_DIR['v2']}/b={k:02d}.parquet"]
    con.register("pm", props[["mkt"]].drop_duplicates())
    tape = Tape(prepare(load_bucket(con, files, f"t.epoch < {cap_epoch} AND t.mkt IN (SELECT mkt FROM pm)")))
    m, T, tok = props["mkt"].to_numpy(np.int64), props["T"].to_numpy(np.int64), props["token"].to_numpy()


    # STEP 1: the price path and the reaction
    # =======================================
    paths = props[["mkt", "block", "log_index", "T", "token"]].copy()
    for off in OFFSETS:
        last, age, mid = tape.price(m, T + off, tok)
        paths[f"p_{off}"], paths[f"age_{off}"], paths[f"mid_{off}"] = last, age, mid
    for level in (0.99, 0.995):
        paths[f"t{int(level * 1000)}"] = tape.first_at(m, T, tok, level) - T
    for a, b in ((0, 60), (60, 600), (600, 3600)):
        _, paths[f"usd_{a}_{b}"] = tape.buys(m, T + a, T + b, tok)


    # STEP 2: the rule entries per decision delay and limit cap
    # =========================================================
    rows = []
    for d in DELAYS:
        x = T + d
        ref, ref_age, mid = tape.price(m, x, tok)
        for c in CAPS:
            e = props[["mkt", "block", "log_index", "T", "token", "dispute_ts"]].copy()
            e["delay"], e["cap"], e["t"], e["ref"], e["ref_age"], e["mid"] = d, c, x, ref, ref_age, mid
            for h in (120, 300):
                btok, busd = tape.limit_buys(m, x, x + h, tok, c)
                e[f"tok{h}"] = np.where(btok > 1e-6, btok, np.nan)
                # token-k VWAP = USD / tokens on both sides (token 2's USD is tok_b - pt_b)
                e[f"q{h}"] = np.where(btok > 1e-6, busd / np.where(btok > 0, btok, 1), np.nan)
            nq, nat = tape.next_limit_buy(m, x, tok, c)
            ok = (nat - x) <= NEXT_MAX
            e["q_nxt"], e["nxt_lag"] = np.where(ok, nq, np.nan), np.where(ok, nat - x, np.nan)
            entry = np.where(np.isfinite(e.q120), np.maximum(e.q120, np.nan_to_num(ref, nan=0.0) - 0.05), np.nan)
            th = np.minimum(np.minimum(np.ceil((entry + 0.01) * 200 - 1e-9) / 200, 1.0), c)
            e["cap_th"] = th
            e["cap_1h"] = np.where(np.isfinite(th), tape.cap_usd(m, x, x + 3600, tok, np.where(np.isfinite(th), th, 1.0)), np.nan)
            rows.append(e)
    return paths, pd.concat(rows, ignore_index=True)








############################################################
# main
############################################################
#
# All buckets for the period on the command line; the test
# period needs FAV_TOUCH_TEST=1.
#
# Used by:
#   - run by hand (docker run line in the header)
#   - 08_test.py (test period)
############################################################

def main():
    period = sys.argv[1]
    if period == "design":
        t_from, t_to, cap_epoch = DESIGN_START, DESIGN_END, DESIGN_END + 86400
    elif period == "test" and os.environ.get("FAV_TOUCH_TEST") == "1":
        t_from, t_to, cap_epoch = DESIGN_END, TEST_END, RES_EDGE
    else:
        sys.exit("the test period runs only with FAV_TOUCH_TEST=1")
    con = open_con()
    props = load_proposals(con, t_from, t_to)
    started = time.time()
    paths, entries = [], []
    for k in range(N_BUCKETS):
        part = props[props.mkt % N_BUCKETS == k]
        if part.empty:
            continue
        p, e = bucket_rows(con, k, part, cap_epoch)
        paths.append(p)
        entries.append(e)
        print(f"{period}: bucket {k:2d} → {len(part):,} proposals ({time.time() - started:.0f}s)", flush=True)
    pd.concat(paths, ignore_index=True).to_parquet(f"{CACHE}/paths_{period}.parquet", index=False)
    pd.concat(entries, ignore_index=True).to_parquet(f"{CACHE}/entries_{period}.parquet", index=False)








if __name__ == "__main__":
    main()
