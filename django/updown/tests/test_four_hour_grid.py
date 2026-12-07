############################################################
#  [*] 4h grid tests — the grid that follows New York's clock
#
#  The 4h series begins a window on every fourth hour of the
#  New York day, so its grid moves by an hour in UTC when New
#  York changes its clock. The REAL creations and resolutions
#  of the BTC 4h series around the switch of 2026-11-01
#  (production, read 2026-12-03) carry the rule:
#
#    - under EDT the grid is 00/04/…/20 UTC, under EST
#      01/05/…/21 UTC; on the day of the switch the window
#      from midnight EDT lasts its 4 h and the next begins an
#      hour after it ended, at 4 o'clock EST
#    - every creation rounds onto the window its resolution
#      names, and the series across the switch is no gap
#      (only the creation four minutes late is flagged)
#    - a resolution names its window whether or not the
#      window ended on a grid point
#    - identify_updown's settling: a window stored an hour
#      early by the old epoch grid and flagged ever since is
#      put right from its resolution, and the creator's
#      unresolved rows are re-derived onto the grid
#
#  And the efficiency job's way of computing past days again
#  (what the corrected windows need): every day from a given
#  one on, beyond the look-back and the daily limit, a day
#  that is not ready keeping its rows.
############################################################


from datetime import date, datetime, timedelta, timezone
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from polyscanner.models import MarketResolution
from updown import blend, efficiency, identify, windows
from updown.models import UpdownEfficiency, UpdownWindow
from updown.tests.support import make_window








############################################################
# at / dt
############################################################
#
# A UTC wall-clock time as unix seconds, and unix seconds as
# an aware datetime.
#
# Used by:
#   - SERIES and the test classes (below)
############################################################

def at(*fields):
    return int(datetime(*fields, tzinfo=timezone.utc).timestamp())


def dt(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc)


# The BTC 4h markets around the switch: (created, resolved, the window's start) — the start is the hour the
# resolution came 79–81 s after, less 4 h
SERIES = [
    (at(2026, 10, 30, 20, 6, 30), at(2026, 11, 1, 0, 1, 21), at(2026, 10, 31, 20)),
    (at(2026, 10, 31, 0, 6, 30), at(2026, 11, 1, 4, 1, 19), at(2026, 11, 1, 0)),
    (at(2026, 10, 31, 4, 6, 31), at(2026, 11, 1, 8, 1, 21), at(2026, 11, 1, 4)),
    (at(2026, 10, 31, 9, 6, 28), at(2026, 11, 1, 13, 1, 21), at(2026, 11, 1, 9)),
    (at(2026, 10, 31, 13, 6, 30), at(2026, 11, 1, 17, 1, 21), at(2026, 11, 1, 13)),
    (at(2026, 10, 31, 17, 10, 33), at(2026, 11, 1, 21, 1, 21), at(2026, 11, 1, 17)),
    (at(2026, 10, 31, 21, 6, 28), at(2026, 11, 2, 1, 1, 19), at(2026, 11, 1, 21)),
    (at(2026, 11, 1, 1, 6, 30), at(2026, 11, 2, 5, 1, 19), at(2026, 11, 2, 1)),
]








############################################################
# GridTests
############################################################

