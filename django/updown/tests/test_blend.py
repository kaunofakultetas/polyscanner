############################################################
#  [*] Blend tests — fit, adoption rule, panel, serving
#
#  updown/blend.py:
#
#    - fit_logistic (Newton / IRLS + ridge) recovers known
#      coefficients
#    - decide: every clause of the adoption rule
#    - refit on a synthetic panel: where market and fair
#      value carry separate information the blend beats both
#      and is ADOPTED; where the fair value is noise it is
#      not, with the reason recorded — and the previously
#      adopted fit stays in service
#    - build_panel against the database: a window inside the
#      ingested fills range gets its checkpoints with FV_cal
#      and the fresh (≤ 10 s) market price; one outside it
#      waits; the fit's read takes horizon and start from the
#      window
#    - annotate: p_blend only with a fresh market price
############################################################


import math
from datetime import datetime, timedelta, timezone

import numpy as np
from django.db import connection
from django.test import SimpleTestCase, TestCase

from analytics.tests.test_api import insert_trades
from polyscanner.models import Market, MarketResolution, ScanSegment
from updown import blend, fairvalue, reference
from updown.identify import CRYPTO_ORACLE
from updown.models import UpdownBlend, UpdownCheckpoint, UpdownWindow
from updown.tests.support import make_window








############################################################
# synthetic_cell
############################################################
#
# `days` days of checkpoint rows: a latent probability q per
# row, outcomes drawn from it, the fair value and the market
# each seeing q through their own noise (fv_noise = None:
# the fair value is pure noise).
#
# Used by:
#   - RefitTests (below)
############################################################

def synthetic_cell(days, per_day, fv_noise=0.8, market_noise=0.8, seed=1):
    rng = np.random.default_rng(seed)
    n = days * per_day
    z = rng.normal(0, 1.5, n)
    q = 1 / (1 + np.exp(-z))
    up = rng.random(n) < q
    fv_z = z + rng.normal(0, fv_noise, n) if fv_noise is not None else rng.normal(0, 1.5, n)
    market_z = z + rng.normal(0, market_noise, n)
    start = 1_790_000_000 + np.repeat(np.arange(days) * 86400, per_day) + np.tile(np.arange(per_day) * 60, days)
    return {"start": start.astype(np.int64), "p_mkt": 1 / (1 + np.exp(-market_z)),
            "fv_cal": 1 / (1 + np.exp(-fv_z)), "up": up}








############################################################
# FitTests
############################################################

class FitTests(SimpleTestCase):

    def test_irls_recovers_known_coefficients(self):
        rng = np.random.default_rng(5)
        X = np.column_stack([np.ones(40_000), rng.normal(0, 1, 40_000), rng.normal(0, 1, 40_000)])
        truth = np.array([0.2, 0.6, 0.5])
        y = (rng.random(40_000) < 1 / (1 + np.exp(-X @ truth))).astype(float)
        beta = blend.fit_logistic(X, y)
        np.testing.assert_allclose(beta, truth, atol=0.05)


    def test_the_adoption_rule(self):
        good = dict(n_train=5000, n_test=2000, days_test=4, b_m=0.6, b_f=0.5, ll_blend=0.40, ll_market=0.42,
                    ll_fv=0.43, d_market_hi=-0.005)
        self.assertEqual(blend.decide(**good)[0], True)
        cases = {
            "too few rows": dict(n_test=300),
            "day bootstrap needs": dict(days_test=2),
            "degenerate weights": dict(b_f=-0.1),
            "does not beat the fair value": dict(ll_fv=0.39),
            "does not beat the market": dict(ll_market=0.39),
            "CI reaches": dict(d_market_hi=0.001),
        }
        for fragment, change in cases.items():
            with self.subTest(fragment):
                adopted, reason = blend.decide(**{**good, **change})
                self.assertFalse(adopted)
                self.assertIn(fragment, reason)


    def test_phases(self):
        self.assertEqual([blend.phase_of(f) for f in (0.1, 0.35, 0.4, 0.75, 0.8, 0.99)],
                         ["early", "early", "mid", "mid", "late", "late"])
        self.assertIsNone(blend.phase_of(-0.1))








############################################################
# RefitTests
############################################################

