############################################################
#  [*] Listing — markets proven by their fills
#
#  The V1 exchanges registered every token before it could
#  trade (TokenRegistered), and discovery takes a
#  registration as proof that Polymarket lists a condition:
#  the net for markets prepared before the scanned range or
#  by an oracle missing from POLYMARKET_ORACLES. The V2
#  exchanges register nothing and have no registry view to
#  ask, so a fill on a token the catalog lacks stays
#  unattributed — on 2026-11-05 437k chain fills since
#  2026-05: neg-risk questions prepared in 2025 and listed
#  later (whole groups missing), the price resolver's
#  15-minute markets, a tape stub without token rows.
#
#  A fill is the V2 proof instead. Per unknown token:
#
#    1. condition and collateral — a CTF PositionSplit or
#       PositionsMerge (a mint or merge match) in one of the
#       token's fill transactions, kept only when the token
#       id recomputes from it (proof);
#    2. the blocks the condition was prepared and resolved
#       in, and — for a neg-risk question whose group has no
#       titled event — the group's MarketPrepared block: each
#       the first block a view answers non-zero at
#       (first_block, ~27 archive eth_calls);
#    3. those blocks' discovery events cut down to the
#       proven condition, plus a registration made from the
#       proof → discovery.build_payload and
#       DiscoveryStream.write, the path a V1 registration
#       takes — the market, its tokens, its resolution and
#       its neg-risk event are written exactly as discovery
#       writes them, idempotently.
#
#  attribute_pending then patches the fills of the last 7
#  days; older ones are repair_attribution's (analytics/
#  repair.py — they sit in compressed chunks).
############################################################


import logging

import psycopg2
from django.db import IntegrityError, transaction

from .contracts import CTF_CONTRACT, EXCHANGE_CODES
from .ctf_ids import NEG_RISK_WCOL, USDC_E, position_ids
from .discovery import NEG_RISK_ADAPTER, DiscoveryStream, build_payload, fetch_events
from .fills import TOKENS_SQL
from .v3_ids import BINARY_TOKEN_SQL, GROUP_TOKEN_SQL, PARLAY_TOKEN_SQL

logger = logging.getLogger(__name__)

# The collaterals a Polymarket position stands on (ctf_ids);
# a split in any other is no Polymarket market's
COLLATERALS = (USDC_E, NEG_RISK_WCOL)

# Topic hashes and view selectors; tests/test_listing.py
# recomputes each one from its signature.
#   PositionSplit(address indexed stakeholder, address collateralToken,
#                 bytes32 indexed parentCollectionId, bytes32 indexed conditionId,
#                 uint256[] partition, uint256 amount) — PositionsMerge alike
TOPIC_POSITION_SPLIT = "0x2e6bb91f8cbcda0c93623c54d0403a43514fabc40084ec96b6d5379a74786298"
TOPIC_POSITIONS_MERGE = "0x6f13ca62553fcc2bcd2372180a43949c1e4cebba603901ede2f4e14f36b282ca"
#   CTF getOutcomeSlotCount(bytes32) — non-zero once prepared
#   CTF payoutDenominator(bytes32) — non-zero once resolved
#   NegRiskAdapter getMarketData(bytes32) — non-zero once the group exists
SELECTOR_OUTCOME_SLOTS = "0xd42dc0c2"
SELECTOR_PAYOUT_DENOMINATOR = "0xdd34de67"
SELECTOR_MARKET_DATA = "0x30f4f4bb"

# No view answers before this block: the CTF was deployed
# after it, the NegRiskAdapter years later
SEARCH_FROM = 4_000_000

# trades.exchange code → the exchange's address
_EXCHANGE_ADDRESSES = {code: address for address, code in EXCHANGE_CODES.items()}

# Is the neg-risk group's event titled already?
_TITLED_SQL = "SELECT 1 FROM polyscanner_event WHERE neg_risk_market_id = %s AND title IS NOT NULL"

