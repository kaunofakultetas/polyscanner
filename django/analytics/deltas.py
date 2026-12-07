############################################################
#  [*] Deltas — exactly-once aggregate maintenance
#
#  apply_rows() is registered in polyscanner's
#  ingest.fills.ROW_HOOKS and runs INSIDE every fills write
#  transaction (live tail, backfill steps, attribute_pending)
#  with the attributed rows just written. It folds them into
#  additive deltas and upserts analytics_walletmarket and
#  analytics_marketstats — so the aggregates commit or roll
#  back together with the facts and the segment cursor, and
#  count every fill exactly once however the backfill
#  interleaves with the live tail. Both tables are keyed by
#  the catalog's integer ids: a wallet trading for the first
#  time gets its polyscanner_wallet row in the same
#  transaction (from the fills writer, which stores the id
#  in the fill itself; the upsert here covers rows handed in
#  without it), and every delta finds its ids by address and
#  condition id — through LEFT JOINs into NOT NULL key
#  columns, so a delta whose market the catalog lacks fails
#  the write instead of disappearing.
#
#  The handover: until the `aggregates_ready` flag is on,
#  apply_rows does nothing and a full load aggregates those
#  rows instead. Every hook takes the flag row FOR SHARE and
#  the load's catch-up takes it FOR UPDATE, so a writer
#  either commits before the catch-up's snapshot (counted by
#  the catch-up) or waits and then sees the flag on
#  (counted here). The flag has been on since the September
#  2026 load; the command that did it (bootstrap_analytics)
#  read the parquet tape and went with it in November 2026.
#  A rebuild from the trades hypertable would take the same
#  handshake (FEE_LEGS_SQL below is its fee arithmetic).
#
#  Fees: a chain fill's fee comes out of its cash leg (V2
#  exchanges charge USDC both ways — on top of a BUY, out of
#  a SELL; V1's BUY fee came out of the tokens received),
#  so the ledger's PnL is net of what the wallet paid. The
#  tape carries no fees. (Until 2026-09-29 the hook folded
#  gross; the one-off net_ledger_fees command netted what it
#  had folded, and was removed once it had.)
#
#  Deadlocks: keys are upserted in sorted order, so
#  concurrent writers always lock rows in the same sequence.
#  The order is the text key's — address, then condition id
#  — not the ids': execute_values cuts a batch into pages in
#  that order, and a new wallet's id is not in address
#  order, so sorting a page by ids would let two writers
#  meet the same rows in opposite orders.
############################################################


from datetime import datetime, timezone

from psycopg2.extras import execute_values

from polyscanner.ingest.contracts import EXCHANGE_CODES, V1_CTF_EXCHANGE, V1_NEGRISK_EXCHANGE
from polyscanner.ingest.fills import COLUMNS as FILL_COLUMNS

# Positions in polyscanner.ingest.fills.COLUMNS
_TIME, _ADDRESS, _ROLE, _DIRECTION, _USD, _TOK, _PRICE, _CONDITION, _SIDE, _FEE, _EXCHANGE = (
    FILL_COLUMNS.index(c) for c in ("time", "address", "role", "direction", "usd_amount", "token_amount",
                                    "price", "condition_id", "nonusdc_side", "fee", "exchange")
)

# trades.exchange codes of the V1 exchanges, which took a
# BUY's fee out of the tokens received
V1_EXCHANGES = (EXCHANGE_CODES[V1_CTF_EXCHANGE], EXCHANGE_CODES[V1_NEGRISK_EXCHANGE])

# A fold's wallet × market delta: its address and condition
# id, then the additive sums (usd_vol is the table's own
# generated usd_buy + usd_sell, so it is not one of them)
# and the first / last fill
WALLET_MARKET_COLUMNS = [
    "address", "condition_id", "n_trades", "n_maker", "usd_maker", "usd_buy", "usd_sell",
    "cash", "tok1", "usd_long1", "usd_short1", "tok_long1", "tok_short1", "ptok_long1", "ptok_short1",
    "first_at", "last_at",
]

_ADDITIVE = WALLET_MARKET_COLUMNS[2:15]

