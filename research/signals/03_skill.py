############################################################
#  [*] signals/03_skill — point-in-time wallet skill score
#
#  The study's own skill score (no wait on research/skill):
#  an empirical-Bayes-shrunk ROI over the wallet's RESOLVED
#  history only,
#
#    skill(w, k) = Σ pnl_cap / (Σ usd_vol + V0)
#
#  summed over the markets whose outcome was known before the
#  start of week k (t_known < WEEK0 + k·WEEK). pnl is the
#  exact token1-equivalent PnL (cash + win1·tok1); pnl_cap
#  caps each market's gain at CAP × the wallet's volume
#  there, so one lottery ticket that paid 50× cannot make a
#  wallet "skilled"; V0 is the prior pseudo-volume (shrinks
#  thin histories toward ROI 0).
#
#  Skill is domain-specific: "main" scores a wallet on its
#  markets outside crypto_updown (and labels its fills
#  there), "ud" on its crypto_updown markets (labels its
#  up/down fills) — a sports bettor's record says nothing
#  about a 15-minute BTC bot and vice versa.
#
#  t_known — when the outcome counts as public: the market's
#  last fill (the brief's proxy) if that fill was decisive
#  (p1 <= 0.05 or >= 0.95), else the later of the last fill
#  and the scheduled end — a market that just went quiet at
#  an undecided price is not known until its end date.
#
#  Outputs:
#    cache/mk_known.parquet — mkt → t_known, last maker p1
#    cache/skill_weekly_<dom>.parquet — dense (wid, wk) rows
#      for every ELIGIBLE wallet (n >= N_MIN resolved markets
#      of the domain) from its first eligible week to its
#      last active week: skill, n, vol, pnl, maker share,
#      two-sided share, trades
#    results/skill_persistence.csv — the variant scan (main
#      domain, train period only) that fixed V0 / CAP / N_MIN
#    results/skill_thresholds.csv — the absolute tier cuts
#      per domain (frozen into signals_lib.SKILL_CUTS)
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/03_skill.py
############################################################


import os
import time

import pandas as pd

from signals_lib import (CACHE, FILLS_DIR, MARKETS_PATH, SKILL_PATHS, TRAIN_END, U_TRAIN_END, WALLETS_PATH,
                         WEEK, WEEK0, WM_PATH, open_con, save)

KNOWN_PATH = f"{CACHE}/mk_known.parquet"

# the chosen score, frozen after the persistence scan below
# (train period only): the variant whose top-5% tier
# captured the most EXCESS future PnL — Σ over the three
# splits of (top5 ROI − eligible ROI) × top5 future volume —
# among n_min >= 10 ($9.5M; V0 = $10k: $5.4–6.0M, $1k:
# $2.3M). Every variant's rank correlation was positive.
V0 = 100_000.0
CAP = 1.0
N_MIN = 10

# domain → (market filter, dom code, end of its training
# period for the tier quantiles)
DOMAINS = {
    "main": ("category <> 'crypto_updown'", 0, TRAIN_END),
    "ud": ("category = 'crypto_updown'", 1, U_TRAIN_END),
}

# the persistence scan: past skill before each split date,
# future ROI on positions OPENED after it (6-month window,
# all inside the training period)
SPLITS = [1704067200, 1719792000, 1735689600]  # 2024-01-01, 2024-07-01, 2025-01-01
HORIZON = 182 * 86400
VARIANTS = [(v0, cap, n) for v0 in (1_000.0, 10_000.0, 100_000.0) for cap in (1.0, 3.0, None) for n in (5, 10, 25)]








############################################################
# build_known
############################################################
#
# Per sample market: the last maker fill's p1 (from the fill
# tape) and t_known per the rule in the header. Markets
# outside the fill sample (the unsampled crypto_updown ones)
# keep t_known = t_last — an up/down market resolves at its
# window end, where its trading stops anyway.
#
# Used by:
#   - main (below)
############################################################

