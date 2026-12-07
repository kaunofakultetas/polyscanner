############################################################
#  [*] Discovery stream — markets and resolutions from chain
#
#  Gamma's API is unreachable from this network, so new
#  markets and their resolutions are read from Polygon —
#  ONE eth_getLogs per step (address list × topic0 list):
#
#    CTF ConditionPreparation   — a new condition: id,
#                                 oracle, questionId, slots
#    CTF ConditionResolution    — its payout vector
#    UMA QuestionInitialized    — ancillary text: question,
#                                 description, outcome labels,
#                                 Gamma market id
#    NegRisk QuestionPrepared   — a neg-risk question's text,
#                                 group (marketId) and index
#    NegRisk MarketPrepared     — the group's title / Gamma
#                                 event id (→ its Event row)
#    V1 exchange TokenRegistered — "Polymarket lists this
#                                 condition", with both ids
#
#  Only conditions of POLYMARKET_ORACLES become markets (the
#  same CTF serves third parties: 0x29ae…, 0x38c0…, 0xec1b…
#  prepare conditions no Polymarket exchange ever lists), plus
#  any condition a Polymarket exchange registers — the net for
#  markets prepared before the scanned range or by an adapter
#  missing from the list. The V2 exchanges register nothing,
#  so ingest/listing.py builds that registration from a fill
#  instead (a trade on the token proves the listing). Token
#  ids come from ctf_ids (USDC.e for standard markets,
#  WrappedCollateral for neg-risk).
#
#  Stream contract (ingest/segments.py): fetch(rpc, a, b) is
#  network-only and returns a payload of plain records;
#  write(cur, payload) is database-only inside the step
#  transaction, returns the catalog rows it changed, and is
#  idempotent — a re-run of a range changes nothing. Upserts
#  key on condition_id / token_id / market / neg-risk group;
#  a source='gamma' market keeps every Gamma field, only its
#  empty chain columns get filled. Segments run out of
#  order: a resolution seen before its preparation creates a
#  minimal source='chain' market that the preparation
#  completes, and a neg-risk question seen before its
#  group's MarketPrepared creates the group's event, which
#  the MarketPrepared later titles.
############################################################


import json
import logging
from datetime import datetime, timezone

from .ancillary import clean_text, parse_neg_risk_market, parse_neg_risk_question, parse_uma
from .contracts import CTF_CONTRACT, CTF_EXCHANGES, V1_NEGRISK_EXCHANGE, V2_NEGRISK_EXCHANGE
from .ctf_ids import NEG_RISK_WCOL, USDC_E, collection_ids, position_id, position_ids
from .rpc import RangeTooLarge

logger = logging.getLogger(__name__)

# Polymarket's condition oracles, tallied from CTF
# ConditionPreparation in sampled windows (blocks 4M →
# 94.5M) and checked against the parquet catalog: every
# sampled condition of these is a catalog market (bar
# unlisted neg-risk placeholders), none of the other
# oracles' is.
#   UMA adapters     — standard markets, text in
#                      QuestionInitialized (0x6a9d… is the
#                      2024 generation, still resolving)
#   NegRiskAdapter   — neg-risk questions, text in
#                      QuestionPrepared
#   crypto resolver  — the "<Coin> Up or Down" 5m/15m series;
#                      no text on chain at all
#   price resolver   — "Up or Down" windows on a non-crypto
#                      price: an ERC-4337 smart account (code
#                      since 2026-06-11, markets traded since
#                      2026-10, ~230 a day) whose creator
#                      account prepares each 15-minute slot's
#                      markets (two, four at some hours) a day
#                      ahead; no text on chain. Found
#                      2026-11-05 behind 437k unattributed
#                      fills, with the neg-risk questions
#                      ingest/listing.py lists
UMA_ADAPTERS = {
    "0x65070be91477460d8a7aeeb94ef92fe056c2f2a7",
    "0x6a9d222616c90fca5754cd1333cfd9b7fb6a4f74",
}
NEG_RISK_ADAPTER = "0xd91e80cf2e7be2e162c6513ced06f1dd0da35296"
CRYPTO_ORACLE = "0x58e1745bedda7312c4cddb72618923da1b90efde"
PRICE_ORACLE = "0x8c7c1a80d8347cc6315dbe8f1271a5ad8c5ea73c"

POLYMARKET_ORACLES = UMA_ADAPTERS | {NEG_RISK_ADAPTER, CRYPTO_ORACLE, PRICE_ORACLE}

# Outcome labels when the chain text has none: index 0 =
# answer1. Every crypto-resolver market in the catalog is
# Up/Down; the price resolver's outcome 0 wins when gold
# rises over the window (Tether Gold's 15-minute move agreed
# on 14 of 16 resolved slots, no crypto coin above chance),
# so its markets are Up/Down too; everything else follows
# Polymarket's Yes/No.
YES_NO = ["Yes", "No"]
DEFAULT_OUTCOMES = {CRYPTO_ORACLE: ["Up", "Down"], PRICE_ORACLE: ["Up", "Down"]}