class RefitTests(TestCase):

    def test_a_blend_of_two_informative_inputs_is_adopted(self):
        rows = synthetic_cell(days=12, per_day=400)
        cut = int(np.quantile(np.unique(rows["start"]), blend.TRAIN_SHARE))
        fit = blend.fit_cell("5m", "all", rows, cut, blend.fv_version())
        self.assertTrue(fit.adopted, fit.reason)
        self.assertLess(fit.ll_blend, min(fit.ll_market, fit.ll_fv))
        self.assertLess(fit.d_market_hi, 0)
        self.assertGreater(fit.b_m, 0)
        self.assertGreater(fit.b_f, 0)
        self.assertGreaterEqual(fit.days_test, blend.MIN_TEST_DAYS)


    def test_noise_is_not_adopted_and_the_adopted_fit_stays(self):
        good = synthetic_cell(days=12, per_day=400)
        cut = int(np.quantile(np.unique(good["start"]), blend.TRAIN_SHARE))
        adopted = blend.fit_cell("15m", "all", good, cut, blend.fv_version())
        # a calibrated market and a fair value of pure noise: nothing to add
        noise = synthetic_cell(days=12, per_day=400, fv_noise=None, market_noise=0.0, seed=2)
        rejected = blend.fit_cell("15m", "all", noise, cut, blend.fv_version())
        self.assertFalse(rejected.adopted)
        self.assertTrue(rejected.reason)
        blend._FITS_CACHE["fits"] = None
        self.assertEqual(blend.serving_fits()[("15m", "all")].pk, adopted.pk)


    def test_too_little_data_is_recorded_not_fitted(self):
        rows = synthetic_cell(days=2, per_day=100)
        fit = blend.fit_cell("4h", "all", rows, int(rows["start"][140]), blend.fv_version())
        self.assertFalse(fit.adopted)
        self.assertIn("too few rows", fit.reason)
        self.assertIsNone(fit.b_m)


    def test_refit_reads_the_panel(self):
        rows = synthetic_cell(days=11, per_day=300)
        now = datetime.fromtimestamp(int(rows["start"].max()) + 3600, timezone.utc)
        # one 5m window per row (its market first), the panel row its child
        cids = [f"0x{i:064x}" for i in range(len(rows["start"]))]
        Market.objects.bulk_create([Market(condition_id=cid, oracle=CRYPTO_ORACLE, source="chain") for cid in cids])
        UpdownWindow.objects.bulk_create([
            UpdownWindow(condition_id=cid, asset="BTC", horizon="5m",
                         start=datetime.fromtimestamp(int(s), timezone.utc),
                         end=datetime.fromtimestamp(int(s) + 300, timezone.utc), method="registry",
                         confidence=0.9999, created_block=i,
                         created_ts=datetime.fromtimestamp(int(s) - 86033, timezone.utc))
            for i, (cid, s) in enumerate(zip(cids, rows["start"]))
        ])
        UpdownCheckpoint.objects.bulk_create([
            UpdownCheckpoint(window_id=cid, f=0.5, phase="mid", tau=datetime.fromtimestamp(int(s) + 150, timezone.utc),
                             up=bool(u), fv_cal=float(fv), p_mkt=float(pm), age_s=1, fv_version=blend.fv_version())
            for cid, s, u, fv, pm in zip(cids, rows["start"], rows["up"], rows["fv_cal"], rows["p_mkt"])
        ])
        fits = {(f.horizon, f.phase): f for f in blend.refit(now=now, say=lambda line: None)}
        self.assertTrue(fits[("5m", "mid")].adopted, fits[("5m", "mid")].reason)
        self.assertTrue(fits[("5m", "all")].adopted)
        self.assertIn("too few rows", fits[("5m", "early")].reason)
        self.assertIn("too few rows", fits[("15m", "all")].reason)








############################################################
# PanelTests
############################################################

