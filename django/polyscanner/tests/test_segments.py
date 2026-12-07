############################################################
#  [*] Segment engine tests — the exactly-once guarantees
#
#  Database tests (TransactionTestCase on the throwaway
#  TimescaleDB of runTests.sh — the migrations build the real
#  trades hypertable):
#
#    - planning is idempotent and gap-free
#    - a step advances the cursor and finishes the segment
#    - the CAS stops a stale worker from writing twice
#    - abandoned segments are re-claimable after the lease
#    - the discovery frontier gates backfill fills
#    - fills rows and the analytics deltas commit — or roll
#      back — together, and every fill is counted once
############################################################


from datetime import timedelta

from django.db import connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from analytics.models import AnalyticsState, WalletMarket
from polyscanner.ingest import segments
from polyscanner.ingest.contracts import CATALOG_SNAPSHOT_BLOCK, CUTOVER_BLOCK
from polyscanner.ingest.fills import COLUMNS, FillsStream, decode_fill
from polyscanner.models import Event, Market, MarketToken, ScanSegment, Wallet

from .test_decode import FIXTURES








############################################################
# RecordingStream
############################################################
#
# A stream double: fetch records and returns the window it
# was asked for, write records it and reports one row per
# block.
############################################################

class RecordingStream:
    name = "fills"


    def __init__(self):
        self.fetched = []
        self.written = []


    def fetch(self, rpc, a, b):
        self.fetched.append((a, b))
        return (a, b)


    def write(self, cur, payload):
        self.written.append(payload)
        return payload[1] - payload[0] + 1








############################################################
# SegmentTests
############################################################

class SegmentTests(TransactionTestCase):

    def test_plan_is_idempotent_and_contiguous(self):
        n1 = segments.plan("fills", 1000, 1999, 300)
        n2 = segments.plan("fills", 1000, 1999, 300)
        self.assertEqual((n1, n2), (4, 4))
        spans = list(ScanSegment.objects.order_by("start_block").values_list("start_block", "end_block"))
        self.assertEqual(spans, [(1000, 1299), (1300, 1599), (1600, 1899), (1900, 1999)])


    def test_step_advances_and_finishes(self):
        segments.plan("fills", 1000, 1149, 150)
        seg = ScanSegment.objects.get()
        stream = RecordingStream()
        self.assertEqual(segments.run_step(seg, stream, None, 100, 10**9), (1099, 100))
        self.assertEqual(segments.run_step(seg, stream, None, 100, 10**9), (1149, 50))
        seg.refresh_from_db()
        self.assertEqual((seg.next_block, seg.status, seg.rows_written), (1150, "done", 150))
        self.assertIsNone(segments.run_step(seg, stream, None, 100, 10**9))


    def test_stale_worker_cannot_write_twice(self):
        segments.plan("fills", 1000, 1999, 1000)
        fresh = ScanSegment.objects.get()
        stale = ScanSegment.objects.get()
        stream = RecordingStream()
        segments.run_step(fresh, stream, None, 100, 10**9)
        with self.assertRaises(segments.SegmentMoved):
            segments.run_step(stale, stream, None, 100, 10**9)
        # The stale worker fetched the same window, but the CAS
        # refused it before write() was ever called
        self.assertEqual(stream.fetched, [(1000, 1099), (1000, 1099)])
        self.assertEqual(stream.written, [(1000, 1099)])
        stale.refresh_from_db()
        self.assertEqual((stale.next_block, stale.rows_written), (1100, 100))


    def test_limit_block_holds_a_step_back(self):
        segments.plan("fills", 1000, 1999, 1000)
        seg = ScanSegment.objects.get()
        self.assertEqual(segments.run_step(seg, RecordingStream(), None, 100, 1049), (1049, 50))
        self.assertIsNone(segments.run_step(seg, RecordingStream(), None, 100, 1049))


    def test_abandoned_segment_is_reclaimed_after_the_lease(self):
        segments.plan("fills", 1000, 1999, 1000)
        first = segments.claim("fills", "worker-a")
        self.assertIsNotNone(first)
        self.assertIsNone(segments.claim("fills", "worker-b"))
        ScanSegment.objects.filter(pk=first.pk).update(updated_at=timezone.now() - segments.LEASE - timedelta(minutes=1))
        second = segments.claim("fills", "worker-b")
        self.assertEqual((second.pk, second.worker), (first.pk, "worker-b"))


    def test_discovery_frontier_gates_the_fills_backfill(self):
        self.assertEqual(segments.discovery_frontier(), CATALOG_SNAPSHOT_BLOCK + 1)
        segments.plan("discovery", CUTOVER_BLOCK, CATALOG_SNAPSHOT_BLOCK + 50_000, 100_000)
        ScanSegment.objects.filter(stream="discovery").update(next_block=CATALOG_SNAPSHOT_BLOCK + 20_000)
        self.assertEqual(segments.discovery_frontier(), CATALOG_SNAPSHOT_BLOCK + 20_000)
        self.assertEqual(segments.fills_backfill_limit(), CATALOG_SNAPSHOT_BLOCK + 19_999)


    @override_settings(DISCOVERY_ENABLED=True)
    def test_live_fills_wait_for_live_discovery(self):
        segments.ensure_live("discovery", 5000)
        self.assertEqual(segments.fills_live_limit(9000), 4999)
        ScanSegment.objects.filter(stream="discovery").update(next_block=9500)
        self.assertEqual(segments.fills_live_limit(9000), 9000)


    @override_settings(DISCOVERY_ENABLED=False)
    def test_live_fills_run_free_without_discovery(self):
        segments.ensure_live("discovery", 5000)
        self.assertEqual(segments.fills_live_limit(9000), 9000)