# The SQL type of each delta column: VALUES lists are typed
# by their literals, so the SELECT casts them
_TYPES = {"address": "text", "condition_id": "text", "n_trades": "int", "n_maker": "int",
          "first_at": "timestamptz", "last_at": "timestamptz"}

WALLET_UPSERT = """
    INSERT INTO polyscanner_wallet (address) VALUES %s
    ON CONFLICT (address) DO NOTHING
"""

WALLET_MARKET_UPSERT = f"""
    INSERT INTO analytics_walletmarket AS w (wallet_id, market_id, {', '.join(WALLET_MARKET_COLUMNS[2:])})
    SELECT wl.id, mk.id, {', '.join(f"v.{c}::{_TYPES.get(c, 'float8')}" for c in WALLET_MARKET_COLUMNS[2:])}
    FROM (VALUES %s) AS v ({', '.join(WALLET_MARKET_COLUMNS)})
    LEFT JOIN polyscanner_wallet wl ON wl.address = v.address
    LEFT JOIN polyscanner_market mk ON mk.condition_id = v.condition_id
    ORDER BY v.address, v.condition_id
    ON CONFLICT (wallet_id, market_id) DO UPDATE SET
        {', '.join(f'{c} = w.{c} + EXCLUDED.{c}' for c in _ADDITIVE)},
        first_at = LEAST(w.first_at, EXCLUDED.first_at),
        last_at = GREATEST(w.last_at, EXCLUDED.last_at)
"""


MARKET_STATS_UPSERT = """
    INSERT INTO analytics_marketstats AS m
        (market_id, n_fills, n_rows, volume_usd, first_at, last_at, last_price1, updated_at)
    SELECT mk.id, v.n_fills::int, v.n_rows::int, v.volume_usd::float8, v.first_at::timestamptz,
           v.last_at::timestamptz, v.last_price1::float8, v.updated_at::timestamptz
    FROM (VALUES %s) AS v (condition_id, n_fills, n_rows, volume_usd, first_at, last_at, last_price1, updated_at)
    LEFT JOIN polyscanner_market mk ON mk.condition_id = v.condition_id
    ORDER BY v.condition_id
    ON CONFLICT (market_id) DO UPDATE SET
        n_fills = m.n_fills + EXCLUDED.n_fills,
        n_rows = m.n_rows + EXCLUDED.n_rows,
        volume_usd = m.volume_usd + EXCLUDED.volume_usd,
        first_at = LEAST(m.first_at, EXCLUDED.first_at),
        last_price1 = CASE WHEN EXCLUDED.last_price1 IS NOT NULL AND EXCLUDED.last_at >= m.last_at
                           THEN EXCLUDED.last_price1 ELSE m.last_price1 END,
        last_at = GREATEST(m.last_at, EXCLUDED.last_at),
        updated_at = now()
"""








############################################################
# legs
############################################################
#
# One trades row → (p1, long1, cash, tok1): the
# token1-equivalent price and direction, and the two PnL
# legs (pnl = cash + win1·tok1). Identical to research's
# trades_v definitions — tests/test_deltas.py pins them.
#
# Used by:
#   - fold (below)
############################################################

def legs(side, direction, usd, tok, price):
    buy = direction == "BUY"
    if side == "token1":
        return price, (1 if buy else -1), (-usd if buy else usd), (tok if buy else -tok)
    return 1 - price, (-1 if buy else 1), ((tok - usd) if buy else (usd - tok)), (-tok if buy else tok)








############################################################
# fee_legs
############################################################
#
# One fill's fee → (Δcash, Δtok1) on its legs: USDC off the
# cash leg, except a V1 BUY's, paid in the tokens received
# (token2 = $1 − token1: fewer token2 is −fee cash, +fee
# tok1). (0, 0) without a fee (the tape, most makers).
#
# Used by:
#   - fold (below); FEE_LEGS_SQL mirrors it in SQL for a
#     set-based load (tests/test_deltas.py pins the two)
############################################################

def fee_legs(side, direction, fee, exchange):
    if not fee:
        return 0.0, 0.0
    fee = float(fee)
    if exchange in V1_EXCHANGES and direction == "BUY":
        return (-fee, fee) if side == "token2" else (0.0, -fee)
    return -fee, 0.0


