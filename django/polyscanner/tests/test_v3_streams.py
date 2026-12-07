############################################################
#  [*] V3 stream tests — one exchange, two streams, no overlap
#
#  The V3 exchange's fills are read by two streams that must
#  meet at one block and never share one: trades has no key
#  that would refuse a fill read twice. These hold the
#  pieces of that handover:
#
#    - the ledger's answers (segments): where the live tail
#      takes the exchange over, from where its fills are
#      complete, what the fills history waits for, and that
#      the jobs working behind a backfill wait for this one
#    - which exchanges each stream asks the chain for, on
#      either side of the block and across it
#    - plan_v3_history: the ranges it plans off the live
#      cursors, that a second run moves nothing, that a
#      lower start extends the history downward only, and
#      that it refuses a live tail from before V3; and its
#      second reading of the discovery history — every
#      segment back at its start, the blocks read live since
#      planned anew, no fills segment touched, a live tail
#      that reads less refused
#    - the nightly verifier: a window is held to the V3
#      exchange only where its fills have been read
#
#  The fills are the real match of fixtures/v3_events.json.
############################################################


import json
from datetime import timedelta
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.models import F
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from polyscanner.ingest import segments, verify
from polyscanner.ingest.contracts import CTF_EXCHANGES, EXCHANGES, V3_EXCHANGE, V3_FIRST_BLOCK
from polyscanner.ingest.control import beat
from polyscanner.ingest.discovery_v3 import KINDS
from polyscanner.ingest.fills import FillsStream, V3FillsStream, decode_fill
from polyscanner.management.commands.plan_v3_history import FILLS_FROM
from polyscanner.models import ScanSegment, SystemState

EVENTS = {case["kind"]: case for case in
          json.loads((Path(__file__).parent / "fixtures" / "v3_events.json").read_text())}
FILL_LOGS = EVENTS["fills"]["logs"]
FILL_BLOCK = int(FILL_LOGS[0]["blockNumber"], 16)

# The live cursors the plans are read off
LIVE_FILLS, LIVE_DISCOVERY = 98_400_000, 98_400_100








############################################################
# FakeRpc
############################################################
#
# An RPC that records which exchanges it was asked about
# over which blocks, and answers the fixture match when the
# V3 exchange is among them and its block in range.
#
# Used by:
#   - the tests (below)
############################################################

class FakeRpc:

    def __init__(self):
        self.asked = []


    def get_logs(self, addresses, topics, a, b):
        self.asked.append((list(addresses), a, b))
        return FILL_LOGS if V3_EXCHANGE in addresses and a <= FILL_BLOCK <= b else []


    def block_timestamps(self, blocks):
        return {block: int(FILL_LOGS[0]["blockTimestamp"], 16) for block in blocks}








############################################################
# plan / live
############################################################
#
# plan_v3_history's output for the given options, and the
# two live tails at their cursors.
#
# Used by:
#   - the tests (below)
############################################################

def plan(*args):
    out = StringIO()
    call_command("plan_v3_history", *args, stdout=out)
    return out.getvalue()


def live():
    segments.ensure_live("fills", LIVE_FILLS)
    segments.ensure_live("discovery", LIVE_DISCOVERY)








############################################################
# ExchangeTests
############################################################

class ExchangeTests(SimpleTestCase):

    def asked(self, stream, a, b):
        rpc = FakeRpc()
        stream.fetch(rpc, a, b)
        return rpc.asked


    def test_a_stream_nobody_told_reads_no_v3_fill(self):
        self.assertEqual(self.asked(FillsStream(), 500, 599), [(CTF_EXCHANGES, 500, 599)])


    def test_below_the_block_the_ctf_exchanges_and_above_it_all_five(self):
        stream = FillsStream()
        stream.v3_from = 1000
        self.assertEqual(self.asked(stream, 900, 999), [(CTF_EXCHANGES, 900, 999)])
        self.assertEqual(self.asked(stream, 1000, 1099), [(EXCHANGES, 1000, 1099)])
        self.assertEqual(len(EXCHANGES), 5)
        self.assertNotIn(V3_EXCHANGE, CTF_EXCHANGES)


    def test_a_step_across_the_block_reads_v3_for_its_upper_part_only(self):
        stream = FillsStream()
        stream.v3_from = 1040
        self.assertEqual(self.asked(stream, 1000, 1099), [(CTF_EXCHANGES, 1000, 1099), ([V3_EXCHANGE], 1040, 1099)])


    def test_the_history_stream_reads_the_v3_exchange_alone(self):
        stream = V3FillsStream()
        self.assertEqual(stream.name, "fills_v3")
        self.assertEqual(self.asked(stream, FILL_BLOCK, FILL_BLOCK), [([V3_EXCHANGE], FILL_BLOCK, FILL_BLOCK)])
        rows = stream.fetch(FakeRpc(), FILL_BLOCK, FILL_BLOCK)
        self.assertEqual(rows, [decode_fill(log) for log in FILL_LOGS])








