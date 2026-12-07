############################################################
#  [*] V3 window tests — rows straight from the requests
#
#  The coin windows of the 2026 contract generation need no
#  identifying: the request that made each market names the
#  feed, the length and the start (polyscanner_v3condition).
#  The identify job must give each its UpdownWindow row with
#  exactly those values — asset from the feed, horizon from
#  the length, end = start + length — and none to what is no
#  crypto window or cannot be priced: a commodity's feed, a
#  coin without a reference feed, a length that is no
#  horizon, a window too old for a regular pass. A second
#  pass writes nothing.
#
#  And a slot counts once. The old resolver still makes and
#  resolves a market for every slot of a series that moved,
#  which nobody trades: where it and a V3 window stand for
#  the same asset, horizon and start, the live page, the
#  efficiency day, the blend panel and the health report's
#  resolution check take the V3 one only — an old window
#  alone in its slot stays. A V3 window enters a statistic
#  only once the V3 exchange's fills are complete from before
#  it: the history below the live tail's first V3 block
#  arrives segment by segment. The health report counts a V3
#  window as identified, and reports a coin request that got
#  no row.
############################################################


import math
import time
from datetime import datetime, timedelta, timezone

from django.db import connection
from django.test import TestCase
from django.utils import timezone as dj_timezone

from analytics.tests.test_api import insert_trades
from polyscanner.ingest.contracts import V3_PRICE_REPORTER
from polyscanner.models import Market, MarketResolution, ScanSegment, V3Condition
from updown import blend, efficiency, fairvalue, monitors, reference, windows
from updown.models import UpdownCheckpoint, UpdownWindow
from updown.tests.support import make_window

NOW = datetime.now(timezone.utc).replace(microsecond=0)








############################################################
# dt / quiet
############################################################
#
# Unix seconds as an aware datetime, and the line sink the
# jobs under test report their progress to.
#
# Used by:
#   - the tests (below)
############################################################

def dt(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc)


def quiet(line):
    pass








############################################################
# cid / condition
############################################################
#
# The V3 condition id of test market n, and its price
# market as V3 discovery leaves it: the catalog row and the
# V3Condition row with the request's window (`market=False`
# leaves the catalog row out).
#
# Used by:
#   - the tests (below)
############################################################

def cid(n):
    return "0x01" + f"{n:02x}" * 16 + "00" * 15


def condition(n, feed, seconds, start, market=True, **fields):
    if market:
        Market.objects.create(condition_id=cid(n), oracle=V3_PRICE_REPORTER, source="chain", created_block=1000 + n)
    values = {"reporter": V3_PRICE_REPORTER, "feed": feed, "window_seconds": seconds, "window_start": start,
              "created_block": 1000 + n, "created_at": start - timedelta(seconds=86_375), **fields}
    return V3Condition.objects.create(condition_id=cid(n), **values)








############################################################
# AdoptTests
############################################################

