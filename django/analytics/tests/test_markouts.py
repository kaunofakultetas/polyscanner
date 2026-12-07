############################################################
#  [*] Markout tests — the folds behind informed_score
#
#  Database tests on the real trades hypertable of the
#  throwaway TimescaleDB (runTests.sh), against markouts
#  worked out by hand:
#
#    - a taker fill's +1h markout: the last maker-fill minute
#      bar of its hour (token-weighted, token2 prices as
#      1 − p, the next chunk's bars at a chunk's end), its
#      sign by token1-equivalent direction, the payout when
#      the market resolved and went quiet first; fills with
#      neither are not counted
#    - each chunk folds exactly once, oldest first, only
#      once final (settled, behind the backfill frontier),
#      at least one per run whatever the budget
#    - a resolved market collapses into the wallet's moments
#      once quiet for a day behind the folds; open ones stay
#    - informed_score(_ud) from the moments and the open
#      rows: the t-statistic, its floors, its tiers — through
#      the nightly rebuild
############################################################


import math
import statistics
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.db import connection
from django.test import TestCase

from analytics.markouts import refresh
from analytics.models import AnalyticsState, MarketStats, MarkoutChunk, WalletInformed, WalletMarket, WalletMarkout, WalletStats
from analytics.wallet_stats import rebuild_wallet_stats
from polyscanner.models import Market, MarketResolution, ScanSegment
from polyscanner.tests.support import write_fills

from .support import market_of, wallet_of

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
WEEK = timedelta(days=7)
MINUTE = timedelta(minutes=1)
W1, W2, W3 = "0x" + "a1" * 20, "0x" + "a2" * 20, "0x" + "a3" * 20

# InformedScoreTests' scored wallets
X1, X2, X3, X4, X5, X6, X7 = (f"0x{n:040x}" for n in range(1, 8))

COLUMNS = ["time", "block_number", "tx_hash", "log_index", "address", "role", "direction",
           "usd_amount", "token_amount", "price", "condition_id", "nonusdc_side", "source"]








############################################################
# FakeRpc
############################################################
#
# block_timestamps answers every block with one timestamp:
# where the test puts the backfill frontier.
############################################################

class FakeRpc:
    frontier = None


    def block_timestamps(self, blocks):
        return {b: int(self.frontier.timestamp()) for b in blocks}








############################################################
# MarkoutTestCase
############################################################
#
# A clean trades table and a week-aligned chunk ten weeks
# back (chunks are Thursday-aligned 7-day ranges).
############################################################

class MarkoutTestCase(TestCase):

    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.start = EPOCH + (self.now - 10 * WEEK - EPOCH) // WEEK * WEEK
        self.end = self.start + WEEK
        self.t0 = self.start + timedelta(days=2, hours=10, seconds=30)
        AnalyticsState.objects.update_or_create(name="aggregates_ready", defaults={"enabled": True})
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")
        self.rows = 0


    def market(self, n, category="politics", won=None, resolved_at=None, last_at=None):
        cid = "0x" + format(n, "064x")
        market = Market.objects.create(condition_id=cid, question=f"M{n}")
        if won is not None:
            MarketResolution.objects.create(market=market, winning_index=0 if won else 1,
                                            payout_numerators=[1, 0] if won else [0, 1],
                                            resolved_at=resolved_at, source="chain" if resolved_at else "catalog")
        MarketStats.objects.create(market=market, category=category, first_at=self.start, last_at=last_at or self.now)
        return cid


    def fill(self, at, role, direction, price, tokens, cid, side="token1", address=W1):
        # The signer in the wallet registry, as the ingestion
        # hook registers every fill's — the fold looks it up
        wallet_of(address)
        self.rows += 1
        write_fills(COLUMNS, [[
            at, 1000 + self.rows, f"{self.rows:064x}", self.rows, address, role, direction,
            price * tokens, tokens, price, cid, side, 1,
        ]])


    def refresh(self, budget=3600, now=None):
        with connection.cursor() as cur:
            return refresh(cur, budget=budget, now=now or self.now)


    def open_rows(self):
        return {(r.market.condition_id, r.wallet.address): (r.n, round(r.mo_sum, 9))
                for r in WalletMarkout.objects.select_related("market", "wallet")}


    def moments(self):
        return {(r.wallet.address, r.updown): (r.markets, r.fills, round(r.sx, 9), round(r.sxx, 9))
                for r in WalletInformed.objects.select_related("wallet")}








############################################################
# FoldTests
############################################################

