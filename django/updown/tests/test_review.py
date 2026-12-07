############################################################
#  [*] Review-fix tests — timing, races, settling, daemon
#
#  The fixes of the 2026-09-29 code review, each pinned:
#
#    - learn: the resolver assets' proxy is sampled at the
#      resolving feed's open / settle offsets from our 1 s
#      feed (a move inside the last 35 s flips it), other
#      candidates fall back to plain REST klines, each with
#      its own error table; the binomial guard passes the
#      true asset's rare miss and fails a wrong asset
#    - windows: a label committed after the run read the
#      registry is used (re-read under the account row lock);
#      rows left without an asset are relabelled by the sweep;
#      a resolved flagged window is settled from its
#      resolution and never moved again; no_preparation rows
#      are retried; a discontinued series is not due in slot
#      elimination
#    - live: no fair value for an unsettled flagged window
#    - monitors: the proxy alert counts big moves only — a
#      quiet regime's coin flips do not alert, one account a
#      slot off does (pooled and by asset)
#    - daemon: REST repairs store closed seconds only; the
#      hole scan requests a trailing gap, and again after
#      HOLE_RETRY_S; a naive --history time is UTC
############################################################


import math
import queue
import time
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.db import connection
from django.test import SimpleTestCase, TestCase

from polyscanner.models import MarketResolution
from updown import fairvalue, identify, learn, monitors, reference, windows
from updown.management.commands import ingest_reference
from updown.models import UpdownAccount, UpdownWindow
from updown.tests.support import make_market, make_window

BTC_5M = "0xd5cb79fb5ada0468734268fb62c1c92dabbacb88"
SOL_5M = "0x04c8c7bf2888ab1bc236c9d339cb3018773f27bc"








############################################################
# _window
############################################################
#
# A stored 5m window row of `creator` starting at `begin`
# (any column overridable), with its market
# (support.make_window).
#
# Used by:
#   - the test classes below
############################################################

def _window(cid, creator, begin, **fields):
    values = dict(asset="BTC", horizon="5m", start=datetime.fromtimestamp(begin, timezone.utc),
                  end=datetime.fromtimestamp(begin + 300, timezone.utc), method="registry", confidence=0.9999,
                  created_block=1000, created_ts=datetime.fromtimestamp(begin - 86033, timezone.utc))
    values.update(fields)
    return make_window(cid, creator=creator, **values)








############################################################
# LearnTimingTests
############################################################

