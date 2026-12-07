############################################################
#  [*] 05_market_pass — one pass over trades_v for all the
#  market-level work: price bars, markouts, counterparties
#
#  The tape is read straight from research_common's trades_v
#  (no second copy on disk) in block-range CHUNKS of ~50M
#  fills cut at parquet row-group boundaries (a block filter
#  prunes row groups; an epoch filter does not). Chunks run
#  NEWEST FIRST, so when chunk c is processed the minute
#  bars of chunk c+1 already exist for its forward window.
#  Per chunk the fills are materialized once (wallet id via
#  the address hash) and reduced to:
#
#    cache/bars/bars_cc     — minute bars from maker fills
#                             (sum p1*tok, sum tok, n); a bar
#                             file lives only until the older
#                             chunk has used it
#    cache/fwd/fwd_cc       — per (mid, minute): VWAP and the
#                             forward prices f_5m / f_1h /
#                             f_1d = VWAP of the LAST bar in
#                             [minute, minute + h] (RANGE
#                             frame over this chunk's bars +
#                             the next chunk's first day)
#    cache/markouts/mo_cc   — per (wid, role, grp, quarter,
#                             post, early): markout sums and
#                             the market-level moments of
#                             each measure (see 06)
#    cache/markouts/curve_cc — per (role, grp, size, price)
#                             markout sums (1/4 of wallets)
#    cache/cp/flow_cc       — maker→taker PnL flows by
#                             (grp, maker archetype, taker
#                             archetype, event)
#
#  Markouts (06_markouts.py analyses them): for a fill at
#  minute m, P_h = win1 when the market is resolved and its
#  trading stopped before t + h, else f_h(m); censored when
#  t + h is past the tape end. mo = long1 * (P_h - p1),
#  dmo = mo * tok. Counterparties (07_counterparty.py): a
#  match is k maker rows + the taker's row in one tx — same
#  market, same second, opposite long1 — so each maker fill
#  is paired with the opposite-side takers of its (market,
#  second), pro-rata by taker tokens when there are several.
#
#  A (wallet, market) that spans chunks gives one market-
#  level observation per chunk (a few days in 2026, months
#  in 2023–24). Resumable per chunk; needs 04's archetypes.
#
#    python3 /research/traders/05_market_pass.py
############################################################


import os
import time


from traders_common import (
    study_connect, log, save, CACHE, MARKETS_PATH, WALLETS_PATH, ARCHETYPES_PATH, CUTOVER_BLOCK, BLOCK_WINDOW,
    SPLIT_EPOCH, TAPE_END, UPDOWN,
)

BARS_DIR = f"{CACHE}/bars"
FWD_DIR = f"{CACHE}/fwd"
MO_DIR = f"{CACHE}/markouts"
CP_DIR = f"{CACHE}/cp"

# target fills per chunk (the materialized chunk is ~40 B
# per fill in memory)
CHUNK_ROWS = 50_000_000

HORIZONS = {"5m": 300, "1h": 3600, "1d": 86400}

# markout measures: the three horizons, the resolution edge
# (res), and two leak-free variants used as formation scores
# in 06 — resk (markets that stopped trading before the
# split) and rese (markets that stopped inside the wallet's
# first week)
MEASURES = ["5m", "1h", "1d", "res", "resk", "rese"]

# a wallet's first EARLY_S seconds on the tape are its
# "early" trades (the fresh-wallet view of informedness)
EARLY_S = 7 * 86400

# trade-size and price buckets of the markout curves, drawn
# on wallets with hash(wid) % CURVE_MOD = 0
SIZE_EDGES = [0, 10, 100, 1000, 10000, 1e12]
PRICE_EDGES = [0, 0.1, 0.3, 0.7, 0.9, 1.01]
CURVE_MOD = 4








############################################################
# chunk_plan
############################################################
#
# Block ranges [lo, hi) covering the V1 tape with ~CHUNK_ROWS
# fills each, cut at the min block of a row group (row
# groups are block-ordered, with small overlaps between
# neighbours — a row always lands in exactly one chunk, a
# straddling row group is merely read twice). A smoke test
# (TRADERS_BLOCKS) gets its window cut in two chunks, so
# the newest-first bar hand-off is exercised.
#
# Used by:
#   - main (below)
############################################################

