############################################################
#  [*] structure_v2/06_sets — Q1 engine: neg-risk set sums
#      at real fills, episodes and delayed basket execution
#
#  In a neg-risk set exactly one outcome wins, so the Yes
#  prices must sum to 1. With fills only (no book) the
#  executable prices of leg i at second t are its LAST real
#  maker fills on each side (02_tape.py):
#
#    a_i — last ask fill (a taker BOUGHT Yes there)
#    b_i — last bid fill (a taker SOLD Yes there; buying No
#          cost 1 - b_i)
#
#  each usable only while FRESH (filled within F seconds of
#  t: the legs' fills are near-simultaneous). Two baskets:
#
#    yes — buy Yes on every CURRENT leg (existing at t — its
#          creation, not its first fill: a leg that exists but
#          has not traded yet has no ask, so the basket is not
#          computable — and not yet resolved): cost S_a = Σ a_i
#          (+ fees), pays 1 at resolution iff the winner is
#          among them (a set whose winner is unlisted or not yet
#          traded pays 0 — counted, not assumed away);
#          gross dev = 1 - S_a
#    no  — buy No on every leg with a fresh bid (a subset K,
#          k >= 2; "no_full" in the histograms when K is every
#          current leg): cost Σ (1 - b_i) (+ fees). The NegRisk
#          adapter converts k No into k - 1 USDC at once, so
#          the profit S_b - 1 - fees is LOCKED at execution
#          (plus free Yes on the other legs); dev = S_b - 1
#  (the "any" sum Σ last fill, either side, is the plain
#  price-sum diagnostic).
#
#  Every grid second (a second in which any leg filled)
#  carries the state; it holds until the next grid second
#  or until a basket leg's fill goes stale. Runs of seconds
#  with dev > θ (or edge > 0) are EPISODES: start, end,
#  duration, size, and how they ended — by a fill showing
#  the deviation gone, or by EXPIRY (a basket leg went stale
#  first: the deviation may have lived on unseen).
#
#  Execution (the tradable version): we see fills OBS s late
#  and act ACT s after an episode starts. An episode is
#  acted on if it lasted >= OBS s; each basket leg then
#  fills at its NEXT real fill on the needed side in
#  [start + ACT, start + ACT + WAIT] — at that second's VWAP
#  (and, conservatively, its worst price), size = what
#  traded there. Legs that do not trade in the window leave
#  the basket incomplete (reported, PnL of the filled legs
#  held to resolution). Latencies (OBS, ACT): (15, 30) base,
#  (5, 10) fast, (30, 60) slow. Every gross criterion is
#  executed (episodes start when dev first exceeds θ).
#
#  Fees are NOT applied here: each execution keeps the
#  prices of the tokens bought — at the signal (sig) and at
#  the fills (px VWAP, pw worst), as per-leg lists — so the
#  reports and the test charge the measured V2 schedule
#  (fees_lib) and the trading rule "net edge at the signal
#  > m" is evaluated there. V1 fills were fee-free; V1
#  results show what the same trades would cost today.
#
#  Windows: v1 — the whole V1 tape; v2 design — V2 fills
#  before TEST_START only (the test months are never read);
#  v2 test — run ONLY by the pre-registered test script with
#  the frozen parameters: fills from TEST_START - 1 day (state
#  warm-up), episodes starting in [TEST_START, TEST_END).
#
#  Outputs (cache/sets_<era>_<window>/): episodes_bNN,
#  execs_bNN, hist_bNN, stats_bNN parquet parts.
#  07_sets_report.py turns them into results/.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e OMP_NUM_THREADS=1 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/06_sets.py v1 all
#    (… 06_sets.py v2 design)
############################################################


import importlib
import os
import sys
import time

import numpy as np
import pandas as pd

from structure_lib import CACHE, MARKETS_PATH, N_BUCKETS, TEST_END, TEST_START, log, open_con, stats_rel

gt = importlib.import_module("05_group_tape")

# freshness window: a leg's last fill counts as its current
# price for this many seconds (STRUCT_FRESH overrides it for
# a sensitivity run, written to <out>_F<s>)
FRESH_S = int(os.environ.get("STRUCT_FRESH", "60"))
OUT_SUFFIX = "" if FRESH_S == 60 else f"_F{FRESH_S}"