# Registrations on a neg-risk exchange are WrappedCollateral
# positions, the rest USDC.e (the other one is tried second)
_NEG_RISK_EXCHANGES = {V1_NEGRISK_EXCHANGE, V2_NEGRISK_EXCHANGE}

# Topic hashes; tests/test_discovery.py recomputes each one
# from its signature.
#   ConditionPreparation(bytes32 indexed conditionId, address indexed oracle,
#                        bytes32 indexed questionId, uint256 outcomeSlotCount)
TOPIC_CONDITION_PREPARATION = "0xab3760c3bd2bb38b5bcf54dc79802ed67338b4cf29f3054ded67ed24661e4177"
#   ConditionResolution(bytes32 indexed conditionId, address indexed oracle,
#                       bytes32 indexed questionId, uint256 outcomeSlotCount,
#                       uint256[] payoutNumerators)
TOPIC_CONDITION_RESOLUTION = "0xb44d84d3289691f71497564b85d4233648d9dbae8cbdbb4329f301c3a0185894"
#   QuestionInitialized(bytes32 indexed questionID, uint256 indexed requestTimestamp,
#                       address indexed creator, bytes ancillaryData,
#                       address rewardToken, uint256 reward, uint256 proposalBond)
TOPIC_QUESTION_INITIALIZED = "0xeee0897acd6893adcaf2ba5158191b3601098ab6bece35c5d57874340b64c5b7"
#   MarketPrepared(bytes32 indexed marketId, address indexed oracle, uint256 feeBips, bytes data)
TOPIC_MARKET_PREPARED = "0xf059ab16d1ca60e123eab60e3c02b68faf060347c701a5d14885a8e1def7b3a8"
#   QuestionPrepared(bytes32 indexed marketId, bytes32 indexed questionId, uint256 index, bytes data)
TOPIC_QUESTION_PREPARED = "0xaac410f87d423a922a7b226ac68f0c2eaf5bf6d15e644ac0758c7f96e2c253f7"
#   TokenRegistered(uint256 indexed token0, uint256 indexed token1, bytes32 indexed conditionId)
TOPIC_TOKEN_REGISTERED = "0xbc9a2432e8aeb48327246cddd6e872ef452812b4243c04e6bfb786a2cd8faf0d"

TOPICS = [
    TOPIC_CONDITION_PREPARATION, TOPIC_CONDITION_RESOLUTION, TOPIC_QUESTION_INITIALIZED,
    TOPIC_MARKET_PREPARED, TOPIC_QUESTION_PREPARED, TOPIC_TOKEN_REGISTERED,
]

# Every emitter the stream reads — the V2 exchanges emit no
# TokenRegistered (ingest/listing.py stands in) and cost
# nothing to include
ADDRESSES = [CTF_CONTRACT, *sorted(UMA_ADAPTERS), NEG_RISK_ADAPTER, *CTF_EXCHANGES]

# neg-risk marketId = questionId with its low byte (the
# question index) cleared — NegRiskIdLib.getMarketId
_INDEX_MASK = ~0xFF








############################################################
# _word / _abi_bytes / _abi_uints / _address / _hex32
############################################################
#
# Minimal ABI decoding of a log's data: the 32-byte word at
# byte offset `at` (strict — a short read raises instead of
# decoding as zero), a dynamic `bytes` / `uint256[]` whose
# offset sits in head word i, and indexed topics as a
# lowercase address or bytes32 hex string.
#
# Used by:
#   - decode_log (below)
#   - ingest/discovery_v3.py — its own decode_log
############################################################

def _word(data, i, at=None):
    at = 32 * i if at is None else at
    chunk = data[at:at + 32]
    if len(chunk) != 32:
        raise ValueError(f"short ABI word at byte {at}")
    return int.from_bytes(chunk, "big")


def _abi_bytes(data, i):
    offset = _word(data, i)
    length = _word(data, 0, at=offset)
    raw = data[offset + 32:offset + 32 + length]
    if len(raw) != length:
        raise ValueError("truncated bytes")
    return raw


def _abi_uints(data, i):
    offset = _word(data, i)
    count = _word(data, 0, at=offset)
    return [_word(data, 0, at=offset + 32 + 32 * k) for k in range(count)]


def _address(topic):
    return "0x" + topic[-40:].lower()


def _hex32(topic):
    return "0x" + topic[2:].lower().rjust(64, "0")








############################################################
# _decode_text
############################################################
#
# Ancillary bytes → str: UTF-8 with replacement (the bytes
# are whatever the market creator sent), NULs stripped.
#
# Used by:
#   - decode_log (below)
############################################################

def _decode_text(raw):
    return clean_text(raw.decode("utf-8", errors="replace"))








