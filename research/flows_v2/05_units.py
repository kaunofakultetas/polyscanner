############################################################
#  [*] 05_units — the skill units of every wallet, V1 + V2
#      to 2026-06-30
#
#  The production skill t-score (django/analytics/skill.py)
#  scores a holder by its resolved positions grouped into
#  clusters that resolve together. Entities are scored the
#  same way with their members' positions pooled per
#  cluster, so the building block is one row per (wallet,
#  universe, cluster) — never per wallet — split by WHEN the
#  market's resolution became known, so every skill
#  snapshot is a plain sum without lookahead:
#
#    kbin 0  known before the V2 switch (2026-04-28 11:50)
#    kbin 1  known in [switch, 2026-06-01)
#    kbin 2  known in [06-01, 07-01)
#
#  A market's resolution is "known" at its exact chain
#  resolution time (markets_v2, from 2026-04-02), else at
#  its last fill (the skill study's proxy for the V1 era).
#  Positions in markets known later are not units yet.
#
#    cache/markets.parquet — per market: mid (insiders_v2's
#        id, so its probes join), universe, the production
#        cluster (event, else neg-risk market, else the
#        market; up/down: the window's end minute), win1
#        (0 / 1 payouts only, as production), known_epoch,
#        kbin, the insiders_v2 event cluster eid
#    cache/v2pos/f<fbin>_s<k>.parquet — V2 fills of the
#        design period per (wallet, market, fbin), fbin 0 =
#        before 06-01, 1 = June, wallet slice k: cash net of the fee, tok1, $, the
#        token-weighted p1 sums of each side, maker $
#    cache/units/s=<k>.parquet — per (wid, uni, cid), wallet
#        slice k = wid % 4: p0..p2, u0..u2, vp0..vp2 (PnL,
#        turnover, fair-price variance of the positions
#        known in kbin j) — V1 from the shared wallet_market
#        cache, V2 from v2pos
#    cache/next_design.parquet — per (wid, uni, cid) the
#        June fills' PnL (net of fees) and turnover in
#        markets resolved by 07-10 16:00: the design
#        "next period" of the June-1 skill snapshot
#    cache/wallet_design.parquet — per wallet, its design-
#        period V2 turnover, maker turnover, fees and the
#        PnL of its resolved fills (03, 04)
#
#  vp = tok1² · p_net · (1 − p_net) per position, p_net the
#  entry VWAP (p1) of the side held, clipped to [0, 1]; a
#  market traded in both eras takes the V2 side's VWAP when
#  it has one (wallet_market keeps no per-side token counts
#  to blend with) — it only floors the variance.
#
#  Nothing here reads a fill of 2026-07-01 or later.
#
#    python3 /research/flows_v2/05_units.py
############################################################


import os
import shutil

from flows_common import (
    study_connect, log, save, CACHE, MARKETS_PATH, UNITS_DIR, V2POS_DIR, INS_MARKETS, SNAPSHOTS, DESIGN_MID,
    DESIGN_START, DESIGN_END, DESIGN_RES_EDGE, UPDOWN, research_common,
)

WALLET_MARKET = research_common.WALLET_MARKET_PATH
NEXT_DESIGN_PATH = f"{CACHE}/next_design.parquet"
WALLET_DESIGN_PATH = f"{CACHE}/wallet_design.parquet"
N_SLICES = 4








############################################################
# build_markets
############################################################
#
# The market table of the header from insiders_v2's market
# table (payoff, category, chain resolution time, last
# fill, event cluster) and the two market lists (the
# production cluster keys). A resolved market with neither
# a chain resolution time nor a production last fill takes
# its last fill on the V1 tape (wallet_market).
#
# Used by:
#   - main (below)
############################################################

