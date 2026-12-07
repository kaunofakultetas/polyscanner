############################################################
#  [*] Fills stream — exchange OrderFilled logs → trades
#
#  Decodes every OrderFilled event of the five exchange
#  contracts (V1 and V2 signatures; the V3 exchange emits
#  V2's) into one `trades` row in the parquet tape's exact
#  semantics — verified row by row against the tape on V1
#  and V2 blocks:
#
#    address   = the event's maker (the ORDER SIGNER)
#    role      = 'taker' iff the event's taker is an exchange
#                contract (the taker order's aggregate
#                record), else 'maker'
#    direction = the signer's side: V2 side 0 = BUY; V1 BUY
#                iff makerAssetId = 0 (the signer pays USDC)
#    usd/token = BUY:  maker amount / taker amount
#                SELL: taker amount / maker amount   (÷1e6)
#    price     = usd / token (exact; the tape rounds amounts)
#
#  Extras the tape lacks: token_id, counterparty (the
#  event's taker — the exchange itself on role='taker'
#  rows), fee (÷1e6: on V2 and V3 in USDC in both directions
#  — paid on top of a BUY, out of a SELL's proceeds — on V1
#  in the asset the signer receives, tokens on a BUY),
#  exchange code, source=1.
#
#  That row (COLUMNS) is the fill as the code handles it. The
#  hypertable stores it compactly (STORED_COLUMNS, migration
#  0020): the transaction hash as its 32 bytes, the signer
#  and the counterparty as polyscanner_wallet ids, the three
#  amounts as integer micro-units — a third less disk than
#  the text and float columns it replaced in November 2026.
#  tx_hash, usd_amount, token_amount and fee are virtual
#  columns over the stored ones with the values the old
#  columns held, so readers select and filter by those names
#  as before; a reader after an address joins the registry.
#  copy_rows translates on the way in, RETURNING_SQL on the
#  way out; every signer and counterparty gets its wallet row
#  here, in the transaction that writes its first fill.
#
#  Market attribution (condition_id, nonusdc_side) comes
#  from a market's tokens — its own (MarketToken) and, for a
#  CTF market moved to V3, its V3 ones (TokenAlias): TOKENS_SQL
#  is both. A token not in the catalog yet is written with
#  condition_id NULL and patched by attribute_pending() once
#  discovery has seen its market — the backfill avoids that
#  path altogether by never running ahead of discovery
#  (segments.backfill_limit).
#
#  The V3 exchange joined in the middle of the chain's
#  history, and trades has no key that would refuse a fill
#  read twice. So its fills come by two streams that never
#  overlap: "fills_v3" reads the blocks before the live tail
#  took the exchange in (planned segments, backfill only),
#  and the live "fills" stream reads it from that block on
#  (FillsStream.v3_from, which ingest_live sets from the
#  ledger each tick).
#
#  Stream contract (ingest/segments.py): fetch(rpc, a, b)
#  touches only the network, write(cur, payload) only the
#  database, inside the step's transaction.
############################################################


import csv
import io
import logging
from datetime import datetime, timedelta, timezone

from django.conf import settings
from psycopg2.extras import execute_values

from .contracts import CTF_EXCHANGES, EXCHANGE_CODES, EXCHANGES, TOPIC_FILL_V1, TOPIC_FILL_V2, UNIT, V3_EXCHANGE
from .rpc import RangeTooLarge

logger = logging.getLogger(__name__)

COLUMNS = [
    "time", "block_number", "tx_hash", "log_index", "address", "role", "direction",
    "usd_amount", "token_amount", "price", "condition_id", "nonusdc_side", "token_id",
    "counterparty", "fee", "exchange", "source",
]

# What the hypertable stores for each of them, position by
# position: the hash as bytes, the two addresses as wallet
# ids, the amounts in micro-units (the 6 decimals of USDC
# and of the outcome tokens)
STORED_COLUMNS = [
    "time", "block_number", "tx", "log_index", "wallet_id", "role", "direction",
    "usd_micro", "token_micro", "price", "condition_id", "nonusdc_side", "token_id",
    "counterparty_id", "fee_micro", "exchange", "source",
]

# Row list positions patched by attribution
_CONDITION_ID, _SIDE, _TOKEN_ID = (COLUMNS.index(c) for c in ("condition_id", "nonusdc_side", "token_id"))

# Row list positions translated for storage
_TX, _ADDRESS, _COUNTERPARTY = (COLUMNS.index(c) for c in ("tx_hash", "address", "counterparty"))
_AMOUNTS = tuple(COLUMNS.index(c) for c in ("usd_amount", "token_amount", "fee"))