############################################################
# decode_log
############################################################
#
# One raw log dict → one event dict with a "kind":
#
#   prep         CTF ConditionPreparation
#   resolution   CTF ConditionResolution (+ payouts, time)
#   question     UMA QuestionInitialized (adapter, text)
#   nr_question  NegRisk QuestionPrepared (market id, index)
#   nr_market    NegRisk MarketPrepared (group title/id)
#   registration exchange TokenRegistered (token pair)
#
# or None for reorg-removed logs, other emitters/topics, and
# undecodable data (logged — one bad log must not wedge a
# segment forever). Condition events count only when the
# CTF emitted them. `ts` is the block's unix timestamp when
# the log lacks blockTimestamp.
#
# Used by:
#   - DiscoveryStream.fetch (below)
#   - tests/test_discovery.py — fixtures from real logs
############################################################

def decode_log(log, ts=None):
    if log.get("removed"):
        return None

    address = log["address"].lower()
    topics = log["topics"]
    if not topics:
        return None
    topic0 = topics[0].lower()
    block = int(log["blockNumber"], 16)

    try:
        data = bytes.fromhex(log["data"][2:])

        if topic0 in (TOPIC_CONDITION_PREPARATION, TOPIC_CONDITION_RESOLUTION):
            if address != CTF_CONTRACT:
                return None
            event = {
                "kind": "prep" if topic0 == TOPIC_CONDITION_PREPARATION else "resolution",
                "condition_id": _hex32(topics[1]),
                "oracle": _address(topics[2]),
                "question_id": _hex32(topics[3]),
                "outcome_slot_count": _word(data, 0),
                "block": block,
            }
            if event["kind"] == "resolution":
                stamp = int(log["blockTimestamp"], 16) if log.get("blockTimestamp") else ts
                event["payouts"] = _abi_uints(data, 1)
                event["time"] = datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp is not None else None
            return event

        if topic0 == TOPIC_QUESTION_INITIALIZED:
            return {
                "kind": "question",
                "adapter": address,
                "question_id": _hex32(topics[1]),
                "text": _decode_text(_abi_bytes(data, 0)),
                "block": block,
            }

        if topic0 == TOPIC_QUESTION_PREPARED:
            return {
                "kind": "nr_question",
                "adapter": address,
                "market_id": _hex32(topics[1]),
                "question_id": _hex32(topics[2]),
                "index": _word(data, 0),
                "text": _decode_text(_abi_bytes(data, 1)),
                "block": block,
            }

        if topic0 == TOPIC_MARKET_PREPARED:
            return {
                "kind": "nr_market",
                "adapter": address,
                "market_id": _hex32(topics[1]),
                "oracle": _address(topics[2]),
                "fee_bips": _word(data, 0),
                "text": _decode_text(_abi_bytes(data, 1)),
                "block": block,
            }

        if topic0 == TOPIC_TOKEN_REGISTERED:
            if address not in CTF_EXCHANGES:
                return None
            return {
                "kind": "registration",
                "exchange": address,
                "token_ids": {int(topics[1], 16), int(topics[2], 16)},
                "condition_id": _hex32(topics[3]),
                "block": block,
            }

    except (ValueError, IndexError, KeyError) as e:
        logger.warning("discovery: undecodable log %s/%s: %s", log.get("transactionHash"), log.get("logIndex"), e)
    return None








############################################################
# fetch_discovery_logs
############################################################
#
# Every discovery log of [a, b] in ONE eth_getLogs (ADDRESSES
# × TOPICS — a 100-block step answers ~100 logs, 85 KB on
# average in 2026-04 and 240 KB near the 2026-09 head,
# against ~13 MB for fills); on a provider range refusal
# the window is halved recursively, like
# fills.fetch_fill_logs.
#
# Used by:
#   - DiscoveryStream.fetch (below)
############################################################

def fetch_discovery_logs(rpc, a, b):
    try:
        return rpc.get_logs(ADDRESSES, [TOPICS], a, b)
    except RangeTooLarge:
        if a == b:
            raise
        mid = (a + b) // 2
        return fetch_discovery_logs(rpc, a, mid) + fetch_discovery_logs(rpc, mid + 1, b)








############################################################
# fetch_events
############################################################
#
# The decoded discovery events of [a, b]: the logs, block
# timestamps fetched only when a resolution log lacks
# blockTimestamp, every log through decode_log.
#
# Used by:
#   - DiscoveryStream.fetch (below)
#   - ingest/listing.py — the blocks a listed market was
#     prepared and resolved in
############################################################

def fetch_events(rpc, a, b):
    logs = fetch_discovery_logs(rpc, a, b)
    stamps = {}
    undated = {
        int(log["blockNumber"], 16) for log in logs
        if log["topics"] and log["topics"][0] == TOPIC_CONDITION_RESOLUTION and not log.get("blockTimestamp")
    }
    if undated:
        stamps = rpc.block_timestamps(undated)

    events = []
    for log in logs:
        event = decode_log(log, stamps.get(int(log["blockNumber"], 16)))
        if event is not None:
            events.append(event)
    return events








############################################################
# _collateral
############################################################
#
# The collateral behind a Polymarket oracle's positions:
# the NegRiskAdapter mints WrappedCollateral positions,
# every other oracle's markets are USDC.e.
#
# Used by:
#   - build_payload (below)
############################################################