############################################################
# LedgerTests
############################################################

class LedgerTests(TestCase):

    def test_without_a_planned_history_nobody_reads_the_exchange(self):
        self.assertIsNone(segments.v3_fills_from())
        self.assertIsNone(segments.v3_fills_complete_from())
        self.assertIsNone(segments.backfill_limit("fills_v3"))


    def test_the_live_tail_takes_over_after_the_last_planned_segment(self):
        segments.plan("fills_v3", 1000, 3999, 1000)
        self.assertEqual(segments.v3_fills_from(), 4000)
        # more history below changes nothing above
        segments.plan("fills_v3", 100, 999, 300)
        self.assertEqual(segments.v3_fills_from(), 4000)


    def test_the_fills_are_complete_above_every_unfinished_segment(self):
        segments.plan("fills_v3", 1000, 3999, 1000)
        self.assertEqual(segments.v3_fills_complete_from(), 4000)
        ScanSegment.objects.filter(stream="fills_v3", start_block__gte=2000).update(status="done", next_block=4000)
        self.assertEqual(segments.v3_fills_complete_from(), 2000)
        ScanSegment.objects.filter(stream="fills_v3").update(status="done")
        self.assertEqual(segments.v3_fills_complete_from(), 1000)


    def test_the_fills_history_waits_for_the_discovery_history(self):
        segments.plan("fills_v3", 5000, 6999, 1000)
        self.assertIsNone(segments.backfill_limit("fills_v3"))
        segments.plan("discovery_v3", 1000, 6999, 2000)
        self.assertEqual(segments.backfill_limit("fills_v3"), 999)
        ScanSegment.objects.filter(stream="discovery_v3", start_block=1000).update(status="done", next_block=3000)
        ScanSegment.objects.filter(stream="discovery_v3", start_block=3000).update(next_block=3500)
        self.assertEqual(segments.backfill_limit("fills_v3"), 3499)
        self.assertEqual(segments.claim("fills_v3", "w", max_block=segments.backfill_limit("fills_v3")), None)
        ScanSegment.objects.filter(stream="discovery_v3").update(status="done")
        self.assertIsNone(segments.backfill_limit("fills_v3"))
        self.assertEqual(segments.claim("fills_v3", "w", max_block=None).start_block, 5000)


    def test_the_discovery_streams_wait_for_nothing(self):
        self.assertIsNone(segments.backfill_limit("discovery"))
        self.assertIsNone(segments.backfill_limit("discovery_v3"))


    def test_a_claim_can_start_from_the_newest_segment(self):
        segments.plan("discovery_v3", 1000, 3999, 1000)
        self.assertEqual(segments.claim("discovery_v3", "a", newest_first=True).start_block, 3000)
        self.assertEqual(segments.claim("discovery_v3", "b", newest_first=True).start_block, 2000)
        self.assertEqual(segments.claim("discovery_v3", "c").start_block, 1000)
        self.assertIsNone(segments.claim("discovery_v3", "d", newest_first=True))


    def test_jobs_behind_a_backfill_wait_for_the_v3_history_too(self):
        self.assertIsNone(segments.fills_backfill_frontier())
        segments.plan("fills_v3", 5000, 6999, 1000)
        ScanSegment.objects.filter(stream="fills_v3", start_block=5000).update(next_block=5400)
        self.assertEqual(segments.fills_backfill_frontier(), 5400)
        ScanSegment.objects.filter(stream="fills_v3").update(status="done")
        self.assertIsNone(segments.fills_backfill_frontier())








############################################################
# PlanTests
############################################################