# The unattributed chain fills of [since, until) on tokens
# the catalog lacks, per token, most fills first: its
# exchange, its fill count and its fills' transactions in
# time order (a transaction holds several fills). CTF
# positions only: a V3 token is no CTF position, no split on
# the CTF can prove it, and its market comes from V3
# discovery (ingest/discovery_v3.py) — left in, thousands of
# them would crowd the CTF tokens out of the LIMIT.
CANDIDATES_SQL = f"""
    SELECT t.token_id, min(t.exchange), count(*), array_agg(t.tx_hash ORDER BY t.time)
    FROM trades t
    WHERE t.condition_id IS NULL AND t.source = 1
      AND t.time >= %(since)s AND t.time < %(until)s
      AND NOT EXISTS (SELECT 1 FROM {TOKENS_SQL} mt WHERE mt.token_id = t.token_id)
      AND NOT {BINARY_TOKEN_SQL.format(column="t.token_id")}
      AND NOT {GROUP_TOKEN_SQL.format(column="t.token_id")}
      AND NOT {PARLAY_TOKEN_SQL.format(column="t.token_id")}
    GROUP BY t.token_id
    ORDER BY count(*) DESC, t.token_id
    LIMIT %(limit)s
"""








############################################################
# proof
############################################################
#
# What a fill's receipt proves for `token`: (condition,
# collateral, both token ids) from a CTF PositionSplit or
# PositionsMerge of a top-level position (no parent
# collection) in a Polymarket collateral whose recomputed
# ids include the token — every Polymarket market is binary.
# None when the transaction neither minted nor merged it: a
# match between two holders moves tokens without naming the
# condition.
#
# Used by:
#   - list_tokens (below)
#   - tests/test_listing.py
############################################################

def proof(receipt, token):
    for log in receipt.get("logs") or []:
        topics = log.get("topics") or []
        if log["address"].lower() != CTF_CONTRACT or len(topics) != 4:
            continue
        if topics[0].lower() not in (TOPIC_POSITION_SPLIT, TOPIC_POSITIONS_MERGE) or int(topics[2], 16):
            continue
        collateral = "0x" + log["data"][2:66][-40:].lower()
        if collateral not in COLLATERALS:
            continue
        condition = "0x" + topics[3][2:].lower().rjust(64, "0")
        ids = position_ids(condition, collateral)
        if token in ids:
            return condition, collateral, ids
    return None








############################################################
# view / first_block
############################################################
#
# A uint view of one bytes32 argument at a block — an
# address without code yet answers "0x", read as zero — and
# the first block it answers non-zero at, bisected between
# `lo` (zero there) and `hi`; None when it is zero at `hi`
# too (not prepared, not resolved, no group). The three
# views only ever turn non-zero once.
#
# Used by:
#   - condition_events (below)
#   - tests/test_listing.py
############################################################

def view(rpc, contract, selector, word, block):
    result = rpc.call("eth_call", [{"to": contract, "data": selector + word[2:].rjust(64, "0")}, hex(block)])
    return int(result, 16) if result not in ("0x", "", None) else 0


def first_block(rpc, contract, selector, word, hi, lo=SEARCH_FROM):
    if not view(rpc, contract, selector, word, hi):
        return None
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if view(rpc, contract, selector, word, mid):
            hi = mid
        else:
            lo = mid
    return hi








############################################################
# condition_events
############################################################
#
# The discovery events of one proven condition: its
# preparation (oracle, question id) and that transaction's
# question text, its resolution once the CTF has one, and —
# for a neg-risk question whose group has no titled event
# yet — the group's MarketPrepared (title, Gamma event id).
# The blocks' other events are dropped (a creator's batch
# prepares and resolves several markets in one block): only
# the proven condition is listed, the rest is discovery's.
# `prepared_by` is a block the condition is known prepared
# at — the proof's.
#
# Used by:
#   - list_tokens (below)
############################################################

