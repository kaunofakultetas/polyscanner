############################################################
#  [*] 05_probes — candidate signal fills with ex-ante
#  features and their follow entries
#
#  A PROBE is a moment a live monitor could act on, with
#  everything it could know then and what a follower would
#  have paid afterwards. Two kinds:
#
#    'taker' — a taker BUY order (the taker row = the order's
#              aggregate fill) of ≥ MIN_USD; s = +1 bought
#              token1, −1 token2; q_own = its own price
#    'ep1k' / 'ep5k' — the fill where a wallet's entry
#              episode (all its BUY fills, maker or taker, of
#              one token within 24h of its first buy of it —
#              the traders study's unit) crossed $1k / $5k;
#              q_own = the episode VWAP so far
#
#  Market features (fills strictly before the probe's block
#  unless noted; prices are of the probed token):
#
#    q_pre, pre_age   last maker fill, seconds since it
#    v1h, v24         maker USD in the hour / day before
#    q_1h, q_6h, q_24h last maker price before t − h
#    q_post, usd_blk  same block: the highest buy-side
#                     maker fill up to the probe (the levels
#                     the order swept) and their USD;
#                     impact = q_post − q_pre
#    nb_6h, nb_24h    distinct wallets with taker buys ≥ $50
#                     of the token in (t − h, t]; ub_* their $
#    own_n_6h, own_u_6h, own_u_24h  the probe wallet's own
#                     taker buys of the token in the window
#
#  Follow entry at each delay d (insiders_common.DELAYS),
#  window [t + d, t + d + ENTRY_WINDOW): q_ask_<d> = VWAP of
#  the BUY-side maker fills (other takers buying the token —
#  what a taker follower pays), n/usd_ask_<d> their count
#  and USD; q_all_<d> = VWAP of all maker fills (the market
#  price); q_next / next_delay = the first buy-side maker
#  fill at or after t + 30 s, however late (the no-fill
#  sensitivity). The signal fill itself is never an entry.
#
#  Wallet features, point in time (cache/wallets,
#  wallet_firsts, ledger from 04_wallets.py):
#
#    age       seconds since the wallet's first fill
#              anywhere (V1 + V2, up/down included)
#    m_first   its first fill in this market; prior = the
#              markets it entered before m_first (≥ 12 = 12)
#    res_*, mo_* the informedness ledger as of t: number of
#              observations, mean, variance, fills and the
#              floored t-score (TAU below)
#    lsw_n     won longshots (≥ $1k at ≤ 20c) public before t
#    n_markets_life  lifetime markets (EX POST: case studies)
#
#  Kept: episode probes, and taker probes with usd ≥ $500,
#  impact ≥ 2c, a build-up (≥ 3 buyers in 6h / 24h at q_pre
#  ≤ 50c and the price up ≥ 1c over the same window) or a
#  repeat buyer (≥ 3 own buys in 6h) — the loosest cut of
#  any rule in 06.
#
#    cache/probes_<era>/b<k>.parquet (scratch) →
#    cache/probes_<era>.parquet
#
#    python3 /research/insiders_v2/05_probes.py v1|v2
############################################################


import os
import shutil
import sys

import numpy as np

from insiders_common import (
    study_connect, log, save, buckets, tape_path, CACHE, MARKETS_PATH, WALLETS_PATH, FIRSTS_PATH, PROBES_DIR,
    CUTOVER_EPOCH, DELAYS, ENTRY_WINDOW, RESIDUE_DIR, TAIL_S,
)

LEDGER_DIR = f"{CACHE}/ledger"
N_SLICES = 8

# taker BUY orders below this are never probes (they still
# count as buyers in the build-up windows from $50)
MIN_USD = 100
BUYER_USD = 50

# The informedness t-scores carry a variance floor τ²:
# t = mean · √n / √(var + τ²). Without it a wallet that
# only buys 99c favorites (tiny, near-constant returns)
# would score t in the thousands; τ is ~1/5 of a typical
# per-market sd of each kind
TAU = {"res": 0.1, "mo": 0.05}

# episode thresholds (traders study: SIGNALS)
EPISODE_S = 86400
EP_STAKES = [1000, 5000]