class PlanTests(TestCase):

    def ranges(self, stream):
        rows = ScanSegment.objects.filter(stream=stream, end_block__isnull=False).order_by("start_block")
        blocks = [(row.start_block, row.end_block) for row in rows]
        for (_start, end), (start, _end) in zip(blocks, blocks[1:]):
            self.assertEqual(start, end + 1)
        return (blocks[0][0], blocks[-1][1], len(blocks)) if blocks else None


    def test_the_history_ends_one_block_below_each_live_cursor(self):
        live()
        out = plan()
        self.assertEqual(self.ranges("fills_v3"), (FILLS_FROM, LIVE_FILLS - 1, 9))
        self.assertEqual(self.ranges("discovery_v3"), (V3_FIRST_BLOCK, LIVE_DISCOVERY - 1, 219))
        self.assertEqual(segments.v3_fills_from(), LIVE_FILLS)
        self.assertIn(f"the live tail reads the V3 exchange from block {LIVE_FILLS:,} on", out)
        self.assertEqual(set(ScanSegment.objects.filter(end_block__isnull=False).values_list("status", flat=True)),
                         {"pending"})


    def test_a_second_run_moves_nothing(self):
        live()
        plan()
        before = list(ScanSegment.objects.order_by("id").values_list("stream", "start_block", "end_block"))
        ScanSegment.objects.filter(stream="fills", end_block__isnull=True).update(next_block=LIVE_FILLS + 5000)
        self.assertIn("nothing to plan", plan())
        self.assertEqual(list(ScanSegment.objects.order_by("id").values_list("stream", "start_block", "end_block")),
                         before)
        self.assertEqual(segments.v3_fills_from(), LIVE_FILLS)


    def test_a_lower_start_extends_the_history_downward_only(self):
        live()
        plan()
        out = plan("--fills-from", str(FILLS_FROM - 120_000))
        self.assertEqual(self.ranges("fills_v3"), (FILLS_FROM - 120_000, LIVE_FILLS - 1, 12))
        self.assertEqual(segments.v3_fills_from(), LIVE_FILLS)
        self.assertIn(f"fills_v3: blocks {FILLS_FROM - 120_000:,} to {FILLS_FROM - 1:,}", out)
        self.assertNotIn("discovery_v3: blocks", out)


    def test_a_dry_run_plans_nothing(self):
        live()
        self.assertIn("dry run", plan("--dry-run"))
        self.assertFalse(ScanSegment.objects.filter(end_block__isnull=False).exists())


    def test_no_live_tail_no_handover(self):
        with self.assertRaisesRegex(CommandError, "no live tail"):
            plan()


    def test_a_running_tail_from_before_v3_is_refused(self):
        live()
        beat("live", safe_head=LIVE_FILLS, finalized=True)
        with self.assertRaisesRegex(CommandError, "from before V3"):
            plan()
        self.assertFalse(ScanSegment.objects.filter(end_block__isnull=False).exists())

        # the same tail on the new code says what it knows of V3
        beat("live", safe_head=LIVE_FILLS, finalized=True, v3_fills_from=None)
        plan()
        self.assertEqual(segments.v3_fills_from(), LIVE_FILLS)


    def test_a_tail_that_is_not_running_is_no_obstacle(self):
        live()
        beat("live", safe_head=LIVE_FILLS, finalized=True)
        stale = json.loads(SystemState.objects.get(name="heartbeat.live").value)
        stale["at"] = (timezone.now() - timedelta(minutes=5)).isoformat()
        SystemState.objects.filter(name="heartbeat.live").update(value=json.dumps(stale))
        plan()
        self.assertEqual(segments.v3_fills_from(), LIVE_FILLS)


    def test_a_second_reading_starts_every_discovery_segment_again(self):
        live()
        plan()
        ScanSegment.objects.filter(end_block__isnull=False).update(status="done", next_block=LIVE_FILLS,
                                                                   rows_written=7, error_count=2, worker="w1")
        # the live tail has read on since the plan
        ScanSegment.objects.filter(stream="discovery", end_block__isnull=True).update(
            next_block=LIVE_DISCOVERY + 70_000)
        fills_before = list(ScanSegment.objects.filter(stream="fills_v3").order_by("id").values())
        beat("live", safe_head=LIVE_FILLS, finalized=True, v3_fills_from=LIVE_FILLS, v3_kinds=KINDS)

        out = plan("--reread")
        self.assertEqual(self.ranges("discovery_v3"), (V3_FIRST_BLOCK, LIVE_DISCOVERY + 69_999, 221))
        history = ScanSegment.objects.filter(stream="discovery_v3")
        self.assertEqual(set(history.values_list("status", "worker", "error_count")), {("pending", "", 0)})
        self.assertFalse(history.exclude(next_block=F("start_block")).exists())
        self.assertIn("discovery_v3: 219 segments back to their start", out)
        self.assertIn(f"discovery_v3: blocks {LIVE_DISCOVERY:,} to {LIVE_DISCOVERY + 69_999:,} (70,000)", out)
        self.assertIn("discovery_v3: 221 segments to read", out)
        # the handover stays where it is: no fills segment is touched
        self.assertEqual(list(ScanSegment.objects.filter(stream="fills_v3").order_by("id").values()), fills_before)
        self.assertEqual(segments.v3_fills_from(), LIVE_FILLS)

        # and once more, with nothing read in between: the same segments, nothing new
        self.assertNotIn("discovery_v3: blocks", plan("--reread"))
        self.assertEqual(self.ranges("discovery_v3"), (V3_FIRST_BLOCK, LIVE_DISCOVERY + 69_999, 221))


    def test_a_second_reading_is_refused_to_a_tail_that_reads_less(self):
        live()
        plan()
        ScanSegment.objects.filter(end_block__isnull=False).update(status="done")
        for told in ({}, {"v3_kinds": [1]}):
            beat("live", safe_head=LIVE_FILLS, finalized=True, v3_fills_from=LIVE_FILLS, **told)
            with self.assertRaisesRegex(CommandError, "does not read what this code reads"):
                plan("--reread")
        self.assertFalse(ScanSegment.objects.filter(stream="discovery_v3").exclude(status="done").exists())

        # the tail that reads the same may have it — and a dry run still moves nothing
        beat("live", safe_head=LIVE_FILLS, finalized=True, v3_fills_from=LIVE_FILLS, v3_kinds=KINDS)
        self.assertIn("dry run", plan("--reread", "--dry-run"))
        self.assertFalse(ScanSegment.objects.filter(stream="discovery_v3").exclude(status="done").exists())








