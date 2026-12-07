############################################################
#  [*] CTF ids — condition, collection and position ids
#
#  Off-chain re-implementation of the Gnosis
#  ConditionalTokens 1.x CTHelpers library that Polymarket's
#  CTF (contracts.CTF_CONTRACT) runs:
#
#    conditionId  = keccak256(oracle ‖ questionId ‖ slotCount)
#    collectionId = the alt_bn128 point hashed from
#                   keccak256(conditionId ‖ indexSet),
#                   x-coordinate + parity in bit 254
#    positionId   = uint256(keccak256(collateral ‖ collectionId))
#                   — the ERC-1155 token id every fill carries
#
#  Outcome i owns index set 1 << i (1, 2 for a binary
#  market), so outcome_index 0 = index set 1 = token1.
#
#  Collateral, verified against the parquet catalog and the
#  V1 exchanges' TokenRegistered events through 2026-09:
#
#    standard markets — USDC.e
#    neg-risk markets — the NegRiskAdapter's WrappedCollateral
#
#  The V2 exchanges settle in their own cash token
#  (0xc011a7e1…) but still split/merge positions on the CTF
#  against USDC.e — the V2 era did not change position ids.
############################################################


from eth_hash.auto import keccak

# Polygon USDC.e — the collateral of every standard market
USDC_E = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174"

# The NegRiskAdapter's WrappedCollateral (wcol) — the
# collateral of every neg-risk position
NEG_RISK_WCOL = "0x3a3bd7bb9528e159577f7c2e685cc81a765002e2"

# alt_bn128 field modulus and curve constant (y² = x³ + 3)
_P = 21888242871839275222246405745257275088696311157297823662689037894645226208583
_B = 3

# P ≡ 3 (mod 4), so a square root is one exponentiation —
# the same x^((P+1)/4) the contract's addition chain computes
_SQRT_EXP = (_P + 1) // 4








############################################################
# _bytes32
############################################################
#
# 0x-hex (or raw bytes) → exactly 32 bytes, left-padded;
# condition/question ids arrive both ways.
#
# Used by:
#   - condition_id, collection_id (below)
############################################################

def _bytes32(value):
    if isinstance(value, (bytes, bytearray)):
        raw = bytes(value)
    else:
        raw = bytes.fromhex(value[2:] if value.startswith("0x") else value)
    if len(raw) > 32:
        raise ValueError(f"not a bytes32: {value!r}")
    return raw.rjust(32, b"\0")








############################################################
# condition_id
############################################################
#
# CTHelpers.getConditionId: keccak256(abi.encodePacked(
# oracle, questionId, outcomeSlotCount)) as 0x-hex — what
# CTF ConditionPreparation carries as conditionId.
#
# Used by:
#   - tests/test_discovery.py — proves the event decoding
#     against real ConditionPreparation logs
############################################################

def condition_id(oracle, question_id, outcome_slot_count):
    packed = bytes.fromhex(oracle[2:]) + _bytes32(question_id) + outcome_slot_count.to_bytes(32, "big")
    return "0x" + keccak(packed).hex()








############################################################
# collection_id
############################################################
#
# CTHelpers.getCollectionId(bytes32(0), conditionId,
# indexSet), transcribed step for step from the Solidity:
# hash to a field element, walk x upward until x³ + 3 is a
# square, pick the root whose parity matches the hash's top
# bit, and fold that parity into bit 254 of x (x < P < 2²⁵⁴,
# so the bit is free). Only the root collection (no parent)
# is implemented — Polymarket never nests conditions.
# Costs ~1 ms (one or two modular exponentiations).
#
# Used by:
#   - position_ids (below)
############################################################

def collection_id(condition, index_set):
    x = int.from_bytes(keccak(_bytes32(condition) + index_set.to_bytes(32, "big")), "big")
    odd = x >> 255 != 0

    # The first addmod also reduces the 256-bit hash mod P
    while True:
        x = (x + 1) % _P
        yy = (x * x % _P * x + _B) % _P
        y = pow(yy, _SQRT_EXP, _P)
        if y * y % _P == yy:
            break

    if (odd and y % 2 == 0) or (not odd and y % 2 == 1):
        y = _P - y
    if y % 2 == 1:
        x ^= 1 << 254
    return x.to_bytes(32, "big")








############################################################
# position_id
############################################################
#
# CTHelpers.getPositionId: uint256(keccak256(abi.encodePacked(
# collateralToken, collectionId))) — the ERC-1155 id.
#
# Used by:
#   - position_ids (below)
############################################################

def position_id(collateral, collection):
    return int.from_bytes(keccak(bytes.fromhex(collateral[2:]) + collection), "big")








############################################################
# collection_ids
############################################################
#
# Every outcome's collection id of one condition, in
# outcome order (index sets 1, 2, 4, …). The expensive
# half of a position id — collateral-independent, so a
# caller trying several collaterals computes it once.
#
# Used by:
#   - position_ids (below)
#   - discovery._registered_collateral
############################################################

def collection_ids(condition, outcome_slot_count=2):
    return [collection_id(condition, 1 << i) for i in range(outcome_slot_count)]








############################################################
# position_ids
############################################################
#
# Every outcome's token id of one condition, in outcome
# order: [token1, token2] for a binary market.
#
# Used by:
#   - discovery.build_payload — markets from preparations
#     and resolutions
#   - tests/test_discovery.py — catalog vectors
############################################################

def position_ids(condition, collateral, outcome_slot_count=2):
    return [position_id(collateral, c) for c in collection_ids(condition, outcome_slot_count)]