# A stored row read back in COLUMNS order by a statement's
# RETURNING over the alias t: the virtual columns give the
# hash and the amounts, the registry the two addresses
_ADDRESS_OF = "(SELECT w.address FROM polyscanner_wallet w WHERE w.id = t.{})"
RETURNING_SQL = ", ".join({"address": _ADDRESS_OF.format("wallet_id"),
                           "counterparty": _ADDRESS_OF.format("counterparty_id")}.get(c, "t." + c) for c in COLUMNS)

# Callables (cur, rows) run inside every write transaction
# right after the COPY, with the attributed rows — how the
# analytics app keeps its aggregates exactly-once with the
# facts (registered in analytics.apps.AnalyticsConfig.ready)
ROW_HOOKS = []

# The registry's ids of a list of addresses, and the rows
# for the ones it lacks (execute_values fills the VALUES)
_WALLET_IDS_SQL = "SELECT address, id FROM polyscanner_wallet WHERE address = ANY(%s)"

_WALLET_INSERT_SQL = "INSERT INTO polyscanner_wallet (address) VALUES %s ON CONFLICT (address) DO NOTHING"

# Every token id that names a market's outcome, as a derived
# table to join by token_id: a market's own tokens and the V3
# ids of the CTF markets moved over. Each branch is an index
# probe, so a join through it costs what the one table did.
TOKENS_SQL = """(
    SELECT token_id, market_id, outcome_index FROM polyscanner_markettoken
    UNION ALL
    SELECT token_id, market_id, outcome_index FROM polyscanner_tokenalias
)"""

# The catalog's market and outcome of a list of tokens
_TOKEN_SQL = f"""
    SELECT mt.token_id, m.condition_id, mt.outcome_index
    FROM {TOKENS_SQL} mt
    JOIN polyscanner_market m ON m.id = mt.market_id
    WHERE mt.token_id = ANY(%s::numeric[])
"""








############################################################
# _utc
############################################################
#
# unix seconds → aware UTC datetime, cached: the ~100 fills
# of a block share one timestamp. The cache is dropped
# wholesale past 100k entries.
#
# Used by:
#   - decode_fill (below)
############################################################

_UTC_CACHE = {}


def _utc(stamp):
    moment = _UTC_CACHE.get(stamp)
    if moment is None:
        if len(_UTC_CACHE) > 100_000:
            _UTC_CACHE.clear()
        moment = _UTC_CACHE[stamp] = datetime.fromtimestamp(stamp, timezone.utc)
    return moment








############################################################
# decode_fill
############################################################
#
# One raw log dict → one trades row (a list in COLUMNS
# order, attribution columns still None), or None for logs
# that are not a usable fill: reorg-removed logs, unknown
# topics, zero-token fills, and V1 fills whose two assets
# are both non-USDC (never seen on Polymarket, but a
# division by the wrong amount would be silent). `ts` is
# the block's unix timestamp when the log lacks
# blockTimestamp.
#
# Used by:
#   - FillsStream.fetch (below)
#   - tests/test_decode.py — fixtures from real logs
############################################################

def decode_fill(log, ts=None):
    if log.get("removed"):
        return None

    # ABI words straight off the hex string: word i is
    # data[2 + 64i : 66 + 64i] — no bytes copy (the hot path
    # runs ~1B times over the V2 era)
    topics = log["topics"]
    data = log["data"]

    if topics[0] == TOPIC_FILL_V2:
        buy = int(data[2:66], 16) == 0
        token_id = int(data[66:130], 16)
    elif topics[0] == TOPIC_FILL_V1:
        maker_asset, taker_asset = int(data[2:66], 16), int(data[66:130], 16)
        if (maker_asset == 0) == (taker_asset == 0):
            logger.warning("V1 fill without exactly one USDC leg: %s/%s", log["transactionHash"], log["logIndex"])
            return None
        buy = maker_asset == 0
        token_id = taker_asset if buy else maker_asset
    else:
        return None

    maker_amount, taker_amount, fee = int(data[130:194], 16), int(data[194:258], 16), int(data[258:322], 16)
    usd, tok = (maker_amount, taker_amount) if buy else (taker_amount, maker_amount)
    if tok == 0:
        return None

    taker = "0x" + topics[3][-40:].lower()
    stamp = int(log["blockTimestamp"], 16) if log.get("blockTimestamp") else ts

    return [
        _utc(stamp),
        int(log["blockNumber"], 16),
        log["transactionHash"][2:].lower(),  # tx_hash is the 64 hex digits, no 0x
        int(log["logIndex"], 16),
        "0x" + topics[2][-40:].lower(),
        "taker" if taker in EXCHANGE_CODES else "maker",
        "BUY" if buy else "SELL",
        usd / UNIT,
        tok / UNIT,
        usd / tok,
        None, None,
        token_id,
        taker,
        fee / UNIT,
        EXCHANGE_CODES[log["address"].lower()],
        1,
    ]








