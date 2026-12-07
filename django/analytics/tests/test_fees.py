############################################################
#  [*] Fee tests — the measured schedule and its one user
#
#  refresh_fee_rates on hand-made chain fills: fee $ per $
#  of notional per category × direction × price decile
#  (V2 fees in USDC both ways; V1's BUY fees in tokens),
#  maker and stale rows ignored; taker_fee's fallbacks; and
#  live_gaps charging the measured fee in its actionable
#  test.
############################################################


from datetime import timedelta
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.utils import timezone

from analytics.calibration import live_gaps
from analytics.fees import FALLBACK, load_rates, refresh_fee_rates, taker_fee
from analytics.models import CalibrationFit, FeeRate, MarketStats
from polyscanner.models import Market
from polyscanner.tests.support import write_fills

M1, M2 = "0x" + "1" * 64, "0x" + "2" * 64

COLUMNS = ["time", "block_number", "tx_hash", "log_index", "address", "role", "direction",
           "usd_amount", "token_amount", "price", "condition_id", "nonusdc_side", "fee", "exchange", "source"]








############################################################
# FeeTests
############################################################

class FeeTests(TestCase):

    def setUp(self):
        self.now = timezone.now()
        with connection.cursor() as cur:
            cur.execute("DELETE FROM trades")
        for cid, category in ((M1, "sports"), (M2, "crypto_updown")):
            MarketStats.objects.create(market=Market.objects.create(condition_id=cid), category=category,
                                       first_at=self.now, last_at=self.now)


    def fills(self, *rows):
        # Each row: (ago, role, direction, price, usd, cid, fee,
        # side[, exchange code — default 3, the V2 CTF exchange])
        write_fills(COLUMNS, [
            [self.now - ago, 1000 + i, f"{i:064x}", i, f"0x{i:040x}", role, direction,
             usd, usd / price, price, cid, side, fee, (exchange or [3])[0], 1]
            for i, (ago, role, direction, price, usd, cid, fee, side, *exchange) in enumerate(rows)
        ])


    def test_rates_per_category_direction_and_price(self):
        hour = timedelta(hours=1)
        self.fills(
            (hour, "taker", "BUY", 0.55, 100.0, M1, 1.0, "token1"),               # V2: $1 on top of the $100
            (hour, "taker", "SELL", 0.55, 100.0, M1, 0.8, "token1"),              # $0.80 out of the proceeds
            (hour, "taker", "BUY", 0.52, 100.0, M2, 3.7, "token1"),               # $3.70
            (hour, "taker", "BUY", 0.55, 100.0, M1, 2.0, "token1", 1),            # V1: 2 tokens × 0.55 = $1.10
            (hour, "maker", "SELL", 0.55, 100.0, M1, 0.0, "token1"),              # makers pay nothing
            (timedelta(days=10), "taker", "BUY", 0.55, 100.0, M1, 50.0, "token1"),  # outside the week
        )
        with connection.cursor() as cur:
            refresh_fee_rates(cur)
        rate = {(r.grp, r.direction, r.price_bin): (round(r.rate, 6), r.n) for r in FeeRate.objects.all()}
        self.assertEqual(rate[("sports", "BUY", 5)], (round((1.0 + 1.1) / 200, 6), 2))
        self.assertEqual(rate[("sports", "SELL", 5)], (0.008, 1))
        self.assertEqual(rate[("crypto_updown", "BUY", 5)], (0.037, 1))
        self.assertEqual(rate[("all", "BUY", 5)], (round((1.0 + 1.1 + 3.7) / 300, 6), 3))
        self.assertEqual(len(rate), 5)


    def test_taker_fee_falls_back_to_the_pool_then_the_default(self):
        rates = {("sports", "BUY", 5): 0.006, ("all", "BUY", 5): 0.009, ("all", "BUY", 1): 0.004}
        self.assertEqual(taker_fee("sports", "BUY", 0.55, rates), 0.006)
        self.assertEqual(taker_fee("politics", "BUY", 0.55, rates), 0.009)
        self.assertEqual(taker_fee("sports", "BUY", 0.15, rates), 0.004)
        self.assertEqual(taker_fee("sports", "SELL", 0.55, rates), FALLBACK)
        self.assertEqual(taker_fee("sports", "BUY", 1.0, {("all", "BUY", 9): 0.001}), 0.001)


    def test_thin_cells_are_not_trusted(self):
        FeeRate.objects.create(grp="sports", direction="BUY", price_bin=5, rate=0.5, n=3)
        FeeRate.objects.create(grp="all", direction="BUY", price_bin=5, rate=0.007, n=5000)
        self.assertEqual(taker_fee("sports", "BUY", 0.5, load_rates()), 0.007)


    def test_live_gaps_charge_the_measured_fee(self):
        Market.objects.filter(condition_id=M1).update(question="Will it happen?")
        MarketStats.objects.filter(market__condition_id=M1).update(category="politics")
        CalibrationFit.objects.create(grp="politics", anchor="E24h", a=0.5, b=1.0, n=1000)
        minute = timedelta(minutes=1)
        # Takers bought token1 at 0.51 (a maker sold) and sold it at 0.49: p_pit 0.50, half-spread 0.01
        self.fills(
            (minute, "maker", "SELL", 0.51, 10.0, M1, 0.0, "token1"),
            (minute, "maker", "BUY", 0.49, 10.0, M1, 0.0, "token1"),
        )
        # σ(0.5 + logit 0.5) − 0.5 ≈ +0.122: token1 is cheap, bought at its 0.51 ask
        FeeRate.objects.create(grp="politics", direction="BUY", price_bin=5, rate=0.02, n=1000)
        with connection.cursor() as cur:
            [gap] = live_gaps(cur, window_minutes=60)
        self.assertAlmostEqual(gap["edge1"], 0.1225, places=3)
        self.assertAlmostEqual(gap["fee"], 0.02 * 0.51, places=9)
        self.assertTrue(gap["actionable"])

        FeeRate.objects.filter(grp="politics").update(rate=0.25)
        with connection.cursor() as cur:
            [gap] = live_gaps(cur, window_minutes=60)
        self.assertAlmostEqual(gap["fee"], 0.25 * 0.51, places=9)
        self.assertFalse(gap["actionable"])


    def test_unattributed_fills_count_as_other(self):
        # An unattributed fill (no market yet) counts under 'other'
        self.fills((timedelta(hours=1), "taker", "SELL", 0.3, 50.0, None, 0.25, None))
        with mock.patch("analytics.fees.MIN_ROWS", 1), connection.cursor() as cur:
            refresh_fee_rates(cur)
            self.assertEqual(taker_fee("other", "SELL", 0.3), 0.005)
