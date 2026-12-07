############################################################
#  [*] 05_engine — maker markouts, decomposed, per segment
#
#  Per tape bucket (and mid slice inside it, to keep the
#  working set small) the engine prices every second that
#  has a maker fill, then marks every maker fill of the
#  evaluated window to those prices:
#
#    sides     per (market, second): the ask = tok-VWAP of
#              the maker fills where the maker went SHORT
#              token1 (the taker bought it), the bid = the
#              ones where the maker went long, the last
#              price = the VWAP of all of them, maker USD
#    mid(T)    (last ask + last bid) / 2 as of time T, both
#              at most FRESH s old (FRESH_UD for up/down);
#              last(T) = the last price as of T (the traders
#              study's markout reference, always defined)
#    refs      per evaluated second s: m_pre = mid(s − 1)
#              (strictly before the fill), m_mv = mid(s − 61),
#              mid and last at s + 1m / 5m / 1h / 1d (keys
#              m1 / m5 / h1 / d1) — the payoff once the market
#              has resolved by then (and the resolution is
#              inside the window's knowledge), NULL past the
#              window's data edge
#
#  Per maker fill (maker long1 = ±1 token1 at p1; position
#  q · tok, see makers_common):
#
#    es    = long1 · (m_pre − p1) · tok    effective half-
#            spread earned (vs the prevailing mid)
#    rs_h  = long1 · (mid_h − p1) · tok    realized spread
#            at horizon h; rs_h − es = the adverse selection
#            (the mid moving against the maker)
#    lrs_h = long1 · (last_h − p1) · tok   traders-study
#            markout (last price, bounce-biased toward 0)
#    rr    = long1 · (payoff − p1) · tok   held to the
#            resolution = the fill's exact PnL contribution
#
#  Outputs (cache/out_<era>_<window>/<kind>/b<k>_<j>.parquet):
#
#    cube_a  (eid, cat, month, qb, l1, ttr_b, tte_b, age_b,
#            liq_b) → METRICS — market-state segments
#    cube_b  (eid, cat, month, qb, dim, val) → METRICS_B —
#            flow segments, long format: dim 'size' (fill
#            size), 'gap' (activity), 'mv' (the prior
#            minute's move: pick-offs), 'depth' / 'levels'
#            (the fill's level in its taker's sweep, the
#            sweep's levels), val = its bucket
#            In the design windows the cubes' `month` is the
#            quarter's first month (202507 = 2025Q3)
#    wallet  (wid, eid, cat, period, band) → the maker
#            wallet's sums per Q2 period (V1 from 2025-07 on)
#    obs     (wid, ud, month) → a taker's informedness
#            observation sums (06_tiers): per (market, month)
#            x = its +1h markout per $ vs the last price,
#            clipped ±1 → n_obs, Σx, Σx², fills
#    taker   (cwid, eid, cat, month), V2 only → the makers'
#            economics AGAINST that taker (the counterparty
#            split). The takers come from the maker rows'
#            counterparty in V2, from the taker rows mirrored
#            in V1 (a taker order's legs are exactly the
#            opposite of its makers', token1-equivalent)
#
#  Windows:
#
#    v1 design  every V1 fill; references include the V2
#               fills of MARGIN after the switch
#    v2 design  V2 fills before DESIGN_END, horizons cut at
#               DESIGN_END
#    v2 test    V2 fills DESIGN_END → TEST_END, references
#               from DESIGN_END − MARGIN, horizons cut at
#               RES_EDGE — refused unless MAKERS_TOUCH_TEST=1
#
#  The resolution metrics count only markets resolved
#  before DESIGN_END (design) / RES_EDGE (test).
#
#    python3 /research/makers_v2/05_engine.py v1|v2 [design|test]
############################################################


import glob
import os
import shutil
import sys

from makers_common import (
    study_connect, log, buckets, tape_path, out_dir, bucket_sql, MARKETS_PATH, CUTOVER_EPOCH, DESIGN_END,
    TEST_END, RES_EDGE, MARGIN, FRESH, FRESH_UD, HORIZONS, Q_EDGES, TTR_EDGES, TTE_EDGES, TTE_EDGES_UD, AGE_EDGES,
    LIQ_EDGES, SIZE_EDGES, GAP_EDGES, MV_EDGES, OUT_KINDS,
)

