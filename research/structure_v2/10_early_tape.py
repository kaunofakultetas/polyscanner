############################################################
#  [*] structure_v2/10_early_tape — Q3 snapshots in a market's
#      first week
#
#  For every non-up/down market whose FIRST fill is in the
#  era (a market that started in V1 and kept trading in V2
#  is a V1 market), prices at anchors measured from its
#  first maker fill t0 — knowable in real time, since the
#  first trade is public:
#
#    A10m, A1h, A6h, A24h, A3d, A7d  (t = t0 + h)
#
#  Per (market, anchor), all from the compact tape:
#    p_open  — maker VWAP of the first 10 minutes [t0, t0+600)
#    p_first — the first second's VWAP
#    ask / bid — last ask fill and last bid fill strictly
#              before t (time, VWAP): pit mid = (ask + bid)/2
#              when both are inside the window
#    vwap_w  — maker VWAP over [t - w, t), w = min(h, 1 h)
#    last    — last fill (either side) before t
#    nask / nbid — the NEXT ask / bid fill at or after t +
#              ACT_S (the delayed execution of a rule acting
#              at t): time, VWAP, size
#    cum_usd / cum_fills — maker USD and fills before t (the
#              ex-ante liquidity)
#  Cumulative sums + ASOF joins keep every lookup O(n log n)
#  per bucket. A second whose rounded token amount is 0 (dust)
#  is priced at its exact extreme fill price (hi_a / lo_b).
#
#  Output: cache/early_<era>.parquet (one row per market ×
#  anchor; 11_early.py adds outcomes and filters).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/10_early_tape.py v1
############################################################


import os
import shutil
import sys
import time

from structure_lib import CACHE, MARKETS_PATH, N_BUCKETS, log, open_con, tape_dir

ANCHORS = {"A10m": 600, "A1h": 3600, "A6h": 21600, "A24h": 86400, "A3d": 259200, "A7d": 604800}
OPEN_S = 600
ACT_S = 30
NEXT_WAIT_S = 3600
WINDOW_S = 3600








############################################################
# bucket_snapshots
############################################################
#
# One tape bucket → its (market, anchor) rows. `mk` holds
# the era's new markets with t0; the tape gets running sums
# (DOUBLE) so window VWAPs and pre-t volume are differences
# of two ASOF lookups.
#
# Used by:
#   - main (below)
############################################################

def bucket_snapshots(con, era, k, out):
    anchors = " UNION ALL ".join(f"SELECT '{a}' AS anchor, {h} AS h" for a, h in ANCHORS.items())
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE tb AS
        SELECT mkt, epoch::BIGINT AS epoch, n_a, tok_a::DOUBLE AS tok_a, pt_a::DOUBLE AS pt_a, hi_a::DOUBLE AS hi_a,
               n_b, tok_b::DOUBLE AS tok_b, pt_b::DOUBLE AS pt_b, lo_b::DOUBLE AS lo_b,
               sum(pt_a::DOUBLE + pt_b::DOUBLE) OVER w AS cpt, sum(tok_a::DOUBLE + tok_b::DOUBLE) OVER w AS ctok,
               sum(usd::DOUBLE) OVER w AS cusd, sum(n_a + n_b) OVER w AS cn
        FROM read_parquet('{tape_dir(era)}/b={k:02d}.parquet')
        WHERE mkt IN (SELECT mkt FROM mk)
        WINDOW w AS (PARTITION BY mkt ORDER BY epoch ROWS UNBOUNDED PRECEDING)
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE an AS
        SELECT m.mkt, a.anchor, a.h, m.t0, m.t0 + a.h AS t, m.t0 + a.h - least(a.h, 3600) AS tw, m.t0 + 600 AS t_open
        FROM mk m CROSS JOIN (""" + anchors + """) a
        WHERE m.mkt IN (SELECT DISTINCT mkt FROM tb)
    """)
    con.execute(f"""
        COPY (
            WITH asks AS (SELECT mkt, epoch, coalesce(pt_a / nullif(tok_a, 0), hi_a) AS p, tok_a AS sz FROM tb WHERE n_a > 0),
                 bids AS (SELECT mkt, epoch, coalesce(pt_b / nullif(tok_b, 0), lo_b) AS p, tok_b AS sz FROM tb WHERE n_b > 0),
                 cum AS (SELECT mkt, epoch, cpt, ctok, cusd, cn,
                                coalesce((pt_a + pt_b) / nullif(tok_a + tok_b, 0), hi_a, lo_b) AS p FROM tb),
                 first AS (SELECT mkt, arg_min(coalesce((pt_a + pt_b) / nullif(tok_a + tok_b, 0), hi_a, lo_b), epoch) AS p_first
                           FROM tb GROUP BY 1)
            SELECT an.mkt, an.anchor, an.h, an.t,
                   co.cpt / nullif(co.ctok, 0) AS p_open, f.p_first,
                   la.epoch AS ask_t, la.p AS ask_p, lb.epoch AS bid_t, lb.p AS bid_p,
                   (ct.cpt - coalesce(cw.cpt, 0)) / nullif(ct.ctok - coalesce(cw.ctok, 0), 0) AS vwap_w,
                   ct.epoch AS last_t, ct.p AS last_p, ct.cusd AS cum_usd, ct.cn AS cum_fills,
                   na.epoch AS nask_t, na.p AS nask_p, na.sz AS nask_sz,
                   nb.epoch AS nbid_t, nb.p AS nbid_p, nb.sz AS nbid_sz
            FROM an
            LEFT JOIN first f USING (mkt)
            ASOF LEFT JOIN cum co ON an.mkt = co.mkt AND an.t_open > co.epoch
            ASOF LEFT JOIN cum ct ON an.mkt = ct.mkt AND an.t > ct.epoch
            ASOF LEFT JOIN cum cw ON an.mkt = cw.mkt AND an.tw > cw.epoch
            ASOF LEFT JOIN asks la ON an.mkt = la.mkt AND an.t > la.epoch
            ASOF LEFT JOIN bids lb ON an.mkt = lb.mkt AND an.t > lb.epoch
            ASOF LEFT JOIN asks na ON an.mkt = na.mkt AND an.t + {ACT_S} <= na.epoch
            ASOF LEFT JOIN bids nb ON an.mkt = nb.mkt AND an.t + {ACT_S} <= nb.epoch
        ) TO '{out}/b={k:02d}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# main