############################################################
# VerifyTests
############################################################
#
# The verifier's window over the block of the fixture match,
# its two fills in trades.
############################################################

class VerifyTests(TestCase):

    def setUp(self):
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")
            FillsStream().write(cur, [decode_fill(log) for log in FILL_LOGS])
        self.window = (FILL_BLOCK - 50, FILL_BLOCK + 49)


    def keys(self, v3):
        rpc = FakeRpc()
        with connection.cursor() as cur:
            chain, table = verify._window_keys(rpc, cur, *self.window, v3)
        return chain, table, rpc.asked


    def test_where_v3_is_read_its_fills_are_held_to_the_chain(self):
        chain, table, asked = self.keys(True)
        self.assertEqual(asked, [(EXCHANGES, *self.window)])
        self.assertEqual(len(chain), 2)
        self.assertEqual(chain, set(table))
        self.assertEqual(set(table.values()), {1})


    def test_where_it_is_not_they_are_left_out_of_both_sides(self):
        chain, table, asked = self.keys(False)
        self.assertEqual(asked, [(CTF_EXCHANGES, *self.window)])
        self.assertEqual((chain, table), (set(), {}))


    def test_a_run_decides_per_window_from_the_ledger(self):
        segments.ensure_live("fills", FILL_BLOCK - 1000)
        ScanSegment.objects.filter(stream="fills").update(next_block=FILL_BLOCK + 1000)

        # no history planned: the exchange is nobody's, its two rows are not "extra"
        check = verify.run_check(FakeRpc(), windows=4, span=100)
        self.assertEqual({sample["v3"] for sample in check.details["samples"]}, {False})
        self.assertEqual((check.missing, check.extra), (0, 0))

        # the history planned up to the live tail and read: every window above its start holds them
        segments.plan("fills_v3", FILL_BLOCK - 1000, FILL_BLOCK + 2000, 5000)
        ScanSegment.objects.filter(stream="fills_v3").update(status="done", next_block=FILL_BLOCK + 2001)
        check = verify.run_check(FakeRpc(), windows=4, span=100)
        self.assertEqual({sample["v3"] for sample in check.details["samples"]}, {True})
        self.assertEqual((check.missing, check.extra), (0, 0))