def _collateral(oracle):
    return NEG_RISK_WCOL if oracle == NEG_RISK_ADAPTER else USDC_E








############################################################
# _registered_collateral
############################################################
#
# A TokenRegistered pair → (collateral, [token1, token2]):
# whichever collateral reproduces the registered ids from
# the condition (the exchange's own kind first; the
# collection ids are computed once for both tries). Also
# fixes the outcome order, which the event does not carry
# — every market is registered twice, pair swapped. (None,
# None) when neither fits: an unknown collateral, never to
# be guessed.
#
# Used by:
#   - build_payload (below)
############################################################

def _registered_collateral(registration):
    first = NEG_RISK_WCOL if registration["exchange"] in _NEG_RISK_EXCHANGES else USDC_E
    collections = collection_ids(registration["condition_id"], 2)
    for collateral in (first, USDC_E if first == NEG_RISK_WCOL else NEG_RISK_WCOL):
        ids = [position_id(collateral, c) for c in collections]
        if set(ids) == registration["token_ids"]:
            return collateral, ids
    return None, None








############################################################
# _winning_index
############################################################
#
# The sole outcome with a non-zero payout, or None for a
# split payout ([1, 1] = 50/50) — MarketResolution
# .winning_index semantics.
#
# Used by:
#   - build_payload (below)
############################################################

def _winning_index(payouts):
    winners = [i for i, p in enumerate(payouts) if p]
    return winners[0] if len(winners) == 1 else None








############################################################
# _labels
############################################################
#
# Outcome labels for n token rows: the given labels when
# they fit, generic "Outcome k" names otherwise (never seen
# on Polymarket — every market is binary).
#
# Used by:
#   - build_payload (below)
############################################################

def _labels(outcomes, n):
    if outcomes and len(outcomes) == n:
        return outcomes
    return [f"Outcome {i + 1}" for i in range(n)]








############################################################
# build_payload
############################################################
#
# Decoded events of one step → the write payload:
#
#   markets      one record per condition; None = "unknown,
#                leave the column alone". may_create says
#                whether write may INSERT it (Polymarket
#                oracle or exchange registration) — other
#                conditions only update an existing row (a
#                catalog market of an unlisted oracle still
#                gets its chain columns filled).
#                outcomes (authoritative: a preparation's
#                labels) or else fallback_outcomes name the
#                record's tokens — the market row keeps no
#                copy of them.
#   tokens       one per position id; authoritative labels
#                (from a preparation) may relabel a chain
#                market's tokens, others only insert
#   resolutions  every CTF resolution — applied iff its
#                market exists or is created here
#   events       one per neg-risk group the step touches: its
#                questions' groups, titled where the step
#                holds the group's MarketPrepared
#   stats        counters for the step log
#
# Pure (no I/O) — the tests drive it with fixture logs.
#
# Used by:
#   - DiscoveryStream.fetch (below)
#   - tests/test_discovery.py
############################################################

