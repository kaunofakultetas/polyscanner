############################################################
#  [*] Contracts — Polymarket's Polygon addresses and topics
#
#  Every address is stored LOWERCASE (raw JSON-RPC logs are
#  compared as strings). Topic hashes are precomputed
#  literals; tests/test_decode.py recomputes each one from
#  its signature so a typo cannot survive.
#
#  Exchange history, verified on chain (2026-09-27):
#
#    V1 CTF / NegRisk exchanges — every trade until block
#      ~86,128,650 (2026-04-28 11:57 UTC); a trickle after
#    V2 CTF / NegRisk exchanges — deployed at 84,902,353 /
#      85,058,176, all trading from 86,128,697 on
#    V3 exchange — deployed at 87,479,471 (2026-05-26), first
#      fill at 87,857,405 (2026-06-03): parlays and groups of
#      questions at first, binary markets from 2026-11-23,
#      every crypto Up/Down market from 2026-12-01 19:00 UTC.
#      It trades the 2026 generation's own tokens (below),
#      not CTF positions
#
#  The parquet tape is exact up to CUTOVER_BLOCK and
#  defective after it (not one V2 SELL fill — its builder
#  never decoded V2 sells), so everything from CUTOVER_BLOCK
#  on is decoded from chain instead.
############################################################


# Exchange contracts, with the smallint code stored in
# trades.exchange
V1_CTF_EXCHANGE = "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e"
V1_NEGRISK_EXCHANGE = "0xc5d563a36ae78145c45a50134d48a1215220f80a"
V2_CTF_EXCHANGE = "0xe111180000d2663c0091e4f400237545b87b996b"
V2_NEGRISK_EXCHANGE = "0xe2222d279d744050d28e00520010520000310f59"
V3_EXCHANGE = "0xe3333700ca9d93003f00f0f71f8515005f6c00aa"

EXCHANGE_CODES = {
    V1_CTF_EXCHANGE: 1,
    V1_NEGRISK_EXCHANGE: 2,
    V2_CTF_EXCHANGE: 3,
    V2_NEGRISK_EXCHANGE: 4,
    V3_EXCHANGE: 5,
}
EXCHANGES = list(EXCHANGE_CODES)

# The four that trade CTF positions — what the fills stream
# read alone until the live tail took the V3 exchange in
# (segments.v3_fills_from), and the only ones that ever
# registered a token pair
CTF_EXCHANGES = [V1_CTF_EXCHANGE, V1_NEGRISK_EXCHANGE, V2_CTF_EXCHANGE, V2_NEGRISK_EXCHANGE]

# Gnosis ConditionalTokens (CTF) — the ERC-1155 outcome
# tokens, condition preparation and resolution
CTF_CONTRACT = "0x4d97dcd97ec945f40cf65f87097ace5ea0476045"

# OrderFilled(bytes32 indexed orderHash, address indexed maker, address indexed taker,
#             uint256 makerAssetId, uint256 takerAssetId,
#             uint256 makerAmountFilled, uint256 takerAmountFilled, uint256 fee)
TOPIC_FILL_V1 = "0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6"

# OrderFilled(bytes32 indexed orderHash, address indexed maker, address indexed taker,
#             uint8 side, uint256 tokenId, uint256 makerAmountFilled,
#             uint256 takerAmountFilled, uint256 fee, bytes32 builder, bytes32 metadata)
# — recovered from live topic0 (the V2 ABI is unverified on Polygonscan);
# the V3 exchange emits the same event
TOPIC_FILL_V2 = "0xd543adfd945773f1a62f74f0ee55a5e3b9b1a28262980ba90b1a89f2ea84d8ee"

