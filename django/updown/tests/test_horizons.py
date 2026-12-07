############################################################
#  [*] Hourly and daily series tests — the 1h / 1d horizons
#
#  The resolver's 1h / 1d series (16 accounts since
#  2026-10-19) through every layer. The REAL first day of the
#  HYPE hourly account and the whole October history of one
#  daily account (fixtures/series_1h_1d.json: creation times,
#  log order and chain resolutions as production held them
#  on 2026-10-27) carry the measured rules:
#
#    - a window starts at the grid point nearest created_ts
#      + LEAD_S for both horizons; the daily grid is noon New
#      York time, so the window spanning the 2026-11-01 DST
#      switch lasts 25 h (23 h in March) and is no gap, and a
#      creation an hour early is only flagged
#    - the bootstrap bursts (25 hourly / 2 daily markets in
#      one block, their windows in random order) come out
#      flagged together with the regular creation they clash
#      with; every other start is the one its resolution
#      names
#    - cadence says 1h / 1d (never the 15m a bootstrap gap
#      suggests); slot elimination knows when 1h / 1d are due
#      and keeps a daily series active between its creations
#    - identify_updown: accounts recorded before their
#      horizon existed get it on the next run without a new
#      creation, every row a start and end, and the flagged
#      rows settle from their resolutions; a resolution far
#      from a grid point settles nothing
#    - learn_updown_accounts: an hourly account whose rows
#      still lack a start, and a daily one across the DST
#      switch, are labelled from REST klines (1h bars for the
#      daily windows, read once per run), the burst kept out;
#      a label arriving after the settle (learned or swept)
#      gives the settled rows their confidence
#    - downstream: no fair value, panel row, fit, efficiency
#      row or live window for 1h / 1d, fv_version unchanged,
#      the window endpoint without a series, and the health
#      report's resolution check
############################################################


import bisect
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.utils import timezone as dj_timezone

from analytics.tests.test_api import ApiTestCase, insert_trades
from polyscanner.models import Market, MarketResolution, ScanSegment
from updown import blend, efficiency, fairvalue, identify, learn, monitors, reference, windows
from updown.identify import CRYPTO_ORACLE
from updown.models import UpdownAccount, UpdownCheckpoint, UpdownWindow
from updown.tests.support import make_market, make_window

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "series_1h_1d.json").read_text())
HOURLY, DAILY = FIXTURE["hourly"], FIXTURE["daily"]
NEW_YORK = ZoneInfo("America/New_York")
CANDIDATES = ["BTC", "ETH", "SOL", "XRP"]








############################################################
# at / dt
############################################################
#
# A UTC wall-clock time as unix seconds, and unix seconds as
# an aware datetime.
#
# Used by:
#   - the helpers and test classes below
############################################################

def at(*fields):
    return int(datetime(*fields, tzinfo=timezone.utc).timestamp())


def dt(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc)








############################################################
# truth
############################################################
#
# The window a fixture row's resolution names, worked out
# without the grid code: the end is the last whole hour
# before the resolution (the resolver reports 47–152 s after
# it), the start one horizon earlier — every fixture window
# lies inside EDT, so its days are 24 h.
#
# Used by:
#   - GridTests, SequenceTests, JobTests, LearnHorizonTests
############################################################

def truth(row, horizon):
    end = (row[3] - 5) // 3600 * 3600
    return end - identify.HORIZON_S[horizon], end








############################################################
# store_series
############################################################
#
# A fixture account as production held it on 2026-10-27:
# the account unknown and without a horizon, every row
# method unknown with no horizon, start or flag, each market
# with its chain resolution where it had one — `outcome`
# replaces the real winning index (a function of the row's
# true window start). Returns the condition ids in chain
# order.
#
# Used by:
#   - JobTests, LearnHorizonTests (below)
############################################################