############################################################
# fetch_fill_logs
############################################################
#
# The OrderFilled logs of [a, b] from `exchanges` (every
# exchange unless told otherwise), asked `window` blocks at a
# time (SCANNER_CHUNK_SIZE — the provider's cap, so a long
# backfill step costs no refused calls); on a range refusal
# the window is halved recursively, so any RPC tier works —
# a single block that is still refused is a real error and
# propagates.
#
# Used by:
#   - FillsStream.fetch, V3FillsStream.fetch (below)
#   - ingest/verify.py — the chain side of a sampled window
############################################################

def fetch_fill_logs(rpc, a, b, window=None, exchanges=EXCHANGES):
    if window and b - a + 1 > window:
        logs = []
        for start in range(a, b + 1, window):
            logs += fetch_fill_logs(rpc, start, min(start + window - 1, b), exchanges=exchanges)
        return logs
    try:
        return rpc.get_logs(exchanges, [[TOPIC_FILL_V1, TOPIC_FILL_V2]], a, b)
    except RangeTooLarge:
        if a == b:
            raise
        mid = (a + b) // 2
        return (fetch_fill_logs(rpc, a, mid, exchanges=exchanges)
                + fetch_fill_logs(rpc, mid + 1, b, exchanges=exchanges))








############################################################
# TokenIndex
############################################################
#
# token_id → (condition_id, nonusdc_side) with a
# per-process cache, over a market's own tokens and its
# aliases (TOKENS_SQL). Misses are NOT cached — discovery
# may add the token a minute later.
# The cache is dropped wholesale past 500k entries.
#
# Used by:
#   - FillsStream.write (below)
############################################################

class TokenIndex:

    def __init__(self):
        self.cache = {}


    def resolve(self, cur, token_ids):
        missing = [t for t in token_ids if t not in self.cache]
        if missing:
            cur.execute(_TOKEN_SQL, ([str(t) for t in missing],))
            for token, condition_id, outcome_index in cur.fetchall():
                self.cache[int(token)] = (condition_id, "token1" if outcome_index == 0 else "token2")
        if len(self.cache) > 500_000:
            self.cache = {t: self.cache[t] for t in token_ids if t in self.cache}
        return self.cache








############################################################
# wallet_ids
############################################################
#
# address → polyscanner_wallet id for every address given,
# a row inserted for each the registry lacks — in address
# order, so two writers meeting the same new wallets take
# them in one sequence and cannot deadlock (the order
# analytics/deltas.py upserts in). Read first, since nearly
# every address of a step is known; a wallet another writer
# inserts in between is waited for by the insert and found
# by the second read.
#
# Used by:
#   - copy_rows (below)
#   - polyscanner/tests/test_storage.py
############################################################

def wallet_ids(cur, addresses):
    addresses = sorted(addresses)
    cur.execute(_WALLET_IDS_SQL, [addresses])
    ids = dict(cur.fetchall())
    missing = [address for address in addresses if address not in ids]
    if missing:
        execute_values(cur.cursor, _WALLET_INSERT_SQL, [(address,) for address in missing], page_size=1000)
        cur.execute(_WALLET_IDS_SQL, [missing])
        ids.update(cur.fetchall())
    return ids








############################################################
# stored_row
############################################################
#
# One trades row (COLUMNS order) → the values the hypertable
# stores for it (STORED_COLUMNS order): the hash as a bytea
# literal, the wallet ids from `ids`, the amounts as integer
# micro-units. The amounts come back exactly: each is a
# whole number of micro-units divided by 10^6, and the
# virtual columns divide it again the same way.
#
# Used by:
#   - copy_rows (below)
############################################################

def stored_row(row, ids):
    stored = list(row)
    stored[_TX] = "\\x" + row[_TX].removeprefix("0x")
    stored[_ADDRESS] = ids[row[_ADDRESS]]
    if row[_COUNTERPARTY] is not None:
        stored[_COUNTERPARTY] = ids[row[_COUNTERPARTY]]
    for position in _AMOUNTS:
        if row[position] is not None:
            stored[position] = round(row[position] * UNIT)
    return stored








############################################################
# copy_rows
############################################################
#
# COPY a list of trades rows (COLUMNS order) into the
# hypertable, as stored_row translates them — their wallets
# registered first. None becomes an unquoted empty CSV
# field, which COPY reads as NULL; datetimes carry their
# +00:00 offset, so the session time zone cannot shift them.
#
# Used by:
#   - FillsStream.write (below)
#   - the tests' fixtures (analytics/tests/support.py)
############################################################

def copy_rows(cur, rows):
    ids = wallet_ids(cur, {row[_ADDRESS] for row in rows}
                     | {row[_COUNTERPARTY] for row in rows if row[_COUNTERPARTY] is not None})
    buf = io.StringIO()
    csv.writer(buf).writerows(stored_row(row, ids) for row in rows)
    buf.seek(0)
    cur.cursor.copy_expert(f"COPY trades ({', '.join(STORED_COLUMNS)}) FROM STDIN WITH (FORMAT csv)", buf)