class AdoptTests(TestCase):

    def setUp(self):
        self.start = NOW.replace(second=0) + timedelta(hours=3)
        condition(1, "BTC_USD_TWAP_60", 300, self.start)
        condition(2, "ETH_USD_TWAP_60", 3600, self.start)
        condition(3, "HYPE_USD_TWAP_60", 900, self.start)
        condition(4, "ZEC_USD_TWAP_60", 86_400, self.start)


    def adopt(self, **kwargs):
        with connection.cursor() as cur:
            return windows.adopt_v3(cur, **kwargs)


    def test_a_coin_window_gets_the_row_its_request_describes(self):
        self.assertEqual(self.adopt(), 4)
        rows = {row.condition_id: row for row in UpdownWindow.objects.all()}
        self.assertEqual({key: (row.asset, row.horizon) for key, row in rows.items()},
                         {cid(1): ("BTC", "5m"), cid(2): ("ETH", "1h"), cid(3): ("HYPE", "15m"), cid(4): ("ZEC", "1d")})
        for n, seconds in ((1, 300), (2, 3600), (3, 900), (4, 86_400)):
            row = rows[cid(n)]
            self.assertEqual((row.start, row.end), (self.start, self.start + timedelta(seconds=seconds)))
            self.assertEqual((row.method, row.confidence, row.ambiguous, row.settled),
                             ("v3_request", 1.0, False, False))
            self.assertEqual((row.creator_id, row.created_block, row.created_log_index), (None, 1000 + n, 0))
            self.assertEqual(row.created_ts, self.start - timedelta(seconds=86_375))


    def test_a_second_pass_writes_nothing(self):
        self.adopt()
        before = list(UpdownWindow.objects.order_by("condition_id").values_list("condition_id", "updated_at"))
        self.assertEqual(self.adopt(), 0)
        self.assertEqual(list(UpdownWindow.objects.order_by("condition_id").values_list("condition_id", "updated_at")),
                         before)


    def test_what_is_no_crypto_window_gets_no_row(self):
        condition(5, "XAU_USD", 900, self.start)                       # a commodity's feed
        condition(6, "ADA_USD_TWAP_60", 300, self.start)               # a coin without a reference feed
        condition(7, "BTC_USD_TWAP_60", 600, self.start)               # a length that is no horizon
        condition(8, "SOL_USD_TWAP_60", 300, self.start, market=False)  # no catalog row to hang off
        condition(9, "SOL_USD_TWAP_60", 300, self.start, created_at=None)
        V3Condition.objects.create(condition_id=cid(10), reporter=V3_PRICE_REPORTER)   # windowless
        self.assertEqual(self.adopt(), 4)
        self.assertEqual(set(UpdownWindow.objects.values_list("condition_id", flat=True)),
                         {cid(n) for n in (1, 2, 3, 4)})


    def test_a_regular_pass_looks_at_the_last_days_only(self):
        # a pass a month on: the four windows of setUp and one more are all older than it looks
        later = self.start + timedelta(days=30)
        old = later - timedelta(days=windows.ADOPT_V3_DAYS + 5)
        condition(11, "DOGE_USD_TWAP_60", 300, old)
        self.assertEqual(self.adopt(now=later), 0)
        self.assertFalse(UpdownWindow.objects.exists())
        self.assertEqual(self.adopt(days=None, now=later), 5)
        self.assertEqual(UpdownWindow.objects.get(condition_id=cid(11)).start, old)


    def test_no_pass_reaches_below_the_day_v3_took_over(self):
        # the V3 contracts prepared this window while its coin still traded on the old exchange
        condition(12, "ZEC_USD_TWAP_60", 300, windows.ADOPT_V3_FLOOR - timedelta(hours=1))
        condition(13, "ZEC_USD_TWAP_60", 300, windows.ADOPT_V3_FLOOR + timedelta(hours=1))
        self.assertEqual(self.adopt(days=None), 5)
        self.assertEqual(self.adopt(days=100_000), 0)
        self.assertFalse(UpdownWindow.objects.filter(condition_id=cid(12)).exists())
        self.assertTrue(UpdownWindow.objects.filter(condition_id=cid(13)).exists())


    def test_the_identify_job_adopts_them_first(self):
        class NoChain:
            calls = 0

        stats = windows.run(NoChain(), rate=0, say=lambda line: None)
        self.assertEqual(stats["rows"], {"v3_request": 4})
        self.assertEqual((stats["blocks"], NoChain.calls), (0, 0))
        self.assertEqual(windows.run(NoChain(), rate=0, say=lambda line: None)["rows"], {})








############################################################
# LiveTests
############################################################

