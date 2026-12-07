############################################################
#  [*] makers_v2/report_lib — cube readers and cell stats
#
#  The report scripts (07_q1 … 10_test) all do the same
#  thing: pick engine outputs, group them into cells, and
#  turn sums into per-$ ratios with event-clustered CIs.
#  This module holds that machinery:
#
#    register_cubes  views over the engine outputs with an
#                    `era` column (V1a / V1b / V2d / test)
#    RATIOS          every reported ratio: numerator and
#                    denominator sums of the cube metrics
#                    (RATIOS_B: the subset cube B carries)
#    cell_moments    per cell, inside DuckDB: the sums and the
#                    cluster moments (Σy, Σx, Σy², Σxy, Σx²,
#                    clusters, null variance) every ratio's
#                    clustered SE needs — no event-level rows
#                    reach pandas
#    moment_stats    moments → ratios, linearized clustered
#                    SEs and CIs (the resolution return
#                    floored by the fair-price null variance)
#
#  Units: per $ of the maker's position (makers_common
#  header); es / rs / as are fractions of that $ (×100 =
#  %), "c" columns are cents per token.
############################################################


import numpy as np
import pandas as pd

from makers_common import out_glob

# era of a cube row: the source window plus the V1 half
ERA_SQL = ("CASE WHEN src = 'test' THEN 'test' WHEN src = 'v2' THEN 'V2d' "
           "WHEN month < 202507 THEN 'V1a' ELSE 'V1b' END")

# the universe of a category label: up/down windows apart
UNIVERSE_SQL = "CASE WHEN cat LIKE 'ud_%' THEN 'updown' ELSE 'main' END"

# ratio name → (numerator SQL, denominator SQL) over the
# cube metric sums
RATIOS = {
    "es": ("e_es", "e_usd"),
    "rs_m1": ("m1_rs", "m1_usd"), "as_m1": ("m1_rs - m1_es", "m1_usd"),
    "rs_m5": ("m5_rs", "m5_usd"), "as_m5": ("m5_rs - m5_es", "m5_usd"),
    "rs_h1": ("h1_rs", "h1_usd"), "as_h1": ("h1_rs - h1_es", "h1_usd"), "es_h1": ("h1_es", "h1_usd"),
    "rs_d1": ("d1_rs", "d1_usd"), "as_d1": ("d1_rs - d1_es", "d1_usd"),
    "lrs_h1": ("h1_lrs", "h1_lusd"),
    "rr": ("r_rs", "r_usd"), "rr_net": ("r_rs - r_fee", "r_usd"),
    "rr_raw": ("r_rs - r_fee", "r_raw"), "lrs_h1_raw": ("h1_lrs", "h1_lraw"),
    "es_r": ("r_es", "r_eusd"), "as_r": ("r_ers - r_es", "r_eusd"), "rr_e": ("r_ers", "r_eusd"),
}

# the ratios cube B can carry (+1m / +1h only, no last-price
# or raw-notional ones)
RATIOS_B = [r for r in RATIOS if not r.endswith(("_m5", "_d1", "_raw")) and not r.startswith("lrs")]

# ratios whose SE is floored by the null variance
FLOORED = ("rr", "rr_net", "rr_e")

# the plain sums every cell carries
BASE_SUMS = ["n", "usd", "usd_raw", "tok", "fee", "e_tok", "r_dd", "r_tok"]








############################################################
# register_cubes
############################################################
#
# CREATE VIEW <name> over one engine output kind of several
# (era, window) runs, tagging each row with src ('v1' / 'v2'
# / 'test') and its era label.
#
# Used by:
#   - 07_q1.py, 09_q3_design.py, 10_test.py
############################################################

def register_cubes(con, kind, windows, name=None):
    parts = []
    for era, window in windows:
        src = "test" if window == "test" else era
        parts.append(f"SELECT '{src}' AS src, * FROM read_parquet('{out_glob(era, window, kind)}')")
    con.execute(f"CREATE OR REPLACE VIEW {name or kind} AS SELECT *, {ERA_SQL} AS era FROM "
                f"({' UNION ALL BY NAME '.join(parts)})")








############################################################
# cell_moments
############################################################
#
# Per cell of `src` (a view or a parenthesized subquery
# that has the key columns, eid and the cube metrics):
# stage 1 sums per (cell, eid), stage 2 the per-cell sums
# and cluster moments — for every ratio r: Y_r, X_r,
# YY_r, XY_r, XX_r, G_r (clusters with X > 0); the null
# variance V0 = Σ_c ntok_c² · p̄_c(1 − p̄_c) (the net tokens
# carried into the payoff at the average traded price); for
# `risk` ratios also Σ y²/x (the $-weighted spread of the
# per-event returns) and the best event's y. `keys` are
# plain column names of src; `base` the plain sums carried,
# null=False drops the null variance (tables without token
# legs, e.g. the wallet table).
#
# Used by:
#   - moment_table (below), 08_q2.py, 09_q3_design.py
############################################################