class GridTests(SimpleTestCase):

    def test_the_grid_is_every_fourth_hour_of_the_new_york_day(self):
        # EDT: midnight in New York is 04:00 UTC
        self.assertEqual(identify.grid_floor(at(2026, 10, 31, 11, 59, 59), "4h"), at(2026, 10, 31, 8))
        self.assertEqual(identify.grid_floor(at(2026, 10, 31, 12), "4h"), at(2026, 10, 31, 12))
        # EST: 05:00 UTC
        self.assertEqual(identify.grid_floor(at(2026, 12, 3, 12, 59, 59), "4h"), at(2026, 12, 3, 9))
        self.assertEqual(identify.grid_floor(at(2026, 12, 3, 13), "4h"), at(2026, 12, 3, 13))
        # the day New York leaves DST: midnight EDT, then 4 o'clock EST five hours on — through the hour that
        # comes twice
        for t in (at(2026, 11, 1, 4), at(2026, 11, 1, 5, 30), at(2026, 11, 1, 6, 30), at(2026, 11, 1, 8, 59, 59)):
            self.assertEqual(identify.grid_floor(t, "4h"), at(2026, 11, 1, 4), t)
        self.assertEqual(identify.grid_floor(at(2026, 11, 1, 9), "4h"), at(2026, 11, 1, 9))
        # the day it enters DST: midnight EST, then 4 o'clock EDT three hours on
        self.assertEqual(identify.grid_floor(at(2027, 3, 14, 7, 59, 59), "4h"), at(2027, 3, 14, 5))
        self.assertEqual(identify.grid_floor(at(2027, 3, 14, 8), "4h"), at(2027, 3, 14, 8))


    def test_the_next_start_and_the_end_of_a_window(self):
        for start, following in ((at(2026, 10, 31, 20), at(2026, 11, 1, 0)), (at(2026, 11, 1, 4), at(2026, 11, 1, 9)),
                                 (at(2026, 12, 3, 13), at(2026, 12, 3, 17)), (at(2027, 3, 14, 5), at(2027, 3, 14, 8))):
            self.assertEqual(identify.next_start(start, "4h"), following, start)
            # a window lasts 4 h whatever the clock does
            self.assertEqual(identify.window_end(start, "4h"), start + 4 * 3600)
        # the other grids: the next start is the end
        self.assertEqual(identify.next_start(at(2026, 11, 1, 5), "1h"), at(2026, 11, 1, 6))
        self.assertEqual(identify.next_start(at(2026, 10, 31, 16), "1d"), at(2026, 11, 1, 17))


    def test_every_creation_rounds_onto_the_window_its_resolution_names(self):
        for created, _resolved, start in SERIES:
            self.assertEqual(identify.window_start(created, "4h"), start, created)
        # and in December, an hour later in UTC than in summer
        self.assertEqual(identify.window_start(at(2026, 12, 2, 1, 6, 30), "4h"), at(2026, 12, 3, 1))
        self.assertEqual(identify.window_start(at(2026, 7, 2, 0, 6, 30), "4h"), at(2026, 7, 3, 0))


    def test_the_series_across_the_switch_is_no_gap(self):
        rows = [{"condition_id": f"c{i}", "ts": created, "fixed": None} for i, (created, _r, _s) in enumerate(SERIES)]
        out = identify.assign(rows, "4h")
        self.assertEqual([out[f"c{i}"][0] for i in range(len(SERIES))], [start for _c, _r, start in SERIES])
        # the creation at 17:10:33 came four minutes off its schedule; nothing else is flagged
        self.assertEqual([out[f"c{i}"][1] for i in range(len(SERIES))], [False] * 5 + [True] + [False] * 2)


    def test_a_resolution_names_its_window(self):
        for _created, resolved, start in SERIES:
            self.assertEqual(identify.window_ending(resolved - windows.SETTLE_DELAY_S, "4h"),
                             (start, start + 4 * 3600), resolved)
        # the epoch grids and the daily one as before
        self.assertEqual(identify.window_ending(at(2026, 11, 1, 8, 1, 14), "5m"),
                         (at(2026, 11, 1, 7, 55), at(2026, 11, 1, 8)))
        self.assertEqual(identify.window_ending(at(2026, 11, 2, 17, 1, 15), "1d"),
                         (at(2026, 11, 1, 17), at(2026, 11, 2, 17)))


    def test_slot_elimination_knows_when_the_series_is_due(self):
        registry = {"0x" + "a1" * 20: ("BTC", "5m")}
        active = [("BTC", "5m"), ("BTC", "4h")]
        newcomer = "0x" + "b1" * 20
        # a batch a day before 01:00 UTC in December: the 4h series is due, and the unknown account is it
        for hour, expected in ((1, ("BTC", "4h")), (0, None)):
            created = at(2026, 12, 2, hour, 6, 30)
            batch = [("0x" + "a1" * 20, created), (newcomer, created + 2)]
            self.assertEqual(identify.eliminate(newcomer, created + 2, batch, registry, active), expected, hour)








############################################################
# SettleTests
############################################################

