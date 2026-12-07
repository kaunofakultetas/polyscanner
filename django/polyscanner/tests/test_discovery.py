############################################################
#  [*] Discovery stream tests — ids, ancillary text, events
#
#  fixtures/discovery_positions.json — catalog markets
#    (condition_id → token1/token2), two per (year,
#    neg_risk) 2020-2026: the position-id math must
#    reproduce every one
#  fixtures/discovery_logs.json — REAL Polygon logs grouped
#    by case (a UMA market's preparation, a neg-risk
#    question and group, a crypto Up/Down market,
#    resolutions, a third-party condition, a forked CTF,
#    exchange registrations), each paired with its
#    markets.parquet row where the catalog has one — the
#    catalog is the independent oracle for text, labels,
#    tokens and payouts
#
#  Pure SimpleTestCases — no database, no network.
############################################################


import json
from pathlib import Path

from django.test import SimpleTestCase
from eth_utils import keccak

from polyscanner.ingest import discovery
from polyscanner.ingest.ancillary import parse_neg_risk_market, parse_neg_risk_question, parse_uma
from polyscanner.ingest.ctf_ids import NEG_RISK_WCOL, USDC_E, condition_id, position_ids

_FIXTURES = Path(__file__).parent / "fixtures"
POSITIONS = json.loads((_FIXTURES / "discovery_positions.json").read_text())["vectors"]
CASES = json.loads((_FIXTURES / "discovery_logs.json").read_text())["cases"]

THIRD_PARTY_ORACLE = "0x29ae8827af7fec3660aa76c1ee4f6bc84e46c590"

# A 2024 UMA adapter v2 text (0x6a9d…, block 53,200,0xx),
# from before the " market_id: " field existed — shortened
# description, structure verbatim
UMA_2024_TEXT = (
    'q: title: Will Adam Neumann buy back WeWork in February?, description: This market will resolve '
    'to "Yes" if Adam Neumann or a company owned by Adam Neumann acquires WeWork between February 5 '
    'and February 29, 2024, 11:59 PM ET. Otherwise, this market will resolve to "No".\n\n res_data: '
    'p1: 0, p2: 1, p3: 0.5. Where p1 corresponds to No, p2 to Yes, p3 to unknown/50-50. Updates made '
    'by the question creator via the bulletin board at 0x6A9D222616C90FcA5754cd1333cFD9b7fb6a4F74 as '
    'described by https://polygonscan.com/tx/0xa14f01b115c4913624fc3f508f960f4dea252758e73c28f5f07f8e19d7bca066 '
    'should be considered.,initializer:91430cad2d3975766499717fa0d66a78d814e5c5'
)








############################################################
# _events / _payload / _event / _record / _tokens / _token_ids
############################################################
#
# Fixture plumbing: the decoded events of the named cases,
# build_payload over them, the first event of a kind, the
# payload's market record for one condition, its token rows
# as (token_id, outcome, authoritative) tuples, and its
# token ids in outcome order (token1 first, like the
# catalog's).
#
# Used by:
#   - the test classes below
############################################################

def _events(*names):
    return [e for name in names for e in map(discovery.decode_log, CASES[name]["logs"]) if e is not None]


def _payload(*names):
    return discovery.build_payload(_events(*names))


def _event(name, kind):
    return next(e for e in _events(name) if e["kind"] == kind)


def _record(payload, condition):
    return next(m for m in payload["markets"] if m["condition_id"] == condition)


def _tokens(payload, condition):
    return [(t["token_id"], t["outcome"], t["authoritative"]) for t in payload["tokens"] if t["condition_id"] == condition]


def _token_ids(payload, condition):
    return [t["token_id"] for t in sorted(payload["tokens"], key=lambda t: t["outcome_index"])
            if t["condition_id"] == condition]








############################################################
# TopicHashTests
############################################################
#
# The literal topic constants must equal keccak(signature),
# and every address must be lowercase — raw logs are
# compared as strings.
############################################################