def build_payload(events):
    # STEP 1: index the step's events by their join keys
    # ==================================================
    preps, resolutions, registrations = {}, {}, {}
    uma_texts, nr_questions, nr_markets = {}, {}, {}
    for e in events:
        kind = e["kind"]
        if kind == "prep":
            preps[e["condition_id"]] = e
        elif kind == "resolution":
            resolutions[e["condition_id"]] = e
        elif kind == "registration":
            registrations[e["condition_id"]] = e
        elif kind == "question":
            uma_texts[(e["adapter"], e["question_id"])] = e
        elif kind == "nr_question":
            nr_questions[(e["adapter"], e["question_id"])] = e
        elif kind == "nr_market" and e["adapter"] == NEG_RISK_ADAPTER:
            nr_markets[e["market_id"]] = parse_neg_risk_market(e["text"])

    markets, tokens, stats = [], {}, {"skipped_oracles": {}, "unmatched_registrations": 0}


    # STEP 2: one market record per condition, merging its
    # preparation, registration and resolution
    # ====================================================
    for condition in sorted(set(preps) | set(resolutions) | set(registrations)):
        prep = preps.get(condition)
        resolution = resolutions.get(condition)
        registration = registrations.get(condition)
        source_event = prep or resolution
        oracle = source_event["oracle"] if source_event else None
        known = oracle in POLYMARKET_ORACLES

        # STEP 2.1: a registration proves the listing and
        # pins the collateral — unless no collateral fits
        registered_collateral = registered_ids = None
        if registration:
            registered_collateral, registered_ids = _registered_collateral(registration)
            if registered_collateral is None:
                stats["unmatched_registrations"] += 1
                logger.warning("discovery: registered tokens of %s match no known collateral", condition)
        registered = registered_collateral is not None

        # Neither: never created — the record can still fill
        # the chain columns of a catalog row it matches
        if not known and not registered and prep:
            skipped = stats["skipped_oracles"]
            skipped[oracle] = skipped.get(oracle, 0) + 1

        record = {
            "condition_id": condition,
            "may_create": known or registered,
            "question_id": source_event["question_id"] if source_event else None,
            "oracle": oracle,
            "outcome_slot_count": source_event["outcome_slot_count"] if source_event else None,
            "created_block": prep["block"] if prep else None,
            "question": None,
            "description": None,
            "outcomes": None,
            "fallback_outcomes": DEFAULT_OUTCOMES.get(oracle, YES_NO),
            "neg_risk": None,
            "neg_risk_market_id": None,
            "gamma_id": None,
            "closed": True if resolution else None,
        }

        # STEP 2.2: neg-risk-ness — by oracle when known,
        # else by the registered collateral
        if known:
            record["neg_risk"] = oracle == NEG_RISK_ADAPTER
        elif registered:
            record["neg_risk"] = registered_collateral == NEG_RISK_WCOL
        if record["neg_risk"] and record["question_id"]:
            masked = int(record["question_id"], 16) & _INDEX_MASK
            record["neg_risk_market_id"] = "0x" + format(masked, "064x")

        # STEP 2.3: the question text, only a preparation's
        # own transaction carries it
        labels_authoritative = False
        if prep and known:
            labels_authoritative = True
            nr_question = nr_questions.get((oracle, prep["question_id"]))
            uma_text = uma_texts.get((oracle, prep["question_id"]))
            if nr_question:
                parsed = parse_neg_risk_question(nr_question["text"])
                record["neg_risk_market_id"] = nr_question["market_id"]
                record["outcomes"] = YES_NO
            elif uma_text:
                parsed = parse_uma(uma_text["text"])
                record["outcomes"] = parsed["outcomes"] or DEFAULT_OUTCOMES.get(oracle, YES_NO)
            else:
                parsed = None
                record["outcomes"] = DEFAULT_OUTCOMES.get(oracle, YES_NO)
            if parsed:
                record["question"] = parsed["question"]
                record["description"] = parsed["description"]
                record["gamma_id"] = parsed["gamma_market_id"][:32] or None

        # STEP 2.4: position ids — the registered pair when
        # there is one, else derived from the collateral
        if record["may_create"]:
            if registered:
                ids = registered_ids
            else:
                ids = position_ids(condition, _collateral(oracle), record["outcome_slot_count"] or 2)
            labels = _labels(record["outcomes"] or record["fallback_outcomes"], len(ids))
            for index, token in enumerate(ids):
                tokens[token] = {
                    "token_id": str(token),
                    "condition_id": condition,
                    "outcome": labels[index],
                    "outcome_index": index,
                    "authoritative": labels_authoritative,
                }

        markets.append(record)


    # STEP 3: resolutions, and the neg-risk groups — every
    # question's, titled from the step's MarketPrepared
    # ====================================================
    resolution_rows = [
        {
            "condition_id": r["condition_id"],
            "payout_numerators": r["payouts"],
            "winning_index": _winning_index(r["payouts"]),
            "resolved_block": r["block"],
            "resolved_at": r["time"],
        }
        for r in resolutions.values()
    ]
    groups = {m["neg_risk_market_id"] for m in markets if m["neg_risk_market_id"]} | set(nr_markets)
    events = [
        {"neg_risk_market_id": group, **nr_markets.get(group, {"title": None, "gamma_event_id": None})}
        for group in sorted(groups)
    ]

    stats.update(
        preparations=len(preps), resolutions=len(resolutions), registrations=len(registrations),
        markets=len(markets), tokens=len(tokens), events=len(events),
    )
    return {
        "markets": markets,
        "tokens": sorted(tokens.values(), key=lambda t: t["token_id"]),
        "resolutions": sorted(resolution_rows, key=lambda r: r["condition_id"]),
        "events": events,
        "stats": stats,
    }








############################################################
# _EVENT_COLUMNS / _ATTACH_BY_MARKET_SQL / _ATTACH_BY_GAMMA_SQL
# / _UPSERT_EVENTS_SQL
############################################################
#
# One Event row per neg-risk group (neg_risk_market_id),
# written before the markets that point at it:
#
#   attach by market — a group whose question already has an
#            event without a group (a Gamma event of the
#            catalog seed) becomes that event's group, so the
#            old event and the new questions stay one event
#   attach by Gamma id — likewise a group whose MarketPrepared
#            names the Gamma event id of an event that has no
#            group yet
#   upsert — every other group gets its row; a group known
#            only from its questions starts untitled, and its
#            MarketPrepared, whenever its step runs, fills the
#            title and the Gamma event id in. A Gamma event id
#            another event already holds stays off the row
#            (polymarket_id is unique), and so does the second
#            of two groups naming the same one.
#
# Each statement skips what would not change, so a re-run
# reports 0. A group that an event already holds is never
# attached a second time (neg_risk_market_id is unique); the
# NOT EXISTS checks keep a step's own statements from
# tripping over that.
#
# Used by:
#   - DiscoveryStream.write (below)
############################################################

_EVENT_COLUMNS = "neg_risk_market_id text, title text, gamma_event_id text"

