############################################################
#  [*] 03_wallet_features — the wallet feature table
#
#  One row per wallet (all ~2.65M) with activity, size,
#  maker/taker mix, two-sidedness, hold-vs-exit, category
#  mix, time-of-day / weekday profile, burstiness, resolved
#  PnL / ROI / win rate, open (mark-to-market) PnL,
#  diversification and neg-risk set trading. Reads the wm
#  files and the activity profile of 02_wallet_tables.py and
#  writes cache/wallet_features.parquet (04_segments.py adds
#  the archetype and writes the CSV extracts). It is the
#  last reader of the wm files and the per-bucket parts and
#  deletes them (later steps use the shared wallet_market
#  cache for (wallet, market) PnL).
#
#  PnL on a resolved market is exact (brief rule 3):
#  cash + win1 * tok1; maker PnL uses the maker-fill legs.
#  Open markets are marked at their last maker fill price
#  (markets.last_p1 from 01_build_tape.py).
#
#    python3 /research/traders/03_wallet_features.py
############################################################


import os
import shutil
import time

import numpy as np
import pandas as pd

from traders_common import (
    study_connect, log, wm_path, WALLETS_PATH, MARKETS_PATH, ACTIVITY_PATH, CACHE, WM_DIR,
    WALLET_MONTH_PATH, FEATURES_PATH, N_BUCKETS, CATEGORIES, UPDOWN,
)

# a (wallet, neg-risk event) is a SET trade when the wallet
# entered at least this many of the event's markets within
# SET_WINDOW_S seconds of each other
SET_MIN_MARKETS = 3
SET_WINDOW_S = 3600

# a resolved market is HELD when the final net position is
# at least this share of the larger gross direction
HOLD_MIN_RATIO = 0.5

# a won position bought at a held-side VWAP under this is a
# "longshot win" (ex post; feeds the insider-like archetype)
LONGSHOT_Q = 0.2

# per-bucket feature parts before the merge into one file
PARTS = f"{CACHE}/parts"

# burstiness needs this many gaps to mean anything
MIN_GAPS = 10








############################################################
# load_markets
############################################################
#
# The market dictionary as a temp table `mk` with the mark
# price and the number of markets of each event attached.
#
# Used by:
#   - main (below)
############################################################

