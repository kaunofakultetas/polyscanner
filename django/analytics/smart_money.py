############################################################
#  [*] Smart money — where the skilled wallets stand
#
#  The analytics half of research/signals' production spec:
#  the positions and flow of skilled wallets (the WalletStats
#  skill tiers, analytics/scores.py) market by market. The
#  study found this carries a little information beyond the
#  price — mostly where the price is stale — and that no
#  rule built on it beat costs, with an information half-
#  life of ~5 minutes: panels to read, never triggers.
#
#    market_panel(cur, market_id, condition_id, category) —
#                                one market:
#        skilled and bottom-tier holders (long / short / net
#        position), their net flow since open, over 24h and
#        1h, taker imbalance, whale and new-wallet flow, and
#        the biggest skilled holders
#    refresh_market_signals(cur) — MarketSignal: the skilled
#        positions and 24h flow of every live, unresolved
#        market, for the scanner (cron, hourly)
#
#  A crypto up/down market is read with the up/down tiers,
#  every other with the main ones. A holder counts long or
#  short above 1 token of net token1 position (the study's
#  flat band). Flows are Σ ±usd, + = toward token1.
############################################################


from datetime import datetime, timedelta, timezone

from django.db import transaction

from .models import MarketSignal
from .scores import SKILLED

# Markets the scanner covers: traded within this long and
# not resolved
LIVE_DAYS = 14

# A taker fill this big is a whale's (research/signals)
WHALE_USD = 5000

# A wallet this young at its fill is new (research/signals)
NEW_WALLET = timedelta(days=7)

# The biggest skilled holders a panel lists
TOP_HOLDERS = 10

# Direction of a fill toward token1: +1 bought token1 (or
# sold token2), −1 the reverse
_LONG1 = "CASE WHEN (t.direction = 'BUY') = (t.nonusdc_side = 'token1') THEN 1 ELSE -1 END"

_SKILLED_SQL = "(" + ", ".join(f"'{tier}'" for tier in SKILLED) + ")"

# Every tier the scanner reads: the skilled ones and the
# bottom tier
_RATED_SQL = "(" + ", ".join(f"'{tier}'" for tier in (*SKILLED, "bot")) + ")"








############################################################
# domain_columns
############################################################
#
# (tier column, score column) that rate wallets in a market
# of `category`.
#
# Used by:
#   - market_panel (below), analytics/api (the panel view)
############################################################

def domain_columns(category):
    if category == "crypto_updown":
        return "skill_tier_ud", "skill_score_ud"
    return "skill_tier", "skill_score"








############################################################
# stale_bucket
############################################################
#
# The study's freshness buckets of a market's last fill —
# where its flow increment was measured: nothing when the
# market trades (≤ 5 min), most of it past 24 h.
#
# Used by:
#   - market_panel (below), the scanner view
############################################################

def stale_bucket(last_at, now):
    if last_at is None:
        return None
    age = now - last_at
    if age <= timedelta(minutes=5):
        return "<=5m"
    if age <= timedelta(hours=1):
        return "5m-1h"
    if age <= timedelta(hours=24):
        return "1h-24h"
    return ">24h"








############################################################
# market_panel
############################################################
#
# The smart-money panel of one market (a dict; the view
# rounds and shapes it), given by its catalog id and its
# condition id. Three queries: the market's holders (its
# WalletMarket rows, index on market_id) against the tiers,
# its fills of the last 24h (trades by condition id, literal
# bounds: only the newest chunks, by trades_condition_
# time_idx; each fill's wallet through the wallet table),
# and its biggest skilled holders.
#
# Used by:
#   - analytics/api/markets_views.market_smart_money
############################################################

