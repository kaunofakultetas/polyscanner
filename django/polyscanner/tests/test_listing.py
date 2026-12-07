############################################################
#  [*] Listing tests — markets proven by their fills
#
#  fixtures/listing_cases.json — REAL Polygon data of three
#  markets that traded on the V2 exchanges without being in
#  the catalog (captured 2026-11-05): the price resolver's
#  15-minute market (prepared and resolved in blocks that
#  hold a second market's events too), a neg-risk question
#  of a 2025 group no event row knew, and a tape stub
#  without token rows; per case a fill's receipt (a mint),
#  the blocks the CTF / NegRiskAdapter views turn non-zero
#  at, and those blocks' discovery logs — plus a receipt
#  without any split or merge. FakeRpc answers the views by
#  those blocks, so first_block's bisection runs for real.
#
#  Pure tests (constants, proof) and database tests
#  (list_tokens through DiscoveryStream.write, candidates,
#  the list_traded_markets command with attribute_pending).
############################################################


import json
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.db import connection
from django.test import SimpleTestCase, TestCase
from eth_utils import keccak

from polyscanner.ingest import discovery, listing
from polyscanner.ingest.contracts import CTF_CONTRACT
from polyscanner.ingest.ctf_ids import NEG_RISK_WCOL, USDC_E
from polyscanner.models import Event, Market, MarketResolution, MarketToken, TokenAlias

from .support import write_fills

DATA = json.loads((Path(__file__).parent / "fixtures" / "listing_cases.json").read_text())
CASES = DATA["cases"]

TRADE_COLUMNS = ["time", "block_number", "tx_hash", "log_index", "address", "role", "direction",
                 "usd_amount", "token_amount", "price", "condition_id", "token_id", "exchange", "source"]








############################################################
# FakeRpc
############################################################
#
# One case's chain: the views answer non-zero from the
# case's prepared / resolved / group block on, eth_getLogs
# of one block answers that block's captured logs, and only
# the case's receipts exist. `calls` counts like PolygonRpc.
############################################################

class FakeRpc:

    def __init__(self, *names):
        self.cases = [CASES[name] for name in names]
        self.calls = 0


    def head(self):
        return DATA["head"]


    def get_logs(self, addresses, topics, from_block, to_block):
        return self.call("eth_getLogs", [{"fromBlock": hex(from_block), "toBlock": hex(to_block)}])


    def block_timestamps(self, blocks):
        raise AssertionError("the captured logs carry blockTimestamp")


    def call(self, method, params, attempts=None):
        self.calls += 1
        if method == "eth_getTransactionReceipt":
            return next((c["receipt"] for c in self.cases if c["receipt"]["transactionHash"] == params[0]), None)
        if method == "eth_getLogs":
            a, b = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            return [log for c in self.cases for block, logs in c.get("logs", {}).items()
                    if a <= int(block) <= b for log in logs]
        if method == "eth_call":
            data, block = params[0]["data"], int(params[1], 16)
            selector, word = data[:10], "0x" + data[10:]
            for c in self.cases:
                since = {
                    (CTF_CONTRACT, listing.SELECTOR_OUTCOME_SLOTS, c.get("condition_id")): c.get("prepared_block"),
                    (CTF_CONTRACT, listing.SELECTOR_PAYOUT_DENOMINATOR, c.get("condition_id")): c.get("resolved_block"),
                    (discovery.NEG_RISK_ADAPTER, listing.SELECTOR_MARKET_DATA, c.get("group")): c.get("group_block"),
                }.get((params[0]["to"], selector, word))
                if since is not None:
                    return "0x" + format(1 if block >= since else 0, "064x")
            return "0x" + "0" * 64
        raise AssertionError(f"unexpected {method}")








############################################################
# _row / _candidate
############################################################
#
# A list_tokens input row for a case's traded token and
# receipt (the exchange code: 4 for the neg-risk case, 3
# otherwise).
#
# Used by:
#   - the test classes below
############################################################

def _candidate(name, receipt=None):
    case = CASES[name]
    exchange = 4 if name in ("negrisk_question", "no_proof") else 3
    return int(case["traded_token"]), exchange, 1, [(receipt or case["receipt"])["transactionHash"][2:]]








############################################################
# ConstantTests
############################################################

class ConstantTests(SimpleTestCase):

    def test_topics_and_selectors_match_signatures(self):
        for constant, signature, size in [
            (listing.TOPIC_POSITION_SPLIT, "PositionSplit(address,address,bytes32,bytes32,uint256[],uint256)", 66),
            (listing.TOPIC_POSITIONS_MERGE, "PositionsMerge(address,address,bytes32,bytes32,uint256[],uint256)", 66),
            (listing.SELECTOR_OUTCOME_SLOTS, "getOutcomeSlotCount(bytes32)", 10),
            (listing.SELECTOR_PAYOUT_DENOMINATOR, "payoutDenominator(bytes32)", 10),
            (listing.SELECTOR_MARKET_DATA, "getMarketData(bytes32)", 10),
        ]:
            with self.subTest(signature=signature):
                self.assertEqual(constant, ("0x" + keccak(text=signature).hex().removeprefix("0x"))[:size])


    def test_the_price_resolver_lists_up_down_markets(self):
        prep = [e for e in map(discovery.decode_log, CASES["price_market"]["logs"][str(CASES["price_market"]["prepared_block"])])
                if e and e["kind"] == "prep" and e["condition_id"] == CASES["price_market"]["condition_id"]]
        record = discovery.build_payload(prep)["markets"][0]
        self.assertEqual(record["oracle"], discovery.PRICE_ORACLE)
        self.assertTrue(record["may_create"])
        self.assertEqual(record["outcomes"], ["Up", "Down"])