def load_markets(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE mk AS
        SELECT m.mid, m.eid, m.category, m.neg_risk, m.resolved, m.win1, m.last_fill,
               m.last_p1, count(*) OVER (PARTITION BY m.eid) AS n_event_markets
        FROM read_parquet('{MARKETS_PATH}') m
    """)








############################################################
# bucket_features
############################################################
#
# Aggregates one wm file to one row per wallet. x = the
# (wallet, market) rows with market facts and PnL, plus the
# held side's VWAP entry price (q_held) and cost
# (stake_held); ev = the same rolled up to (wallet, event)
# for the set-trading and event-concentration features. The
# first_mkt_* columns describe the wallet's first market
# (arg_min_null: NULL pnl when it never resolved).
#
# Used by:
#   - main (below)
############################################################

def bucket_features(con, bucket):
    cats = ",\n".join(f"coalesce(sum(usd_vol) FILTER (WHERE category = '{c}'), 0) AS usd_{c}" for c in CATEGORIES)
    return con.execute(f"""
        WITH x AS (
            SELECT w.*, m.category, m.eid, m.neg_risk, m.resolved, m.win1, m.last_fill, m.n_event_markets,
                   CASE WHEN m.resolved THEN w.cash + m.win1 * w.tok1 END AS pnl,
                   CASE WHEN m.resolved THEN w.cash_mk + m.win1 * w.tok1_mk END AS pnl_mk,
                   CASE WHEN NOT m.resolved THEN w.cash + coalesce(m.last_p1, 0.5) * w.tok1 END AS upnl,
                   greatest(w.tok_long, w.tok_short) AS tok_max,
                   CASE WHEN w.tok1 >= 0 THEN w.ptok_long / nullif(w.tok_long, 0)
                        ELSE 1 - w.ptok_short / nullif(w.tok_short, 0) END AS q_held,
                   CASE WHEN w.tok1 >= 0 THEN w.ptok_long ELSE w.tok_short - w.ptok_short END AS stake_held
            FROM read_parquet('{wm_path(bucket)}') w
            JOIN mk m USING (mid)
        ),
        ev AS (
            SELECT wid, eid,
                   count(*) AS n_mk,
                   max(first_epoch) - min(first_epoch) AS entry_spread,
                   sum(usd_vol) AS usd_vol,
                   any_value(n_event_markets) AS n_event_markets,
                   bool_or(neg_risk) AS neg_risk
            FROM x
            GROUP BY wid, eid
        ),
        evw AS (
            SELECT wid,
                   count(*)::INTEGER AS n_events,
                   sum(usd_vol * usd_vol) AS ev_sq,
                   count(*) FILTER (WHERE neg_risk AND n_mk >= {SET_MIN_MARKETS}
                                    AND entry_spread <= {SET_WINDOW_S})::INTEGER AS n_set_events,
                   count(*) FILTER (WHERE neg_risk AND n_mk >= greatest({SET_MIN_MARKETS}, 0.8 * n_event_markets)
                                    AND entry_spread <= {SET_WINDOW_S})::INTEGER AS n_fullset_events,
                   coalesce(sum(usd_vol) FILTER (WHERE neg_risk AND n_mk >= {SET_MIN_MARKETS}
                                                 AND entry_spread <= {SET_WINDOW_S}), 0) AS usd_set
            FROM ev
            GROUP BY wid
        ),
        wx AS (
            SELECT wid,
                   count(*)::INTEGER AS n_markets_wm,
                   sum(usd_vol) AS usd_vol_wm,
                   sum(usd_maker) AS usd_maker,
                   {cats},
                   coalesce(sum(usd_vol) FILTER (WHERE neg_risk), 0) AS usd_negrisk,
                   coalesce(sum(usd_maker) FILTER (WHERE category = '{UPDOWN}'), 0) AS usd_maker_updown,
                   avg((tok_long > 0 AND tok_short > 0)::INTEGER) AS two_sided_share,
                   sum(least(tok_long, tok_short)) / nullif(sum(tok_max), 0) AS round_trip_ratio,
                   avg((usd_buy1 > 0 AND usd_buy2 > 0)::INTEGER) AS both_outcomes_share,
                   sum(usd_vol * usd_vol) AS mk_sq,
                   count(*) FILTER (WHERE resolved)::INTEGER AS n_resolved,
                   avg((abs(tok1) >= {HOLD_MIN_RATIO} * tok_max)::INTEGER) FILTER (WHERE resolved AND tok_max > 0) AS hold_share,
                   sum(abs(tok1)) FILTER (WHERE resolved) / nullif(sum(tok_max) FILTER (WHERE resolved), 0) AS hold_ratio,
                   coalesce(sum(pnl), 0) AS pnl,
                   coalesce(sum(pnl_mk), 0) AS pnl_maker,
                   coalesce(sum(pnl) FILTER (WHERE category = '{UPDOWN}'), 0) AS pnl_updown,
                   coalesce(sum(pnl) FILTER (WHERE category <> '{UPDOWN}'), 0) AS pnl_other,
                   coalesce(sum(usd_buy1 + usd_buy2) FILTER (WHERE resolved), 0) AS cost_resolved,
                   coalesce(sum(usd_vol) FILTER (WHERE resolved), 0) AS usd_resolved,
                   count(*) FILTER (WHERE resolved AND pnl > 0.005)::INTEGER AS n_win,
                   count(*) FILTER (WHERE resolved AND pnl < -0.005)::INTEGER AS n_loss,
                   count(*) FILTER (WHERE NOT resolved)::INTEGER AS n_open,
                   coalesce(sum(upnl), 0) AS upnl,
                   max(pnl) AS best_market_pnl,
                   min(pnl) AS worst_market_pnl,
                   median((last_fill - first_epoch) / 3600.0) FILTER (WHERE resolved) AS med_entry_lead_h,
                   coalesce(max(pnl) FILTER (WHERE pnl > 0 AND q_held < {LONGSHOT_Q} AND category <> '{UPDOWN}'), 0) AS max_longshot_win,
                   count(*) FILTER (WHERE pnl > 0 AND q_held < {LONGSHOT_Q} AND category <> '{UPDOWN}')::INTEGER AS n_longshot_wins,
                   arg_min_null(pnl, first_epoch) AS first_mkt_pnl,
                   arg_min_null(q_held, first_epoch) AS first_mkt_q,
                   arg_min_null(stake_held, first_epoch) AS first_mkt_stake,
                   arg_min_null(category, first_epoch) AS first_mkt_category
            FROM x
            GROUP BY wid
        )
        SELECT wx.*, evw.* EXCLUDE (wid)
        FROM wx JOIN evw USING (wid)
    """).df()








############################################################
# entropy
############################################################
#
# Row-wise Shannon entropy of a count/volume matrix,
# normalized to [0, 1] by log(#columns); rows summing to
# zero get NaN.
#
# Used by:
#   - derive (below)
############################################################

def entropy(mat):
    mat = np.asarray(mat, float)
    tot = mat.sum(axis=1, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = mat / tot
        h = -(np.where(p > 0, p * np.log(p), 0.0)).sum(axis=1) / np.log(mat.shape[1])
    h[tot[:, 0] <= 0] = np.nan
    return h








############################################################
# derive
############################################################
#
# Ratios, shares, entropies and profile statistics on top of
# the raw aggregates (all NaN-safe; a ratio with a zero
# denominator is NaN, never 0).
#
# Used by:
#   - main (below)
############################################################

def derive(f):
    safe = lambda a, b: np.where(b > 0, a / np.where(b > 0, b, 1), np.nan)  # noqa: E731


    # STEP 1: activity, size, maker/taker mix
    # =======================================
    f["span_days"] = (f.last_epoch - f.first_epoch) / 86400.0
    f["trades_per_active_day"] = f.n_trades / f.active_days
    f["maker_share"] = safe(f.usd_maker, f.usd_vol)
    f["maker_trade_share"] = safe(f.n_maker_trades, f.n_trades)
    f["maker_share_updown"] = safe(f.usd_maker_updown, f.usd_crypto_updown)


    # STEP 2: category mix and diversification
    # ========================================
    cat_cols = [f"usd_{c}" for c in CATEGORIES]
    for c in CATEGORIES:
        f[f"share_{c}"] = safe(f[f"usd_{c}"], f.usd_vol)
    f["cat_entropy"] = entropy(f[cat_cols].to_numpy())
    f["top_category"] = np.array(CATEGORIES)[f[cat_cols].to_numpy().argmax(axis=1)]
    f["top_category_share"] = f[cat_cols].max(axis=1) / f.usd_vol
    f["negrisk_share"] = safe(f.usd_negrisk, f.usd_vol)
    f["set_share"] = safe(f.usd_set, f.usd_vol)
    f["hhi_markets"] = safe(f.mk_sq, f.usd_vol ** 2)
    f["hhi_events"] = safe(f.ev_sq, f.usd_vol ** 2)
    f["eff_markets"] = 1.0 / f.hhi_markets


    # STEP 3: time-of-day / weekday profile and burstiness
    # ====================================================
    hours = f[[f"h{h:02d}" for h in range(24)]].to_numpy()
    f["hour_entropy"] = entropy(hours)
    f["peak_hour_utc"] = hours.argmax(axis=1)
    f["peak_hour_share"] = hours.max(axis=1) / f.n_trades
    f["weekend_share"] = (f.d5 + f.d6) / f.n_trades
    f["burstiness"] = np.where(f.n_gaps >= MIN_GAPS,
                               (f.gap_std - f.gap_mean) / (f.gap_std + f.gap_mean), np.nan)


    # STEP 4: results — PnL, ROI, win rate
    # ====================================
    f["roi"] = safe(f.pnl, f.cost_resolved)
    f["pnl_per_vol"] = safe(f.pnl, f.usd_resolved)
    f["pnl_taker"] = f.pnl - f.pnl_maker
    f["win_rate"] = safe(f.n_win, f.n_win + f.n_loss)
    f["pnl_total_mtm"] = f.pnl + f.upnl


    # STEP 5: entry-price profile (share of acquired exposure
    # cost by outcome price)
    # =======================================================
    cost_cols = ["cost_lt10", "cost_10_30", "cost_30_70", "cost_70_90", "cost_ge90"]
    tot = f[cost_cols].sum(axis=1)
    for c in cost_cols:
        f[c.replace("cost_", "px_")] = safe(f[c], tot)
    f["first_month"] = pd.to_datetime(f.first_epoch, unit="s").dt.strftime("%Y-%m")
    return f








############################################################
# main
############################################################
#
# Market temp table, per-bucket aggregation, merge with the
# activity profile and the month table, derivation, write.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    os.makedirs(PARTS, exist_ok=True)


    # STEP 1: the market temp table and the per-wallet side
    # tables (activity, active months, addresses)
    # =====================================================
    t = time.time()
    load_markets(con)
    act = pd.read_parquet(ACTIVITY_PATH)
    months = pd.read_parquet(WALLET_MONTH_PATH, columns=["wid", "month"])
    active_months = months.groupby("wid").size().rename("active_months").reset_index()
    del months
    wallets = pd.read_parquet(WALLETS_PATH, columns=["wid", "address"])
    log(f"inputs loaded in {time.time() - t:.0f}s")


    # STEP 2: per bucket — wm aggregates, merge, derive, write
    # a part (one bucket at a time keeps pandas memory small)
    # ========================================================
    t = time.time()
    bad = 0
    for b in range(N_BUCKETS):
        wf = bucket_features(con, b)
        f = (act[act.wid % N_BUCKETS == b].merge(wf, on="wid", how="left")
             .merge(active_months, on="wid", how="left").merge(wallets, on="wid"))
        bad += int(((f.n_markets != f.n_markets_wm) | ((f.usd_vol - f.usd_vol_wm).abs() > 0.01 + 1e-9 * f.usd_vol)).sum())
        derive(f.drop(columns=["n_markets_wm", "usd_vol_wm"])).to_parquet(f"{PARTS}/feat_{b:02d}.parquet", index=False)
    log(f"feature parts in {time.time() - t:.0f}s; activity vs wm mismatches: {bad}")


    # STEP 3: one feature file
    # ========================
    con.execute(f"COPY (SELECT * FROM read_parquet('{PARTS}/feat_*.parquet', union_by_name = true) ORDER BY wid) "
                f"TO '{FEATURES_PATH}' (FORMAT parquet, COMPRESSION zstd)")
    n, pnl, vol = con.execute(f"SELECT count(*), sum(pnl), sum(usd_resolved) FROM read_parquet('{FEATURES_PATH}')").fetchone()
    cols = len(con.execute(f"SELECT * FROM read_parquet('{FEATURES_PATH}') LIMIT 0").description)
    log(f"features: {n:,} wallets x {cols} columns -> {FEATURES_PATH}")
    log(f"total resolved pnl (should be ~0, zero-sum): {pnl:,.0f} on volume {vol:,.0f}")


    # STEP 4: drop the scratch tables — 03 is the last reader
    # of the wm files and of the per-bucket parts
    # =======================================================
    shutil.rmtree(WM_DIR, ignore_errors=True)
    shutil.rmtree(PARTS, ignore_errors=True)








if __name__ == "__main__":
    main()
