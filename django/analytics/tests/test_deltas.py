############################################################
#  [*] Delta arithmetic tests — the PnL legs and the fold
#
#  Pins deltas.legs() to research/README.md's definitions
#  (pnl = cash + win1·tok1, token2 = $1 − token1), the fee
#  legs (V2: USDC both ways; V1: a BUY's fee in tokens) and
#  checks the fold's accumulators, ordering and maker-only
#  market volume — pure SimpleTestCases. Two database
#  tests: the set-based fee legs (FEE_LEGS_SQL, the fee
#  arithmetic of a full load from the trades hypertable)
#  agree with fee_legs, and the hook holds the
#  aggregates_ready flag row FOR SHARE while it writes,
#  which is what lets a full load's catch-up FOR UPDATE park
#  every writer.
############################################################


from datetime import datetime, timedelta, timezone

from django.db import OperationalError, connection, connections, transaction
from django.test import SimpleTestCase, TestCase, TransactionTestCase

from analytics.deltas import FEE_LEGS_SQL, WALLET_MARKET_COLUMNS, apply_rows, fee_legs, fold, legs
from analytics.models import AnalyticsState
from polyscanner.ingest.fills import copy_rows
from polyscanner.models import Market

T0 = datetime(2026, 5, 1, tzinfo=timezone.utc)








############################################################
# row
############################################################
#
# A trades row in polyscanner.ingest.fills.COLUMNS order
# with only the fields the fold reads filled in.
############################################################

def row(address, role, direction, usd, tok, side, condition="0xc1", minutes=0, fee=0.0, exchange=3):
    return [T0 + timedelta(minutes=minutes), 1, "tx", 0, address, role, direction, usd, tok, usd / tok,
            condition, side, 1, None, fee, exchange, 1]








############################################################
# LegsTests
############################################################
#
# Resolution PnL = cash + win1·tok1 must equal the plain
# payoff arithmetic for all four trade shapes.
############################################################

class LegsTests(SimpleTestCase):

    def test_four_shapes_settle_correctly(self):
        # (side, direction, usd, tok) → payoff if token1 wins, if token2 wins
        cases = [
            ("token1", "BUY", 40.0, 100.0, 60.0, -40.0),
            ("token1", "SELL", 40.0, 100.0, -60.0, 40.0),
            ("token2", "BUY", 40.0, 100.0, -40.0, 60.0),
            ("token2", "SELL", 40.0, 100.0, 40.0, -60.0),
        ]
        for side, direction, usd, tok, if_win1, if_win2 in cases:
            with self.subTest(side=side, direction=direction):
                _p1, _long1, cash, tok1 = legs(side, direction, usd, tok, usd / tok)
                self.assertAlmostEqual(cash + 1 * tok1, if_win1)
                self.assertAlmostEqual(cash + 0 * tok1, if_win2)


    def test_fee_legs_settle_to_the_payoff_less_the_fee(self):
        # (exchange, side, direction): the fee comes off both
        # outcomes' payoffs — V2 in USDC; V1's BUY fee in tokens
        # comes off the winning outcome only
        usd, tok, fee = 40.0, 100.0, 2.0
        cases = [
            (3, "token1", "BUY", -fee, -fee), (4, "token2", "SELL", -fee, -fee),
            (3, "token2", "BUY", -fee, -fee), (1, "token1", "SELL", -fee, -fee),
            (1, "token1", "BUY", -fee, 0.0), (2, "token2", "BUY", 0.0, -fee),
        ]
        for exchange, side, direction, off_win1, off_win2 in cases:
            with self.subTest(exchange=exchange, side=side, direction=direction):
                fee_cash, fee_tok1 = fee_legs(side, direction, fee, exchange)
                self.assertAlmostEqual(fee_cash + 1 * fee_tok1, off_win1)
                self.assertAlmostEqual(fee_cash + 0 * fee_tok1, off_win2)
        self.assertEqual(fee_legs("token1", "BUY", None, 3), (0.0, 0.0))
        self.assertEqual(fee_legs("token1", "BUY", 0.0, 1), (0.0, 0.0))


    def test_token1_equivalent_price_and_direction(self):
        self.assertEqual(legs("token1", "BUY", 30, 100, 0.3)[:2], (0.3, 1))
        self.assertEqual(legs("token2", "BUY", 30, 100, 0.3)[1], -1)
        self.assertAlmostEqual(legs("token2", "BUY", 30, 100, 0.3)[0], 0.7)
        self.assertEqual(legs("token2", "SELL", 30, 100, 0.3)[1], 1)








############################################################
# FoldTests
############################################################

