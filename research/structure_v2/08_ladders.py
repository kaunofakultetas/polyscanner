############################################################
#  [*] structure_v2/08_ladders — Q2 engine: monotonicity of
#      nested ladders at real fills, episodes, execution
#
#  In a family of 04_families.py every pair (s, l) with s
#  STRICTER than l (larger rank) must satisfy p_s <= p_l.
#  At real fills the tradable violation is
#
#    dev = b_s - a_l   (a fresh bid on the strict leg above
#                       a fresh ask on the loose one)
#
#  — buy No on s at 1 - b_s and Yes on l at a_l: cost
#  1 - dev (+ fees), and the pair pays >= 1 in every state
#  of the world (strict Yes ⇒ loose Yes; strict No pays the
#  No), 2 if l happens and s does not. Unlike a neg-risk
#  set nothing converts early: the capital is locked until
#  the payoff is realized — the strict market's resolution
#  if it resolves No, else the loose one's.
#    edge = dev - fee(No @ 1 - b_s) - fee(Yes @ a_l)
#  (charged by the reports, as in 06_sets.py: this engine is
#  fee-free and keeps the signal and fill prices of both
#  tokens bought). A family's state at a grid second is its
#  BEST valid pair (max dev over pairs with both legs fresh,
#  current and passing 04's pair rule — date / path pairs
#  must have been listed within 7 days of each other).
#  Plain-price
#  diagnostic: the share of fresh time a strict leg's last
#  fill (either side) sits above an adjacent looser leg's
#  ("any" basket).
#
#  Episodes, latencies and the delayed execution are those
#  of 06_sets.py (OBS / ACT / WAIT, next real fill on the
#  needed side; every gross criterion executed). The
#  executed pair is the episode's best pair at its start.
#
#  Windows as in 06_sets.py (v1 all; v2 design; v2 test only
#  from the pre-registered test script).
#
#  Outputs (cache/ladders_<era>_<window>/): episodes_bNN,
#  execs_bNN, hist_bNN, stats_bNN parquet parts.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e OMP_NUM_THREADS=1 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/08_ladders.py v1 all
############################################################


import importlib
import os
import sys
import time

import numpy as np
import pandas as pd

from structure_lib import CACHE, FAMILIES_PATH, MARKETS_PATH, N_BUCKETS, log, open_con, stats_rel

gt = importlib.import_module("05_group_tape")
fam = importlib.import_module("04_families")
sets = importlib.import_module("06_sets")

FRESH_S = sets.FRESH_S
LATENCIES = sets.LATENCIES
WAIT_S = sets.WAIT_S
GROSS_TH = sets.GROSS_TH
DEV_EDGES = sets.DEV_EDGES
WINDOWS = sets.WINDOWS
BUCKETS = sets.BUCKETS
CHUNK_CELLS = 3_000_000

# at most this many pairs per family are tracked (the
# largest strike ladders: the nearest-rank pairs first)
MAX_PAIRS = 400








############################################################
# load_legs
############################################################
#
# Per-leg metadata of every family (legs ordered loosest
# first): mkt, ftype, category, win1, t0 (era first fill),
# t_dead (resolution, else last fill + 1 h), t_pay (when a
# leg's payoff is realized: resolution, else last fill),
# listing time (04's t0, for the pair rule).
#
# Used by:
#   - main (below)
############################################################

def load_legs(con, era):
    other = "v2" if era == "v1" else "v1"
    return con.execute(f"""
        SELECT g.gid, g.leg, g.mkt, f.ftype, f.rank, f.t0 AS t_list, m.category, m.win1,
               s.t0, coalesce(m.resolved_epoch, greatest(s.t_last, coalesce(s2.t_last, 0)) + {sets.DEAD_AFTER_S}) AS t_dead,
               coalesce(m.resolved_epoch, greatest(s.t_last, coalesce(s2.t_last, 0))) AS t_pay
        FROM read_parquet('{gt.GROUPS_PATH}') g
        JOIN read_parquet('{FAMILIES_PATH}') f USING (mkt)
        JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        LEFT JOIN {stats_rel(era)} s USING (mkt)
        LEFT JOIN {stats_rel(other)} s2 USING (mkt)
        WHERE g.kind = 'fam'
        ORDER BY g.gid, g.leg
    """).df()