# mid slices per bucket (contiguous mid ranges of about
# equal row counts)
N_SLICES = int(os.environ.get("MAKERS_SLICES", 4))

# the maker-fill metrics of the two cubes: (name, SQL sum)
METRICS = [
    ("n", "count(*)"),
    ("usd_raw", "sum(usd_raw)"),
    ("usd", "sum(pos)"),
    ("tok", "sum(tok)"),
    ("fee", "sum(fee)"),
    ("e_usd", "sum(pos) FILTER (WHERE m_pre IS NOT NULL)"),
    ("e_es", "sum(es) FILTER (WHERE m_pre IS NOT NULL)"),
    ("e_tok", "sum(tok) FILTER (WHERE m_pre IS NOT NULL)"),
]
for _h in HORIZONS:
    METRICS += [
        (f"{_h}_usd", f"sum(pos) FILTER (WHERE m_pre IS NOT NULL AND m_{_h} IS NOT NULL)"),
        (f"{_h}_es", f"sum(es) FILTER (WHERE m_pre IS NOT NULL AND m_{_h} IS NOT NULL)"),
        (f"{_h}_rs", f"sum(rs_{_h}) FILTER (WHERE m_pre IS NOT NULL AND m_{_h} IS NOT NULL)"),
    ]
# the traders-study markout (last price) at +1h only; the
# raw-notional denominators of the +1h and resolution sets
METRICS += [
    ("h1_lusd", "sum(pos) FILTER (WHERE l_h1 IS NOT NULL)"),
    ("h1_lrs", "sum(lrs_h1) FILTER (WHERE l_h1 IS NOT NULL)"),
    ("h1_lraw", "sum(usd_raw) FILTER (WHERE l_h1 IS NOT NULL)"),
    ("r_raw", "sum(usd_raw) FILTER (WHERE resolved)"),
]
METRICS += [
    ("r_usd", "sum(pos) FILTER (WHERE resolved)"),
    ("r_rs", "sum(rr) FILTER (WHERE resolved)"),
    ("r_fee", "sum(fee) FILTER (WHERE resolved)"),
    ("r_eusd", "sum(pos) FILTER (WHERE resolved AND m_pre IS NOT NULL)"),
    ("r_es", "sum(es) FILTER (WHERE resolved AND m_pre IS NOT NULL)"),
    ("r_ers", "sum(rr) FILTER (WHERE resolved AND m_pre IS NOT NULL)"),
    ("r_dd", "sum(pos * greatest(res_t - epoch, 0) / 86400.0) FILTER (WHERE resolved)"),
    ("r_ntok", "sum(l1 * tok) FILTER (WHERE resolved)"),
    ("r_tokp", "sum(tok * p1) FILTER (WHERE resolved)"),
    ("r_tok", "sum(tok) FILTER (WHERE resolved)"),
]

# cube B's flow dimensions → the bucket value: fill size,
# the activity gap, the prior minute's move, the fill's
# level in its taker sweep (1 = the best price for the
# taker, 3 = the third level or deeper) and the sweep's
# number of levels (3 = three or more). A sweep is one
# taker's fills in one second (V2: the counterparty; V1 has
# none, so all of a second's fills on one side — and the
# V1 design run predates these two dimensions)
FLOW_DIMS = {"size": "size_b", "gap": "gap_b", "mv": "mv_b", "depth": "least(depth, 3)", "levels": "least(levels, 3)"}

# cube B (flow segments) carries the +1m / +1h horizons only
METRICS_B = [m for m in METRICS if not m[0].startswith(("m5_", "d1_", "h1_l"))]