class FoldTests(SimpleTestCase):

    def test_accumulates_per_wallet_market(self):
        wm, ms = fold([
            row("0xa", "maker", "BUY", 40.0, 100.0, "token1", minutes=0),
            row("0xa", "taker", "SELL", 30.0, 50.0, "token1", minutes=5),
            row("0xb", "maker", "BUY", 60.0, 100.0, "token2", minutes=2),
        ])
        by_key = {(v[0], v[1]): dict(zip(WALLET_MARKET_COLUMNS, v)) for v in wm}
        a = by_key[("0xa", "0xc1")]
        self.assertEqual(a["n_trades"], 2)
        self.assertEqual(a["n_maker"], 1)
        self.assertAlmostEqual(a["cash"], -40.0 + 30.0)
        self.assertAlmostEqual(a["tok1"], 100.0 - 50.0)
        self.assertAlmostEqual(a["usd_long1"], 40.0)
        self.assertAlmostEqual(a["usd_short1"], 30.0)
        # The sums behind usd_vol, which the table generates
        # (usd_buy + usd_sell) and the delta does not carry
        self.assertEqual((a["usd_maker"], a["usd_buy"], a["usd_sell"]), (40.0, 40.0, 30.0))
        self.assertNotIn("usd_vol", a)
        self.assertEqual(a["first_at"], T0)
        self.assertEqual(a["last_at"], T0 + timedelta(minutes=5))

        # Market volume counts maker rows only; a new market's
        # stats row starts uncategorized, so no category rides
        # in the delta
        (condition, n_fills, n_rows, volume, _first, _last, last_price1, _upd), = ms
        self.assertEqual((condition, n_fills, n_rows), ("0xc1", 2, 3))
        self.assertAlmostEqual(volume, 100.0)
        self.assertAlmostEqual(last_price1, 1 - 0.6)


    def test_zero_sum_matched_trade(self):
        # Maker buys token1 at 0.4 against a taker who sells it: the pair nets to zero
        wm, _ms = fold([
            row("0xm", "maker", "BUY", 40.0, 100.0, "token1"),
            row("0xt", "taker", "SELL", 40.0, 100.0, "token1"),
        ])
        cols = {c: i for i, c in enumerate(WALLET_MARKET_COLUMNS)}
        for win1 in (0, 1):
            self.assertAlmostEqual(sum(v[cols["cash"]] + win1 * v[cols["tok1"]] for v in wm), 0.0)


    def test_fees_leave_the_matched_pair(self):
        # The taker pays $1.5: the pair loses exactly the fee
        wm, _ms = fold([row("0xm", "maker", "BUY", 40.0, 100.0, "token1"),
                        row("0xt", "taker", "SELL", 40.0, 100.0, "token1", fee=1.5)])
        cols = {c: i for i, c in enumerate(WALLET_MARKET_COLUMNS)}
        for win1 in (0, 1):
            self.assertAlmostEqual(sum(v[cols["cash"]] + win1 * v[cols["tok1"]] for v in wm), -1.5)


    def test_sorted_keys_and_unattributed_rows_skipped(self):
        wm, ms = fold([
            row("0xz", "maker", "BUY", 1.0, 2.0, "token1", condition="0xc2"),
            row("0xa", "maker", "BUY", 1.0, 2.0, "token1", condition="0xc1"),
            row("0xq", "maker", "BUY", 1.0, 2.0, "token1", condition=None),
        ])
        self.assertEqual([v[:2] for v in wm], [("0xa", "0xc1"), ("0xz", "0xc2")])
        self.assertEqual([v[0] for v in ms], ["0xc1", "0xc2"])








############################################################
# FeeLegsSqlTests
############################################################

class FeeLegsSqlTests(TestCase):

    def test_the_sql_fee_legs_agree(self):
        shapes = [(exchange, side, direction) for exchange in (1, 2, 3, 4) for side in ("token1", "token2")
                  for direction in ("BUY", "SELL")]
        rows = []
        for index, (exchange, side, direction) in enumerate(shapes):
            rows.append(row("0x" + "a" * 40, "taker", direction, 10.0, 20.0, side, fee=0.25, exchange=exchange))
            rows[-1][2:4] = f"{index:064x}", index
        with connection.cursor() as cur:
            copy_rows(cur, rows)
            cur.execute(f"SELECT exchange, nonusdc_side, direction, {FEE_LEGS_SQL} FROM trades ORDER BY log_index")
            for exchange, side, direction, fee_cash, fee_tok1 in cur.fetchall():
                with self.subTest(exchange=exchange, side=side, direction=direction):
                    self.assertEqual((float(fee_cash), float(fee_tok1)), fee_legs(side, direction, 0.25, exchange))








############################################################
# HookLockTests
############################################################

class HookLockTests(TransactionTestCase):

    def test_the_hook_holds_the_flag_row_while_it_writes(self):
        AnalyticsState.objects.update_or_create(name="aggregates_ready", defaults={"enabled": True})
        # The fill's market in the catalog (the upserts find its
        # id there) and a real address (the hook registers the
        # wallet)
        Market.objects.create(condition_id="0xc1")
        other = connections.create_connection("default")
        try:
            with transaction.atomic(), connection.cursor() as cur:
                apply_rows(cur, [row("0x" + "a" * 40, "taker", "BUY", 1.0, 2.0, "token1", fee=0.1)])
                other.set_autocommit(False)
                with other.cursor() as cur2:
                    with self.assertRaises(OperationalError):
                        cur2.execute("SELECT 1 FROM analytics_analyticsstate WHERE name = 'aggregates_ready' "
                                     "FOR UPDATE NOWAIT")
                other.rollback()
        finally:
            other.close()