# latency variants (OBS = how late we see fills, ACT = when
# we act after the episode starts) and the per-leg fill wait
LATENCIES = {"base": (15, 30), "fast": (5, 10), "slow": (30, 60)}
WAIT_S = 60

# episode criteria: gross deviation thresholds (each one
# executed); "gross0" means a sum genuinely off 1, not float
# noise around an exact 1.00
GROSS_TH = {"gross0": 1e-9, "gross1c": 0.01, "gross2c": 0.02, "gross5c": 0.05}

# deviation histogram bins (dev = 1 - S_a, S_b - 1, S_any - 1);
# a sum of exactly 1 (to float noise) gets its own zero bin
DEV_EDGES = np.array([-np.inf, -0.10, -0.05, -0.03, -0.02, -0.01, -0.005, -1e-9, 1e-9, 0.005, 0.01, 0.02, 0.03, 0.05,
                      0.10, np.inf])

# cap on grid × legs cells per chunk (memory)
CHUNK_CELLS = 3_000_000

# fill range read and episode-start range kept per window
WINDOWS = {
    "all": ((0, 2**31), (0, 2**31)),
    "design": ((0, TEST_START), (0, TEST_START)),
    "test": ((TEST_START - 86400, TEST_END + 3600), (TEST_START, TEST_END)),
}

# STRUCT_BUCKETS=0,1 limits a run to some buckets (smoke
# tests write to the same parts — delete them afterwards)
BUCKETS = [int(b) for b in os.environ["STRUCT_BUCKETS"].split(",")] if os.environ.get("STRUCT_BUCKETS") else range(N_BUCKETS)

# a leg whose resolution time is unknown (most of V1) counts
# as dead from its last fill + DEAD_AFTER_S only if it last
# traded at <= DEAD_PRICE (a loser fading out); otherwise it
# lives to the end — a set's WINNER stops trading before
# resolution (nobody sells it below $1) while its losers
# keep printing dust at 0.1c, so a last-fill rule would drop
# the winner and fake an under-round
DEAD_AFTER_S = 3600
DEAD_PRICE = 0.05








############################################################
# load_legs
############################################################
#
# Per-leg metadata of every set: leg, mkt, category, win1,
# t0 (first fill of the era), t_born (when the leg EXISTED:
# catalog creation time, else the chain creation block
# interpolated on 02_tape.py's block maps, never later than
# the first fill), t_dead (resolution time, else the
# DEAD_PRICE rule), set size.
#
# Used by:
#   - main (below)
############################################################

def load_legs(con, era):
    maps = [f"read_parquet('{CACHE}/blockmap_{e}.parquet')" for e in ("v1", "v2") if os.path.exists(f"{CACHE}/blockmap_{e}.parquet")]
    bm = con.execute(" UNION ALL ".join(f"SELECT * FROM {m}" for m in maps) + " ORDER BY block").df() if maps else None
    legs = con.execute(f"""
        SELECT g.gid, g.leg, g.mkt, g.n_listed, g.n_traded, m.category, m.win1, s.t0, m.created_epoch, m.created_block,
               coalesce(m.resolved_epoch,
                        CASE WHEN coalesce(CASE WHEN s2.t_last > s.t_last OR s.t_last IS NULL THEN s2.p_last ELSE s.p_last END, 1)
                                  <= {DEAD_PRICE}
                             THEN greatest(s.t_last, coalesce(s2.t_last, 0)) + {DEAD_AFTER_S} END, 1e12) AS t_dead
        FROM read_parquet('{gt.GROUPS_PATH}') g
        JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        LEFT JOIN {stats_rel(era)} s USING (mkt)
        LEFT JOIN {stats_rel("v2" if era == "v1" else "v1")} s2 USING (mkt)
        WHERE g.kind = 'set'
        ORDER BY g.gid, g.leg
    """).df()
    born = legs.created_epoch.astype(float)
    if bm is not None:
        by_block = np.interp(legs.created_block.astype(float).fillna(-1), bm.block.to_numpy(float), bm.epoch.to_numpy(float),
                             left=np.nan, right=np.nan)
        born = born.fillna(pd.Series(by_block, index=legs.index))
    t0 = legs.t0.astype(float)
    legs["t_born"] = np.fmin(born.fillna(t0), t0.fillna(1e12))
    return legs








############################################################
# leg_series
############################################################
#
# Splits one set's rows (sorted by epoch) into per-leg
# arrays: ask fills (t, VWAP, worst, size), bid fills, and
# any-side fills (t, VWAP).
#
# Used by:
#   - process_set (below)
############################################################

