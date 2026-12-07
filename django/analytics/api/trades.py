############################################################
#  [*] Trades pages — keyset pagination over the hypertable
#
#  The only place the API reads raw fills. A page is always
#  one filter (the wallet or the market), a bounded
#  [since, until) window passed as literals (so TimescaleDB
#  excludes chunks at plan time), newest first, LIMIT n+1
#  to learn whether more rows exist, and a keyset cursor on
#  (time, tx_hash, log_index) — unique (one row per
#  OrderFilled event) and totally ordered. Never OFFSET: on
#  compressed chunks every skipped row would be
#  decompressed. The callers bound the windows; their
#  banners say how and why.
#
#  Cursor wire format: "<epoch µs>_<tx_hash>_<log_index>" of
#  the last row served, the hash as the tx_hash column gives
#  it (64 hex digits). Clients treat it as opaque and pass a
#  page's next_cursor back unchanged, together with the same
#  since/until.
#
#  A fill stores its signer and its counterparty as
#  polyscanner_wallet ids (polyscanner migration 0020): a
#  page is filtered by the wallet's id, cut to its rows, and
#  only then joined to the registry for the two addresses.
#
#  Compressed chunks are ordered by (condition_id, time)
#  (polyscanner migration 0010): a market's batches are an
#  index range of the compressed chunk, a wallet's are not —
#  wallet pages go market by market (wallet_trades_page).
############################################################


import re
from datetime import datetime, timedelta, timezone

from .common import ApiError, fetch, rnd, to_api


# What a page reads from the hypertable: the hash and the
# amounts through their virtual columns, the two wallets as
# ids
TRADE_COLUMNS = (
    "time, block_number, tx_hash, log_index, wallet_id, role, direction, usd_amount, token_amount, price, "
    "condition_id, nonusdc_side, token_id, counterparty_id, fee, exchange, source"
)

# A page's rows ({page}: the ordered, limited query) with
# the addresses their wallet ids stand for, in page order
ADDRESSED_SQL = """
    SELECT p.*, wa.address, wc.address AS counterparty
    FROM ({page}) p
    JOIN polyscanner_wallet wa ON wa.id = p.wallet_id
    LEFT JOIN polyscanner_wallet wc ON wc.id = p.counterparty_id
    ORDER BY p.time DESC, p.tx_hash DESC, p.log_index DESC
"""

# The hash: 64 hex digits — a cursor issued before November
# 2026 may carry the 0x some tape rows were stored with
CURSOR_RE = re.compile(r"([0-9]{1,19})_((?:0x)?[0-9a-f]{1,64})_([0-9]{1,9})")

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

# Raw-fill pages get more time than catalog reads: the
# newest compressed chunk of a very active wallet can hold
# hundreds of thousands of its rows, all sorted for page 1
TRADES_TIMEOUT_MS = 10000








############################################################
# encode_cursor
############################################################
#
# The last served row → its keyset cursor. Time travels as
# integer microseconds since the epoch, so the round trip
# through decode_cursor is exact whatever the column
# precision.
#
# Used by:
#   - _page (below) — next_cursor
############################################################

def encode_cursor(row):
    micros = (row["time"] - EPOCH) // timedelta(microseconds=1)
    return f"{micros}_{row['tx_hash']}_{row['log_index']}"








############################################################
# decode_cursor
############################################################
#
# The ?cursor= parameter → (time, tx_hash, log_index), or
# None when absent. Anything that is not exactly what
# encode_cursor produced is a 400. The hash comes back as
# the column gives it — without the 0x an old cursor may
# carry — so the keyset comparison meets the column's own
# values.
#
# Used by:
#   - markets_views.market_trades
#   - wallets_views.wallet_trades
############################################################

def decode_cursor(raw):
    raw = (raw or "").strip().lower()
    if not raw:
        return None
    match = CURSOR_RE.fullmatch(raw)
    if not match:
        raise ApiError(400, "cursor is malformed — pass the previous page's next_cursor unchanged")
    micros, tx_hash, log_index = match.groups()
    try:
        at = EPOCH + timedelta(microseconds=int(micros))
    except OverflowError:
        raise ApiError(400, "cursor is malformed — pass the previous page's next_cursor unchanged")
    return at, tx_hash.removeprefix("0x"), int(log_index)








############################################################
# trade_row
############################################################
#
# One trades row as the API shows it. Tape rows (source
# NULL) have no token_id / counterparty / fee / exchange;
# unattributed chain rows (condition_id NULL until
# attribute_pending patches them) have no side. price is
# the traded token's price; price1 the token1-equivalent
# one (token2 trades at 1 − price1), which is what candles
# and PnL use. The tx_hash column is the hash's 64 hex
# digits; the API shows it with its 0x.
#
# Used by:
#   - _page (below)
############################################################