def build_markets(con):
    s0, s1, s2 = SNAPSHOTS
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE mk0 AS
        WITH v1 AS (SELECT condition_id, any_value(event_id)::VARCHAR AS e1 FROM markets_v GROUP BY 1),
             v2 AS (SELECT condition_id, nullif(event_id, '') AS e2, nullif(neg_risk_market_id, '') AS nrm,
                           updown_end, end_date, last_at
                    FROM markets_v2)
        SELECT m.mid, m.condition_id, m.category, (m.category = '{UPDOWN}')::INTEGER AS uni,
               CASE WHEN m.payoff1 IN (0, 1) THEN m.payoff1 END AS win1, m.payoff1,
               coalesce(m.res_epoch, m.last_epoch) AS known_epoch, m.res_epoch, m.eid, m.eid_day,
               hash(CASE WHEN m.category = '{UPDOWN}'
                         THEN 'u:' || coalesce(strftime(date_trunc('minute', coalesce(v2.updown_end, v2.end_date, v2.last_at)),
                                                        '%Y-%m-%d %H:%M'), m.condition_id)
                         ELSE coalesce('e:' || coalesce(v2.e2, nullif(v1.e1, '')), 'n:' || v2.nrm, 'c:' || m.condition_id)
                    END) AS cid
        FROM read_parquet('{INS_MARKETS}') m
        LEFT JOIN v1 USING (condition_id)
        LEFT JOIN v2 USING (condition_id)
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wm_last AS
        SELECT condition_id, max(last_epoch) AS last_v1
        FROM read_parquet('{WALLET_MARKET}')
        WHERE condition_id IN (SELECT condition_id FROM mk0 WHERE win1 IS NOT NULL AND known_epoch IS NULL)
        GROUP BY 1
    """)
    con.execute(f"""
        COPY (
            SELECT mk0.* REPLACE (coalesce(mk0.known_epoch, w.last_v1) AS known_epoch),
                   CASE WHEN coalesce(mk0.known_epoch, w.last_v1) < {s0} THEN 0
                        WHEN coalesce(mk0.known_epoch, w.last_v1) < {s1} THEN 1
                        WHEN coalesce(mk0.known_epoch, w.last_v1) < {s2} THEN 2 ELSE 3 END AS kbin
            FROM mk0 LEFT JOIN wm_last w USING (condition_id)
        ) TO '{MARKETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)
    con.execute(f"CREATE OR REPLACE TEMP TABLE mk AS SELECT * FROM read_parquet('{MARKETS_PATH}')")








############################################################
# build_v2pos
############################################################
#
# The pass over the V2 tape of the design period: per
# (wallet, market, fbin) the position sums of the header,
# one fbin × wallet slice at a time (the whole period at
# once is ~10^8 groups and outgrows the spill cap), each
# part written whole under a .tmp name and skipped when
# present. cash is net of the fee each fill paid (fee_cash
# — V2 charges the fee in pUSD both ways).
#
# Used by:
#   - main (below)
############################################################

def build_v2pos(con):
    os.makedirs(V2POS_DIR, exist_ok=True)
    for fbin, (lo, hi) in enumerate(((DESIGN_START, DESIGN_MID), (DESIGN_MID, DESIGN_END))):
        for k in range(N_SLICES):
            path = f"{V2POS_DIR}/f{fbin}_s{k}.parquet"
            if os.path.exists(path):
                continue
            log(f"V2 positions: fbin {fbin}, wallet slice {k}")
            con.execute(f"""
                COPY (
                    SELECT hash(t.address) AS wid, m.mid, {fbin} AS fbin,
                           sum(t.cash + t.fee_cash) AS cash, sum(t.tok1) AS tok1, sum(t.usd) AS usd,
                           sum(t.tok) FILTER (WHERE t.long1 = 1) AS tok_l,
                           sum(t.tok * t.p1) FILTER (WHERE t.long1 = 1) AS ptok_l,
                           sum(t.tok) FILTER (WHERE t.long1 = -1) AS tok_s,
                           sum(t.tok * t.p1) FILTER (WHERE t.long1 = -1) AS ptok_s,
                           coalesce(sum(t.usd) FILTER (WHERE t.role = 'maker'), 0) AS usd_mk, sum(t.fee) AS fee,
                           count(*)::INTEGER AS fills
                    FROM trades_v2 t JOIN mk m USING (condition_id)
                    WHERE t.epoch >= {lo} AND t.epoch < {hi} AND hash(t.address) % {N_SLICES} = {k}
                    GROUP BY 1, 2, 3
                ) TO '{path}.tmp' (FORMAT parquet, COMPRESSION zstd)
            """)
            os.replace(f"{path}.tmp", path)








