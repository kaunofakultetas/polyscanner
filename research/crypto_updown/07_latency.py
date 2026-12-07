############################################################
#  [*] 07_latency — how fast do prices catch up with Binance?
#
#  Q2 of the study, on the 5m and 15m windows of the assets
#  with Binance 1s data. Per window a second-by-second grid:
#
#    m[j]   market price at the end of second S+j: p1 of the
#           last maker fill with block time ≤ S+j (ffilled
#           from the last pre-window fill), with its age
#    FV[j]  fair value from the Binance close of second S+j
#           (fv_grid; σ estimator and k as chosen on TRAIN
#           by 06_fairvalue, TRAIN noise — fv_params)
#    buy/sell tok and Σp1·tok per second (taker bought /
#           sold Up)
#
#  Three measurements:
#
#    1. event study — jumps |FV[j] - FV[j-3]| ≥ 0.10 with a
#       fresh market price before the jump; the share of the
#       jump absorbed by the market after L seconds,
#       Σ sign·(m[j+L] - m[j-3]) / Σ |ΔFV|  (L = -10…30)
#    2. mispricing decay — slope of x[j+k] on x[j], x = FV -
#       m, for fresh prices (k = 1…60 s)
#    3. stale fills — maker fills taken IN the jump direction
#       1…30 s after an event: taker edge vs FV, realized
#       PnL at resolution, volume, net of taker fees
#
#  Block timestamps are settlement times: an on-chain fill
#  at S+j was matched off-chain at or before S+j, so every
#  lag here is an UPPER bound on the reaction time.
#
#  Outputs: results/q2_event_response.csv, q2_decay.csv,
#  q2_stale_fills.csv, q2_events_by_asset.csv, and the
#  event list cache/q2_events.parquet (mk, epoch = the
#  jump second, sign) for 09_wallets.py
############################################################


import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (CACHE, RESULTS, SEC, TEST_END, TRAIN_END, DenseSeries,  # noqa: E402
                           cluster_bootstrap, fv_grid, fv_params, load_markets,
                           load_sec_chunk, second_grid, study_connect)

JUMP = 0.10
JUMP_SPAN = 3
LAGS = list(range(-10, 31))
DECAY_K = [1, 2, 3, 5, 10, 20, 30, 60]
FRESH_S = 10
STALE_BUCKETS = [(1, 2), (3, 4), (5, 6), (7, 10), (11, 20), (21, 30)]
FEES = [0.0, 0.01, 0.02, 0.03]
ASSETS_1S = ["BTC", "ETH", "SOL", "XRP", "DOGE", "BNB"]








############################################################
# events
############################################################
#
# Jump events: |FV[j] - FV[j-3]| ≥ JUMP inside [10, H-31]
# with a fresh (≤ FRESH_S old) market price at j-3, at most
# one per window per 30 seconds (so the 1…30 s stale-fill
# windows of two events never overlap). Returns (i, j, sign).
#
# Used by:
#   - process_chunk (below)
############################################################

def events(fv, g, H):
    d = np.full(fv.shape, np.nan)
    d[:, JUMP_SPAN:] = fv[:, JUMP_SPAN:] - fv[:, :-JUMP_SPAN]
    cand = (np.abs(d) >= JUMP)
    cand[:, :10] = False
    cand[:, H - 31:] = False
    fresh = np.zeros_like(cand)
    fresh[:, JUMP_SPAN:] = g["age"][:, :-JUMP_SPAN] <= FRESH_S
    ii, jj = np.nonzero(cand & fresh)
    keep, last_i, last_j = [], -1, -100
    for n, (a, b) in enumerate(zip(ii, jj)):
        if a != last_i or b - last_j >= 30:
            keep.append(n)
            last_i, last_j = a, b
    ii, jj = ii[keep], jj[keep]
    return ii, jj, np.sign(d[ii, jj])








############################################################
# process_chunk
############################################################
#
# All three measurements for one (asset, horizon, month)
# chunk of windows. Returns per-event response rows, decay
# sums and stale-fill rows, all tagged with day and period.
#
# Used by:
#   - main (below)
############################################################