class PanelTests(TestCase):

    def test_checkpoints_of_an_ingested_window(self):
        start = 1_790_000_100
        t0 = start - 100_000
        inside, outside = "0x" + "e1" * 32, "0x" + "e2" * 32
        # one block per second from t0: the creations anchor block → time
        for cid, begin in ((inside, start), (outside, start + 2 * 86400)):
            created = begin - 86064
            window = make_window(
                cid, creator="0x" + "33" * 20, asset="BTC", horizon="5m",
                start=datetime.fromtimestamp(begin, timezone.utc),
                end=datetime.fromtimestamp(begin + 300, timezone.utc), method="registry", confidence=0.9999,
                created_block=created - t0, created_ts=datetime.fromtimestamp(created, timezone.utc))
            MarketResolution.objects.create(market=window.condition, payout_numerators=[1, 0], winning_index=0,
                                            source="chain")
        # the fills stream has ingested blocks up to start + 50,000 s
        ScanSegment.objects.create(stream="fills", start_block=0, end_block=None, next_block=150_000)
        with connection.cursor() as cur:
            reference.write_rows(cur, [
                {"symbol": "BTCUSDT", "t": t, "o": 100.0, "h": 100.0, "l": 100.0,
                 "c": 100.0 if t < start + 100 else 100.1, "v": 1.0}
                for t in range(start - 13 * 3600, start + 400)
            ])
        insert_trades([{"time": datetime.fromtimestamp(start + 146, timezone.utc), "condition_id": inside,
                        "price": 0.7},
                       {"time": datetime.fromtimestamp(start + 20, timezone.utc), "condition_id": inside,
                        "price": 0.55}])
        now = datetime.fromtimestamp(start + 3 * 86400, timezone.utc)
        stats = blend.build_panel(now=now, say=lambda line: None)
        self.assertEqual((stats["windows"], stats["skipped_not_ingested"]), (1, 1))
        rows = {r.f: r for r in UpdownCheckpoint.objects.filter(window_id=inside)}
        self.assertEqual(sorted(rows), blend.FRACS)
        # f = 0.5 → τ = start + 150: the fill at +146 is 4 s old
        self.assertEqual((rows[0.5].p_mkt, rows[0.5].age_s), (0.7, 4))
        # f = 0.1 → τ = start + 30: the fill at +20 is 10 s old — still fresh
        self.assertEqual((rows[0.1].p_mkt, rows[0.1].age_s), (0.55, 10))
        # f = 0.2 → τ = start + 60: its last fill is 40 s old
        self.assertIsNone(rows[0.2].p_mkt)
        self.assertEqual(rows[0.5].phase, "mid")
        self.assertTrue(rows[0.5].up)
        self.assertGreater(rows[0.5].fv_cal, 0.5)
        self.assertEqual(rows[0.5].fv_version, blend.fv_version())
        self.assertFalse(UpdownCheckpoint.objects.filter(window_id=outside).exists())
        # the fit reads the two fresh rows, horizon and start from the window
        with connection.cursor() as cur:
            read = blend.read_panel(cur, datetime.fromtimestamp(start, timezone.utc), blend.fv_version())
        self.assertEqual([(r[0], r[1], r[2], r[3], r[5]) for r in read],
                         [("5m", "early", start, 0.55, True), ("5m", "mid", start, 0.7, True)])
        # a re-run adds nothing
        self.assertEqual(blend.build_panel(now=now, say=lambda line: None)["rows"], 0)








############################################################
# AnnotateTests
############################################################

class AnnotateTests(TestCase):

    def test_p_blend_needs_a_fit_and_a_fresh_price(self):
        blend._FITS_CACHE["fits"] = None
        window = {"horizon": "5m", "start": 1000, "p_last": 0.6, "p_last_age_s": 4.0, "fv_cal": 0.7}
        blend.annotate([window], 1150.0)
        self.assertEqual((window["p_blend"], window["blend"]), (None, None))

        fit = UpdownBlend.objects.create(horizon="5m", phase="mid", b0=0.1, b_m=0.6, b_f=0.5, n_train=1000,
                                         n_test=500, days_test=3, ll_blend=0.40, ll_market=0.42, ll_fv=0.43,
                                         adopted=True, fv_version=blend.fv_version())
        blend._FITS_CACHE["fits"] = None
        blend.annotate([window], 1150.0)
        expected = 1 / (1 + math.exp(-(0.1 + 0.6 * math.log(0.6 / 0.4) + 0.5 * math.log(0.7 / 0.3))))
        self.assertAlmostEqual(window["p_blend"], expected, 12)
        self.assertEqual(window["blend"]["n_train"], fit.n_train)

        stale = {**window, "p_last_age_s": 11.0}
        upcoming = {**window, "start": 1200}
        blend.annotate([stale, upcoming], 1150.0)
        # the fit applies, the price is too old: context, no forecast
        self.assertEqual((stale["p_blend"], stale["blend"]["n_train"]), (None, 1000))
        self.assertEqual((upcoming["p_blend"], upcoming["blend"]), (None, None))
        # early phase has no fit and no pooled one: nothing
        early = {**window}
        blend.annotate([early], 1010.0)
        self.assertEqual((early["p_blend"], early["blend"]), (None, None))

        # another FV version: not served
        UpdownBlend.objects.filter(pk=fit.pk).update(fv_version="other")
        blend._FITS_CACHE["fits"] = None
        blend.annotate([window], 1150.0)
        self.assertIsNone(window["p_blend"])
