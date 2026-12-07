############################################################
#  [*] V3 discovery — the 2026 generation's markets
#
#  The markets of the V3 contracts (contracts.V3_*), read
#  from Polygon like the CTF's (ingest/discovery.py) — ONE
#  eth_getLogs per step — plus, for price markets, the input
#  of the transaction that made them:
#
#    oracle RequestInitialized   — a new request: a binary
#                                  market's, or a group's
#    oracle ReporterModuleAdded  — who will answer it: the
#                                  question reporter or the
#                                  price reporter
#    optimistic oracle
#      RequestRegistered         — a question's text, as JSON:
#                                  title, description, the
#                                  outcome labels, Gamma's
#                                  market id. It names the
#                                  question's condition
#    the creation call itself    — a price market's feed,
#                                  window length and start
#                                  (ingest/v3_requests.py);
#                                  no event carries them
#    MigrationConditionRegistered — a CTF condition moved to
#                                  V3: a binary one (the
#                                  conditions contract's) or
#                                  a neg-risk question (the
#                                  groups contract's)
#    ConditionResolved           — the payout vector, from
#                                  the contract of the
#                                  condition's kind
#    price reporter
#      RequestReported           — the two prices a window
#                                  was resolved with
#    parlays CombinatorialCondition-
#      Prepared                  — a new parlay and the
#                                  positions it is made of
#
#  What becomes of a condition depends on where it came from,
#  and its facts arrive in different blocks — which the
#  backfill reads in no order at all. So every fact goes to
#  the condition's V3Condition row first, and the catalog is
#  written from what the row then holds:
#
#    made in V3 (a request)   → a Market under the V3
#        condition id, oracle = the reporter's address,
#        with its two MarketToken rows; a question market
#        takes title, description, labels and Gamma id from
#        the JSON, a price market gets "Up" / "Down" and a
#        title spelled from its window. A question's JSON
#        is registered by its reporter, often in a later
#        transaction than the request (a bundle of five
#        requests carried the text of one): either event
#        makes the market and the other completes it. Its
#        resolution is written once the payouts and the
#        market are both there, whichever came first.
#    a question of a group    → a Market like a question
#        market's, made by its text alone: a group has one
#        request and as many conditions as questions, and
#        only the text's event says which of them exist (an
#        open-ended group is given more later). The texts
#        come one transaction after another, the first with
#        the request. The questions share an Event row under
#        the group's request id — untitled, the chain has no
#        words for the group — and are marked neg_risk, the
#        catalog's word for "one of a group's questions".
#    moved from the CTF       → the CTF market keeps its row
#        and its tokens; the two V3 positions become its
#        TokenAlias rows. Its resolution is the CTF's own
#        (the V3 contract redeems on the CTF in the same
#        transaction), so the V3 payouts are only kept.
#    a parlay                 → its V3Condition row with its
#        legs, and nothing else yet: it has no market, so
#        its fills stay without one.
#
#  A question's answer of 1 pays outcome 0 and an answer of
#  0 pays outcome 1 (138 of 138 resolutions sampled on
#  2026-12-03), so outcome 0 carries the label of the JSON's
#  value 1 — "Yes" before "No", as in the CTF catalog. A
#  price market pays outcome 0 when the close is above the
#  open.
#
#  Stream contract (ingest/segments.py): fetch is network
#  only, write is database only, inside the step
#  transaction, and idempotent — a range read twice changes
#  nothing the second time. The catalog statements are
#  discovery.py's own (DiscoveryStream.write), fed the same
#  payload shape.
############################################################


import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from math import gcd

from . import v3_ids
from .contracts import (
    TOPIC_V3_MIGRATED, TOPIC_V3_PARLAY, TOPIC_V3_PRICE_REPORTED, TOPIC_V3_QUESTION, TOPIC_V3_REPORTER,
    TOPIC_V3_REQUEST, TOPIC_V3_RESOLVED, V3_CONDITIONS, V3_GROUPS, V3_OPTIMISTIC_ORACLE, V3_ORACLE, V3_PARLAYS,
    V3_PRICE_REPORTER, V3_QUESTION_REPORTER,
)
from .discovery import YES_NO, DiscoveryStream, _abi_bytes, _abi_uints, _address, _decode_text, _hex32, _winning_index
from .discovery import _word
from .rpc import RangeTooLarge
from .v3_requests import initialized_requests, price_window