############################################################
# family_pairs
############################################################
#
# The valid (strict, loose) leg pairs of one family:
# strictly larger rank, the 04 pair rule (pair_ok, inlined
# in numpy: one small pandas frame per family cost more than
# the family itself), nearest ranks first, capped at
# MAX_PAIRS.
#
# Used by:
#   - process_family (below)
############################################################

def family_pairs(legs):
    L = len(legs)
    l_idx, s_idx = np.triu_indices(L, k=1)
    rk = legs["rank"].to_numpy()
    t_list = legs.t_list.to_numpy(dtype=float)
    ok = rk[s_idx] > rk[l_idx]
    if legs.ftype.iloc[0] in fam.WINDOWED:
        ok &= np.abs(t_list[s_idx] - t_list[l_idx]) <= fam.LISTED_TOGETHER
    s_idx, l_idx = s_idx[ok], l_idx[ok]
    order = np.argsort(s_idx - l_idx, kind="stable")[:MAX_PAIRS]
    return s_idx[order], l_idx[order]








############################################################
# family_state
############################################################
#
# Per grid second: the best pair's gross dev, its signal
# prices (No on the strict leg, Yes on the loose leg),
# which pair, its expiry, the gap between its two legs'
# fill times (span), and the adjacent-pair any-side
# diagnostic (max over adjacent valid pairs of x_s - x_l).
#
# Used by:
#   - process_family (below)
############################################################

