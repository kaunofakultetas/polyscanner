############################################################
#  [*] Storage tests — a fill through the compact layout
#
#  The trades hypertable stores a fill as bytes, wallet ids
#  and integer micro-units (migration 0020) and gives the
#  hash and the amounts back through virtual columns. These
#  hold the writer and the columns to the one promise the
#  layout makes — every value comes back as it went in:
#
#    - an amount is a whole number of micro-units divided by
#      10^6; stored_row must recover that number from the
#      float, whatever its size
#    - a written row reads back identical: through the
#      virtual columns and the registry (what a reader
#      selects), and through RETURNING_SQL (what the
#      attribution statements hand the aggregates)
#    - the table holds the compact values themselves
#    - every signer and counterparty gets one wallet row,
#      once
############################################################


import random
from datetime import datetime, timezone
from decimal import Decimal

from django.db import connection
from django.test import SimpleTestCase, TestCase

from polyscanner.ingest.contracts import UNIT
from polyscanner.ingest.fills import COLUMNS, RETURNING_SQL, STORED_COLUMNS, copy_rows, stored_row, wallet_ids
from polyscanner.models import Wallet

AT = datetime(2026, 11, 2, 12, 0, 5, tzinfo=timezone.utc)
W1, W2, EXCHANGE = "0x" + "b1" * 20, "0x" + "b2" * 20, "0x" + "e1" * 20
CID = "0x" + "a1" * 32








############################################################
# fill
############################################################
#
# A trades row in COLUMNS order: a chain fill of `usd` and
# `tokens` micro-units (divided the way decode_fill divides
# them) with its fee, or — source None — a tape row, which
# has no token, counterparty, fee or exchange.
#
# Used by:
#   - the tests (below)
############################################################

def fill(index, usd, tokens, fee=0, address=W1, counterparty=EXCHANGE, condition=CID, source=1):
    chain = source == 1
    return [AT, 1000 + index, f"{index:064x}", index, address, "maker", "BUY", usd / UNIT, tokens / UNIT,
            usd / tokens, condition, "token1" if condition else None, Decimal(2 ** 200 + index) if chain else None,
            counterparty if chain else None, fee / UNIT if chain else None, 3 if chain else None, source]








############################################################
# MicroUnitTests
############################################################

class MicroUnitTests(SimpleTestCase):

    def test_every_amount_comes_back_as_the_micro_units_it_was(self):
        rng = random.Random(20261112)
        amounts = [1, 2, 49, 999_999, 1_000_001, 7_330_000, 10 ** 13 - 1]
        amounts += [rng.randrange(1, 10 ** rng.randrange(1, 14)) for _ in range(200_000)]
        ids = {W1: 1, EXCHANGE: 2}
        usd, tokens, fee = (COLUMNS.index(c) for c in ("usd_amount", "token_amount", "fee"))
        for amount in amounts:
            stored = stored_row(fill(0, amount, amount + 1, fee=amount), ids)
            self.assertEqual((stored[usd], stored[tokens], stored[fee]), (amount, amount + 1, amount))


    def test_a_row_is_stored_position_by_position(self):
        self.assertEqual(len(STORED_COLUMNS), len(COLUMNS))
        stored = dict(zip(STORED_COLUMNS, stored_row(fill(7, 1_500_000, 3_000_000, fee=1234), {W1: 11, EXCHANGE: 12})))
        self.assertEqual((stored["tx"], stored["wallet_id"], stored["counterparty_id"]), ("\\x" + f"{7:064x}", 11, 12))
        self.assertEqual((stored["usd_micro"], stored["token_micro"], stored["fee_micro"], stored["price"]),
                         (1_500_000, 3_000_000, 1234, 0.5))
        tape = dict(zip(STORED_COLUMNS, stored_row(fill(8, 7_330_000, 9_050_000, source=None), {W1: 11})))
        self.assertEqual((tape["counterparty_id"], tape["fee_micro"], tape["source"]), (None, None, None))








############################################################
# RoundTripTests
############################################################

class RoundTripTests(TestCase):

    def setUp(self):
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")
        self.fills = [
            fill(1, 12_345_678, 24_691_357, fee=12_345),
            fill(2, 1, 3, address=W2, counterparty=W1),
            fill(3, 9_999_999_999_999, 7, fee=1, condition=None),
            fill(4, 7_330_000, 9_050_000, source=None),
        ]
        with connection.cursor() as cur:
            copy_rows(cur, [list(row) for row in self.fills])


    def test_a_reader_gets_every_value_back(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT t.time, t.block_number, t.tx_hash, t.log_index, wa.address, t.role, t.direction, t.usd_amount,
                       t.token_amount, t.price, t.condition_id, t.nonusdc_side, t.token_id, wc.address, t.fee,
                       t.exchange, t.source
                FROM trades t
                JOIN polyscanner_wallet wa ON wa.id = t.wallet_id
                LEFT JOIN polyscanner_wallet wc ON wc.id = t.counterparty_id
                ORDER BY t.log_index
            """)
            self.assertEqual([list(row) for row in cur.fetchall()], self.fills)


    def test_returning_hands_back_the_row_the_writer_took(self):
        with connection.cursor() as cur:
            cur.execute(f"UPDATE trades t SET block_number = block_number RETURNING {RETURNING_SQL}")
            self.assertEqual(sorted((list(row) for row in cur.fetchall()), key=lambda row: row[3]), self.fills)


    def test_the_table_holds_the_compact_values(self):
        with connection.cursor() as cur:
            cur.execute("SELECT tx, usd_micro, token_micro, fee_micro, wallet_id, counterparty_id FROM trades "
                        "WHERE log_index = 1")
            tx, usd, tokens, fee, wallet, counterparty = cur.fetchone()
        self.assertEqual((bytes(tx), usd, tokens, fee), (bytes.fromhex(f"{1:064x}"), 12_345_678, 24_691_357, 12_345))
        self.assertEqual((wallet, counterparty),
                         (Wallet.objects.get(address=W1).id, Wallet.objects.get(address=EXCHANGE).id))


    def test_a_hash_written_with_its_0x_is_stored_without(self):
        with connection.cursor() as cur:
            tape = fill(5, 100, 200, source=None)
            copy_rows(cur, [tape[:2] + ["0x" + "cd" * 32] + tape[3:]])
            cur.execute("SELECT tx_hash FROM trades WHERE log_index = 5")
            self.assertEqual(cur.fetchone()[0], "cd" * 32)


    def test_every_signer_and_counterparty_has_one_wallet_row(self):
        self.assertEqual(sorted(Wallet.objects.values_list("address", flat=True)), sorted([W1, W2, EXCHANGE]))
        with connection.cursor() as cur:
            before = wallet_ids(cur, [W1, W2, EXCHANGE])
            copy_rows(cur, [fill(6, 5, 6, address=W2, counterparty=W1)])
            self.assertEqual(wallet_ids(cur, [EXCHANGE, W2, W1]), before)
        self.assertEqual(Wallet.objects.count(), 3)