def market_panel(cur, market_id, condition_id, category, now=None):
    now = now or datetime.now(timezone.utc)
    tier, score = domain_columns(category)

    cur.execute(f"""
        SELECT count(*) FILTER (WHERE sk AND tok1 > 1), count(*) FILTER (WHERE sk AND tok1 < -1),
               coalesce(sum(tok1) FILTER (WHERE sk), 0), coalesce(sum(net) FILTER (WHERE sk), 0),
               coalesce(sum(usd_vol) FILTER (WHERE sk), 0),
               count(*) FILTER (WHERE bt AND tok1 > 1), count(*) FILTER (WHERE bt AND tok1 < -1),
               coalesce(sum(tok1) FILTER (WHERE bt), 0), coalesce(sum(net) FILTER (WHERE bt), 0),
               coalesce(sum(usd_vol), 0), count(*)
        FROM (
            SELECT w.tok1, w.usd_long1 - w.usd_short1 AS net, w.usd_vol,
                   ws.{tier} IN {_SKILLED_SQL} AS sk, ws.{tier} = 'bot' AS bt
            FROM analytics_walletmarket w
            LEFT JOIN analytics_walletstats ws ON ws.wallet_id = w.wallet_id
            WHERE w.market_id = %s
        ) h
    """, [market_id])
    (sk_long, sk_short, sk_tokens, sk_open, sk_vol,
     bt_long, bt_short, bt_tokens, bt_open, all_vol, holders) = cur.fetchone()

    cur.execute(f"""
        SELECT coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.sk), 0),
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.sk AND f.time >= %s), 0),
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.sk AND f.role = 'taker'), 0),
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.bt), 0),
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.role = 'taker' AND f.usd >= {WHALE_USD}), 0),
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.young), 0),
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.role = 'taker'), 0),
               coalesce(sum(f.usd) FILTER (WHERE f.role = 'taker'), 0),
               coalesce(sum(f.usd), 0)
        FROM (
            SELECT t.time, t.role, t.usd_amount AS usd, {_LONG1} AS long1,
                   ws.{tier} IN {_SKILLED_SQL} AS sk, ws.{tier} = 'bot' AS bt,
                   (ws.first_at IS NULL OR ws.first_at > t.time - %s) AS young
            FROM trades t
            LEFT JOIN analytics_walletstats ws ON ws.wallet_id = t.wallet_id
            WHERE t.condition_id = %s AND t.time >= %s AND t.time < %s
        ) f
    """, [now - timedelta(hours=1), NEW_WALLET, condition_id, now - timedelta(hours=24), now])
    (sk_24h, sk_1h, sk_taker_24h, bt_24h, whales_24h, young_24h,
     taker_net_24h, taker_usd_24h, usd_all_24h) = cur.fetchone()

    cur.execute(f"""
        SELECT wl.address, ws.{score}, ws.{tier}, ws.n_resolved, w.tok1, w.usd_long1 - w.usd_short1, w.last_at
        FROM analytics_walletmarket w
        JOIN analytics_walletstats ws ON ws.wallet_id = w.wallet_id
        JOIN polyscanner_wallet wl ON wl.id = w.wallet_id
        WHERE w.market_id = %s AND ws.{tier} IN {_SKILLED_SQL} AND abs(w.tok1) > 1
        ORDER BY abs(w.tok1) * ws.{score} DESC, wl.address
        LIMIT {TOP_HOLDERS}
    """, [market_id])
    top = [{"address": a, "skill": s, "tier": t, "n_resolved": n, "position_tokens": p,
            "net_flow_open": f, "last_trade": at} for a, s, t, n, p, f, at in cur.fetchall()]

    return {
        "holders": holders,
        "skilled": {
            "n_long": sk_long, "n_short": sk_short, "net_position_tokens": sk_tokens,
            "net_flow_open": sk_open, "net_flow_24h": sk_24h, "net_flow_1h": sk_1h,
            "taker_net_24h": sk_taker_24h,
            "imbalance_24h": sk_24h / (usd_all_24h + 100),
            "share_of_volume": sk_vol / (all_vol + 100),
        },
        "bottom": {
            "n_long": bt_long, "n_short": bt_short, "net_position_tokens": bt_tokens,
            "net_flow_open": bt_open, "net_flow_24h": bt_24h,
        },
        "whales_24h": whales_24h,
        "new_wallets_24h": young_24h,
        "taker_imbalance_24h": taker_net_24h / taker_usd_24h if taker_usd_24h else None,
        "usd_all_24h": usd_all_24h,
        "top_holders": top,
    }