############################################################
# ProofTests
############################################################
#
# A mint names the condition and the collateral; a match
# between holders names neither.
############################################################

class ProofTests(SimpleTestCase):

    def test_a_mint_proves_its_condition_and_collateral(self):
        for name, collateral in (("price_market", USDC_E), ("negrisk_question", NEG_RISK_WCOL), ("tape_stub", USDC_E)):
            with self.subTest(case=name):
                case = CASES[name]
                condition, found_collateral, ids = listing.proof(case["receipt"], int(case["traded_token"]))
                self.assertEqual((condition, found_collateral), (case["condition_id"], collateral))
                self.assertEqual([str(i) for i in ids], case["tokens"])


    def test_no_proof_without_a_split_or_for_another_token(self):
        self.assertIsNone(listing.proof(CASES["no_proof"]["receipt"], int(CASES["no_proof"]["traded_token"])))
        self.assertIsNone(listing.proof(CASES["price_market"]["receipt"], int(CASES["tape_stub"]["traded_token"])))
        self.assertIsNone(listing.proof({}, 1))


    def test_first_block_bisects_to_the_turn(self):
        case = CASES["price_market"]
        rpc = FakeRpc("price_market")
        found = listing.first_block(rpc, CTF_CONTRACT, listing.SELECTOR_OUTCOME_SLOTS, case["condition_id"], DATA["head"])
        self.assertEqual(found, case["prepared_block"])
        self.assertLess(rpc.calls, 40)
        self.assertIsNone(listing.first_block(rpc, CTF_CONTRACT, listing.SELECTOR_PAYOUT_DENOMINATOR,
                                              CASES["negrisk_question"]["condition_id"], DATA["head"]))








############################################################
# ListTokensTests
############################################################

class ListTokensTests(TestCase):

    def list(self, *names, rows=None):
        rpc = FakeRpc(*names)
        with connection.cursor() as cur:
            return listing.list_tokens(rpc, cur, rows or [_candidate(name) for name in names])


    def tokens(self, condition):
        return [(str(t.token_id), t.outcome, t.outcome_index)
                for t in MarketToken.objects.filter(market__condition_id=condition).order_by("outcome_index")]


    def test_the_price_market_with_its_resolution_and_nothing_else(self):
        case = CASES["price_market"]
        result = self.list("price_market")
        self.assertEqual(result, {"listed": [case["condition_id"]], "unproven": [], "conflicts": []})
        # the blocks' second market is discovery's, not the listing's
        self.assertEqual(Market.objects.count(), 1)
        market = Market.objects.get()
        self.assertEqual((market.source, market.oracle, market.created_block, market.neg_risk, market.closed),
                         ("chain", discovery.PRICE_ORACLE, case["prepared_block"], False, True))
        self.assertEqual(self.tokens(case["condition_id"]),
                         [(case["tokens"][0], "Up", 0), (case["tokens"][1], "Down", 1)])
        resolution = MarketResolution.objects.get(market=market)
        self.assertEqual(resolution.resolved_block, case["resolved_block"])
        self.assertIn(resolution.winning_index, (0, 1))


    def test_a_neg_risk_question_with_its_titled_group(self):
        case = CASES["negrisk_question"]
        self.assertEqual(self.list("negrisk_question")["listed"], [case["condition_id"]])
        market = Market.objects.get(condition_id=case["condition_id"])
        self.assertTrue(market.neg_risk)
        self.assertIn("2027 French presidential election", market.question)
        self.assertEqual(market.event.neg_risk_market_id, case["group"])
        self.assertTrue(market.event.title)
        self.assertEqual([t[1] for t in self.tokens(case["condition_id"])], ["Yes", "No"])
        self.assertFalse(MarketResolution.objects.exists())


    def test_a_titled_group_is_not_looked_up_again(self):
        case = CASES["negrisk_question"]
        Event.objects.create(neg_risk_market_id=case["group"], title="Known group")
        rpc = FakeRpc("negrisk_question")
        with connection.cursor() as cur:
            listing.list_tokens(rpc, cur, [_candidate("negrisk_question")])
        self.assertEqual(Market.objects.get().event.title, "Known group")
        group_calls = rpc.calls
        Market.objects.all().delete()
        Event.objects.all().delete()
        rpc = FakeRpc("negrisk_question")
        with connection.cursor() as cur:
            listing.list_tokens(rpc, cur, [_candidate("negrisk_question")])
        self.assertGreater(rpc.calls, group_calls)


    def test_a_tape_stub_gets_its_tokens_and_text(self):
        case = CASES["tape_stub"]
        Market.objects.create(condition_id=case["condition_id"], source="tape")
        self.assertEqual(self.list("tape_stub")["listed"], [case["condition_id"]])
        market = Market.objects.get()
        self.assertEqual(market.source, "chain")
        self.assertTrue(market.question)
        self.assertEqual([t[0] for t in self.tokens(case["condition_id"])], case["tokens"])


    def test_unproven_tokens_and_conflicts_change_nothing(self):
        result = self.list("no_proof")
        self.assertEqual(result["unproven"], [int(CASES["no_proof"]["traded_token"])])
        self.assertFalse(Market.objects.exists())

        case = CASES["price_market"]
        market = Market.objects.create(condition_id=case["condition_id"], source="chain")
        MarketToken.objects.create(token_id=7, market=market, outcome="Up", outcome_index=0)
        result = self.list("price_market")
        self.assertEqual(result["conflicts"], [case["condition_id"]])
        self.assertEqual(list(market.tokens.values_list("token_id", flat=True)), [7])


    def test_a_market_is_listed_once_for_both_outcomes(self):
        case = CASES["price_market"]
        other = int(case["tokens"][1]) if case["traded_token"] == case["tokens"][0] else int(case["tokens"][0])
        rpc = FakeRpc("price_market")
        with connection.cursor() as cur:
            result = listing.list_tokens(rpc, cur, [_candidate("price_market"), (other, 3, 1, ["00" * 32])])
        self.assertEqual(result["listed"], [case["condition_id"]])
        self.assertEqual(result["unproven"], [])