_ATTACH_BY_MARKET_SQL = """
    UPDATE polyscanner_event e SET neg_risk_market_id = v.neg_risk_market_id, updated_at = now()
    FROM (
        SELECT DISTINCT ON (v.neg_risk_market_id) v.neg_risk_market_id, m.event_id
        FROM jsonb_to_recordset(%s::jsonb) AS v(condition_id text, neg_risk_market_id text)
        JOIN polyscanner_market m ON m.condition_id = v.condition_id
        WHERE v.neg_risk_market_id IS NOT NULL AND m.event_id IS NOT NULL
        ORDER BY v.neg_risk_market_id, m.event_id
    ) v
    WHERE e.id = v.event_id
      AND e.neg_risk_market_id IS NULL
      AND NOT EXISTS (SELECT 1 FROM polyscanner_event x WHERE x.neg_risk_market_id = v.neg_risk_market_id)
"""

_ATTACH_BY_GAMMA_SQL = f"""
    UPDATE polyscanner_event e SET
        neg_risk_market_id = v.neg_risk_market_id,
        title = coalesce(e.title, nullif(v.title, '')),
        updated_at = now()
    FROM (
        SELECT DISTINCT ON (v.gamma_event_id) v.*
        FROM jsonb_to_recordset(%s::jsonb) AS v({_EVENT_COLUMNS})
        WHERE coalesce(v.gamma_event_id, '') <> ''
        ORDER BY v.gamma_event_id, v.neg_risk_market_id
    ) v
    WHERE e.polymarket_id = v.gamma_event_id
      AND e.neg_risk_market_id IS NULL
      AND NOT EXISTS (SELECT 1 FROM polyscanner_event x WHERE x.neg_risk_market_id = v.neg_risk_market_id)
"""

_UPSERT_EVENTS_SQL = f"""
    INSERT INTO polyscanner_event AS e (polymarket_id, neg_risk_market_id, slug, title, created_at, updated_at)
    SELECT CASE WHEN v.first_claim AND NOT EXISTS (SELECT 1 FROM polyscanner_event x
                                                   WHERE x.polymarket_id = v.gamma_event_id)
                THEN v.gamma_event_id END,
           v.neg_risk_market_id, NULL, nullif(v.title, ''), now(), now()
    FROM (
        SELECT v.neg_risk_market_id, v.title, nullif(v.gamma_event_id, '') AS gamma_event_id,
               row_number() OVER (PARTITION BY nullif(v.gamma_event_id, '') ORDER BY v.neg_risk_market_id) = 1
                   AS first_claim
        FROM jsonb_to_recordset(%s::jsonb) AS v({_EVENT_COLUMNS})
    ) v
    ON CONFLICT (neg_risk_market_id) DO UPDATE SET
        title = coalesce(e.title, EXCLUDED.title),
        polymarket_id = coalesce(e.polymarket_id, EXCLUDED.polymarket_id),
        updated_at = now()
    WHERE (e.title IS NULL AND EXCLUDED.title IS NOT NULL)
       OR (e.polymarket_id IS NULL AND EXCLUDED.polymarket_id IS NOT NULL)
"""








############################################################
# _MARKET_COLUMNS / _INSERT_MARKETS_SQL / _MERGE_MARKETS_SQL
############################################################
#
# The market upsert, in two set-based statements over one
# jsonb parameter (NULL fields stay NULL, which ON CONFLICT
# DO UPDATE could not tell apart from defaults). A text the
# record has as an empty string is stored as NULL — the
# catalog never holds an empty one (polyscanner 0015):
#
#   insert — may_create records missing from the catalog,
#            as complete source='chain' rows (every NOT NULL
#            column spelled out: Django defaults are not DB
#            defaults). ON CONFLICT DO NOTHING waits out a
#            concurrent insert, so the merge that follows
#            always finds the row; RETURNING names the rows
#            created, which the merge can skip.
#   merge  — folds each record into its existing row: chain
#            columns (question_id, oracle, created_block,
#            description, the event of a neg-risk question)
#            fill only while NULL; question / neg_risk /
#            gamma_id are touched ONLY on source='chain'
#            rows and on the tape's stubs (polyscanner
#            0014), which the merge makes chain rows; a
#            resolution closes every row, Gamma's too. The
#            WHERE clause skips rows that would not change,
#            so rowcount is real changes and a re-run
#            reports 0.
#
# The outcome names are not the market's to keep: they live
# on its token rows, which the token statements below write
# and relabel.
#
# A neg-risk question finds its event by its group id (the
# events are upserted first, so the row exists).
#
# Used by:
#   - DiscoveryStream.write (below)
############################################################

_MARKET_COLUMNS = """
    condition_id text, may_create boolean, question_id text, oracle text,
    created_block bigint, question text, description text,
    neg_risk boolean, neg_risk_market_id text, gamma_id text, closed boolean
"""