class LearnTimingTests(TestCase):

    def test_the_feed_proxy_samples_the_resolving_timing(self):
        start = 1_790_000_100
        end = start + 300
        # up 3 bp to 35 s before the end, then down below the open
        with connection.cursor() as cur:
            reference.write_rows(cur, [
                {"symbol": "SOLUSDT", "t": t, "o": 100.0, "h": 100.0, "l": 100.0,
                 "c": 100.0 if t < start else (100.03 if t < end - 30 else 99.9), "v": 1.0}
                for t in range(start - 120, end + 10)
            ])
        rest = [(start, 100.0, 0, 0, 99.9, 1.0)]
        with connection.cursor() as cur, mock.patch("updown.reference.fetch_rest_klines", return_value=rest):
            proxy = learn.Proxy(cur, None, "5m", [start])
            up, move, timing = proxy("SOL", start, end)
            self.assertEqual((up, timing), (1, "offset"))
            self.assertAlmostEqual(move, 3.0, 3)
            # a candidate without our feed: the plain REST kline, Down
            self.assertEqual(proxy("ADA", start, end)[::2], (0, "plain"))


    def test_error_tables_per_timing(self):
        self.assertEqual(identify.move_eps(7.0, "offset"), 0.013)
        self.assertEqual(identify.move_eps(7.0, "plain"), 0.074)
        self.assertEqual(identify.move_eps(7.0), identify.move_eps(7.0, "offset"))


    def test_the_guard_passes_a_rare_miss_and_fails_a_wrong_asset(self):
        outcomes = [(i * 300, i * 300 + 300, 1) for i in range(15)]

        def proxy_with(misses):
            return lambda c, s, e: (0 if s // 300 < misses else 1, 8.0, "offset")

        passes, agreement, n, tail = learn.guard("BTC", outcomes, proxy_with(1))
        # 14 / 15 = 93% agreement — the old 95% bar failed the true asset here
        self.assertTrue(passes)
        self.assertEqual(n, 15)
        self.assertLess(agreement, 0.95)
        self.assertFalse(learn.guard("BTC", outcomes, proxy_with(4))[0])
        # plain timing tolerates more: 2 misses in 15
        plain = lambda c, s, e: (0 if s // 300 < 2 else 1, 8.0, "plain")  # noqa: E731
        self.assertTrue(learn.guard("BTC", outcomes, plain)[0])








############################################################
# RaceAndSweepTests
############################################################

class RaceAndSweepTests(TestCase):

    def test_a_label_committed_mid_run_is_used(self):
        # the run's registry (empty here) predates the label the
        # database holds for BTC_5M: the cluster re-reads it
        creation = {"condition_id": make_market("0x" + "c7" * 32).condition_id, "block": 5000, "ts": 1_790_556_963,
                    "log_index": 1, "creator": BTC_5M}
        by_method, unknown = windows.process_cluster([creation], {creation["condition_id"]: ""}, {}, {})
        self.assertEqual((by_method, unknown), ({"registry": 1}, set()))
        self.assertEqual(UpdownWindow.objects.get(condition_id=creation["condition_id"]).asset, "BTC")


    def test_the_relabel_sweep(self):
        base = 1_790_556_963 + 86033
        for i in range(3):
            _window(f"0x{0xd00 + i:064x}", BTC_5M, (base // 300 + i) * 300, asset=None, horizon=None, start=None,
                    end=None, method="unknown", confidence=0.0,
                    created_ts=datetime.fromtimestamp(base - 86033 + 300 * i, timezone.utc))
        self.assertEqual(windows.relabel_sweep(say=lambda line: None), 3)
        rows = UpdownWindow.objects.filter(creator_id=BTC_5M).order_by("created_ts")
        self.assertEqual({(r.asset, r.horizon, r.method, r.confidence) for r in rows},
                         {("BTC", "5m", "registry", 0.9999)})
        self.assertEqual([int(r.start.timestamp()) for r in rows],
                         [identify.window_start(int(r.created_ts.timestamp()), "5m") for r in rows])
        self.assertEqual(windows.relabel_sweep(say=lambda line: None), 0)


    def test_a_resolved_flagged_window_is_settled(self):
        created = 1_790_556_963
        assigned = identify.window_start(created, "5m")
        true_start = assigned - 3 * 300
        row = _window("0x" + "c8" * 32, BTC_5M, assigned, ambiguous=True, confidence=0.4,
                      created_ts=datetime.fromtimestamp(created, timezone.utc))
        MarketResolution.objects.create(market=row.condition, payout_numerators=[1, 0], winning_index=0, source="chain",
                                        resolved_at=datetime.fromtimestamp(true_start + 300 + 31, timezone.utc))
        self.assertEqual(windows.settle_flagged(say=lambda line: None), 1)
        row.refresh_from_db()
        self.assertEqual((int(row.start.timestamp()), row.settled, row.ambiguous, row.confidence),
                         (true_start, True, False, 0.998))
        # the start rule never moves a settled start again
        windows.rederive(say=lambda line: None)
        row.refresh_from_db()
        self.assertEqual(int(row.start.timestamp()), true_start)
        self.assertEqual(windows.settle_flagged(say=lambda line: None), 0)


    def test_a_discontinued_series_is_not_due(self):
        registry = {"0xaa": ("BTC", "5m"), "0xbb": ("ETH", "5m"), "0xcc": ("SOL", "5m")}
        ts = 1_790_556_963
        batch = [("0xaa", ts), ("0xbb", ts + 1), ("0xnew", ts + 2)]
        # SOL 5m is missing from the batch: with every registered series due, the new account "is" SOL
        self.assertEqual(identify.eliminate("0xnew", ts, batch, registry), ("SOL", "5m"))
        # SOL's accounts stopped long ago: only BTC / ETH are active — nothing is missing, no guess
        self.assertIsNone(identify.eliminate("0xnew", ts, batch, registry, active={("BTC", "5m"), ("ETH", "5m")}))
        labelled = {s: (a, h, "research_outcomes") for s, (a, h) in registry.items()}
        seen = {"0xaa": (1, 90_000), "0xbb": (1, 90_000), "0xcc": (1, 40_000)}
        self.assertEqual(windows.active_series(labelled, seen, 90_000), {("BTC", "5m"), ("ETH", "5m")})
        self.assertEqual(windows.active_series(labelled, seen, 55_000), set(registry.values()))








############################################################
# LiveAmbiguousTests
############################################################

class LiveAmbiguousTests(TestCase):

    def test_no_fair_value_for_an_unsettled_flagged_window(self):
        fairvalue._SIGMA_CACHE.clear()
        now = int(time.time())
        start = now - 60
        _window("0x" + "c9" * 32, BTC_5M, start, ambiguous=True, confidence=0.4)
        _window("0x" + "ca" * 32, BTC_5M, start)
        minute = now // 60 * 60
        with connection.cursor() as cur:
            # 70 minutes of 1 m history (σ) and the window's seconds
            reference.write_rows(cur, [
                {"symbol": "BTCUSDT", "t": t, "o": 1.0, "h": 1.0, "l": 1.0,
                 "c": 1.0004 if (t // 60) % 2 else 1.0, "v": 1.0}
                for t in [minute - 60 * j for j in range(1, 71)]
            ] + [{"symbol": "BTCUSDT", "t": t, "o": 1.0, "h": 1.0, "l": 1.0, "c": 1.0002, "v": 1.0}
                 for t in range(start - 60, now)])
            snap = fairvalue.live_snapshot(cur, now=now + 0.5)
        found = {w["condition_id"]: w for w in snap["windows"]}
        flagged, control = found["0x" + "c9" * 32], found["0x" + "ca" * 32]
        self.assertIsNotNone(control["fv_cal"])
        self.assertEqual((flagged["fv"], flagged["fv_cal"]), (None, None))
        self.assertIn("ambiguous_start", flagged["flags"])








############################################################
# MonitorProxyTests
############################################################

class MonitorProxyTests(SimpleTestCase):

    def test_a_quiet_regime_does_not_alert(self):
        assets = ["BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "ZEC"]
        # 300 sub-bp moves at a coin flip, 700 big moves agreeing,
        # and an asset with too few big moves to be judged alone
        samples = [("5m", assets[i % 7], True, 0.2, i % 2 == 0) for i in range(300)]
        samples += [("5m", assets[i % 7], i % 3 == 0, 8.0, i % 3 == 0) for i in range(700)]
        samples += [("5m", "HYPE", True, 12.0, False)] * 5
        proxy, problems = monitors.proxy_agreement(samples)
        doc = proxy["5m"]
        self.assertEqual((doc["windows"], doc["agree"], doc["big_windows"], doc["big_agree"]), (1005, 850, 705, 700))
        # the all-window share (84.6%) is informational only
        self.assertEqual(problems, [])
        self.assertEqual(doc["worst_asset"]["share"], 1.0)
        self.assertNotEqual(doc["worst_asset"]["asset"], "HYPE")


    def test_one_account_a_slot_off_alerts(self):
        assets = ["BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "ZEC", "HYPE"]
        samples = [("15m", a, True, 6.0, a != "ZEC" or i % 2 == 0) for a in assets for i in range(40)]
        proxy, problems = monitors.proxy_agreement(samples)
        doc = proxy["15m"]
        self.assertEqual((doc["big_windows"], doc["big_agree"]), (320, 300))
        self.assertEqual(doc["worst_asset"], {"asset": "ZEC", "windows": 40, "agree": 20, "share": 0.5})
        self.assertEqual(problems, [
            "15m Binance proxy agrees with only 300/320 outcomes of moves ≥ 5 bp",
            "15m ZEC: Binance proxy agrees with only 20/40 outcomes of moves ≥ 5 bp",
        ])








############################################################
# DaemonTests
############################################################

class DaemonTests(TestCase):

    def test_rest_repairs_store_closed_seconds_only(self):
        now = int(time.time())
        rows = [(t, 1.0, 1.0, 1.0, 1.0, 1.0) for t in range(now - 5, now + 5)]
        with mock.patch("updown.reference.fetch_rest_klines", return_value=rows):
            got = reference.rest_rows(None, "BTCUSDT", now - 5, now + 5)
        # the second still forming (and anything after it) is dropped
        self.assertLessEqual(max(r["t"] for r in got), int(time.time()) - 2)
        self.assertGreaterEqual(max(r["t"] for r in got), now - 2)


    def test_the_hole_scan_requests_a_trailing_gap_again_after_the_retry_time(self):
        now = int(time.time())
        with connection.cursor() as cur:
            reference.write_rows(cur, [{"symbol": s, "t": t, "o": 1.0, "h": 1.0, "l": 1.0, "c": 1.0, "v": 1.0}
                                       for s in reference.SPOT_SYMBOLS for t in range(now - 300, now - 60)])
        repairer = mock.Mock(requests=queue.Queue())
        command = ingest_reference.Command()
        repaired = {}
        command._scan_holes(repairer, repaired)
        requested = [repairer.requests.get_nowait() for _ in range(repairer.requests.qsize())]
        self.assertEqual(sorted(r[0] for r in requested), sorted(reference.SPOT_SYMBOLS))
        self.assertTrue(all(r[1] == now - 60 and r[2] >= now - 2 for r in requested))
        # asked again only after HOLE_RETRY_S
        command._scan_holes(repairer, repaired)
        self.assertEqual(repairer.requests.qsize(), 0)
        for hole in list(repaired):
            repaired[hole] -= ingest_reference.HOLE_RETRY_S + 1
        command._scan_holes(repairer, repaired)
        self.assertEqual(repairer.requests.qsize(), len(reference.SPOT_SYMBOLS))


    def test_a_naive_history_time_is_utc(self):
        self.assertEqual(ingest_reference.history_since("2026-08-31T12:00:00"),
                         datetime(2026, 8, 31, 12, tzinfo=timezone.utc))
        self.assertEqual(ingest_reference.history_since("2026-08-31T15:00:00+03:00"),
                         datetime(2026, 8, 31, 12, tzinfo=timezone.utc))
        self.assertEqual(ingest_reference.history_since("2026-08-31T12:00:00Z"),
                         datetime(2026, 8, 31, 12, tzinfo=timezone.utc))
