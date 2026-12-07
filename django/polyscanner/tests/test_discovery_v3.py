############################################################
#  [*] V3 discovery tests — from real logs to the catalog
#
#  The fixtures are REAL logs and transactions captured from
#  Polygon on 2026-12-03 and 12-04: fixtures/v3_requests.json
#  holds the making of V3 markets (test_v3.py tells what is
#  in it), fixtures/v3_events.json what happens to them
#  afterwards — a price market resolved each way (the
#  reporter's two prices, then the payouts), a question
#  market resolved, a moved CTF condition resolved, one match
#  on the V3 exchange (its maker row and its taker row) —
#  and the other two kinds of condition: a group made (its
#  request and its three questions' texts, each in its own
#  transaction), two questions of a group resolved (one each
#  way), a neg-risk group moved over and one of its questions
#  resolved in mirror, two parlays put together (three legs,
#  six legs) and the fills of the first.
#
#  Three layers, as in ingest/discovery_v3.py: the decoding
#  of single logs, the payload a step's events fold into
#  (with the price windows read from the creation
#  transactions through a stand-in RPC), and the write —
#  which must leave the same catalog whichever order the
#  facts of a condition arrive in (its request, its
#  question's text, its prices, its resolution), change
#  nothing on a second run, give a moved CTF market its two
#  aliases and never a second market row. The groups and the
#  parlays have their own class for all three layers. The
#  last class holds the SQL that tells V3 token ids apart to
#  the Python that does, and attributes real V3 fills through
#  both token tables.
############################################################


import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from django.db import IntegrityError, connection, transaction
from django.test import SimpleTestCase, TestCase

from polyscanner.ingest import contracts, v3_ids
from polyscanner.ingest.discovery_v3 import (
    ADDRESSES, TOPICS, LiveDiscoveryStream, V3DiscoveryStream, build_payload, decode_log, fetch_events,
    question_text, window_title,
)
from polyscanner.ingest.fills import COLUMNS, FillsStream, attribute_pending, decode_fill
from polyscanner.models import Event, Market, MarketResolution, MarketToken, TokenAlias, V3Condition

FIXTURES = Path(__file__).parent / "fixtures"
CASES = {case["kind"]: case for case in json.loads((FIXTURES / "v3_requests.json").read_text())}
EVENTS = {case["kind"]: case for case in json.loads((FIXTURES / "v3_events.json").read_text())}

# A CTF position id (a hash), a position of a group's
# question and one of a parlay, for the ids that are not a
# binary market's
CTF_TOKEN = int("5a" * 32, 16)
GROUP_TOKEN = int("0202b10b8d0063e356f20bb06224775def000b00000000000000000000000500", 16)
PARLAY_TOKEN = int("03dbfcdd8fd6e1e17e9a9838cde71338d2000000000000000000000000000001", 16)








############################################################
# raw_logs / FakeRpc
############################################################
#
# A creation fixture's logs as the RPC returns them — the
# fixture keeps block, time and transaction once per case —
# and the RPC stand-in: every eth_getLogs answers `logs`,
# eth_getTransactionByHash answers from `inputs` (a hash it
# does not hold is a transaction the node lacks), and both
# record what they were asked.
#
# Used by:
#   - the tests (below)
############################################################

def raw_logs(kind):
    case = CASES[kind]
    extra = {"blockNumber": hex(case["block"]), "transactionHash": case["tx"]}
    if "time" in case:
        extra["blockTimestamp"] = hex(case["time"])
    return [{**log, **extra} for log in case["logs"]]


class FakeRpc:

    def __init__(self, logs, inputs=None):
        self.logs, self.inputs = logs, inputs or {}
        self.asked, self.fetched = [], []


    def get_logs(self, addresses, topics, a, b):
        self.asked.append((addresses, topics, a, b))
        return self.logs


    def call(self, method, params):
        assert method == "eth_getTransactionByHash", method
        self.fetched.append(params[0])
        return self.inputs.get(params[0])


    def block_timestamps(self, blocks):
        return {block: 1_796_290_000 for block in blocks}








############################################################
# events_of
############################################################
#
# The decoded events of creation fixtures, each price
# request with the window its transaction holds — what
# fetch_events returns for a step with those logs.
#
# Used by:
#   - PayloadTests, WriteTests (below)
############################################################

def events_of(*kinds):
    logs = [log for kind in kinds for log in raw_logs(kind)]
    inputs = {CASES[kind]["tx"]: {"input": CASES[kind]["input"]} for kind in kinds if "input" in CASES[kind]}
    return fetch_events(FakeRpc(logs, inputs), 1, 100)








############################################################
# DecodeTests
############################################################

