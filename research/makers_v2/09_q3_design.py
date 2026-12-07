############################################################
#  [*] 09_q3_design — Q3: the systematic maker, by segment
#
#  What a maker that is filled like the fills that happened
#  (the selection assumption: a new maker gets the same mix
#  of fills as the incumbents — queue position could make it
#  better or worse) earns per $, on the design windows only:
#
#    segments    universe (each category, the non-updown
#                pool "main"; up/down per window and pooled)
#                × price: one-sided q bucket (the token the
#                maker ends up long), a two-sided band (both
#                sides of a market priced in that favorite
#                band — what a two-sided quoter holds), or
#                all × one ex-ante filter: time to the
#                scheduled end, market age, prior-24h
#                liquidity, the side (token1 / token2); or
#                (cube B) fill size, activity gap, the prior
#                minute's move
#    per cell    net resolution return per $ (event-
#                clustered, null-floored CI), +1h realized
#                spread, effective half-spread, maker $ per
#                day (up/down × UD_SAMPLE), per-event spread
#                of returns, days to resolution per $, return
#                per $-day, inventory ratio Σ|net tokens| /
#                Σ tokens per event
#
#  Selection (fixed BEFORE this scan was first run; the
#  rules it picks are frozen into 10_test.py's header):
#
#    1. pooled design rr_net 95% CI lower bound > 0 with
#       ≥ 100 events
#    2. rr_net > 0 in every era (V1a, V1b, V2d) that has
#       ≥ 30 events, and V2d must have ≥ 30
#    3. +1h realized spread > 0, pooled and in V2d
#    4. V2d capacity ≥ $1,000 of maker position per day
#    then by pooled t (rr_net / se), at most one rule per
#    (universe, price) and two per universe, K ≤ 8.
#
#    results/q3_segments.csv (two-sided bands and q buckets,
#    no filter — the Q3 expectation table), q3_scan.csv
#    (every cell), q3_candidates.csv, q3_selected.csv
#
#    python3 /research/makers_v2/09_q3_design.py
############################################################


import numpy as np
import pandas as pd

from makers_common import study_connect, log, save, CUTOVER_EPOCH, DESIGN_END, UD_SAMPLE, Q_LABELS
from report_lib import register_cubes, cell_moments, moment_stats

DESIGN = [("v1", "design"), ("v2", "design")]

# two-sided favorite bands: band → the q buckets of both
# sides (long the favorite at q, long the underdog at 1 − q)
BANDS = {"b.50-.65": [4, 5], "b.65-.80": [3, 6], "b.80-.90": [2, 7], "b.90-.95": [1, 8], "b>=.95": [0, 9, 10]}

# the scan's filter dimensions per cube
FILTERS_A = ["none", "tte_b", "age_b", "liq_b", "l1"]
FILTERS_B = ["size_b", "gap_b", "mv_b"]

RATIOS_SCAN = ["rr_net", "rs_h1", "es", "rr"]

# the cube sums the scan's ratios need
SCAN_SUMS = ["n", "usd", "usd_raw", "tok", "fee", "e_tok", "r_dd", "r_tok", "r_ntok", "r_tokp", "r_rs", "r_fee",
             "r_usd", "h1_rs", "h1_usd", "e_es", "e_usd"]

# segment labels in SQL: the q bucket, the two-sided band,
# the pool of a category
QLABEL_SQL = "CASE qb " + " ".join(f"WHEN {i} THEN 'q{lab}'" for i, lab in enumerate(Q_LABELS)) + " END"
BAND_SQL = "CASE " + " ".join(f"WHEN qb IN ({', '.join(map(str, qs))}) THEN '{b}'" for b, qs in BANDS.items()) + " END"
POOL_SQL = "CASE WHEN cat LIKE 'ud_%' THEN 'updown' ELSE 'main' END"

V2D_DAYS = (DESIGN_END - CUTOVER_EPOCH) / 86400

# the selection bar (see header)
MIN_EVENTS, MIN_ERA_EVENTS, MIN_V2D_PER_DAY, K_MAX = 100, 30, 1000, 8








############################################################
# materialize
############################################################
#
# Temp tables base_a / base_b: the design cubes summed over
# the dimensions the scan never filters on (month, the ex
# post time to resolution), keeping only the sums its
# ratios need — every scan pass then reads memory, not the
# parquet.
#
# Used by:
#   - main (below)
############################################################

