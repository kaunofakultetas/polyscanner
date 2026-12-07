############################################################
#  [*] Up/Down API tests — /django/api/updown/*
#
#  The three endpoints against the throwaway database, with
#  the shared API harness (analytics/tests/test_api.py): the
#  response shapes against swagger's component schemas (top
#  level of each), parameter validation, 404s, and a window
#  priced from stored 1 s klines and fills. The routes'
#  banners and swagger entries are pinned for every route by
#  analytics RoutingTests.
############################################################


import time
from datetime import datetime, timezone

from django.core.cache import cache
from django.db import connection

from analytics.tests.test_api import ApiTestCase, insert_trades
from polyscanner.models import MarketResolution
from updown import blend, fairvalue, reference
from updown.models import UpdownBlend
from updown.tests.support import make_window

CID = "0x" + "d1" * 32








############################################################
# UpdownApiTests
############################################################

class UpdownApiTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        cache.clear()
        fairvalue._SIGMA_CACHE.clear()
        now = int(time.time())
        self.start = now // 300 * 300 - 600
        window = make_window(
            CID, creator="0x" + "22" * 20, asset="ETH", horizon="5m",
            start=datetime.fromtimestamp(self.start, timezone.utc),
            end=datetime.fromtimestamp(self.start + 300, timezone.utc), method="registry", confidence=0.9999,
            created_block=5, created_ts=datetime.fromtimestamp(self.start - 86064, timezone.utc))
        MarketResolution.objects.create(market=window.condition, payout_numerators=[1, 0], winning_index=0,
                                        source="chain")
        with connection.cursor() as cur:
            # up 5 bp from mid-window, then a drop in the last 20 s:
            # after the settle sample (end − 35 s), so the window
            # resolved Up — the research timing (the 3 s before the
            # nominal end) would call it Down
            reference.write_rows(cur, [
                {"symbol": "ETHUSDT", "t": t, "o": 2000.0, "h": 2000.0, "l": 2000.0,
                 "c": 2000.0 if t < self.start + 150 else (2001.0 if t < self.start + 280 else 1999.0), "v": 1.0}
                for t in range(self.start - 60, self.start + 310)
            ])
        insert_trades([{"time": datetime.fromtimestamp(self.start + 100, timezone.utc), "condition_id": CID,
                        "price": 0.55}])


    def test_live_shape_and_filters(self):
        body = self.get("/django/api/updown/live")
        self.assertMatchesSchema(body, "UpdownLive")
        for window in body["windows"]:
            self.assertMatchesSchema(window, "UpdownLiveWindow")
        for feed in body["feed"].values():
            self.assertMatchesSchema(feed, "UpdownFeed")
        self.assertEqual(self.get("/django/api/updown/live?asset=btc&horizon=15m")["windows"], [])
        self.assertBadRequest("/django/api/updown/live?asset=ada", "asset must be one of")
        self.assertBadRequest("/django/api/updown/live?horizon=1h", "horizon must be one of")


    def test_live_window_with_a_served_blend(self):
        now = int(time.time())
        cid = "0x" + "d2" * 32
        start = now - 150
        make_window(
            cid, creator="0x" + "44" * 20, asset="BTC", horizon="5m", start=datetime.fromtimestamp(start, timezone.utc),
            end=datetime.fromtimestamp(start + 300, timezone.utc), method="registry", confidence=0.9999,
            created_block=6, created_ts=datetime.fromtimestamp(start - 86064, timezone.utc))
        minute = now // 60 * 60
        with connection.cursor() as cur:
            reference.write_rows(cur, [
                {"symbol": "BTCUSDT", "t": t, "o": 100.0, "h": 100.0, "l": 100.0,
                 "c": 100.0 * (1.0004 if (t // 60) % 2 else 1.0), "v": 1.0}
                for t in [minute - 60 * j for j in range(1, 70)]
            ] + [
                {"symbol": "BTCUSDT", "t": t, "o": 100.0, "h": 100.0, "l": 100.0, "c": 100.03, "v": 1.0}
                for t in range(start - 60, now + 1)
            ])
        insert_trades([{"time": datetime.fromtimestamp(now - 3, timezone.utc), "condition_id": cid, "price": 0.58}])
        UpdownBlend.objects.create(horizon="5m", phase="mid", b0=0.0, b_m=0.6, b_f=0.5, n_train=2000, n_test=900,
                                   days_test=3, ll_blend=0.40, ll_market=0.42, ll_fv=0.43, adopted=True,
                                   fv_version=blend.fv_version())
        blend._FITS_CACHE["fits"] = None
        body = self.get("/django/api/updown/live?asset=btc&horizon=5m")
        window = next(w for w in body["windows"] if w["condition_id"] == cid)
        self.assertMatchesSchema(window, "UpdownLiveWindow")
        self.assertMatchesSchema(window["blend"], "UpdownBlendRef")
        self.assertEqual((window["blend"]["n_train"], window["blend"]["ll_market"]), (2000, 0.42))
        expected = blend.predict(UpdownBlend.objects.get(), 0.58, window["fv_cal"])
        self.assertAlmostEqual(window["p_blend"], expected, 3)


    def test_window_series_and_outcome(self):
        body = self.get(f"/django/api/updown/windows/{CID}")
        self.assertMatchesSchema(body, "UpdownWindowSeries")
        self.assertMatchesSchema(body["window"], "UpdownWindowInfo")
        self.assertMatchesSchema(body["outcome"], "UpdownOutcome")
        self.assertMatchesSchema(body["params"], "UpdownParams")
        self.assertEqual((body["s_open"], body["fills"], len(body["series"])), (2000.0, 1, 301))
        first, later = body["series"][0], body["series"][200]
        self.assertMatchesSchema(first, "UpdownPoint")
        # 10 s of history: no σ yet, so no FV — and no fill yet
        self.assertEqual((first["fv"], first["p_last"]), (None, None))
        self.assertEqual((later["p_last"], later["age_s"]), (0.55, 100))
        self.assertEqual(body["outcome"], {"resolved": True, "winning_index": 0, "up": True, "resolved_at": None,
                                           "proxy_up": True, "proxy_move_bp": 5.0, "agrees": True})
        self.assertEqual(len(self.get(f"/django/api/updown/windows/{CID}?step=10")["series"]), 31)
        self.get("/django/api/updown/windows/" + "0x" + "ee" * 32, status=404)
        self.assertBadRequest("/django/api/updown/windows/nope", "condition_id must be")


    def test_health_shape(self):
        body = self.get("/django/api/updown/health?hours=48")
        self.assertMatchesSchema(body, "UpdownHealth")
        self.assertMatchesSchema(body["coverage"], "UpdownCoverage")
        self.assertEqual(body["status"], "degraded")
        # the proxy samples at the re-validated offsets: 1 window, agreeing
        doc = body["proxy_agreement"]["5m"]
        self.assertEqual(set(doc), {"windows", "agree", "share", "big_windows", "big_agree", "big_share", "worst_asset"})
        self.assertEqual((doc["windows"], doc["agree"], doc["share"], doc["worst_asset"]), (1, 1, 1.0, None))
        # ln(2001 / 2000) = 4.9988 bp: just under the big-move bar
        self.assertEqual((doc["big_windows"], doc["big_share"]), (0, None))
        self.assertIn("the polyscanner-reference daemon has not reported in the last minute", body["problems"])
        self.assertBadRequest("/django/api/updown/health?hours=0", "hours must be between")