# the per-(maker, event, period, band) wallet table; band
# = the two-sided favorite band of the fill: max(q, 1 − q)
# in [.50, .65) / [.65, .80) / [.80, .90) / [.90, .95) / ≥ .95
BAND_EDGES = [0.65, 0.80, 0.90, 0.95]
WALLET_METRICS = [
    ("n", "count(*)"), ("usd_raw", "sum(usd_raw)"), ("usd", "sum(pos)"), ("fee", "sum(fee)"),
    ("ntok", "sum(l1 * tok)"),
    ("e_usd", "sum(pos) FILTER (WHERE m_pre IS NOT NULL)"), ("e_es", "sum(es) FILTER (WHERE m_pre IS NOT NULL)"),
    ("h1_usd", "sum(pos) FILTER (WHERE m_pre IS NOT NULL AND m_h1 IS NOT NULL)"),
    ("h1_rs", "sum(rs_h1) FILTER (WHERE m_pre IS NOT NULL AND m_h1 IS NOT NULL)"),
    ("h1_lusd", "sum(pos) FILTER (WHERE l_h1 IS NOT NULL)"), ("h1_lrs", "sum(lrs_h1) FILTER (WHERE l_h1 IS NOT NULL)"),
    ("r_usd", "sum(pos) FILTER (WHERE resolved)"), ("r_rs", "sum(rr) FILTER (WHERE resolved)"),
    ("r_fee", "sum(fee) FILTER (WHERE resolved)"),
]

# the per-(taker, market, month) sums, maker side: `usd` is
# the makers' position, tusd the taker's, nt the taker fills
# (distinct seconds in V2, taker rows in V1)
TAKER_METRICS = [
    ("usd", "sum(pos)"), ("tusd", "sum(tpos)"),
    ("e_usd", "sum(pos) FILTER (WHERE m_pre IS NOT NULL)"), ("e_es", "sum(es) FILTER (WHERE m_pre IS NOT NULL)"),
]
for _h in HORIZONS:
    TAKER_METRICS += [
        (f"{_h}_usd", f"sum(pos) FILTER (WHERE m_pre IS NOT NULL AND m_{_h} IS NOT NULL)"),
        (f"{_h}_rs", f"sum(rs_{_h}) FILTER (WHERE m_pre IS NOT NULL AND m_{_h} IS NOT NULL)"),
    ]
TAKER_METRICS += [
    ("h1_lusd", "sum(pos) FILTER (WHERE l_h1 IS NOT NULL)"), ("h1_lrs", "sum(lrs_h1) FILTER (WHERE l_h1 IS NOT NULL)"),
    ("h1_ltusd", "sum(tpos) FILTER (WHERE l_h1 IS NOT NULL)"),
    ("r_usd", "sum(pos) FILTER (WHERE resolved)"), ("r_rs", "sum(rr) FILTER (WHERE resolved)"),
]

# the reference lookups: name → offset from the fill second
OFFSETS = {"pre": -1, "mv": -61, **HORIZONS}

# every output's key columns (consolidate merges on them),
# first key = the hash that splits the merge passes
OUT_KEYS = {
    "cube_a": ["eid", "cat", "month", "qb", "l1", "ttr_b", "tte_b", "age_b", "liq_b"],
    "cube_b": ["eid", "cat", "month", "qb", "dim", "val"],
    "wallet": ["wid", "eid", "cat", "period", "band"],
    "obs": ["wid", "ud", "month"],
    "taker": ["cwid", "eid", "cat", "month"],
}
N_MERGE = 4








############################################################
# window_spec
############################################################
#
# The time bounds of one engine run:
#
#   r0, r1   reference rows read (epoch range)
#   w0, w1   evaluated fills
#   cens     a horizon T at or past it is unknown (NULL)
#   res_cut  resolutions known: res_t < res_cut
#
# Used by:
#   - main (below)
############################################################

def window_spec(era, window):
    if era == "v1":
        return dict(r0=0, r1=CUTOVER_EPOCH + MARGIN, w0=0, w1=CUTOVER_EPOCH, cens=CUTOVER_EPOCH + MARGIN,
                    res_cut=DESIGN_END)
    if window == "design":
        return dict(r0=0, r1=DESIGN_END, w0=CUTOVER_EPOCH, w1=DESIGN_END, cens=DESIGN_END, res_cut=DESIGN_END)
    return dict(r0=DESIGN_END - MARGIN, r1=RES_EDGE, w0=DESIGN_END, w1=TEST_END, cens=RES_EDGE, res_cut=RES_EDGE)








############################################################
# slices
############################################################
#
# Contiguous mid ranges of one bucket with about equal
# maker-row counts: [(lo, hi)], lo inclusive, hi exclusive.
#
# Used by:
#   - main (below)
############################################################