############################################################
# refresh_market_signals
############################################################
#
# Rebuilds MarketSignal in one transaction: the live set
# (MarketStats traded within LIVE_DAYS, no resolution), the
# skilled holders' positions of each (one sequential pass
# over WalletMarket), and one pass over the last 24h of
# fills for the tier flows. Returns the rows written.
#
# The live set and the rated wallets (LIVE_SQL, RATED_SQL:
# ~18k markets, ~86k wallet × domain rows of 2.8M wallets)
# are temp tables first, each built and ANALYZEd in a short
# statement of its own; REFRESH_SQL then hash-joins them and
# never touches analytics_walletstats — whose swap by the
# nightly rebuild waits on every reader. As one statement
# with CTEs it took ~19 min every hour, up to its 30-min
# timeout under load: the live CTE was estimated at a few
# hundred markets, which bought a nested loop probing
# analytics_walletstats once per ledger row and once per
# 24h fill.
#
# The ledger is read by one sequential scan, hash-joined to
# the live set — index and bitmap scans are switched off for
# the statement. The live markets' ~4M ledger rows sit one
# per heap page, scattered by the ingestion upserts over
# ~40% of its 62 GB, and this disk reads pages in order
# 10–30x faster than at random (measured: 46k pages/s
# sequential, 1.6k–5k per market through wm_condition_tok1_
# idx, bitmap read-ahead included): reading the whole table
# beats reading those rows. The planner's own costs flip
# between the two with its n_distinct of condition_id
# (several times too low) — hence the switches. Only ~4%
# of those rows are skilled holders. 8 min in all on
# 2026-09-29, under the load that ran the old statement
# into its timeout.
#
# Used by:
#   - the refresh_signals command — cron job "refresh_signals"
############################################################

LIVE_SQL = """
    CREATE TEMP TABLE signal_live AS
    SELECT s.market_id, m.condition_id, s.category, s.last_price1, s.last_at
    FROM analytics_marketstats s
    JOIN polyscanner_market m ON m.id = s.market_id
    WHERE s.last_at >= %(live_since)s
      AND NOT EXISTS (SELECT 1 FROM polyscanner_marketresolution r WHERE r.market_id = s.market_id)
"""

# One row per wallet and domain (ud: the crypto up/down
# tiers) whose tier the scanner reads — skilled or bottom;
# every other wallet's fills count in usd_all_24h only. By
# the wallet id the ledger and the raw fills both carry
RATED_SQL = f"""
    CREATE TEMP TABLE signal_rated AS
    SELECT ws.wallet_id, d.ud, d.tier
    FROM analytics_walletstats ws
    CROSS JOIN LATERAL (VALUES (false, ws.skill_tier), (true, ws.skill_tier_ud)) d (ud, tier)
    WHERE d.tier IN {_RATED_SQL}
"""

