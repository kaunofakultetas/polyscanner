############################################################
#  [*] Efficiency tests — the P5 monitor
#
#  updown/efficiency.py:
#
#    - window_sums on a hand-built window: one fair-value
#      jump with a fresh price → one event, the absorbed
#      shares at 2 / 4 / 6 / 30 s, the pick-off taker's cost
#      and realized PnL, the mispriced share at θ = 0.05 /
#      0.20; a stale price → no event
#    - compute_day against the database: an ingested day's
#      window gives its asset × horizon row; a day outside
#      the ingested fills is not ready
#    - GET /django/api/updown/efficiency: the swagger shape
############################################################


from datetime import date, datetime, timezone

import numpy as np
from django.db import connection
from django.test import SimpleTestCase, TestCase

from analytics.tests.test_api import ApiTestCase, insert_trades
from polyscanner.models import MarketResolution
from updown import efficiency, reference
from updown.models import UpdownEfficiency
from updown.tests.support import make_window








############################################################
# WindowSumsTests
############################################################

class WindowSumsTests(SimpleTestCase):

    def grids(self, age_before=1):
        H = 300
        fv = np.full(H, 0.5)
        fv[100:] = 0.7
        m = np.full(H, 0.5)
        m[104:] = 0.6
        m[130:] = 0.68
        age = np.full(H, age_before)
        buy_tok, buy_pv = np.zeros(H), np.zeros(H)
        sell_tok, sell_pv = np.zeros(H), np.zeros(H)
        # a taker buys Up at 0.55 two seconds after the jump
        buy_tok[102], buy_pv[102] = 10.0, 5.5
        # an unrelated taker sells Up at 0.45 while FV is 0.5
        sell_tok[50], sell_pv[50] = 4.0, 1.8
        return fv, m, age, buy_tok, buy_pv, sell_tok, sell_pv


    def test_one_jump(self):
        out = efficiency.window_sums(*self.grids(), up=True)
        self.assertEqual(out["events"], 1)
        self.assertAlmostEqual(out["jump"], 0.2)
        # m at +2 still 0.5 (moved at +4), at +4 0.6, at +30 0.68
        self.assertAlmostEqual(out["absorbed_2"], 0.0)
        self.assertAlmostEqual(out["absorbed_4"], 0.1)
        self.assertAlmostEqual(out["absorbed_6"], 0.1)
        self.assertAlmostEqual(out["absorbed_30"], 0.18)
        self.assertAlmostEqual(out["pickoff_cost"], 5.5)
        self.assertAlmostEqual(out["pickoff_pnl"], 4.5)
        # taker cost: 5.5 (buy) + 4 × 0.55 (the sell, as buying Down at 0.55)
        self.assertAlmostEqual(out["taker_cost"], 5.5 + 2.2)
        # the buy at 0.55 vs FV 0.7 is 0.15 better; the sell at 0.45 vs FV 0.5 is 0.05 worse
        self.assertAlmostEqual(out["mispriced_05"], 5.5)
        self.assertAlmostEqual(out["mispriced_20"], 0.0)


    def test_a_stale_price_is_no_event(self):
        out = efficiency.window_sums(*self.grids(age_before=11), up=True)
        self.assertEqual(out["events"], 0)
        self.assertEqual(out["pickoff_cost"], 0.0)








############################################################
# ComputeDayTests
############################################################

class ComputeDayTests(TestCase):

    def test_an_ingested_day(self):
        day_start = 1_790_035_200 - 86400 * 0
        start = day_start + 3600
        cid = "0x" + "f1" * 32
        window = make_window(
            cid, creator="0x" + "55" * 20, asset="BTC", horizon="5m", start=datetime.fromtimestamp(start, timezone.utc),
            end=datetime.fromtimestamp(start + 300, timezone.utc), method="registry", confidence=0.9999,
            created_block=1, created_ts=datetime.fromtimestamp(start - 86064, timezone.utc))
        MarketResolution.objects.create(market=window.condition, payout_numerators=[1, 0], winning_index=0,
                                        source="chain")
        with connection.cursor() as cur:
            reference.write_rows(cur, [
                {"symbol": "BTCUSDT", "t": t, "o": 100.0, "h": 100.0, "l": 100.0,
                 "c": 100.0 if t < start + 150 else 100.3, "v": 1.0}
                for t in range(start - 13 * 3600, start + 400)
            ])
        insert_trades([{"time": datetime.fromtimestamp(start + 140, timezone.utc), "condition_id": cid,
                        "price": 0.5},
                       {"time": datetime.fromtimestamp(start + 160, timezone.utc), "condition_id": cid,
                        "role": "taker", "price": 0.52}])
        day = datetime.fromtimestamp(day_start, timezone.utc).date()
        ingested = [(day_start - 86400, day_start + 2 * 86400)]
        rows = efficiency.compute_day(day, ingested, say=lambda line: None)
        self.assertEqual([(r["asset"], r["horizon"], r["windows"]) for r in rows], [("BTC", "5m", 1)])
        row = rows[0]
        # the jump at +151 has a 10 s old maker price (+140) at +148: one event
        self.assertEqual(row["events"], 1)
        self.assertGreater(row["taker_usd"], 0)
        self.assertEqual(row["mispriced_share_05"], 1.0)
        self.assertIsNone(efficiency.compute_day(day, [(day_start + 86400, day_start + 2 * 86400)],
                                                 say=lambda line: None))








############################################################
# EfficiencyApiTests
############################################################

class EfficiencyApiTests(ApiTestCase):

    def test_shape_and_filters(self):
        UpdownEfficiency.objects.create(day=date.today(), asset="ETH", horizon="15m", windows=96, events=40,
                                        absorbed_2=0.15, absorbed_4=0.6, absorbed_6=0.8, absorbed_30=0.95,
                                        pickoff_usd=1234.5, pickoff_pnl_per_usd=0.12, taker_usd=99999.0,
                                        mispriced_share_05=0.13, mispriced_share_20=0.01, fv_version="x")
        body = self.get("/django/api/updown/efficiency?asset=eth")
        self.assertMatchesSchema(body, "UpdownEfficiency")
        self.assertEqual(len(body["rows"]), 1)
        self.assertMatchesSchema(body["rows"][0], "UpdownEfficiencyRow")
        self.assertEqual(self.get("/django/api/updown/efficiency?horizon=5m")["rows"], [])
        self.assertBadRequest("/django/api/updown/efficiency?days=0", "days must be between")