_INSERT_MARKETS_SQL = f"""
    INSERT INTO polyscanner_market (
        condition_id, source, slug, question, description, closed, neg_risk,
        question_id, oracle, created_block, gamma_id, event_id, created_at, updated_at
    )
    SELECT v.condition_id, 'chain', NULL, nullif(v.question, ''), nullif(v.description, ''),
           coalesce(v.closed, false), coalesce(v.neg_risk, false),
           nullif(v.question_id, ''), nullif(v.oracle, ''), v.created_block, nullif(v.gamma_id, ''),
           e.id, now(), now()
    FROM jsonb_to_recordset(%s::jsonb) AS v({_MARKET_COLUMNS})
    LEFT JOIN polyscanner_event e ON e.neg_risk_market_id = v.neg_risk_market_id
    WHERE v.may_create
    ON CONFLICT (condition_id) DO NOTHING
    RETURNING condition_id
"""

_MERGE_MARKETS_SQL = f"""
    UPDATE polyscanner_market m SET
        question_id = coalesce(m.question_id, nullif(v.question_id, '')),
        oracle = coalesce(m.oracle, nullif(v.oracle, '')),
        created_block = coalesce(m.created_block, v.created_block),
        description = coalesce(m.description, nullif(v.description, '')),
        event_id = coalesce(m.event_id, v.event_id),
        question = CASE WHEN m.source IN ('chain', 'tape') THEN coalesce(m.question, nullif(v.question, ''))
                        ELSE m.question END,
        neg_risk = CASE WHEN m.source IN ('chain', 'tape') THEN coalesce(v.neg_risk, m.neg_risk)
                        ELSE m.neg_risk END,
        gamma_id = CASE WHEN m.source IN ('chain', 'tape') THEN coalesce(m.gamma_id, nullif(v.gamma_id, ''))
                        ELSE m.gamma_id END,
        source = CASE WHEN m.source = 'tape' THEN 'chain' ELSE m.source END,
        closed = m.closed OR coalesce(v.closed, false),
        updated_at = now()
    FROM (
        SELECT v.*, e.id AS event_id
        FROM jsonb_to_recordset(%s::jsonb) AS v({_MARKET_COLUMNS})
        LEFT JOIN polyscanner_event e ON e.neg_risk_market_id = v.neg_risk_market_id
    ) v
    WHERE m.condition_id = v.condition_id
      AND (   (m.question_id IS NULL AND nullif(v.question_id, '') IS NOT NULL)
           OR (m.oracle IS NULL AND nullif(v.oracle, '') IS NOT NULL)
           OR (m.created_block IS NULL AND v.created_block IS NOT NULL)
           OR (m.description IS NULL AND nullif(v.description, '') IS NOT NULL)
           OR (m.event_id IS NULL AND v.event_id IS NOT NULL)
           OR (coalesce(v.closed, false) AND NOT m.closed)
           OR m.source = 'tape'
           OR (m.source = 'chain' AND (
                  (m.question IS NULL AND nullif(v.question, '') IS NOT NULL)
               OR (v.neg_risk IS NOT NULL AND v.neg_risk <> m.neg_risk)
               OR (m.gamma_id IS NULL AND nullif(v.gamma_id, '') IS NOT NULL))))
"""








############################################################
# _INSERT_TOKENS_SQL / _RELABEL_TOKENS_SQL
############################################################
#
# Token rows by token_id: inserted when missing (the market
# row exists by now — the market statements ran first), and
# relabelled from a preparation's parsed outcome names, but
# only on source='chain' markets: the catalog's labels are
# never touched.
#
# Used by:
#   - DiscoveryStream.write (below)
############################################################

_TOKEN_COLUMNS = "token_id numeric, condition_id text, outcome text, outcome_index smallint, authoritative boolean"

_INSERT_TOKENS_SQL = f"""
    INSERT INTO polyscanner_markettoken (token_id, market_id, outcome, outcome_index)
    SELECT v.token_id, m.id, v.outcome, v.outcome_index
    FROM jsonb_to_recordset(%s::jsonb) AS v({_TOKEN_COLUMNS})
    JOIN polyscanner_market m ON m.condition_id = v.condition_id
    ON CONFLICT (token_id) DO NOTHING
"""

_RELABEL_TOKENS_SQL = f"""
    UPDATE polyscanner_markettoken t SET outcome = v.outcome
    FROM jsonb_to_recordset(%s::jsonb) AS v({_TOKEN_COLUMNS}), polyscanner_market m
    WHERE t.token_id = v.token_id
      AND v.authoritative
      AND m.id = t.market_id
      AND m.source = 'chain'
      AND t.outcome IS DISTINCT FROM v.outcome
"""








############################################################
# _UPSERT_RESOLUTIONS_SQL
############################################################
#
# One MarketResolution per market: a chain resolution
# replaces a catalog one (source flips to 'chain'), and an
# identical chain row is left alone (re-runs report 0).
# Conditions with no market row (third-party oracles) fall
# out of the JOIN.
#
# Used by:
#   - DiscoveryStream.write (below)
############################################################

