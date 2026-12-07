############################################################
#  [*] Skill — research/skill's wallet skill t-score
#
#  apply_skill(cur, table) fills skill_score (outside crypto
#  up/down) and skill_score_ud (inside) of the rebuild's side
#  table: the cluster-robust t-statistic of a wallet's ROI
#  over its resolved markets (research/skill FINDINGS §7–8,
#  its `tstat_roi`):
#
#    units   — the wallet's resolved positions grouped into
#              clusters that resolve together: the event (a
#              neg-risk group is one), or the market itself
#              when it has none; in crypto up/down the
#              window's end minute (the last trade's when the
#              window is unknown)
#    roi     — P / U, Σ PnL over Σ turnover
#    v       — the ratio's sampling variance: the wallet's
#              own (cluster-robust) blended with the pooled
#              variance of its turnover stratum, K = 5 units
#              of prior weight, floored by the fair-price
#              variance of its held positions (VP / U²) so a
#              lucky streak of binary outcomes cannot fake
#              precision
#    score   — roi / √v, NULL under MIN_UNITS clusters
#
#  Out of sample the top 1,000 wallets by this score earned
#  +1.84% [1.30, 2.36] next quarter (2023–25) and +2.67%
#  [2.34, 3.01] in the 2026 hold-out, against +1.08% / +1.48%
#  [−0.95, 3.90] for research/signals' shrunk ROI it
#  replaces. The study's recommended variant also demands a
#  positive dollar edge (tstat_roi_g, +1.89% / +2.57%); that
#  needs Σ long1·usd·p1 per wallet × market, which the ledger
#  does not carry — and the guard was chosen after the hold-
#  out had been seen.
############################################################


# Clusters a wallet needs before it is scored (the study:
# no predictive power under ~10–20)
MIN_UNITS = 20

# Prior weight of the pooled variance, in units
K = 5

# Turnover strata of the pooled variance: [0, 1k), [1k, 10k),
# [10k, 100k), [100k, 1M), ≥ 1M — and the wallets a stratum
# needs for its own median (else the universe's)
STRATA = "ARRAY[1e3, 1e4, 1e5, 1e6]::float8[]"
MIN_POOL = 30

# Per wallet and universe: n clusters and the moments of the
# per-cluster PnL p and turnover u (P, U, PP, PU, UU), plus
# the fair-price payoff variance of the held positions (VP:
# tok1² · p_net · (1 − p_net), p_net the entry VWAP of the
# side held). The wallet × cluster groups are far too many
# for memory, so their grouping spills its input to temp
# files: OFFSET 0 keeps the positions a subquery of their
# own, so what spills is the six columns the grouping reads
# rather than the ledger columns they are computed from.
UNITS_SQL = f"""
    CREATE TEMP TABLE skill_wallet AS
    SELECT wallet_id, ud, count(*) AS n, sum(p) AS P, sum(u) AS U,
           sum(p * p) AS PP, sum(p * u) AS PU, sum(u * u) AS UU, coalesce(sum(vp), 0) AS VP
    FROM (
        SELECT wallet_id, ud, cid, sum(p) AS p, sum(u) AS u, sum(vp) AS vp
        FROM (
            SELECT w.wallet_id, coalesce(s.category, '') = 'crypto_updown' AS ud,
                   CASE WHEN coalesce(s.category, '') = 'crypto_updown'
                        THEN date_trunc('minute', coalesce(uw."end", s.last_at))::text
                        ELSE coalesce('e' || m.event_id, 'm' || w.market_id) END AS cid,
                   w.cash + w.tok1 * CASE r.winning_index WHEN 0 THEN 1.0 ELSE 0.0 END AS p,
                   w.usd_vol AS u,
                   w.tok1 * w.tok1 * w.p_net * (1 - w.p_net) AS vp
            FROM (
                SELECT w.*, least(greatest(CASE WHEN w.tok1 > 0 THEN w.ptok_long1 / nullif(w.tok_long1, 0)
                                                ELSE w.ptok_short1 / nullif(w.tok_short1, 0) END, 0), 1) AS p_net
                FROM analytics_walletmarket w
            ) w
            JOIN polyscanner_market m ON m.id = w.market_id
            JOIN polyscanner_marketresolution r ON r.market_id = w.market_id AND r.winning_index IN (0, 1)
            LEFT JOIN analytics_marketstats s ON s.market_id = w.market_id
            LEFT JOIN updown_window uw ON uw.condition_id = m.condition_id
            OFFSET 0
        ) positions
        GROUP BY 1, 2, 3
    ) units
    GROUP BY wallet_id, ud
"""