def materialize(con):
    sums = ", ".join(f"sum({c}) AS {c}" for c in SCAN_SUMS)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE base_a AS
        SELECT era, cat, qb, l1, tte_b, age_b, liq_b, eid, {sums} FROM ca GROUP BY ALL
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE base_b AS
        SELECT era, cat, qb, dim, val, eid, {sums} FROM cb GROUP BY ALL
    """)








############################################################
# pieces_sql
############################################################
#
# The scan relations of one filter dimension, one per
# (universe view, price view, era view): every base row with
# its universe (its category, or its pool), its price (its q
# bucket, its two-sided band, or all), its era (its own, or
# the pooled 'design') and the filter value as fval ('all'
# for none). Split so each aggregation stays small (the one
# 12-way union ran out of memory).
#
# Used by:
#   - scan (below)
############################################################

def pieces_sql(dim):
    table, fcol, where = "base_a", "'all'", "TRUE"
    if dim in FILTERS_A and dim != "none":
        fcol = f"{dim}::VARCHAR"
    if dim in FILTERS_B:
        table, fcol, where = "base_b", "val::VARCHAR", f"dim = '{dim[:-2]}'"
    cols = ", ".join(SCAN_SUMS)
    for uni in ("cat", POOL_SQL):
        for price in (QLABEL_SQL, BAND_SQL, "'all'"):
            for era in ("era", "'design'"):
                yield (f"(SELECT {era} AS era, {uni} AS universe, {price} AS price, {fcol} AS fval, eid, {cols} "
                       f"FROM {table} WHERE {where})")








############################################################
# scan
############################################################
#
# Every cell of one filter dimension: cluster moments in
# DuckDB, piece by piece → stats per era → one row per cell
# with the pooled design and the per-era columns the
# selection bar needs.
#
# Used by:
#   - main (below), 10_test.py
############################################################

def scan(con, dim):
    keys = ["universe", "price", "fval"]
    m = pd.concat([cell_moments(con, src, ["era"] + keys, RATIOS_SCAN, where="price IS NOT NULL")
                   for src in pieces_sql(dim)], ignore_index=True)
    st = moment_stats(m, RATIOS_SCAN)
    wide = st[st.era == "design"].set_index(keys)
    for era in ("V1a", "V1b", "V2d"):
        e = st[st.era == era].set_index(keys)
        for c in ("rr_net", "rr_net_se", "rr_net_ev", "rs_h1", "rs_h1_cov", "es", "usd"):
            wide[f"{era}_{c}"] = e[c]
    wide = wide.reset_index()
    wide["dim"] = dim
    return wide








############################################################
# select
############################################################
#
# The selection bar of the header on the scan → candidate
# flags, then the greedy pick of at most K_MAX rules.
#
# Used by:
#   - main (below)
############################################################

def select(sc):
    sc = sc.copy()
    sc["t"] = sc.rr_net / sc.rr_net_se
    scale = np.where(sc.universe.str.startswith("ud") | (sc.universe == "updown"), UD_SAMPLE, 1)
    sc["v2d_usd_per_day"] = sc.V2d_usd.fillna(0) * scale / V2D_DAYS
    ok_era = np.ones(len(sc), bool)
    for era in ("V1a", "V1b", "V2d"):
        has = sc[f"{era}_rr_net_ev"].fillna(0) >= MIN_ERA_EVENTS
        ok_era &= ~has | (sc[f"{era}_rr_net"] > 0)
    sc["c1_pooled_lb"] = (sc.rr_net_lo > 0) & (sc.rr_net_ev >= MIN_EVENTS)
    sc["c2_every_era"] = ok_era & (sc.V2d_rr_net_ev.fillna(0) >= MIN_ERA_EVENTS)
    sc["c3_h1_positive"] = (sc.rs_h1 > 0) & (sc.V2d_rs_h1 > 0)
    sc["c4_capacity"] = sc.v2d_usd_per_day >= MIN_V2D_PER_DAY
    sc["candidate"] = sc.c1_pooled_lb & sc.c2_every_era & sc.c3_h1_positive & sc.c4_capacity
    cand = sc[sc.candidate].sort_values("t", ascending=False)
    picked, per_price, per_uni = [], set(), {}
    for _, r in cand.iterrows():
        if (r.universe, r.price) in per_price or per_uni.get(r.universe, 0) >= 2:
            continue
        picked.append(r)
        per_price.add((r.universe, r.price))
        per_uni[r.universe] = per_uni.get(r.universe, 0) + 1
        if len(picked) >= K_MAX:
            break
    return sc, pd.DataFrame(picked)








############################################################
# main
############################################################
#
# The two cubes × their filter dimensions → the full scan,
# the no-filter segment table (the Q3 expectation), the
# candidates and the picked rules.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    register_cubes(con, "cube_a", DESIGN, "ca")
    register_cubes(con, "cube_b", DESIGN, "cb")


    # STEP 1: every cell of both cubes
    # ================================
    materialize(con)
    parts = []
    for dim in FILTERS_A + FILTERS_B:
        log(f"scan × {dim}")
        parts.append(scan(con, dim))
    sc, picked = select(pd.concat(parts, ignore_index=True))
    log(f"cells scanned: {len(sc):,}; candidates: {int(sc.candidate.sum())}; picked: {len(picked)}")


    # STEP 2: the expectation table, the scan, the picks
    # ==================================================
    cols = ["universe", "price", "events", "usd", "v2d_usd_per_day", "rr_net", "rr_net_lo", "rr_net_hi", "rs_h1",
            "rs_h1_cov", "es", "V1a_rr_net", "V1b_rr_net", "V2d_rr_net", "V2d_rr_net_ev", "V2d_rs_h1",
            "days_per_usd", "rr_net_event_sd", "inventory_ratio", "rr_net_best_share"]
    seg = sc[(sc.dim == "none")].copy()
    seg["ret_per_usd_day"] = seg.rr_net / seg.days_per_usd
    save(seg.sort_values(["universe", "price"]), "q3_segments", echo=False)
    with pd.option_context("display.width", 300, "display.max_columns", 40, "display.max_rows", 400):
        print("\n== q3_segments (no filter)", flush=True)
        print(seg[cols + ["ret_per_usd_day"]].sort_values(["universe", "price"]).round(4).to_string(index=False),
              flush=True)
    save(sc, "q3_scan", echo=False)
    save(sc[sc.candidate].sort_values("t", ascending=False), "q3_candidates", max_rows=60)
    save(picked, "q3_selected")








if __name__ == "__main__":
    main()