############################################################
# FillsWriteTests
############################################################
#
# The real FillsStream.write on the fixture fills: rows land
# in the hypertable attributed, and the analytics hook
# counts each exactly once, its signers registered in the
# wallet table — or nothing at all when the transaction
# rolls back.
############################################################

class FillsWriteTests(TransactionTestCase):

    def setUp(self):
        self.rows = [decode_fill(f["log"]) for f in FIXTURES]
        event = Event.objects.create(polymarket_id="e1", slug="e1", title="Test event")
        for i, token in enumerate({r[COLUMNS.index("token_id")] for r in self.rows}):
            market = Market.objects.create(event=event, condition_id=f"0x{i:064x}", question=f"Q{i}")
            MarketToken.objects.create(token_id=token, market=market, outcome="Yes", outcome_index=0)
        AnalyticsState.objects.update_or_create(name="aggregates_ready", defaults={"enabled": True})


    def _count(self):
        with connection.cursor() as cur:
            cur.execute("SELECT count(*), count(condition_id) FROM trades WHERE source = 1")
            return cur.fetchone()


    def test_rows_and_deltas_commit_together(self):
        from django.db import transaction
        with transaction.atomic(), connection.cursor() as cur:
            FillsStream().write(cur, [list(r) for r in self.rows])
        total, attributed = self._count()
        self.assertEqual((total, attributed), (len(self.rows), len(self.rows)))
        self.assertEqual(sum(WalletMarket.objects.values_list("n_trades", flat=True)), len(self.rows))
        # one wallet row per address seen: every signer, and every
        # event's taker (the exchange contract among them)
        seen = {r[COLUMNS.index(c)] for r in self.rows for c in ("address", "counterparty")}
        self.assertEqual(set(Wallet.objects.values_list("address", flat=True)), seen)


    def test_rollback_leaves_neither_rows_nor_deltas(self):
        from django.db import transaction

        class Boom(Exception):
            pass

        with self.assertRaises(Boom):
            with transaction.atomic(), connection.cursor() as cur:
                FillsStream().write(cur, [list(r) for r in self.rows])
                raise Boom
        self.assertEqual(self._count(), (0, 0))
        self.assertEqual((WalletMarket.objects.count(), Wallet.objects.count()), (0, 0))
