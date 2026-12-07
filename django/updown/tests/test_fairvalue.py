############################################################
#  [*] Fair value + reference feed tests
#
#  updown/fairvalue.py and updown/reference.py:
#
#    - the P3 formula and parameters (FV, tail floor, 0.5
#      before the start, s per asset with ZEC on the pooled
#      value)
#    - the V3 feeds: their parameters, the 60 s average as
#      the sample, the settle estimate while the average
#      runs and the volatility left
#    - σ: rv1h / EWMA against a direct computation, the
#      research's "last closed minute" rule, the history
#      requirements
#    - the websocket parsers: spot kline_1s, the HYPE 1 m
#      stream sampled per second (minute close pinned)
#    - against the database: upserts are idempotent, the 1 m
#      view is derived from the 1 s rows, as-of closes and a
#      whole live snapshot (S_open, S_t, σ, p_last, gap)
############################################################


import math
import time
from datetime import datetime, timedelta, timezone

from django.db import connection
from django.test import SimpleTestCase, TestCase

from analytics.tests.test_api import insert_trades
from updown import fairvalue, reference
from updown.tests.support import make_window








############################################################
# FormulaTests
############################################################

class FormulaTests(SimpleTestCase):

    def test_fair_value_and_tail_floor(self):
        # r = 1 bp up, σ = 1e-4 per √s, 100 s left, k = 0.9, s = 0.65 bp
        fv = fairvalue.fair_value(1e-4, 1e-4, 100, 0.9, 0.65e-4)
        z = 1e-4 / math.sqrt((0.9e-4) ** 2 * 100 + (0.65e-4) ** 2)
        self.assertAlmostEqual(fv, 0.5 * (1 + math.erf(z / math.sqrt(2))), 12)
        self.assertAlmostEqual(fairvalue.tail_floor(1.0, 0.0075), 1 - 0.0075 / 2)
        self.assertEqual(fairvalue.window_fv("5m", "BTC", 1000, 1300, 900, None, None, None), (0.5, 0.5))
        self.assertEqual(fairvalue.window_fv("5m", "BTC", 1000, 1300, 1100, 100.0, None, 1e-4), (None, None))
        fv, cal = fairvalue.window_fv("15m", "ETH", 0, 900, 450, 100.0, 100.1, 1e-4)
        eps = fairvalue.PARAMS["15m"]["eps"]
        self.assertAlmostEqual(cal, eps / 2 + (1 - eps) * fv)


    def test_parameters_are_the_september_revalidation(self):
        # refit 2026-09-28 on 2026-09-02 → 09-28 production
        # windows (TRAIN < 09-18 02:50 UTC); 4h kept the research's
        self.assertEqual(fairvalue.PARAMS["5m"], {"sigma": "rv1h", "k": 0.98, "eps": 0.01})
        self.assertEqual(fairvalue.PARAMS["15m"], {"sigma": "ewma", "k": 0.90, "eps": 0.0125})
        self.assertEqual(fairvalue.PARAMS["4h"], {"sigma": "ewma", "k": 0.90, "eps": 0.0})
        # the priced horizons' timing (test_horizons pins the 1h / 1d
        # proxy timing next to it)
        self.assertEqual({h: fairvalue.REFERENCE_OFFSET_S[h] for h in fairvalue.PRICED_HORIZONS},
                         {"5m": -35, "15m": -29, "4h": 0})
        for asset in ("BTC", "XRP", "ZEC", "HYPE"):
            self.assertEqual(fairvalue.noise_bp("5m", asset), 2.0)
            self.assertEqual(fairvalue.noise_bp("15m", asset), 2.0)
            self.assertEqual(fairvalue.noise_bp("4h", asset), 1.75)


    def test_the_resolving_feed_timing(self):
        # 5m window [1000, 1300): open sample 965, settle 1265
        self.assertEqual((fairvalue.open_at("5m", 1000), fairvalue.settle_at("5m", 1300)), (965, 1265))
        self.assertEqual(fairvalue.window_fv("5m", "BTC", 1000, 1300, 964, 100.0, 100.2, 1e-4), (0.5, 0.5))
        # past the open sample the FV moves, although the window has not started
        fv, _ = fairvalue.window_fv("5m", "BTC", 1000, 1300, 970, 100.0, 100.2, 1e-4)
        self.assertGreater(fv, 0.5)
        # the remaining time runs to the settle, not the nominal end
        k, s = fairvalue.PARAMS["5m"]["k"], fairvalue.noise_bp("5m", "BTC") / 1e4
        self.assertAlmostEqual(fairvalue.window_fv("5m", "BTC", 1000, 1300, 1200, 100.0, 100.01, 1e-4)[0],
                               fairvalue.fair_value(math.log(1.0001), 1e-4, 65, k, s), 12)
        # from the settle on the outcome is known up to the noise s — σ not needed
        settled, _ = fairvalue.window_fv("5m", "BTC", 1000, 1300, 1280, 100.0, 100.1, None)
        self.assertAlmostEqual(settled, fairvalue.fair_value(math.log(1.001), 0.0, 0, k, s), 12)
        self.assertGreater(settled, 0.99)
        self.assertEqual(fairvalue.window_fv("5m", "BTC", 1000, 1300, 1200, 100.0, 100.1, None), (None, None))


    def test_the_v3_parameters_are_the_december_validation(self):
        # fitted 2026-12-04 on the V3 windows of 2026-11-23 → 12-04 (TRAIN < 11-29 19:45 UTC); 4h kept
        # the old resolver's
        self.assertEqual(fairvalue.V3_PARAMS, {"5m": {"sigma": "rv1h", "k": 0.94, "eps": 0.0025},
                                               "15m": {"sigma": "rv1h", "k": 0.96, "eps": 0.0},
                                               "4h": {"sigma": "ewma", "k": 0.90, "eps": 0.0}})
        self.assertEqual((fairvalue.V3_AVERAGE_S, fairvalue.V3_SHIFT_S), (60, -4))
        self.assertEqual(list(fairvalue.V3_PARAMS), fairvalue.PRICED_HORIZONS)
        for asset in ("BTC", "ZEC", "HYPE"):
            self.assertEqual([fairvalue.noise_bp(h, asset, True) for h in ("5m", "15m", "4h")], [0.5, 0.75, 1.75])
        self.assertEqual(fairvalue.params_of("15m", True), fairvalue.V3_PARAMS["15m"])
        self.assertEqual(fairvalue.params_of("15m"), fairvalue.PARAMS["15m"])


    def test_a_boundary_is_sampled_as_the_windows_feed_reads_it(self):
        def close(second):
            return float(second)

        # 5m window [1000, 1300) of the old resolver: three closes before 965 / 1265
        self.assertEqual(list(fairvalue.sample_seconds(965)), [962, 963, 964])
        self.assertEqual(fairvalue.boundary_sample(close, 965), 963.0)
        # ... of a V3 feed: the 60 seconds that end 4 s before the boundary
        self.assertEqual((fairvalue.open_at("5m", 1000, True), fairvalue.settle_at("5m", 1300, True)), (996, 1296))
        self.assertEqual(fairvalue.sample_seconds(996, True), range(936, 996))
        self.assertEqual(fairvalue.boundary_sample(close, 996, True), 965.5)
        # every second of it must have a close
        self.assertIsNone(fairvalue.boundary_sample(lambda second: None if second == 950 else 1.0, 996, True))
        self.assertIsNone(fairvalue.boundary_sample(lambda second: None if second == 963 else 1.0, 965))


    def test_the_settle_estimate_and_the_time_left(self):
        def close(second):
            return 100.0 if second < 1250 else 102.0

        # the old resolver: the last closed bar and the time to the settle sample, then the sample
        self.assertEqual(fairvalue.settle_estimate(close, "5m", 1300, 1200), 100.0)
        self.assertEqual(fairvalue.remaining_s("5m", 1300, 1200), 65)
        self.assertEqual(fairvalue.settle_estimate(close, "5m", 1300, 1265), 102.0)
        self.assertEqual(fairvalue.remaining_s("5m", 1300, 1265), 0)
        # a V3 window settles on the average of [1236, 1296). Before its first second: the last bar, and
        # the time up to there plus a third of the average
        self.assertEqual(fairvalue.settle_estimate(close, "5m", 1300, 1100, True), 100.0)
        self.assertEqual(fairvalue.remaining_s("5m", 1300, 1100, True), 136 + 20)
        self.assertEqual(fairvalue.remaining_s("5m", 1300, 1236, True), 20)
        # half way through it: 14 known seconds at 100, 16 at 102, the last close for the other 30
        self.assertAlmostEqual(fairvalue.settle_estimate(close, "5m", 1300, 1266, True),
                               (14 * 100.0 + 16 * 102.0 + 30 * 102.0) / 60, 12)
        self.assertAlmostEqual(fairvalue.remaining_s("5m", 1300, 1266, True), 0.25 * 30 / 3, 12)
        # what is left only shrinks, and nothing is from the average's end on
        left = [fairvalue.remaining_s("5m", 1300, t, True) for t in range(1200, 1300)]
        self.assertEqual(left, sorted(left, reverse=True))
        self.assertEqual(fairvalue.remaining_s("5m", 1300, 1296, True), 0)
        self.assertAlmostEqual(fairvalue.settle_estimate(close, "5m", 1300, 1296, True),
                               (14 * 100.0 + 46 * 102.0) / 60, 12)
        # a known second without a close: no estimate
        self.assertIsNone(fairvalue.settle_estimate(lambda s: None if s == 1240 else 1.0, "5m", 1300, 1266, True))


    def test_a_v3_window_is_priced_with_its_feeds_parameters(self):
        k, eps, s = 0.94, 0.0025, 0.5e-4
        self.assertEqual(fairvalue.window_fv("5m", "BTC", 1000, 1300, 995, 100.0, 100.2, 1e-4, True), (0.5, 0.5))
        fv, cal = fairvalue.window_fv("5m", "BTC", 1000, 1300, 1100, 100.0, 100.01, 1e-4, True)
        self.assertAlmostEqual(fv, fairvalue.fair_value(math.log(1.0001), 1e-4, 156, k, s), 12)
        self.assertAlmostEqual(cal, eps / 2 + (1 - eps) * fv, 12)
        # the old resolver's window at the same moment: its own timing and parameters
        old, _ = fairvalue.window_fv("5m", "BTC", 1000, 1300, 1100, 100.0, 100.01, 1e-4)
        self.assertAlmostEqual(old, fairvalue.fair_value(math.log(1.0001), 1e-4, 165, 0.98, 2.0e-4), 12)
        # from the end of the average on σ is not needed
        settled, _ = fairvalue.window_fv("5m", "BTC", 1000, 1300, 1297, 100.0, 100.1, None, True)
        self.assertGreater(settled, 0.999)
        self.assertEqual(fairvalue.window_fv("5m", "BTC", 1000, 1300, 1290, 100.0, 100.1, None, True), (None, None))


    def test_sigmas_from_closed_minutes(self):
        t = 1_790_000_000 // 60 * 60 + 30
        last = t // 60 * 60 - 60
        closes = {last - 60 * j: 100 * math.exp(0.001 * ((j % 2) * 2 - 1) * (j % 3)) for j in range(800)}
        bars = {m: (c, c) for m, c in closes.items()}
        out = fairvalue.sigmas(bars, t)
        r2 = [math.log(closes[last - 60 * j] / closes[last - 60 * (j + 1)]) ** 2 for j in range(60)]
        self.assertAlmostEqual(out["rv1h"], math.sqrt(sum(r2) / 60 / 60), 12)
        lam = 0.5 ** (1 / 60)
        all_r2 = [math.log(closes[last - 60 * j] / closes[last - 60 * (j + 1)]) ** 2 for j in range(720)]
        weights = [lam ** j for j in range(720)]
        self.assertAlmostEqual(out["ewma"], math.sqrt(sum(w * x for w, x in zip(weights, all_r2)) / sum(weights) / 60), 12)
        # the minute still forming never counts; too little history → None
        self.assertEqual(fairvalue.sigmas({**bars, last + 60: (1, 1e9)}, t), out)
        short = {m: v for m, v in bars.items() if m > last - 60 * 100}
        self.assertEqual(fairvalue.sigmas(short, t)["ewma"], None)
        self.assertIsNotNone(fairvalue.sigmas(short, t)["rv1h"])








