############################################################
#  [*] 02_wallet_tables — per (wallet, market) table, the
#  per-wallet activity profile and the entry episodes
#
#  The only reader of the scratch int tape of
#  01_build_tape.py: loops over its 32 wallet buckets (each
#  ~37M fills, ~83k wallets), loads a bucket once and
#  reduces it to
#
#    cache/wm/wm_kk.parquet — one row per (wid, mid): the
#        wallet_market columns plus what that cache lacks —
#        buys/sells per outcome token, gross tokens per
#        direction (hold-vs-exit), maker-only PnL legs, the
#        market's entry rank (prior)
#    cache/parts/act_kk     — one row per wallet: active
#        days, trade-size quantiles, UTC hour-of-day and
#        weekday histograms, entry-price profile,
#        inter-trade gap statistics
#    cache/parts/month_kk   — one row per (wid, month)
#    cache/parts/first30_kk — the wallet's first 30 days
#    cache/insider/episodes_kk — entry episodes (08)
#
#  then DELETES the tape bucket, so the scratch tape never
#  outlives its use. The parts are merged into
#  cache/wallet_activity / wallet_month / wallet_first30
#  .parquet. Resumable: finished outputs are skipped and the
#  buckets that only lack the cheap outputs run first. A
#  last check re-derives bucket 0 from the shared
#  wallet_market cache and compares PnL legs and volume
#  wallet by wallet.
#
#    python3 /research/traders/02_wallet_tables.py
############################################################


import glob
import os
import shutil
import time

import pandas as pd

from traders_common import (
    study_connect, log, tape_path, wm_path, WALLETS_PATH, MARKETS_PATH, WM_DIR, CACHE, TAPE_DIR,
    ACTIVITY_PATH, WALLET_MONTH_PATH, FIRST30_PATH, EPISODES_DIR, N_BUCKETS, UPDOWN,
    EPISODE_S, EP_MAX_Q, EP_MIN_STAKE, SIGNALS, FIRST_S,
)

PARTS = f"{CACHE}/parts"

# a gap counts as "rapid fire" at or under this many seconds
RAPID_GAP_S = 2

# Buckets of q = the price paid for the exposure a fill
# acquires (p1 when it goes long token1, 1 - p1 when it goes
# long token2 — a token1 sell is a token2 buy at 1 - p1).
# cost_* = sum(tok * q) per bucket: longshot bettors live in
# the first, favorite grinders in the last
PRICE_BUCKETS = [("cost_lt10", 0.0, 0.1), ("cost_10_30", 0.1, 0.3), ("cost_30_70", 0.3, 0.7),
                 ("cost_70_90", 0.7, 0.9), ("cost_ge90", 0.9, 1.01)]








############################################################
# write_wm
############################################################
#
# The per-(wallet, market) aggregate of one loaded bucket
# (temp table b). PnL legs follow trades_v exactly (cash,
# tok1 macros); *_mk are the maker-fill share of them so
# maker PnL = cash_mk + win1 * tok1_mk. tok_long/tok_short
# are GROSS token1-equivalent tokens per direction and
# ptok_* the price-weighted sums behind the VWAPs. prior =
# how many markets the wallet had entered before this one
# (rank of first_epoch; ties share a rank).
#
# Used by:
#   - process_bucket (below)
############################################################