############################################################
# CommandTests
############################################################
#
# candidates over the trades table, and the cron command end
# to end: an unattributed fill on the price market's token
# is listed and patched in one run.
############################################################

class CommandTests(TestCase):

    def setUp(self):
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")


    def fill(self, token, tx, at, condition=None):
        write_fills(TRADE_COLUMNS, [[
            at, 1, tx, 0, "0x" + "ab" * 20, "taker", "BUY", 1.0, 2.0, 0.5, condition, token, 3, 1,
        ]])


    def test_candidates_are_the_unknown_tokens_most_filled_first(self):
        now = datetime.now(timezone.utc)
        market = Market.objects.create(condition_id="0x" + "c" * 64)
        MarketToken.objects.create(token_id=5, market=market, outcome="Yes", outcome_index=0)
        for token, tx, minutes in [(1, "aa", 30), (2, "bb", 50), (2, "cc", 40), (2, "bb", 39), (5, "dd", 30), (3, "ee", 1)]:
            self.fill(token, tx, now - timedelta(minutes=minutes))
        with connection.cursor() as cur:
            rows = listing.candidates(cur, now - timedelta(days=1), now - timedelta(minutes=10), 10)
        self.assertEqual(rows, [(2, 3, 3, ["bb", "cc"]), (1, 3, 1, ["aa"])])


    def test_v3_tokens_and_aliased_tokens_are_not_the_listers(self):
        # a V3 position is no CTF position: no split on the CTF
        # proves it, and its market comes from V3 discovery
        now = datetime.now(timezone.utc)
        binary = int("01" + "4e" * 16 + "00" * 15, 16)
        group = int("0202b10b8d0063e356f20bb06224775def000b00000000000000000000000500", 16)
        market = Market.objects.create(condition_id="0x" + "d" * 64)
        TokenAlias.objects.create(token_id=77, market=market, outcome_index=0)
        fills = [(binary, "a1"), (binary + 1, "a2"), (group, "a3"), (group, "a4"), (77, "a5"), (9, "a6")]
        for token, tx in fills:
            self.fill(token, tx, now - timedelta(minutes=30))
        with connection.cursor() as cur:
            rows = listing.candidates(cur, now - timedelta(days=1), now - timedelta(minutes=10), 10)
        self.assertEqual(rows, [(9, 3, 1, ["a6"])])


    def test_the_cron_run_lists_and_patches(self):
        case = CASES["price_market"]
        self.fill(int(case["traded_token"]), case["receipt"]["transactionHash"][2:],
                  datetime.now(timezone.utc) - timedelta(hours=1))
        out = StringIO()
        with mock.patch("polyscanner.management.commands.list_traded_markets.PolygonRpc",
                        lambda: FakeRpc("price_market")):
            call_command("list_traded_markets", stdout=out)
        self.assertIn("listed 1 markets", out.getvalue())
        self.assertIn("patched 1 fills", out.getvalue())
        with connection.cursor() as cur:
            cur.execute("SELECT condition_id, nonusdc_side FROM trades")
            condition, side = cur.fetchone()
        self.assertEqual(condition, case["condition_id"])
        self.assertEqual(side, "token1" if case["traded_token"] == case["tokens"][0] else "token2")
