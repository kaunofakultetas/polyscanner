############################################################
#  [*] V3 ids — requests, conditions and positions
#
#  The 2026 contract generation (contracts.V3_*) does not
#  hash its ids the way the Gnosis CTF does (ctf_ids.py): it
#  builds them by appending, and each one is the prefix of
#  the next —
#
#    request    29 bytes   kind ‖ 16-byte key ‖ 12 more bytes
#                          — what the oracle is asked
#                          (RequestInitialized)
#    condition  31 bytes   request ‖ question index (2 bytes)
#                          — what resolves (ConditionResolved)
#    position   32 bytes   condition ‖ outcome index (1 byte)
#                          — the ERC-1155 id a fill carries
#
#  The first byte is the kind, and there are three:
#
#    1  a binary market. The 12 bytes after the key are zero,
#       the question index is zero, the outcome index is 0 or
#       1 — one request, one condition, two positions.
#    2  a group of questions under one request (a match's
#       "home / draw / away", an exact score). The first two
#       of the 12 bytes count its questions — 128 when the
#       group is open-ended and may be given more later — the
#       other ten are zero; the question index tells the
#       questions apart, and each has its two positions.
#    3  a parlay: a condition put together from positions of
#       the other two kinds (its legs), which no oracle is
#       asked about. Laid out like kind 1 — key, fourteen
#       zero bytes, outcome 0 ("every leg wins") or 1.
#
#  Whatever the kind, the position of outcome 0 is the
#  condition id written in 32 bytes and the position of
#  outcome 1 is that number plus one.
#
#  The catalog keeps a V3 market under its condition id
#  written the way an event topic carries it: the 31 bytes
#  left-aligned in 32, as 0x-hex. That is the same width as
#  a CTF condition id, so every reader of condition_id takes
#  it as it is, and the two cannot collide — a CTF id is a
#  hash, this one has at least ten zero bytes in a fixed
#  place. A group is kept (on its Event row) under its
#  request id written the same way.
#
#  A CTF condition moved over to V3 (MigrationCondition-
#  Registered) keeps its market. A binary one's V3 key is the
#  LOW 16 bytes of its CTF condition id; a neg-risk
#  question's is the low 16 bytes of its group's neg-risk
#  id, with the question's index where the CTF had it.
############################################################


# The kind byte of a binary market, of a group's question
# and of a parlay
BINARY = 1
GROUP = 2
PARLAY = 3

# Byte positions inside the 32 bytes of a position id
_KEY_END = 17
_REQUEST_END = 29

# The 14 bytes between the key and the outcome index of a
# binary market and of a parlay, all zero
_PLAIN_ZEROS = bytes(14)

# The bytes of a group's request no id uses: ten zero bytes
# after the count of its questions
_GROUP_ZEROS = slice(19, 29)

# kind() as SQL over a numeric token id column, for the
# statements that must tell V3 ids apart inside the database
# (a LIMIT would otherwise fill up with them): the id's top
# byte by range, its run of zero bytes by div and mod, its
# outcome index by mod. The {column} is the caller's;
# tests/test_discovery_v3.py holds the three expressions to
# kind() on real ids.
_TOP = 1 << 248
_PLAIN_SQL = (f"({{column}} >= {{kind}} * {_TOP} AND {{column}} < ({{kind}} + 1) * {_TOP}"
              f" AND mod(div({{column}}, 256), {1 << 112}) = 0 AND mod({{column}}, 256) <= 1)")
BINARY_TOKEN_SQL = _PLAIN_SQL.replace("{kind}", str(BINARY))
PARLAY_TOKEN_SQL = _PLAIN_SQL.replace("{kind}", str(PARLAY))
GROUP_TOKEN_SQL = (f"({{column}} >= {GROUP * _TOP} AND {{column}} < {(GROUP + 1) * _TOP}"
                   f" AND mod(div({{column}}, {1 << 24}), {1 << 80}) = 0 AND mod({{column}}, 256) <= 1)")








