############################################################
#  [*] Repair tests — attribution of fills older than a week
#
#  analytics/repair.py over a chunk ten weeks back: a market
#  listed late gets its fills patched, folded into the
#  aggregates by the ingestion hook and into the markouts by
#  markouts.fold_market — exactly what a twin market whose
#  fills were attributed from the start got from fold_chunk
#  — once, and only where the chunk is folded already. On a
#  compressed chunk the patch moves only the batches holding
#  the market's rows, not the chunk.
############################################################


from datetime import datetime, timedelta, timezone
from unittest import mock

from django.db import OperationalError, connection
from django.test import TestCase

from analytics import markouts, repair
from analytics.models import AnalyticsState, MarketStats, MarkoutChunk, WalletMarket, WalletMarkout
from polyscanner.models import Market, MarketToken
from polyscanner.tests.support import write_fills

from .support import wallet_of

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
WEEK = timedelta(days=7)
MINUTE = timedelta(minutes=1)
W1, W2 = "0x" + "b1" * 20, "0x" + "b2" * 20

COLUMNS = ["time", "block_number", "tx_hash", "log_index", "address", "role", "direction",
           "usd_amount", "token_amount", "price", "condition_id", "nonusdc_side", "token_id", "exchange", "source"]








############################################################
# failure
############################################################
#
# The error Django raises for a failed statement, over the
# driver's error carrying the SQLSTATE the server sent —
# what repair_unit raises when a compression moved the rows
# it was patching (40001), or on any other failure.
#
# Used by:
#   - RepairTests (below)
############################################################

def failure(pgcode):
    error = OperationalError("statement failed")
    error.__cause__ = type("DriverError", (Exception,), {"pgcode": pgcode})()
    return error








############################################################
# RepairTestCase
############################################################
#
# A clean trades table and a week-aligned chunk ten weeks
# back; twin markets (one attributed from the start, one
# listed late) trade the same fills in it.
############################################################

class RepairTestCase(TestCase):

    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.start = EPOCH + (self.now - 10 * WEEK - EPOCH) // WEEK * WEEK
        self.end = self.start + WEEK
        self.t0 = self.start + timedelta(days=2, hours=10, seconds=30)
        AnalyticsState.objects.update_or_create(name="aggregates_ready", defaults={"enabled": True})
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")
        self.rows = 0


    def market(self, n, attributed):
        cid = "0x" + format(n, "064x")
        market = Market.objects.create(condition_id=cid, question=f"M{n}")
        tokens = (n * 10 + 1, n * 10 + 2)
        for index, token in enumerate(tokens):
            MarketToken.objects.create(token_id=token, market=market, outcome=("Yes", "No")[index], outcome_index=index)
        if attributed:
            MarketStats.objects.create(market=market, category="politics", first_at=self.start, last_at=self.now)
        return cid, tokens


    def fill(self, at, role, direction, price, amount, market, side="token1", address=W1, attributed=True):
        wallet_of(address)
        cid, tokens = market
        self.rows += 1
        write_fills(COLUMNS, [[
            at, 1000 + self.rows, f"{self.rows:064x}", self.rows, address, role, direction, price * amount, amount,
            price, cid if attributed else None, side if attributed else None, tokens[side == "token2"], 3, 1,
        ]])


    def trade_the_same(self, market, attributed):
        t0 = self.t0
        self.fill(t0, "maker", "SELL", 0.40, 100, market, address=W2, attributed=attributed)
        self.fill(t0 + 20 * MINUTE, "maker", "SELL", 0.50, 300, market, address=W2, attributed=attributed)
        self.fill(t0 + 20 * MINUTE, "maker", "BUY", 0.45, 100, market, side="token2", address=W2, attributed=attributed)
        self.fill(t0, "taker", "BUY", 0.40, 100, market, attributed=attributed)
        self.fill(t0 + 10 * MINUTE, "taker", "SELL", 0.45, 50, market, attributed=attributed)
        self.fill(t0 + 15 * MINUTE, "taker", "BUY", 0.52, 20, market, side="token2", address=W2, attributed=attributed)


    def run_repair(self, budget=3600):
        with connection.cursor() as cur:
            return repair.run(cur, self.now - 30 * WEEK, self.now - timedelta(days=7), budget, say=lambda line: None)


    def fold(self):
        with connection.cursor() as cur:
            return markouts.refresh(cur, budget=3600, now=self.now)


    def markouts_of(self, cid):
        return {r.wallet.address: (r.n, round(r.mo_sum, 9))
                for r in WalletMarkout.objects.filter(market__condition_id=cid).select_related("wallet")}