logger = logging.getLogger(__name__)

# One eth_getLogs: these emitters × these topics. Each topic
# counts from its own emitters only (_EMITTERS)
ADDRESSES = [V3_ORACLE, V3_OPTIMISTIC_ORACLE, V3_CONDITIONS, V3_GROUPS, V3_PARLAYS, V3_PRICE_REPORTER]

_EMITTERS = {
    TOPIC_V3_REQUEST: (V3_ORACLE,),
    TOPIC_V3_REPORTER: (V3_ORACLE,),
    TOPIC_V3_QUESTION: (V3_OPTIMISTIC_ORACLE,),
    TOPIC_V3_MIGRATED: (V3_CONDITIONS, V3_GROUPS),
    TOPIC_V3_RESOLVED: (V3_CONDITIONS, V3_GROUPS),
    TOPIC_V3_PRICE_REPORTED: (V3_PRICE_REPORTER,),
    TOPIC_V3_PARLAY: (V3_PARLAYS,),
}

TOPICS = list(_EMITTERS)

# The contract that holds the conditions of each kind: a
# resolution or a move counts only from the one its
# condition's kind belongs to
_HOLDERS = {v3_ids.BINARY: V3_CONDITIONS, v3_ids.GROUP: V3_GROUPS}

# The kinds of condition this module reads (v3_ids), as the
# live tail reports them in its heartbeat: the history is
# read again only for a tail that reads the same
# (plan_v3_history --reread)
KINDS = [v3_ids.BINARY, v3_ids.GROUP, v3_ids.PARLAY]

# The two outcomes of a price market, outcome 0 first
UP_DOWN = ["Up", "Down"]

# The price reporter's values carry 18 decimals
_PRICE_DECIMALS = 18

# A V3Condition row as the statements below pass it: every
# column a step may learn, None where it learned nothing
_CONDITION_COLUMNS = """
    condition_id text, reporter text, created_block bigint, created_at timestamptz, ctf_condition_id text,
    feed text, window_seconds integer, window_start timestamptz, open_price numeric, close_price numeric,
    payout_numerators jsonb, resolved_block bigint, resolved_at timestamptz, legs jsonb
"""

_CONDITION_FIELDS = [column.split()[0] for column in _CONDITION_COLUMNS.split(",")]








############################################################
# _UPSERT_CONDITIONS_SQL / _RESOLVED_SQL / _INSERT_ALIASES_SQL
############################################################
#
# The V3 statements of a step:
#
#   upsert   — each condition's row takes what the step
#              learned and keeps the rest (a NULL never
#              overwrites); rows that would not change are
#              skipped, so rowcount is real changes and a
#              re-run reports 0. In condition order: two
#              workers meeting the same conditions lock them
#              in one sequence.
#   resolved — of the step's conditions, the ones made in V3
#              by a request (a binary market, a group's
#              question) whose payouts are known: the
#              resolutions the catalog can take now
#   aliases  — a moved condition's two V3 positions, as
#              tokens of the market its CTF condition has
#
# Used by:
#   - V3DiscoveryStream.write (below)
############################################################

_UPSERT_CONDITIONS_SQL = f"""
    INSERT INTO polyscanner_v3condition AS c ({", ".join(_CONDITION_FIELDS)}, updated_at)
    SELECT {", ".join("v." + field for field in _CONDITION_FIELDS)}, now()
    FROM jsonb_to_recordset(%s::jsonb) AS v({_CONDITION_COLUMNS})
    ORDER BY v.condition_id
    ON CONFLICT (condition_id) DO UPDATE SET
        {", ".join(f"{field} = coalesce(EXCLUDED.{field}, c.{field})" for field in _CONDITION_FIELDS[1:])},
        updated_at = now()
    WHERE {" OR ".join(f"coalesce(EXCLUDED.{field}, c.{field}) IS DISTINCT FROM c.{field}"
                       for field in _CONDITION_FIELDS[1:])}
"""

_RESOLVED_SQL = """
    SELECT condition_id, payout_numerators, resolved_block, resolved_at
    FROM polyscanner_v3condition
    WHERE condition_id = ANY(%s)
      AND payout_numerators IS NOT NULL
      AND reporter IS NOT NULL
      AND ctf_condition_id IS NULL
    ORDER BY condition_id
"""