def store_series(series, tag, outcome=None, sender=None):
    sender = sender or series["sender"]
    rows = series["rows"]
    UpdownAccount.objects.create(sender=sender, source="unknown", first_seen_block=rows[0][1],
                                 last_seen_block=rows[-1][1])
    cids = []
    for i, row in enumerate(rows):
        ts, block, index, resolved, winning = row
        cid = "0x" + f"{tag:02x}{i:062x}"
        market = Market.objects.create(condition_id=cid, oracle=CRYPTO_ORACLE, created_block=block, source="chain")
        UpdownWindow.objects.create(condition_id=cid, method="unknown", creator_id=sender, created_block=block,
                                    created_ts=dt(ts), created_log_index=index)
        if resolved is not None:
            if outcome is not None:
                winning = 0 if outcome(row) else 1
            MarketResolution.objects.create(market=market, payout_numerators=[1, 0] if winning == 0 else [0, 1],
                                            winning_index=winning, source="chain", resolved_at=dt(resolved))
        cids.append(cid)
    return cids








############################################################
# NoRpc
############################################################
#
# The RPC of a run with nothing pending: never asked,
# counted like PolygonRpc.
#
# Used by:
#   - JobTests (below)
############################################################

class NoRpc:
    calls = 0








############################################################
# GridTests
############################################################

class GridTests(SimpleTestCase):

    def test_hourly_windows_start_on_the_hour_a_day_ahead(self):
        # every regular creation of the HYPE account (hh:05:56 …
        # hh:07:33) rounds onto the hour its resolution names
        for row in HOURLY["rows"][25:]:
            self.assertEqual(identify.window_start(row[0], "1h"), truth(row, "1h")[0], row)
        self.assertEqual(identify.grid_floor(at(2026, 10, 20, 17, 59, 59), "1h"), at(2026, 10, 20, 17))
        self.assertEqual(identify.window_end(at(2026, 10, 20, 17), "1h"), at(2026, 10, 20, 18))


    def test_daily_windows_run_from_noon_to_noon_new_york_time(self):
        for row in DAILY["rows"][2:8]:
            self.assertEqual(identify.window_start(row[0], "1d"), truth(row, "1d")[0], row)
        # noon EDT is 16:00 UTC, noon EST 17:00 UTC
        self.assertEqual(identify.grid_floor(at(2026, 10, 31, 23), "1d"), at(2026, 10, 31, 16))
        self.assertEqual(identify.grid_floor(at(2026, 11, 1, 16, 59), "1d"), at(2026, 10, 31, 16))
        self.assertEqual(identify.grid_floor(at(2026, 11, 1, 17), "1d"), at(2026, 11, 1, 17))
        self.assertEqual(identify.grid_floor(at(2026, 11, 2, 3), "1d"), at(2026, 11, 1, 17))


    def test_the_windows_across_the_dst_switches(self):
        # created at 12:06 EDT on 10-30: noon EDT 10-31 → noon EST 11-01
        start = identify.window_start(at(2026, 10, 30, 16, 6, 29), "1d")
        self.assertEqual((start, identify.window_end(start, "1d")), (at(2026, 10, 31, 16), at(2026, 11, 1, 17)))
        # the next one, whether created at 16:06 or at 17:06 UTC
        self.assertEqual(identify.window_start(at(2026, 10, 31, 16, 6, 29), "1d"), at(2026, 11, 1, 17))
        self.assertEqual(identify.window_start(at(2026, 10, 31, 17, 6, 29), "1d"), at(2026, 11, 1, 17))
        self.assertEqual(identify.window_end(at(2026, 11, 1, 17), "1d"), at(2026, 11, 2, 17))
        # spring: noon EST 03-13 → noon EDT 03-14, 23 h
        self.assertEqual(identify.window_end(at(2027, 3, 13, 17), "1d"), at(2027, 3, 14, 16))
        # a 4h window keeps its 4 h, and a summer creation the slot the epoch grid gave it
        self.assertEqual(identify.window_end(at(2026, 10, 31, 20), "4h"), at(2026, 11, 1, 0))
        self.assertEqual(identify.window_start(at(2026, 10, 31, 1, 6, 7), "4h"), at(2026, 11, 1, 0))








############################################################
# SequenceTests
############################################################
#
# identify.assign, the cadence and slot elimination on the
# fixture's real sequences.
############################################################

