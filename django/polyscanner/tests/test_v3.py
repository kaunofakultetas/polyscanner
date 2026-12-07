############################################################
#  [*] V3 tests — ids and creation calls of the 2026 contracts
#
#  fixtures/v3_requests.json holds REAL transactions captured
#  from Polygon on 2026-12-03, one of every way a V3 market
#  comes to be: a price market on a crypto feed (5 and 15
#  minutes) and on a commodity feed, a question market, a
#  group of questions, a bundle of five requests, and three
#  CTF conditions moved over. Each carries the transaction's
#  input, the logs of the V3 contracts, and — under
#  "requests" — eth_abi's reading of every initializeRequest
#  call at capture time: the independent reference for the
#  decoder written out in ingest/v3_requests.py.
#
#  The constants are held to their signatures, the ids to
#  the layout real events show, and the decoder to bytes a
#  stranger could send: the selector by chance, an input cut
#  short, offsets that point nowhere.
#
#  Pure SimpleTestCases — no database, no network.
############################################################


import json
from pathlib import Path

from django.test import SimpleTestCase
from eth_utils import keccak

from polyscanner.ingest import contracts, v3_ids
from polyscanner.ingest.fills import COLUMNS, decode_fill
from polyscanner.ingest.v3_requests import SELECTOR, initialized_requests, price_window

FIXTURES = Path(__file__).parent / "fixtures"
CASES = {case["kind"]: case for case in json.loads((FIXTURES / "v3_requests.json").read_text())}
TAPE = json.loads((FIXTURES / "fills_vs_tape.json").read_text())

# Two positions of one question in a group and the two of a
# parlay, as fills on the V3 exchange carried them on
# 2026-12-03
GROUP_QUESTION = "0202b10b8d0063e356f20bb06224775def000b0000000000000000000000050"
GROUP_TOKENS = [int(GROUP_QUESTION + outcome, 16) for outcome in "01"]
PARLAY = "03dbfcdd8fd6e1e17e9a9838cde71338d200000000000000000000000000000"
PARLAY_TOKENS = [int(PARLAY + outcome, 16) for outcome in "01"]








############################################################
# ConstantTests
############################################################
#
# Every V3 topic and the creation call's selector must be
# the keccak hash of the signature the comments name — the
# names came from a signature database, this is the proof
# they are the right ones.
############################################################

class ConstantTests(SimpleTestCase):

    def test_topics_match_their_signatures(self):
        signatures = {
            contracts.TOPIC_V3_REQUEST:
                "RequestInitialized(bytes29,address,uint256,uint256,uint16,uint8,address,uint32,address)",
            contracts.TOPIC_V3_REPORTER: "ReporterModuleAdded(bytes29,address)",
            contracts.TOPIC_V3_QUESTION: "RequestRegistered(bytes32,address,bytes32,bytes,uint64,uint64)",
            contracts.TOPIC_V3_PRICE_REPORTED: "RequestReported(bytes29,bytes32,int192,int192,uint256)",
            contracts.TOPIC_V3_RESOLVED: "ConditionResolved(bytes31,uint256[])",
            contracts.TOPIC_V3_MIGRATED: "MigrationConditionRegistered(bytes31,bytes32)",
            contracts.TOPIC_V3_PARLAY: "CombinatorialConditionPrepared(bytes31,uint256[])",
        }
        for topic, signature in signatures.items():
            self.assertEqual(topic, "0x" + keccak(text=signature).hex(), signature)


    def test_the_selector_is_the_creation_calls(self):
        signature = ("initializeRequest((bytes29,uint8,address,uint16,(address,bytes)[],uint16,(address,bytes)[],"
                     "uint16,address,bytes,uint32,address))")
        self.assertEqual(SELECTOR, keccak(text=signature)[:4])


    def test_addresses_are_lowercase_and_distinct(self):
        addresses = [value for name, value in vars(contracts).items()
                     if name.startswith("V3_") and isinstance(value, str)]
        self.assertEqual(len(addresses), 9)
        self.assertEqual(len(set(addresses)), 9)
        for address in addresses:
            self.assertRegex(address, "^0x[0-9a-f]{40}$")


    def test_the_fixture_logs_come_from_those_contracts(self):
        known = {contracts.V3_ORACLE, contracts.V3_QUESTION_REPORTER, contracts.V3_PRICE_REPORTER,
                 contracts.V3_OPTIMISTIC_ORACLE, contracts.V3_CONDITIONS}
        for case in CASES.values():
            self.assertTrue(case["logs"])
            self.assertLessEqual({log["address"] for log in case["logs"]}, known)








############################################################
# IdTests
############################################################
#
# The ids against real ones: a binary market's request, its
# condition as the catalog keeps it and its two positions; a
# group's question — its positions, its condition and the
# group it belongs to; a parlay's two positions; CTF
# position ids, which are no V3 ids; and the rule that gives
# a moved binary CTF condition its V3 id.
############################################################