def process_chunk(con, month, m, s1, s60, k, noise, sigma):
    H = int(m.horizon_s.iloc[0])
    mks, starts = m.mk.values, m.start_epoch.values.astype(np.int64)
    g = second_grid(load_sec_chunk(con, month, m), mks, starts, H)
    fv = fv_grid(s1, s60, starts, H, k, noise, sigma)
    y = m.win1.values
    day = starts // 86400
    period = np.where(starts < TRAIN_END, "train", "test")


    # STEP 1: event study — response of m to FV jumps
    # ===============================================
    ii, jj, sg = events(fv, g, H)
    mm = g["m"][:, 1:]
    jump = np.abs(fv[ii, jj] - fv[ii, jj - JUMP_SPAN])
    m_pre = mm[ii, jj - JUMP_SPAN]
    ev = {"mk": mks[ii], "epoch": starts[ii] + jj, "sign": sg, "day": day[ii], "period": period[ii],
          "jump": jump, "fv_pre": fv[ii, jj - JUMP_SPAN], "gap0": sg * (fv[ii, jj] - mm[ii, jj])}
    for L in LAGS:
        c = np.clip(jj + L, 0, H - 1)
        ev[f"a{L}"] = sg * (mm[ii, c] - m_pre)
        ev[f"g{L}"] = sg * (fv[ii, c] - mm[ii, c])
    ev = pd.DataFrame(ev)


    # STEP 2: decay of the mispricing x = FV - m (fresh m)
    # ====================================================
    x = np.where(g["age"] <= FRESH_S, fv - mm, np.nan)
    dec = []
    for kk in DECAY_K:
        a, b = x[:, :-kk].ravel(), x[:, kk:].ravel()
        ok = ~np.isnan(a) & ~np.isnan(b)
        for per in ("train", "test"):
            sel = ok & (np.repeat(period, H - kk) == per)
            if sel.sum() > 100:
                a0, b0 = a[sel], b[sel]
                dec.append((per, kk, sel.sum(), (a0 * b0).sum(), (a0 * a0).sum(), a0.sum(), b0.sum()))


    # STEP 3: fills taken in the jump direction after events
    # ======================================================
    stale = []
    for lo, hi in STALE_BUCKETS:
        for L in range(lo, hi + 1):
            c = jj + L
            ok = c < H
            i2, c2, s2 = ii[ok], c[ok], sg[ok]
            tok = np.where(s2 > 0, g["buy_tok"][i2, c2], g["sell_tok"][i2, c2])
            pv = np.where(s2 > 0, g["buy_pv"][i2, c2], g["sell_pv"][i2, c2])
            has = tok > 0
            if not has.any():
                continue
            vw = pv[has] / tok[has]
            # per token: edge vs FV, realized PnL; cost = price paid
            edge = s2[has] * (fv[i2[has], c2[has]] - vw)
            pnl = s2[has] * (y[i2[has]] - vw)
            cost = np.where(s2[has] > 0, vw, 1 - vw)
            stale.append(pd.DataFrame({"bucket": f"{lo}-{hi}s", "day": day[i2[has]], "period": period[i2[has]],
                                       "tok": tok[has], "cost": cost * tok[has], "edge": edge * tok[has],
                                       "pnl": pnl * tok[has], "price": vw}))
    stale = pd.concat(stale, ignore_index=True) if stale else pd.DataFrame()
    return ev, dec, stale, H








############################################################
# main
############################################################
#
# Runs every (asset, horizon, month) chunk, then aggregates
# the event response curves, decay slopes and stale-fill
# economics with day-clustered bootstrap CIs.
#
# Used by:
#   - run_all.sh (step 7)
############################################################