############################################################
# RepairTests
############################################################

class RepairTests(RepairTestCase):

    def test_a_late_market_ends_where_its_attributed_twin_is(self):
        twin, late = self.market(1, attributed=True), self.market(2, attributed=False)
        self.trade_the_same(twin, attributed=True)
        self.trade_the_same(late, attributed=False)
        self.fold()
        self.assertTrue(MarkoutChunk.objects.filter(range_start=self.start).exists())
        self.assertEqual(self.markouts_of(late[0]), {})

        result = self.run_repair()
        self.assertEqual((result["units"], result["fills"], result["left"], result["waiting"]), (1, 6, 0, 0))
        self.assertEqual(result["markouts"], 3)
        self.assertEqual(self.markouts_of(late[0]), self.markouts_of(twin[0]))
        self.assertEqual(MarketStats.objects.get(market__condition_id=late[0]).n_rows, 6)
        self.assertEqual(WalletMarket.objects.filter(market__condition_id=late[0]).count(), 2)
        with connection.cursor() as cur:
            cur.execute("SELECT count(*) FROM trades WHERE condition_id IS NULL")
            self.assertEqual(cur.fetchone()[0], 0)


    def test_a_rerun_and_a_folded_chunk_change_nothing_more(self):
        late = self.market(2, attributed=False)
        self.trade_the_same(late, attributed=False)
        self.fold()
        self.run_repair()
        before = (self.markouts_of(late[0]), MarketStats.objects.get(market__condition_id=late[0]).n_rows)
        self.assertEqual(self.run_repair()["units"], 0)
        self.fold()
        self.assertEqual((self.markouts_of(late[0]), MarketStats.objects.get(market__condition_id=late[0]).n_rows),
                         before)


    def test_a_chunk_not_folded_yet_waits(self):
        late = self.market(2, attributed=False)
        self.trade_the_same(late, attributed=False)
        result = self.run_repair()
        self.assertEqual((result["units"], result["waiting"]), (0, 1))
        with connection.cursor() as cur:
            cur.execute("SELECT count(*) FROM trades WHERE condition_id IS NULL")
            self.assertEqual(cur.fetchone()[0], 6)


    def test_units_run_most_fills_first_and_newest_chunk_first(self):
        small, large = self.market(3, attributed=False), self.market(4, attributed=False)
        self.fill(self.t0, "taker", "BUY", 0.5, 1, small, attributed=False)
        for week in (0, 1):
            for k in range(3):
                self.fill(self.t0 + week * WEEK + k * MINUTE, "taker", "BUY", 0.5, 1, large, attributed=False)
        with connection.cursor() as cur:
            units = repair.work_units(cur, self.now - 30 * WEEK, self.now)
        self.assertEqual([(u["condition"], u["start"]) for u in units],
                         [(large[0], self.start + WEEK), (large[0], self.start), (small[0], self.start)])


    def test_a_window_cutting_a_chunk_counts_its_part_and_keeps_the_chunk(self):
        late = self.market(2, attributed=False)
        self.fill(self.t0, "taker", "BUY", 0.5, 1, late, attributed=False)
        self.fill(self.start + timedelta(days=5), "taker", "BUY", 0.5, 1, late, attributed=False)
        with connection.cursor() as cur:
            units = repair.work_units(cur, self.start + timedelta(days=3), self.now)
        self.assertEqual([(u["start"], u["end"], u["fills"]) for u in units], [(self.start, self.end, 1)])
        self.assertEqual(units[0]["tokens"][0]["first"], self.start + timedelta(days=5))


    def test_a_unit_that_loses_a_race_with_a_compression_runs_again(self):
        late = self.market(2, attributed=False)
        self.trade_the_same(late, attributed=False)
        self.fold()
        attempts, lines, real = [], [], repair.repair_unit

        def moved_once(cur, unit):
            attempts.append(1)
            if len(attempts) == 1:
                raise failure("40001")
            return real(cur, unit)

        with mock.patch.object(repair, "RETRY_PAUSE", 0), mock.patch.object(repair, "repair_unit", moved_once):
            with connection.cursor() as cur:
                result = repair.run(cur, self.now - 30 * WEEK, self.now - timedelta(days=7), 3600, say=lines.append)
        self.assertEqual((len(attempts), result["units"], result["fills"], result["left"]), (2, 1, 6, 0))
        self.assertIn("attempt 2 of 5", lines[-1])


    def test_other_errors_and_the_last_attempt_are_raised(self):
        late = self.market(2, attributed=False)
        self.trade_the_same(late, attributed=False)
        self.fold()
        with connection.cursor() as cur:
            unit = repair.work_units(cur, self.now - 30 * WEEK, self.now)[0]
        for pgcode, attempts in (("23505", 1), ("40001", repair.ATTEMPTS)):
            calls = []

            def failing(cur, unit):
                calls.append(1)
                raise failure(pgcode)

            with mock.patch.object(repair, "RETRY_PAUSE", 0), mock.patch.object(repair, "repair_unit", failing):
                with connection.cursor() as cur, self.assertRaises(OperationalError):
                    repair.repair_unit_retried(cur, unit, say=lambda line: None)
            self.assertEqual(len(calls), attempts)


    def test_the_one_market_statements_are_cut_from_the_chunk_ones(self):
        self.assertNotEqual(markouts.BARS_MARKET_SQL, markouts.BARS_SQL)
        self.assertNotEqual(markouts.SUMS_MARKET_SQL, markouts.SUMS_SQL)
        self.assertIn("condition_id = %(condition)s", markouts.BARS_MARKET_SQL)
        self.assertIn("t.condition_id = %(condition)s", markouts.SUMS_MARKET_SQL)