# The 2026 generation ("V3"): a third exchange with outcome
# tokens, condition contracts and an oracle of its own —
# none of it on the Gnosis CTF. Every address is a 61-byte
# ERC-1967 proxy; the exchange, the tokens and the condition
# contracts were deployed on 2026-05-26 (from block
# 87,479,409), the oracle with its reporters on 2026-08-27
# (92,766,000 to 92,768,041). The exchange emits the V2
# OrderFilled unchanged and charges its fee the same way.
# ingest/v3_ids.py tells how the ids are built.
#
#   V3_CONDITIONS         binary markets: split, merge,
#                         redeem, resolve
#   V3_GROUPS             the same for groups of questions
#   V3_PARLAYS            the same for parlays, which it
#                         also puts together: a condition
#                         made of positions of the other two
#                         and resolved by nobody — it pays
#                         what its legs paid
#   V3_ORACLE             takes a market's request and its
#                         resolution
#   V3_QUESTION_REPORTER  answers a question through the
#                         optimistic oracle below
#   V3_PRICE_REPORTER     answers "higher at the end of the
#                         window than at its start?" from a
#                         price feed
#   V3_OPTIMISTIC_ORACLE  holds a question's text, as JSON
V3_TOKENS = "0x006f54f7f9a22e0000cc2ab60031000000ae9fef"
V3_CONDITIONS = "0x1000008dd9001b968442c1000017eae6e0da00ba"
V3_GROUPS = "0x200000900045e3b6259600682756002200028933"
V3_PARLAYS = "0x30000034706c7d8e12009dab006be20000c031a8"
V3_ORACLE = "0x0a0a0a0a8b00c51b7d810501b03f230028c04a87"
V3_QUESTION_REPORTER = "0x000012e0009c84078c4924fba808a41b9f67527f"
V3_PRICE_REPORTER = "0xc12ec12e0000326890ca5560def5eb5c22b16814"
V3_OPTIMISTIC_ORACLE = "0x53703dd6129d723066b6362510e5ae2fecd48218"

# The V3 events read so far — names and signatures are the
# verified contracts', found by topic0 in a public signature
# database (tests/test_v3.py recomputes every hash):
#
# RequestInitialized(bytes29 indexed request, …) — the
# oracle's, one per new market request
TOPIC_V3_REQUEST = "0x3f540a7f583087a9dcc5ae409a9757c451baede9df196f29fb15fe29fe2662c9"
# ReporterModuleAdded(bytes29 indexed request, address
# indexed reporter) — the oracle's, naming who will answer
TOPIC_V3_REPORTER = "0xc14be9714cff6af699b94f2fa548a5a69ca0997966844840847cf531f82102e0"
# RequestRegistered(bytes32 indexed request, address indexed
# requester, bytes32 indexed identifier, bytes ancillary,
# uint64, uint64) — the optimistic oracle's: a question's
# JSON text. Its first topic is the question's condition in
# 32 bytes: a binary request and its one condition read the
# same there, a group's question carries its index
TOPIC_V3_QUESTION = "0x459464e3d93204e986f0b20e33596daba585b1f37d5afe1eb1821551f7cb6f49"
# RequestReported(bytes29 indexed request, bytes32 indexed,
# int192 open, int192 close, uint256 payout) — the price
# reporter's: both prices of a window (18 decimals)
TOPIC_V3_PRICE_REPORTED = "0xdc53ded0d26e27b31f5cf0e3d4c9c4bbf186d45abf6b5f88af0b1534bfbe677f"
# ConditionResolved(bytes31 indexed condition, uint256[]
# payouts) — V3_CONDITIONS' and V3_GROUPS'
TOPIC_V3_RESOLVED = "0xe560c1a2847d4cf2e66de11fe592605556989449f38cc3ab96e2e287daa68caa"
# MigrationConditionRegistered(bytes31 indexed condition,
# bytes32 indexed ctfCondition) — V3_CONDITIONS' and
# V3_GROUPS': a CTF condition moved over, with its V3 id
TOPIC_V3_MIGRATED = "0x0da49435dfd3b856758ee0b1a2500f1e8062fed24dd654594af9fa163cc5bcb4"
# CombinatorialConditionPrepared(bytes31 indexed condition,
# uint256[] positions) — V3_PARLAYS': a new parlay and the
# positions it is made of, in the transaction of its first
# fill
TOPIC_V3_PARLAY = "0x51c89d7ee51515f7235e928930da7f81be08212bc14870a6a37c64744492db96"

# The first block of V3: its token contract's deployment,
# the earliest of the generation — where the history of its
# events begins (discovery_v3)
V3_FIRST_BLOCK = 87_479_409

# The V1→V2 switch: tape rows at or after this block are
# replaced by chain-decoded rows
CUTOVER_BLOCK = 86_128_600

# The last block of the parquet catalog snapshot — markets
# created up to here are in MarketToken without discovery
CATALOG_SNAPSHOT_BLOCK = 86_395_537

# USDC and outcome tokens both have 6 decimals
UNIT = 1_000_000