_INSERT_ALIASES_SQL = """
    INSERT INTO polyscanner_tokenalias (token_id, market_id, outcome_index)
    SELECT v.token_id, m.id, v.outcome_index
    FROM jsonb_to_recordset(%s::jsonb) AS v(token_id numeric, ctf_condition_id text, outcome_index smallint)
    JOIN polyscanner_market m ON m.condition_id = v.ctf_condition_id
    ORDER BY v.token_id
    ON CONFLICT (token_id) DO NOTHING
"""








############################################################
# _moment
############################################################
#
# A log's block time as an ISO string (what the JSON payload
# carries), from its blockTimestamp or else from `ts`; None
# when neither is known.
#
# Used by:
#   - decode_log (below)
############################################################

def _moment(log, ts):
    stamp = int(log["blockTimestamp"], 16) if log.get("blockTimestamp") else ts
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp is not None else None








############################################################
# decode_log
############################################################
#
# One raw log dict → one event dict with a "kind":
#
#   request     oracle RequestInitialized (its transaction,
#               block and time)
#   reporter    oracle ReporterModuleAdded (who answers)
#   question    optimistic oracle RequestRegistered (the
#               question's condition, its text, the reporter
#               that registered it, block and time)
#   migration   MigrationConditionRegistered (both ids)
#   resolution  ConditionResolved (payouts, time)
#   price       price reporter RequestReported (open, close)
#   parlay      parlays CombinatorialConditionPrepared (its
#               legs as decimal token ids, block and time)
#
# or None for reorg-removed logs, a topic from another
# emitter than its own, a move or a resolution from another
# contract than the one that holds its condition's kind,
# and undecodable data (logged — one bad log must not wedge
# a segment forever). A request is named by its 29 bytes as
# hex, a condition by the id the catalog keeps (v3_ids).
# `ts` is the block's unix timestamp when the log lacks
# blockTimestamp.
#
# Used by:
#   - fetch_events (below)
#   - tests/test_discovery_v3.py — fixtures from real logs
############################################################

def decode_log(log, ts=None):
    if log.get("removed") or not log["topics"]:
        return None
    topics = log["topics"]
    topic0 = topics[0].lower()
    emitter = log["address"].lower()
    if emitter not in _EMITTERS.get(topic0, ()):
        return None
    block = int(log["blockNumber"], 16)

    try:
        data = bytes.fromhex(log["data"][2:])

        if topic0 == TOPIC_V3_REQUEST:
            return {"kind": "request", "request": topics[1][2:60].lower(), "tx": log["transactionHash"],
                    "block": block, "time": _moment(log, ts)}

        if topic0 == TOPIC_V3_REPORTER:
            return {"kind": "reporter", "request": topics[1][2:60].lower(), "reporter": _address(topics[2])}

        if topic0 == TOPIC_V3_QUESTION:
            return {"kind": "question", "condition_id": _hex32(topics[1]), "reporter": _address(topics[2]),
                    "text": _decode_text(_abi_bytes(data, 0)), "block": block, "time": _moment(log, ts)}

        if topic0 in (TOPIC_V3_MIGRATED, TOPIC_V3_RESOLVED):
            condition = _hex32(topics[1])
            if _HOLDERS.get(v3_ids.condition_kind(condition)) != emitter:
                return None
            if topic0 == TOPIC_V3_MIGRATED:
                return {"kind": "migration", "condition_id": condition, "ctf_condition_id": _hex32(topics[2]),
                        "block": block}
            return {"kind": "resolution", "condition_id": condition, "payouts": _abi_uints(data, 0),
                    "block": block, "time": _moment(log, ts)}

        if topic0 == TOPIC_V3_PRICE_REPORTED:
            return {"kind": "price", "request": topics[1][2:60].lower(), "open": _word(data, 0),
                    "close": _word(data, 1)}

        if topic0 == TOPIC_V3_PARLAY:
            return {"kind": "parlay", "condition_id": _hex32(topics[1]),
                    "legs": [str(leg) for leg in _abi_uints(data, 0)], "block": block, "time": _moment(log, ts)}

    except (ValueError, IndexError, KeyError) as e:
        logger.warning("v3 discovery: undecodable log %s/%s: %s", log.get("transactionHash"), log.get("logIndex"), e)
    return None