class DecodeTests(SimpleTestCase):

    def test_a_creation_decodes_into_request_reporter_and_text(self):
        case = CASES["question"]
        events = [e for e in map(decode_log, raw_logs("question")) if e is not None]
        self.assertEqual(sorted(e["kind"] for e in events), ["question", "reporter", "request"])
        by_kind = {e["kind"]: e for e in events}
        request = case["requests"][0]["request"]
        self.assertEqual((by_kind["request"]["request"], by_kind["reporter"]["request"]), (request, request))
        # the text names the condition, which a binary request has one of
        self.assertEqual(by_kind["question"]["condition_id"], v3_ids.request_condition(request))
        self.assertEqual((by_kind["question"]["block"], by_kind["question"]["time"]),
                         (by_kind["request"]["block"], by_kind["request"]["time"]))
        self.assertEqual(by_kind["reporter"]["reporter"], contracts.V3_QUESTION_REPORTER)
        self.assertEqual(by_kind["question"]["reporter"], contracts.V3_QUESTION_REPORTER)
        self.assertEqual((by_kind["request"]["tx"], by_kind["request"]["block"]), (case["tx"], case["block"]))
        self.assertEqual(by_kind["request"]["time"],
                         datetime.fromtimestamp(case["time"], timezone.utc).isoformat())
        self.assertTrue(by_kind["question"]["text"].startswith("{"))


    def test_a_resolution_and_its_prices_decode(self):
        price, resolved = EVENTS["resolution-price-up"]["logs"]
        event = decode_log(price)
        self.assertEqual(event["kind"], "price")
        self.assertEqual((event["open"], event["close"]),
                         (int(price["data"][2:66], 16), int(price["data"][66:130], 16)))
        self.assertGreater(event["close"], event["open"])
        event = decode_log(resolved)
        self.assertEqual((event["kind"], event["payouts"]), ("resolution", [1_000_000, 0]))
        self.assertEqual(event["condition_id"], resolved["topics"][1])
        self.assertEqual(event["block"], int(resolved["blockNumber"], 16))
        self.assertEqual(decode_log(EVENTS["resolution-price-down"]["logs"][1])["payouts"], [0, 1_000_000])


    def test_a_moved_condition_decodes_with_both_ids(self):
        log = raw_logs("legacy")[0]
        event = decode_log(log)
        self.assertEqual((event["kind"], event["condition_id"], event["ctf_condition_id"]),
                         ("migration", log["topics"][1], log["topics"][2]))


    def test_a_topic_from_another_emitter_is_not_decoded(self):
        resolved = EVENTS["resolution-price-up"]["logs"][1]
        self.assertIsNone(decode_log({**resolved, "address": contracts.V3_GROUPS}))
        self.assertIsNone(decode_log({**resolved, "address": contracts.CTF_CONTRACT}))
        self.assertIsNone(decode_log({**resolved, "removed": True}))


    def test_undecodable_data_is_dropped_not_raised(self):
        resolved = EVENTS["resolution-price-up"]["logs"][1]
        with self.assertLogs("polyscanner.ingest.discovery_v3", level="WARNING"):
            self.assertIsNone(decode_log({**resolved, "data": resolved["data"][:70]}))








############################################################
# FetchTests
############################################################

class FetchTests(SimpleTestCase):

    def test_one_call_asks_every_emitter_for_every_topic(self):
        rpc = FakeRpc(raw_logs("question"))
        fetch_events(rpc, 500, 599)
        self.assertEqual(rpc.asked, [(ADDRESSES, [TOPICS], 500, 599)])
        self.assertEqual(len(ADDRESSES), 6)
        self.assertEqual(len(TOPICS), 7)


    def test_a_price_request_gets_its_window_from_its_transaction(self):
        case = CASES["price-crypto-300"]
        rpc = FakeRpc(raw_logs("price-crypto-300"), {case["tx"]: {"input": case["input"]}})
        request, = [e for e in fetch_events(rpc, 1, 100) if e["kind"] == "request"]
        self.assertEqual(request["window"], ("ETH_USD_TWAP_60", 300, 1796379000))
        self.assertEqual(rpc.fetched, [case["tx"]])


    def test_a_question_request_costs_no_transaction(self):
        rpc = FakeRpc(raw_logs("question") + raw_logs("batch") + raw_logs("group"))
        events = fetch_events(rpc, 1, 100)
        self.assertEqual(rpc.fetched, [])
        self.assertTrue(all("window" not in e for e in events))


    def test_a_transaction_the_node_lacks_fails_the_step(self):
        rpc = FakeRpc(raw_logs("price-commodity"))
        with self.assertRaisesRegex(ValueError, "not on the node yet"):
            fetch_events(rpc, 1, 100)


    def test_a_log_without_its_time_gets_the_blocks(self):
        logs = [{k: v for k, v in log.items() if k != "blockTimestamp"} for log in raw_logs("question")]
        request, = [e for e in fetch_events(FakeRpc(logs), 1, 100) if e["kind"] == "request"]
        self.assertEqual(request["time"], datetime.fromtimestamp(1_796_290_000, timezone.utc).isoformat())








############################################################
# PayloadTests
############################################################