class TopicHashTests(SimpleTestCase):

    def test_discovery_topics_match_signatures(self):
        signatures = {
            discovery.TOPIC_CONDITION_PREPARATION: "ConditionPreparation(bytes32,address,bytes32,uint256)",
            discovery.TOPIC_CONDITION_RESOLUTION: "ConditionResolution(bytes32,address,bytes32,uint256,uint256[])",
            discovery.TOPIC_QUESTION_INITIALIZED:
                "QuestionInitialized(bytes32,uint256,address,bytes,address,uint256,uint256)",
            discovery.TOPIC_MARKET_PREPARED: "MarketPrepared(bytes32,address,uint256,bytes)",
            discovery.TOPIC_QUESTION_PREPARED: "QuestionPrepared(bytes32,bytes32,uint256,bytes)",
            discovery.TOPIC_TOKEN_REGISTERED: "TokenRegistered(uint256,uint256,bytes32)",
        }
        for topic, signature in signatures.items():
            self.assertEqual(topic, "0x" + keccak(text=signature).hex(), signature)
        self.assertEqual(set(discovery.TOPICS), set(signatures))


    def test_addresses_are_lowercase(self):
        for address in [*discovery.ADDRESSES, *discovery.POLYMARKET_ORACLES, USDC_E, NEG_RISK_WCOL]:
            self.assertEqual(address, address.lower())








############################################################
# PositionIdTests
############################################################
#
# The off-chain CTHelpers port against the catalog: every
# vector's token1/token2 from its condition id and the
# market type's collateral.
############################################################

class PositionIdTests(SimpleTestCase):

    def test_catalog_vectors(self):
        for v in POSITIONS:
            with self.subTest(condition=v["condition_id"][:14], year=v["year"], neg_risk=v["neg_risk"]):
                collateral = NEG_RISK_WCOL if v["neg_risk"] else USDC_E
                self.assertEqual(position_ids(v["condition_id"], collateral), [int(v["token1"]), int(v["token2"])])


    def test_vectors_span_years_and_both_collaterals(self):
        self.assertGreaterEqual(len({v["year"] for v in POSITIONS}), 6)
        self.assertEqual({v["neg_risk"] for v in POSITIONS}, {True, False})


    def test_collateral_changes_every_id(self):
        v = next(v for v in POSITIONS if not v["neg_risk"])
        wrong = position_ids(v["condition_id"], NEG_RISK_WCOL)
        self.assertFalse({int(v["token1"]), int(v["token2"])} & set(wrong))


    def test_condition_id_reproduces_preparations(self):
        preps = [e for name in CASES for e in _events(name) if e["kind"] == "prep"]
        self.assertGreaterEqual(len(preps), 5)
        for e in preps:
            with self.subTest(condition=e["condition_id"][:14]):
                self.assertEqual(condition_id(e["oracle"], e["question_id"], e["outcome_slot_count"]), e["condition_id"])








############################################################
# AncillaryTests
############################################################
#
# Text parsing against the catalog's question / answers /
# Gamma ids for the same markets.
############################################################