############################################################
# load_bucket
############################################################
#
# One market bucket into temp table t (era rows, plus the
# V1 tail for v2 — from the residue tape, which holds every
# V1 fill of the markets that trade after the switch), with
# p1, the long1 sign l1 and `own` = the row belongs to the
# probed era; and temp table fb1 —
# for v2, each wallet's first V1 buy per (market, token)
# before the tail (an episode is the FIRST 24h of a
# wallet's buying of a token, so a V2 buy after an older V1
# one starts no new episode); fm1 — its first V1 fill per
# market before the tail (m_first).
#
# Used by:
#   - process_bucket (below)
############################################################

def load_bucket(con, era, bucket):
    if era == "v1":
        src = f"SELECT *, true AS own FROM read_parquet('{tape_path('v1', bucket)}')"
        con.execute("CREATE OR REPLACE TEMP TABLE fb1 (wid UBIGINT, mid INTEGER, s INTEGER, epoch INTEGER)")
        con.execute("CREATE OR REPLACE TEMP TABLE fm1 (wid UBIGINT, mid INTEGER, epoch INTEGER)")
    else:
        residue = f"{RESIDUE_DIR}/b={bucket}/*.parquet"
        src = (f"SELECT *, true AS own FROM read_parquet('{tape_path('v2', bucket)}') UNION ALL "
               f"SELECT *, false AS own FROM read_parquet('{residue}') "
               f"WHERE epoch >= {CUTOVER_EPOCH - TAIL_S}")
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE fb1 AS
            SELECT wid, mid, long1(flags) AS s, min(epoch) AS epoch
            FROM read_parquet('{residue}')
            WHERE is_buy(flags) AND epoch < {CUTOVER_EPOCH - TAIL_S}
            GROUP BY 1, 2, 3
        """)
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE fm1 AS
            SELECT wid, mid, min(epoch) AS epoch
            FROM read_parquet('{residue}')
            WHERE epoch < {CUTOVER_EPOCH - TAIL_S}
            GROUP BY 1, 2
        """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE t AS
        SELECT mid, wid, epoch, block, li, flags, usd, tok, price, p1(flags, price) AS p1, long1(flags) AS l1, own
        FROM ({src})
    """)








############################################################
# build_probes
############################################################
#
# Temp table pr: the taker BUY probes of the era and the
# episode-crossing probes (header), with the build-up
# window counts on the taker probes (episode probes get
# NULLs there).
#
# Used by:
#   - process_bucket (below)
############################################################

def build_probes(con):
    ep_cols = ",\n".join(
        f"""min(epoch) FILTER (WHERE cum_usd >= {x}) AS t{x // 1000}k,
            arg_min(block, (epoch, block, li)) FILTER (WHERE cum_usd >= {x}) AS b{x // 1000}k,
            arg_min(li, (epoch, block, li)) FILTER (WHERE cum_usd >= {x}) AS l{x // 1000}k,
            arg_min(cum_usd / nullif(cum_tok, 0), (epoch, block, li)) FILTER (WHERE cum_usd >= {x}) AS q{x // 1000}k"""
        for x in EP_STAKES)
    ep_union = " UNION ALL ".join(
        f"""SELECT mid, wid, t{x // 1000}k AS epoch, b{x // 1000}k AS block, l{x // 1000}k AS li, stake_sig{x // 1000}k AS usd,
                   NULL::FLOAT AS tok, q{x // 1000}k AS q_own, s, 'ep{x // 1000}k' AS kind, t0
            FROM ep WHERE t{x // 1000}k IS NOT NULL AND q{x // 1000}k <= 0.5"""
        for x in EP_STAKES)
    stake_cols = ", ".join(f"{x}::DOUBLE AS stake_sig{x // 1000}k" for x in EP_STAKES)


    # STEP 1: build-up windows over all taker buys ≥ $50
    # ==================================================
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE bu AS
        SELECT mid, block, li, own, wid, epoch, usd, tok, price, l1 AS s,
               count(DISTINCT wid) OVER w6 AS nb_6h, sum(usd) OVER w6 AS ub_6h,
               count(DISTINCT wid) OVER w24 AS nb_24h, sum(usd) OVER w24 AS ub_24h,
               count(*) OVER o6 AS own_n_6h, sum(usd) OVER o6 AS own_u_6h, sum(usd) OVER o24 AS own_u_24h
        FROM t
        WHERE NOT is_maker(flags) AND is_buy(flags) AND usd >= {BUYER_USD}
        WINDOW w6 AS (PARTITION BY mid, l1 ORDER BY epoch RANGE BETWEEN 21600 PRECEDING AND CURRENT ROW),
               w24 AS (PARTITION BY mid, l1 ORDER BY epoch RANGE BETWEEN 86400 PRECEDING AND CURRENT ROW),
               o6 AS (PARTITION BY mid, l1, wid ORDER BY epoch RANGE BETWEEN 21600 PRECEDING AND CURRENT ROW),
               o24 AS (PARTITION BY mid, l1, wid ORDER BY epoch RANGE BETWEEN 86400 PRECEDING AND CURRENT ROW)
    """)


    # STEP 2: entry episodes — first 24h of a wallet's buying
    # of one token, timed at each stake threshold
    # =======================================================
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE ep AS
        WITH b AS (
            SELECT wid, mid, l1 AS s, epoch, block, li, usd, tok FROM t WHERE is_buy(flags)
            UNION ALL
            SELECT wid, mid, s, epoch, 0 AS block, 0 AS li, 0::FLOAT AS usd, 0::FLOAT AS tok FROM fb1
        ),
        s0 AS (
            SELECT *, min(epoch) OVER (PARTITION BY wid, mid, s) AS t0 FROM b
        ),
        e AS (
            SELECT *, sum(usd) OVER w AS cum_usd, sum(tok) OVER w AS cum_tok
            FROM s0
            WHERE epoch < t0 + {EPISODE_S}
            WINDOW w AS (PARTITION BY wid, mid, s ORDER BY epoch, block, li ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
        )
        SELECT wid, mid, s, any_value(t0) AS t0, {ep_cols}, {stake_cols}
        FROM e
        GROUP BY wid, mid, s
    """)


    # STEP 3: the probe union, own era only, with the
    # wallet's first fill in the market (any era)
    # ===============================================
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE pr AS
        WITH mf AS (
            SELECT wid, mid, min(epoch) AS m_first
            FROM (SELECT wid, mid, epoch FROM t UNION ALL SELECT wid, mid, epoch FROM fm1)
            GROUP BY 1, 2
        ),
        p AS (
            SELECT mid, wid, epoch, block, li, usd::DOUBLE AS usd, tok, price AS q_own, s, 'taker' AS kind,
                   NULL::INTEGER AS t0, nb_6h, ub_6h, nb_24h, ub_24h, own_n_6h, own_u_6h, own_u_24h
            FROM bu
            WHERE own AND usd >= {MIN_USD}
            UNION ALL
            SELECT mid, wid, epoch, block, li, usd, tok, q_own, s, kind, t0,
                   NULL, NULL, NULL, NULL, NULL, NULL, NULL
            FROM ({ep_union}) x
            WHERE (SELECT min(epoch) FROM t WHERE own) <= t0
        )
        SELECT p.*, mf.m_first FROM p LEFT JOIN mf USING (wid, mid)
    """)








############################################################
# cumsum0
############################################################
#
# Running sum with a leading 0, so that index c (= number
# of rows with key < q, from searchsorted) is the sum over
# exactly those rows. Over a market-sorted array a GLOBAL
# running sum gives every within-market window as a plain
# difference: a bound that falls before a market's first
# row lands on the previous market's total, the market's
# own base.
#
# Used by:
#   - probe_features (below)
############################################################

def cumsum0(x):
    return np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])








############################################################
# probe_features
############################################################
#
# Market state before each probe, the same-block sweep and
# the follow entries at every delay (header), as vectorized
# searchsorted lookups on composite int64 keys over the
# bucket's maker fills (DuckDB's ASOF join re-sorts the
# right side once per join — 17 of them per bucket):
#
#   key_b  = mid << 32 | block      — "before the probe's
#                                     block"
#   key_e  = mid << 32 | epoch      — windows in seconds
#   key_se = (2·mid + side) << 32 | epoch — per taker side
#                                     (side 1 = the taker
#                                     went long token1)
#
# The sorted order (mid, epoch, block, li) keeps key_b and
# key_e non-decreasing (block timestamps never go back).
# q_post / usd_blk take the whole probe block of the probed
# side (all of it is on chain when the probe is seen).
# Returns the probe frame with the feature columns.
#
# Used by:
#   - process_bucket (below)
############################################################

def probe_features(con):
    mk = con.execute("""
        SELECT mid, epoch, block, p1, tok, usd, -l1 AS ts FROM t WHERE is_maker(flags)
        ORDER BY mid, epoch, block, li
    """).fetchnumpy()
    pr = con.execute("SELECT * FROM pr").df()
    mid = mk["mid"].astype(np.int64)
    ep = mk["epoch"].astype(np.int64)
    p1 = mk["p1"].astype(np.float64)
    tok = mk["tok"].astype(np.float64)
    usd = mk["usd"].astype(np.float64)
    key_e = (mid << 32) | ep
    key_b = (mid << 32) | mk["block"].astype(np.int64)
    g_usd, g_tok, g_ptok = cumsum0(usd), cumsum0(tok), cumsum0(p1 * tok)


    # STEP 1: the per-side series (stable sort keeps time order)
    # ==========================================================
    sk = mid * 2 + (mk["ts"].astype(np.int64) + 1) // 2
    o = np.argsort(sk, kind="stable")
    sk_s, ep_s = sk[o], ep[o]
    q_s = np.where(sk_s % 2 == 1, p1[o], 1 - p1[o])
    tok_s, usd_s = tok[o], usd[o]
    key_se = (sk_s << 32) | ep_s
    key_sb = (sk_s << 32) | mk["block"].astype(np.int64)[o]
    gs_tok, gs_qtok, gs_usd = cumsum0(tok_s), cumsum0(q_s * tok_s), cumsum0(usd_s)
    gs_n = np.arange(len(sk_s) + 1, dtype=np.float64)


    # STEP 2: market state before the probe
    # =====================================
    pm = pr.mid.to_numpy(np.int64)
    pe = pr.epoch.to_numpy(np.int64)
    ps = pr.s.to_numpy(np.int64)
    psk = pm * 2 + (ps + 1) // 2
    out = {}
    c_pre = np.searchsorted(key_b, (pm << 32) | pr.block.to_numpy(np.int64), "left")
    last = c_pre - 1
    ok = (last >= 0) & (mid[np.maximum(last, 0)] == pm)
    pre_p1 = np.where(ok, p1[np.maximum(last, 0)], np.nan)
    out["q_pre"] = np.where(ps == 1, pre_p1, 1 - pre_p1)
    out["pre_epoch"] = np.where(ok, ep[np.maximum(last, 0)], np.nan)
    out["pre_age"] = pe - out["pre_epoch"]
    for h, name in ((3600, "1h"), (21600, "6h"), (86400, "24h")):
        c_h = np.searchsorted(key_e, (pm << 32) | (pe - h), "left")
        last_h = c_h - 1
        ok_h = (last_h >= 0) & (mid[np.maximum(last_h, 0)] == pm)
        p1_h = np.where(ok_h, p1[np.maximum(last_h, 0)], np.nan)
        out[f"q_{name}"] = np.where(ps == 1, p1_h, 1 - p1_h)
        if name in ("1h", "24h"):
            out["v1h" if name == "1h" else "v24"] = g_usd[c_pre] - g_usd[np.minimum(c_h, c_pre)]


    # STEP 3: the same-block sweep of the probed side
    # ===============================================
    uniq, starts = np.unique(key_sb, return_index=True)
    gmax = np.maximum.reduceat(q_s, starts) if len(starts) else np.array([])
    gsum = np.add.reduceat(usd_s, starts) if len(starts) else np.array([])
    kb = (psk << 32) | pr.block.to_numpy(np.int64)
    gi = np.minimum(np.searchsorted(uniq, kb), max(len(uniq) - 1, 0))
    hit = (len(uniq) > 0) & (uniq[gi] == kb) if len(uniq) else np.zeros(len(pr), bool)
    out["q_post"] = np.where(hit, gmax[gi], np.nan) if len(uniq) else np.full(len(pr), np.nan)
    out["usd_blk"] = np.where(hit, gsum[gi], np.nan) if len(uniq) else np.full(len(pr), np.nan)


    # STEP 4: follow entries — buy side and all-side VWAPs
    # ====================================================
    for d in DELAYS:
        lo_s = np.searchsorted(key_se, (psk << 32) | (pe + d), "left")
        hi_s = np.searchsorted(key_se, (psk << 32) | (pe + d + ENTRY_WINDOW), "left")
        d_tok = gs_tok[hi_s] - gs_tok[lo_s]
        with np.errstate(invalid="ignore", divide="ignore"):
            out[f"q_ask_{d}"] = np.where(d_tok > 0, (gs_qtok[hi_s] - gs_qtok[lo_s]) / d_tok, np.nan)
        out[f"n_ask_{d}"] = (gs_n[hi_s] - gs_n[lo_s]).astype(np.int32)
        out[f"usd_ask_{d}"] = gs_usd[hi_s] - gs_usd[lo_s]
        lo_a = np.searchsorted(key_e, (pm << 32) | (pe + d), "left")
        hi_a = np.searchsorted(key_e, (pm << 32) | (pe + d + ENTRY_WINDOW), "left")
        a_tok = g_tok[hi_a] - g_tok[lo_a]
        with np.errstate(invalid="ignore", divide="ignore"):
            v = np.where(a_tok > 0, (g_ptok[hi_a] - g_ptok[lo_a]) / a_tok, np.nan)
        out[f"q_all_{d}"] = np.where(ps == 1, v, 1 - v)
    nx = np.searchsorted(key_se, (psk << 32) | (pe + DELAYS[0]), "left")
    nxc = np.minimum(nx, max(len(sk_s) - 1, 0))
    ok_n = (nx < len(sk_s)) & (sk_s[nxc] == psk) if len(sk_s) else np.zeros(len(pr), bool)
    out["q_next"] = np.where(ok_n, q_s[nxc], np.nan) if len(sk_s) else np.full(len(pr), np.nan)
    out["next_delay"] = np.where(ok_n, ep_s[nxc] - pe, np.nan) if len(sk_s) else np.full(len(pr), np.nan)
    return pr.assign(**out)








############################################################
# process_bucket
############################################################
#
# One bucket: load → probes → features → keep the
# loosest-rule cut (header) → probes_<era>/b<k>.parquet.
# Returns (probes built, probes kept).
#
# Used by:
#   - main (below)
############################################################

def process_bucket(con, era, bucket):
    load_bucket(con, era, bucket)
    build_probes(con)
    pf = probe_features(con)
    con.register("pf", pf)
    n_all = len(pf)
    con.execute(f"""
        COPY (
            SELECT * FROM pf
            WHERE kind <> 'taker' OR usd >= 500 OR q_post - q_pre >= 0.02
               OR (nb_6h >= 3 AND q_pre <= 0.5 AND q_pre - q_6h >= 0.01)
               OR (nb_24h >= 3 AND q_pre <= 0.5 AND q_pre - q_24h >= 0.01) OR own_n_6h >= 3
        ) TO '{PROBES_DIR[era]}/b{bucket:02d}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)
    n_kept = con.execute(f"SELECT count(*) FROM read_parquet('{PROBES_DIR[era]}/b{bucket:02d}.parquet')").fetchone()[0]
    con.unregister("pf")
    for name in ("t", "bu", "ep", "pr", "fb1", "fm1"):
        con.execute(f"DROP TABLE IF EXISTS {name}")
    return n_all, n_kept








############################################################
# wallet_features
############################################################
#
# Joins the point-in-time wallet facts (header) onto all
# kept probes of the era, one wallet slice at a time, plus
# the market facts (category, cluster, payoff of the probed
# token, scheduled end, resolution time) →
# cache/probes_<era>.parquet.
#
# Used by:
#   - main (below)
############################################################

def wallet_features(con, era):
    ledger = {kind: f"(SELECT * FROM read_parquet('{LEDGER_DIR}/s={{k}}.parquet') WHERE kind = '{kind}')"
              for kind in ("res", "mo", "lsw")}
    parts = []
    for k in range(N_SLICES):
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE p AS
            SELECT * FROM read_parquet('{PROBES_DIR[era]}/b*.parquet') WHERE wid % {N_SLICES} = {k}
        """)
        con.execute(f"""
            COPY (
                SELECT p.*, p.epoch - w.first_epoch AS age, w.n_markets_eras AS n_markets_life,
                       CASE WHEN p.m_first IS NOT NULL THEN coalesce(f.k + 1, 0) END AS prior,
                       r.cum_n AS res_n, r.cum_s / r.cum_n AS res_mean, r.cum_fills AS res_fills,
                       greatest(r.cum_ss - r.cum_s * r.cum_s / r.cum_n, 0) / nullif(r.cum_n - 1, 0) AS res_var,
                       (r.cum_s / r.cum_n) * sqrt(r.cum_n)
                           / sqrt(coalesce(greatest(r.cum_ss - r.cum_s * r.cum_s / r.cum_n, 0) / nullif(r.cum_n - 1, 0), 0)
                                  + {TAU['res'] ** 2}) AS res_t,
                       o.cum_n AS mo_n, o.cum_s / o.cum_n AS mo_mean, o.cum_fills AS mo_fills,
                       greatest(o.cum_ss - o.cum_s * o.cum_s / o.cum_n, 0) / nullif(o.cum_n - 1, 0) AS mo_var,
                       (o.cum_s / o.cum_n) * sqrt(o.cum_n)
                           / sqrt(coalesce(greatest(o.cum_ss - o.cum_s * o.cum_s / o.cum_n, 0) / nullif(o.cum_n - 1, 0), 0)
                                  + {TAU['mo'] ** 2}) AS mo_t,
                       coalesce(l.cum_n, 0) AS lsw_n
                FROM p
                LEFT JOIN read_parquet('{WALLETS_PATH}') w USING (wid)
                ASOF LEFT JOIN read_parquet('{FIRSTS_PATH}') f ON f.wid = p.wid AND f.first_epoch < p.m_first
                ASOF LEFT JOIN {ledger['res'].format(k=k)} r ON r.wid = p.wid AND r.known < p.epoch
                ASOF LEFT JOIN {ledger['mo'].format(k=k)} o ON o.wid = p.wid AND o.known < p.epoch
                ASOF LEFT JOIN {ledger['lsw'].format(k=k)} l ON l.wid = p.wid AND l.known < p.epoch
            ) TO '{PROBES_DIR[era]}/w{k}.parquet' (FORMAT parquet, COMPRESSION zstd)
        """)
        parts.append(f"{PROBES_DIR[era]}/w{k}.parquet")
        log(f"wallet slice {k}: done")
    con.execute(f"""
        COPY (
            SELECT p.*, m.category, m.neg_risk, m.eid, m.eid_day, m.end_epoch, m.end_src, m.res_epoch,
                   CASE WHEN p.s = 1 THEN m.payoff1 ELSE 1 - m.payoff1 END AS payoff, '{era}' AS era
            FROM read_parquet({parts}) p
            JOIN read_parquet('{MARKETS_PATH}') m USING (mid)
        ) TO '{CACHE}/probes_{era}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)
    # the per-bucket and per-slice parts are scratch now
    if not os.environ.get("INS_KEEP_BUCKETS"):
        shutil.rmtree(PROBES_DIR[era])








############################################################
# main
############################################################
#
# Every bucket of the era → the wallet features → a count
# summary per kind and month.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    era = sys.argv[1]
    con = study_connect()
    out = PROBES_DIR[era]
    if os.path.isdir(out) and not os.environ.get("INS_KEEP_BUCKETS"):
        shutil.rmtree(out)
    os.makedirs(out, exist_ok=True)


    # STEP 1: per bucket — probes and their market features
    # =====================================================
    for b in buckets():
        if os.path.exists(f"{out}/b{b:02d}.parquet"):
            continue
        n_all, n_kept = process_bucket(con, era, b)
        log(f"{era} bucket {b}: {n_all:,} probes, kept {n_kept:,}")


    # STEP 2: wallet features, one wallet slice at a time
    # ===================================================
    wallet_features(con, era)


    # STEP 3: what was built
    # ======================
    summary = con.execute(f"""
        SELECT strftime(to_timestamp(epoch), '%Y-%m') AS month, kind, count(*) AS probes,
               count(*) FILTER (WHERE payoff IS NOT NULL) AS resolved,
               count(*) FILTER (WHERE q_ask_30 IS NOT NULL) AS with_entry_30,
               count(*) FILTER (WHERE res_t IS NOT NULL) AS with_res_score,
               count(*) FILTER (WHERE mo_t IS NOT NULL) AS with_mo_score
        FROM read_parquet('{CACHE}/probes_{era}.parquet') GROUP BY ALL ORDER BY 1, 2
    """).df()
    save(summary, f"probes_summary_{era}", echo=False)
    log(f"{era}: {summary.probes.sum():,} probes written")








if __name__ == "__main__":
    main()
