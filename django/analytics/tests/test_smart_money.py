############################################################
#  [*] Smart money tests — the market panel and the scanner
#
#  One hand-made market with holders of every tier: the
#  panel's counts, positions and flows (since open / 24h /
#  1h, taker-only, whale, new-wallet), its top holders, the
#  up/down tiers for an up/down market; refresh_market_
#  signals over live vs resolved markets, and row for row
#  the same table as the single statement it replaced
#  (REFERENCE_SQL) on markets of every kind; both
#  endpoints' shapes, filters and not-ready answers.
############################################################


from datetime import timedelta

from django.db import connection

from analytics.models import MarketSignal, WalletStats
from analytics.smart_money import LIVE_DAYS, RATED_SQL, REFRESH_SQL, market_panel, refresh_market_signals
from polyscanner.models import Market

from .support import wallet_of
from .test_api import M1, M2, M3, M4, W1, W2, W3, W4, ApiTestCase, insert_trades

M5 = "0x" + "a5" * 32
M6 = "0x" + "a6" * 32
W5 = "0x" + "b5" * 20

# refresh_market_signals' query before the live set and the
# rated wallets became temp tables — one statement probing
# analytics_walletstats per ledger row and per fill — kept
# as the reference its output must match, moved onto the
# catalog ids of the rekey (analytics 0015) and nothing
# else: markets by id, each fill's wallet by its address in
# the wallet registry
REFERENCE_SQL = """
    WITH live AS (
        SELECT s.market_id, m.condition_id, s.category, s.last_price1, s.last_at
        FROM analytics_marketstats s
        JOIN polyscanner_market m ON m.id = s.market_id
        WHERE s.last_at >= %(live_since)s
          AND NOT EXISTS (SELECT 1 FROM polyscanner_marketresolution r WHERE r.market_id = s.market_id)
    ), pos AS (
        SELECT w.market_id,
               count(*) FILTER (WHERE w.tok1 > 1) AS n_long, count(*) FILTER (WHERE w.tok1 < -1) AS n_short,
               sum(w.tok1) AS net_tokens, sum(w.usd_long1 - w.usd_short1) AS net_usd_open
        FROM live
        JOIN analytics_walletmarket w ON w.market_id = live.market_id
        JOIN analytics_walletstats ws ON ws.wallet_id = w.wallet_id
        WHERE CASE WHEN live.category = 'crypto_updown' THEN ws.skill_tier_ud ELSE ws.skill_tier END
              IN ('top1', 'top')
        GROUP BY w.market_id
    ), flow AS (
        SELECT f.market_id,
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.tier IN ('top1', 'top')), 0) AS net_usd_24h,
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.tier IN ('top1', 'top') AND f.role = 'taker'), 0)
                   AS taker_usd_24h,
               coalesce(sum(f.long1 * f.usd) FILTER (WHERE f.tier = 'bot'), 0) AS bottom_usd_24h,
               sum(f.usd) AS usd_all_24h
        FROM (
            SELECT live.market_id, t.role, t.usd_amount AS usd,
                   CASE WHEN (t.direction = 'BUY') = (t.nonusdc_side = 'token1') THEN 1 ELSE -1 END AS long1,
                   CASE WHEN live.category = 'crypto_updown' THEN ws.skill_tier_ud ELSE ws.skill_tier END AS tier
            FROM trades t
            JOIN live ON live.condition_id = t.condition_id
            LEFT JOIN analytics_walletstats ws ON ws.wallet_id = t.wallet_id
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
    FROM live
    LEFT JOIN pos ON pos.market_id = live.market_id
    LEFT JOIN flow ON flow.market_id = live.market_id
    WHERE pos.market_id IS NOT NULL OR flow.net_usd_24h <> 0
"""








############################################################
# SmartMoneyTestCase
############################################################
#
# M1 (politics, open): W1 skilled top1 long 500 (net flow
# +300 since open), W2 skilled top short 200 (−150), W3
# bottom tier long 100, W4 unrated long 1000. Last 24h: W1
# took $100 of token1 30 min ago, W2 sold $50 as maker 2 h
# ago, W3 bought $20, W4 a $6000 taker buy (a whale and,
# unrated, a new wallet); plus one fill of W1 two days ago
# outside every window.
############################################################

