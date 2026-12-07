############################################################
#  [*] Compression tests — compress_backfilled behind the
#      backfill frontier, and the writers around it
#
#  Database tests on the real trades hypertable of the
#  throwaway TimescaleDB (runTests.sh):
#
#    - only chunks ending a day before the lowest unfinished
#      fills backfill block are compressed (--dry-run none)
#    - a chunk written after its compression is recompressed
#    - a partial chunk in 0004's layout is rebuilt in the
#      current one; a fully compressed one waits for the end
#      of the backfill (or --relayout), then is rebuilt too
#    - --budget stops starting new chunks
#    - with the backfill finished the paused policy resumes
#    - attribute_pending patches recent fills and never waits
#      on a chunk outside its window (a compressing one)
############################################################


import io
from datetime import timedelta
from unittest import mock

from django.core.management import call_command
from django.db import connection, connections
from django.test import TransactionTestCase
from django.utils import timezone

from polyscanner.ingest.fills import COLUMNS, attribute_pending, copy_rows, decode_fill
from polyscanner.models import Event, Market, MarketToken, ScanSegment

from .test_decode import FIXTURES

COMMAND = "polyscanner.management.commands.compress_backfilled.PolygonRpc"








############################################################
# FakeRpc
############################################################
#
# block_timestamps answers every block with one timestamp:
# where the test puts the backfill frontier.
############################################################

class FakeRpc:
    frontier = None


    def block_timestamps(self, blocks):
        return {b: int(self.frontier.timestamp()) for b in blocks}








############################################################
# CompressBackfilledTests
############################################################

class CompressBackfilledTests(TransactionTestCase):

    def setUp(self):
        self.now = timezone.now()
        self._drop_all_chunks()


    def tearDown(self):
        self._drop_all_chunks()


    def _drop_all_chunks(self):
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")


    def _write(self, *times):
        rows = []
        for i, at in enumerate(times):
            row = list(decode_fill(FIXTURES[i % len(FIXTURES)]["log"]))
            row[0], row[3] = at, 10_000 + len(rows)
            rows.append(row)
        with connection.cursor() as cur:
            copy_rows(cur, rows)


    def _chunks(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT ch.range_start, c.status
                FROM timescaledb_information.chunks ch
                JOIN _timescaledb_catalog.chunk c ON c.relid = format('%I.%I', ch.chunk_schema, ch.chunk_name)::regclass
                WHERE ch.hypertable_name = 'trades' ORDER BY ch.range_start
            """)
            return cur.fetchall()


    def _run(self, frontier, *args):
        ScanSegment.objects.create(stream="fills", start_block=1000, end_block=1999, next_block=1500)
        FakeRpc.frontier = frontier
        out = io.StringIO()
        with mock.patch(COMMAND, FakeRpc):
            call_command("compress_backfilled", *args, stdout=out)
        return out.getvalue()


    def _count(self):
        with connection.cursor() as cur:
            cur.execute("SELECT count(*) FROM trades")
            return cur.fetchone()[0]


    def _layout(self, segmentby, orderby, index):
        with connection.cursor() as cur:
            cur.execute(f"""
                ALTER TABLE trades SET (timescaledb.compress_segmentby = '{segmentby}',
                                        timescaledb.compress_orderby = '{orderby}',
                                        timescaledb.compress_index = '{index}')
            """)


    def _chunk_layouts(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT s.segmentby, s.orderby FROM _timescaledb_catalog.compression_settings s
                WHERE s.relid IN (SELECT c FROM show_chunks('trades') c) ORDER BY s.relid::regclass::text
            """)
            return cur.fetchall()


    def _compress_in_0004_layout(self, *times):
        # A chunk as the tape import left it: compressed in a
        # layout segmented by the wallet (0004's, by the address
        # column of the time), the hypertable since moved on
        self._layout("wallet_id", "time", "")
        self.addCleanup(self._layout, "", "condition_id, time", "bloom(wallet_id), bloom(token_id)")
        self._write(*times)
        with connection.cursor() as cur:
            cur.execute("SELECT compress_chunk(c) FROM show_chunks('trades') c")
        self._layout("", "condition_id, time", "bloom(wallet_id), bloom(token_id)")


    def test_only_chunks_behind_the_frontier(self):
        self._write(self.now - timedelta(days=60), self.now - timedelta(days=20))

        self._run(self.now - timedelta(days=30), "--dry-run")
        self.assertEqual([status for _, status in self._chunks()], [0, 0])

        ScanSegment.objects.all().delete()
        self._run(self.now - timedelta(days=30))
        # The 60-day-old chunk ends before frontier − 1 day; the
        # 20-day-old one does not
        self.assertEqual([status & 1 for _, status in self._chunks()], [1, 0])
        self.assertEqual(self._count(), 2)


    def test_recompresses_a_chunk_written_after_compression(self):
        old = self.now - timedelta(days=60)
        self._write(old)
        self._run(self.now - timedelta(days=30))
        self._write(old + timedelta(minutes=1))
        self.assertTrue(self._chunks()[0][1] & 8)

        ScanSegment.objects.all().delete()
        self._run(self.now - timedelta(days=30))
        status = self._chunks()[0][1]
        self.assertEqual((status & 1, status & 8), (1, 0))
        self.assertEqual(self._count(), 2)


    def test_old_layout_waits_for_the_backfill_unless_partial(self):
        old = self.now - timedelta(days=60)
        self._compress_in_0004_layout(old, self.now - timedelta(days=90))
        self._run(self.now - timedelta(days=30))
        self.assertEqual(self._chunk_layouts(), [(["wallet_id"], ["time"])] * 2)

        # Rows arriving later make the 60-day chunk partial: it is
        # rebuilt in the current layout straight away
        self._write(old + timedelta(minutes=1))
        ScanSegment.objects.all().delete()
        self._run(self.now - timedelta(days=30))
        self.assertEqual(sorted(self._chunk_layouts()), [([], ["condition_id", "time"]), (["wallet_id"], ["time"])])

        ScanSegment.objects.all().delete()
        self._run(self.now - timedelta(days=30), "--relayout")
        self.assertEqual(self._chunk_layouts(), [([], ["condition_id", "time"])] * 2)
        self.assertEqual([status for _, status in self._chunks()], [1, 1])
        self.assertEqual(self._count(), 3)


    def test_budget_stops_new_chunks(self):
        self._write(self.now - timedelta(days=60), self.now - timedelta(days=90))
        out = self._run(self.now - timedelta(days=30), "--budget", "0")
        self.assertIn("budget of 0 min used", out)
        self.assertEqual([status for _, status in self._chunks()], [0, 0])


    def test_relayouts_the_history_once_the_backfill_is_done(self):
        self._compress_in_0004_layout(self.now - timedelta(days=60))
        ScanSegment.objects.create(stream="fills", start_block=1000, end_block=1999, next_block=2000, status="done")
        call_command("compress_backfilled", stdout=io.StringIO())
        self.assertEqual(self._chunk_layouts(), [([], ["condition_id", "time"])])
        self.assertEqual(self._count(), 1)


    def test_resumes_the_policy_when_the_backfill_is_done(self):
        with connection.cursor() as cur:
            cur.execute("SELECT add_compression_policy('trades', INTERVAL '7 days', if_not_exists => true)")
            job = cur.fetchone()[0]
            cur.execute("SELECT alter_job(%s, scheduled => false)", [job])
        # Only the live tail and a finished segment are left
        ScanSegment.objects.create(stream="fills", start_block=2000, end_block=None, next_block=2500)
        ScanSegment.objects.create(stream="fills", start_block=1000, end_block=1999, next_block=2000, status="done")

        out = io.StringIO()
        call_command("compress_backfilled", stdout=out)
        self.assertIn("resumed", out.getvalue())
        with connection.cursor() as cur:
            cur.execute("SELECT scheduled FROM timescaledb_information.jobs WHERE job_id = %s", [job])
            self.assertTrue(cur.fetchone()[0])
            cur.execute("SELECT remove_compression_policy('trades')")








