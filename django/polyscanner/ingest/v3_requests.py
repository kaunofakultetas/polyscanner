############################################################
#  [*] V3 requests — what a market's creation call says
#
#  A V3 market begins as a request to the oracle
#  (contracts.V3_ORACLE): one initializeRequest call names
#  the request id, the contract that will hold its
#  conditions, the reporter module that will answer it and
#  that module's parameters. The oracle's events repeat the
#  id and the module's address, but NOT the parameters — and
#  for a price market ("Up or Down") the parameters are the
#  whole market: the feed, the window's length and its
#  start. They are on chain in one place only, the input of
#  the transaction that made the request.
#
#  That input is an ERC-4337 bundle: handleOps carries the
#  resolver account's operation, which carries the call, as
#  bytes inside bytes — so the call starts at no fixed
#  offset, and one bundle may hold several. initialized_
#  requests finds every place the call's selector occurs and
#  decodes what follows as the call's argument,
#
#    (bytes29 request, uint8, address conditions, uint16,
#     (address, bytes)[] reporters, uint16,
#     (address, bytes)[] disputers, uint16, address, bytes,
#     uint32, address resolver)
#
#  dropping a place that does not decode — the four bytes
#  can occur by chance. The caller holds the result against
#  the transaction's RequestInitialized events, which say
#  how many requests there really were.
#
#  The decoder is written out here (a dozen head words and
#  two arrays), checked against eth_abi's reading of real
#  transactions in tests/test_v3.py: every offset is bounded
#  by the input's length, since the bytes are a stranger's.
############################################################


# initializeRequest's selector — the first four bytes of the
# keccak hash of its signature (tests/test_v3.py recomputes
# it)
SELECTOR = bytes.fromhex("6a01a72b")

# The argument's head: twelve 32-byte words, of which these
# are read (position × 32 from the tuple's start)
_REQUEST, _CONDITIONS, _REPORTERS, _RESOLVER = 0, 64, 128, 352

# More modules than this on one request is not a request
_MAX_MODULES = 8

# The widest window a price market may name, and the years a
# window's start may fall in (unix seconds: 2020 to 2100)
_MAX_SECONDS = 31 * 86400
_START_RANGE = (1_577_836_800, 4_102_444_800)








############################################################
# _word / _address
############################################################
#
# The 32-byte word at `at` as a number, and as an address
# (its low 20 bytes, the high 12 being zero). A word past
# the end of the input, or an address with anything in its
# high bytes, is a ValueError — the mark of a place that is
# not the call.
#
# Used by:
#   - _modules, _request (below)
############################################################

def _word(raw, at):
    if at < 0 or at + 32 > len(raw):
        raise ValueError("a word past the end of the input")
    return int.from_bytes(raw[at:at + 32], "big")


def _address(raw, at):
    if _word(raw, at) >> 160:
        raise ValueError("not an address")
    return "0x" + raw[at + 12:at + 32].hex()








############################################################
# _modules
############################################################
#
# An (address, bytes)[] whose encoding starts at `at`: the
# count, one offset per element, and at each offset the
# address and the offset of its bytes (length, then the
# bytes themselves). Returns [(address, bytes), …].
#
# Used by:
#   - _request (below)
############################################################

def _modules(raw, at):
    count = _word(raw, at)
    if count > _MAX_MODULES:
        raise ValueError("too many modules")
    modules = []
    for i in range(count):
        item = at + 32 + _word(raw, at + 32 + 32 * i)
        data = item + _word(raw, item + 32)
        length = _word(raw, data)
        if data + 32 + length > len(raw):
            raise ValueError("module data past the end of the input")
        modules.append((_address(raw, item), raw[data + 32:data + 32 + length]))
    return modules








############################################################
# _request
############################################################
#
# The call's argument, read from `at` — the byte after the
# selector, where the offset of the tuple stands. The
# request id is a bytes29: left-aligned in its word, the
# last three bytes zero, the first one a kind.
#
# Used by:
#   - initialized_requests (below)
############################################################

def _request(raw, at):
    start = at + _word(raw, at)
    _word(raw, start + _RESOLVER)
    request = raw[start + _REQUEST:start + _REQUEST + 32]
    if request[29:] != bytes(3) or request[0] == 0:
        raise ValueError("not a request id")
    return {
        "request": request[:29].hex(),
        "kind": request[0],
        "conditions": _address(raw, start + _CONDITIONS),
        "reporters": _modules(raw, start + _word(raw, start + _REPORTERS)),
        "resolver": _address(raw, start + _RESOLVER),
    }








############################################################
# initialized_requests
############################################################
#
# Every initializeRequest call inside a transaction's input
# (0x-hex), in the order they stand: a list of
#
#    request     the 29-byte id as hex, no 0x
#    kind        its first byte (v3_ids.BINARY, …)
#    conditions  the contract that holds its conditions
#    reporters   [(module address, its parameters as bytes)]
#    resolver    the account that may resolve it
#
# Empty when the input holds none.
#
# Used by:
#   - ingest/discovery_v3.py — the price requests of a step
#   - tests/test_v3.py
############################################################

def initialized_requests(call_data):
    raw = bytes.fromhex(call_data.removeprefix("0x"))
    found = []
    at = raw.find(SELECTOR)
    while at >= 0:
        try:
            found.append(_request(raw, at + 4))
        except ValueError:
            pass
        at = raw.find(SELECTOR, at + 1)
    return found








############################################################
# price_window
############################################################
#
# The price reporter's parameters (contracts.V3_PRICE_
# REPORTER, 96 bytes) → (feed, seconds, start): the feed's
# name as the contract spells it, the window's length, and
# the unix second the window opens. The market asks whether
# the feed stands higher at start + seconds than at start.
# None for bytes of any other shape — a feed that is not
# plain text, a length or a start outside what a market can
# mean.
#
# Used by:
#   - ingest/discovery_v3.py — a price market's window
#   - tests/test_v3.py
############################################################

def price_window(data):
    if len(data) != 96:
        return None
    feed = data[:32].rstrip(b"\0")
    if not feed or not feed.isascii() or not feed.decode("ascii").replace("_", "").isalnum():
        return None
    seconds = int.from_bytes(data[32:64], "big")
    start = int.from_bytes(data[64:96], "big")
    if not 0 < seconds <= _MAX_SECONDS or not _START_RANGE[0] <= start < _START_RANGE[1]:
        return None
    return feed.decode("ascii"), seconds, start