############################################################
# CompressedRepairTests
############################################################
#
# 3,000 attributed fills of another market around the late
# market's six, the chunk compressed: the repair moves the
# batch holding the six (TimescaleDB batches 1,000 rows), not
# the chunk — an IN list instead of the one equality moved
# 2,006.
############################################################

class CompressedRepairTests(RepairTestCase):

    def test_only_the_batches_holding_the_rows_are_moved(self):
        late = self.market(2, attributed=False)
        busy = "0x" + format(9, "064x")
        Market.objects.create(condition_id=busy, question="busy")
        self.trade_the_same(late, attributed=False)
        write_fills(COLUMNS, [
            [self.t0 + timedelta(seconds=i), 5000 + i, f"{i:064x}", 0, W2, "maker", "SELL", 1, 1, 0.5, busy, "token1",
             999, 3, 1]
            for i in range(1, 3001)
        ])
        with connection.cursor() as cur:
            cur.execute("SELECT format('%%I.%%I', chunk_schema, chunk_name) FROM timescaledb_information.chunks "
                        "WHERE hypertable_name = 'trades' AND range_start = %s", [self.start])
            chunk = cur.fetchone()[0]
            cur.execute("SELECT compress_chunk(%s::regclass)", [chunk])
        self.fold()
        self.assertEqual(self.run_repair()["fills"], 6)
        with connection.cursor() as cur:
            cur.execute(f"SELECT count(*) FROM ONLY {chunk}")
            moved = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM trades WHERE condition_id = %s", [late[0]])
            self.assertEqual(cur.fetchone()[0], 6)
        # at most the one batch the six sit in (1,000 rows), never
        # the chunk's 3,006
        self.assertGreaterEqual(moved, 6)
        self.assertLessEqual(moved, 1006)
