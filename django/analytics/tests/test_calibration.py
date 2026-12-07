############################################################
#  [*] Calibration tests — horizon labels, groups, the math
#
#  Pins analytics/calibration.py to research/calibration's
#  production spec: the up/down window rules (including the
#  slug shapes markets_v's own pattern misses), the group a
#  market's fit comes from, the recalibration identity, and
#  seed_fits picking exactly the point-in-time E24h / W10
#  rows. Pure SimpleTestCases except the seeding test.
############################################################


import math
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase

from analytics.calibration import group_of, recalibrate, seed_fits, updown_horizon
from analytics.models import CalibrationFit








############################################################
# HorizonTests
############################################################

class HorizonTests(SimpleTestCase):

    def test_slug_and_question_shapes(self):
        cases = [
            ("btc-updown-5m-1773217200", "", "5m"),
            ("eth-updown-15m-1773441000", "", "15m"),
            ("btc-up-or-down-15m-1759000000", "", "15m"),
            ("sol-updown-4h-1773000000", "", "4h"),
            ("", "Bitcoin Up or Down - June 7, 7 PM ET", "1h"),
            ("", "Bitcoin Up or Down - June 7, 7AM ET", "1h"),
            ("", "Bitcoin Up or Down - March 11, 4:20AM-4:25AM ET", "5m"),
            ("", "XRP Up or Down - March 13, 6:30PM-6:45PM ET", "15m"),
            ("", "Solana Up or Down - March 12, 11:45PM-12:00AM ET", "15m"),
            ("", "Ethereum Up or Down - May 2, 8:00AM-12:00PM ET", "4h"),
            ("", "Ethereum Up or Down on March 3?", "1d"),
            ("will-btc-hit-100k", "Will BTC hit $100k?", None),
        ]
        for slug, question, want in cases:
            with self.subTest(slug=slug, question=question):
                self.assertEqual(updown_horizon(slug, question), want)








############################################################
# GroupTests
############################################################

class GroupTests(SimpleTestCase):

    FITS = {("all_ex_updown", "E24h"): 1, ("politics", "E24h"): 1, ("updown_5m", "W10"): 1}


    def test_category_fit_then_pooled_fallback(self):
        self.assertEqual(group_of("politics", "", "Q", self.FITS), ("politics", "E24h"))
        self.assertEqual(group_of("weather", "", "Q", self.FITS), ("all_ex_updown", "E24h"))
        self.assertEqual(group_of("", "", "", self.FITS), ("all_ex_updown", "E24h"))


    def test_updown_needs_a_known_window(self):
        self.assertEqual(group_of("crypto_updown", "btc-updown-5m-1", "", self.FITS), ("updown_5m", "W10"))
        # No window (chain-only market) or no fit for it: no group
        self.assertIsNone(group_of("crypto_updown", "", "", self.FITS))
        self.assertIsNone(group_of("crypto_updown", "btc-updown-15m-1", "", self.FITS))








############################################################
# RecalibrateTests
############################################################

class RecalibrateTests(SimpleTestCase):

    def test_identity_fit_returns_the_price(self):
        for p in (0.05, 0.3, 0.5, 0.9):
            self.assertAlmostEqual(recalibrate(p, 0.0, 1.0), p, places=12)


    def test_steeper_slope_pushes_away_from_one_half(self):
        self.assertLess(recalibrate(0.2, 0.0, 1.2), 0.2)
        self.assertGreater(recalibrate(0.8, 0.0, 1.2), 0.8)
        self.assertAlmostEqual(recalibrate(0.5, 0.0, 1.2), 0.5, places=12)


    def test_negative_intercept_cheapens_token1(self):
        self.assertAlmostEqual(recalibrate(0.5, -0.1, 1.0), 1 / (1 + math.exp(0.1)), places=12)


    def test_extremes_are_clamped(self):
        self.assertTrue(0 < recalibrate(0.0, 0.0, 1.0) < 0.01)
        self.assertTrue(0.99 < recalibrate(1.0, 0.0, 1.0) < 1)








############################################################
# SeedFitsTests
############################################################

class SeedFitsTests(TestCase):

    def test_only_point_in_time_rows_at_the_right_anchor(self):
        columns = ["scope", "anchor", "src", "n", "slope", "slope_lo", "slope_hi",
                   "intercept", "intercept_lo", "intercept_hi"]
        rows = [
            ["politics", "E24h", "pit", 1344, 0.97, 0.85, 1.09, -0.17, -0.3, -0.05],
            ["politics", "E24h", "any", 9999, 0.90, 0.8, 1.0, -0.2, -0.3, -0.1],
            ["politics", "E7d", "pit", 500, 1.1, 1.0, 1.2, 0.0, -0.1, 0.1],
            ["updown_5m", "W10", "pit", 61974, 1.085, 1.068, 1.102, -0.011, -0.02, 0.0],
            ["updown_5m", "E24h", "pit", 10, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0],
        ]
        written = seed_fits(SimpleNamespace(columns=columns, rows=rows))
        self.assertEqual(written, 2)
        self.assertEqual(set(CalibrationFit.objects.values_list("grp", "anchor")),
                         {("politics", "E24h"), ("updown_5m", "W10")})
        fit = CalibrationFit.objects.get(grp="politics")
        self.assertEqual((fit.a, fit.b, fit.n, fit.source), (-0.17, 0.97, 1344, "research"))

        # Re-seeding updates in place
        rows[0][4] = 1.01
        seed_fits(SimpleNamespace(columns=columns, rows=rows))
        self.assertEqual(CalibrationFit.objects.get(grp="politics").b, 1.01)
        self.assertEqual(CalibrationFit.objects.count(), 2)