class AncillaryTests(SimpleTestCase):

    def test_uma_text_with_labels(self):
        catalog = CASES["uma_labels"]["catalog"]
        parsed = parse_uma(_event("uma_labels", "question")["text"])
        self.assertEqual(parsed["question"], catalog["question"])
        self.assertEqual(parsed["outcomes"], catalog["answers"])
        self.assertEqual(parsed["gamma_market_id"], catalog["gamma_id"])
        self.assertTrue(parsed["description"].startswith("In the upcoming match"))
        self.assertNotIn("res_data", parsed["description"])
        self.assertNotIn("market_id", parsed["description"])


    def test_uma_text_yes_no(self):
        catalog = CASES["uma_yes_no"]["catalog"]
        parsed = parse_uma(_event("uma_yes_no", "question")["text"])
        self.assertEqual(parsed["question"], catalog["question"])
        self.assertEqual(parsed["outcomes"], ["Yes", "No"])
        self.assertEqual(parsed["gamma_market_id"], catalog["gamma_id"])


    def test_uma_text_before_market_id_field(self):
        parsed = parse_uma(UMA_2024_TEXT)
        self.assertEqual(parsed["question"], "Will Adam Neumann buy back WeWork in February?")
        self.assertTrue(parsed["description"].endswith('this market will resolve to "No".'))
        self.assertEqual(parsed["outcomes"], ["Yes", "No"])
        self.assertEqual(parsed["gamma_market_id"], "")


    def test_neg_risk_question_text(self):
        catalog = CASES["nr_question"]["catalog"]
        parsed = parse_neg_risk_question(_event("nr_question", "nr_question")["text"])
        self.assertEqual(parsed["question"], catalog["question"])
        self.assertEqual(parsed["gamma_market_id"], catalog["gamma_id"])
        self.assertTrue(parsed["description"])
        self.assertNotIn(", id: ", parsed["description"][-20:])


    def test_neg_risk_market_text(self):
        parsed = parse_neg_risk_market(_event("nr_group", "nr_market")["text"])
        self.assertTrue(parsed["title"])
        self.assertNotIn("description:", parsed["title"])
        self.assertTrue(parsed["gamma_event_id"].isdigit())


    def test_unstructured_text_degrades(self):
        parsed = parse_uma("free\x00form text")
        self.assertEqual(parsed, {"question": "freeform text", "description": "", "outcomes": None, "gamma_market_id": ""})
        self.assertEqual(parse_neg_risk_question("")["question"], "")








############################################################
# DecodeLogTests
############################################################
#
# decode_log on the raw fixture logs: the right kind per
# log, exact fields, and the logs it must ignore.
############################################################

class DecodeLogTests(SimpleTestCase):

    def test_case_kinds(self):
        expected = {
            "uma_labels": {"prep", "question"},
            "nr_question": {"prep", "nr_question"},
            "nr_group": {"prep", "nr_question", "nr_market", "question"},
            "crypto_prep": {"prep"},
            "res_uma": {"resolution"},
            "crypto_prep_registration": {"registration"},
            "foreign_ctf": {"nr_question"},
        }
        for name, kinds in expected.items():
            with self.subTest(case=name):
                self.assertEqual({e["kind"] for e in _events(name)}, kinds)


    def test_preparation_fields(self):
        e = _event("uma_labels", "prep")
        self.assertEqual(e["oracle"], "0x65070be91477460d8a7aeeb94ef92fe056c2f2a7")
        self.assertEqual(e["outcome_slot_count"], 2)
        self.assertEqual(e["block"], 85_197_009)
        self.assertEqual(len(e["condition_id"]), 66)
        self.assertEqual(_event("uma_labels", "question")["question_id"], e["question_id"])


    def test_resolution_payouts_match_catalog(self):
        for name in ("res_uma", "res_nr", "res_crypto"):
            with self.subTest(case=name):
                e = _event(name, "resolution")
                self.assertEqual(e["payouts"], CASES[name]["catalog"]["resolution"])
                self.assertTrue(e["time"].startswith("2026-"))
        self.assertEqual(_event("res_split", "resolution")["payouts"], [1, 1])


    def test_registration_fields(self):
        e = _event("nr_question_registration", "registration")
        self.assertEqual(e["exchange"], "0xc5d563a36ae78145c45a50134d48a1215220f80a")
        self.assertEqual(e["token_ids"], {int(t) for t in CASES["nr_question_registration"]["catalog"]["tokens"]})


    def test_foreign_ctf_and_removed_logs_are_ignored(self):
        foreign = [l for l in CASES["foreign_ctf"]["logs"] if l["topics"][0] == discovery.TOPIC_CONDITION_PREPARATION]
        self.assertEqual(len(foreign), 1)
        self.assertIsNone(discovery.decode_log(foreign[0]))
        log = CASES["uma_labels"]["logs"][0]
        self.assertIsNone(discovery.decode_log({**log, "removed": True}))


    def test_undecodable_data_is_skipped(self):
        log = next(l for l in CASES["uma_labels"]["logs"] if l["topics"][0] == discovery.TOPIC_QUESTION_INITIALIZED)
        with self.assertLogs("polyscanner.ingest.discovery", "WARNING"):
            self.assertIsNone(discovery.decode_log({**log, "data": log["data"][:200]}))


    def test_timestamp_fallback(self):
        log = next(
            {k: v for k, v in l.items() if k != "blockTimestamp"} for l in CASES["res_uma"]["logs"]
            if l["topics"][0] == discovery.TOPIC_CONDITION_RESOLUTION
        )
        self.assertEqual(discovery.decode_log(log, ts=1_700_000_000)["time"], "2023-11-14T22:13:20+00:00")