REFRESH_SQL = f"""
    WITH pos AS (
        SELECT w.market_id,
               count(*) FILTER (WHERE w.tok1 > 1) AS n_long, count(*) FILTER (WHERE w.tok1 < -1) AS n_short,
               sum(w.tok1) AS net_tokens, sum(w.usd_long1 - w.usd_short1) AS net_usd_open
        FROM signal_live live
        JOIN analytics_walletmarket w ON w.market_id = live.market_id
        JOIN signal_rated k ON k.wallet_id = w.wallet_id AND k.ud = coalesce(live.category = 'crypto_updown', false)
        WHERE k.tier IN {_SKILLED_SQL}
        GROUP BY w.market_id
    ), flow AS (
        SELECT f.market_id,
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.tier IN {_SKILLED_SQL}), 0) AS net_usd_24h,
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.tier IN {_SKILLED_SQL} AND f.role = 'taker'), 0)
                   AS taker_usd_24h,
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.tier = 'bot'), 0) AS bottom_usd_24h,
               sum(f.usd) AS usd_all_24h
        FROM (
            SELECT live.market_id, t.role, t.usd_amount AS usd, {_LONG1} AS long1, k.tier
            FROM trades t
            JOIN signal_live live ON live.condition_id = t.condition_id
            LEFT JOIN signal_rated k ON k.wallet_id = t.wallet_id AND k.ud = coalesce(live.category = 'crypto_updown', false)
            WHERE t.time >= %(flow_since)s AND t.time < %(now)s
        ) f
        GROUP BY f.market_id
    )
    SELECT live.market_id,
           coalesce(pos.n_long, 0), coalesce(pos.n_short, 0),
           coalesce(pos.net_tokens, 0), coalesce(pos.net_usd_open, 0),
           coalesce(flow.net_usd_24h, 0), coalesce(flow.taker_usd_24h, 0),
           coalesce(flow.bottom_usd_24h, 0), coalesce(flow.usd_all_24h, 0),
           live.last_price1, live.last_at
    FROM signal_live live
    LEFT JOIN pos ON pos.market_id = live.market_id
    LEFT JOIN flow ON flow.market_id = live.market_id
    WHERE pos.market_id IS NOT NULL OR flow.net_usd_24h <> 0
"""


def refresh_market_signals(cur, now=None):
    now = now or datetime.now(timezone.utc)


    # STEP 1: the live set and the rated wallets, each a
    # short statement (on autocommit, the read lock on
    # analytics_walletstats ends with RATED_SQL's)
    # ==================================================
    cur.execute("DROP TABLE IF EXISTS signal_live")
    cur.execute("DROP TABLE IF EXISTS signal_rated")
    cur.execute(LIVE_SQL, {"live_since": now - timedelta(days=LIVE_DAYS)})
    cur.execute("ANALYZE signal_live")
    cur.execute(RATED_SQL)
    cur.execute("ANALYZE signal_rated")


    # STEP 2: positions and flows per live market, index
    # and bitmap scans off (restored before the transaction
    # ends: in an outer one, a local setting would outlive
    # it)
    # =====================================================
    with transaction.atomic():
        cur.execute("SELECT current_setting('enable_indexscan'), current_setting('enable_bitmapscan')")
        indexscan, bitmapscan = cur.fetchone()
        cur.execute("SELECT set_config('enable_indexscan', 'off', true), set_config('enable_bitmapscan', 'off', true)")
        cur.execute(REFRESH_SQL, {"flow_since": now - timedelta(hours=24), "now": now})
        rows = cur.fetchall()
        cur.execute("SELECT set_config('enable_indexscan', %s, true), set_config('enable_bitmapscan', %s, true)",
                    [indexscan, bitmapscan])
    cur.execute("DROP TABLE signal_live")
    cur.execute("DROP TABLE signal_rated")


    # STEP 3: replace the table in one transaction
    # ============================================
    with transaction.atomic():
        MarketSignal.objects.all().delete()
        MarketSignal.objects.bulk_create([
            MarketSignal(market_id=market_id, n_long=n_long, n_short=n_short,
                         net_tokens=net_tokens, net_usd_open=net_usd_open, net_usd_24h=net_usd_24h,
                         taker_usd_24h=taker_usd_24h, bottom_usd_24h=bottom_usd_24h, usd_all_24h=usd_all_24h,
                         last_price1=last_price1, last_at=last_at, computed_at=now)
            for (market_id, n_long, n_short, net_tokens, net_usd_open, net_usd_24h, taker_usd_24h,
                 bottom_usd_24h, usd_all_24h, last_price1, last_at) in rows
        ], batch_size=5000)
    return len(rows)