class IdTests(SimpleTestCase):

    def test_a_binary_request_has_one_condition_and_two_positions(self):
        request = CASES["price-crypto-300"]["requests"][0]["request"]
        condition = v3_ids.request_condition(request)
        self.assertEqual(condition, "0x" + request + "000000")
        self.assertEqual(len(condition), 66)
        first, second = v3_ids.position_ids(condition)
        self.assertEqual((first, second - first), (int(condition, 16), 1))
        self.assertEqual([v3_ids.kind(first), v3_ids.kind(second)], [v3_ids.BINARY, v3_ids.BINARY])
        self.assertEqual(v3_ids.binary_position(first), (condition, 0))
        self.assertEqual(v3_ids.binary_position(second), (condition, 1))


    def test_a_request_id_reads_the_same_from_a_topic(self):
        case = CASES["question"]
        topic = next(log["topics"][1] for log in case["logs"] if log["topics"][0] == contracts.TOPIC_V3_REQUEST)
        self.assertEqual(v3_ids.request_condition(topic), v3_ids.request_condition(case["requests"][0]["request"]))


    def test_a_groups_question_has_its_condition_its_positions_and_its_group(self):
        condition = "0x" + GROUP_QUESTION + "0"
        self.assertEqual([v3_ids.kind(token) for token in GROUP_TOKENS], [v3_ids.GROUP, v3_ids.GROUP])
        self.assertEqual([v3_ids.position(token) for token in GROUP_TOKENS], [(condition, 0), (condition, 1)])
        self.assertEqual([v3_ids.binary_position(token) for token in GROUP_TOKENS], [None, None])
        self.assertEqual(v3_ids.position_ids(condition), GROUP_TOKENS)
        self.assertEqual(v3_ids.condition_kind(condition), v3_ids.GROUP)
        # eleven questions under one request: the group's id ends where the index begins
        self.assertEqual(v3_ids.group_of(condition), condition[:60] + "000000")
        self.assertEqual(v3_ids.group_of(condition[:60] + "000a00"), v3_ids.group_of(condition))
        self.assertNotEqual(condition[:60] + "000000", condition)
        # a group's request has no one condition to give
        self.assertIsNone(v3_ids.request_condition(CASES["group"]["requests"][0]["request"]))
        self.assertIsNone(v3_ids.request_condition(condition[2:60]))


    def test_a_parlay_has_two_positions_and_no_group(self):
        condition = "0x" + PARLAY + "0"
        self.assertEqual([v3_ids.kind(token) for token in PARLAY_TOKENS], [v3_ids.PARLAY, v3_ids.PARLAY])
        self.assertEqual([v3_ids.position(token) for token in PARLAY_TOKENS], [(condition, 0), (condition, 1)])
        self.assertEqual([v3_ids.binary_position(token) for token in PARLAY_TOKENS], [None, None])
        self.assertEqual(v3_ids.condition_kind(condition), v3_ids.PARLAY)
        self.assertIsNone(v3_ids.group_of(condition))
        self.assertIsNone(v3_ids.request_condition(condition[2:60]))


    def test_a_condition_is_a_position_with_nothing_in_its_last_byte(self):
        for token in (GROUP_TOKENS[1], PARLAY_TOKENS[1]):
            self.assertIsNotNone(v3_ids.kind(token))
            self.assertIsNone(v3_ids.condition_kind("0x" + format(token, "064x")))
            self.assertIsNone(v3_ids.kind(token + 1))
        self.assertIsNone(v3_ids.condition_kind("0x" + "5a" * 32))
        self.assertIsNone(v3_ids.group_of("0x" + "5a" * 32))
        # ten zero bytes after a group's count, fourteen after a parlay's key
        self.assertIsNone(v3_ids.kind(GROUP_TOKENS[0] + (1 << 24)))
        self.assertIsNone(v3_ids.kind(PARLAY_TOKENS[0] + (1 << 16)))


    def test_a_ctf_position_id_is_no_v3_id(self):
        token = COLUMNS.index("token_id")
        tokens = {decode_fill(case["log"])[token] for case in TAPE}
        self.assertGreater(len(tokens), 3)
        for token_id in tokens:
            self.assertIsNone(v3_ids.kind(token_id))
            self.assertIsNone(v3_ids.position(token_id))
            self.assertIsNone(v3_ids.binary_position(token_id))


    def test_a_binary_id_with_anything_between_key_and_outcome_is_refused(self):
        condition = v3_ids.request_condition(CASES["price-commodity"]["requests"][0]["request"])
        first = int(condition, 16)
        self.assertIsNone(v3_ids.kind(first + 2))
        self.assertIsNone(v3_ids.kind(first + (1 << 8)))
        self.assertIsNone(v3_ids.kind(first + (1 << 100)))
        self.assertIsNone(v3_ids.request_condition(condition[:36] + "01" + condition[38:60]))


    def test_a_moved_ctf_condition_keeps_its_low_half(self):
        logs = [log for log in CASES["legacy"]["logs"] if log["topics"][0] == contracts.TOPIC_V3_MIGRATED]
        self.assertEqual(len(logs), 3)
        for log in logs:
            condition, ctf_condition = log["topics"][1], log["topics"][2]
            self.assertEqual(v3_ids.migrated_condition(ctf_condition), condition)
            self.assertEqual(v3_ids.kind(int(condition, 16)), v3_ids.BINARY)