def leg_series(r, n_legs):
    order = np.argsort(r["leg"], kind="stable")
    cols = {k: v[order] for k, v in r.items()}
    bounds = np.searchsorted(cols["leg"], np.arange(n_legs + 1))
    out = []
    for i in range(n_legs):
        sl = slice(bounds[i], bounds[i + 1])
        ep, na, nb = cols["epoch"][sl], cols["n_a"][sl], cols["n_b"][sl]
        ta_, tb_ = cols["tok_a"][sl].astype(float), cols["tok_b"][sl].astype(float)
        pa_, pb_ = cols["pt_a"][sl].astype(float), cols["pt_b"][sl].astype(float)
        ma, mb = na > 0, nb > 0
        ha, lb = cols["hi_a"][sl].astype(float), cols["lo_b"][sl].astype(float)
        # tok is rounded to 2 decimals: a dust second can carry
        # tok = 0, then its exact extreme price stands in
        ap = np.where(ta_ > 0, pa_ / np.where(ta_ > 0, ta_, 1), ha)
        bp = np.where(tb_ > 0, pb_ / np.where(tb_ > 0, tb_, 1), lb)
        xp = np.where(ta_ + tb_ > 0, (pa_ + pb_) / np.where(ta_ + tb_ > 0, ta_ + tb_, 1), np.where(ma, ha, lb))
        out.append({
            "at": ep[ma], "ap": ap[ma], "ah": ha[ma], "asz": ta_[ma],
            "bt": ep[mb], "bp": bp[mb], "bl": lb[mb], "bsz": tb_[mb],
            "xt": ep, "xp": xp,
        })
    return out








############################################################
# last_before
############################################################
#
# For grid seconds g: the index of each leg's last fill at
# or before g (-1 when none), its time (-inf) and value.
#
# Used by:
#   - set_state (below)
############################################################

def last_before(t, v, g):
    i = np.searchsorted(t, g, side="right") - 1
    ok = i >= 0
    ii = np.where(ok, i, 0)
    tt = np.where(ok, t[ii] if len(t) else 0, -1e18).astype(float)
    vv = np.where(ok, v[ii] if len(t) else 0, np.nan).astype(float)
    return tt, vv








############################################################
# set_state
############################################################
#
# The per-grid-second state vectors of one set, built in
# chunks of the grid (CHUNK_CELLS): yes / no / any validity,
# sums, basket size, the
# state's expiry (first instant a basket leg goes stale) and
# the span of its legs' fill times (0-2 s: every leg filled
# in the same block — typically one taker sweeping the set,
# i.e. the arbitrage being taken, not left open).
#
# Used by:
#   - process_set (below)
############################################################