class PayloadTests(SimpleTestCase):

    def test_a_price_market_is_its_window(self):
        case = CASES["price-crypto-300"]
        payload = build_payload(events_of("price-crypto-300"))
        condition = v3_ids.request_condition(case["requests"][0]["request"])
        staged, = payload["conditions"]
        self.assertEqual((staged["condition_id"], staged["reporter"], staged["created_block"]),
                         (condition, contracts.V3_PRICE_REPORTER, case["block"]))
        self.assertEqual((staged["feed"], staged["window_seconds"], staged["window_start"]),
                         ("ETH_USD_TWAP_60", 300, "2026-12-04T10:10:00+00:00"))
        self.assertIsNone(staged["payout_numerators"])
        market, = payload["markets"]
        self.assertEqual((market["condition_id"], market["oracle"], market["may_create"], market["neg_risk"]),
                         (condition, contracts.V3_PRICE_REPORTER, True, False))
        self.assertEqual(market["question"], "ETH Up or Down, 2026-12-04 10:10–10:15 UTC")
        self.assertEqual([(t["token_id"], t["outcome"], t["outcome_index"], t["authoritative"])
                          for t in payload["tokens"]],
                         [(str(int(condition, 16)), "Up", 0, True), (str(int(condition, 16) + 1), "Down", 1, True)])
        self.assertEqual(payload["aliases"], [])


    def test_a_commodity_window_is_a_price_market_too(self):
        payload = build_payload(events_of("price-commodity"))
        self.assertEqual((payload["conditions"][0]["feed"], payload["conditions"][0]["window_seconds"]),
                         ("XAG_USD", 900))
        self.assertTrue(payload["markets"][0]["question"].startswith("XAG Up or Down, 2026-12-04 "))


    def test_a_question_market_takes_its_words_from_the_json(self):
        events = events_of("question")
        text = next(e["text"] for e in events if e["kind"] == "question")
        doc = json.loads(text)
        payload = build_payload(events)
        market, = payload["markets"]
        self.assertEqual((market["question"], market["description"]),
                         (doc["title"].strip(), doc["description"].strip()))
        self.assertEqual(market["gamma_id"], str(doc["integration_id"]))
        self.assertEqual(market["oracle"], contracts.V3_QUESTION_REPORTER)
        # the answer 1 pays outcome 0: its label comes first
        labels = dict((value, label) for value, label in doc["res_data"])
        self.assertEqual([t["outcome"] for t in payload["tokens"]], [labels[1], labels[0]])
        self.assertIsNone(payload["conditions"][0]["feed"])


    def test_a_bundle_makes_each_of_its_markets_with_the_text_it_carries(self):
        # five requests in one transaction, the text of the first
        case = CASES["batch"]
        payload = build_payload(events_of("batch"))
        self.assertEqual(payload["stats"]["markets"], 5)
        self.assertEqual(len({m["condition_id"] for m in payload["markets"]}), 5)
        self.assertEqual(len({t["token_id"] for t in payload["tokens"]}), 10)
        worded = [m["condition_id"] for m in payload["markets"] if m["question"]]
        self.assertEqual(worded, [v3_ids.request_condition(case["requests"][0]["request"])])
        self.assertEqual({m["created_block"] for m in payload["markets"]}, {case["block"]})
        plain = [t for t in payload["tokens"] if t["condition_id"] not in worded]
        self.assertEqual({(t["outcome"], t["outcome_index"], t["authoritative"]) for t in plain},
                         {("Yes", 0, False), ("No", 1, False)})


    def test_a_text_alone_makes_its_market_too(self):
        events = [e for e in events_of("question") if e["kind"] == "question"]
        payload = build_payload(events)
        market, = payload["markets"]
        self.assertEqual((market["oracle"], market["may_create"], market["created_block"]),
                         (contracts.V3_QUESTION_REPORTER, True, None))
        self.assertTrue(market["question"])
        self.assertEqual(payload["conditions"][0]["reporter"], contracts.V3_QUESTION_REPORTER)
        self.assertIsNone(payload["conditions"][0]["created_block"])
        self.assertTrue(all(t["authoritative"] for t in payload["tokens"]))


    def test_a_text_registered_by_someone_else_is_nobodys_market(self):
        events = [dict(e, reporter="0x" + "77" * 20) for e in events_of("question") if e["kind"] == "question"]
        self.assertEqual(build_payload(events)["markets"], [])


    def test_a_groups_request_makes_no_market_by_itself(self):
        events = [e for e in events_of("group") if e["kind"] != "question"]
        payload = build_payload(events)
        self.assertEqual((payload["stats"]["groups"], payload["markets"], payload["conditions"], payload["events"]),
                         (1, [], [], []))


    def test_a_request_nobody_answers_is_no_market(self):
        events = [e for e in events_of("question") if e["kind"] == "request"]
        with self.assertLogs("polyscanner.ingest.discovery_v3", level="WARNING"):
            payload = build_payload(events)
        self.assertEqual((payload["stats"]["unanswered"], payload["markets"]), (1, []))


    def test_a_price_market_without_a_window_is_still_a_market(self):
        events = events_of("price-crypto-900")
        for event in events:
            if event["kind"] == "request":
                event["window"] = None
        with self.assertLogs("polyscanner.ingest.discovery_v3", level="WARNING"):
            payload = build_payload(events)
        market, = payload["markets"]
        self.assertEqual((market["question"], payload["stats"]["windowless"]), (None, 1))
        self.assertEqual([t["outcome"] for t in payload["tokens"]], ["Up", "Down"])
        self.assertIsNone(payload["conditions"][0]["feed"])


    def test_moved_conditions_become_aliases_of_their_ctf_condition(self):
        logs = raw_logs("legacy")
        payload = build_payload(events_of("legacy"))
        self.assertEqual((payload["stats"]["migrations"], payload["markets"], payload["tokens"]), (3, [], []))
        self.assertEqual({(c["condition_id"], c["ctf_condition_id"]) for c in payload["conditions"]},
                         {(log["topics"][1], log["topics"][2]) for log in logs})
        expected = {(str(int(log["topics"][1], 16) + index), log["topics"][2], index)
                    for log in logs for index in (0, 1)}
        self.assertEqual({(a["token_id"], a["ctf_condition_id"], a["outcome_index"]) for a in payload["aliases"]},
                         expected)


    def test_a_resolution_and_its_prices_land_on_the_condition(self):
        for kind, payouts in (("resolution-price-up", [1, 0]), ("resolution-price-down", [0, 1])):
            price, resolved = EVENTS[kind]["logs"]
            payload = build_payload([decode_log(price), decode_log(resolved)])
            staged, = payload["conditions"]
            self.assertEqual((staged["condition_id"], staged["payout_numerators"]),
                             (resolved["topics"][1], payouts))
            self.assertEqual(staged["resolved_block"], int(resolved["blockNumber"], 16))
            self.assertEqual(Decimal(staged["open_price"]) * 10 ** 18, int(price["data"][2:66], 16))
            self.assertEqual(Decimal(staged["close_price"]) * 10 ** 18, int(price["data"][66:130], 16))
            self.assertIsNone(staged["reporter"])
            self.assertEqual(payload["markets"], [])


    def test_a_split_payout_keeps_its_proportion(self):
        resolved = decode_log(EVENTS["resolution-question"]["logs"][0])
        resolved["payouts"] = [500_000, 500_000]
        self.assertEqual(build_payload([resolved])["conditions"][0]["payout_numerators"], [1, 1])








############################################################
# WordsTests
############################################################

