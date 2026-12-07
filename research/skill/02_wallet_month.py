############################################################
#  [*] 02_wallet_month — the trade-level (wallet, market, month) cache
#
#  The shared wallet_market cache sums a wallet's whole life
#  in a market, which hides WHEN it traded and in which ROLE.
#  The skill study needs both: decision-time outcomes count
#  only fills made after the score date, and the MM-vs-
#  forecaster split needs maker and taker PnL separately.
#  So this pass re-aggregates trades_v into one row per
#  (wid, mid, month) — cache/wmm/<chunk>.parquet — with:
#
#    n, n_mk                 — fills, maker fills
#    usd, usd_mk, usd_buy    — notional (all / maker / BUY)
#    sh, sh_mk               — shares (tok) traded
#    cash, tok1, cash_mk, tok1_mk
#                            — PnL legs, all and maker-only
#                              (taker = all − maker; PnL is
#                              linear in fills so the split
#                              is exact)
#    l_usd, lp_usd           — Σ long1·usd, Σ long1·usd·p1 →
#                              usd-weighted entry edge
#                              Σ long1·(win1−p1)·usd
#    vr                      — Σ tok·p1·(1−p1), null variance
#                              weight of the shares traded
#    zl, zlp                 — Σ long1·tok/√v, Σ long1·tok·p1/√v
#    gl, glp                 — Σ long1·tok/v,  Σ long1·tok·p1/v
#                              (v = p̃(1−p̃), p̃ = p1 clipped to
#                              [0.01, 0.99]): standardized and
#                              log-score-gradient edges
#    shl, pl, ps             — Σ tok and Σ tok·p1 of the long1
#                              fills, Σ tok·p1 of the short1
#                              fills: the net position's entry
#                              VWAP, which splits PnL into the
#                              round-trip gain (fixed at exit)
#                              and the position carried into
#                              resolution
#    lead                    — Σ usd·(t_res − epoch), usd-
#                              seconds before the market's last
#                              trade (how early the money came)
#    t_first, t_last         — first / last fill in the chunk
#
#  Share-weighted edge needs no extra column: Σ long1·tok·p1
#  = −Σ cash exactly, so Σ long1·(win1−p1)·tok = PnL.
#
#  The tape is block-sorted, so each chunk reads only the
#  row groups overlapping its time range (parquet stats).
#  Months over ~110M fills are split into equal day ranges;
#  a (wid, mid, month) can then appear in several chunks —
#  readers always GROUP BY and SUM. Resumable: finished
#  chunks are skipped, a chunk is written to .tmp and
#  renamed only when complete.
############################################################


import math
import os
import time

import pandas as pd
import pyarrow.parquet as pq

from skill_common import study_connect, CACHE, MARKETS_PATH, WMM_DIR, TAPE_END

WALLETS_PATH = f"{CACHE}/wallets.parquet"
MAX_CHUNK_ROWS = 110_000_000








############################################################
# row_group_index
############################################################
#
# (num_rows, min/max block, min/max timestamp) of every row
# group of the raw tape, read from the parquet footer only.
#
# Used by:
#   - plan_chunks (below)
############################################################

def row_group_index():
    meta = pq.ParquetFile("/download/users.parquet").metadata
    names = meta.schema.to_arrow_schema().names
    bi, ti = names.index("block_number"), names.index("timestamp")
    rows = []
    for g in range(meta.num_row_groups):
        rg = meta.row_group(g)
        b, t = rg.column(bi).statistics, rg.column(ti).statistics
        rows.append((rg.num_rows, b.min, b.max, t.min, t.max))
    return pd.DataFrame(rows, columns=["rows", "b_min", "b_max", "t_min", "t_max"])








############################################################
# plan_chunks
############################################################
#
# Calendar months from the tape start to the cutover, each
# with the block range of its overlapping row groups (for
# pruning) and split into equal day ranges when it holds
# more than MAX_CHUNK_ROWS fills.
#
# Used by:
#   - main (below)
############################################################