############################################################
# build_units
############################################################
#
# One wallet slice of the units table: the V1 positions
# (wallet_market, one row per wallet × market already) and
# the V2 ones (v2pos, both fbins) of resolved markets known
# before 07-01, joined per (wallet, market), then summed per
# (wallet, universe, cluster) with one column set per kbin.
#
# Used by:
#   - main (below)
############################################################

def build_units(con, k):
    path = f"{UNITS_DIR}/s={k}.parquet"
    # FLOAT on disk (the table is ~10^8 units): readers widen
    # to float64 before any variance arithmetic
    by_kbin = lambda expr, name: ", ".join(
        f"coalesce(sum({expr}) FILTER (WHERE m.kbin = {j}), 0)::FLOAT AS {name}{j}" for j in range(3))
    con.execute(f"""
        COPY (
            WITH v1 AS (
                SELECT hash(w.address) AS wid, m.mid, w.cash, w.tok1, w.usd_vol AS usd,
                       w.vwap_long1 AS pl, w.vwap_short1 AS ps
                FROM read_parquet('{WALLET_MARKET}') w JOIN mk m USING (condition_id)
                WHERE m.win1 IS NOT NULL AND m.kbin <= 2 AND hash(w.address) % {N_SLICES} = {k}
            ), v2 AS (
                SELECT v.wid, v.mid, sum(v.cash) AS cash, sum(v.tok1) AS tok1, sum(v.usd) AS usd,
                       sum(v.ptok_l) / nullif(sum(v.tok_l), 0) AS pl, sum(v.ptok_s) / nullif(sum(v.tok_s), 0) AS ps
                FROM read_parquet('{V2POS_DIR}/f*_s{k}.parquet') v JOIN mk m USING (mid)
                WHERE m.win1 IS NOT NULL AND m.kbin <= 2
                GROUP BY 1, 2
            ), pos AS (
                SELECT coalesce(a.wid, b.wid) AS wid, coalesce(a.mid, b.mid) AS mid,
                       coalesce(a.cash, 0) + coalesce(b.cash, 0) AS cash,
                       coalesce(a.tok1, 0) + coalesce(b.tok1, 0) AS tok1,
                       coalesce(a.usd, 0) + coalesce(b.usd, 0) AS usd,
                       coalesce(b.pl, a.pl) AS pl, coalesce(b.ps, a.ps) AS ps
                FROM v1 a FULL OUTER JOIN v2 b ON a.wid = b.wid AND a.mid = b.mid
            ), pos2 AS (
                SELECT *, least(greatest(coalesce(CASE WHEN tok1 > 0 THEN pl ELSE ps END, 0.5), 0), 1) AS p_net FROM pos
            )
            SELECT p.wid, m.uni, m.cid,
                   {by_kbin("p.cash + m.win1 * p.tok1", "p")}, {by_kbin("p.usd", "u")},
                   {by_kbin("p.tok1 * p.tok1 * p.p_net * (1 - p.p_net)", "vp")},
                   count(*)::INTEGER AS n_mkts
            FROM pos2 p JOIN mk m USING (mid)
            GROUP BY 1, 2, 3
        ) TO '{path}.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{path}.tmp", path)








############################################################
# build_next_design
############################################################
#
# The design "next period": per (wallet, universe, cluster)
# the PnL (net of fees) and turnover of the fills made in
# June (fbin 1), in 0 / 1 markets resolved by 07-10 16:00 —
# what the June-1 skill snapshot is judged on (the test's
# analogue: fills of 07-01 → 10-01, resolved by 10-10).
#
# Used by:
#   - main (below)
############################################################

def build_next_design(con):
    con.execute(f"""
        COPY (
            SELECT v.wid, m.uni, m.cid, any_value(m.eid) AS eid, sum(v.cash + m.win1 * v.tok1) AS pnl, sum(v.usd) AS usd,
                   sum(v.usd_mk) AS usd_mk, sum(v.fee) AS fee, count(*)::INTEGER AS n_mkts
            FROM read_parquet('{V2POS_DIR}/*.parquet') v JOIN mk m USING (mid)
            WHERE v.fbin = 1 AND m.win1 IS NOT NULL AND m.known_epoch <= {DESIGN_RES_EDGE}
            GROUP BY 1, 2, 3
        ) TO '{NEXT_DESIGN_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# build_wallet_design
############################################################
#
# Per wallet, its design-period V2 fills: turnover, maker
# turnover, fees, and the PnL (net of fees) and turnover of
# the fills in 0 / 1 markets resolved by 07-10 —
# cache/wallet_design.parquet, what 03 and 04 split by
# entity class (so they never need the V2 position parts).
#
# Used by:
#   - main (below)
############################################################

def build_wallet_design(con):
    con.execute(f"""
        COPY (
            SELECT v.wid, sum(v.usd) AS usd, sum(v.usd_mk) AS usd_mk, sum(v.fee) AS fee,
                   sum(v.cash + m.win1 * v.tok1) FILTER (WHERE m.win1 IS NOT NULL AND m.known_epoch <= {DESIGN_RES_EDGE})
                       AS pnl,
                   sum(v.usd) FILTER (WHERE m.win1 IS NOT NULL AND m.known_epoch <= {DESIGN_RES_EDGE}) AS usd_res
            FROM read_parquet('{V2POS_DIR}/*.parquet') v JOIN mk m USING (mid)
            GROUP BY 1
        ) TO '{WALLET_DESIGN_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# main
############################################################
#
# Markets → V2 positions → units per wallet slice → the
# design next period → a coverage summary.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()


    # STEP 1: the market table
    # ========================
    log("market table")
    build_markets(con)


    # STEP 2: the V2 positions of the design period
    # =============================================
    build_v2pos(con)


    # STEP 3: the units, one wallet slice at a time
    # =============================================
    if os.path.isdir(UNITS_DIR) and len(os.listdir(UNITS_DIR)) < N_SLICES:
        shutil.rmtree(UNITS_DIR)
    os.makedirs(UNITS_DIR, exist_ok=True)
    for k in range(N_SLICES):
        if not os.path.exists(f"{UNITS_DIR}/s={k}.parquet"):
            log(f"units slice {k}")
            build_units(con, k)


    # STEP 4: the design next period and the per-wallet
    # design totals
    # =================================================
    log("design next period, wallet design totals")
    build_next_design(con)
    build_wallet_design(con)


    # STEP 5: what was built
    # ======================
    summary = con.execute(f"""
        SELECT uni, count(*) AS units, count(DISTINCT wid) AS wallets,
               count(*) FILTER (WHERE u0 > 0) AS units_k0, count(*) FILTER (WHERE u1 > 0) AS units_k1,
               count(*) FILTER (WHERE u2 > 0) AS units_k2, sum(u0 + u1 + u2) AS usd, sum(p0 + p1 + p2) AS pnl,
               sum(n_mkts) AS positions
        FROM read_parquet('{UNITS_DIR}/*.parquet') GROUP BY 1 ORDER BY 1
    """).df()
    save(summary, "units_summary")
    nx = con.execute(f"""
        SELECT uni, count(*) AS units, count(DISTINCT wid) AS wallets, sum(usd) AS usd, sum(pnl) AS pnl, sum(fee) AS fee
        FROM read_parquet('{NEXT_DESIGN_PATH}') GROUP BY 1 ORDER BY 1
    """).df()
    save(nx, "units_next_design_summary")
    mk = con.execute("""
        SELECT uni, kbin, count(*) AS markets, count(*) FILTER (WHERE win1 IS NOT NULL) AS resolved01,
               count(*) FILTER (WHERE res_epoch IS NOT NULL) AS chain_time
        FROM mk GROUP BY ALL ORDER BY ALL
    """).df()
    save(mk, "units_markets_summary")








if __name__ == "__main__":
    main()