class SettleTests(TestCase):

    def test_windows_stored_an_hour_early_are_put_right(self):
        creator = "0x" + "c4" * 20
        # as the epoch grid had stored them: an hour early, flagged off schedule
        stored = []
        for i, (created, _resolved, start) in enumerate(SERIES[6:]):
            stored.append(make_window(
                "0x" + f"{0xc400 + i:064x}", creator=creator, asset="BTC", horizon="4h", method="registry",
                start=dt(start - 3600), end=dt(start + 3 * 3600), ambiguous=True, confidence=0.4,
                created_block=96_000_000 + i, created_ts=dt(created)))
        # a third, a slot on, not resolved yet
        later = make_window(
            "0x" + f"{0xc4ff:064x}", creator=creator, asset="BTC", horizon="4h", method="registry",
            start=dt(at(2026, 11, 2, 4)), end=dt(at(2026, 11, 2, 8)), ambiguous=True, confidence=0.4,
            created_block=96_000_009, created_ts=dt(at(2026, 11, 1, 5, 6, 30)))
        for window, (_created, resolved, _start) in zip(stored, SERIES[6:]):
            MarketResolution.objects.create(market=window.condition, payout_numerators=[1, 0], winning_index=0,
                                            source="chain", resolved_at=dt(resolved))
        self.assertEqual(windows.settle_flagged(say=lambda line: None), 2)
        for window, (_created, _resolved, start) in zip(stored, SERIES[6:]):
            window.refresh_from_db()
            self.assertEqual((int(window.start.timestamp()), int(window.end.timestamp()), window.ambiguous,
                              window.settled), (start, start + 4 * 3600, False, True))
        # the unresolved row follows: on the grid, on schedule, no longer flagged
        later.refresh_from_db()
        self.assertEqual((int(later.start.timestamp()), int(later.end.timestamp()), later.ambiguous, later.settled),
                         (at(2026, 11, 2, 5), at(2026, 11, 2, 9), False, False))
        self.assertEqual(windows.settle_flagged(say=lambda line: None), 0)








############################################################
# AgainTests
############################################################

class AgainTests(TestCase):

    NOW = dt(at(2026, 12, 3, 12))


    def cell(self, day, taker):
        return {"day": day, "asset": "BTC", "horizon": "4h", "windows": 6, "events": 0, "pickoff_usd": 0.0,
                "taker_usd": taker}


    def setUp(self):
        for day in (date(2026, 12, 2), date(2026, 12, 1), date(2026, 11, 30)):
            UpdownEfficiency.objects.create(**self.cell(day, 0.0), fv_version=blend.fv_version())


    def taker(self, day):
        return list(UpdownEfficiency.objects.filter(day=day).values_list("taker_usd", flat=True))


    def test_every_day_since_is_computed_again(self):
        def compute(day, ingested, say=None, v3_from=None):
            return None if day == date(2026, 12, 1) else [self.cell(day, 5.0)]

        with mock.patch.object(efficiency, "compute_day", side_effect=compute) as computed:
            result = efficiency.run(now=self.NOW, say=lambda line: None, since=date(2026, 11, 1))
        # 11-01 … 12-02: past the three-a-run limit and the 30-day look-back
        self.assertEqual(computed.call_count, 32)
        self.assertEqual(sorted(result), [(date(2026, 11, 1) + timedelta(days=k)).isoformat() for k in range(32)])
        self.assertEqual((result["2026-11-01"], result["2026-12-02"], result["2026-12-01"]), (1, 1, "not ready"))
        # a day with rows got new ones; the one that was not ready kept its own
        self.assertEqual((self.taker(date(2026, 12, 2)), self.taker(date(2026, 12, 1))), ([5.0], [0.0]))
        self.assertEqual(self.taker(date(2026, 11, 1)), [5.0])


    def test_a_regular_run_computes_what_is_missing_only(self):
        def compute(day, ingested, say=None, v3_from=None):
            return [self.cell(day, 5.0)]

        with mock.patch.object(efficiency, "compute_day", side_effect=compute) as computed:
            result = efficiency.run(now=self.NOW, say=lambda line: None)
        # the three newest days without rows, none beyond the look-back
        self.assertEqual(sorted(result), ["2026-11-27", "2026-11-28", "2026-11-29"])
        self.assertEqual(computed.call_count, 3)
        self.assertEqual(self.taker(date(2026, 12, 2)), [0.0])
        # with a date: those days again, and still only three of the others
        with mock.patch.object(efficiency, "compute_day", side_effect=compute) as computed:
            result = efficiency.run(now=self.NOW, say=lambda line: None, since=date(2026, 12, 1))
        self.assertEqual(sorted(result), ["2026-11-24", "2026-11-25", "2026-11-26", "2026-12-01", "2026-12-02"])
        self.assertEqual(self.taker(date(2026, 12, 2)), [5.0])


    def test_the_command_wants_a_day(self):
        with self.assertRaisesMessage(CommandError, "--since wants a day as YYYY-MM-DD"):
            call_command("refresh_updown_efficiency", since="yesterday")