############################################################
# BuildPayloadTests
############################################################
#
# The write payload per case: which conditions may create a
# market, their chain columns, labels and token ids (equal
# to the catalog's), resolutions and the neg-risk groups'
# events.
############################################################

class BuildPayloadTests(SimpleTestCase):

    def test_uma_market(self):
        payload, catalog = _payload("uma_labels"), CASES["uma_labels"]["catalog"]
        prep = _event("uma_labels", "prep")
        record = _record(payload, prep["condition_id"])
        self.assertTrue(record["may_create"])
        self.assertEqual(record["question"], catalog["question"])
        self.assertEqual(record["outcomes"], catalog["answers"])
        self.assertEqual(record["gamma_id"], catalog["gamma_id"])
        self.assertEqual(record["created_block"], prep["block"])
        self.assertFalse(record["neg_risk"])
        self.assertIsNone(record["neg_risk_market_id"])
        self.assertEqual(_token_ids(payload, prep["condition_id"]), catalog["tokens"])
        self.assertEqual(_tokens(payload, prep["condition_id"]),
                         sorted(zip(catalog["tokens"], catalog["answers"], [True, True])))
        self.assertEqual(payload["events"], [])


    def test_neg_risk_question(self):
        payload, catalog = _payload("nr_question"), CASES["nr_question"]["catalog"]
        question = _event("nr_question", "nr_question")
        record = _record(payload, _event("nr_question", "prep")["condition_id"])
        self.assertTrue(record["neg_risk"])
        self.assertEqual(record["neg_risk_market_id"], question["market_id"])
        self.assertEqual(record["neg_risk_market_id"][:-2], question["question_id"][:-2])
        self.assertEqual(record["question"], catalog["question"])
        self.assertEqual(record["outcomes"], ["Yes", "No"])
        self.assertEqual(_token_ids(payload, record["condition_id"]), catalog["tokens"])
        # the step holds no MarketPrepared: the group's event goes out untitled
        self.assertEqual(payload["events"],
                         [{"neg_risk_market_id": question["market_id"], "title": None, "gamma_event_id": None}])


    def test_neg_risk_group_event(self):
        payload = _payload("nr_group")
        group = _event("nr_group", "nr_market")
        record = _record(payload, _event("nr_group", "prep")["condition_id"])
        self.assertEqual(record["neg_risk_market_id"], group["market_id"])
        info = parse_neg_risk_market(group["text"])
        self.assertTrue(info["title"] and info["gamma_event_id"].isdigit())
        self.assertEqual(payload["events"], [{"neg_risk_market_id": group["market_id"], **info}])
        # the neg-risk UMA adapter's own QuestionInitialized (request id) matches no condition
        self.assertEqual(len(payload["markets"]), 1)


    def test_crypto_market_has_no_text(self):
        payload, catalog = _payload("crypto_prep"), CASES["crypto_prep"]["catalog"]
        record = payload["markets"][0]
        self.assertIsNone(record["question"])
        self.assertEqual(record["outcomes"], ["Up", "Down"])
        self.assertEqual(_token_ids(payload, record["condition_id"]), catalog["tokens"])
        self.assertEqual(payload["events"], [])


    def test_preparation_and_registration_agree(self):
        payload, catalog = _payload("crypto_prep", "crypto_prep_registration"), CASES["crypto_prep"]["catalog"]
        self.assertEqual(len(payload["markets"]), 1)
        self.assertEqual(payload["stats"]["unmatched_registrations"], 0)
        self.assertEqual(_token_ids(payload, payload["markets"][0]["condition_id"]), catalog["tokens"])
        self.assertTrue(all(t["authoritative"] for t in payload["tokens"]))


    def test_registration_alone_creates_a_market(self):
        for name in ("crypto_prep_registration", "nr_question_registration"):
            with self.subTest(case=name):
                payload, catalog = _payload(name), CASES[name]["catalog"]
                record = payload["markets"][0]
                self.assertTrue(record["may_create"])
                self.assertEqual(record["neg_risk"], catalog["neg_risk"])
                self.assertIsNone(record["oracle"])
                self.assertEqual(_token_ids(payload, record["condition_id"]), catalog["tokens"])
                self.assertFalse(any(t["authoritative"] for t in payload["tokens"]))


    def test_unmatched_registration_is_dropped(self):
        events = _events("crypto_prep_registration")
        for e in events:
            e["token_ids"] = {1, 2}
        with self.assertLogs("polyscanner.ingest.discovery", "WARNING"):
            payload = discovery.build_payload(events)
        self.assertEqual(payload["stats"]["unmatched_registrations"], 1)
        self.assertFalse(payload["markets"][0]["may_create"])
        self.assertEqual(payload["tokens"], [])


    def test_resolution_before_preparation_creates_a_minimal_market(self):
        payload, catalog = _payload("res_crypto"), CASES["res_crypto"]["catalog"]
        record = payload["markets"][0]
        self.assertTrue(record["may_create"])
        self.assertTrue(record["closed"])
        self.assertIsNone(record["question"])
        self.assertIsNone(record["outcomes"])
        self.assertIsNone(record["created_block"])
        self.assertEqual(record["fallback_outcomes"], ["Up", "Down"])
        self.assertEqual(_token_ids(payload, record["condition_id"]), catalog["tokens"])
        self.assertEqual(payload["resolutions"][0]["payout_numerators"], catalog["resolution"])
        self.assertEqual(payload["resolutions"][0]["winning_index"], catalog["resolution"].index(1))


    def test_neg_risk_resolution_derives_the_group(self):
        payload, catalog = _payload("res_nr"), CASES["res_nr"]["catalog"]
        record = payload["markets"][0]
        self.assertTrue(record["neg_risk"])
        self.assertEqual(record["neg_risk_market_id"], record["question_id"][:-2] + "00")
        self.assertEqual(_token_ids(payload, record["condition_id"]), catalog["tokens"])
        self.assertEqual(payload["events"],
                         [{"neg_risk_market_id": record["neg_risk_market_id"], "title": None, "gamma_event_id": None}])


    def test_split_resolution_has_no_winner(self):
        payload = _payload("res_split")
        self.assertEqual(payload["resolutions"][0]["payout_numerators"], [1, 1])
        self.assertIsNone(payload["resolutions"][0]["winning_index"])


    def test_third_party_conditions_are_never_created(self):
        payload = _payload("third_party_prep", "third_party_res")
        self.assertEqual(payload["stats"]["skipped_oracles"], {THIRD_PARTY_ORACLE: 1})
        self.assertTrue(payload["markets"])
        self.assertFalse(any(m["may_create"] for m in payload["markets"]))
        self.assertEqual(payload["tokens"], [])
        # the resolution row still travels — write applies it only to an existing market
        self.assertEqual(len(payload["resolutions"]), 1)