class SequenceTests(SimpleTestCase):

    def assigned(self, stamps, horizon):
        out = identify.assign([{"condition_id": f"c{i}", "ts": ts, "fixed": None} for i, ts in enumerate(stamps)],
                              horizon)
        return [out[f"c{i}"] for i in range(len(stamps))]


    def test_the_hourly_bootstrap_burst_is_flagged_and_the_rest_is_right(self):
        out = self.assigned([row[0] for row in HOURLY["rows"]], "1h")
        # the burst opened the windows of the next 25 hours in random
        # order; rounding puts them all on one slot, which the first
        # regular creation (14 min later) rounds onto too
        self.assertEqual(len({truth(row, "1h")[0] for row in HOURLY["rows"][:25]}), 25)
        self.assertEqual({start for start, _flag in out[:26]}, {at(2026, 10, 20, 14)})
        self.assertEqual([i for i, (_start, flag) in enumerate(out) if flag], list(range(26)))
        for i, row in enumerate(HOURLY["rows"][25:], start=25):
            self.assertEqual(out[i][0], truth(row, "1h")[0], i)


    def test_the_daily_bootstrap_and_the_rest(self):
        out = self.assigned([row[0] for row in DAILY["rows"]], "1d")
        self.assertEqual([flag for _start, flag in out], [True] * 3 + [False] * 7)
        for i, row in enumerate(DAILY["rows"][2:8], start=2):
            self.assertEqual(out[i][0], truth(row, "1d")[0], i)
        # the two not resolved yet: the next two noons
        self.assertEqual([start for start, _flag in out[8:]], [at(2026, 10, 26, 16), at(2026, 10, 27, 16)])


    def test_a_daily_series_across_the_switch(self):
        # created a day ahead at noon New York + 6 min (17:06 UTC
        # once in EST): the 25 h window is no gap
        stamps = [at(2026, 10, 29, 16, 6, 29), at(2026, 10, 30, 16, 6, 29), at(2026, 10, 31, 17, 6, 29),
                  at(2026, 11, 1, 17, 6, 29)]
        self.assertEqual(self.assigned(stamps, "1d"), [(at(2026, 10, 30, 16), False), (at(2026, 10, 31, 16), False),
                                                      (at(2026, 11, 1, 17), False), (at(2026, 11, 2, 17), False)])
        # still at 16:06 UTC on 10-31: the right noon, flagged
        stamps[2] = at(2026, 10, 31, 16, 6, 29)
        out = self.assigned(stamps, "1d")
        self.assertEqual(out[2], (at(2026, 11, 1, 17), True))
        self.assertEqual((out[1][1], out[3][1]), (False, False))


    def test_cadence(self):
        hourly = [row[0] for row in HOURLY["rows"]]
        self.assertEqual(identify.horizon_from_cadence(hourly, need=3), "1h")
        # 25 creations in one second, 14 min to the first regular
        # one (a 15m-sized gap) and one hourly gap: no answer, not 15m
        self.assertIsNone(identify.horizon_from_cadence(hourly[:27]))
        self.assertEqual(identify.horizon_from_cadence(hourly[:28]), "1h")
        self.assertEqual(identify.horizon_from_cadence([row[0] for row in DAILY["rows"]], need=3), "1d")
        # the DST day's 25 h gap votes for nothing
        self.assertEqual(identify.horizon_from_cadence([0, 86400, 176400, 262800]), "1d")


    def test_slot_elimination_with_hourly_and_daily_series(self):
        registry = {"0xbtc1h": ("BTC", "1h"), "0xbtc1d": ("BTC", "1d"), "0xeth1d": ("ETH", "1d")}
        # the 16:06 UTC batch fills the slot of noon EDT the next day
        noon = at(2026, 10, 26, 16, 6, 29)
        batch = [("0xbtc1h", noon), ("0xbtc1d", noon), ("0xnew", noon + 1)]
        self.assertEqual(identify.eliminate("0xnew", noon + 1, batch, registry), ("ETH", "1d"))
        # an hour earlier no daily series is due: nothing is missing
        batch = [("0xbtc1h", noon - 3600), ("0xnew", noon - 3599)]
        self.assertIsNone(identify.eliminate("0xnew", noon - 3599, batch, registry))
        # a daily account last seen a day ago (57,600 blocks) is active;
        # 40,000 blocks on only the daily one seen at 100,000 still is
        labelled = {s: (a, h, "learned") for s, (a, h) in registry.items()}
        seen = {"0xbtc1h": (1, 100_000), "0xbtc1d": (1, 100_000), "0xeth1d": (1, 100_000 - 57_600)}
        self.assertEqual(windows.active_series(labelled, seen, 100_000), set(registry.values()))
        self.assertEqual(windows.active_series(labelled, seen, 140_000), {("BTC", "1d")})








