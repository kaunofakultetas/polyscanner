############################################################
#  [*] 06_tiers — point-in-time taker tiers per month
#
#  Who is on the other side of a maker fill, as known WHEN
#  the fill happens (month granularity). From the engine's
#  `obs` outputs (V1 from the taker rows, V2 from the maker
#  rows' counterparty, both consolidated per wallet ×
#  universe × month):
#
#    observation  x = the taker's +1h markout per $ of its
#                 own position in one (market, month), vs
#                 the last price (the traders-study basis),
#                 clipped to ±1 (summed as n_obs, Σx, Σx²)
#    score as of month M   over every observation of months
#                 BEFORE M: t = mean · √n / √(var + TAU²),
#                 scored with ≥ MIN_OBS observations and ≥
#                 MIN_FILLS taker fills (insiders_v2's 'mo'
#                 score at month instead of week grain);
#                 non-updown and up/down scored separately
#    tier         new      first fill anywhere less than 7
#                          days before M starts (or during M)
#                 inf_hi   t ≥ 2     ("informed")
#                 inf_pos  0 ≤ t < 2
#                 inf_neg  −2 < t < 0
#                 inf_lo   t ≤ −2    (reliably loses)
#                 unscored too little history
#    archetype    the V1 rule cascade as of the switch
#                 (02_wallets), 'new_v2' after it
#
#  Tiers are produced for every (wallet, universe, month)
#  of the V2 counterparty tables (the design months;
#  10_test.py reruns this with the test window added).
#
#    cache/tiers.parquet, results/tiers_summary.csv
#
#    python3 /research/makers_v2/06_tiers.py [test]
############################################################


import glob
import sys

from makers_common import study_connect, log, save, out_glob, WALLETS_PATH, TIERS_PATH, TAU, MIN_OBS, MIN_FILLS








############################################################
# sources
############################################################
#
# The engine-output globs of one kind that exist: V1 and V2
# design, plus the V2 test window when `with_test`
# (10_test.py only).
#
# Used by:
#   - build_tiers (below)
############################################################

def sources(kind, with_test=False):
    windows = [("v1", "design"), ("v2", "design")] + ([("v2", "test")] if with_test else [])
    return [f"'{out_glob(e, w, kind)}'" for e, w in windows if glob.glob(out_glob(e, w, kind))]








############################################################
# build_tiers
############################################################
#
# Observations → cumulative per (wallet, universe) by month
# → an ASOF lookup "everything strictly before M" for every
# (wallet, universe, M) that takes against makers in M →
# t-score, tier, decile → TIERS_PATH. Returns the frame's
# row count.
#
# Used by:
#   - main (below), 10_test.py
############################################################

def build_tiers(con, with_test=False):
    obs = ", ".join(sources("obs", with_test))
    takers = ", ".join(sources("taker", with_test))


    # STEP 1: the observation sums per (taker, universe,
    # month) — V1 and V2 both carry April 2026
    # ==================================================
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE obs AS
        SELECT wid, ud, month, sum(n_obs) AS n_obs, sum(sx) AS sx, sum(sxx) AS sxx, sum(nf) AS nf
        FROM read_parquet([{obs}]) GROUP BY 1, 2, 3
    """)
    log(f"observation groups: {con.execute('SELECT count(*) FROM obs').fetchone()[0]:,}")


    # STEP 2: running sums per (wallet, universe), and the
    # (wallet, universe, month) cells to score
    # ====================================================
    con.execute("""
        CREATE OR REPLACE TEMP TABLE cum AS
        SELECT wid, ud, month,
               sum(coalesce(n_obs, 0)) OVER w AS c_n, sum(coalesce(sx, 0)) OVER w AS c_sx,
               sum(coalesce(sxx, 0)) OVER w AS c_sxx, sum(nf) OVER w AS c_nf
        FROM obs WINDOW w AS (PARTITION BY wid, ud ORDER BY month ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE cells AS
        SELECT DISTINCT cwid AS wid, cat LIKE 'ud_%' AS ud, month FROM read_parquet([{takers}]) WHERE cwid IS NOT NULL
    """)


    # STEP 3: score as of each month start, tier, decile
    # ==================================================
    con.execute(f"""
        COPY (
            WITH s AS (
                SELECT c.wid, c.ud, c.month, coalesce(p.c_n, 0) AS n_obs, coalesce(p.c_nf, 0) AS nf,
                       p.c_sx / nullif(p.c_n, 0) AS mean,
                       (p.c_sxx - p.c_sx * p.c_sx / nullif(p.c_n, 0)) / nullif(p.c_n - 1, 0) AS var
                FROM cells c ASOF LEFT JOIN cum p ON c.wid = p.wid AND c.ud = p.ud AND c.month > p.month
            ),
            z AS (
                SELECT s.*, w.first_epoch, w.archetype,
                       epoch(make_timestamptz(s.month // 100, s.month % 100, 1, 0, 0, 0, 'UTC')) AS m0,
                       CASE WHEN s.n_obs >= {MIN_OBS} AND s.nf >= {MIN_FILLS}
                            THEN s.mean * sqrt(s.n_obs) / sqrt(greatest(s.var, 0) + {TAU ** 2}) END AS t
                FROM s LEFT JOIN read_parquet('{WALLETS_PATH}') w USING (wid)
            )
            SELECT wid, ud, month, n_obs, nf, mean, t, archetype,
                   CASE WHEN first_epoch > m0 - 7 * 86400 THEN 'new'
                        WHEN t IS NULL THEN 'unscored'
                        WHEN t >= 2 THEN 'inf_hi' WHEN t >= 0 THEN 'inf_pos'
                        WHEN t > -2 THEN 'inf_neg' ELSE 'inf_lo' END AS tier,
                   CASE WHEN t IS NOT NULL THEN ntile(10) OVER (PARTITION BY ud, month, t IS NOT NULL ORDER BY t) END
                       AS decile
            FROM z
        ) TO '{TIERS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)
    return con.execute(f"SELECT count(*) FROM read_parquet('{TIERS_PATH}')").fetchone()[0]








############################################################
# main
############################################################
#
# Builds the tiers (design windows, or with the test window
# when called as `06_tiers.py test` under the test protocol)
# and summarizes them per universe × month.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    with_test = sys.argv[1:] == ["test"]
    con = study_connect()
    n = build_tiers(con, with_test)
    log(f"tiers: {n:,} (wallet, universe, month) cells")
    summary = con.execute(f"""
        SELECT ud, month, tier, count(*) AS wallets, median(t) AS median_t, min(t) AS min_t, max(t) AS max_t
        FROM read_parquet('{TIERS_PATH}') GROUP BY ALL ORDER BY ALL
    """).df()
    save(summary, "tiers_summary" + ("_test" if with_test else ""))








if __name__ == "__main__":
    main()