_UPSERT_RESOLUTIONS_SQL = """
    INSERT INTO polyscanner_marketresolution
        (market_id, payout_numerators, winning_index, resolved_block, resolved_at, source, updated_at)
    SELECT m.id, v.payout_numerators, v.winning_index, v.resolved_block, v.resolved_at, 'chain', now()
    FROM jsonb_to_recordset(%s::jsonb) AS v(
        condition_id text, payout_numerators jsonb, winning_index smallint,
        resolved_block bigint, resolved_at timestamptz)
    JOIN polyscanner_market m ON m.condition_id = v.condition_id
    ON CONFLICT (market_id) DO UPDATE SET
        payout_numerators = EXCLUDED.payout_numerators,
        winning_index = EXCLUDED.winning_index,
        resolved_block = EXCLUDED.resolved_block,
        resolved_at = EXCLUDED.resolved_at,
        source = EXCLUDED.source,
        updated_at = EXCLUDED.updated_at
    WHERE polyscanner_marketresolution.source <> 'chain'
       OR polyscanner_marketresolution.payout_numerators <> EXCLUDED.payout_numerators
       OR polyscanner_marketresolution.resolved_block IS DISTINCT FROM EXCLUDED.resolved_block
       OR polyscanner_marketresolution.resolved_at IS DISTINCT FROM EXCLUDED.resolved_at
"""








############################################################
# DiscoveryStream
############################################################
#
# The "discovery" stream for segments.run_step. fetch is
# one eth_getLogs plus pure decoding and id math; write is
# up to eight set-based statements, each skipped when its
# input is empty. `skipped_oracles` tallies conditions of
# non-Polymarket oracles over the process lifetime; the
# first sighting of each is logged, so a new Polymarket
# adapter shows up in the logs instead of silently.
#
# Used by:
#   - ingest/discovery_v3.py — the live tail's CTF half
#     (LiveDiscoveryStream), and write for the V3 markets
#   - backfill management command — STREAMS["discovery"]
#   - ingest/listing.py — write, for markets proven by a fill
############################################################

class DiscoveryStream:
    name = "discovery"


    def __init__(self):
        self.skipped_oracles = {}






    ############################################################
    # DiscoveryStream.fetch
    ############################################################
    #
    # Network only: the step's decoded events (fetch_events)
    # folded into the write payload.
    ############################################################

    def fetch(self, rpc, a, b):
        payload = build_payload(fetch_events(rpc, a, b))

        for oracle, count in payload["stats"]["skipped_oracles"].items():
            if oracle not in self.skipped_oracles:
                logger.info("discovery: skipping conditions of non-Polymarket oracle %s (first seen in [%d, %d])",
                            oracle, a, b)
            self.skipped_oracles[oracle] = self.skipped_oracles.get(oracle, 0) + count
        return payload






    ############################################################
    # DiscoveryStream.write
    ############################################################
    #
    # Database only, inside the step transaction: the
    # neg-risk groups' events first, then markets (insert,
    # then merge — both point a neg-risk question at its
    # group's event), then tokens and resolutions (both JOIN
    # the market rows). Returns the rows changed.
    # Statements go to the raw psycopg2 cursor, like
    # fills.copy_rows: under DJANGO_DEBUG Django's cursor
    # wrapper would keep every ~100 KB JSON payload in its
    # 9000-entry query log for the life of the worker.
    ############################################################

    def write(self, cur, payload):
        raw = getattr(cur, "cursor", cur)
        rows = 0

        def run(sql, params):
            nonlocal rows
            raw.execute(sql, params)
            rows += raw.rowcount

        def run_records(sql, records):
            if records:
                run(sql, [json.dumps(records)])


        # STEP 1: the neg-risk groups' events — attached to
        # an existing event where one is theirs, else upserted
        # ====================================================
        markets = payload["markets"]
        events = payload["events"]
        run_records(_ATTACH_BY_MARKET_SQL, [
            {"condition_id": m["condition_id"], "neg_risk_market_id": m["neg_risk_market_id"]}
            for m in markets if m["neg_risk_market_id"]
        ])
        run_records(_ATTACH_BY_GAMMA_SQL, [e for e in events if e["gamma_event_id"]])
        run_records(_UPSERT_EVENTS_SQL, events)


        # STEP 2: markets — inserts, then the merge of the
        # records whose row already existed
        # ================================================
        created = set()
        creatable = [m for m in markets if m["may_create"]]
        if creatable:
            run(_INSERT_MARKETS_SQL, [json.dumps(creatable)])
            created = {condition for (condition,) in raw.fetchall()}
        run_records(_MERGE_MARKETS_SQL, [m for m in markets if m["condition_id"] not in created])


        # STEP 3: tokens and resolutions of those markets
        # ===============================================
        tokens = payload["tokens"]
        run_records(_INSERT_TOKENS_SQL, tokens)
        run_records(_RELABEL_TOKENS_SQL, [t for t in tokens if t["authoritative"]])
        run_records(_UPSERT_RESOLUTIONS_SQL, payload["resolutions"])

        return rows