def slices(con, path):
    if N_SLICES <= 1:
        return [(0, 2 ** 31 - 1)]
    qs = con.execute(f"""
        SELECT quantile_disc(mid, [{', '.join(str(i / N_SLICES) for i in range(1, N_SLICES))}])
        FROM read_parquet('{path}') WHERE is_maker(flags)
    """).fetchone()[0]
    cuts = sorted(set(int(x) for x in qs))
    bounds = [0] + cuts + [2 ** 31 - 1]
    return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1) if bounds[i] < bounds[i + 1]]








############################################################
# build_refs
############################################################
#
# The reference prices of every evaluated second of one
# slice (temp table `refs`), from the maker fills `f`:
# per-second sides, prior-24h maker USD (v24), the gap to
# the previous maker-fill second, then one ASOF lookup per
# side and offset. The resolution override and the window's
# censoring are applied here, so every later consumer just
# reads m_<h> / l_<h>.
#
# Used by:
#   - run_slice (below)
############################################################

def build_refs(con, spec):


    # STEP 1: per-second sides, 24h volume and activity gap
    # =====================================================
    con.execute("""
        CREATE OR REPLACE TEMP TABLE sec AS
        SELECT mid, epoch AS s,
               sum(p1 * tok) FILTER (WHERE l1 = -1) / nullif(sum(tok) FILTER (WHERE l1 = -1), 0) AS ask,
               sum(p1 * tok) FILTER (WHERE l1 = 1) / nullif(sum(tok) FILTER (WHERE l1 = 1), 0) AS bid,
               sum(p1 * tok) / sum(tok) AS lastp, sum(usd_raw) AS vusd, bool_or(ev) AS ev
        FROM f GROUP BY 1, 2
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE sec2 AS
        SELECT mid, s, ev,
               coalesce(sum(vusd) OVER (PARTITION BY mid ORDER BY s RANGE BETWEEN 86400 PRECEDING AND 1 PRECEDING), 0)
                   AS v24,
               s - lag(s) OVER (PARTITION BY mid ORDER BY s) AS gap
        FROM sec
    """)
    con.execute("CREATE OR REPLACE TEMP TABLE asks AS SELECT mid, s, ask FROM sec WHERE ask IS NOT NULL")
    con.execute("CREATE OR REPLACE TEMP TABLE bids AS SELECT mid, s, bid FROM sec WHERE bid IS NOT NULL")
    con.execute("CREATE OR REPLACE TEMP TABLE lasts AS SELECT mid, s, lastp FROM sec")
    con.execute("CREATE OR REPLACE TEMP TABLE pr AS SELECT mid, s, v24, gap FROM sec2 WHERE ev")


    # STEP 2: one ASOF lookup per side and offset
    # ===========================================
    for name, off in OFFSETS.items():
        # the last price is only needed after the fill
        last_cte, last_col, last_join = "", "", ""
        if off > 0:
            last_cte = f""", l AS (SELECT p.mid, p.s, x.lastp AS l
                                   FROM pr p ASOF LEFT JOIN lasts x ON p.mid = x.mid AND p.s + {off} >= x.s)"""
            last_col, last_join = ", l.l", "JOIN l USING (mid, s)"
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE r_{name} AS
            WITH a AS (SELECT p.mid, p.s, x.ask, p.s + {off} - x.s AS aage
                       FROM pr p ASOF LEFT JOIN asks x ON p.mid = x.mid AND p.s + {off} >= x.s),
                 b AS (SELECT p.mid, p.s, x.bid, p.s + {off} - x.s AS bage
                       FROM pr p ASOF LEFT JOIN bids x ON p.mid = x.mid AND p.s + {off} >= x.s)
                 {last_cte}
            SELECT a.mid, a.s, a.ask, a.aage, b.bid, b.bage {last_col}
            FROM a JOIN b USING (mid, s) {last_join}
        """)


    # STEP 3: mids with freshness, the resolution override,
    # the window's censoring
    # =====================================================
    fresh = f"CASE WHEN k.updown THEN {FRESH_UD} ELSE {FRESH} END"
    known = f"(k.payoff1 IS NOT NULL AND k.res_t < {spec['res_cut']})"
    cols = []
    for name, off in OFFSETS.items():
        mid = f"CASE WHEN r_{name}.aage <= {fresh} AND r_{name}.bage <= {fresh} THEN (r_{name}.ask + r_{name}.bid) / 2 END"
        if off < 0:
            cols.append(f"{mid} AS m_{name}")
            continue
        for ref, val in (("m", mid), ("l", f"r_{name}.l")):
            cols.append(f"""CASE WHEN {known} AND k.res_t <= p.s + {off} THEN k.payoff1
                                 WHEN p.s + {off} >= {spec['cens']} THEN NULL
                                 ELSE {val} END AS {ref}_{name}""")
    joins = " ".join(f"JOIN r_{name} USING (mid, s)" for name in OFFSETS)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE refs AS
        SELECT p.mid, p.s, p.v24, p.gap, {', '.join(cols)}
        FROM pr p {joins} JOIN mk k ON k.mid = p.mid
    """)
    for name in OFFSETS:
        con.execute(f"DROP TABLE r_{name}")
    for t in ("sec", "sec2", "asks", "bids", "lasts", "pr"):
        con.execute(f"DROP TABLE {t}")