def trade_row(row):
    side, price = row["nonusdc_side"], row["price"]
    price1 = None
    if side is not None and price is not None:
        price1 = price if side == "token1" else 1 - price

    return {
        "time": to_api(row["time"]),
        "block_number": row["block_number"],
        "tx_hash": "0x" + row["tx_hash"],
        "log_index": row["log_index"],
        "address": row["address"],
        "role": row["role"],
        "direction": row["direction"],
        "side": side,
        "price": rnd(price, 6),
        "price1": rnd(price1, 6),
        "usd_amount": rnd(row["usd_amount"], 6),
        "token_amount": rnd(row["token_amount"], 6),
        "condition_id": row["condition_id"],
        "token_id": format(row["token_id"], "f") if row["token_id"] is not None else None,
        "counterparty": row["counterparty"],
        "fee": rnd(row["fee"], 6),
        "exchange": row["exchange"],
        "source": "chain" if row["source"] == 1 else "tape",
    }








############################################################
# trades_page
############################################################
#
# One page of trades matching `filter_sql` (a fixed SQL
# fragment with %s placeholders, values in filter_params)
# inside [since, until), strictly older than `cursor` when
# given. Returns (rows as the API shows them, next_cursor
# or None on the last page).
#
# The explicit `time <= cursor time` next to the row
# comparison is what TimescaleDB can prune chunks and
# compressed batches with — it cannot see inside
# (time, tx_hash, log_index) < (…).
#
# Used by:
#   - markets_views.market_trades
#   - wallets_views.wallet_trades
############################################################

def trades_page(filter_sql, filter_params, since, until, cursor, limit):
    where, params = _window([filter_sql], list(filter_params), since, until, cursor)
    rows = fetch(ADDRESSED_SQL.format(page=f"""
        SELECT {TRADE_COLUMNS}
        FROM trades
        WHERE {' AND '.join(where)}
        ORDER BY time DESC, tx_hash DESC, log_index DESC
        LIMIT %s
    """), params + [limit + 1], TRADES_TIMEOUT_MS)
    return _page(rows, limit)








############################################################
# wallet_trades_page
############################################################
#
# One page of a wallet's fills (the wallet by its registry
# id), found market by market: one LATERAL probe per market
# in `markets` (the condition ids its WalletMarket rows say
# it traded inside the window),
# each an index range of the market-ordered compressed
# batches (or of trades_condition_time_idx on uncompressed
# chunks), each capped at limit+1 rows, merged newest first.
# A scan on the wallet alone would have to test the wallet
# bloom filter of every batch of every chunk in the window.
# Same rows, order and cursor as trades_page with
# "wallet_id = %s" — fills never attributed to a market
# (condition_id NULL, a few thousand in the V2 era) aside.
#
# Used by:
#   - wallets_views.wallet_trades
############################################################

def wallet_trades_page(wallet_id, markets, since, until, cursor, limit):
    if not markets:
        return [], None
    where, params = _window(["t.condition_id = m.condition_id", "wallet_id = %s"], [wallet_id], since, until, cursor)
    rows = fetch(ADDRESSED_SQL.format(page=f"""
        SELECT p.*
        FROM unnest(%s::text[]) AS m(condition_id)
        CROSS JOIN LATERAL (
            SELECT {TRADE_COLUMNS}
            FROM trades t
            WHERE {' AND '.join(where)}
            ORDER BY time DESC, tx_hash DESC, log_index DESC
            LIMIT %s
        ) p
        ORDER BY p.time DESC, p.tx_hash DESC, p.log_index DESC
        LIMIT %s
    """), [list(markets), *params, limit + 1, limit + 1], TRADES_TIMEOUT_MS)
    return _page(rows, limit)








############################################################
# _window / _page
############################################################
#
# The shared halves of a page query: the time window and
# cursor conditions appended to a filter, and the fetched
# rows (limit+1 of them at most) cut into the page and its
# next_cursor.
############################################################

def _window(where, params, since, until, cursor):
    where = [*where, "time >= %s", "time < %s"]
    params = [*params, since, until]
    if cursor is not None:
        at, tx_hash, log_index = cursor
        where.append("time <= %s AND (time, tx_hash, log_index) < (%s, %s, %s)")
        params += [at, at, tx_hash, log_index]
    return where, params


def _page(rows, limit):
    more = len(rows) > limit
    rows = rows[:limit]
    return [trade_row(row) for row in rows], (encode_cursor(rows[-1]) if more else None)