############################################################
# ParserTests
############################################################

class ParserTests(SimpleTestCase):

    def test_spot_kline(self):
        message = {"stream": "btcusdt@kline_1s", "data": {"e": "kline", "E": 1790572001100, "s": "BTCUSDT", "k": {
            "t": 1790572000000, "T": 1790572000999, "s": "BTCUSDT", "i": "1s", "o": "100.5", "c": "100.7",
            "h": "100.9", "l": "100.4", "v": "1.25", "x": True}}}
        self.assertEqual(reference.parse_spot_kline(message), {"symbol": "BTCUSDT", "t": 1790572000, "o": 100.5,
                                                               "h": 100.9, "l": 100.4, "c": 100.7, "v": 1.25})
        self.assertIsNone(reference.parse_spot_kline({"result": None, "id": 1}))


    def test_perp_sampler_per_second_and_minute_close(self):
        sampler = reference.PerpSampler()
        minute = 1790572440

        def update(event_ms, close, volume, closed=False):
            return {"stream": "hypeusdt@kline_1m", "data": {"e": "kline", "E": event_ms, "s": "HYPEUSDT", "k": {
                "t": minute * 1000, "T": minute * 1000 + 59999, "s": "HYPEUSDT", "c": str(close), "v": str(volume),
                "x": closed}}}

        self.assertEqual(sampler.feed(update(minute * 1000 + 100, 90.0, 10)), [])
        self.assertEqual(sampler.feed(update(minute * 1000 + 600, 90.2, 12)), [])
        rows = sampler.feed(update(minute * 1000 + 1200, 90.1, 13))
        self.assertEqual(rows, [{"symbol": "HYPEUSDT", "t": minute, "o": 90.0, "h": 90.2, "l": 90.0, "c": 90.2,
                                 "v": 12.0}])
        closed = sampler.feed(update(minute * 1000 + 60050, 89.9, 20, closed=True))
        self.assertEqual({(r["t"], r["c"]) for r in closed}, {(minute + 1, 90.1), (minute + 59, 89.9)})