############################################################
# fill_metrics_sql
############################################################
#
# The per-fill columns shared by the maker fills (alias f)
# and the mirrored V1 taker rows (alias t): the reference
# prices of the fill's second (refs alias r) and the metrics
# es / rs_<h> / lrs_<h> / rr, given the fill's alias and the
# "resolution known" SQL (`sign` = −1 mirrors a taker row
# onto its makers).
#
# Used by:
#   - run_slice (below)
############################################################

def fill_metrics_sql(a, known, sign="1"):
    ref_cols = ["v24", "gap", "m_pre", "m_mv"] + [f"{x}_{h}" for h in HORIZONS for x in ("m", "l")]
    cols = [f"r.{c}" for c in ref_cols]
    cols.append(f"{sign} * {a}.l1 * (r.m_pre - {a}.p1) * {a}.tok AS es")
    for h in HORIZONS:
        cols.append(f"{sign} * {a}.l1 * (r.m_{h} - {a}.p1) * {a}.tok AS rs_{h}")
        cols.append(f"{sign} * {a}.l1 * (r.l_{h} - {a}.p1) * {a}.tok AS lrs_{h}")
    cols.append(f"CASE WHEN {known} THEN {sign} * {a}.l1 * (k.payoff1 - {a}.p1) * {a}.tok END AS rr")
    return ", ".join(cols)








############################################################
# write_group
############################################################
#
# One grouped output of the slice's per-fill table `src`:
# GROUP BY `keys` with the `metrics` sums (floats stored as
# FLOAT) → <out>/<kind>/b<k>_<j>.parquet.
#
# Used by:
#   - run_slice (below)
############################################################