# The score of every wallet with enough clusters: resid is
# the cluster residual sum PP − 2·roi·PU + roi²·UU, s2 its
# per-dollar² form whose stratum median is the pooled
# variance (research/skill wf_lib.ratio_variance, exactly)
SCORE_SQL = f"""
    WITH sw AS (
        SELECT wallet_id, ud, n, P / U AS roi, U, UU, VP,
               greatest(PP - 2 * (P / U) * PU + (P / U) * (P / U) * UU, 0) AS resid,
               width_bucket(U, {STRATA}) AS stratum
        FROM skill_wallet WHERE U > 0 AND UU > 0
    ), strata AS (
        SELECT ud, stratum, count(*) AS wallets, percentile_cont(0.5) WITHIN GROUP (ORDER BY resid / UU) AS s2
        FROM sw WHERE n >= 5 GROUP BY 1, 2
    ), overall AS (
        SELECT ud, percentile_cont(0.5) WITHIN GROUP (ORDER BY resid / UU) AS s2
        FROM sw WHERE n >= 5 GROUP BY 1
    ), v AS (
        SELECT sw.wallet_id, sw.ud, sw.n, sw.roi,
               greatest(
                   (sw.n * CASE WHEN sw.n >= 2 THEN sw.resid / (sw.U * sw.U) * sw.n / (sw.n - 1) ELSE 0 END
                    + {K} * coalesce(CASE WHEN st.wallets >= {MIN_POOL} THEN st.s2 END, o.s2, 0) * sw.UU / (sw.U * sw.U))
                   / (sw.n + {K}),
                   sw.VP / (sw.U * sw.U)) AS var
        FROM sw
        LEFT JOIN strata st ON st.ud = sw.ud AND st.stratum = sw.stratum
        LEFT JOIN overall o ON o.ud = sw.ud
    )
    SELECT wallet_id, ud, n, CASE WHEN n >= {MIN_UNITS} AND var > 0 THEN roi / sqrt(var) END AS score
    FROM v
"""








############################################################
# apply_skill
############################################################
#
# Scores every wallet of `table` in both universes and
# records its cluster count (details.skill_units /
# skill_units_ud). One more pass over the resolved ledger
# rows (the cluster grouping needs its own GROUP BY), then
# small in-memory work over one row per wallet.
#
# Used by:
#   - analytics/wallet_stats.rebuild_wallet_stats — STEP 2
############################################################

def apply_skill(cur, table):
    cur.execute("DROP TABLE IF EXISTS skill_wallet")
    cur.execute("DROP TABLE IF EXISTS skill_scores")
    cur.execute(UNITS_SQL)
    cur.execute(f"CREATE TEMP TABLE skill_scores AS {SCORE_SQL}")
    cur.execute(f"""
        UPDATE {table} t SET
            skill_score = m.score,
            skill_score_ud = u.score,
            details = t.details || jsonb_strip_nulls(jsonb_build_object('skill_units', m.n, 'skill_units_ud', u.n))
        FROM (SELECT DISTINCT wallet_id FROM skill_scores) a
        LEFT JOIN skill_scores m ON m.wallet_id = a.wallet_id AND NOT m.ud
        LEFT JOIN skill_scores u ON u.wallet_id = a.wallet_id AND u.ud
        WHERE t.wallet_id = a.wallet_id
    """)
    cur.execute("DROP TABLE skill_wallet")
    cur.execute("DROP TABLE skill_scores")