def family_state(legs, series, grid, ps, pl):
    L = len(series)
    t0 = legs.t0.to_numpy(dtype=float)
    t_dead = legs.t_dead.to_numpy(dtype=float)
    T = len(grid)
    out = {k: np.full(T, np.nan) for k in ("dev", "sig_no", "sig_yes", "exp", "pair", "xdev", "span")}
    adj = (ps - pl) == 1
    step = max(1, CHUNK_CELLS // max(L, len(ps)))
    for c0 in range(0, T, step):
        g = grid[c0:c0 + step].astype(float)
        AT, AP, BT, BP, XT, XP = (np.empty((len(g), L)) for _ in range(6))
        for i, s in enumerate(series):
            AT[:, i], AP[:, i] = sets.last_before(s["at"], s["ap"], g)
            BT[:, i], BP[:, i] = sets.last_before(s["bt"], s["bp"], g)
            XT[:, i], XP[:, i] = sets.last_before(s["xt"], s["xp"], g)
        gc = g[:, None]
        cur = (t0[None, :] <= gc) & (gc < t_dead[None, :])
        afresh = (gc - AT <= FRESH_S) & cur
        bfresh = (gc - BT <= FRESH_S) & cur
        xfresh = (gc - XT <= FRESH_S) & cur
        sl = slice(c0, c0 + len(g))


        # STEP 1: every pair's gross dev, the best pair
        # =============================================
        ok = bfresh[:, ps] & afresh[:, pl]
        bs, al = np.nan_to_num(BP[:, ps], nan=0.5), np.nan_to_num(AP[:, pl], nan=0.5)
        dev = np.where(ok, bs - al, -np.inf)
        best = np.argmax(dev, axis=1)
        rows = np.arange(len(g))
        valid = ok.any(1)
        out["dev"][sl] = np.where(valid, dev[rows, best], np.nan)
        out["sig_no"][sl] = np.where(valid, 1 - bs[rows, best], np.nan)
        out["sig_yes"][sl] = np.where(valid, al[rows, best], np.nan)
        out["pair"][sl] = np.where(valid, best, np.nan)
        out["exp"][sl] = np.where(valid, np.minimum(BT[rows, ps[best]], AT[rows, pl[best]]) + FRESH_S, np.nan)
        out["span"][sl] = np.where(valid, np.abs(BT[rows, ps[best]] - AT[rows, pl[best]]), np.nan)


        # STEP 2: adjacent-pair plain-price diagnostic
        # ============================================
        if adj.any():
            xa = xfresh[:, ps[adj]] & xfresh[:, pl[adj]]
            xd = np.where(xa, np.nan_to_num(XP[:, ps[adj]]) - np.nan_to_num(XP[:, pl[adj]]), -np.inf)
            out["xdev"][sl] = np.where(xa.any(1), xd.max(1), np.nan)
    return out








############################################################
# execute_pair
############################################################
#
# The delayed execution of one pair: next bid fill on the
# strict leg (we buy its No at 1 - b) and next ask fill on
# the loose leg (we buy its Yes), each within WAIT_S of tau.
# Returns (filled legs, No price, Yes price, their worst
# prices, payoff per unit, capacity in units, last fill
# time) — fee-free; prices NaN unless both legs fill.
#
# Used by:
#   - process_family (below)
############################################################

def execute_pair(series, s, l, tau, win):
    got = []
    for i, side in ((s, "no"), (l, "yes")):
        z = series[i]
        t, p, w, sz = (z["bt"], z["bp"], z["bl"], z["bsz"]) if side == "no" else (z["at"], z["ap"], z["ah"], z["asz"])
        j = np.searchsorted(t, tau, side="left")
        if j < len(t) and t[j] <= tau + WAIT_S:
            q, qw = (1 - p[j], 1 - w[j]) if side == "no" else (p[j], w[j])
            got.append((q, qw, sz[j], t[j], (1 - win[i]) if side == "no" else win[i]))
        else:
            got.append(None)
    n = sum(g is not None for g in got)
    if n < 2:
        return (n, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan)
    (qn, qwn, zn, tn, pn), (qy, qwy, zy, ty, py) = got
    return 2, qn, qy, qwn, qwy, pn + py, min(zn, zy), max(tn, ty)








############################################################
# process_family
############################################################
#
# One family: state, histograms (best-pair dev and the
# adjacent any-side diagnostic), episodes per criterion and
# the delayed execution of every episode. Appends to the
# collectors; only states / episodes inside `keep` count.
#
# Used by:
#   - main (below)
############################################################

def process_family(gid, r, legs, col, keep):
    L = len(legs)
    ps, pl = family_pairs(legs)
    if len(ps) == 0:
        return
    series = sets.leg_series(r, L)
    grid = np.unique(r["epoch"])
    st = family_state(legs, series, grid, ps, pl)
    win = legs.win1.to_numpy(dtype=float)
    t_pay = legs.t_pay.to_numpy(dtype=float)
    gnext = np.append(grid[1:].astype(float), np.inf)
    inkeep = (grid >= keep[0]) & (grid < keep[1])


    # STEP 1: time-weighted histograms
    # ================================
    for basket, dev, exp in (("pair", st["dev"], st["exp"]), ("any", st["xdev"], grid + FRESH_S)):
        ok = ~np.isnan(dev) & inkeep
        if not ok.any():
            continue
        hold = np.clip(np.minimum(gnext, exp) - grid, 0, FRESH_S)[ok]
        b = np.searchsorted(DEV_EDGES, dev[ok], side="right") - 1
        sec = np.bincount(b, weights=hold, minlength=len(DEV_EDGES) - 1)
        col["hist"].append({"gid": gid, "basket": basket, "bin": np.arange(len(sec)), "sec": sec})
    col["stats"].append((gid, L, len(ps), len(grid), int((~np.isnan(st["dev"]) & inkeep).sum()), float(grid[0]), float(grid[-1])))


    # STEP 2: episodes per criterion, each executed
    # =============================================
    ok = ~np.isnan(st["dev"])
    exp = np.where(ok, st["exp"], -np.inf)
    for crit, th in GROSS_TH.items():
        cond = ok & (np.nan_to_num(st["dev"], nan=-1) > th)
        s_i, e_i, end_t = sets.runs(cond, grid, exp)
        inwin = (grid[s_i] >= keep[0]) & (grid[s_i] < keep[1])
        s_i, e_i, end_t = s_i[inwin], e_i[inwin], end_t[inwin]
        if len(s_i) == 0:
            continue
        t_start = grid[s_i].astype(float)
        dmax = np.maximum.reduceat(np.where(cond, st["dev"], -np.inf), s_i)
        col["eps"].append({
            "gid": gid, "basket": "pair", "crit": crit, "t_start": t_start, "t_end": end_t,
            "dev_start": st["dev"][s_i], "dev_max": dmax, "n_states": e_i - s_i + 1,
            "by_expiry": end_t >= exp[e_i], "span": st["span"][s_i]})
        for lat, (obs, act) in LATENCIES.items():
            for j in np.flatnonzero(end_t - t_start >= obs):
                p = int(st["pair"][s_i[j]])
                s, l = ps[p], pl[p]
                n, qn, qy, qwn, qwy, pay, cap, t_last = execute_pair(series, s, l, t_start[j] + act, win)
                t_real = t_pay[s] if win[s] == 0 else t_pay[l]
                col["exe"].append((gid, crit, lat, t_start[j], int(legs.mkt.iloc[s]), int(legs.mkt.iloc[l]), n,
                                   float(st["sig_no"][s_i[j]]), float(st["sig_yes"][s_i[j]]), qn, qy, qwn, qwy, pay, cap,
                                   t_last, float(st["dev"][s_i[j]]), float(end_t[j] - t_start[j]), t_real))








############################################################
# main
############################################################
#
# Bucket by bucket over the family groups (same resumable
# loop as 06_sets.py).
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    era, window = sys.argv[1], sys.argv[2]
    (r0, r1), keep = WINDOWS[window]
    con = open_con()
    out = f"{CACHE}/ladders_{era}_{window}{sets.OUT_SUFFIX}"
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
            WHERE gid IN (SELECT DISTINCT gid FROM read_parquet('{gt.GROUPS_PATH}') WHERE kind = 'fam')
              AND epoch >= {r0} AND epoch < {r1}
            ORDER BY gid, epoch, leg
        """).fetchnumpy()
        r = {c: np.ma.filled(v, np.nan) if np.ma.isMaskedArray(v) else np.asarray(v) for c, v in r.items()}
        col = {"eps": [], "exe": [], "hist": [], "stats": []}
        gids = r["gid"]
        bnd = np.flatnonzero(np.diff(gids)) + 1
        starts, ends = np.append(0, bnd), np.append(bnd, len(gids))
        for s0, s1 in zip(starts, ends):
            gid = int(gids[s0])
            process_family(gid, {c: r[c][s0:s1] for c in r if c != "gid"}, by_gid[gid], col, keep)
        if col["eps"]:
            sets.frame(col["eps"]).to_parquet(f"{out}/episodes_b{k:02d}.parquet", index=False)
        pd.DataFrame(col["exe"], columns=["gid", "crit", "lat", "t_start", "mkt_s", "mkt_l", "n_filled", "sig_no", "sig_yes",
                                          "px_no", "px_yes", "pw_no", "pw_yes", "payoff", "cap_units", "t_fill_last",
                                          "dev_signal", "dur", "t_real"]
                     ).to_parquet(f"{out}/execs_b{k:02d}.parquet", index=False)
        if col["hist"]:
            sets.frame(col["hist"]).to_parquet(f"{out}/hist_b{k:02d}.parquet", index=False)
        pd.DataFrame(col["stats"], columns=["gid", "n_legs", "n_pairs", "n_grid", "n_ok", "t_first", "t_last"]
                     ).to_parquet(f"{out}/stats_b{k:02d}.parquet", index=False)
        log(f"{era} bucket {k}: {len(starts):,} families, {len(gids):,} rows ({time.time() - t:.0f}s)")








if __name__ == "__main__":
    main()