def write_group(con, src, keys, metrics, path):
    sums = ", ".join(f"{expr}::{'INTEGER' if name in ('n', 'nt') else 'FLOAT'} AS \"{name}\""
                     for name, expr in metrics)
    con.execute(f"""
        COPY (SELECT {', '.join(keys)}, {sums} FROM {src} GROUP BY ALL)
        TO '{path}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# run_slice
############################################################
#
# One mid slice of one bucket: load the maker fills (and,
# for v1, the taker rows), build the references, mark the
# evaluated fills, write the outputs.
#
# Used by:
#   - main (below)
############################################################

def run_slice(con, era, spec, path, lo, hi, tag, outs):


    # STEP 1: the slice's maker fills and market facts
    # ================================================
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE f AS
        SELECT mid, epoch, usd AS usd_raw, tok, fee, wid, cwid, long1(flags) AS l1, p1(flags, price) AS p1,
               (NOT is_ref(flags) AND epoch >= {spec['w0']} AND epoch < {spec['w1']}) AS ev
        FROM read_parquet('{path}')
        WHERE is_maker(flags) AND tok > 0 AND price > 0 AND price < 1 AND mid >= {lo} AND mid < {hi}
          AND epoch >= {spec['r0']} AND epoch < {spec['r1']}
    """)
    if con.execute("SELECT count(*) FROM f WHERE ev").fetchone()[0] == 0:
        return 0
    con.execute(f"CREATE OR REPLACE TEMP TABLE mk AS SELECT * FROM mk_all WHERE mid >= {lo} AND mid < {hi}")
    build_refs(con, spec)


    # STEP 2: every evaluated maker fill with its metrics
    # and segment dimensions
    # ===================================================
    known = f"(k.payoff1 IS NOT NULL AND k.res_t < {spec['res_cut']})"
    tte_ud = bucket_sql("(k.end_epoch - f.epoch)", TTE_EDGES_UD)
    tte = bucket_sql("(k.end_epoch - f.epoch)", TTE_EDGES)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE ff AS
        SELECT f.mid, f.epoch, f.wid, f.cwid, f.l1, f.p1, f.tok, f.usd_raw, f.fee,
               CASE WHEN f.l1 = 1 THEN f.p1 ELSE 1 - f.p1 END AS q,
               f.tok * (CASE WHEN f.l1 = 1 THEN f.p1 ELSE 1 - f.p1 END) AS pos,
               f.tok * (CASE WHEN f.l1 = 1 THEN 1 - f.p1 ELSE f.p1 END) AS tpos,
               k.eid, k.cat, k.res_t, {known} AS resolved,
               (date_part('year', to_timestamp(f.epoch)) * 100 + date_part('month', to_timestamp(f.epoch)))::INTEGER
                   AS month,
               {fill_metrics_sql("f", known)},
               CASE WHEN NOT {known} THEN 9 WHEN k.res_t < f.epoch THEN 0
                    ELSE 1 + {bucket_sql("(k.res_t - f.epoch)", TTR_EDGES)} END AS ttr_b,
               CASE WHEN k.end_epoch IS NULL THEN (CASE WHEN k.updown THEN {len(TTE_EDGES_UD) + 2}
                                                        ELSE {len(TTE_EDGES) + 2} END)
                    WHEN k.end_epoch < f.epoch THEN 0
                    WHEN k.updown THEN 1 + {tte_ud} ELSE 1 + {tte} END AS tte_b,
               {bucket_sql("(f.epoch - k.first_epoch)", AGE_EDGES)} AS age_b,
               {bucket_sql("r.v24", LIQ_EDGES)} AS liq_b,
               {bucket_sql("f.usd_raw", SIZE_EDGES)} AS size_b,
               CASE WHEN r.gap IS NULL THEN {len(GAP_EDGES) + 1} ELSE {bucket_sql("r.gap", GAP_EDGES)} END AS gap_b,
               CASE WHEN r.m_pre IS NULL OR r.m_mv IS NULL THEN {len(MV_EDGES) + 1}
                    ELSE {bucket_sql("(f.l1 * (r.m_pre - r.m_mv))", MV_EDGES)} END AS mv_b,
               {bucket_sql("(CASE WHEN f.l1 = 1 THEN f.p1 ELSE 1 - f.p1 END)", Q_EDGES)} AS qb,
               dense_rank() OVER (PARTITION BY f.mid, f.epoch, f.cwid, f.l1 ORDER BY f.l1 * f.p1 DESC) AS depth
        FROM f JOIN refs r ON r.mid = f.mid AND r.s = f.epoch JOIN mk k ON k.mid = f.mid
        WHERE f.ev
    """)
    # the sweep's depth: price levels the taker went through
    con.execute("CREATE OR REPLACE TEMP TABLE ff2 AS SELECT *, max(depth) OVER (PARTITION BY mid, epoch, cwid, l1) "
                "AS levels FROM ff")
    con.execute("DROP TABLE ff")
    con.execute("ALTER TABLE ff2 RENAME TO ff")
    n = con.execute("SELECT count(*) FROM ff").fetchone()[0]


    # STEP 3: the cubes and the wallet table
    # ======================================
    # the cubes' time key: the quarter's first month in the
    # design windows (keeps them small), the month in the test
    period = "month" if spec["w0"] >= DESIGN_END else "(month // 100) * 100 + ((month % 100 - 1) // 3) * 3 + 1 AS month"
    write_group(con, "ff", ["eid", "cat", period, "qb", "l1", "ttr_b", "tte_b", "age_b", "liq_b"], METRICS,
                f"{outs['cube_a']}/{tag}.parquet")
    sums_b = ", ".join(f"{expr}::{'INTEGER' if name == 'n' else 'FLOAT'} AS \"{name}\"" for name, expr in METRICS_B)
    flows = " UNION ALL ".join(f"SELECT eid, cat, {period}, qb, '{d}' AS dim, {v} AS val, {sums_b} FROM ff GROUP BY ALL"
                               for d, v in FLOW_DIMS.items())
    con.execute(f"COPY ({flows}) TO '{outs['cube_b']}/{tag}.parquet' (FORMAT parquet, COMPRESSION zstd)")
    # the wallet table, per Q2 period (1 = 2025-07 → 12, 2 =
    # 2026-01 → the switch, 3 = V2 design, 4 = test); V1
    # fills before 2025-07 are not in it
    wperiod = ("CASE WHEN month < 202601 THEN 1 ELSE 2 END" if era == "v1" else
               "4" if spec["w0"] >= DESIGN_END else "3")
    con.execute(f"""
        CREATE OR REPLACE TEMP VIEW fw AS
        SELECT *, {bucket_sql("greatest(q, 1 - q)", BAND_EDGES)} AS band, {wperiod} AS period FROM ff
        WHERE {"month >= 202507" if era == "v1" else "TRUE"}
    """)
    write_group(con, "fw", ["wid", "eid", "cat", "period", "band"], WALLET_METRICS, f"{outs['wallet']}/{tag}.parquet")


    # STEP 4: the takers — per (taker, market, month) sums,
    # V2 from the maker rows' counterparty, V1 from the taker
    # rows mirrored; → the informedness observations (both)
    # and the counterparty table (V2)
    # =======================================================
    if era == "v2":
        src, nt = "ff", "count(DISTINCT epoch)"
    else:
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE tt AS
            SELECT t.wid AS cwid, t.mid, t.epoch, t.tok, long1(t.flags) AS l1, p1(t.flags, t.price) AS p1,
                   (date_part('year', to_timestamp(t.epoch)) * 100 + date_part('month', to_timestamp(t.epoch)))::INTEGER
                       AS month
            FROM read_parquet('{path}') t
            WHERE NOT is_maker(t.flags) AND NOT is_ref(t.flags) AND t.tok > 0 AND t.price > 0 AND t.price < 1
              AND t.mid >= {lo} AND t.mid < {hi} AND t.epoch >= {spec['w0']} AND t.epoch < {spec['w1']}
        """)
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE tf AS
            SELECT t.cwid, t.mid, t.month, t.epoch, t.tok, t.l1, t.p1, {known} AS resolved,
                   t.tok * (CASE WHEN t.l1 = 1 THEN 1 - t.p1 ELSE t.p1 END) AS pos,
                   t.tok * (CASE WHEN t.l1 = 1 THEN t.p1 ELSE 1 - t.p1 END) AS tpos,
                   {fill_metrics_sql("t", known, "-1")}
            FROM tt t JOIN refs r ON r.mid = t.mid AND r.s = t.epoch JOIN mk k ON k.mid = t.mid
        """)
        src, nt = "tf", "count(*)"
    sums_t = ", ".join(f"{expr} AS \"{name}\"" for name, expr in TAKER_METRICS)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE tk AS
        SELECT cwid, mid, month, {sums_t}, {nt} AS nt FROM {src} WHERE cwid IS NOT NULL GROUP BY ALL
    """)
    con.execute(f"""
        COPY (
            SELECT tk.cwid AS wid, k.updown AS ud, tk.month, count(*) FILTER (WHERE tk.h1_ltusd > 0)::INTEGER AS n_obs,
                   sum(greatest(-1, least(1, -tk.h1_lrs / tk.h1_ltusd))) FILTER (WHERE tk.h1_ltusd > 0) AS sx,
                   sum(power(greatest(-1, least(1, -tk.h1_lrs / tk.h1_ltusd)), 2)) FILTER (WHERE tk.h1_ltusd > 0) AS sxx,
                   sum(tk.nt)::INTEGER AS nf
            FROM tk JOIN mk k USING (mid) GROUP BY ALL
        ) TO '{outs['obs']}/{tag}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)
    if era == "v2":
        sums_k = ", ".join(f"sum(tk.\"{name}\")::FLOAT AS \"{name}\"" for name, _ in TAKER_METRICS)
        con.execute(f"""
            COPY (SELECT tk.cwid, k.eid, k.cat, tk.month, {sums_k}, sum(tk.nt)::INTEGER AS nt
                  FROM tk JOIN mk k USING (mid) GROUP BY ALL)
            TO '{outs['taker']}/{tag}.parquet' (FORMAT parquet, COMPRESSION zstd)
        """)
    for t in ("tk", "tt", "tf"):
        con.execute(f"DROP TABLE IF EXISTS {t}")
    con.execute("DROP VIEW fw")
    for t in ("ff", "refs", "f", "mk"):
        con.execute(f"DROP TABLE {t}")
    return n








############################################################
# consolidate
############################################################
#
# Merges one output folder's per-slice parts into N_MERGE
# files c<j>.parquet: the same key recurs across buckets
# (an event's markets are spread over ~15 of the 32 mid
# buckets, a taker trades in all of them), so GROUP BY the
# keys and SUM every other column — in N_MERGE passes split
# by hash(first key), to bound the hash table — then delete
# the parts. Counts stay INTEGER, the obs moments DOUBLE,
# every other sum FLOAT.
#
# Used by:
#   - main (below)
############################################################

def consolidate(con, folder, keys):
    parts = sorted(glob.glob(f"{folder}/b*.parquet"))
    if not parts:
        return
    files = ", ".join(f"'{x}'" for x in parts)
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet([{files}])").fetchall()]
    sums = []
    for c in cols:
        if c in keys:
            continue
        kind = "INTEGER" if c in ("n", "nt", "n_obs", "nf") else "DOUBLE" if c in ("sx", "sxx") else "FLOAT"
        sums.append(f'sum("{c}")::{kind} AS "{c}"')
    for j in range(N_MERGE):
        con.execute(f"""
            COPY (SELECT {', '.join(keys)}, {', '.join(sums)} FROM read_parquet([{files}])
                  WHERE hash({keys[0]}) % {N_MERGE} = {j} GROUP BY ALL)
            TO '{folder}/c{j}.parquet' (FORMAT parquet, COMPRESSION zstd)
        """)
    for x in parts:
        os.remove(x)








############################################################
# main
############################################################
#
# Era + window → the run's bounds → every bucket's slices →
# the output folders (replaced), consolidated across buckets
# (not in MAKERS_BUCKETS smoke tests). The test window needs
# MAKERS_TOUCH_TEST=1: it is run once, by 10_test.py's
# protocol, after the rules are registered.
#
# Used by:
#   - the command line (see header), 10_test.py
############################################################

def main(era=None, window=None):
    era = era or sys.argv[1]
    window = window or (sys.argv[2] if len(sys.argv) > 2 else "design")
    if era == "v1":
        window = "design"
    if window == "test" and os.environ.get("MAKERS_TOUCH_TEST") != "1":
        raise SystemExit("the test window is touched once, by 10_test.py with MAKERS_TOUCH_TEST=1")
    spec = window_spec(era, window)
    con = study_connect()
    # the market facts every slice joins, loaded once
    con.execute(f"""
        CREATE TEMP TABLE mk_all AS
        SELECT mid, eid, CASE WHEN updown THEN 'ud_' || ud_h ELSE category END AS cat, updown, payoff1, res_t,
               first_epoch, end_epoch
        FROM read_parquet('{MARKETS_PATH}')
    """)
    outs = {kind: out_dir(era, window, kind) for kind in OUT_KINDS}
    for path in outs.values():
        if os.path.isdir(path) and not os.environ.get("MAKERS_BUCKETS"):
            shutil.rmtree(path)
        os.makedirs(path, exist_ok=True)
    log(f"{era} {window}: {spec}")
    total = 0
    for b in buckets():
        path = tape_path(era, b)
        if not os.path.exists(path):
            continue
        for j, (lo, hi) in enumerate(slices(con, path)):
            total += run_slice(con, era, spec, path, lo, hi, f"b{b:02d}_{j}", outs)
        log(f"{era} {window}: bucket {b} done, {total:,} maker fills so far")
    log(f"{era} {window}: {total:,} maker fills marked")
    if os.environ.get("MAKERS_BUCKETS"):
        return
    for kind, keys in OUT_KEYS.items():
        consolidate(con, outs[kind], keys)
        size = sum(os.path.getsize(x) for x in glob.glob(f"{outs[kind]}/*.parquet")) / 1e6
        log(f"{era} {window}: {kind} consolidated, {size:,.0f} MB")








if __name__ == "__main__":
    main()
