############################################################
#  [*] Scores — research-backed labels on WalletStats
#
#  apply_scores(cur, table) runs inside the nightly rebuild
#  (analytics/wallet_stats.py, STEP 2) on the side table
#  before it is swapped in, so the labels always match the
#  numbers they are derived from.
#
#    skill_tier    — the tier of skill_score (research/skill's
#                    t-score, analytics/skill.py) among the
#                    night's scored wallets outside crypto
#                    up/down: top 1% / top 5% / bottom 5% (the
#                    fractions of research/signals' tiers);
#                    details.skill_pct is the percentile
#    skill_tier_ud — the same inside crypto up/down, on
#                    skill_score_ud
#    archetype     — research/traders' production rules, first
#                    match wins, on the inputs the rebuild put
#                    in details plus the neg-risk set trades
#                    counted here (99.6% of wallets, 93.9% of
#                    volume get the study's own label)
#
#  What they are worth: skill persists, weakly, and the
#  skilled wallets' flow carries a little information beyond
#  the price, almost all of it where the price is stale — no
#  rule built on it survived costs (research/signals). The
#  archetypes describe who trades and who funds whom
#  (research/traders); insider_like is ex post by
#  construction — a label, never a signal. Labels for
#  analysis, not trade triggers.
############################################################


# Skill tiers by percentile rank among the night's scored
# wallets of the universe (top1 is the stricter subset of
# top; a wallet carries its highest)
TIER_PERCENTILES = {"top1": 0.99, "top": 0.95, "bot": 0.05}

# The tiers that count as "skilled" wherever a set is needed
SKILLED = ("top1", "top")


def _num(key):
    return f"coalesce((details->>'{key}')::float, 0)"


# research/traders FINDINGS, production spec A — in order,
# first match wins; everyone else is 'casual'
ARCHETYPES = [
    ("market_maker", f"n_trades >= 1000 AND maker_share >= 0.75 AND {_num('two_sided_share')} >= 0.5"
                     f" AND {_num('round_trip_ratio')} >= 0.25"),
    ("hft_updown_bot", f"updown_share >= 0.8 AND n_trades >= 5000 AND {_num('fills_per_span_day')} >= 100"),
    ("arbitrageur", f"{_num('set_share')} >= 0.3 AND {_num('n_set_events')} >= 5"),
    ("insider_like", f"n_markets <= 10 AND {_num('span_days')} <= 60 AND {_num('max_longshot_win')} >= 10000"
                     f" AND {_num('max_longshot_win')} >= 0.5 * greatest(pnl_resolved, 0)"),
    ("pro_trader", "n_trades >= 5000 AND usd_vol >= 100000"),
    ("whale", f"usd_vol >= 1000000 OR ({_num('mean_fill')} >= 5000 AND n_trades >= 20)"),
    ("updown_retail", "updown_share >= 0.8"),
    ("category_specialist", f"n_markets >= 20 AND {_num('top_cat_share_vol')} >= 0.9"
                            f" AND coalesce(details->>'top_category_vol', 'other') NOT IN ('other', 'crypto_updown')"),
    ("active_retail", "n_markets >= 20 OR usd_vol >= 10000"),
]

# Neg-risk set trades: 3+ outcomes of one neg-risk event
# entered within an hour. Counted per wallet into details
# (n_set_events, set_share = their volume / all volume).
SET_EVENTS_SQL = """
    UPDATE {table} t SET details = t.details || jsonb_build_object(
        'n_set_events', e.n_set_events, 'set_share', e.set_vol / nullif(t.usd_vol, 0))
    FROM (
        SELECT wallet_id, count(*) AS n_set_events, sum(vol) AS set_vol
        FROM (
            SELECT w.wallet_id, sum(w.usd_vol) AS vol
            FROM analytics_walletmarket w
            JOIN polyscanner_market m ON m.id = w.market_id
            WHERE m.neg_risk AND m.event_id IS NOT NULL
            GROUP BY w.wallet_id, m.event_id
            HAVING count(*) >= 3 AND max(w.first_at) - min(w.first_at) <= interval '1 hour'
        ) sets
        GROUP BY wallet_id
    ) e
    WHERE e.wallet_id = t.wallet_id
"""








############################################################
# tier_sql
############################################################
#
# One UPDATE giving every wallet scored on `score` its tier
# and percentile (details key `pct_key`) in the universe.
#
# Used by:
#   - apply_scores (below)
############################################################

def tier_sql(table, score, tier, pct_key):
    cuts = TIER_PERCENTILES
    return f"""
        UPDATE {table} t SET
            {tier} = CASE WHEN x.pr >= {cuts['top1']} THEN 'top1' WHEN x.pr >= {cuts['top']} THEN 'top'
                          WHEN x.pr <= {cuts['bot']} THEN 'bot' END,
            details = t.details || jsonb_build_object('{pct_key}', round(x.pr::numeric, 4))
        FROM (SELECT wallet_id, percent_rank() OVER (ORDER BY {score}) AS pr
              FROM {table} WHERE {score} IS NOT NULL) x
        WHERE x.wallet_id = t.wallet_id
    """








############################################################
# archetype_sql
############################################################
#
# CASE expression of the archetype rules over one
# WalletStats row.
#
# Used by:
#   - apply_scores (below)
############################################################

def archetype_sql():
    whens = " ".join(f"WHEN {condition} THEN '{name}'" for name, condition in ARCHETYPES)
    return f"CASE {whens} ELSE 'casual' END"








############################################################
# apply_scores
############################################################
#
# Labels every wallet of `table` (the rebuild's side table):
# the skill tiers of the scored ones, then the set-trade
# counts (one pass over the neg-risk ledger rows), then the
# archetype of all.
#
# Used by:
#   - analytics/wallet_stats.rebuild_wallet_stats — STEP 2
############################################################

def apply_scores(cur, table):


    # STEP 1: skill tiers, one universe at a time
    # ===========================================
    cur.execute(tier_sql(table, "skill_score", "skill_tier", "skill_pct"))
    cur.execute(tier_sql(table, "skill_score_ud", "skill_tier_ud", "skill_pct_ud"))


    # STEP 2: neg-risk set trades, then the archetypes
    # ================================================
    cur.execute(SET_EVENTS_SQL.format(table=table))
    cur.execute(f"UPDATE {table} SET archetype = {archetype_sql()}")