############################################################
#
# The era's new markets, then bucket by bucket into a
# scratch folder, merged into cache/early_<era>.parquet.
# The NEXT fills are kept only within NEXT_WAIT_S of t + ACT
# (later ones are not an execution of a rule acting at t).
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    era = sys.argv[1]
    con = open_con()
    t = time.time()
    other = f"{CACHE}/tape_stats_{'v1' if era == 'v2' else 'v2'}.parquet"
    prior = f"AND mkt NOT IN (SELECT mkt FROM read_parquet('{other}'))" if era == "v2" and os.path.exists(other) else ""
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE mk AS
        SELECT s.mkt, s.t0 FROM read_parquet('{CACHE}/tape_stats_{era}.parquet') s
        JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE NOT m.ud {prior}
    """)
    log(f"{era}: {con.execute('SELECT count(*) FROM mk').fetchone()[0]:,} new markets")
    out = f"{CACHE}/early_{era}_parts"
    os.makedirs(out, exist_ok=True)
    for k in range(N_BUCKETS):
        if not os.path.exists(f"{out}/b={k:02d}.parquet"):
            bucket_snapshots(con, era, k, out)
    path = f"{CACHE}/early_{era}.parquet"
    con.execute(f"""
        COPY (
            SELECT * REPLACE (
                CASE WHEN nask_t <= t + {ACT_S + NEXT_WAIT_S} THEN nask_t END AS nask_t,
                CASE WHEN nask_t <= t + {ACT_S + NEXT_WAIT_S} THEN nask_p END AS nask_p,
                CASE WHEN nask_t <= t + {ACT_S + NEXT_WAIT_S} THEN nask_sz END AS nask_sz,
                CASE WHEN nbid_t <= t + {ACT_S + NEXT_WAIT_S} THEN nbid_t END AS nbid_t,
                CASE WHEN nbid_t <= t + {ACT_S + NEXT_WAIT_S} THEN nbid_p END AS nbid_p,
                CASE WHEN nbid_t <= t + {ACT_S + NEXT_WAIT_S} THEN nbid_sz END AS nbid_sz)
            FROM read_parquet('{out}/*.parquet')
        ) TO '{path}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{path}.part", path)
    shutil.rmtree(out)
    n = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
    log(f"{era}: {n:,} market-anchor rows ({time.time() - t:.0f}s)")








if __name__ == "__main__":
    main()