############################################################
# FeedDatabaseTests
############################################################

class FeedDatabaseTests(TestCase):

    def setUp(self):
        fairvalue._SIGMA_CACHE.clear()
        fairvalue._OPEN_CACHE.clear()


    def rows(self, symbol, seconds, price=lambda t: 100.0):
        return [{"symbol": symbol, "t": t, "o": price(t), "h": price(t), "l": price(t), "c": price(t), "v": 1.0}
                for t in seconds]


    def test_upserts_minutes_and_asof(self):
        base = 1_790_000_000 // 60 * 60
        with connection.cursor() as cur:
            rows = self.rows("BTCUSDT", range(base, base + 120), price=lambda t: 100 + (t - base) / 100)
            self.assertEqual(reference.write_rows(cur, rows), 120)
            self.assertEqual(reference.write_rows(cur, rows), 0)
            bars = reference.minute_bars(cur, ["BTCUSDT"], base, base + 120)["BTCUSDT"]
            self.assertEqual(bars, {base: (100.0, 100.59), base + 60: (100.6, 101.19)})
            closes = reference.closes_asof(cur, [("BTCUSDT", base + 30), ("BTCUSDT", base + 500), ("ETHUSDT", base)])
            self.assertEqual(closes, {("BTCUSDT", base + 30): 100.3})


    def test_live_snapshot_prices_an_open_window(self):
        now = int(time.time())
        start = now - 60
        cid = "0x" + "c1" * 32
        make_window(
            cid, creator="0x" + "11" * 20, asset="BTC", horizon="5m", start=datetime.fromtimestamp(start, timezone.utc),
            end=datetime.fromtimestamp(start + 300, timezone.utc), method="registry", confidence=0.9999,
            created_block=1, created_ts=datetime.fromtimestamp(start - 86064, timezone.utc))
        minute = now // 60 * 60
        with connection.cursor() as cur:
            # one bar per minute for 90 minutes (alternating ±5 bp) and every second of the window
            history = [minute - 60 * j for j in range(1, 91)]
            reference.write_rows(cur, self.rows("BTCUSDT", history, price=lambda t: 100 * (1.0005 if (t // 60) % 2 else 1)))
            reference.write_rows(cur, self.rows("BTCUSDT", range(start - 60, now), price=lambda t: 101.0))
        insert_trades([{"time": datetime.fromtimestamp(now - 20, timezone.utc), "condition_id": cid, "price": 0.62}])
        with connection.cursor() as cur:
            snap = fairvalue.live_snapshot(cur, now=now + 0.5)
        window = next(w for w in snap["windows"] if w["condition_id"] == cid)
        self.assertEqual((window["phase"], window["s_open"], window["s_t"]), ("open", 101.0, 101.0))
        with connection.cursor() as cur:
            bars = reference.minute_bars(cur, ["BTCUSDT"], minute - 800 * 60, minute)["BTCUSDT"]
        self.assertAlmostEqual(window["sigma"], fairvalue.sigmas(bars, now)["rv1h"], 12)
        self.assertGreater(window["sigma"], 0)
        self.assertAlmostEqual(window["fv"], 0.5)
        self.assertAlmostEqual(window["p_last"], 0.62)
        self.assertAlmostEqual(window["gap"], 0.5 - 0.62)
        self.assertNotIn("no_fills", window["flags"])
        self.assertTrue(snap["feed"]["ETHUSDT"]["stale"])