############################################################
# RequestTests
############################################################
#
# The creation calls: every fixture transaction decoded and
# held against eth_abi's reading and against the oracle's
# own events; the price reporter's parameters; and inputs
# that are not what they seem.
############################################################

class RequestTests(SimpleTestCase):

    def expected(self, case):
        return [{**request, "reporters": [(address, bytes.fromhex(data)) for address, data in request["reporters"]]}
                for request in case["requests"]]


    def test_every_call_decodes_as_eth_abi_read_it(self):
        decoded = 0
        for kind, case in CASES.items():
            if kind == "legacy":
                continue
            self.assertEqual(initialized_requests(case["input"]), self.expected(case), kind)
            decoded += len(case["requests"])
        self.assertEqual(decoded, 10)


    def test_the_calls_are_the_requests_the_oracle_announced(self):
        for kind, case in CASES.items():
            if kind == "legacy":
                continue
            announced = [log["topics"][1][2:60] for log in case["logs"]
                         if log["address"] == contracts.V3_ORACLE and log["topics"][0] == contracts.TOPIC_V3_REQUEST]
            self.assertEqual([request["request"] for request in initialized_requests(case["input"])], announced, kind)


    def test_a_bundle_holds_its_five_requests_in_order(self):
        requests = initialized_requests(CASES["batch"]["input"])
        self.assertEqual(len(requests), 5)
        self.assertEqual(len({request["request"] for request in requests}), 5)
        self.assertEqual({request["kind"] for request in requests}, {v3_ids.BINARY})


    def test_who_holds_the_conditions_and_who_answers(self):
        price = initialized_requests(CASES["price-crypto-300"]["input"])[0]
        self.assertEqual((price["kind"], price["conditions"]), (v3_ids.BINARY, contracts.V3_CONDITIONS))
        self.assertEqual([address for address, _data in price["reporters"]], [contracts.V3_PRICE_REPORTER])
        question = initialized_requests(CASES["question"]["input"])[0]
        self.assertEqual(question["reporters"], [(contracts.V3_QUESTION_REPORTER, b"")])
        group = initialized_requests(CASES["group"]["input"])[0]
        self.assertEqual((group["kind"], group["conditions"]), (2, contracts.V3_GROUPS))
        self.assertEqual(len({price["resolver"], question["resolver"], group["resolver"]}), 1)


    def test_a_price_market_names_its_feed_length_and_start(self):
        windows = {}
        for kind in ("price-crypto-300", "price-crypto-900", "price-commodity"):
            case = CASES[kind]
            (_reporter, data), = initialized_requests(case["input"])[0]["reporters"]
            feed, seconds, start = windows[kind] = price_window(data)
            # made a day ahead of its window, on the window's grid
            self.assertEqual(start % seconds, 0)
            self.assertTrue(86_000 < start - case["time"] < 86_800, kind)
        self.assertEqual(windows, {
            "price-crypto-300": ("ETH_USD_TWAP_60", 300, 1796379000),
            "price-crypto-900": ("SOL_USD_TWAP_60", 900, 1796379300),
            "price-commodity": ("XAG_USD", 900, 1796379300),
        })


    def test_parameters_of_another_shape_are_no_window(self):
        (_reporter, data), = initialized_requests(CASES["price-commodity"]["input"])[0]["reporters"]
        self.assertIsNone(price_window(b""))
        self.assertIsNone(price_window(data[:64]))
        self.assertIsNone(price_window(data + bytes(32)))
        self.assertIsNone(price_window(bytes(32) + data[32:]))
        self.assertIsNone(price_window(b"\xff" * 32 + data[32:]))
        self.assertIsNone(price_window(data[:32] + bytes(32) + data[64:]))
        self.assertIsNone(price_window(data[:64] + bytes(32)))


    def test_an_input_without_the_call_holds_no_request(self):
        self.assertEqual(initialized_requests("0x"), [])
        self.assertEqual(initialized_requests("0x765e827f" + "00" * 400), [])


    def test_the_selector_by_chance_is_not_a_request(self):
        chance = "0x" + "11" * 40 + SELECTOR.hex() + "ff" * 500
        self.assertEqual(initialized_requests(chance), [])
        nowhere = "0x" + SELECTOR.hex() + (10 ** 9).to_bytes(32, "big").hex() + "00" * 64
        self.assertEqual(initialized_requests(nowhere), [])


    def test_an_input_cut_short_loses_only_the_call_it_cut(self):
        case = CASES["batch"]
        whole = initialized_requests(case["input"])
        last = bytes.fromhex(case["input"][2:]).rfind(SELECTOR)
        cut = initialized_requests(case["input"][:2 + 2 * (last + 200)])
        self.assertEqual(cut, whole[:4])