def set_state(legs, series, grid):
    L = len(series)
    t0 = legs.t_born.to_numpy(dtype=float)
    t_dead = legs.t_dead.to_numpy(dtype=float)
    out = {k: np.empty(len(grid)) for k in
           ("ncur", "yes_ok", "S_a", "exp_a", "span_a", "k", "S_b", "exp_b", "span_b", "any_ok", "S_x")}
    step = max(1, CHUNK_CELLS // L)
    for c0 in range(0, len(grid), step):
        g = grid[c0:c0 + step].astype(float)
        AT, AP, BT, BP, XT, XP = (np.empty((len(g), L)) for _ in range(6))
        for i, s in enumerate(series):
            AT[:, i], AP[:, i] = last_before(s["at"], s["ap"], g)
            BT[:, i], BP[:, i] = last_before(s["bt"], s["bp"], g)
            XT[:, i], XP[:, i] = last_before(s["xt"], s["xp"], g)
        gc = g[:, None]
        cur = (t0[None, :] <= gc) & (gc < t_dead[None, :])
        afresh = gc - AT <= FRESH_S
        bfresh = (gc - BT <= FRESH_S) & cur
        xfresh = gc - XT <= FRESH_S
        ncur = cur.sum(1)
        sl = slice(c0, c0 + len(g))


        # STEP 1: yes basket — every current leg has a fresh ask
        # ======================================================
        out["ncur"][sl] = ncur
        out["yes_ok"][sl] = (ncur >= 2) & (afresh | ~cur).all(1)
        APc = np.where(cur, np.nan_to_num(AP), 0)
        out["S_a"][sl] = APc.sum(1)
        out["exp_a"][sl] = np.where(cur, AT + FRESH_S, np.inf).min(1)
        out["span_a"][sl] = np.where(cur, AT, -np.inf).max(1) - np.where(cur, AT, np.inf).min(1)


        # STEP 2: no basket — the legs with a fresh bid
        # =============================================
        out["k"][sl] = bfresh.sum(1)
        out["S_b"][sl] = np.where(bfresh, np.nan_to_num(BP), 0).sum(1)
        out["exp_b"][sl] = np.where(bfresh, BT + FRESH_S, np.inf).min(1)
        out["span_b"][sl] = np.where(bfresh, BT, -np.inf).max(1) - np.where(bfresh, BT, np.inf).min(1)


        # STEP 3: the plain any-side price sum
        # ====================================
        out["any_ok"][sl] = (ncur >= 2) & (xfresh | ~cur).all(1)
        out["S_x"][sl] = np.where(cur, np.nan_to_num(XP), 0).sum(1)
    return out








############################################################
# runs
############################################################
#
# Episodes of a boolean condition on the grid: maximal runs
# of consecutive grid seconds where it holds, broken also
# where the state expires before the next grid second. Each
# episode ends at the first failing grid second or at the
# expiry of its last state, whichever comes first. Returns
# (start index, last index, end time).
#
# Used by:
#   - process_set (below)
############################################################

def runs(cond, grid, expiry):
    if not cond.any():
        return np.empty(0, int), np.empty(0, int), np.empty(0)
    nxt = np.append(grid[1:].astype(float), np.inf)
    cont = cond & np.append(cond[1:], False) & (nxt <= expiry)
    starts = np.flatnonzero(cond & ~np.insert(cont[:-1], 0, False))
    ends = np.flatnonzero(cond & ~cont)
    end_t = np.minimum(nxt[ends], expiry[ends])
    return starts, ends, end_t








############################################################
# execute
############################################################
#
# The delayed execution of a batch of episodes of one set
# and basket, vectorized over episodes: the basket legs at
# each episode start (yes: the current legs; no: the legs
# with a fresh bid), their signal prices, then each leg's
# next real fill on the needed side in [tau, tau + WAIT_S].
# Prices are of the TOKEN BOUGHT (Yes: the ask; No: 1 - the
# bid). Returns per episode: basket legs, filled legs, the
# per-leg lists sig (signal, basket legs) and px / pw
# (VWAP / worst, filled legs), payoff of the filled legs
# held to resolution (NaN if one is unresolved), capacity in
# set units (min size over filled legs), last fill time.
#
# Used by:
#   - process_set (below)
############################################################

def execute(series, legs, side, t1, tau, win):
    E, L = len(t1), len(series)
    t0 = legs.t_born.to_numpy(dtype=float)
    t_dead = legs.t_dead.to_numpy(dtype=float)
    cur = (t0[None, :] <= t1[:, None]) & (t1[:, None] < t_dead[None, :])
    inb, fil = np.zeros((E, L), bool), np.zeros((E, L), bool)
    sig, px, pw = (np.full((E, L), np.nan) for _ in range(3))
    # capacity is the min size over FILLED legs: a leg that never
    # fills must not poison it
    sz, tf = np.full((E, L), np.inf), np.full((E, L), -np.inf)
    for i, s in enumerate(series):
        if side == "yes":
            at, ap = last_before(s["at"], s["ap"], t1)
            inb[:, i] = cur[:, i]
            sig[:, i] = ap
            t, p, w, z = s["at"], s["ap"], s["ah"], s["asz"]
        else:
            bt, bp = last_before(s["bt"], s["bp"], t1)
            inb[:, i] = cur[:, i] & (t1 - bt <= FRESH_S)
            sig[:, i] = 1 - bp
            t, p, w, z = s["bt"], s["bp"], s["bl"], s["bsz"]
        if len(t) == 0:
            continue
        j = np.searchsorted(t, tau, side="left")
        jj = np.minimum(j, len(t) - 1)
        ok = inb[:, i] & (j < len(t)) & (t[jj] <= tau + WAIT_S)
        fil[:, i] = ok
        q, qw = (p[jj], w[jj]) if side == "yes" else (1 - p[jj], 1 - w[jj])
        px[:, i] = np.where(ok, q, np.nan)
        pw[:, i] = np.where(ok, qw, np.nan)
        sz[:, i] = np.where(ok, z[jj], np.inf)
        tf[:, i] = np.where(ok, t[jj], -np.inf)
    pay_leg = win[None, :] if side == "yes" else 1 - win[None, :]
    n = fil.sum(1)
    pay = np.where(fil, pay_leg, 0).sum(1)
    pay = np.where((fil & np.isnan(pay_leg)).any(1), np.nan, pay)
    has = n > 0
    lists = lambda m, v: np.array([row[mask] for row, mask in zip(v, m)] + [None], dtype=object)[:-1]
    return (inb.sum(1), n, lists(inb, sig), lists(fil, px), lists(fil, pw), np.where(has, pay, np.nan),
            np.where(has, sz.min(1), np.nan), np.where(has, np.where(fil, tf, -np.inf).max(1), np.nan))








############################################################
# process_set
############################################################
#
# One set: state vectors, deviation histograms, episodes per
# criterion, and the delayed execution of every episode per
# latency variant. Appends to the collectors;
# only episodes STARTING inside `keep` are kept, and only
# states inside it enter the histograms.
#
# Used by:
#   - main (below)
############################################################

def process_set(gid, r, legs, col, keep=(0, 2**31)):
    L = len(legs)
    series = leg_series(r, L)
    grid = np.unique(r["epoch"])
    st = set_state(legs, series, grid)
    win = legs.win1.to_numpy(dtype=float)
    gnext = np.append(grid[1:].astype(float), np.inf)
    inkeep = (grid >= keep[0]) & (grid < keep[1])


    # STEP 1: time-weighted deviation histograms
    # ==========================================
    for basket, ok, dev, exp in (("yes", st["yes_ok"] > 0, 1 - st["S_a"], st["exp_a"]),
                                 ("no", st["k"] >= 2, st["S_b"] - 1, st["exp_b"]),
                                 ("no_full", (st["k"] >= 2) & (st["k"] == st["ncur"]), st["S_b"] - 1, st["exp_b"]),
                                 ("any", st["any_ok"] > 0, st["S_x"] - 1, None)):
        ok = ok & inkeep
        if not ok.any():
            continue
        hold = np.minimum(gnext, exp if exp is not None else grid + FRESH_S) - grid
        hold = np.clip(hold, 0, FRESH_S)[ok]
        b = np.searchsorted(DEV_EDGES, dev[ok], side="right") - 1
        sec = np.bincount(b, weights=hold, minlength=len(DEV_EDGES) - 1)
        col["hist"].append({"gid": gid, "basket": basket, "bin": np.arange(len(sec)), "sec": sec})
    col["stats"].append((gid, L, len(grid), int((st["yes_ok"] > 0).sum()), int((st["k"] >= 2).sum()),
                         int((st["any_ok"] > 0).sum()), float(grid[0]), float(grid[-1])))


    # STEP 2: episodes per criterion, each executed
    # =============================================
    for basket in ("yes", "no"):
        if basket == "yes":
            ok, dev, exp, k, span = st["yes_ok"] > 0, 1 - st["S_a"], st["exp_a"], st["ncur"], st["span_a"]
        else:
            ok, dev, exp, k, span = st["k"] >= 2, st["S_b"] - 1, st["exp_b"], st["k"], st["span_b"]
        for crit, th in GROSS_TH.items():
            cond = ok & (dev > th)
            s_i, e_i, end_t = runs(cond, grid, exp)
            inwin = (grid[s_i] >= keep[0]) & (grid[s_i] < keep[1])
            s_i, e_i, end_t = s_i[inwin], e_i[inwin], end_t[inwin]
            if len(s_i) == 0:
                continue
            t_start = grid[s_i].astype(float)
            dmax = np.maximum.reduceat(np.where(cond, dev, -np.inf), s_i)
            col["eps"].append({
                "gid": gid, "basket": basket, "crit": crit, "t_start": t_start, "t_end": end_t,
                "k": k[s_i], "ncur": st["ncur"][s_i], "dev_start": dev[s_i], "dev_max": dmax,
                "n_states": e_i - s_i + 1, "by_expiry": end_t >= exp[e_i], "span": span[s_i]})
            for lat, (obs, act) in LATENCIES.items():
                j = np.flatnonzero(end_t - t_start >= obs)
                if len(j) == 0:
                    continue
                t1 = t_start[j]
                nb, n, sig, px, pw, pay, cap, t_last = execute(series, legs, basket, t1, t1 + act, win)
                col["exe"].append({
                    "gid": gid, "basket": basket, "crit": crit, "lat": lat, "t_start": t1, "n_legs": nb, "n_filled": n,
                    "sig": sig, "px": px, "pw": pw, "payoff": pay, "cap_sets": cap, "t_fill_last": t_last,
                    "dev_signal": dev[s_i[j]], "dur": end_t[j] - t1})








############################################################
# frame
############################################################
#
# One DataFrame from a list of record dicts (arrays of one
# length per record; scalars broadcast to it). Building one
# frame per bucket instead of one per record is most of the
# engine's speed: small pandas frames with string columns
# cost ~8 ms each.
#
# Used by:
#   - flush (below)
#   - 08_ladders.py
############################################################

def frame(recs):
    out = {}
    for k in recs[0]:
        parts = []
        for r in recs:
            n = max((len(v) for v in r.values() if isinstance(v, np.ndarray)), default=1)
            v = r[k]
            parts.append(v if isinstance(v, np.ndarray) else np.full(n, v, dtype=object if isinstance(v, str) else None))
        out[k] = np.concatenate(parts)
    return pd.DataFrame(out)








############################################################
# flush
############################################################
#
# Writes the collectors of one bucket to cache/sets_<era>/
# part files (episodes, execs, hist, stats).
#
# Used by:
#   - main (below)
############################################################

def flush(col, out, k):
    if col["eps"]:
        frame(col["eps"]).to_parquet(f"{out}/episodes_b{k:02d}.parquet", index=False)
    if col["exe"]:
        frame(col["exe"]).to_parquet(f"{out}/execs_b{k:02d}.parquet", index=False)
    if col["hist"]:
        frame(col["hist"]).to_parquet(f"{out}/hist_b{k:02d}.parquet", index=False)
    pd.DataFrame(col["stats"], columns=["gid", "n_legs", "n_grid", "n_yes_ok", "n_no_ok", "n_any_ok", "t_first", "t_last"]
                 ).to_parquet(f"{out}/stats_b{k:02d}.parquet", index=False)








############################################################
# main
############################################################
#
# Bucket by bucket: load the bucket's set rows, walk the
# sets, flush. Resumable per bucket (a finished bucket's
# stats part exists).
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    era, window = sys.argv[1], sys.argv[2]
    (r0, r1), keep = WINDOWS[window]
    con = open_con()
    out = f"{CACHE}/sets_{era}_{window}{OUT_SUFFIX}"
    os.makedirs(out, exist_ok=True)
    log(f"F = {FRESH_S}s (fee-free engine: fees are charged by the reports)")
    legs_all = load_legs(con, era)
    by_gid = {g: d.reset_index(drop=True) for g, d in legs_all.groupby("gid")}
    t = time.time()
    for k in BUCKETS:
        if os.path.exists(f"{out}/stats_b{k:02d}.parquet"):
            continue
        r = con.execute(f"""
            SELECT gid, leg, epoch, n_a, tok_a, pt_a, hi_a, n_b, tok_b, pt_b, lo_b
            FROM read_parquet('{gt.gtape_dir(era)}/b={k:02d}.parquet')
            WHERE gid IN (SELECT DISTINCT gid FROM read_parquet('{gt.GROUPS_PATH}') WHERE kind = 'set')
              AND epoch >= {r0} AND epoch < {r1}
            ORDER BY gid, epoch, leg
        """).fetchnumpy()
        # nullable columns (hi_a / lo_b of one-sided seconds) come back masked
        r = {c: np.ma.filled(v, np.nan) if np.ma.isMaskedArray(v) else np.asarray(v) for c, v in r.items()}
        col = {"eps": [], "exe": [], "hist": [], "stats": []}
        gids = r["gid"]
        bnd = np.flatnonzero(np.diff(gids)) + 1
        starts, ends = np.append(0, bnd), np.append(bnd, len(gids))
        for s0, s1 in zip(starts, ends):
            gid = int(gids[s0])
            rr = {c: r[c][s0:s1] for c in r if c != "gid"}
            process_set(gid, rr, by_gid[gid], col, keep)
        flush(col, out, k)
        log(f"{era} bucket {k}: {len(starts):,} sets, {len(gids):,} rows ({time.time() - t:.0f}s)")








if __name__ == "__main__":
    main()