def condition_events(rpc, cur, condition, prepared_by, head):
    prepared = first_block(rpc, CTF_CONTRACT, SELECTOR_OUTCOME_SLOTS, condition, prepared_by)
    resolved = first_block(rpc, CTF_CONTRACT, SELECTOR_PAYOUT_DENOMINATOR, condition, head)
    events = []
    for block in sorted({b for b in (prepared, resolved) if b}):
        events += fetch_events(rpc, block, block)

    prep = next((e for e in events if e["kind"] == "prep" and e["condition_id"] == condition), None)
    question = prep["question_id"] if prep else None
    own = [
        e for e in events
        if (e["kind"] in ("prep", "resolution") and e["condition_id"] == condition)
        or (e["kind"] in ("question", "nr_question") and question and e["question_id"] == question)
    ]

    group = next((e["market_id"] for e in own if e["kind"] == "nr_question"), None)
    if group:
        cur.execute(_TITLED_SQL, [group])
        if cur.fetchone() is None:
            block = first_block(rpc, NEG_RISK_ADAPTER, SELECTOR_MARKET_DATA, group, prepared or prepared_by)
            if block:
                own += [e for e in fetch_events(rpc, block, block)
                        if e["kind"] == "nr_market" and e["market_id"] == group]
    return own








############################################################
# candidates
############################################################
#
# The tokens to prove: CANDIDATES_SQL over [since, until),
# at most `limit` of them, as (token id, exchange code,
# fills, distinct transactions in time order). `since` is
# bound as a literal, so the planner leaves older chunks out
# (as in fills.attribute_pending).
#
# Used by:
#   - list_traded_markets command
#   - tests/test_listing.py
############################################################

def candidates(cur, since, until, limit):
    cur.execute(CANDIDATES_SQL, {"since": since, "until": until, "limit": limit})
    return [(int(token), exchange, fills, list(dict.fromkeys(txs))) for token, exchange, fills, txs in cur.fetchall()]








############################################################
# list_tokens
############################################################
#
# Lists the markets behind candidates() rows. Per token, up
# to `receipts` of its transactions are searched for a
# proof — its first two (a new market's first matches mint
# it) and its latest (a retry sees the fills that came
# since) — and a proven condition is written in its own
# transaction through DiscoveryStream.write, together with
# the registration the proof stands for. A token whose
# market the run has listed already (the other outcome) is
# skipped.
#
# Returns {"listed": conditions, "unproven": tokens,
# "conflicts": conditions} — a conflict is a catalog market
# whose own token rows disagree with the proof (its unique
# (market, outcome index) refuses the insert): left as it
# is for a person to look at, never overwritten.
#
# Used by:
#   - list_traded_markets command
#   - tests/test_listing.py
############################################################

def list_tokens(rpc, cur, rows, receipts=5):
    head = rpc.head()
    stream = DiscoveryStream()
    done = set()
    result = {"listed": [], "unproven": [], "conflicts": []}
    for token, exchange, _fills, txs in rows:
        if token in done:
            continue

        # STEP 1: a proof from one of the token's fills
        # =============================================
        found = receipt = None
        first, rest = txs[:min(2, receipts)], txs[2:]
        latest = rest[max(len(rest) - (receipts - len(first)), 0):] if receipts > len(first) else []
        for tx in first + latest:
            receipt = rpc.call("eth_getTransactionReceipt", ["0x" + tx.removeprefix("0x")]) or {}
            found = proof(receipt, token)
            if found:
                break
        if not found:
            result["unproven"].append(token)
            continue
        condition, _collateral, ids = found
        done.update(ids)


        # STEP 2: the condition's own events plus the
        # registration the proof stands for
        # ===========================================
        proven_at = int(receipt["blockNumber"], 16)
        events = condition_events(rpc, cur, condition, proven_at, head)
        events.append({
            "kind": "registration",
            "exchange": _EXCHANGE_ADDRESSES.get(exchange),
            "token_ids": set(ids),
            "condition_id": condition,
            "block": proven_at,
        })


        # STEP 3: written like a discovery step
        # =====================================
        try:
            with transaction.atomic():
                stream.write(cur, build_payload(events))
        except (IntegrityError, psycopg2.IntegrityError) as error:
            logger.warning("listing: %s conflicts with the catalog's token rows: %s", condition, error)
            result["conflicts"].append(condition)
            continue
        result["listed"].append(condition)
    return result