class WordsTests(SimpleTestCase):

    def test_the_label_of_answer_one_comes_first(self):
        parsed = question_text('{"title": " Over 2.5 goals? ", "description": "d", "integration": "polymarket", '
                               '"integration_id": 7555888, "res_data": [[0, "Under"], [1, "Over"], [0.5, "cancel"]]}')
        self.assertEqual(parsed, {"question": "Over 2.5 goals?", "description": "d", "outcomes": ["Over", "Under"],
                                  "gamma_id": "7555888"})


    def test_missing_parts_stay_unknown(self):
        parsed = question_text('{"title": "T", "res_data": [[1, "Yes"]], "integration": "other", '
                               '"integration_id": "9"}')
        self.assertEqual(parsed, {"question": "T", "description": None, "outcomes": None, "gamma_id": None})


    def test_text_that_is_no_json_object_is_all_unknown(self):
        nothing = {"question": None, "description": None, "outcomes": None, "gamma_id": None}
        for text in ("", "q: title: old style", "{broken", "[1, 2]", '"just a string"'):
            self.assertEqual(question_text(text), nothing, text)


    def test_a_window_reads_as_asset_date_and_minutes(self):
        self.assertEqual(window_title("BTC_USD_TWAP_60", 900, 1796379300),
                         "BTC Up or Down, 2026-12-04 10:15–10:30 UTC")
        self.assertEqual(window_title("XAU_USD", 3600, 1796338800),
                         "XAU Up or Down, 2026-12-03 23:00–2026-12-04 00:00 UTC")








############################################################
# WriteTests
############################################################
#
# V3DiscoveryStream.write against the database. `later`
# is what a later block says about the price market made in
# the fixture: its two prices and its resolution, as decoded
# events.
############################################################

class WriteTests(TestCase):

    def setUp(self):
        self.stream = V3DiscoveryStream()
        self.made = events_of("price-crypto-300")
        self.request = CASES["price-crypto-300"]["requests"][0]["request"]
        self.condition = v3_ids.request_condition(self.request)
        self.later = [
            {"kind": "price", "request": self.request, "open": 1_518_891_544_073_426_173_952,
             "close": 1_519_491_783_275_514_691_584},
            {"kind": "resolution", "condition_id": self.condition, "payouts": [1_000_000, 0], "block": 98_500_000,
             "time": "2026-12-04T10:15:27+00:00"},
        ]


    def write(self, events):
        with connection.cursor() as cur:
            return self.stream.write(cur, build_payload(events))


    def state(self):
        market = Market.objects.filter(condition_id=self.condition).first()
        staged = V3Condition.objects.filter(condition_id=self.condition).values(
            "reporter", "created_block", "feed", "window_seconds", "window_start", "open_price", "close_price",
            "payout_numerators", "resolved_block", "resolved_at").first()
        return {
            "market": market and (market.question, market.oracle, market.closed, market.source, market.created_block),
            "tokens": sorted(MarketToken.objects.filter(market=market).values_list(
                "token_id", "outcome", "outcome_index")),
            "resolution": list(MarketResolution.objects.filter(market=market).values_list(
                "payout_numerators", "winning_index", "resolved_block", "resolved_at", "source")),
            "staged": staged,
        }


    def test_a_market_made_in_v3_gets_its_row_and_two_tokens(self):
        self.assertGreater(self.write(self.made), 0)
        state = self.state()
        self.assertEqual(state["market"], ("ETH Up or Down, 2026-12-04 10:10–10:15 UTC", contracts.V3_PRICE_REPORTER,
                                           False, "chain", CASES["price-crypto-300"]["block"]))
        first = int(self.condition, 16)
        self.assertEqual(state["tokens"], [(Decimal(first), "Up", 0), (Decimal(first + 1), "Down", 1)])
        self.assertEqual(state["resolution"], [])
        self.assertEqual((state["staged"]["feed"], state["staged"]["window_seconds"]), ("ETH_USD_TWAP_60", 300))
        self.assertEqual(state["staged"]["window_start"], datetime(2026, 12, 4, 10, 10, tzinfo=timezone.utc))


    def test_its_resolution_closes_it_and_keeps_the_prices(self):
        self.write(self.made)
        self.assertGreater(self.write(self.later), 0)
        state = self.state()
        self.assertTrue(state["market"][2])
        self.assertEqual(state["resolution"],
                         [([1, 0], 0, 98_500_000, datetime(2026, 12, 4, 10, 15, 27, tzinfo=timezone.utc), "chain")])
        self.assertEqual(state["staged"]["open_price"], Decimal("1518.891544073426173952"))
        self.assertEqual(state["staged"]["close_price"], Decimal("1519.491783275514691584"))


    def test_the_order_the_facts_arrive_in_does_not_matter(self):
        self.write(self.made)
        self.write(self.later)
        forwards = self.state()
        for model in (MarketResolution, MarketToken, Market, V3Condition):
            model.objects.all().delete()

        # the resolution first: kept, with nothing in the catalog yet
        self.write(self.later)
        self.assertEqual((Market.objects.count(), MarketResolution.objects.count()), (0, 0))
        self.assertEqual(V3Condition.objects.get(condition_id=self.condition).payout_numerators, [1, 0])
        self.write(self.made)
        self.assertEqual(self.state(), forwards)

        # and everything in one step
        for model in (MarketResolution, MarketToken, Market, V3Condition):
            model.objects.all().delete()
        self.write(self.made + self.later)
        self.assertEqual(self.state(), forwards)


    def test_a_second_run_changes_nothing(self):
        self.write(self.made + self.later)
        before = self.state()
        self.assertEqual(self.write(self.made + self.later), 0)
        self.assertEqual(self.write(self.later), 0)
        self.assertEqual(self.write(self.made), 0)
        self.assertEqual(self.state(), before)


    def test_a_later_fact_never_blanks_an_earlier_one(self):
        self.write(self.made + self.later)
        self.write([self.later[1]])
        staged = self.state()["staged"]
        self.assertEqual((staged["feed"], staged["reporter"]), ("ETH_USD_TWAP_60", contracts.V3_PRICE_REPORTER))
        self.assertIsNotNone(staged["open_price"])


    def test_a_question_market_and_a_bundle_reach_the_catalog(self):
        self.write(events_of("question", "batch"))
        self.assertEqual(Market.objects.filter(oracle=contracts.V3_QUESTION_REPORTER).count(), 6)
        self.assertEqual(MarketToken.objects.count(), 12)
        # the bundle carried one text of its five
        self.assertEqual(Market.objects.filter(question__isnull=False).count(), 2)
        self.assertEqual(V3Condition.objects.filter(feed__isnull=True).count(), 6)


    def test_a_questions_text_may_come_before_or_after_its_request(self):
        events = events_of("question")
        request = [e for e in events if e["kind"] != "question"]
        text = [e for e in events if e["kind"] == "question"]
        condition = v3_ids.request_condition(CASES["question"]["requests"][0]["request"])

        def state():
            market = Market.objects.get(condition_id=condition)
            return ((market.question, market.description, market.gamma_id, market.oracle, market.created_block),
                    sorted(MarketToken.objects.filter(market=market).values_list("outcome_index", "outcome")),
                    V3Condition.objects.filter(condition_id=condition).values_list("reporter", "created_block")[0])

        self.write(events)
        together = state()
        self.assertTrue(all(together[0]))

        for first, second in ((request, text), (text, request)):
            for model in (MarketToken, Market, V3Condition):
                model.objects.all().delete()
            self.write(first)
            self.assertNotEqual(state(), together)
            self.assertGreater(self.write(second), 0)
            self.assertEqual(state(), together)
            self.assertEqual(self.write(first) + self.write(second), 0)


    def test_a_moved_condition_becomes_two_aliases_of_its_ctf_market(self):
        logs = raw_logs("legacy")
        condition, ctf_condition = logs[0]["topics"][1], logs[0]["topics"][2]
        market = Market.objects.create(condition_id=ctf_condition, source="chain", question="Moved?")
        MarketToken.objects.create(market=market, token_id=CTF_TOKEN, outcome="Yes", outcome_index=0)
        MarketToken.objects.create(market=market, token_id=CTF_TOKEN + 7, outcome="No", outcome_index=1)

        self.write(events_of("legacy"))
        first = int(condition, 16)
        # the other two moved conditions have no market here: no alias
        self.assertEqual(sorted(TokenAlias.objects.values_list("token_id", "market_id", "outcome_index")),
                         [(Decimal(first), market.id, 0), (Decimal(first + 1), market.id, 1)])
        self.assertEqual(V3Condition.objects.filter(ctf_condition_id__isnull=False).count(), 3)
        self.assertEqual((Market.objects.count(), MarketToken.objects.count()), (1, 2))

        # its V3 resolution is kept, and the catalog waits for the CTF's own
        self.assertGreater(self.write([{"kind": "resolution", "condition_id": condition, "payouts": [0, 1_000_000],
                                        "block": 98_500_001, "time": "2026-12-04T11:00:00+00:00"}]), 0)
        self.assertEqual((Market.objects.count(), MarketResolution.objects.count()), (1, 0))
        self.assertFalse(Market.objects.get(pk=market.pk).closed)
        self.assertEqual(V3Condition.objects.get(condition_id=condition).payout_numerators, [0, 1])
        self.assertEqual(self.write(events_of("legacy")), 0)


    def test_the_live_stream_writes_both_generations_in_one_step(self):
        case = CASES["price-crypto-300"]
        rpc = FakeRpc(raw_logs("price-crypto-300"), {case["tx"]: {"input": case["input"]}})
        stream = LiveDiscoveryStream()
        self.assertEqual(stream.name, "discovery")
        payload = stream.fetch(rpc, 1, 100)
        self.assertEqual(len(rpc.asked), 2)
        with connection.cursor() as cur:
            self.assertGreater(stream.write(cur, payload), 0)
        self.assertEqual(Market.objects.get().condition_id, self.condition)