def build_known(con):
    con.execute(f"""
        COPY (
            WITH lp AS (
                SELECT mkt, arg_max(p1, epoch) AS last_p1
                FROM read_parquet('{FILLS_DIR}/*/*.parquet', hive_partitioning = true)
                WHERE maker
                GROUP BY mkt
            )
            SELECT m.mkt, m.category, m.t_last, m.end_epoch, lp.last_p1,
                   CASE WHEN lp.last_p1 IS NULL OR lp.last_p1 <= 0.05 OR lp.last_p1 >= 0.95 OR m.end_epoch IS NULL
                        THEN m.t_last ELSE greatest(m.t_last, m.end_epoch) END AS t_known
            FROM read_parquet('{MARKETS_PATH}') m LEFT JOIN lp USING (mkt)
            WHERE m.resolved AND m.t_last IS NOT NULL
        ) TO '{KNOWN_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# load_wm
############################################################
#
# The resolved wallet × market rows of one domain as temp
# table `wm`, with t_known attached. Two-sided volume =
# min(long, short) — high for market makers (and round-trip
# traders), ~0 for buy-and-hold directional wallets.
#
# Used by:
#   - main (below)
############################################################

def load_wm(con, dom):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wm AS
        SELECT x.wid, x.mkt, k.t_known::BIGINT AS t_known, x.first_epoch,
               x.pnl, x.usd_vol, x.n_trades, x.usd_maker,
               least(x.usd_long1, x.usd_short1) AS usd_two
        FROM read_parquet('{WM_PATH}') x
        JOIN read_parquet('{KNOWN_PATH}') k USING (mkt)
        WHERE x.{DOMAINS[dom][0]} AND x.usd_vol > 0
    """)








############################################################
# persistence_scan
############################################################
#
# Does past skill predict future edge? For each split date
# and variant: past skill over markets known before the
# split (wallets with n >= N_MIN), then the future PnL / USD
# of positions the wallet OPENED after the split in markets
# known within HORIZON (and before TRAIN_END). Reports, per
# variant, the pooled future ROI of the top 1% / top 5% /
# bottom 5% by past skill and of all eligible wallets, and
# the Spearman rank correlation of past skill with future
# ROI (wallets with >= $500 future volume). 27 variants × 3
# splits, all inside the training period.
#
# Used by:
#   - main (below)
############################################################

def persistence_scan(con):
    rows = []
    for split in SPLITS:
        end = min(split + HORIZON, TRAIN_END)
        past = con.execute(f"""
            SELECT wid, count(*) AS n, sum(pnl) AS pnl, sum(least(pnl, usd_vol)) AS pnl_c1,
                   sum(least(pnl, 3 * usd_vol)) AS pnl_c3, sum(usd_vol) AS vol
            FROM wm WHERE t_known < {split} GROUP BY wid HAVING count(*) >= 5
        """).df()
        fut = con.execute(f"""
            SELECT wid, sum(pnl) AS f_pnl, sum(usd_vol) AS f_vol
            FROM wm WHERE first_epoch >= {split} AND t_known < {end} GROUP BY wid
        """).df()
        d = past.merge(fut, on="wid", how="left").fillna({"f_pnl": 0.0, "f_vol": 0.0})
        for v0, cap, n_min in VARIANTS:
            g = d[d.n >= n_min].copy()
            g["s"] = {1.0: g.pnl_c1, 3.0: g.pnl_c3, None: g.pnl}[cap] / (g.vol + v0)
            q99, q95, q05 = g.s.quantile([0.99, 0.95, 0.05])
            big = g[g.f_vol >= 500]
            r = {"split": pd.Timestamp(split, unit="s").date(), "v0": v0, "cap": cap or 0, "n_min": n_min,
                 "eligible": len(g), "active_after": int((g.f_vol > 0).sum())}
            for name, sel in [("top1", g.s >= q99), ("top5", g.s >= q95), ("bot5", g.s <= q05), ("all", g.s == g.s)]:
                h = g[sel]
                r[f"{name}_roi"] = h.f_pnl.sum() / max(h.f_vol.sum(), 1)
                r[f"{name}_vol_m"] = h.f_vol.sum() / 1e6
            r["spearman"] = big.s.corr(big.f_pnl / big.f_vol, method="spearman")
            rows.append(r)
    return pd.DataFrame(rows)








############################################################
# build_weekly
############################################################
#
# The production-shaped snapshot table of one domain.
# Increments per (wallet, first week that knows the market),
# cumulated per wallet, then expanded to one row per week
# for eligible wallets — from the week they first reach
# N_MIN markets to the week of their last fill (a fill of
# week k joins row (wid, k); later weeks are never needed).
#
# Used by:
#   - main (below)
############################################################