def main():
    con = study_connect()
    mk = load_markets()
    mk = mk[mk.resolved & (mk.start_epoch < TEST_END) & mk.horizon.isin(["5m", "15m"])
            & mk.family.isin(["updown", "updown_old"]) & mk.asset.isin(ASSETS_1S)]
    sigma, kmap, noise = fv_params()
    print(f"FV: sigma={sigma}, k={kmap}")
    evs, decs, stales = [], [], []


    # STEP 1: every chunk, one asset's Binance data at a time
    # =======================================================
    for asset in ASSETS_1S:
        s1, s60 = DenseSeries(asset, "1s"), DenseSeries(asset, "1m")
        for (hor, month), m in mk[mk.asset == asset].groupby(["horizon", "month"]):
            if not os.path.exists(f"{SEC}/{month}.parquet"):
                continue
            nz = noise.get((hor, asset), 1.0) / 1e4
            t = time.time()
            ev, dec, stale, H = process_chunk(con, month, m.sort_values("mk"), s1, s60, kmap[hor], nz, sigma[hor])
            for frame in (ev, stale):
                if len(frame):
                    frame["asset"], frame["horizon"], frame["month"] = asset, hor, month
            evs.append(ev)
            stales.append(stale)
            decs += [(asset, hor, month) + d for d in dec]
            print(f"{asset} {hor} {month}: {len(m):,} windows, {len(ev):,} events ({time.time() - t:.0f}s)",
                  flush=True)
        del s1, s60
    ev = pd.concat(evs, ignore_index=True)
    ev[["mk", "epoch", "sign", "jump", "period", "asset", "horizon"]].to_parquet(f"{CACHE}/q2_events.parquet", index=False)
    stale = pd.concat([s for s in stales if len(s)], ignore_index=True)


    # STEP 2: absorbed share and remaining gap per lag
    # ================================================
    resp = []
    for (hor, per), g in ev.groupby(["horizon", "period"]):
        for L in LAGS:
            a, lo, hi = cluster_bootstrap(g[f"a{L}"].values / g.jump.mean(), g.day.values)
            gm, glo, ghi = cluster_bootstrap(g[f"g{L}"].values, g.day.values)
            resp.append((hor, per, L, len(g), g.jump.mean(), a, lo, hi, gm, glo, ghi))
    resp = pd.DataFrame(resp, columns=["horizon", "period", "lag_s", "n_events", "mean_jump", "absorbed",
                                       "abs_lo", "abs_hi", "gap", "gap_lo", "gap_hi"])
    resp.to_csv(f"{RESULTS}/q2_event_response.csv", index=False)
    print(resp[resp.lag_s.isin([-5, 0, 1, 2, 3, 4, 6, 10, 20, 30])].to_string())
    by_asset = ev.groupby(["horizon", "period", "asset"]).agg(
        n_events=("jump", "size"), mean_jump=("jump", "mean"),
        absorbed_2s=("a2", "mean"), absorbed_6s=("a6", "mean"), absorbed_20s=("a20", "mean")).reset_index()
    for c in ("absorbed_2s", "absorbed_6s", "absorbed_20s"):
        by_asset[c] = by_asset[c] / by_asset.mean_jump
    by_asset.to_csv(f"{RESULTS}/q2_events_by_asset.csv", index=False)
    print(by_asset.to_string())


    # STEP 3: pooled decay slope φ(k) and implied half-life
    # =====================================================
    d = pd.DataFrame(decs, columns=["asset", "horizon", "month", "period", "k", "n", "sab", "saa", "sa", "sb"])
    dd = d.groupby(["horizon", "period", "k"])[["n", "sab", "saa", "sa", "sb"]].sum().reset_index()
    ma, mb = dd.sa / dd.n, dd.sb / dd.n
    dd["phi"] = (dd.sab / dd.n - ma * mb) / (dd.saa / dd.n - ma * ma)
    dd["half_life_s"] = np.where(dd.phi > 0, dd.k * np.log(0.5) / np.log(dd.phi.clip(1e-9, 0.999999)), np.nan)
    dd[["horizon", "period", "k", "n", "phi", "half_life_s"]].to_csv(f"{RESULTS}/q2_decay.csv", index=False)
    print(dd[["horizon", "period", "k", "n", "phi", "half_life_s"]].to_string())


    # STEP 4: stale fills — edge, realized PnL per $, volume
    # and PnL net of taker fees (flat % of notional)
    # ======================================================
    rows = []
    ndays = stale.groupby("period").day.nunique()
    for (hor, per, b), g in stale.groupby(["horizon", "period", "bucket"]):
        e, elo, ehi = cluster_bootstrap(g.edge.values / g.cost.values, g.day.values, weights=g.cost.values)
        r, rlo, rhi = cluster_bootstrap(g.pnl.values / g.cost.values, g.day.values, weights=g.cost.values)
        row = [hor, per, b, len(g), g.cost.sum(), g.cost.sum() / ndays[per], g.price.median(), e, elo, ehi, r, rlo, rhi]
        rows.append(row + [r - fee for fee in FEES])
    cols = ["horizon", "period", "bucket", "n_fills", "usd_taker_cost", "usd_per_day", "median_price",
            "edge_per_usd", "edge_lo", "edge_hi", "pnl_per_usd", "pnl_lo", "pnl_hi"] + [f"net_fee{int(f * 100)}" for f in FEES]
    st = pd.DataFrame(rows, columns=cols)
    st.to_csv(f"{RESULTS}/q2_stale_fills.csv", index=False)
    print(st.to_string())








if __name__ == "__main__":
    main()