############################################################
# fetch_v3_logs
############################################################
#
# Every V3 discovery log of [a, b] in ONE eth_getLogs
# (ADDRESSES × TOPICS); on a provider range refusal the
# window is halved recursively, like
# discovery.fetch_discovery_logs.
#
# Used by:
#   - fetch_events (below)
############################################################

def fetch_v3_logs(rpc, a, b):
    try:
        return rpc.get_logs(ADDRESSES, [TOPICS], a, b)
    except RangeTooLarge:
        if a == b:
            raise
        mid = (a + b) // 2
        return fetch_v3_logs(rpc, a, mid) + fetch_v3_logs(rpc, mid + 1, b)








############################################################
# fetch_events
############################################################
#
# The decoded V3 events of [a, b]. Block timestamps are
# fetched only when a log that needs one lacks
# blockTimestamp. Each request the price reporter will
# answer then gets its "window" — (feed, seconds, start) or
# None — from the input of the transaction that made it: one
# eth_getTransactionByHash per such transaction (a price
# market is made alone in its transaction, about two a
# minute in 2026-12). A transaction the node does not return
# fails the step rather than lose the window: the retry
# finds it.
#
# Used by:
#   - V3DiscoveryStream.fetch (below)
############################################################

def fetch_events(rpc, a, b):
    logs = fetch_v3_logs(rpc, a, b)
    dated = (TOPIC_V3_REQUEST, TOPIC_V3_RESOLVED, TOPIC_V3_QUESTION, TOPIC_V3_PARLAY)
    undated = {int(log["blockNumber"], 16) for log in logs
               if log["topics"] and log["topics"][0] in dated and not log.get("blockTimestamp")}
    stamps = rpc.block_timestamps(undated) if undated else {}

    events = []
    for log in logs:
        event = decode_log(log, stamps.get(int(log["blockNumber"], 16)))
        if event is not None:
            events.append(event)

    priced = {e["request"] for e in events if e["kind"] == "reporter" and e["reporter"] == V3_PRICE_REPORTER}
    windows = {}
    for tx in sorted({e["tx"] for e in events if e["kind"] == "request" and e["request"] in priced}):
        transaction = rpc.call("eth_getTransactionByHash", [tx])
        if transaction is None:
            raise ValueError(f"transaction {tx} of a price request is not on the node yet")
        for request in initialized_requests(transaction["input"]):
            for reporter, parameters in request["reporters"]:
                if reporter == V3_PRICE_REPORTER:
                    windows[request["request"]] = price_window(parameters)
    for event in events:
        if event["kind"] == "request" and event["request"] in priced:
            event["window"] = windows.get(event["request"])
    return events








############################################################
# question_text
############################################################
#
# A question's JSON → {question, description, outcomes,
# gamma_id}, each None when the text does not give it.
# outcomes is [label of answer 1, label of answer 0] — the
# order the outcomes pay in — and only when the JSON names
# both; gamma_id is the "polymarket" integration's id. Text
# that is not the JSON object is all None: the market is
# made without its words, not refused.
#
# Used by:
#   - build_payload (below)
#   - tests/test_discovery_v3.py
############################################################

def question_text(text):
    parsed = {"question": None, "description": None, "outcomes": None, "gamma_id": None}
    try:
        doc = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return parsed
    if not isinstance(doc, dict):
        return parsed

    for key, source in (("question", "title"), ("description", "description")):
        if isinstance(doc.get(source), str) and doc[source].strip():
            parsed[key] = doc[source].strip()

    labels = {}
    for pair in doc.get("res_data") if isinstance(doc.get("res_data"), list) else []:
        if isinstance(pair, list) and len(pair) == 2 and isinstance(pair[1], str) and pair[1].strip():
            labels[pair[0]] = pair[1].strip()[:255]
    if 1 in labels and 0 in labels:
        parsed["outcomes"] = [labels[1], labels[0]]

    if doc.get("integration") == "polymarket" and str(doc.get("integration_id") or "").strip():
        parsed["gamma_id"] = str(doc["integration_id"]).strip()[:32]
    return parsed








############################################################
# window_title
############################################################
#
# The words of a price market, which the chain does not
# have: the feed's asset, "Up or Down", and the window in
# UTC — its date, its first and its last minute. The asset
# is the feed's name up to its first underscore.
#
# Used by:
#   - build_payload (below)
############################################################