############################################################
# AttributePendingTests
############################################################
#
# attribute_pending patches recent unattributed fills — and,
# its window bound being a literal, never touches (so never
# waits on) a chunk outside the window: the chunk a
# compression holds.
############################################################

class AttributePendingTests(TransactionTestCase):

    def setUp(self):
        self.now = timezone.now()
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")
        self.row = list(decode_fill(FIXTURES[0]["log"]))
        event = Event.objects.create(polymarket_id="e1", slug="e1", title="Test event")
        market = Market.objects.create(event=event, condition_id="0x" + "ab" * 32, question="Q")
        MarketToken.objects.create(token_id=self.row[COLUMNS.index("token_id")], market=market, outcome="Yes",
                                   outcome_index=0)


    def tearDown(self):
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")


    def _write(self, at, log_index):
        row = list(self.row)
        row[0], row[3] = at, log_index
        with connection.cursor() as cur:
            copy_rows(cur, [row])


    def test_patches_recent_fills_only(self):
        self._write(self.now - timedelta(hours=1), 1)
        self._write(self.now - timedelta(days=60), 2)
        with connection.cursor() as cur:
            self.assertEqual(attribute_pending(cur), 1)
            cur.execute("SELECT log_index, condition_id FROM trades ORDER BY log_index")
            self.assertEqual(cur.fetchall(), [(1, "0x" + "ab" * 32), (2, None)])


    def test_never_waits_on_a_chunk_outside_its_window(self):
        self._write(self.now - timedelta(days=60), 2)
        self._write(self.now - timedelta(hours=1), 1)
        with connection.cursor() as cur:
            cur.execute("SELECT c FROM show_chunks('trades', older_than => now() - INTERVAL '30 days') c")
            old_chunk = cur.fetchone()[0]

        # Another session holds the old chunk the way compress_chunk does
        other = connections.create_connection("default")
        try:
            with other.cursor() as locker:
                locker.execute("BEGIN")
                locker.execute(f"LOCK TABLE {old_chunk} IN EXCLUSIVE MODE")
                with connection.cursor() as cur:
                    cur.execute("SET lock_timeout = '3s'")
                    self.assertEqual(attribute_pending(cur), 1)
                    cur.execute("RESET lock_timeout")
                locker.execute("ROLLBACK")
        finally:
            other.close()