############################################################
# GroupTests
############################################################
#
# A group of questions through all three layers. The group
# of the fixture is a football match made on 2026-12-04:
# its request and the text of its first question in one
# transaction, the other two questions' texts four and
# eight blocks later. The resolutions and the moved group
# are other groups' (a basketball margin, a neg-risk match
# of November).
############################################################

class GroupTests(TestCase):

    def setUp(self):
        self.stream = V3DiscoveryStream()
        self.logs = EVENTS["group-made"]["logs"]
        self.events = [decode_log(log) for log in self.logs]
        self.texts = [e for e in self.events if e["kind"] == "question"]
        self.conditions = [e["condition_id"] for e in self.texts]
        # the first question's condition and the group's id read the same
        self.group = self.conditions[0]


    def write(self, events):
        with connection.cursor() as cur:
            return self.stream.write(cur, build_payload(events))


    def catalog(self):
        return {
            "events": list(Event.objects.values_list("neg_risk_market_id", "title", "polymarket_id")),
            "markets": sorted(Market.objects.values_list(
                "condition_id", "question", "oracle", "neg_risk", "closed", "source", "created_block",
                "event__neg_risk_market_id")),
            "tokens": sorted(MarketToken.objects.values_list("token_id", "outcome", "outcome_index")),
            "staged": sorted(V3Condition.objects.values_list("condition_id", "reporter", "created_block")),
        }


    def test_three_texts_name_three_conditions_of_one_group(self):
        self.assertEqual(sorted(e["kind"] for e in self.events),
                         ["question", "question", "question", "reporter", "request"])
        self.assertEqual(len(set(self.conditions)), 3)
        self.assertEqual({v3_ids.condition_kind(c) for c in self.conditions}, {v3_ids.GROUP})
        self.assertEqual({v3_ids.group_of(c) for c in self.conditions}, {self.group})
        request, = [e for e in self.events if e["kind"] == "request"]
        self.assertEqual("0x" + request["request"] + "000000", self.group)
        self.assertIsNone(v3_ids.request_condition(request["request"]))
        # one transaction per question, the first with the request
        self.assertEqual([e["block"] - request["block"] for e in self.texts], [0, 4, 8])


    def test_each_question_is_a_market_of_the_groups_event(self):
        payload = build_payload(self.events)
        self.assertEqual({key: payload["stats"][key] for key in ("groups", "questions", "markets", "tokens")},
                         {"groups": 1, "questions": 3, "markets": 3, "tokens": 6})
        self.assertEqual(payload["events"],
                         [{"neg_risk_market_id": self.group, "title": None, "gamma_event_id": None}])
        for market, text in zip(payload["markets"], self.texts):
            doc = json.loads(text["text"])
            self.assertEqual((market["condition_id"], market["question"], market["gamma_id"]),
                             (text["condition_id"], doc["title"], str(doc["integration_id"])))
            self.assertEqual((market["oracle"], market["neg_risk"], market["neg_risk_market_id"]),
                             (contracts.V3_QUESTION_REPORTER, True, self.group))
            self.assertEqual(market["created_block"], text["block"])
        self.assertEqual(len({m["question"] for m in payload["markets"]}), 3)
        self.assertEqual([(t["outcome"], t["outcome_index"], t["authoritative"]) for t in payload["tokens"]],
                         [("Yes", 0, True), ("No", 1, True)] * 3)
        self.assertEqual([int(t["token_id"]) for t in payload["tokens"]],
                         [token for c in self.conditions for token in v3_ids.position_ids(c)])
        self.assertEqual([(c["condition_id"], c["reporter"], c["created_block"], c["created_at"])
                          for c in payload["conditions"]],
                         [(e["condition_id"], contracts.V3_QUESTION_REPORTER, e["block"], e["time"])
                          for e in self.texts])


    def test_the_catalog_gets_the_questions_under_one_untitled_event(self):
        self.assertGreater(self.write(self.events), 0)
        catalog = self.catalog()
        self.assertEqual(catalog["events"], [(self.group, None, None)])
        self.assertEqual([m[0] for m in catalog["markets"]], self.conditions)
        self.assertEqual({m[2:6] for m in catalog["markets"]},
                         {(contracts.V3_QUESTION_REPORTER, True, False, "chain")})
        self.assertEqual({m[7] for m in catalog["markets"]}, {self.group})
        self.assertEqual(len(catalog["tokens"]), 6)
        self.assertEqual(self.write(self.events), 0)
        self.assertEqual(self.catalog(), catalog)


    def test_the_questions_may_come_a_step_at_a_time_in_any_order(self):
        self.write(self.events)
        together = self.catalog()
        rest = [e for e in self.events if e["kind"] != "question"]
        for model in (MarketToken, Market, Event, V3Condition):
            model.objects.all().delete()

        self.write([self.texts[2]])
        self.assertEqual((Event.objects.count(), Market.objects.count(), MarketToken.objects.count()), (1, 1, 2))
        self.write([self.texts[1]])
        self.write(rest + [self.texts[0]])
        self.assertEqual(self.catalog(), together)
        self.assertEqual(Event.objects.count(), 1)


    def test_a_questions_resolution_comes_from_the_groups_contract(self):
        won, lost = EVENTS["group-resolved-yes"]["logs"][0], EVENTS["group-resolved-no"]["logs"][0]
        self.assertEqual({won["address"], lost["address"]}, {contracts.V3_GROUPS})
        self.assertEqual([decode_log(won)["payouts"], decode_log(lost)["payouts"]],
                         [[1_000_000, 0], [0, 1_000_000]])
        # the same words from the binary markets' contract are nobody's
        self.assertIsNone(decode_log({**won, "address": contracts.V3_CONDITIONS}))
        payload = build_payload([decode_log(won), decode_log(lost)])
        self.assertEqual(sorted((c["condition_id"], c["payout_numerators"]) for c in payload["conditions"]),
                         sorted([(won["topics"][1], [1, 0]), (lost["topics"][1], [0, 1])]))
        self.assertEqual((payload["markets"], payload["stats"]["resolutions"]), ([], 2))


    def test_a_resolution_closes_its_question_whichever_comes_first(self):
        resolved = {"kind": "resolution", "condition_id": self.conditions[1], "payouts": [1_000_000, 0],
                    "block": 98_460_000, "time": "2026-12-11T15:00:00+00:00"}
        for first, second in (([resolved], self.events), (self.events, [resolved])):
            for model in (MarketResolution, MarketToken, Market, Event, V3Condition):
                model.objects.all().delete()
            self.write(first)
            self.write(second)
            self.assertEqual(list(MarketResolution.objects.values_list(
                "market__condition_id", "payout_numerators", "winning_index", "resolved_block", "source")),
                [(self.conditions[1], [1, 0], 0, 98_460_000, "chain")])
            self.assertEqual(sorted(Market.objects.values_list("condition_id", "closed")),
                             sorted(zip(self.conditions, [False, True, False])))
            self.assertEqual(self.write(first) + self.write(second), 0)


    def test_a_moved_neg_risk_question_becomes_two_aliases_of_its_ctf_market(self):
        logs = EVENTS["group-moved"]["logs"]
        self.assertEqual({log["address"] for log in logs}, {contracts.V3_GROUPS})
        events = [decode_log(log) for log in logs]
        with self.assertNoLogs("polyscanner.ingest.discovery_v3", level="WARNING"):
            payload = build_payload(events)
        self.assertEqual((payload["stats"]["migrations"], payload["markets"], payload["events"]), (3, [], []))
        self.assertEqual({v3_ids.condition_kind(c["condition_id"]) for c in payload["conditions"]}, {v3_ids.GROUP})
        self.assertEqual(len(payload["aliases"]), 6)
        # the binary markets' contract cannot move a group's question
        self.assertIsNone(decode_log({**logs[0], "address": contracts.V3_CONDITIONS}))

        condition, ctf_condition = logs[0]["topics"][1], logs[0]["topics"][2]
        market = Market.objects.create(condition_id=ctf_condition, source="chain", neg_risk=True, question="Moved?")
        self.write(events)
        first = int(condition, 16)
        self.assertEqual(sorted(TokenAlias.objects.values_list("token_id", "market_id", "outcome_index")),
                         [(Decimal(first), market.id, 0), (Decimal(first + 1), market.id, 1)])
        self.assertEqual(V3Condition.objects.filter(ctf_condition_id__isnull=False).count(), 3)

        # its mirrored resolution is kept, the catalog waits for the CTF's own
        mirrored = [decode_log(log) for log in EVENTS["group-moved-resolved"]["logs"]]
        self.assertEqual([(e["kind"], e["condition_id"], e["payouts"]) for e in mirrored],
                         [("resolution", condition, [0, 1_000_000])])
        self.assertGreater(self.write(mirrored), 0)
        self.assertEqual((Market.objects.count(), MarketResolution.objects.count()), (1, 0))
        self.assertEqual(V3Condition.objects.get(condition_id=condition).payout_numerators, [0, 1])
        self.assertEqual(self.write(events) + self.write(mirrored), 0)


    def test_fills_of_a_question_are_attributed_by_its_tokens(self):
        self.write(self.events)
        rows = [decode_fill(log) for log in EVENTS["fills"]["logs"]]
        for row, token in zip(rows, v3_ids.position_ids(self.conditions[2])):
            row[COLUMNS.index("token_id")] = token
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")
            stream = FillsStream()
            self.assertEqual(stream.write(cur, rows), 2)
            cur.execute("SELECT condition_id, nonusdc_side FROM trades ORDER BY log_index")
            self.assertEqual(cur.fetchall(), [(self.conditions[2], "token1"), (self.conditions[2], "token2")])
        self.assertEqual(stream.unattributed, 0)








