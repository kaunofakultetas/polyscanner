############################################################
#  [*] RPC client tests — the live tail's safe head
#
#  PolygonRpc.safe_head without a network: the finalized
#  block when the provider names it (asked with two quick
#  tries, not the full retry policy), head − confirmations
#  when it cannot — for FINALITY_RETRY seconds, so a provider
#  without the tag is not asked every tick, then asked again,
#  so an outage never leaves the tail on the slow rule.
############################################################


from unittest import mock

from django.test import SimpleTestCase

from polyscanner.ingest.rpc import FINALITY_ATTEMPTS, FINALITY_RETRY, PolygonRpc, RpcError








############################################################
# ScriptedRpc
############################################################
#
# A PolygonRpc whose calls answer from a script instead of
# the network, recording what was asked.
############################################################

class ScriptedRpc(PolygonRpc):

    def __init__(self, finalized):
        super().__init__(urls=["http://unused"])
        self.finalized = finalized
        self.asked = []


    def call(self, method, params, attempts=None):
        self.asked.append((method, params, attempts))
        if method == "eth_blockNumber":
            return hex(1000)
        if isinstance(self.finalized, Exception):
            raise self.finalized
        return {"number": hex(self.finalized)}








############################################################
# SafeHeadTests
############################################################

class SafeHeadTests(SimpleTestCase):

    def test_follows_finality(self):
        rpc = ScriptedRpc(finalized=996)
        self.assertEqual(rpc.safe_head(50), 996)
        self.assertEqual(rpc.asked, [("eth_getBlockByNumber", ["finalized", False], FINALITY_ATTEMPTS)])
        self.assertTrue(rpc.finality)


    def test_falls_back_to_the_margin_then_asks_again(self):
        rpc = ScriptedRpc(finalized=RpcError("eth_getBlockByNumber failed after 2 attempts"))
        with mock.patch("polyscanner.ingest.rpc.time.monotonic", return_value=1000.0):
            with self.assertLogs("polyscanner.ingest.rpc", level="WARNING"):
                self.assertEqual(rpc.safe_head(50), 950)
            self.assertFalse(rpc.finality)
            rpc.asked.clear()
            self.assertEqual(rpc.safe_head(50), 950)
            self.assertEqual(rpc.asked, [("eth_blockNumber", [], None)])

        # The outage is over: finality again once the pause is up
        rpc.finalized = 996
        with mock.patch("polyscanner.ingest.rpc.time.monotonic", return_value=1000.0 + FINALITY_RETRY):
            self.assertEqual(rpc.safe_head(50), 996)


    def test_a_null_answer_is_no_finality(self):
        rpc = ScriptedRpc(finalized=None)
        rpc.call = lambda method, params, attempts=None: None if method != "eth_blockNumber" else hex(1000)
        with self.assertLogs("polyscanner.ingest.rpc", level="WARNING"):
            self.assertEqual(rpc.safe_head(50), 950)