############################################################
# FillsStream
############################################################
#
# The "fills" stream for segments.run_step: fetch decodes
# (network only), write attributes + COPYs (database only).
# `unattributed` counts rows written with condition_id NULL
# over the stream's lifetime (step logs, health).
#
# `v3_from` is the first block whose V3 exchange fills are
# this stream's to read (None: none are yet). Below it the
# stream reads the four CTF exchanges only — the V3 fills of
# those blocks belong to the "fills_v3" segments — and from
# it on all five in one call; a step that straddles it reads
# the V3 exchange for its upper part alone. The owner sets
# it (ingest_live, from segments.v3_fills_from); a stream
# nobody told reads no V3 fill.
#
# Used by:
#   - ingest_live command — the live tail
#   - backfill management command — STREAMS["fills"]
############################################################

class FillsStream:
    name = "fills"


    def __init__(self):
        self.tokens = TokenIndex()
        self.unattributed = 0
        self.v3_from = None


    def logs(self, rpc, a, b):
        window = settings.SCANNER_CHUNK_SIZE
        if self.v3_from is None or b < self.v3_from:
            return fetch_fill_logs(rpc, a, b, window=window, exchanges=CTF_EXCHANGES)
        if a >= self.v3_from:
            return fetch_fill_logs(rpc, a, b, window=window)
        return (fetch_fill_logs(rpc, a, b, window=window, exchanges=CTF_EXCHANGES)
                + fetch_fill_logs(rpc, self.v3_from, b, window=window, exchanges=[V3_EXCHANGE]))


    def fetch(self, rpc, a, b):
        logs = self.logs(rpc, a, b)
        stamps = {}
        if any(not log.get("blockTimestamp") for log in logs):
            stamps = rpc.block_timestamps({int(log["blockNumber"], 16) for log in logs})
        rows = []
        for log in logs:
            row = decode_fill(log, stamps.get(int(log["blockNumber"], 16)))
            if row is not None:
                rows.append(row)
        return rows


    def write(self, cur, rows):
        if not rows:
            return 0
        known = self.tokens.resolve(cur, {row[_TOKEN_ID] for row in rows})
        attributed = []
        for row in rows:
            hit = known.get(row[_TOKEN_ID])
            if hit is None:
                self.unattributed += 1
                continue
            row[_CONDITION_ID], row[_SIDE] = hit
            attributed.append(row)
        copy_rows(cur, rows)
        for hook in ROW_HOOKS:
            hook(cur, attributed)
        return len(rows)








############################################################
# V3FillsStream
############################################################
#
# The "fills_v3" stream: the V3 exchange's fills, and only
# its, over the blocks before the live tail carried them —
# planned segments that end where FillsStream.v3_from begins.
# Decoding, attribution and the write are FillsStream's.
#
# Used by:
#   - backfill management command — STREAMS["fills_v3"]
############################################################

class V3FillsStream(FillsStream):
    name = "fills_v3"


    def logs(self, rpc, a, b):
        return fetch_fill_logs(rpc, a, b, window=settings.SCANNER_CHUNK_SIZE, exchanges=[V3_EXCHANGE])








############################################################
# attribute_pending
############################################################
#
# Patches chain rows written before their market was known
# (condition_id NULL) from the market's tokens (TOKENS_SQL),
# and hands the patched rows to ROW_HOOKS in the same
# transaction — the aggregates see every fill exactly once,
# late or not.
# Restricted to the last `days` so it only ever touches
# recent chunks; the partial index trades_unattributed_idx
# makes the NULL rows cheap to find. Returns rows patched.
#
# The bound is a literal timestamp, not now() − interval:
# only a constant lets the planner leave older chunks out —
# otherwise the UPDATE takes a row lock on EVERY chunk and
# waits out any compression running anywhere (an hour per
# week-chunk), stalling the compressions queued behind it.
# The default 7 days is the compression age, so attribution
# never contends with compress_backfilled or the policy.
#
# Used by:
#   - attribute_pending command — cron, every 5 minutes
############################################################

def attribute_pending(cur, days=7):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    cur.execute(f"""
        UPDATE trades t
        SET condition_id = m.condition_id,
            nonusdc_side = CASE mt.outcome_index WHEN 0 THEN 'token1' ELSE 'token2' END
        FROM {TOKENS_SQL} mt
        JOIN polyscanner_market m ON m.id = mt.market_id
        WHERE t.condition_id IS NULL
          AND t.source = 1
          AND t.token_id = mt.token_id
          AND t.time > %s
        RETURNING {RETURNING_SQL}
    """, (since,))
    patched = [list(row) for row in cur.fetchall()]
    for hook in ROW_HOOKS:
        hook(cur, patched)
    return len(patched)