def chunk_plan(con):
    if BLOCK_WINDOW:
        lo, hi = (int(x) for x in BLOCK_WINDOW.split(","))
        return [(lo, (lo + hi) // 2), ((lo + hi) // 2, hi)]
    rg = con.execute("""
        SELECT row_group_id, TRY_CAST(stats_min_value AS BIGINT) AS lo, row_group_num_rows AS n
        FROM parquet_metadata('/download/users.parquet')
        WHERE path_in_schema = 'block_number'
        ORDER BY lo
    """).df()
    cuts, acc = [0], 0
    for lo, n in zip(rg.lo, rg.n):
        if acc >= CHUNK_ROWS and lo < CUTOVER_BLOCK:
            cuts.append(int(lo))
            acc = 0
        acc += n
    cuts.append(CUTOVER_BLOCK)
    return list(zip(cuts[:-1], cuts[1:]))








############################################################
# load_chunk
############################################################
#
# Materializes one chunk of trades_v as temp table c in the
# compact-tape encoding of 01_build_tape.py (wid, mid, epoch,
# flags, usd, tok, p1), the wallet id found by the 64-bit
# hash of the address (temp table wal); `where` narrows
# the rows (06 loads taker fills only).
#
# Used by:
#   - main (below)
############################################################

def load_chunk(con, lo, hi, where="TRUE"):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE c AS
        SELECT w.wid, t.market_id::INTEGER AS mid, t.epoch::INTEGER AS epoch,
               (  (t.role = 'maker')::INTEGER
                + 2 * (t.direction = 'BUY')::INTEGER
                + 4 * (t.side = 'token1')::INTEGER
                + 8 * (t.long1 = 1)::INTEGER)::UTINYINT AS flags,
               t.usd, t.tok, t.p1
        FROM trades_v t
        JOIN wal w ON w.ah = hash(t.address)
        WHERE t.block >= {lo} AND t.block < {hi} AND {where}
    """)








############################################################
# write_bars_fwd
############################################################
#
# The chunk's minute bars (maker fills only — brief rule 1)
# and its forward prices. The next (newer) chunk's bars up
# to one day past this chunk's last minute join the window;
# a minute split by the chunk boundary is re-aggregated from
# the summed legs, so its VWAP is exact.
#
# Used by:
#   - main (below)
############################################################

def write_bars_fwd(con, i, n_chunks):
    bars = f"{BARS_DIR}/bars_{i:03d}.parquet"
    con.execute(f"""
        COPY (
            SELECT mid, (epoch // 60)::INTEGER AS minute, sum(p1 * tok) AS ptok, sum(tok) AS stok,
                   sum(p1) AS sp1, count(*)::INTEGER AS n
            FROM c
            WHERE is_maker(flags)
            GROUP BY ALL
        ) TO '{bars}' (FORMAT parquet, COMPRESSION zstd)
    """)
    nxt = f"{BARS_DIR}/bars_{i + 1:03d}.parquet"
    union = f"SELECT * FROM read_parquet('{bars}')"
    if i + 1 < n_chunks and os.path.exists(nxt):
        union += (f" UNION ALL SELECT * FROM read_parquet('{nxt}') WHERE minute <= "
                  f"(SELECT max(minute) FROM read_parquet('{bars}')) + 1440")
    fwd = ",\n".join(
        f"last_value(vwap) OVER (PARTITION BY mid ORDER BY minute RANGE BETWEEN CURRENT ROW AND {s // 60} FOLLOWING) AS f_{h}"
        for h, s in HORIZONS.items())
    con.execute(f"""
        COPY (
            WITH u AS (
                SELECT mid, minute, coalesce(sum(ptok) / nullif(sum(stok), 0), sum(sp1) / sum(n)) AS vwap
                FROM ({union})
                GROUP BY mid, minute
            ),
            f AS (SELECT mid, minute, vwap, {fwd} FROM u)
            SELECT * FROM f
            WHERE minute <= (SELECT max(minute) FROM read_parquet('{bars}'))
        ) TO '{FWD_DIR}/fwd_{i:03d}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# fills_sql
############################################################
#
# The chunk's fills joined to their minute's forward prices
# and their market, with every column the markout sums
# need: role, category group, quarter key (year * 10 + q),
# post (after SPLIT_EPOCH) and early (wallet's first week)
# flags, size / price buckets, P_h per horizon (NULL when
# censored), p_res (win1 of resolved markets), p_resk (win1
# only if the market stopped trading before the split) and
# p_rese (only if it stopped inside the wallet's first
# week). `where` narrows the fills.
#
# Used by:
#   - write_markouts (below), 06_markouts.py (bucket_eval)
############################################################

def fills_sql(fwd_file, where="TRUE", extra_join="", extra_cols=""):
    ph = ",\n".join(
        f"""CASE WHEN m.resolved AND t.epoch + {s} > m.last_fill THEN m.win1
                 WHEN t.epoch + {s} <= {TAPE_END} THEN f.f_{h} END AS p_{h}"""
        for h, s in HORIZONS.items())
    size_case = " ".join(f"WHEN t.usd < {hi} THEN {i}" for i, hi in enumerate(SIZE_EDGES[1:]))
    q_case = " ".join(f"WHEN (CASE WHEN long1(t.flags) = 1 THEN t.p1 ELSE 1 - t.p1 END) < {hi} THEN {i}"
                      for i, hi in enumerate(PRICE_EDGES[1:]))
    return f"""
        SELECT t.wid, t.mid, m.eid, is_maker(t.flags) AS maker, long1(t.flags) AS l1, t.tok, t.usd, t.p1,
               CASE WHEN m.category = '{UPDOWN}' THEN 'updown' ELSE 'other' END AS grp,
               (t.epoch < w.first_epoch + {EARLY_S}) AS early,
               (t.epoch >= {SPLIT_EPOCH}) AS post,
               year(DATE '1970-01-01' + (t.epoch // 86400)::INTEGER) * 10
                 + (month(DATE '1970-01-01' + (t.epoch // 86400)::INTEGER) - 1) // 3 + 1 AS qtr,
               CASE {size_case} END AS size_b,
               CASE {q_case} END AS price_b,
               CASE WHEN m.resolved THEN m.win1 END AS p_res,
               CASE WHEN m.resolved AND m.last_fill < {SPLIT_EPOCH} THEN m.win1 END AS p_resk,
               CASE WHEN m.resolved AND m.last_fill < w.first_epoch + {EARLY_S} THEN m.win1 END AS p_rese,
               {extra_cols}
               {ph}
        FROM c t
        JOIN read_parquet('{WALLETS_PATH}') w ON w.wid = t.wid
        JOIN read_parquet('{MARKETS_PATH}') m ON m.mid = t.mid
        JOIN read_parquet('{fwd_file}') f ON f.mid = t.mid AND f.minute = t.epoch // 60
        {extra_join}
        WHERE {where}
    """








############################################################
# sums_sql
############################################################
#
# The markout sums of a measure list: per measure x the
# fill count, $ traded, dollar markout, price-point markout
# and its square.
#
# Used by:
#   - write_markouts (below), 06_markouts.py (bucket_eval)
############################################################

def sums_sql(measures):
    return ",\n".join(
        f"""count(p_{x})::INTEGER AS n_{x},
            coalesce(sum(usd) FILTER (WHERE p_{x} IS NOT NULL), 0) AS usd_{x},
            coalesce(sum(l1 * tok * (p_{x} - p1)), 0) AS dmo_{x},
            coalesce(sum(l1 * (p_{x} - p1)), 0) AS mo_{x},
            coalesce(sum(power(l1 * (p_{x} - p1), 2)), 0) AS mo2_{x}"""
        for x in measures)








############################################################
# write_markouts
############################################################
#
# (a) The per-wallet markout sums of the chunk in two
# levels: fills → (wallet, market) sums → wallet sums plus
# the MARKET-LEVEL moments of every measure: nm_x (markets
# with a value), sm_x / sm2_x (sum and sum of squares of the
# wallet's per-market mean markout). (b) The size × price
# curve sums on a 1-in-CURVE_MOD wallet sample.
#
# Used by:
#   - main (below)
############################################################

def write_markouts(con, i):
    fwd_file = f"{FWD_DIR}/fwd_{i:03d}.parquet"
    resum = ", ".join(f"sum({c}_{x}) AS {c}_{x}" for x in MEASURES for c in ("n", "usd", "dmo", "mo", "mo2"))
    moments = ", ".join(f"count(*) FILTER (WHERE n_{x} > 0)::INTEGER AS nm_{x}, "
                        f"sum(mo_{x} / n_{x}) FILTER (WHERE n_{x} > 0) AS sm_{x}, "
                        f"sum(power(mo_{x} / n_{x}, 2)) FILTER (WHERE n_{x} > 0) AS sm2_{x}" for x in MEASURES)
    con.execute(f"""
        COPY (
            WITH wmk AS (
                SELECT wid, mid, maker, grp, qtr, post, early, count(*)::BIGINT AS n, sum(usd) AS usd,
                       {sums_sql(MEASURES)}
                FROM ({fills_sql(fwd_file)})
                GROUP BY ALL
            )
            SELECT wid, maker, grp, qtr, post, early, sum(n) AS n, sum(usd) AS usd, {resum}, {moments}
            FROM wmk
            GROUP BY ALL
        ) TO '{MO_DIR}/mo_{i:03d}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)
    con.execute(f"""
        COPY (
            SELECT maker, grp, size_b, price_b, count(*)::BIGINT AS n, sum(usd) AS usd,
                   {sums_sql(MEASURES[:4])}
            FROM ({fills_sql(fwd_file, where=f"hash(t.wid) % {CURVE_MOD} = 0")})
            GROUP BY ALL
        ) TO '{MO_DIR}/curve_{i:03d}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# write_flows
############################################################
#
# The chunk's maker fills of resolved markets paired with
# the opposite-side takers of their (market, second) — pro-
# rata by taker tokens (w), exact when one taker — summed
# per (grp, maker archetype, taker archetype, event):
# volume, maker PnL, and the same for exact pairs only. The
# maker earns cash + win1 * tok1 of its row; its taker loses
# it. Drops the chunk table c once its resolved fills are
# extracted. Returns the chunk's coverage and zero-sum
# check.
#
# Used by:
#   - main (below)
############################################################

def write_flows(con, i):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE cr AS
        SELECT t.wid, t.mid, t.epoch, long1(t.flags) AS l1, is_maker(t.flags) AS maker, t.usd, t.tok,
               cash(t.flags, t.usd, t.tok) + m.win1 * tok1(t.flags, t.tok) AS pnl,
               m.eid, m.category = '{UPDOWN}' AS upd
        FROM c t
        JOIN read_parquet('{MARKETS_PATH}') m ON m.mid = t.mid
        WHERE m.resolved
    """)
    # c has served every consumer of the chunk: free it before
    # the flow joins need their memory
    con.execute("DROP TABLE c")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE tk AS
        SELECT mid, epoch, l1, wid AS taker_wid,
               tok / nullif(sum(tok) OVER (PARTITION BY mid, epoch, l1), 0) AS w,
               count(*) OVER (PARTITION BY mid, epoch, l1) AS n_takers
        FROM cr
        WHERE NOT maker
    """)
    con.execute(f"""
        COPY (
            SELECT CASE WHEN mk.upd THEN 'updown' ELSE 'other' END AS grp,
                   ma.archetype AS maker_arch, ta.archetype AS taker_arch, mk.eid,
                   sum(coalesce(tk.w, 1.0 / tk.n_takers) * mk.usd) AS usd,
                   sum(coalesce(tk.w, 1.0 / tk.n_takers) * mk.pnl) AS maker_pnl,
                   sum(mk.usd) FILTER (WHERE tk.n_takers = 1) AS usd_exact,
                   sum(mk.pnl) FILTER (WHERE tk.n_takers = 1) AS maker_pnl_exact,
                   count(*) AS pairs
            FROM cr mk
            JOIN tk ON tk.mid = mk.mid AND tk.epoch = mk.epoch AND tk.l1 = -mk.l1
            JOIN read_parquet('{ARCHETYPES_PATH}') ma ON ma.wid = mk.wid
            JOIN read_parquet('{ARCHETYPES_PATH}') ta ON ta.wid = tk.taker_wid
            WHERE mk.maker
            GROUP BY ALL
        ) TO '{CP_DIR}/flow_{i:03d}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)
    stats = con.execute("""
        WITH tg AS (SELECT mid, epoch, l1, any_value(n_takers) AS n_takers FROM tk GROUP BY ALL),
             x AS (SELECT cr.*, tg.n_takers FROM cr
                   LEFT JOIN tg ON tg.mid = cr.mid AND tg.epoch = cr.epoch AND tg.l1 = -cr.l1)
        SELECT sum(usd) FILTER (WHERE maker) AS maker_usd,
               sum(usd) FILTER (WHERE maker AND n_takers IS NOT NULL) AS paired_usd,
               sum(usd) FILTER (WHERE maker AND n_takers = 1) AS exact_usd,
               sum(pnl) FILTER (WHERE maker) AS maker_pnl,
               sum(pnl) FILTER (WHERE NOT maker) AS taker_pnl
        FROM x
    """).df()
    con.execute("DROP TABLE tk")
    con.execute("DROP TABLE cr")
    return stats








############################################################
# main
############################################################
#
# The chunk loop, newest chunk first (resumable: a chunk
# whose flow file exists is done), then the coverage report
# and the removal of the last bar file.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    for d in (BARS_DIR, FWD_DIR, MO_DIR, CP_DIR):
        os.makedirs(d, exist_ok=True)
    con.execute(f"CREATE TEMP TABLE wal AS SELECT wid, hash(address) AS ah FROM read_parquet('{WALLETS_PATH}')")
    dup = con.execute("SELECT count(*) - count(DISTINCT ah) FROM wal").fetchone()[0]
    assert dup == 0, f"{dup} address hash collisions"
    chunks = chunk_plan(con)
    log(f"{len(chunks)} chunks of ~{CHUNK_ROWS / 1e6:.0f}M fills")


    # STEP 1: every chunk, newest first
    # =================================
    for i in reversed(range(len(chunks))):
        lo, hi = chunks[i]
        if os.path.exists(f"{CP_DIR}/flow_{i:03d}.parquet"):
            continue
        t = time.time()
        load_chunk(con, lo, hi)
        n = con.execute("SELECT count(*) FROM c").fetchone()[0]
        write_bars_fwd(con, i, len(chunks))
        write_markouts(con, i)
        s = write_flows(con, i).assign(chunk=i, lo=lo, hi=hi, fills=n)
        s.to_parquet(f"{CP_DIR}/coverage_{i:03d}.parquet", index=False)
        # the newer chunk's bars have served their only reader
        nxt = f"{BARS_DIR}/bars_{i + 1:03d}.parquet"
        if os.path.exists(nxt):
            os.remove(nxt)
        log(f"chunk {i:3d} blocks [{lo}, {hi}) {n:,} fills in {time.time() - t:.0f}s")


    # STEP 2: coverage / zero-sum report, bar files gone
    # ==================================================
    cov = con.execute(f"SELECT * FROM read_parquet('{CP_DIR}/coverage_*.parquet') ORDER BY chunk").df()
    save(cov, "cp_coverage", echo=False)
    log(f"paired {cov.paired_usd.sum() / cov.maker_usd.sum():.4f}, exact {cov.exact_usd.sum() / cov.maker_usd.sum():.4f} "
        f"of maker $; maker + taker resolved pnl = {cov.maker_pnl.sum() + cov.taker_pnl.sum():,.0f}; "
        f"fills {cov.fills.sum():,}")
    for p in os.listdir(BARS_DIR):
        os.remove(f"{BARS_DIR}/{p}")








if __name__ == "__main__":
    main()