def plan_chunks(rgi):
    chunks = []
    months = pd.date_range("2022-11-01", "2026-05-01", freq="MS", tz="UTC")
    for a, b in zip(months[:-1], months[1:]):
        t0, t1 = int(a.timestamp()), min(int(b.timestamp()), TAPE_END)
        if t0 >= t1:
            continue
        hit = rgi[(rgi.t_max >= t0) & (rgi.t_min < t1)]
        if hit.empty:
            continue
        parts = max(1, math.ceil(hit.rows.sum() / MAX_CHUNK_ROWS))
        edges = [t0 + (t1 - t0) * i // parts for i in range(parts + 1)]
        for i in range(parts):
            s0, s1 = edges[i], edges[i + 1]
            sub = rgi[(rgi.t_max >= s0) & (rgi.t_min < s1)]
            name = f"{a:%Y-%m}" + (chr(ord("a") + i) if parts > 1 else "")
            chunks.append((name, a.year * 100 + a.month, s0, s1, int(sub.b_min.min()), int(sub.b_max.max()), int(sub.rows.sum())))
    return chunks








############################################################
# build_chunk
############################################################
#
# One chunk: trades_v fills in [t0, t1) (block-pruned),
# aggregated per (address, condition_id) FIRST and only
# then keyed to the dense wid / mid (joining the aggregate,
# not every fill). Per-fill flags (maker, BUY, long1) and
# the clipped price are computed once and summed branch-
# free: 2× faster than FILTER clauses and repeated clips on
# a benchmark month (2024-08), with identical output.
# `lead` is Σusd·t_res − Σusd·epoch (same value, one pass).
# Markets missing from the market table cannot occur (it is
# built from the same tape), so the inner joins drop
# nothing.
#
# Used by:
#   - main (below)
############################################################

def build_chunk(con, name, month, t0, t1, b0, b1):
    out = f"{WMM_DIR}/{name}.parquet"
    con.execute(f"""
        COPY (
            WITH s AS (
                SELECT t.address, t.condition_id, t.epoch, t.usd, t.tok, t.cash, t.tok1, t.long1, t.p1,
                       (t.role = 'maker')::DOUBLE AS mk, (t.direction = 'BUY')::DOUBLE AS buy,
                       (t.long1 = 1)::DOUBLE AS lg, least(greatest(t.p1, 0.01), 0.99) AS pc
                FROM trades_v t
                WHERE t.block BETWEEN {b0} AND {b1} AND t.epoch >= {t0} AND t.epoch < {t1}
            ),
            g AS (
                SELECT address, condition_id,
                       count(*)::INTEGER AS n, sum(mk)::INTEGER AS n_mk,
                       sum(usd) AS usd, sum(mk * usd) AS usd_mk, sum(buy * usd) AS usd_buy,
                       sum(tok) AS sh, sum(mk * tok) AS sh_mk,
                       sum(cash) AS cash, sum(tok1) AS tok1, sum(mk * cash) AS cash_mk, sum(mk * tok1) AS tok1_mk,
                       sum(long1 * usd) AS l_usd, sum(long1 * usd * p1) AS lp_usd,
                       sum(tok * p1 * (1 - p1))::FLOAT AS vr,
                       sum(long1 * tok / sqrt(pc * (1 - pc)))::FLOAT AS zl,
                       sum(long1 * tok * p1 / sqrt(pc * (1 - pc)))::FLOAT AS zlp,
                       sum(long1 * tok / (pc * (1 - pc)))::FLOAT AS gl,
                       sum(long1 * tok * p1 / (pc * (1 - pc)))::FLOAT AS glp,
                       sum(lg * tok) AS shl, sum(lg * tok * p1) AS pl, sum((1 - lg) * tok * p1) AS ps,
                       sum(usd * epoch) AS ue,
                       min(epoch) AS t_first, max(epoch) AS t_last
                FROM s GROUP BY 1, 2
            )
            SELECT w.wid, k.mid, {month}::INTEGER AS month, n, n_mk, usd, usd_mk, usd_buy, sh, sh_mk,
                   cash, tok1, cash_mk, tok1_mk, l_usd, lp_usd, vr, zl, zlp, gl, glp, shl, pl, ps,
                   (usd * k.t_res - ue)::FLOAT AS lead, t_first, t_last
            FROM g
            JOIN wallets w ON w.address = g.address
            JOIN mk k ON k.condition_id = g.condition_id
        ) TO '{out}.tmp' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 1000000)
    """)
    os.replace(f"{out}.tmp", out)








############################################################
# main
############################################################
#
# Plans the chunks and builds the missing ones, oldest
# first, printing rows and timing per chunk.
#
# Used by:
#   - manual runs (step 2 of the pipeline; ~1h, resumable)
############################################################

def main():
    os.makedirs(WMM_DIR, exist_ok=True)
    con = study_connect()
    con.execute(f"CREATE TEMP TABLE wallets AS SELECT wid, address FROM read_parquet('{WALLETS_PATH}')")
    con.execute(f"CREATE TEMP TABLE mk AS SELECT mid, condition_id, t_res FROM read_parquet('{MARKETS_PATH}')")

    chunks = plan_chunks(row_group_index())
    print(f"{len(chunks)} chunks, {sum(c[6] for c in chunks) / 1e6:.0f}M tape rows in their row groups")
    t = time.time()
    for name, month, t0, t1, b0, b1, rows in chunks:
        if os.path.exists(f"{WMM_DIR}/{name}.parquet"):
            continue
        s = time.time()
        build_chunk(con, name, month, t0, t1, b0, b1)
        n = con.execute(f"SELECT count(*) FROM read_parquet('{WMM_DIR}/{name}.parquet')").fetchone()[0]
        print(f"{name}: ~{rows / 1e6:.1f}M fills → {n / 1e6:.2f}M rows [{time.time() - s:.0f}s, total {time.time() - t:.0f}s]", flush=True)








if __name__ == "__main__":
    main()