class LiveTests(TestCase):

    def setUp(self):
        fairvalue._SIGMA_CACHE.clear()
        fairvalue._OPEN_CACHE.clear()
        now = int(time.time())
        self.now = now
        self.start = datetime.fromtimestamp(now - 60, timezone.utc)
        self.old, self.alone = "0x" + "c1" * 32, "0x" + "c2" * 32
        # one slot twice — the old resolver's market and the V3 one — and an old window alone in its slot
        for key, asset in ((self.old, "BTC"), (self.alone, "ETH")):
            make_window(key, creator="0x" + "11" * 20 if asset == "BTC" else "0x" + "22" * 20, asset=asset,
                        horizon="5m", start=self.start, end=self.start + timedelta(seconds=300), method="registry",
                        confidence=0.9999, created_block=1, created_ts=self.start - timedelta(seconds=86_033))
        condition(1, "BTC_USD_TWAP_60", 300, self.start)
        with connection.cursor() as cur:
            windows.adopt_v3(cur)


    def test_a_slot_shows_once_and_as_its_v3_window(self):
        self.assertEqual(UpdownWindow.objects.filter(asset="BTC", start=self.start).count(), 2)
        with connection.cursor() as cur:
            snap = fairvalue.live_snapshot(cur, now=self.now + 0.5)
        listed = {(w["asset"], w["horizon"]): (w["condition_id"], w["method"]) for w in snap["windows"]}
        self.assertEqual(len(snap["windows"]), 2)
        self.assertEqual(listed, {("BTC", "5m"): (cid(1), "v3_request"), ("ETH", "5m"): (self.alone, "registry")})


    def test_a_v3_window_opens_on_its_feeds_average(self):
        start = self.now - 60
        with connection.cursor() as cur:
            for symbol in ("BTCUSDT", "ETHUSDT"):
                reference.write_rows(cur, [
                    {"symbol": symbol, "t": t, "o": 100.0, "h": 101.0, "l": 100.0,
                     "c": 100.0 if t < start - 34 else 101.0, "v": 1.0} for t in range(start - 120, self.now)])
            snap = fairvalue.live_snapshot(cur, now=self.now + 0.5)
        priced = {w["asset"]: w for w in snap["windows"]}
        # the V3 feed: the 60 seconds ending 4 s before the start, half of them before the step — and
        # its own parameters
        self.assertEqual(priced["BTC"]["s_open"], 100.5)
        self.assertEqual([priced["BTC"][key] for key in ("sigma_estimator", "k", "eps", "noise_bp")],
                         ["rv1h", 0.94, 0.0025, 0.5])
        # the old resolver: the three seconds before start − 35
        self.assertEqual(priced["ETH"]["s_open"], 100.0)
        self.assertEqual([priced["ETH"][key] for key in ("k", "eps", "noise_bp")], [0.98, 0.01, 2.0])
        self.assertEqual((priced["BTC"]["s_t"], priced["ETH"]["s_t"]), (101.0, 101.0))
        # the open sample is read once: a second look does not ask for its seconds again
        self.assertEqual(fairvalue._OPEN_CACHE, {("BTCUSDT", start - 4): 100.5})
        with connection.cursor() as cur:
            cur.execute("DELETE FROM reference_kline_1s WHERE symbol = 'BTCUSDT' AND time < to_timestamp(%s)",
                        [start - 4])
            again = fairvalue.live_snapshot(cur, now=self.now + 1.5)
        self.assertEqual(next(w for w in again["windows"] if w["asset"] == "BTC")["s_open"], 100.5)


    def test_a_v3_window_in_its_last_minute_counts_the_seconds_it_knows(self):
        # a SOL window whose settle average began 34 s ago and ends in 26 s
        start = self.now - 270
        condition(2, "SOL_USD_TWAP_60", 300, datetime.fromtimestamp(start, timezone.utc))
        with connection.cursor() as cur:
            windows.adopt_v3(cur)
            reference.write_rows(cur, [
                {"symbol": "SOLUSDT", "t": t, "o": 100.0, "h": 102.0, "l": 100.0,
                 "c": 100.0 if t < self.now - 17 else 102.0, "v": 1.0} for t in range(start - 120, self.now)])
            snap = fairvalue.live_snapshot(cur, now=self.now + 0.5)
        window = next(w for w in snap["windows"] if w["asset"] == "SOL")
        self.assertEqual(window["s_open"], 100.0)
        # 17 of its seconds at 100, 17 at 102, the last close for the 26 to come
        self.assertAlmostEqual(window["s_t"], (17 * 100.0 + 17 * 102.0 + 26 * 102.0) / 60, 9)








############################################################
# SlotTests
############################################################