def cell_moments(con, src, keys, ratios, where="TRUE", risk=("rr_net",), base=BASE_SUMS, null=True):
    k = ", ".join(keys)
    s1 = [f"sum({c}) AS {c}" for c in base] + (["sum(r_ntok) AS r_ntok", "sum(r_tokp) AS r_tokp"] if null else [])
    for r in ratios:
        num, den = RATIOS[r]
        s1 += [f"sum({num}) AS y_{r}", f"sum({den}) AS x_{r}"]
    s2 = [f"sum({c}) AS {c}" for c in base] + ["count(*) AS events"]
    if null:
        s2 += ["sum(abs(r_ntok)) AS abs_ntok",
               "sum(r_ntok * r_ntok * least(greatest(coalesce(r_tokp / nullif(r_tok, 0), 0.5), 0), 1) "
               "* (1 - least(greatest(coalesce(r_tokp / nullif(r_tok, 0), 0.5), 0), 1))) AS v0"]
    for r in ratios:
        y, x = f"coalesce(y_{r}, 0)", f"coalesce(x_{r}, 0)"
        s2 += [f"sum({y}) AS Y_{r}", f"sum({x}) AS X_{r}", f"sum({y} * {y}) AS YY_{r}", f"sum({x} * {y}) AS XY_{r}",
               f"sum({x} * {x}) AS XX_{r}", f"count(*) FILTER (WHERE {x} > 0) AS G_{r}"]
        if r in risk:
            s2 += [f"sum({y} * {y} / {x}) FILTER (WHERE {x} > 0) AS YYX_{r}", f"max({y}) AS MAXY_{r}"]
    return con.execute(f"""
        WITH s1 AS (SELECT {k}, eid, {', '.join(s1)} FROM {src} WHERE {where} GROUP BY ALL)
        SELECT {k}, {', '.join(s2)} FROM s1 GROUP BY ALL
    """).df()








############################################################
# moment_stats
############################################################
#
# cell_moments → per cell, for every ratio r: R = Y/X, the
# linearized clustered SE
#
#   var = G/(G−1) · (YY − 2R·XY + R²·XX) / X²
#
# (floored by V0 / X² for the resolution returns; the
# unfloored SE is kept as <r>_se_raw), the 95% CI,
# coverage X / usd and clusters G; plus days to the
# resolution per $, es in cents per token, and for the
# `risk` ratios the $-weighted SD of the per-event return,
# the inventory ratio Σ|net tokens| / Σ tokens and the best
# event's share of the cell's net PnL.
#
# Used by:
#   - moment_table (below), 08_q2.py, 09_q3_design.py
############################################################

def moment_stats(m, ratios, z=1.96, risk=("rr_net",)):
    new = {}
    for r in ratios:
        X, Y = m[f"X_{r}"], m[f"Y_{r}"]
        R = Y / X.where(X > 0)
        G = m[f"G_{r}"]
        resid = (m[f"YY_{r}"] - 2 * R * m[f"XY_{r}"] + R ** 2 * m[f"XX_{r}"]).clip(lower=0)
        var = (G / (G - 1)).where(G > 1) * resid / X ** 2
        if r in FLOORED and "v0" in m:
            # the unfloored SE is kept to show when the floor binds
            new[f"{r}_se_raw"] = np.sqrt(var)
            var = np.maximum(var, m.v0 / X ** 2)
        se = np.sqrt(var)
        new.update({r: R, f"{r}_se": se, f"{r}_lo": R - z * se, f"{r}_hi": R + z * se, f"{r}_cov": X / m.usd,
                    f"{r}_ev": G})
        if r in risk and f"YYX_{r}" in m:
            new[f"{r}_event_sd"] = np.sqrt((m[f"YYX_{r}"] / X - R ** 2).clip(lower=0))
            new[f"{r}_best_share"] = (m[f"MAXY_{r}"] / Y).where(Y > 0)
    xr = "X_rr" if "X_rr" in m else "X_rr_net" if "X_rr_net" in m else None
    if xr and "r_dd" in m:
        new["days_per_usd"] = m.r_dd / m[xr]
    if "Y_es" in m and "e_tok" in m:
        new["es_c"] = 100 * m.Y_es / m.e_tok
    if "abs_ntok" in m:
        new["inventory_ratio"] = m.abs_ntok / m.r_tok.where(m.r_tok > 0)
    keep = [c for c in m.columns if c.split("_")[0] not in ("Y", "X", "YY", "XY", "XX", "G", "YYX", "MAXY")]
    return pd.concat([m[keep], pd.DataFrame(new, index=m.index)], axis=1)








############################################################
# moment_table
############################################################
#
# One stats table: cell_moments + moment_stats over a cube
# view grouped by `keys` — SQL expressions, optionally with
# an alias ("'design' AS era", "val AS size_b"); `where`
# filters the view's rows.
#
# Used by:
#   - 07_q1.py, 10_test.py
############################################################

def moment_table(con, view, keys, ratios, where="TRUE"):
    exprs = [(k.split(" AS ")[0], k.split(" AS ")[-1]) for k in keys]
    src = f"(SELECT {', '.join(f'{e} AS k__{a}' for e, a in exprs)}, * FROM {view} WHERE {where})"
    m = cell_moments(con, src, [f"k__{a}" for _, a in exprs], ratios)
    return moment_stats(m.rename(columns={f"k__{a}": a for _, a in exprs}), ratios)
