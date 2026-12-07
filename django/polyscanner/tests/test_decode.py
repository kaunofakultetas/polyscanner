############################################################
#  [*] Fill decoder regression tests
#
#  fixtures/fills_vs_tape.json holds REAL OrderFilled logs
#  (raw JSON-RPC dicts) captured from Polygon, each paired
#  with the row the parquet tape stored for that exact
#  (tx, log index) — the tape is the independent oracle for
#  V1 (all shapes) and V2 buys. V2 sells never made it onto
#  the tape, so their two fixtures carry expectations derived
#  from the V1-verified rule (marked expected_source).
#  Plus fetch_fill_logs' windows against a provider that
#  caps the block span.
#
#  Pure SimpleTestCases — no database, no network.
############################################################


import json
from pathlib import Path

from django.test import SimpleTestCase
from eth_utils import keccak

from polyscanner.ingest import contracts
from polyscanner.ingest.fills import COLUMNS, decode_fill, fetch_fill_logs
from polyscanner.ingest.rpc import RangeTooLarge

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "fills_vs_tape.json").read_text())








############################################################
# TopicHashTests
############################################################
#
# The literal topic constants must equal keccak(signature)
# — a mistyped hash would silently match nothing.
############################################################

class TopicHashTests(SimpleTestCase):

    def test_fill_topics_match_signatures(self):
        v1 = "OrderFilled(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)"
        v2 = "OrderFilled(bytes32,address,address,uint8,uint256,uint256,uint256,uint256,bytes32,bytes32)"
        self.assertEqual(contracts.TOPIC_FILL_V1, "0x" + keccak(text=v1).hex())
        self.assertEqual(contracts.TOPIC_FILL_V2, "0x" + keccak(text=v2).hex())


    def test_addresses_are_lowercase(self):
        for address in contracts.EXCHANGES + [contracts.CTF_CONTRACT]:
            self.assertEqual(address, address.lower())








############################################################
# DecodeFillTests
############################################################
#
# decode_fill must reproduce the tape's row for every
# fixture: signer, role, direction, and amounts equal to the
# tape's 2-decimal rounding; price exact.
############################################################

class DecodeFillTests(SimpleTestCase):

    def test_fixture_coverage(self):
        shapes = {
            ("v1" if f["log"]["topics"][0] == contracts.TOPIC_FILL_V1 else "v2", f["expected"]["role"], f["expected"]["direction"])
            for f in FIXTURES
        }
        for version in ("v1", "v2"):
            for role in ("maker", "taker"):
                for direction in ("BUY", "SELL"):
                    self.assertIn((version, role, direction), shapes)


    def test_decoded_rows_match_expectations(self):
        for fixture in FIXTURES:
            log, want = fixture["log"], fixture["expected"]
            with self.subTest(tx=log["transactionHash"][:14], log_index=log["logIndex"]):
                row = dict(zip(COLUMNS, decode_fill(log)))
                self.assertEqual(row["address"], want["address"])
                self.assertEqual(row["role"], want["role"])
                self.assertEqual(row["direction"], want["direction"])
                self.assertAlmostEqual(row["usd_amount"], want["usd"], delta=0.006)
                self.assertAlmostEqual(row["token_amount"], want["tok"], delta=0.006)
                self.assertAlmostEqual(row["price"], want["price"], places=6)
                self.assertEqual(row["tx_hash"], log["transactionHash"][2:])
                self.assertEqual(row["source"], 1)
                self.assertIn(row["exchange"], contracts.EXCHANGE_CODES.values())


    def test_taker_rows_point_at_the_exchange(self):
        for fixture in FIXTURES:
            row = dict(zip(COLUMNS, decode_fill(fixture["log"])))
            if row["role"] == "taker":
                self.assertIn(row["counterparty"], contracts.EXCHANGE_CODES)


    def test_removed_and_foreign_logs_are_skipped(self):
        log = dict(FIXTURES[0]["log"])
        self.assertIsNone(decode_fill({**log, "removed": True}))
        self.assertIsNone(decode_fill({**log, "topics": ["0x" + "00" * 32] + log["topics"][1:]}))


    def test_timestamp_fallback(self):
        log = {k: v for k, v in FIXTURES[0]["log"].items() if k != "blockTimestamp"}
        row = dict(zip(COLUMNS, decode_fill(log, ts=1_700_000_000)))
        self.assertEqual(int(row["time"].timestamp()), 1_700_000_000)








############################################################
# CappedRpc
############################################################
#
# get_logs as a capped provider answers: one "log" per
# block of the span, refused above `cap` blocks (drpc's free
# tier: ~100) — every call recorded.
############################################################

class CappedRpc:

    def __init__(self, cap):
        self.cap = cap
        self.calls = []


    def get_logs(self, addresses, topics, a, b):
        self.calls.append((a, b))
        if b - a + 1 > self.cap:
            raise RangeTooLarge(f"{b - a + 1} blocks")
        return list(range(a, b + 1))








############################################################
# FetchWindowTests
############################################################

class FetchWindowTests(SimpleTestCase):

    def test_a_long_step_is_asked_in_windows(self):
        rpc = CappedRpc(cap=100)
        self.assertEqual(fetch_fill_logs(rpc, 1000, 2049, window=100), list(range(1000, 2050)))
        self.assertEqual(rpc.calls, [(a, min(a + 99, 2049)) for a in range(1000, 2050, 100)])


    def test_a_refused_window_is_still_halved(self):
        rpc = CappedRpc(cap=30)
        self.assertEqual(fetch_fill_logs(rpc, 0, 199, window=100), list(range(200)))
        self.assertTrue(all(b - a + 1 <= 100 for a, b in rpc.calls))


    def test_without_a_window_one_call(self):
        rpc = CappedRpc(cap=1000)
        self.assertEqual(fetch_fill_logs(rpc, 5, 504), list(range(5, 505)))
        self.assertEqual(rpc.calls, [(5, 504)])