class SmartMoneyTestCase(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.set_ready()
        self.m1 = self.make_market(M1)
        self.make_stats(M1, category="politics", last=self.now - timedelta(minutes=10), price=0.4)
        long_ago = self.now - timedelta(days=400)
        WalletStats.objects.create(wallet=wallet_of(W1), skill_score=0.05, skill_tier="top1", n_resolved=40,
                                   first_at=long_ago)
        WalletStats.objects.create(wallet=wallet_of(W2), skill_score=0.002, skill_tier="top", n_resolved=15,
                                   first_at=long_ago)
        WalletStats.objects.create(wallet=wallet_of(W3), skill_score=-0.01, skill_tier="bot", n_resolved=12,
                                   first_at=long_ago)
        self.make_position(W1, M1, tok1=500.0, cash=-200.0, usd_long1=300.0)
        self.make_position(W2, M1, tok1=-200.0, cash=-120.0, usd_short1=150.0)
        self.make_position(W3, M1, tok1=100.0, cash=-40.0)
        self.make_position(W4, M1, tok1=1000.0, cash=-400.0)
        insert_trades([
            {"time": self.now - timedelta(minutes=30), "address": W1, "role": "taker", "usd_amount": 100.0},
            {"time": self.now - timedelta(hours=2), "address": W2, "direction": "SELL", "usd_amount": 50.0},
            {"time": self.now - timedelta(hours=3), "address": W3, "usd_amount": 20.0},
            {"time": self.now - timedelta(minutes=10), "address": W4, "role": "taker", "usd_amount": 6000.0},
            {"time": self.now - timedelta(days=2), "address": W1, "usd_amount": 999.0},
        ])








############################################################
# PanelTests
############################################################

class PanelTests(SmartMoneyTestCase):

    def test_positions_and_flows(self):
        with connection.cursor() as cur:
            panel = market_panel(cur, self.m1.id, M1, "politics", now=self.now)
        self.assertEqual(panel["holders"], 4)
        skilled = panel["skilled"]
        self.assertEqual((skilled["n_long"], skilled["n_short"]), (1, 1))
        self.assertEqual((skilled["net_position_tokens"], skilled["net_flow_open"]), (300.0, 150.0))
        self.assertEqual((skilled["net_flow_24h"], skilled["net_flow_1h"], skilled["taker_net_24h"]), (50.0, 100.0, 100.0))
        bottom = panel["bottom"]
        self.assertEqual((bottom["n_long"], bottom["net_position_tokens"], bottom["net_flow_24h"]), (1, 100.0, 20.0))
        self.assertEqual((panel["whales_24h"], panel["new_wallets_24h"]), (6000.0, 6000.0))
        self.assertAlmostEqual(panel["taker_imbalance_24h"], 1.0)
        self.assertEqual(panel["usd_all_24h"], 6170.0)
        self.assertEqual([h["address"] for h in panel["top_holders"]], [W1, W2])


    def test_updown_markets_use_the_updown_tiers(self):
        with connection.cursor() as cur:
            panel = market_panel(cur, self.m1.id, M1, "crypto_updown", now=self.now)
        self.assertEqual((panel["skilled"]["n_long"], panel["skilled"]["n_short"]), (0, 0))
        WalletStats.objects.filter(wallet__address=W2).update(skill_tier_ud="top1", skill_score_ud=0.04)
        with connection.cursor() as cur:
            panel = market_panel(cur, self.m1.id, M1, "crypto_updown", now=self.now)
        self.assertEqual((panel["skilled"]["n_short"], panel["skilled"]["net_position_tokens"]), (1, -200.0))
        self.assertEqual([h["address"] for h in panel["top_holders"]], [W2])


    def test_endpoint(self):
        body = self.get(f"/django/api/markets/{M1}/smart-money")
        self.assertMatchesSchema(body, "SmartMoney")
        self.assertMatchesSchema(body["skilled"], "SmartMoneySkilled")
        self.assertMatchesSchema(body["bottom"], "SmartMoneyBottom")
        self.assertMatchesSchema(body["price"], "SmartMoneyPrice")
        self.assertMatchesSchema(body["top_holders"][0], "SmartMoneyHolder")
        self.assertTrue(body["ready"])
        self.assertEqual((body["domain"], body["price"]["stale_bucket"]), ("main", "5m-1h"))
        self.assertEqual(body["skilled"]["net_flow_open"], 150.0)
        self.assertEqual(body["top_holders"][0]["tier"], "top1")

        self.get("/django/api/markets/0x" + "ee" * 32 + "/smart-money", status=404)
        self.assertBadRequest("/django/api/markets/0x12/smart-money", "condition_id must be")


    def test_not_ready_before_the_stats(self):
        WalletStats.objects.all().delete()
        body = self.get(f"/django/api/markets/{M1}/smart-money")
        self.assertFalse(body["ready"])
        self.assertIsNone(body["skilled"])
        self.assertEqual(body["top_holders"], [])








############################################################
# ScannerTests
############################################################

class ScannerTests(SmartMoneyTestCase):

    def test_refresh_covers_live_unresolved_markets(self):
        # M2: resolved — never in the scanner, however skilled its holders
        self.make_market(M2, winning=0)
        self.make_stats(M2, category="politics")
        self.make_position(W1, M2, tok1=50.0, cash=-20.0)
        with connection.cursor() as cur:
            self.assertEqual(refresh_market_signals(cur, now=self.now), 1)
        row = MarketSignal.objects.get()
        self.assertEqual((row.market.condition_id, row.n_long, row.n_short), (M1, 1, 1))
        self.assertEqual((row.net_tokens, row.net_usd_open, row.net_usd_24h), (300.0, 150.0, 50.0))
        self.assertEqual((row.taker_usd_24h, row.bottom_usd_24h, row.usd_all_24h), (100.0, 20.0, 6170.0))


    def test_same_table_as_the_single_statement(self):
        # Every kind of market beside M1: up/down, read with the
        # up/down tiers (W1 is rated only outside it, W5 holds
        # dust), flow only and not categorized yet — read with
        # the main tiers (M3), flow netting to zero with no
        # skilled holder (M4), stale (M5), resolved (M6)
        WalletStats.objects.filter(wallet__address=W2).update(skill_tier_ud="top", skill_score_ud=0.03)
        WalletStats.objects.filter(wallet__address=W3).update(skill_tier_ud="bot", skill_score_ud=-0.02)
        WalletStats.objects.create(wallet=wallet_of(W5), skill_tier_ud="top1", skill_score_ud=0.08, n_resolved=30)
        for cid in (M2, M3, M4, M5):
            self.make_market(cid)
        self.make_market(M6, winning=1)
        self.make_stats(M2, category="crypto_updown", last=self.now - timedelta(minutes=2), price=0.55)
        self.make_stats(M3, category=None, last=self.now - timedelta(hours=5), price=0.2)
        self.make_stats(M4, category="sports", last=self.now - timedelta(hours=1), price=0.7)
        self.make_stats(M5, category="politics", last=self.now - timedelta(days=LIVE_DAYS + 1), price=0.1)
        self.make_stats(M6, category="politics", last=self.now - timedelta(hours=2), price=0.9)
        self.make_position(W1, M2, tok1=80.0, cash=-40.0, usd_long1=40.0)
        self.make_position(W2, M2, tok1=-30.0, cash=-12.0, usd_short1=12.0)
        self.make_position(W3, M2, tok1=10.0, cash=-5.0, usd_long1=5.0)
        self.make_position(W5, M2, tok1=0.5, cash=-0.2, usd_long1=0.2)
        self.make_position(W4, M3, tok1=60.0, cash=-12.0)
        self.make_position(W1, M5, tok1=70.0, cash=-7.0)
        self.make_position(W1, M6, tok1=90.0, cash=-80.0)
        insert_trades([
            {"time": self.now - timedelta(minutes=40), "condition_id": M2, "address": W2, "role": "taker",
             "nonusdc_side": "token2", "usd_amount": 40.0},
            {"time": self.now - timedelta(hours=6), "condition_id": M2, "address": W3, "direction": "SELL",
             "usd_amount": 15.0},
            {"time": self.now - timedelta(hours=7), "condition_id": M2, "address": W1, "usd_amount": 25.0},
            {"time": self.now - timedelta(hours=8), "condition_id": M3, "address": W1, "role": "taker",
             "usd_amount": 70.0},
            {"time": self.now - timedelta(hours=9), "condition_id": M3, "address": W4, "usd_amount": 5.0},
            {"time": self.now - timedelta(hours=3), "condition_id": M4, "address": W1, "usd_amount": 10.0},
            {"time": self.now - timedelta(hours=4), "condition_id": M4, "address": W1, "direction": "SELL",
             "usd_amount": 10.0},
            {"time": self.now - timedelta(hours=2), "condition_id": M6, "address": W1, "usd_amount": 30.0},
            {"time": self.now - timedelta(hours=30), "condition_id": M2, "address": W2, "usd_amount": 500.0},
        ])

        with connection.cursor() as cur:
            cur.execute(REFERENCE_SQL, {"live_since": self.now - timedelta(days=LIVE_DAYS),
                                        "flow_since": self.now - timedelta(hours=24), "now": self.now})
            want = sorted(cur.fetchall())
            self.assertEqual(refresh_market_signals(cur, now=self.now), len(want))
            # The statement's planner switches do not outlive it
            cur.execute("SELECT current_setting('enable_indexscan'), current_setting('enable_bitmapscan')")
            self.assertEqual(cur.fetchone(), ("on", "on"))
        got = sorted(MarketSignal.objects.values_list(
            "market_id", "n_long", "n_short", "net_tokens", "net_usd_open", "net_usd_24h",
            "taker_usd_24h", "bottom_usd_24h", "usd_all_24h", "last_price1", "last_at"))
        self.assertEqual(got, want)
        ids = dict(Market.objects.values_list("condition_id", "id"))
        self.assertEqual([row[0] for row in got], sorted(ids[cid] for cid in (M1, M2, M3)))
        updown = next(row for row in got if row[0] == ids[M2])
        self.assertEqual(updown[1:9], (0, 1, -29.5, -11.8, -40.0, -40.0, -15.0, 80.0))


    def test_the_long_statement_never_reads_walletstats(self):
        # The swap of the nightly rebuild waits on every reader
        # of analytics_walletstats: only the short RATED_SQL is
        self.assertIn("analytics_walletstats", RATED_SQL)
        self.assertNotIn("analytics_walletstats", REFRESH_SQL)


    def test_endpoint_shape_sorts_and_filters(self):
        self.assertFalse(self.get("/django/api/signals")["ready"])
        with connection.cursor() as cur:
            refresh_market_signals(cur, now=self.now)

        body = self.get("/django/api/signals?min_holders=1")
        self.assertMatchesSchema(body, "Signals")
        self.assertMatchesSchema(body["markets"][0], "SignalMarket")
        self.assertMatchesSchema(body["markets"][0]["skilled"], "SignalSkilled")
        self.assertTrue(body["ready"])
        self.assertEqual(body["markets"][0]["skilled"]["net_flow_open"], 150.0)
        self.assertIn("not trade", body["note"])

        self.assertEqual(self.get("/django/api/signals")["markets"], [])            # default: ≥ 3 skilled holders
        self.assertEqual(len(self.get("/django/api/signals?min_holders=1&sort=lean")["markets"]), 1)
        self.assertEqual(self.get("/django/api/signals?min_holders=1&stale=1h")["markets"], [])
        self.assertEqual(self.get("/django/api/signals?min_holders=1&category=sports")["markets"], [])
        self.assertBadRequest("/django/api/signals?sort=pnl", "sort must be one of")
        self.assertBadRequest("/django/api/signals?stale=2h", "stale must be one of")