############################################################
# ParlayTests
############################################################
#
# A parlay through all three layers: kept with its legs,
# and nothing else. The two of the fixture were put together
# on 2026-12-03 and 12-04 — one of three positions of
# groups' questions, one of five binary positions and a
# group's.
############################################################

class ParlayTests(TestCase):

    def setUp(self):
        self.stream = V3DiscoveryStream()
        self.log = EVENTS["parlay-groups"]["logs"][0]
        self.event = decode_log(self.log)
        self.condition = self.log["topics"][1]


    def write(self, events):
        with connection.cursor() as cur:
            return self.stream.write(cur, build_payload(events))


    def test_a_parlay_decodes_with_its_legs_in_the_chains_order(self):
        words = [self.log["data"][2 + 64 * i:66 + 64 * i] for i in range(2, 5)]
        self.assertEqual((self.event["kind"], self.event["condition_id"]), ("parlay", self.condition))
        self.assertEqual(self.event["legs"], [str(int(word, 16)) for word in words])
        self.assertEqual(self.event["block"], int(self.log["blockNumber"], 16))
        self.assertEqual(v3_ids.condition_kind(self.condition), v3_ids.PARLAY)
        self.assertEqual([v3_ids.kind(int(leg)) for leg in self.event["legs"]], [v3_ids.GROUP] * 3)
        self.assertEqual(self.event["legs"], sorted(self.event["legs"], key=int))
        mixed = decode_log(EVENTS["parlay-mixed"]["logs"][0])
        self.assertEqual([v3_ids.kind(int(leg)) for leg in mixed["legs"]], [v3_ids.BINARY] * 5 + [v3_ids.GROUP])
        # nobody but the parlays' contract puts one together
        self.assertIsNone(decode_log({**self.log, "address": contracts.V3_GROUPS}))


    def test_a_parlay_is_a_condition_with_legs_and_no_market(self):
        payload = build_payload([self.event])
        staged, = payload["conditions"]
        self.assertEqual((staged["condition_id"], staged["legs"], staged["created_block"], staged["created_at"]),
                         (self.condition, self.event["legs"], self.event["block"], self.event["time"]))
        self.assertIsNone(staged["reporter"])
        self.assertEqual((payload["markets"], payload["tokens"], payload["events"], payload["aliases"]),
                         ([], [], [], []))
        self.assertEqual(payload["stats"]["parlays"], 1)


    def test_what_is_no_parlay_is_left_out(self):
        for wrong in (dict(self.event, condition_id=self.condition[:-2] + "01"),
                      dict(self.event, condition_id="0x01" + self.condition[4:]),
                      dict(self.event, legs=[])):
            self.assertEqual(build_payload([wrong])["conditions"], [])


    def test_a_leg_that_is_no_v3_position_is_logged_and_kept(self):
        odd = dict(self.event, legs=self.event["legs"][:2] + [str(CTF_TOKEN)])
        with self.assertLogs("polyscanner.ingest.discovery_v3", level="WARNING"):
            payload = build_payload([odd])
        self.assertEqual(payload["conditions"][0]["legs"], odd["legs"])


    def test_the_row_keeps_the_legs_and_the_catalog_gets_nothing(self):
        mixed = decode_log(EVENTS["parlay-mixed"]["logs"][0])
        self.assertEqual(self.write([self.event, mixed]), 2)
        self.assertEqual(sorted(V3Condition.objects.values_list("condition_id", "legs", "created_block")),
                         sorted([(self.condition, self.event["legs"], self.event["block"]),
                                 (mixed["condition_id"], mixed["legs"], mixed["block"])]))
        self.assertEqual((Market.objects.count(), MarketToken.objects.count(), Event.objects.count()), (0, 0, 0))
        self.assertEqual(self.write([self.event, mixed]), 0)


    def test_only_a_parlay_may_have_legs(self):
        for condition in ("0x01" + "4e" * 16 + "00" * 15, GROUP_TOKEN):
            condition = condition if isinstance(condition, str) else "0x" + format(condition, "064x")
            with self.assertRaises(IntegrityError), transaction.atomic():
                V3Condition.objects.create(condition_id=condition, legs=["1"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            V3Condition.objects.create(condition_id="0x04" + "4e" * 16 + "00" * 15)


    def test_its_fills_stay_without_a_market(self):
        self.write([self.event])
        rows = [decode_fill(log) for log in EVENTS["parlay-fills"]["logs"]]
        self.assertEqual({v3_ids.position(row[COLUMNS.index("token_id")])[0] for row in rows}, {self.condition})
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")
            stream = FillsStream()
            self.assertEqual(stream.write(cur, rows), 5)
            cur.execute("SELECT count(*), count(condition_id) FROM trades")
            self.assertEqual(cur.fetchone(), (5, 0))
        self.assertEqual(stream.unattributed, 5)








############################################################
# TokenTests
############################################################
#
# The token ids inside the database: the SQL tests of
# v3_ids against kind(), and real V3 fills attributed
# through a market's own tokens and through its aliases.
############################################################

class TokenTests(TestCase):

    def setUp(self):
        self.rows = [decode_fill(log) for log in EVENTS["fills"]["logs"]]
        # an hour old, whenever the test runs: attribute_pending
        # looks a week back
        for row in self.rows:
            row[COLUMNS.index("time")] = datetime.now(timezone.utc) - timedelta(hours=1)
        # the maker bought outcome 0 and the taker outcome 1: a
        # match that mints both positions of one market
        self.tokens = [row[COLUMNS.index("token_id")] for row in self.rows]
        (self.condition, first), (same, second) = map(v3_ids.binary_position, self.tokens)
        self.assertEqual((same, first, second), (self.condition, 0, 1))
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")


    def stored(self):
        with connection.cursor() as cur:
            cur.execute("SELECT condition_id, nonusdc_side, exchange, role, fee FROM trades ORDER BY log_index")
            return cur.fetchall()


    def test_a_real_match_decodes_as_two_rows_of_the_v3_exchange(self):
        exchange, role, fee, counterparty = (COLUMNS.index(c) for c in ("exchange", "role", "fee", "counterparty"))
        self.assertEqual([row[exchange] for row in self.rows], [5, 5])
        self.assertEqual([row[role] for row in self.rows], ["maker", "taker"])
        self.assertEqual(self.rows[1][counterparty], contracts.V3_EXCHANGE)
        self.assertEqual([row[fee] for row in self.rows], [0.0, 0.00099])
        self.assertEqual(self.tokens, v3_ids.position_ids(self.condition))


    def test_the_sql_tests_agree_with_kind(self):
        first = int(self.condition, 16)
        ids = [first, first + 1, first + 2, first + (1 << 8), first + (1 << 120), GROUP_TOKEN,
               GROUP_TOKEN + (1 << 24), GROUP_TOKEN + (3 << 248) - (2 << 248), CTF_TOKEN, 1, (1 << 248) - 1,
               int("01" + "ab" * 31, 16), int("02" + "cd" * 31, 16), (4 << 248) + 5]
        ids += [GROUP_TOKEN + 1, GROUP_TOKEN + 2, PARLAY_TOKEN, PARLAY_TOKEN - 1, PARLAY_TOKEN + 1,
                PARLAY_TOKEN + (1 << 16), int("03" + "ef" * 31, 16)]
        binary = v3_ids.BINARY_TOKEN_SQL.format(column="v.token")
        group = v3_ids.GROUP_TOKEN_SQL.format(column="v.token")
        parlay = v3_ids.PARLAY_TOKEN_SQL.format(column="v.token")
        seen = set()
        with connection.cursor() as cur:
            for token in ids:
                cur.execute(f"SELECT {binary}, {group}, {parlay} FROM (SELECT %s::numeric AS token) v", [str(token)])
                kind = v3_ids.kind(token)
                seen.add(kind)
                self.assertEqual(cur.fetchone(),
                                 (kind == v3_ids.BINARY, kind == v3_ids.GROUP, kind == v3_ids.PARLAY), hex(token))
        self.assertEqual(seen, {None, v3_ids.BINARY, v3_ids.GROUP, v3_ids.PARLAY})


    def test_fills_of_a_market_made_in_v3_are_attributed_by_its_own_tokens(self):
        market = Market.objects.create(condition_id=self.condition, source="chain")
        for index, token in enumerate(self.tokens):
            MarketToken.objects.create(market=market, token_id=token, outcome=["Up", "Down"][index],
                                       outcome_index=index)
        with connection.cursor() as cur:
            self.assertEqual(FillsStream().write(cur, self.rows), 2)
        self.assertEqual([row[:4] for row in self.stored()],
                         [(self.condition, "token1", 5, "maker"), (self.condition, "token2", 5, "taker")])


    def test_fills_of_a_moved_market_are_attributed_by_its_aliases(self):
        ctf_condition = "0x" + "c7" * 32
        market = Market.objects.create(condition_id=ctf_condition, source="chain")
        stream = FillsStream()
        with connection.cursor() as cur:
            stream.write(cur, self.rows)
        self.assertEqual((stream.unattributed, [row[0] for row in self.stored()]), (2, [None, None]))

        # the move is read later: the pending fills are patched
        for index, token in enumerate(self.tokens):
            TokenAlias.objects.create(token_id=token, market=market, outcome_index=index)
        with connection.cursor() as cur:
            self.assertEqual(attribute_pending(cur), 2)
            self.assertEqual(attribute_pending(cur), 0)
        self.assertEqual([row[:2] for row in self.stored()], [(ctf_condition, "token1"), (ctf_condition, "token2")])