############################################################
# JobTests
############################################################

class JobTests(TestCase):

    def run_job(self):
        return windows.run(NoRpc(), rate=0, say=lambda line: None)


    def test_accounts_seen_before_their_horizon_get_it_on_the_next_run(self):
        hourly, daily = store_series(HOURLY, 1), store_series(DAILY, 2)
        stats = self.run_job()
        self.assertEqual(stats["cadence"], {HOURLY["sender"]: "1h", DAILY["sender"]: "1d"})
        # the bursts and the creations they clash with, all resolved
        self.assertEqual(stats["settled"], 26 + 3)
        for series, cids, horizon, flagged in ((HOURLY, hourly, "1h", 26), (DAILY, daily, "1d", 3)):
            self.assertEqual(UpdownAccount.objects.get(sender=series["sender"]).horizon, horizon)
            stored = {w.condition_id: w for w in UpdownWindow.objects.filter(creator_id=series["sender"])}
            for i, (cid, row) in enumerate(zip(cids, series["rows"])):
                window = stored[cid]
                self.assertEqual((window.horizon, window.ambiguous, window.settled), (horizon, False, i < flagged), i)
                if row[3] is not None:
                    self.assertEqual((int(window.start.timestamp()), int(window.end.timestamp())),
                                     truth(row, horizon), i)
        # the daily rows still to resolve: the next two noons, a day each
        for cid, start in zip(daily[8:], (at(2026, 10, 26, 16), at(2026, 10, 27, 16))):
            window = UpdownWindow.objects.get(condition_id=cid)
            self.assertEqual((int(window.start.timestamp()), int(window.end.timestamp())), (start, start + 86400))
        again = self.run_job()
        self.assertEqual((again["cadence"], again["settled"]), ({}, 0))


    def test_the_daily_window_across_the_switch_and_its_settling(self):
        sender = "0x" + "d1" * 20
        UpdownAccount.objects.create(sender=sender, asset="BTC", horizon="1d", source="learned")
        stamps = [at(2026, 10, 29, 16, 6, 29), at(2026, 10, 30, 16, 6, 29), at(2026, 10, 31, 16, 6, 29),
                  at(2026, 11, 1, 17, 6, 29)]
        creations = [{"condition_id": make_market("0x" + f"{0xd100 + i:064x}").condition_id,
                      "block": 97_000_000 + 57_600 * i, "ts": ts, "log_index": 1, "creator": sender}
                     for i, ts in enumerate(stamps)]
        for creation in creations:
            windows.process_cluster([creation], {creation["condition_id"]: ""}, {}, {})
        rows = [UpdownWindow.objects.get(condition_id=c["condition_id"]) for c in creations]
        self.assertEqual([(int(r.start.timestamp()), int(r.end.timestamp()), r.ambiguous) for r in rows], [
            (at(2026, 10, 30, 16), at(2026, 10, 31, 16), False),
            (at(2026, 10, 31, 16), at(2026, 11, 1, 17), False),
            (at(2026, 11, 1, 17), at(2026, 11, 2, 17), True),
            (at(2026, 11, 2, 17), at(2026, 11, 3, 17), False),
        ])
        self.assertEqual({(r.asset, r.method) for r in rows}, {("BTC", "outcome_match")})
        # resolved 80 s after noon EST: settled where it was
        MarketResolution.objects.create(market=rows[2].condition, payout_numerators=[1, 0], winning_index=0,
                                        source="chain", resolved_at=dt(at(2026, 11, 2, 17, 1, 20)))
        self.assertEqual(windows.settle_flagged(say=lambda line: None), 1)
        rows[2].refresh_from_db()
        self.assertEqual((int(rows[2].start.timestamp()), int(rows[2].end.timestamp()), rows[2].settled,
                          rows[2].ambiguous, rows[2].confidence),
                         (at(2026, 11, 1, 17), at(2026, 11, 2, 17), True, False, 0.998))


    def test_a_resolution_far_from_a_grid_point_settles_nothing(self):
        # a daily boundary that stayed at 16:00 UTC: the resolution
        # comes before the stored end, 23 h after the noon before it
        cid = "0x" + "d2" * 32
        window = make_window(cid, creator="0x" + "d2" * 20, asset="BTC", horizon="1d", method="outcome_match",
                             start=dt(at(2026, 11, 1, 17)), end=dt(at(2026, 11, 2, 17)), ambiguous=True,
                             confidence=0.4, created_block=1, created_ts=dt(at(2026, 10, 31, 16, 6, 29)))
        MarketResolution.objects.create(market=window.condition, payout_numerators=[1, 0], winning_index=0,
                                        source="chain", resolved_at=dt(at(2026, 11, 2, 16, 1, 20)))
        self.assertEqual(windows.settle_flagged(say=lambda line: None), 0)
        row = UpdownWindow.objects.get(condition_id=cid)
        self.assertEqual((row.ambiguous, row.settled, int(row.start.timestamp())), (True, False, at(2026, 11, 1, 17)))


    def test_a_late_label_gives_settled_rows_their_confidence(self):
        # settled while its creator had no label (confidence 0), then
        # relabelled: the replay never rewrites a settled row
        sender = "0xd5cb79fb5ada0468734268fb62c1c92dabbacb88"
        start = at(2026, 10, 20, 14)
        make_window("0x" + "d5" * 32, creator=sender, method="unknown", start=dt(start), end=dt(start + 300),
                    settled=True, confidence=0.0, created_block=1, created_ts=dt(start - 86_011))
        self.assertEqual(windows.relabel_sweep(say=lambda line: None), 1)
        row = UpdownWindow.objects.get(condition_id="0x" + "d5" * 32)
        self.assertEqual((row.asset, row.horizon, row.method, row.confidence, int(row.start.timestamp())),
                         ("BTC", "5m", "registry", 0.998, start))