class FoldTests(MarkoutTestCase):

    def test_markouts_by_hand(self):
        t0 = self.t0
        a = self.market(1)                                                       # open all along
        b = self.market(2, "sports", won=True, resolved_at=t0 + 30 * MINUTE, last_at=t0 + 5 * MINUTE)
        c = self.market(3, "crypto_updown", won=False, resolved_at=t0 + 6 * MINUTE, last_at=t0 + 3 * MINUTE)
        d = self.market(4)                                                       # no maker fill at all
        e = self.market(5)                                                       # a fill at the chunk's end

        # A: bars at t0 (0.40), t0+20m (token-weighted: 300 ×
        # 0.50 and 100 token2 @ 0.45 = 0.55 → 0.5125), t0+2h (0.90)
        self.fill(t0, "maker", "SELL", 0.40, 100, a, address=W2)
        self.fill(t0 + 20 * MINUTE, "maker", "SELL", 0.50, 300, a, address=W2)
        self.fill(t0 + 20 * MINUTE, "maker", "BUY", 0.45, 100, a, side="token2", address=W2)
        self.fill(t0 + 120 * MINUTE, "maker", "SELL", 0.90, 10, a, address=W2)
        self.fill(t0, "taker", "BUY", 0.40, 100, a)                              # +1 · (0.5125 − 0.40)
        self.fill(t0 + 10 * MINUTE, "taker", "SELL", 0.45, 50, a)                # −1 · (0.5125 − 0.45)
        self.fill(t0 + 100 * MINUTE, "taker", "BUY", 0.20, 10, a, side="token2")  # −1 · (0.90 − 0.80)

        # B resolved to token1 and went quiet within the hour:
        # the payout, not the bar
        self.fill(t0, "maker", "SELL", 0.80, 10, b, address=W2)
        self.fill(t0, "taker", "BUY", 0.80, 10, b)                                # +1 · (1 − 0.80)

        # C (up/down) resolved to token2
        self.fill(t0, "maker", "SELL", 0.30, 10, c, address=W1)
        self.fill(t0, "taker", "BUY", 0.30, 10, c, address=W2)                   # +1 · (0 − 0.30)

        # D: no bar, no payout — not counted; no market — ignored
        self.fill(t0, "taker", "BUY", 0.50, 10, d, address=W2)
        self.fill(t0, "taker", "BUY", 0.50, 10, None, address=W2)

        # E: five minutes before the chunk's end, the bar 20
        # minutes into the next chunk
        self.fill(self.end - 5 * MINUTE, "maker", "SELL", 0.50, 10, e, address=W2)
        self.fill(self.end + 20 * MINUTE, "maker", "SELL", 0.60, 10, e, address=W2)
        self.fill(self.end - 5 * MINUTE, "taker", "BUY", 0.50, 10, e, address=W3)  # +1 · (0.60 − 0.50)

        self.assertEqual(self.refresh(), (2, 6))
        self.assertEqual(self.open_rows(), {
            (a, W1): (3, round(0.1125 - 0.0625 - 0.10, 9)),
            (e, W3): (1, 0.1),
        })
        # B and C resolved and went quiet a day before the end
        # of the folds: collapsed, per universe
        self.assertEqual(self.moments(), {
            (W1, False): (1, 1, 0.2, 0.04),
            (W2, True): (1, 1, -0.3, 0.09),
        })
        self.assertEqual([(c.range_start, c.fills) for c in MarkoutChunk.objects.order_by("range_start")],
                         [(self.start, 6), (self.end, 0)])


    def test_each_chunk_folds_once_and_only_when_final(self):
        a = self.market(1)
        self.fill(self.t0, "maker", "SELL", 0.40, 100, a, address=W2)
        self.fill(self.t0, "taker", "BUY", 0.40, 100, a)
        self.fill(self.now - timedelta(days=3), "maker", "SELL", 0.40, 100, a, address=W2)
        self.fill(self.now - timedelta(days=3), "taker", "BUY", 0.40, 100, a)

        # The backfill frontier half a day past the chunk's end:
        # its rows may still change
        ScanSegment.objects.create(stream="fills", start_block=1000, end_block=1999, next_block=1500)
        with mock.patch("analytics.markouts.PolygonRpc", FakeRpc):
            FakeRpc.frontier = self.end + timedelta(hours=12)
            self.assertEqual(self.refresh(), (0, 0))
            FakeRpc.frontier = self.end + timedelta(days=2)
            self.assertEqual(self.refresh(), (1, 1))

        # Backfill done: settled chunks only, never twice
        ScanSegment.objects.update(status="done")
        self.assertEqual(self.refresh(), (0, 0))
        self.assertEqual(self.open_rows(), {(a, W1): (1, 0.0)})
        self.assertEqual(self.refresh(now=self.now + timedelta(days=30)), (1, 1))
        self.assertEqual(self.open_rows(), {(a, W1): (2, 0.0)})


    def test_budget_and_the_collapse_margin(self):
        # F resolved (catalog: no resolution time) and quiet 12h
        # before the first chunk's end: open after that chunk,
        # collapsed by the next one
        f = self.market(6, won=True, last_at=self.end - timedelta(hours=12))
        self.fill(self.end - timedelta(hours=12), "maker", "SELL", 0.50, 10, f, address=W2)
        self.fill(self.end - timedelta(hours=12), "taker", "BUY", 0.50, 10, f)
        self.fill(self.end + timedelta(days=1), "maker", "SELL", 0.50, 10, self.market(7), address=W2)

        # Budget spent: still one chunk per run
        self.assertEqual(self.refresh(budget=0), (1, 1))
        self.assertEqual(self.open_rows(), {(f, W1): (1, 0.5)})
        self.assertEqual(self.refresh(budget=0), (1, 0))
        self.assertEqual(self.open_rows(), {})
        self.assertEqual(self.moments(), {(W1, False): (1, 1, 0.5, 0.25)})








