############################################################
#  [*] calibration/02b_check_snapshots — cache self-check
#
#  Recomputes snapshot rows straight from trades_v (role =
#  'maker') and prints the largest absolute difference
#  against snapshots.parquet: pre-window VWAP, ask / bid
#  token volume, post-window ask cost, last fill time and
#  price. The prefix-sum / ASOF machinery of
#  02_build_snapshots.py is only trusted if these agree to
#  float precision.
#
#  To stay cheap at full scale, each check period samples
#  anchors whose t lies in a short window and whose last
#  fill is under a day old, then scans only those days of
#  tape (the parquet is block-ordered, so the time filter
#  prunes row groups). The all-time USD prefix (usd_cum) is
#  therefore not checked here — the smoke run checks it.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/02b_check_snapshots.py
############################################################


from calib_lib import MARKETS_PATH, SNAPSHOTS_PATH, open_con

N_CHECK = 40
DAY = 86400

# (label, from, to): a sparse 2023 week and a dense 2026 day
PERIODS = [
    ("2023-06", 1685577600, 1686182400),
    ("2026-03", 1773100800, 1773187200),
]








############################################################
# check_period
############################################################
#
# One period: sample N_CHECK snapshot rows with t in
# [t_from, t_to), windows of at most a day and a last fill
# under a day old; recompute them from the tape between
# t_from - 2 days and t_to + 2 days; return per-quantity
# max |diff|.
#
# Used by:
#   - main (below)
############################################################

def check_period(con, t_from, t_to):


    # STEP 1: the sample of snapshot rows
    # ===================================
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE s AS
        SELECT s.*, m.condition_id
        FROM read_parquet('{SNAPSHOTS_PATH}') s JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE s.t >= {t_from} AND s.t < {t_to} AND s.w <= {DAY} AND s.t - s.last_epoch < {DAY}
          AND s.pre_n > 3 AND s.post_n > 0
        ORDER BY hash(s.mkt, s.anchor) LIMIT {N_CHECK}
    """)


    # STEP 2: the same numbers straight from trades_v
    # ===============================================
    return con.execute(f"""
        WITH x AS (
            SELECT s.mkt, s.anchor, s.t, s.w, t.epoch, t.p1, t.tok, t.long1
            FROM trades_v t JOIN s USING (condition_id)
            WHERE t.role = 'maker' AND t.epoch >= {t_from - 2 * DAY} AND t.epoch < {t_to + 2 * DAY}
        ), r AS (
            SELECT mkt, anchor,
                   sum(p1 * tok) FILTER (WHERE epoch >= t - w AND epoch < t) / sum(tok) FILTER (WHERE epoch >= t - w AND epoch < t) AS vwap,
                   sum(tok) FILTER (WHERE epoch >= t - w AND epoch < t AND long1 = -1) AS tok_a,
                   sum(tok) FILTER (WHERE epoch >= t - w AND epoch < t AND long1 = 1) AS tok_b,
                   sum(p1 * tok) FILTER (WHERE epoch >= t AND epoch < t + w AND long1 = -1) AS post_pt_a,
                   max(epoch) FILTER (WHERE epoch < t) AS last_epoch
            FROM x GROUP BY 1, 2
        ), l AS (
            SELECT x.mkt, x.anchor, sum(p1 * tok) / sum(tok) AS last_p1
            FROM x JOIN r USING (mkt, anchor) WHERE x.epoch = r.last_epoch GROUP BY 1, 2
        )
        SELECT count(*) AS n_rows, count(DISTINCT s.anchor) AS n_anchors,
               max(abs(r.vwap - (s.pre_pt_a + s.pre_pt_b) / (s.pre_tok_a + s.pre_tok_b))) AS d_vwap,
               max(abs(coalesce(r.tok_a, 0) - s.pre_tok_a) / greatest(s.pre_tok_a, 1)) AS d_tok_a_rel,
               max(abs(coalesce(r.tok_b, 0) - s.pre_tok_b) / greatest(s.pre_tok_b, 1)) AS d_tok_b_rel,
               max(abs(coalesce(r.post_pt_a, 0) - s.post_pt_a) / greatest(s.post_pt_a, 1)) AS d_post_rel,
               max(abs(r.last_epoch - s.last_epoch)) AS d_last_epoch,
               max(abs(l.last_p1 - s.last_p1)) AS d_last_p1
        FROM s JOIN r USING (mkt, anchor) JOIN l USING (mkt, anchor)
    """).df()








############################################################
# main
############################################################
#
# Runs every check period and prints one line each.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    for label, t_from, t_to in PERIODS:
        d = check_period(con, t_from, t_to).astype(float)
        print(f"{label}: " + ", ".join(f"{k}={v:.3g}" for k, v in d.iloc[0].items()), flush=True)








if __name__ == "__main__":
    main()