############################################################
# LearnHorizonTests
############################################################
#
# learn_one on accounts as production held them (rows
# without horizon, start or flag), the Binance REST klines
# stubbed: SOL's bars follow the outcomes, the other
# candidates' bars another pattern. The local feed is empty,
# so every candidate is read through REST.
############################################################

class LearnHorizonTests(TestCase):

    @staticmethod
    def hour_up(symbol, hour):
        return hour % 2 == 0 if symbol == "SOLUSDT" else hour % 3 == 0


    def hourly_klines(self, session, symbol, interval, start, end, pace=0.25, timeout=20):
        self.assertEqual(interval, "1h")
        return [(t, 100.0, 0, 0, 100.1 if self.hour_up(symbol, t // 3600) else 99.9, 1.0)
                for t in range(start - start % 3600, end, 3600)]


    def test_an_hourly_account_without_starts_is_labelled_and_back_filled(self):
        def outcome(row):
            return self.hour_up("SOLUSDT", truth(row, "1h")[0] // 3600)

        cids = store_series(HOURLY, 3, outcome=outcome)
        with mock.patch("updown.reference.fetch_rest_klines", self.hourly_klines):
            result = learn.learn_one(HOURLY["sender"], None, CANDIDATES)
        self.assertEqual((result["result"], result["asset"], result["horizon"]), ("learned", "SOL", "1h"))
        # the 26 flagged rows stay out: the burst's 25 would have
        # collapsed onto one window, with both outcomes
        self.assertEqual(result["windows"], 23)
        account = UpdownAccount.objects.get(sender=HOURLY["sender"])
        self.assertEqual((account.asset, account.horizon, account.source), ("SOL", "1h", "learned"))
        rows = [UpdownWindow.objects.get(condition_id=cid) for cid in cids]
        self.assertEqual({(r.asset, r.horizon, r.method) for r in rows}, {("SOL", "1h", "outcome_match")})
        self.assertEqual([r.ambiguous for r in rows], [True] * 26 + [False] * 23)
        self.assertEqual({r.confidence for r in rows[26:]}, {0.998})
        self.assertTrue(all((r.end - r.start).total_seconds() == 3600 for r in rows))


    def test_after_identify_settled_the_burst_every_window_counts(self):
        # the order after the deploy: identify gives the horizon and
        # settles the burst (confidence 0 — no asset), then learning
        def outcome(row):
            return self.hour_up("SOLUSDT", truth(row, "1h")[0] // 3600)

        cids = store_series(HOURLY, 6, outcome=outcome)
        self.assertEqual(windows.run(NoRpc(), rate=0, say=lambda line: None)["settled"], 26)
        with mock.patch("updown.reference.fetch_rest_klines", self.hourly_klines):
            result = learn.learn_one(HOURLY["sender"], None, CANDIDATES)
        self.assertEqual((result["result"], result["asset"], result["windows"]), ("learned", "SOL", 49))
        rows = [UpdownWindow.objects.get(condition_id=cid) for cid in cids]
        self.assertEqual({(r.asset, r.method, r.confidence, r.ambiguous) for r in rows},
                         {("SOL", "outcome_match", 0.998, False)})
        self.assertEqual([r.settled for r in rows], [True] * 26 + [False] * 23)
        for row, window in zip(HOURLY["rows"], rows):
            self.assertEqual((int(window.start.timestamp()), int(window.end.timestamp())), truth(row, "1h"))


    def test_a_daily_account_across_the_switch_is_labelled(self):
        # noon New York from 10-21 on, and SOL's level at each
        noons = [int(datetime(2026, 10, 21, 12, tzinfo=NEW_YORK).timestamp())]
        while len(noons) < 17:
            day = datetime.fromtimestamp(noons[-1], NEW_YORK).date() + timedelta(days=1)
            noons.append(int(datetime(day.year, day.month, day.day, 12, tzinfo=NEW_YORK).timestamp()))
        self.assertIn(at(2026, 11, 1, 17), noons)

        def day_up(symbol, k):
            return k % 2 == 0 if symbol == "SOLUSDT" else k % 3 == 0

        def level(symbol, t):
            k = bisect.bisect_right(noons, t) - 1
            value = 100.0
            for j in range(max(k, 0)):
                value *= 1.01 if day_up(symbol, j) else 0.99
            return value

        def daily_klines(session, symbol, interval, start, end, pace=0.25, timeout=20):
            self.assertEqual(interval, "1h")
            return [(t, level(symbol, t), 0, 0, level(symbol, t + 3600), 1.0)
                    for t in range(start - start % 3600, end, 3600)]

        # created 86,011 s before each window, as the series is
        series = {"rows": [[noons[k] - 86_011, 96_000_000 + k, 1, noons[k + 1] + 80, 0 if day_up("SOLUSDT", k) else 1]
                           for k in range(16)]}
        rest, fetch = {}, mock.Mock(side_effect=daily_klines)
        first = store_series(series, 4, sender="0x" + "d3" * 20)
        store_series(series, 5, sender="0x" + "d4" * 20)
        with mock.patch("updown.reference.fetch_rest_klines", fetch):
            result = learn.learn_one("0x" + "d3" * 20, None, CANDIDATES, rest)
            other = learn.learn_one("0x" + "d4" * 20, None, CANDIDATES, rest)
        self.assertEqual((result["result"], result["asset"], result["horizon"], result["windows"]),
                         ("learned", "SOL", "1d", 16))
        self.assertEqual(other["result"], "learned")
        # one REST read per candidate for both accounts
        self.assertEqual(fetch.call_count, len(CANDIDATES))
        # the window created 10-30: noon EDT 10-31 → noon EST 11-01
        spanning = UpdownWindow.objects.get(condition_id=first[10])
        self.assertEqual((int(spanning.start.timestamp()), int(spanning.end.timestamp()), spanning.ambiguous),
                         (at(2026, 10, 31, 16), at(2026, 11, 1, 17), False))








############################################################
# DownstreamTests
############################################################
#
# The fair value, the blend, the efficiency monitor and the
# health report with 1h / 1d windows in the database.
############################################################

class DownstreamTests(TestCase):

    def setUp(self):
        fairvalue._SIGMA_CACHE.clear()
        blend._FITS_CACHE["fits"] = None


    def window(self, cid, horizon, start, end, **fields):
        values = dict(asset="BTC", horizon=horizon, start=dt(start), end=dt(end), method="outcome_match",
                      confidence=0.998, created_block=1, created_ts=dt(start - 86_011))
        values.update(fields)
        return make_window(cid, creator="0x" + "e7" * 20, **values)


    def resolve(self, cid, resolved, winning=0):
        MarketResolution.objects.create(market=make_market(cid), payout_numerators=[1, 0] if winning == 0 else [0, 1],
                                        winning_index=winning, source="chain", resolved_at=dt(resolved))


    def test_the_fair_value_tag_and_horizons(self):
        # the tag the panel and fits carry in production — the old resolver's September parameters
        # and the V3 feeds' of 2026-12-04: the unpriced 1h / 1d timing must not move it
        self.assertEqual(blend.fv_version(), "cecb50814643")
        self.assertEqual(fairvalue.PRICED_HORIZONS, ["5m", "15m", "4h"])
        self.assertEqual((fairvalue.REFERENCE_OFFSET_S["1h"], fairvalue.REFERENCE_OFFSET_S["1d"]), (-26, -26))


    def test_live_lists_no_hourly_window(self):
        now = int(time.time())
        self.window("0x" + "e1" * 32, "1h", now // 3600 * 3600, now // 3600 * 3600 + 3600)
        self.window("0x" + "e2" * 32, "5m", now // 300 * 300, now // 300 * 300 + 300)
        with connection.cursor() as cur:
            snap = fairvalue.live_snapshot(cur, now=now + 0.5)
        self.assertEqual([w["condition_id"] for w in snap["windows"]], ["0x" + "e2" * 32])


    def test_the_panel_and_the_fits_leave_hourly_windows_out(self):
        start = 1_790_002_800
        t0 = start - 100_000
        hourly, outside = "0x" + "e3" * 32, "0x" + "e4" * 32
        for cid, horizon, begin, length in ((hourly, "1h", start, 3600), (outside, "5m", start + 2 * 86400, 300)):
            self.window(cid, horizon, begin, begin + length, created_block=begin - 86_011 - t0)
            self.resolve(cid, begin + length + 80)
        ScanSegment.objects.create(stream="fills", start_block=0, end_block=None, next_block=150_000)
        insert_trades([{"time": dt(start + 600), "condition_id": hourly, "price": 0.6}])
        now = dt(start + 3 * 86400)
        stats = blend.build_panel(now=now, say=lambda line: None)
        # only the 5m window was a candidate (and its fills are not in)
        self.assertEqual((stats["windows"], stats["skipped_not_ingested"]), (0, 1))
        self.assertFalse(UpdownCheckpoint.objects.exists())
        fits = blend.refit(now=now, say=lambda line: None)
        self.assertEqual({f.horizon for f in fits}, {"5m", "15m", "4h"})


    def test_the_efficiency_day_leaves_hourly_windows_out(self):
        day_start = 1_790_035_200
        start = day_start + 3600
        for cid, horizon, length in (("0x" + "e5" * 32, "5m", 300), ("0x" + "e6" * 32, "1h", 3600)):
            self.window(cid, horizon, start, start + length)
            self.resolve(cid, start + length + 80)
        with connection.cursor() as cur:
            reference.write_rows(cur, [{"symbol": "BTCUSDT", "t": t, "o": 100.0, "h": 100.0, "l": 100.0, "c": 100.0,
                                        "v": 1.0} for t in range(start - 13 * 3600, start + 3700)])
        day = dt(day_start).date()
        rows = efficiency.compute_day(day, [(day_start - 86400, day_start + 2 * 86400)], say=lambda line: None)
        self.assertEqual([(r["asset"], r["horizon"], r["windows"]) for r in rows], [("BTC", "5m", 1)])


    def test_the_health_report_checks_the_resolution_timing(self):
        now = int(time.time())
        hour = now // 3600 * 3600 - 2 * 3600
        # an hourly window resolved 80 s after its end, sampled at −26 s:
        # up there, down at the nominal end
        self.window("0x" + "f1" * 32, "1h", hour - 3600, hour)
        self.resolve("0x" + "f1" * 32, hour + 80)
        with connection.cursor() as cur:
            reference.write_rows(cur, [
                {"symbol": "BTCUSDT", "t": t, "o": 1.0, "h": 1.0, "l": 1.0,
                 "c": 100.0 if t < hour - 3000 else (100.1 if t < hour - 20 else 99.9), "v": 1.0}
                for t in list(range(hour - 3660, hour - 3590)) + list(range(hour - 60, hour + 5))
            ])
        # a daily window resolved an hour before its stored end, and a
        # 5m one 40 min after its end: both have the wrong window
        noon = now // 3600 * 3600 - 3 * 3600
        self.window("0x" + "f2" * 32, "1d", noon - 86400, noon)
        self.resolve("0x" + "f2" * 32, noon - 3600 + 80)
        self.window("0x" + "f3" * 32, "5m", hour - 300, hour)
        self.resolve("0x" + "f3" * 32, hour + 2400)
        # ended 5 min ago: left to settle_flagged first
        recent = now // 300 * 300 - 300
        self.window("0x" + "f4" * 32, "5m", recent - 300, recent, ambiguous=True)
        self.resolve("0x" + "f4" * 32, recent - 200)
        with connection.cursor() as cur:
            report = monitors.health_report(cur, dj_timezone.now())
        self.assertEqual(report["resolution"], {"1d": {"windows": 1, "off": 1}, "1h": {"windows": 1, "off": 0},
                                                "5m": {"windows": 1, "off": 1}})
        self.assertIn("1 of 1 1d windows of the last 24 h resolved before their end or more than 30 min after it",
                      report["problems"])
        doc = report["proxy_agreement"]["1h"]
        self.assertEqual((doc["windows"], doc["agree"], doc["big_windows"]), (1, 1, 1))








############################################################
# HorizonApiTests
############################################################

class HorizonApiTests(ApiTestCase):

    def test_an_hourly_window_has_its_identification_and_outcome_only(self):
        cid = "0x" + "a1" * 32
        start = int(time.time()) // 3600 * 3600 - 7200
        window = make_window(cid, creator="0x" + "a1" * 20, asset="ETH", horizon="1h", start=dt(start),
                             end=dt(start + 3600), method="outcome_match", confidence=0.998, created_block=7,
                             created_ts=dt(start - 86_011))
        MarketResolution.objects.create(market=window.condition, payout_numerators=[0, 1], winning_index=1,
                                        source="chain", resolved_at=dt(start + 3680))
        body = self.get(f"/django/api/updown/windows/{cid}")
        self.assertMatchesSchema(body, "UpdownWindowSeries")
        self.assertMatchesSchema(body["window"], "UpdownWindowInfo")
        self.assertMatchesSchema(body["outcome"], "UpdownOutcome")
        self.assertEqual((body["window"]["horizon"], body["params"], body["series"], body["fills"]), ("1h", None, [], 0))
        self.assertEqual((body["outcome"]["up"], body["outcome"]["proxy_up"], body["outcome"]["agrees"]),
                         (False, None, None))
        # the priced horizons only, where the documents list windows
        self.assertBadRequest("/django/api/updown/efficiency?horizon=1d", "horizon must be one of: 5m, 15m, 4h")
        self.assertBadRequest("/django/api/updown/live?horizon=1h", "horizon must be one of: 5m, 15m, 4h")