############################################################
# InformedScoreTests
############################################################

class InformedScoreTests(MarkoutTestCase):

    def wallet(self, address, closed=(), opened=(), updown=False):
        # closed: per-market means already collapsed (4 fills
        # each); opened: (fills, mo_sum) still open, one market
        # each. A WalletMarket row makes the rebuild see it.
        wallet = wallet_of(address)
        if closed:
            WalletInformed.objects.create(wallet=wallet, updown=updown, markets=len(closed),
                                          fills=4 * len(closed), sx=sum(closed), sxx=sum(x * x for x in closed))
        for n, mo_sum in opened:
            cid = self.market(100 + WalletMarkout.objects.count(), "crypto_updown" if updown else "politics")
            WalletMarkout.objects.create(market=market_of(cid), wallet=wallet, n=n, mo_sum=mo_sum)
        WalletMarket.objects.get_or_create(wallet=wallet, market=market_of("0x" + "f" * 64), defaults={
            "n_trades": 1, "usd_buy": 100.0, "first_at": self.now, "last_at": self.now})
        return list(closed) + [mo_sum / n for n, mo_sum in opened]


    def expected(self, xs):
        return statistics.mean(xs) / (statistics.stdev(xs) / math.sqrt(len(xs)))


    def test_the_t_statistic_its_floors_and_tiers(self):
        best = self.wallet(X1, closed=[0.1, 0.05, 0.2], opened=[(4, 0.4), (4, -0.2)])   # 5 markets, 20 fills
        worse = self.wallet(X2, closed=[0.1, -0.1, 0.0, 0.05, -0.02])
        self.wallet(X3, closed=[0.1, 0.2, 0.3, 0.4], opened=[(3, 0.3)])                  # 19 fills
        self.wallet(X4, closed=[0.1, 0.2, 0.3], opened=[(10, 1.0)])                      # 4 markets
        self.wallet(X5, closed=[0.25] * 5)                                               # no variance
        updown = self.wallet(X6, closed=[0.3, 0.1, 0.2, 0.25, 0.05, 0.15], updown=True)
        self.wallet(X7, closed=[0.1, -0.2, 0.05, 0.0, -0.1], updown=True)
        self.wallet(X6, closed=[0.1, 0.2], opened=[(4, 0.4)])                            # 3 markets outside

        rebuild_wallet_stats()
        stats = {s.wallet.address: s for s in WalletStats.objects.select_related("wallet")}
        self.assertAlmostEqual(stats[X1].informed_score, self.expected(best), places=9)
        self.assertAlmostEqual(stats[X2].informed_score, self.expected(worse), places=9)
        for address in (X3, X4, X5, X6):
            self.assertIsNone(stats[address].informed_score, address)
        self.assertAlmostEqual(stats[X6].informed_score_ud, self.expected(updown), places=9)
        self.assertIsNone(stats[X1].informed_score_ud)

        details = stats[X1].details
        self.assertEqual((details["informed_markets"], details["informed_fills"]), (5, 20))
        self.assertEqual((details["informed_pct"], details["informed_tier"]), (1.0, "informed"))
        self.assertEqual((stats[X2].details["informed_pct"], stats[X2].details["informed_tier"]), (0.0, ""))
        self.assertEqual(stats[X6].details["informed_tier_ud"], "informed")
        self.assertEqual(stats[X7].details["informed_tier_ud"], "")
        self.assertEqual(stats[X6].details["informed_markets"], 3)
        self.assertNotIn("informed_tier", stats[X3].details)


    def test_no_scores_while_final_chunks_wait(self):
        self.wallet(X1, closed=[0.1, 0.05, 0.2], opened=[(4, 0.4), (4, -0.2)])
        self.fill(self.t0, "maker", "SELL", 0.40, 100, self.market(1), address=W2)   # a final chunk, unfolded
        rebuild_wallet_stats()
        self.assertIsNone(WalletStats.objects.get(wallet__address=X1).informed_score)

        self.refresh()
        rebuild_wallet_stats()
        self.assertIsNotNone(WalletStats.objects.get(wallet__address=X1).informed_score)