class SlotTests(TestCase):

    # the BTC 5m slot at `start` twice — the old resolver's window and the V3 one — both resolved Up; the creation
    # blocks run one per second from t0, which is what blend turns blocks into times with
    def slot(self, start, resolved=None, t0=None):
        t0 = start - 100_000 if t0 is None else t0
        old = "0x" + "d1" * 32
        make_window(old, creator="0x" + "44" * 20, asset="BTC", horizon="5m", start=dt(start), end=dt(start + 300),
                    method="registry", confidence=0.9999, created_block=start - 86_064 - t0,
                    created_ts=dt(start - 86_064))
        condition(1, "BTC_USD_TWAP_60", 300, dt(start), created_block=start - 86_375 - t0)
        with connection.cursor() as cur:
            windows.adopt_v3(cur, days=None)
        for key in (old, cid(1)):
            MarketResolution.objects.create(market=Market.objects.get(condition_id=key), payout_numerators=[1, 0],
                                            winning_index=0, source="chain", resolved_at=dt(resolved or start + 380))
        return old


    def prices(self, start):
        with connection.cursor() as cur:
            reference.write_rows(cur, [
                {"symbol": "BTCUSDT", "t": t, "o": 100.0, "h": 100.0, "l": 100.0,
                 "c": 100.0 if t < start + 150 else 100.3, "v": 1.0}
                for t in range(start - 13 * 3600, start + 400)
            ])


    def test_an_efficiency_day_takes_the_slot_once_and_waits_for_the_v3_fills(self):
        day_start = 1_796_947_200
        start = day_start + 3600
        self.slot(start)
        self.prices(start)
        insert_trades([{"time": dt(start + 140), "condition_id": cid(1), "price": 0.5},
                       {"time": dt(start + 160), "condition_id": cid(1), "role": "taker", "price": 0.52}])
        day = dt(day_start).date()
        ingested = [(day_start - 86400, day_start + 2 * 86400)]
        # no V3 fill counts as complete, or only from inside the window's lead-in: the day is not ready
        self.assertIsNone(efficiency.compute_day(day, ingested, say=quiet))
        self.assertIsNone(efficiency.compute_day(day, ingested, say=quiet, v3_from=start - 60))
        rows = efficiency.compute_day(day, ingested, say=quiet, v3_from=day_start - 3600)
        # one window, and the traded one: the taker fill is the V3 market's
        self.assertEqual([(r["asset"], r["horizon"], r["windows"]) for r in rows], [("BTC", "5m", 1)])
        self.assertGreater(rows[0]["taker_usd"], 0)


    def test_the_panel_takes_the_v3_window_once_its_fills_are_in(self):
        start = 1_796_912_100
        t0 = start - 100_000
        old = self.slot(start, t0=t0)
        # an old window alone in its slot, beyond what the live tail has read
        later, beyond = "0x" + "d2" * 32, start + 2 * 86400
        make_window(later, creator="0x" + "44" * 20, asset="BTC", horizon="5m", start=dt(beyond),
                    end=dt(beyond + 300), method="registry", confidence=0.9999,
                    created_block=beyond - 86_064 - t0, created_ts=dt(beyond - 86_064))
        MarketResolution.objects.create(market=Market.objects.get(condition_id=later), payout_numerators=[1, 0],
                                        winning_index=0, source="chain", resolved_at=dt(beyond + 380))
        ScanSegment.objects.create(stream="fills", start_block=0, end_block=None, next_block=150_000)
        self.prices(start)
        insert_trades([{"time": dt(start + 146), "condition_id": cid(1), "price": 0.7},
                       {"time": dt(start + 20), "condition_id": cid(1), "price": 0.55}])
        now = dt(start + 3 * 86400)
        # the live tail reads no V3 fill yet: the V3 window waits, the old one in its slot is no candidate
        stats = blend.build_panel(now=now, say=quiet)
        self.assertEqual((stats["windows"], stats["skipped_not_ingested"]), (0, 1))
        # its history planned across the window but not read
        history = ScanSegment.objects.create(stream="fills_v3", start_block=50_000, end_block=119_999,
                                             next_block=50_000)
        with connection.cursor() as cur:
            self.assertEqual(blend.v3_fills_ingested_from(cur), t0 + 120_000 + blend.INGEST_MARGIN_S)
        self.assertEqual(blend.build_panel(now=now, say=quiet)["windows"], 0)
        # read: complete from its first block on
        history.status = "done"
        history.save()
        with connection.cursor() as cur:
            self.assertEqual(blend.v3_fills_ingested_from(cur), t0 + 50_000 + blend.INGEST_MARGIN_S)
        stats = blend.build_panel(now=now, say=quiet)
        self.assertEqual((stats["windows"], stats["skipped_not_ingested"]), (1, 1))
        self.assertEqual(set(UpdownCheckpoint.objects.values_list("window_id", flat=True)), {cid(1)})
        self.assertFalse(UpdownCheckpoint.objects.filter(window_id=old).exists())
        # priced as a V3 window: at the last checkpoint the average has ended 30 bp up, and the tail floor
        # is the V3 feeds'
        self.assertAlmostEqual(UpdownCheckpoint.objects.get(window_id=cid(1), f=0.99).fv_cal, 1 - 0.0025 / 2, 9)


    def test_an_efficiency_path_follows_the_windows_feed(self):
        start = 1_796_950_800

        def close(second):
            return 100.0 if second < start + 250 else 100.2

        # no σ: a value only once nothing is left to come — from the end of the average for a V3 window ...
        path = efficiency._fv_path("5m", "BTC", start, start + 300, close, {}, {}, True)
        self.assertTrue(all(value != value for value in path[:295]))
        sample = (14 * 100.0 + 46 * 100.2) / 60
        fv = fairvalue.fair_value(math.log(sample / 100.0), 0.0, 0, 0.94, 0.5e-4)
        self.assertAlmostEqual(path[295], 0.0025 / 2 + (1 - 0.0025) * fv, 12)
        # ... and from the settle sample 35 s before the end for the old resolver's
        path = efficiency._fv_path("5m", "BTC", start, start + 300, close, {}, {})
        self.assertTrue(all(value != value for value in path[:264]))
        fv = fairvalue.fair_value(math.log(100.2 / 100.0), 0.0, 0, 0.98, 2.0e-4)
        self.assertAlmostEqual(path[264], 0.01 / 2 + (1 - 0.01) * fv, 12)


    def test_the_health_report_takes_v3_windows_as_identified_and_the_slot_once(self):
        now = int(time.time())
        end = now // 300 * 300 - 3600
        self.slot(end - 300, resolved=end + 80)
        with connection.cursor() as cur:
            report = monitors.health_report(cur, dj_timezone.now(), hours=48)
        coverage = report["coverage"]
        self.assertEqual(coverage["by_method"], {"registry": 1, "v3_request": 1})
        self.assertEqual((coverage["markets"], coverage["registered"], coverage["v3_unadopted"]), (2, 2, []))
        self.assertFalse([p for p in report["problems"] if "registered creator" in p or "V3 coin" in p])
        self.assertEqual(report["resolution"], {"5m": {"windows": 1, "off": 0}})


    def test_the_health_report_names_a_coin_request_without_a_row(self):
        now = int(time.time())
        start = now // 300 * 300 - 3600
        self.slot(start, resolved=start + 380)
        condition(7, "ADA_USD_TWAP_60", 300, dt(start))
        # one made a minute ago is the identify job's to take first
        condition(8, "ADA_USD_TWAP_60", 900, dt(start + 86_400), created_at=dt(now - 60))
        with connection.cursor() as cur:
            windows.adopt_v3(cur)
            report = monitors.health_report(cur, dj_timezone.now(), hours=48)
        self.assertEqual(report["coverage"]["v3_unadopted"],
                         [{"feed": "ADA_USD_TWAP_60", "window_seconds": 300, "windows": 1}])
        self.assertIn("1 V3 coin window(s) of the last 48 h have no row (ADA_USD_TWAP_60 / 300 s)",
                      report["problems"])