def build_weekly(con, dom):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE inc AS
        SELECT wid, (floor((t_known - {WEEK0}) / {WEEK}) + 1)::INTEGER AS wk,
               count(*) AS n, sum(least(pnl, {CAP} * usd_vol)) AS pnl_c, sum(pnl) AS pnl,
               sum(usd_vol) AS vol, sum(n_trades) AS n_trades, sum(usd_maker) AS usd_maker, sum(usd_two) AS usd_two
        FROM wm GROUP BY wid, wk
    """)
    con.execute(f"""
        COPY (
            WITH c AS (
                SELECT wid, wk,
                       sum(n) OVER w AS n, sum(pnl_c) OVER w AS pnl_c, sum(pnl) OVER w AS pnl,
                       sum(vol) OVER w AS vol, sum(n_trades) OVER w AS n_trades,
                       sum(usd_maker) OVER w AS usd_maker, sum(usd_two) OVER w AS usd_two,
                       lead(wk) OVER (PARTITION BY wid ORDER BY wk) AS wk_next
                FROM inc
                WINDOW w AS (PARTITION BY wid ORDER BY wk ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
            ),
            e AS (
                SELECT c.*, floor((wl.last_epoch - {WEEK0}) / {WEEK})::INTEGER AS wk_last
                FROM c JOIN read_parquet('{WALLETS_PATH}') wl USING (wid)
                WHERE c.n >= {N_MIN}
            ),
            x AS (
                SELECT *, unnest(range(wk, least(coalesce(wk_next, wk_last + 1), wk_last + 1))) AS wk_row
                FROM e WHERE wk <= wk_last
            )
            SELECT wid, wk_row::SMALLINT AS wk, {DOMAINS[dom][1]}::TINYINT AS dom,
                   (pnl_c / (vol + {V0}))::FLOAT AS skill,
                   n::INTEGER AS n, vol::FLOAT AS vol, pnl::FLOAT AS pnl,
                   (usd_maker / vol)::FLOAT AS maker_share,
                   (2 * usd_two / vol)::FLOAT AS two_share,
                   n_trades::INTEGER AS n_trades
            FROM x
        ) TO '{SKILL_PATHS[dom]}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 1000000)
    """)








############################################################
# thresholds
############################################################
#
# The absolute tier cuts of one domain, read off its
# TRAINING weeks only (weighted by wallet-weeks): the skill
# quantiles 0.90 / 0.95 / 0.99 (top tiers) and 0.05 (bottom
# tier), the 99th percentile of resolved-market trade counts
# (the "hyperactive" cut) and the market-maker profile
# shares.
#
# Used by:
#   - main (below)
############################################################

def thresholds(con, dom):
    wk_train = (DOMAINS[dom][2] - WEEK0) // WEEK
    q = con.execute(f"""
        SELECT quantile_cont(skill, [0.05, 0.10, 0.50, 0.90, 0.95, 0.99]) AS qs,
               quantile_cont(n_trades, 0.99) AS trades_q99,
               quantile_cont(maker_share, [0.5, 0.9]) AS maker_q,
               quantile_cont(two_share, [0.5, 0.9]) AS two_q,
               count(*) AS wallet_weeks, count(DISTINCT wid) AS wallets
        FROM read_parquet('{SKILL_PATHS[dom]}') WHERE wk < {wk_train}
    """).fetchone()
    tot = con.execute(f"SELECT count(*), count(DISTINCT wid) FROM read_parquet('{SKILL_PATHS[dom]}')").fetchone()
    return {"dom": dom, "skill_q05": q[0][0], "skill_q10": q[0][1], "skill_q50": q[0][2], "skill_q90": q[0][3],
            "skill_q95": q[0][4], "skill_q99": q[0][5], "trades_q99": q[1],
            "maker_share_q50": q[2][0], "maker_share_q90": q[2][1], "two_share_q50": q[3][0], "two_share_q90": q[3][1],
            "train_wallet_weeks": q[4], "train_wallets": q[5], "all_wallet_weeks": tot[0], "all_wallets": tot[1]}








if __name__ == "__main__":
    con = open_con()
    t = time.time()
    if not os.path.exists(KNOWN_PATH):
        build_known(con)
        print(f"mk_known in {time.time() - t:.0f}s", flush=True)
    print(con.execute(f"""
        SELECT category = 'crypto_updown' AS updown, count(*) AS markets,
               count(*) FILTER (WHERE t_known > t_last) AS delayed,
               median(t_known - t_last) FILTER (WHERE t_known > t_last) / 86400 AS median_delay_days
        FROM read_parquet('{KNOWN_PATH}') GROUP BY 1
    """).df().to_string(index=False))
    # SIG_SCAN_ONLY=1: just the persistence scan (run first,
    # read it, freeze V0 / CAP / N_MIN, then build)
    scan_only = os.environ.get("SIG_SCAN_ONLY") == "1"
    cuts = []
    for dom in DOMAINS:
        load_wm(con, dom)
        print(f"wm[{dom}] loaded in {time.time() - t:.0f}s", flush=True)
        if dom == "main":
            save(persistence_scan(con), "skill_persistence")
        if scan_only:
            break
        if not os.path.exists(SKILL_PATHS[dom]):
            build_weekly(con, dom)
            print(f"skill_weekly[{dom}] in {time.time() - t:.0f}s", flush=True)
        cuts.append(thresholds(con, dom))
    if cuts:
        save(pd.DataFrame(cuts), "skill_thresholds")