############################################################
# kind
############################################################
#
# The V3 kind of a token id (a fill's tokenId, an int), or
# None for an id that is not V3's — a CTF position id. The
# test is the layout: a kind byte this generation uses, the
# run of zero bytes its ids carry in that place and an
# outcome index of 0 or 1. A CTF id is a keccak hash, which
# shows ten given zero bytes with a chance no chain will
# ever meet.
#
# Used by:
#   - condition_kind, position, binary_position (below)
#   - ingest/discovery_v3.py — a parlay's legs
#   - tests/test_v3.py
############################################################

def kind(token_id):
    raw = token_id.to_bytes(32, "big")
    if raw[31] > 1:
        return None
    if raw[0] in (BINARY, PARLAY):
        return raw[0] if raw[_KEY_END:31] == _PLAIN_ZEROS else None
    if raw[0] == GROUP:
        return GROUP if raw[_GROUP_ZEROS] == bytes(10) else None
    return None








############################################################
# condition_kind
############################################################
#
# The kind of a condition id as an event topic carries it
# and the catalog keeps it (32 bytes, 0x-hex), or None for
# what is no V3 condition: the layout must be a kind's and
# the byte that pads the 31 to 32 must be zero.
#
# Used by:
#   - group_of (below)
#   - ingest/discovery_v3.py — every condition an event names
#   - tests/test_v3.py
############################################################

def condition_kind(condition):
    number = int(condition, 16)
    return None if number % 256 else kind(number)








############################################################
# position / binary_position
############################################################
#
# A V3 token id → (condition id, outcome index): the
# condition id as the catalog keeps it, the index 0 or 1.
# None for every other id — a CTF position. binary_position
# answers for a binary market's token only, None for the
# other two kinds as well.
#
# Used by:
#   - tests/test_v3.py, tests/test_discovery_v3.py
############################################################

def position(token_id):
    if kind(token_id) is None:
        return None
    raw = token_id.to_bytes(32, "big")
    return "0x" + raw[:31].hex() + "00", raw[31]


def binary_position(token_id):
    return position(token_id) if kind(token_id) == BINARY else None








############################################################
# position_ids
############################################################
#
# Both token ids of a V3 condition, in outcome order:
# [token1, token2] — the condition id as a number, and that
# number plus one.
#
# Used by:
#   - ingest/discovery_v3.py — a market's tokens, a moved
#     condition's aliases
#   - tests/test_v3.py
############################################################

def position_ids(condition):
    first = int(condition, 16)
    return [first, first + 1]








############################################################
# request_condition
############################################################
#
# A binary request id (the 29 bytes of RequestInitialized
# and of the call that makes it, as hex with or without 0x)
# → its one condition id, the question index being zero.
# None for a request of another kind or of another shape —
# a group's request has as many conditions as questions,
# and each is named by the event that brings its text.
#
# Used by:
#   - ingest/discovery_v3.py — requests and price reports
#   - tests/test_v3.py
############################################################

def request_condition(request):
    raw = bytes.fromhex(request.removeprefix("0x"))[:_REQUEST_END].ljust(_REQUEST_END, b"\0")
    if raw[0] != BINARY or raw[_KEY_END:] != bytes(12):
        return None
    return "0x" + raw.hex() + "000000"








############################################################
# group_of
############################################################
#
# The group a question's condition belongs to, as the catalog
# keeps it on the group's Event row: the condition's request
# id written in 32 bytes. None for a condition of another
# kind.
#
# Used by:
#   - ingest/discovery_v3.py — a question's event
#   - tests/test_v3.py
############################################################

def group_of(condition):
    if condition_kind(condition) != GROUP:
        return None
    return "0x" + int(condition, 16).to_bytes(32, "big")[:_REQUEST_END].hex() + "000000"








############################################################
# migrated_condition
############################################################
#
# The V3 condition id of a binary CTF condition that was
# moved over: kind 1 and the low 16 bytes of the CTF id as
# the key. The core announces the pair itself (Migration-
# ConditionRegistered); this is the rule behind it, so a
# pair that does not follow it can be told. A moved neg-risk
# question has no such rule to check from its condition id
# alone — its key comes from its group's id.
#
# Used by:
#   - ingest/discovery_v3.py — logs a pair off the rule
#   - tests/test_v3.py
############################################################

def migrated_condition(ctf_condition):
    low = bytes.fromhex(ctf_condition.removeprefix("0x"))[16:]
    return "0x01" + low.hex() + "00" * 15