def write_wm(con, bucket):
    con.execute(f"""
        COPY (
            SELECT *, (rank() OVER (PARTITION BY wid ORDER BY first_epoch) - 1)::INTEGER AS prior
            FROM (
            SELECT wid, mid,
                   count(*)::INTEGER AS n_trades,
                   count(*) FILTER (WHERE is_maker(flags))::INTEGER AS n_maker,
                   sum(usd) AS usd_vol,
                   coalesce(sum(usd) FILTER (WHERE is_maker(flags)), 0) AS usd_maker,
                   coalesce(sum(usd) FILTER (WHERE is_buy(flags) AND is_tok1(flags)), 0) AS usd_buy1,
                   coalesce(sum(usd) FILTER (WHERE is_buy(flags) AND NOT is_tok1(flags)), 0) AS usd_buy2,
                   coalesce(sum(usd) FILTER (WHERE NOT is_buy(flags) AND is_tok1(flags)), 0) AS usd_sell1,
                   coalesce(sum(usd) FILTER (WHERE NOT is_buy(flags) AND NOT is_tok1(flags)), 0) AS usd_sell2,
                   sum(cash(flags, usd, tok)) AS cash,
                   sum(tok1(flags, tok)) AS tok1,
                   coalesce(sum(cash(flags, usd, tok)) FILTER (WHERE is_maker(flags)), 0) AS cash_mk,
                   coalesce(sum(tok1(flags, tok)) FILTER (WHERE is_maker(flags)), 0) AS tok1_mk,
                   coalesce(sum(tok) FILTER (WHERE long1(flags) = 1), 0) AS tok_long,
                   coalesce(sum(tok) FILTER (WHERE long1(flags) = -1), 0) AS tok_short,
                   coalesce(sum(p1 * tok) FILTER (WHERE long1(flags) = 1), 0) AS ptok_long,
                   coalesce(sum(p1 * tok) FILTER (WHERE long1(flags) = -1), 0) AS ptok_short,
                   min(epoch) AS first_epoch,
                   max(epoch) AS last_epoch
            FROM b
            GROUP BY wid, mid
            )
        ) TO '{wm_path(bucket)}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# activity_frame
############################################################
#
# One row per wallet of the loaded bucket: counts, span,
# active days, fill-size quantiles, the 24 UTC-hour and 7
# weekday (0 = Monday) fill histograms, the acquired-
# exposure cost per price bucket (PRICE_BUCKETS), and
# statistics of the gaps between consecutive DISTINCT trade
# seconds (the raw material of the burstiness coefficient;
# fills of one second collapse into one event). The three
# histograms come from ONE grouping-sets pass, pivoted
# here; n_markets comes from the bucket's wm file.
#
# Used by:
#   - process_bucket (below)
############################################################

def activity_frame(con, bucket):
    act = con.execute("""
        SELECT * EXCLUDE (q), q[1] AS med_trade_usd, q[2] AS p90_trade_usd
        FROM (
            SELECT wid,
                   count(*)::INTEGER AS n_trades,
                   count(*) FILTER (WHERE is_maker(flags))::INTEGER AS n_maker_trades,
                   sum(usd) AS usd_vol,
                   min(epoch) AS first_epoch,
                   max(epoch) AS last_epoch,
                   count(DISTINCT epoch // 86400)::INTEGER AS active_days,
                   avg(usd) AS mean_trade_usd,
                   quantile_cont(usd, [0.5, 0.9]) AS q,
                   max(usd) AS max_trade_usd
            FROM b
            GROUP BY wid
        )
    """).df()
    qb = " ".join(f"WHEN q < {hi} THEN {i}" for i, (_, _, hi) in enumerate(PRICE_BUCKETS))
    hist = con.execute(f"""
        SELECT wid, GROUPING(hr) AS g_hr, GROUPING(dw) AS g_dw, hr, dw, qb,
               count(*)::INTEGER AS n, sum(tok * q) AS cost
        FROM (
            SELECT wid, ((epoch % 86400) // 3600)::INTEGER AS hr, (((epoch // 86400) + 3) % 7)::INTEGER AS dw,
                   CASE {qb} END AS qb, tok, q
            FROM (SELECT wid, epoch, tok, CASE WHEN long1(flags) = 1 THEN p1 ELSE 1 - p1 END AS q FROM b)
        )
        GROUP BY GROUPING SETS ((wid, hr), (wid, dw), (wid, qb))
    """).df()
    hours = hist[hist.g_hr == 0].pivot(index="wid", columns="hr", values="n").reindex(columns=range(24)).fillna(0).astype("int32")
    hours.columns = [f"h{h:02d}" for h in range(24)]
    days = hist[hist.g_dw == 0].pivot(index="wid", columns="dw", values="n").reindex(columns=range(7)).fillna(0).astype("int32")
    days.columns = [f"d{d}" for d in range(7)]
    costs = hist[(hist.g_hr == 1) & (hist.g_dw == 1)].pivot(index="wid", columns="qb", values="cost")
    costs = costs.reindex(columns=range(len(PRICE_BUCKETS))).fillna(0.0)
    costs.columns = [name for name, _, _ in PRICE_BUCKETS]
    gaps = con.execute(f"""
        WITH s AS (SELECT DISTINCT wid, epoch FROM b),
             g AS (SELECT wid, epoch - lag(epoch) OVER (PARTITION BY wid ORDER BY epoch) AS gap FROM s)
        SELECT wid,
               count(gap)::INTEGER AS n_gaps,
               avg(gap) AS gap_mean,
               stddev_pop(gap) AS gap_std,
               median(gap) AS gap_med,
               avg((gap <= {RAPID_GAP_S})::INTEGER) AS rapid_gap_share
        FROM g
        GROUP BY wid
    """).df()
    markets = con.execute(f"SELECT wid, count(*)::INTEGER AS n_markets FROM read_parquet('{wm_path(bucket)}') GROUP BY wid").df()
    out = act.merge(markets, on="wid", how="left")
    out = out.merge(hours, left_on="wid", right_index=True, how="left")
    out = out.merge(days, left_on="wid", right_index=True, how="left")
    out = out.merge(costs, left_on="wid", right_index=True, how="left")
    return out.merge(gaps, on="wid", how="left")








############################################################
# month_frame
############################################################
#
# One row per (wallet, UTC month) of the loaded bucket —
# the raw material of the cohort / churn / concentration
# analysis (08_lifecycle.py). The crypto_updown part of
# the activity is split out (temp table upd = the updown
# market ids) so the two worlds are never pooled.
#
# Used by:
#   - process_bucket (below)
############################################################

def month_frame(con):
    return con.execute("""
        SELECT wid, strftime(month_d, '%Y-%m') AS month, * EXCLUDE (wid, month_d)
        FROM (
            SELECT wid,
                   date_trunc('month', DATE '1970-01-01' + (epoch // 86400)::INTEGER) AS month_d,
                   count(*)::INTEGER AS n_trades,
                   sum(usd) AS usd_vol,
                   coalesce(sum(usd) FILTER (WHERE is_maker(flags)), 0) AS usd_maker,
                   count(*) FILTER (WHERE u.mid IS NOT NULL)::INTEGER AS n_trades_updown,
                   coalesce(sum(usd) FILTER (WHERE u.mid IS NOT NULL), 0) AS usd_updown
            FROM b
            LEFT JOIN upd u ON u.mid = b.mid
            GROUP BY ALL
        )
    """).df()








############################################################
# write_episodes
############################################################
#
# The entry episodes of the loaded bucket (analysed by
# 07_insiders.py): all BUY fills of one wallet in one token
# of one market within EPISODE_S of its first buy of that
# token — a sell is an exit, not a bet on the other token.
# q = price of the bought token (p1 for token1, 1 - p1 for
# token2); the running stake / tokens time each SIGNALS
# threshold (t_sig<X>k) and the VWAP paid up to it. Freshness
# comes along: prior = the market's entry rank (wm file),
# age = seconds since the wallet's first fill anywhere.
#
# Used by:
#   - process_bucket (below)
############################################################

def write_episodes(con, bucket, out):
    sig = ",\n".join(
        f"""min(epoch) FILTER (WHERE cum_stake >= {x}) AS t_sig{x // 1000}k,
            arg_min(cum_stake / nullif(cum_tok, 0), epoch) FILTER (WHERE cum_stake >= {x}) AS q_sig{x // 1000}k"""
        for x in SIGNALS)
    con.execute(f"""
        COPY (
            WITH f AS (
                SELECT wid, mid, CASE WHEN is_tok1(flags) THEN 1 ELSE -1 END AS d, epoch, tok,
                       CASE WHEN is_tok1(flags) THEN p1 ELSE 1 - p1 END AS q
                FROM b
                WHERE is_buy(flags)
            ),
            s AS (
                SELECT *, min(epoch) OVER (PARTITION BY wid, mid, d) AS t0
                FROM f
            ),
            e AS (
                SELECT *, sum(tok * q) OVER w AS cum_stake, sum(tok) OVER w AS cum_tok
                FROM s
                WHERE epoch < t0 + {EPISODE_S}
                WINDOW w AS (PARTITION BY wid, mid, d ORDER BY epoch ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
            ),
            ep AS (
                SELECT wid, mid, d, any_value(t0) AS t0, max(epoch) AS t_last, count(*)::INTEGER AS n_fills,
                       sum(tok) AS tokens, sum(tok * q) AS stake,
                       {sig}
                FROM e
                GROUP BY wid, mid, d
            )
            SELECT ep.*, ep.stake / nullif(ep.tokens, 0) AS q, x.prior, ep.t0 - w.first_epoch AS age
            FROM ep
            JOIN read_parquet('{wm_path(bucket)}') x USING (wid, mid)
            JOIN read_parquet('{WALLETS_PATH}') w USING (wid)
            WHERE ep.stake >= {EP_MIN_STAKE} AND ep.stake <= {EP_MAX_Q} * ep.tokens
        ) TO '{out}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# first30_frame
############################################################
#
# Per wallet of the loaded bucket: fills, volume, updown
# volume and realized PnL in its first FIRST_S seconds —
# PnL only from markets whose trading stopped inside that
# window, so the wallet had seen the result (exact per fill:
# cash + win1 * tok1). Feeds 08_lifecycle.py's churn test.
#
# Used by:
#   - process_bucket (below)
############################################################

def first30_frame(con):
    return con.execute(f"""
        SELECT b.wid,
               count(*) FILTER (WHERE b.epoch < w.first_epoch + {FIRST_S})::INTEGER AS n30,
               coalesce(sum(b.usd) FILTER (WHERE b.epoch < w.first_epoch + {FIRST_S}), 0) AS usd30,
               coalesce(sum(b.usd) FILTER (WHERE b.epoch < w.first_epoch + {FIRST_S}
                                           AND m.category = '{UPDOWN}'), 0) AS usd30_updown,
               coalesce(sum(cash(b.flags, b.usd, b.tok) + m.win1 * tok1(b.flags, b.tok))
                        FILTER (WHERE b.epoch < w.first_epoch + {FIRST_S} AND m.resolved
                                AND m.last_fill < w.first_epoch + {FIRST_S}), 0) AS pnl30
        FROM b
        JOIN read_parquet('{WALLETS_PATH}') w ON w.wid = b.wid
        JOIN read_parquet('{MARKETS_PATH}') m ON m.mid = b.mid
        GROUP BY b.wid
    """).df()








############################################################
# process_bucket
############################################################
#
# Loads one tape bucket into memory once and writes what is
# still missing of its five outputs (wm file, activity /
# month / first-30-day parts, episode file); when all five
# exist the tape bucket is DELETED — 02 is the tape's last
# reader, and freeing it bucket by bucket keeps the study
# inside its disk budget. Returns whether any work was done.
#
# Used by:
#   - main (below)
############################################################

def process_bucket(con, bucket):
    act_part = f"{PARTS}/act_{bucket:02d}.parquet"
    month_part = f"{PARTS}/month_{bucket:02d}.parquet"
    f30_part = f"{PARTS}/first30_{bucket:02d}.parquet"
    ep_file = f"{EPISODES_DIR}/episodes_{bucket:02d}.parquet"
    base = [wm_path(bucket), act_part, month_part]
    todo = not all(os.path.exists(p) for p in base + [f30_part, ep_file])
    if todo:
        con.execute(f"CREATE OR REPLACE TEMP TABLE b AS SELECT * FROM read_parquet('{tape_path(bucket)}')")
        if not all(os.path.exists(p) for p in base):
            write_wm(con, bucket)
            activity_frame(con, bucket).to_parquet(act_part, index=False)
            month_frame(con).to_parquet(month_part, index=False)
        first30_frame(con).to_parquet(f30_part, index=False)
        write_episodes(con, bucket, ep_file)
        con.execute("DROP TABLE b")
    shutil.rmtree(f"{TAPE_DIR}/bucket={bucket}", ignore_errors=True)
    return todo








############################################################
# check_against_wallet_market
############################################################
#
# Re-derives bucket 0 from the shared wallet_market cache
# (keyed by address / condition_id) and compares each
# wallet's volume and PnL legs with ours. Differences must
# be float noise only.
#
# Used by:
#   - main (below)
############################################################

def check_against_wallet_market(con):
    diff = con.execute(f"""
        WITH ours AS (
            SELECT w.address, sum(x.usd_vol) AS usd_vol, sum(x.cash) AS cash, sum(x.tok1) AS tok1,
                   sum(x.n_trades) AS n_trades
            FROM read_parquet('{wm_path(0)}') x JOIN read_parquet('{WALLETS_PATH}') w USING (wid)
            GROUP BY w.address
        ),
        theirs AS (
            SELECT address, sum(usd_vol) AS usd_vol, sum(cash) AS cash, sum(tok1) AS tok1, sum(n_trades) AS n_trades
            FROM wallet_market
            WHERE address IN (SELECT address FROM ours)
            GROUP BY address
        )
        SELECT count(*) AS wallets,
               count(*) FILTER (WHERE t.address IS NULL) AS missing,
               max(abs(o.usd_vol - t.usd_vol)) AS max_dvol,
               max(abs(o.cash - t.cash)) AS max_dcash,
               max(abs(o.tok1 - t.tok1)) AS max_dtok1,
               sum(o.n_trades) - sum(t.n_trades) AS dtrades
        FROM ours o LEFT JOIN theirs t USING (address)
    """).df()
    log("bucket 0 vs wallet_market:\n" + diff.to_string(index=False))








############################################################
# main
############################################################
#
# All buckets — the ones whose wm/activity/month outputs
# already exist first, since they only need the cheap
# episode / first-30-day passes and free their tape bucket
# soonest — then the merge of the parts, the check, and the
# removal of the emptied tape folder.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    os.makedirs(WM_DIR, exist_ok=True)
    os.makedirs(PARTS, exist_ok=True)
    os.makedirs(EPISODES_DIR, exist_ok=True)
    con.execute(f"CREATE TEMP TABLE upd AS SELECT mid FROM read_parquet('{MARKETS_PATH}') WHERE category = '{UPDOWN}'")


    # STEP 1: every bucket → its five outputs, tape freed
    # ===================================================
    done = lambda b: os.path.exists(f"{PARTS}/month_{b:02d}.parquet")  # noqa: E731
    for bucket in sorted(range(N_BUCKETS), key=lambda b: not done(b)):
        t = time.time()
        if process_bucket(con, bucket):
            log(f"bucket {bucket:2d} done in {time.time() - t:.0f}s")


    # STEP 2: merge the parts
    # =======================
    act = pd.concat([pd.read_parquet(p) for p in sorted(glob.glob(f"{PARTS}/act_*.parquet"))], ignore_index=True)
    act.sort_values("wid").to_parquet(ACTIVITY_PATH, index=False)
    months = pd.concat([pd.read_parquet(p) for p in sorted(glob.glob(f"{PARTS}/month_*.parquet"))], ignore_index=True)
    months.sort_values(["wid", "month"]).to_parquet(WALLET_MONTH_PATH, index=False)
    f30 = pd.concat([pd.read_parquet(p) for p in sorted(glob.glob(f"{PARTS}/first30_*.parquet"))], ignore_index=True)
    f30.sort_values("wid").to_parquet(FIRST30_PATH, index=False)
    n_wm = con.execute(f"SELECT count(*) FROM read_parquet('{wm_path()}')").fetchone()[0]
    n_ep = con.execute(f"SELECT count(*) FROM read_parquet('{EPISODES_DIR}/*.parquet')").fetchone()[0]
    log(f"wallets={len(act):,} wallet-months={len(months):,} wallet-markets={n_wm:,} episodes={n_ep:,}")


    # STEP 3: consistency with the shared cache, tape gone
    # ====================================================
    check_against_wallet_market(con)
    n_mk = con.execute(f"SELECT count(*) FROM read_parquet('{MARKETS_PATH}') WHERE n_fills > 0").fetchone()[0]
    log(f"markets with fills: {n_mk:,}")
    shutil.rmtree(TAPE_DIR, ignore_errors=True)








if __name__ == "__main__":
    main()