# fee_legs over trades columns, for the set-based paths
FEE_LEGS_SQL = f"""
    CASE WHEN coalesce(fee, 0) = 0 THEN 0
         WHEN exchange IN {V1_EXCHANGES} AND direction = 'BUY' AND nonusdc_side <> 'token2' THEN 0
         ELSE -fee END AS fee_cash,
    CASE WHEN coalesce(fee, 0) = 0 OR NOT (exchange IN {V1_EXCHANGES} AND direction = 'BUY') THEN 0
         WHEN nonusdc_side = 'token2' THEN fee ELSE -fee END AS fee_tok1
"""








############################################################
# fold
############################################################
#
# Rows → (wallet_market values, market_stats values), both
# sorted by (address, condition id), ready for
# execute_values — the upserts find the ids. Rows without a
# condition_id are skipped (attribute_pending replays them
# once their market is known). Fees come off the legs
# (fee_legs). A new market's stats row starts uncategorized
# (category NULL, which categorize_markets fills in).
#
# Used by:
#   - apply_rows (below), tests/test_deltas.py
############################################################

def fold(rows):
    wm = {}
    ms = {}

    for row in rows:
        condition_id = row[_CONDITION]
        if not condition_id:
            continue
        side, direction, role = row[_SIDE], row[_DIRECTION], row[_ROLE]
        usd, tok, time = float(row[_USD]), float(row[_TOK]), row[_TIME]
        p1, long1, cash, tok1 = legs(side, direction, usd, tok, float(row[_PRICE]))
        fee_cash, fee_tok1 = fee_legs(side, direction, row[_FEE], row[_EXCHANGE])
        cash, tok1 = cash + fee_cash, tok1 + fee_tok1
        maker = role == "maker"

        acc = wm.get((row[_ADDRESS], condition_id))
        if acc is None:
            acc = wm[(row[_ADDRESS], condition_id)] = [0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, time, time]
        acc[0] += 1
        acc[1] += maker
        acc[2] += usd if maker else 0.0
        acc[3] += usd if direction == "BUY" else 0.0
        acc[4] += usd if direction == "SELL" else 0.0
        acc[5] += cash
        acc[6] += tok1
        if long1 == 1:
            acc[7] += usd
            acc[9] += tok
            acc[11] += p1 * tok
        else:
            acc[8] += usd
            acc[10] += tok
            acc[12] += p1 * tok
        acc[13] = min(acc[13], time)
        acc[14] = max(acc[14], time)

        # Market volume and price come from maker fills only
        m = ms.get(condition_id)
        if m is None:
            m = ms[condition_id] = [0, 0, 0.0, time, time, None, None]
        m[1] += 1
        m[3] = min(m[3], time)
        m[4] = max(m[4], time)
        if maker:
            m[0] += 1
            m[2] += usd
            if m[5] is None or time >= m[5]:
                m[5], m[6] = time, p1

    now = datetime.now(timezone.utc)
    wm_values = [(a, c, *acc) for (a, c), acc in sorted(wm.items())]
    ms_values = [(c, m[0], m[1], m[2], m[3], m[4], m[6], now) for c, m in sorted(ms.items())]
    return wm_values, ms_values








############################################################
# apply_rows
############################################################
#
# The ROW_HOOKS entry point (see the header for the flag
# handshake — the flag row is taken FOR SHARE, whatever its
# value). A no-op while aggregates_ready is off.
#
# Used by:
#   - polyscanner.ingest.fills (FillsStream.write,
#     attribute_pending) via ROW_HOOKS
############################################################

def apply_rows(cur, rows):
    if not rows:
        return
    cur.execute("SELECT enabled FROM analytics_analyticsstate WHERE name = 'aggregates_ready' FOR SHARE")
    ready = cur.fetchone()
    if not (ready and ready[0]):
        return

    wm_values, ms_values = fold(rows)
    if wm_values:
        addresses = sorted({value[0] for value in wm_values})
        execute_values(cur.cursor, WALLET_UPSERT, [(address,) for address in addresses], page_size=2000)
        execute_values(cur.cursor, WALLET_MARKET_UPSERT, wm_values, page_size=2000)
    if ms_values:
        execute_values(cur.cursor, MARKET_STATS_UPSERT, ms_values, page_size=2000)