def window_title(feed, seconds, start):
    opens = datetime.fromtimestamp(start, timezone.utc)
    closes = datetime.fromtimestamp(start + seconds, timezone.utc)
    until = f"{closes:%H:%M}" if closes.date() == opens.date() else f"{closes:%Y-%m-%d %H:%M}"
    return f"{feed.split('_')[0]} Up or Down, {opens:%Y-%m-%d %H:%M}–{until} UTC"








############################################################
# _condition / _reduced
############################################################
#
# A V3Condition record with every column unknown, for a
# step to fill in; and a payout vector divided by its
# greatest common divisor — the chain reports millionths,
# the catalog keeps the CTF's small numbers ([1, 0]).
#
# Used by:
#   - build_payload (below)
############################################################

def _condition(conditions, condition_id):
    if condition_id not in conditions:
        conditions[condition_id] = dict.fromkeys(_CONDITION_FIELDS)
        conditions[condition_id]["condition_id"] = condition_id
    return conditions[condition_id]


def _reduced(payouts):
    divisor = gcd(*payouts) if payouts else 0
    return [p // divisor for p in payouts] if divisor else list(payouts)








############################################################
# build_payload
############################################################
#
# Decoded events of one step → the write payload:
#
#   conditions  one V3Condition record per condition the
#               step says anything about (None = "this step
#               did not learn it")
#   markets     the catalog records of the markets the step
#               makes or completes, in
#               discovery.build_payload's shape
#   tokens      their two positions each, labelled
#   events      one record per group a question of the step
#               belongs to — untitled, the group's request
#               id as its key
#   aliases     the two V3 positions of every condition the
#               step saw moved from the CTF, with the CTF
#               condition they are tokens of
#   stats       counters for the step log
#
# A binary market comes from its request (with the reporter
# the same transaction names) or from its question's text
# (the question reporter registered it, so the reporter is
# known there too); a step holding both folds them into one
# record. The request brings the block it was made in and,
# for a price market, the window; the text brings the words
# and the labels. What a record lacks stays None and is
# left alone by the catalog's merge, so the later event
# fills it in.
#
# A group's question comes from its text alone, which is
# also when it was made: the group's request says nothing
# of the questions it will hold.
#
# A moved binary condition whose V3 id is not the one its
# CTF id gives (v3_ids.migrated_condition) is taken as the
# chain says and logged. A parlay is kept with its legs as
# the chain lists them; one made of something that is no V3
# position is logged and kept too.
#
# Pure (no I/O) — the tests drive it with fixture logs.
#
# Used by:
#   - V3DiscoveryStream.fetch (below)
#   - tests/test_discovery_v3.py
############################################################

def build_payload(events):
    # STEP 1: index the step's events — requests and who
    # answers them by request, texts by condition
    # ===================================================
    requests, reporters, texts = {}, {}, {}
    for e in events:
        if e["kind"] == "request":
            requests[e["request"]] = e
        elif e["kind"] == "reporter":
            reporters[e["request"]] = e["reporter"]
        elif e["kind"] == "question" and e["reporter"] == V3_QUESTION_REPORTER:
            texts[e["condition_id"]] = e

    conditions, records, aliases, groups = {}, {}, [], set()
    stats = {"requests": len(requests), "texts": len(texts), "groups": 0, "questions": 0, "unanswered": 0,
             "windowless": 0, "migrations": 0, "resolutions": 0, "prices": 0, "parlays": 0}

    def record_of(condition, reporter):
        if condition not in records:
            records[condition] = {
                "condition_id": condition, "may_create": True, "question_id": None, "oracle": reporter,
                "outcome_slot_count": 2, "created_block": None, "question": None, "description": None,
                "outcomes": None, "fallback_outcomes": YES_NO, "neg_risk": False, "neg_risk_market_id": None,
                "gamma_id": None, "closed": None,
            }
        return records[condition]


    # STEP 2: the markets the requests make — the block, and
    # a price market's window. A group's request makes none.
    # ======================================================
    for request, e in sorted(requests.items()):
        condition = v3_ids.request_condition(request)
        if condition is None:
            stats["groups"] += 1
            continue
        reporter = reporters.get(request)
        if reporter is None:
            stats["unanswered"] += 1
            logger.warning("v3 discovery: request %s names no reporter in its step", request)
            continue

        staged = _condition(conditions, condition)
        staged.update(reporter=reporter, created_block=e["block"], created_at=e["time"])
        record = record_of(condition, reporter)
        record["created_block"] = e["block"]
        if reporter == V3_PRICE_REPORTER:
            record["outcomes"] = UP_DOWN
            window = e.get("window")
            if window is None:
                stats["windowless"] += 1
                logger.warning("v3 discovery: price request %s without a readable window (tx %s)", request, e["tx"])
            else:
                feed, seconds, start = window
                staged.update(feed=feed, window_seconds=seconds,
                              window_start=datetime.fromtimestamp(start, timezone.utc).isoformat())
                record["question"] = window_title(feed, seconds, start)


    # STEP 3: the markets the questions' texts make or
    # complete — the words and the labels; a group's
    # question whole, with its group
    # ================================================
    for condition, e in sorted(texts.items()):
        kind = v3_ids.condition_kind(condition)
        if kind not in _HOLDERS:
            continue
        staged = _condition(conditions, condition)
        staged["reporter"] = V3_QUESTION_REPORTER
        record = record_of(condition, V3_QUESTION_REPORTER)
        parsed = question_text(e["text"])
        record.update({key: parsed[key] for key in ("question", "description", "gamma_id")})
        record["outcomes"] = parsed["outcomes"]
        if kind == v3_ids.GROUP:
            stats["questions"] += 1
            staged.update(created_block=e["block"], created_at=e["time"])
            record.update(created_block=e["block"], neg_risk=True, neg_risk_market_id=v3_ids.group_of(condition))
            groups.add(record["neg_risk_market_id"])

    markets = [records[condition] for condition in sorted(records)]
    tokens = []
    for record in markets:
        labels = record["outcomes"] or record["fallback_outcomes"]
        for index, token in enumerate(v3_ids.position_ids(record["condition_id"])):
            tokens.append({"token_id": str(token), "condition_id": record["condition_id"], "outcome": labels[index],
                           "outcome_index": index, "authoritative": record["outcomes"] is not None})


    # STEP 4: what the step says about conditions made
    # elsewhere or earlier — moved, resolved, priced — and
    # the parlays it saw put together
    # ====================================================
    for e in events:
        if e["kind"] == "migration":
            stats["migrations"] += 1
            if (v3_ids.condition_kind(e["condition_id"]) == v3_ids.BINARY
                    and v3_ids.migrated_condition(e["ctf_condition_id"]) != e["condition_id"]):
                logger.warning("v3 discovery: moved condition %s is not the low half of %s",
                               e["condition_id"], e["ctf_condition_id"])
            _condition(conditions, e["condition_id"])["ctf_condition_id"] = e["ctf_condition_id"]
            for index, token in enumerate(v3_ids.position_ids(e["condition_id"])):
                aliases.append({"token_id": str(token), "ctf_condition_id": e["ctf_condition_id"],
                                "outcome_index": index})

        elif e["kind"] == "resolution":
            if len(e["payouts"]) != 2:
                continue
            stats["resolutions"] += 1
            _condition(conditions, e["condition_id"]).update(
                payout_numerators=_reduced(e["payouts"]), resolved_block=e["block"], resolved_at=e["time"])

        elif e["kind"] == "price":
            condition = v3_ids.request_condition(e["request"])
            if condition is None:
                continue
            stats["prices"] += 1
            _condition(conditions, condition).update(
                open_price=str(Decimal(e["open"]).scaleb(-_PRICE_DECIMALS)),
                close_price=str(Decimal(e["close"]).scaleb(-_PRICE_DECIMALS)))

        elif e["kind"] == "parlay":
            if v3_ids.condition_kind(e["condition_id"]) != v3_ids.PARLAY or not e["legs"]:
                continue
            stats["parlays"] += 1
            if any(v3_ids.kind(int(leg)) not in _HOLDERS for leg in e["legs"]):
                logger.warning("v3 discovery: parlay %s has a leg that is no binary or group position",
                               e["condition_id"])
            _condition(conditions, e["condition_id"]).update(
                legs=e["legs"], created_block=e["block"], created_at=e["time"])

    stats.update(markets=len(markets), tokens=len(tokens), aliases=len(aliases), conditions=len(conditions))
    return {
        "conditions": sorted(conditions.values(), key=lambda c: c["condition_id"]),
        "markets": markets,
        "tokens": tokens,
        "events": [{"neg_risk_market_id": group, "title": None, "gamma_event_id": None} for group in sorted(groups)],
        "aliases": sorted(aliases, key=lambda a: a["token_id"]),
        "stats": stats,
    }








############################################################
# V3DiscoveryStream
############################################################
#
# The "discovery_v3" stream for segments.run_step — V3's
# history, before the live tail read it. fetch is one
# eth_getLogs, the price requests' transactions and pure
# decoding; write keeps the step's facts and then writes
# what the catalog can take, through discovery.py's
# statements.
#
# Used by:
#   - backfill management command — STREAMS["discovery_v3"]
#   - LiveDiscoveryStream (below) — the live tail's V3 half
############################################################

class V3DiscoveryStream:
    name = "discovery_v3"


    def __init__(self):
        self.catalog = DiscoveryStream()


    def fetch(self, rpc, a, b):
        return build_payload(fetch_events(rpc, a, b))






    ############################################################
    # V3DiscoveryStream.write
    ############################################################
    #
    # Database only, inside the step transaction. Returns the
    # rows changed.
    ############################################################

    def write(self, cur, payload):
        raw = getattr(cur, "cursor", cur)
        rows = 0


        # STEP 1: every fact of the step onto its condition's row
        # =======================================================
        if payload["conditions"]:
            raw.execute(_UPSERT_CONDITIONS_SQL, [json.dumps(payload["conditions"])])
            rows += raw.rowcount


        # STEP 2: the resolutions those rows now allow — a market
        # made here or earlier whose payouts are known, whichever
        # of the two this step brought. Each also closes its market.
        # =============================================================
        resolutions, closed = [], []
        if payload["conditions"]:
            raw.execute(_RESOLVED_SQL, [[c["condition_id"] for c in payload["conditions"]]])
            for condition, payouts, block, moment in raw.fetchall():
                payouts = payouts if isinstance(payouts, list) else json.loads(payouts)
                resolutions.append({"condition_id": condition, "payout_numerators": payouts,
                                    "winning_index": _winning_index(payouts), "resolved_block": block,
                                    "resolved_at": moment.isoformat() if moment is not None else None})
                closed.append({"condition_id": condition, "may_create": False, "neg_risk_market_id": None,
                               "closed": True})


        # STEP 3: the catalog — the groups' events, the markets
        # the step makes or completes and their tokens, the markets
        # a resolution closes, the resolutions (discovery.py's
        # statements)
        # ===========================================================
        made = {m["condition_id"] for m in payload["markets"]}
        resolved = {c["condition_id"] for c in closed}
        for record in payload["markets"]:
            if record["condition_id"] in resolved:
                record["closed"] = True
        rows += self.catalog.write(cur, {
            "markets": payload["markets"] + [c for c in closed if c["condition_id"] not in made],
            "tokens": payload["tokens"],
            "resolutions": resolutions,
            "events": payload["events"],
        })


        # STEP 4: a moved condition's V3 positions onto its CTF market
        # ============================================================
        if payload["aliases"]:
            raw.execute(_INSERT_ALIASES_SQL, [json.dumps(payload["aliases"])])
            rows += raw.rowcount

        return rows








############################################################
# LiveDiscoveryStream
############################################################
#
# The live tail's "discovery" stream since V3: the CTF's
# events and V3's, one step, one transaction — so the live
# tail has one cursor for both and a market of either
# generation is in the catalog before its fills are read
# (segments.fills_live_limit). Reading V3's events a second
# time over a range the history stream also covers changes
# nothing, so the two may overlap.
#
# Used by:
#   - ingest_live command — the live tail
############################################################

class LiveDiscoveryStream:
    name = "discovery"


    def __init__(self):
        self.ctf = DiscoveryStream()
        self.v3 = V3DiscoveryStream()


    def fetch(self, rpc, a, b):
        return {"ctf": self.ctf.fetch(rpc, a, b), "v3": self.v3.fetch(rpc, a, b)}


    def write(self, cur, payload):
        return self.ctf.write(cur, payload["ctf"]) + self.v3.write(cur, payload["v3"])
