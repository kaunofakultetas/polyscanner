############################################################
#  [*] Reference prices — the Binance feed behind the FV
#
#  What the fair value (crypto_updown FINDINGS P3) prices
#  against: per-second closes of each resolver asset, in
#  reference_kline_1s (1 s bars keyed by their open second)
#  and its 1-minute continuous aggregate reference_kline_1m.
#
#    spot (BTC ETH SOL XRP DOGE BNB ZEC) — Binance spot 1 s
#        klines: the market-data websocket data-stream.
#        binance.vision (<symbol>@kline_1s, one update per
#        second), gaps repaired from the REST klines of
#        data-api.binance.vision
#    perp (HYPE) — Binance has no HYPE spot pair: the USD-M
#        HYPEUSDT perpetual on fstream.binance.com. Futures
#        have no 1 s klines, so the daemon reads the
#        perpetual's 1 m kline stream (hypeusdt@kline_1m),
#        which pushes the forming candle every 250 ms: its
#        close at the end of each second is that second's
#        last traded price (the 1 s row), and the final close
#        of every minute overwrites the minute's last second
#        — so the derived 1 m view equals the perpetual's own
#        1 m klines. Differences to spot: a perpetual price
#        (basis to spot, cancels in ln(S_t / S_open) up to
#        its drift), bars sampled every 250 ms (open/high/
#        low approximate, volume = the candle's volume
#        increments), and NO gap repair — the futures REST
#        host is not on the egress allowlist, so seconds lost
#        in a reconnect stay missing and σ needs an hour of
#        uptime (rv1h) / six hours (EWMA) after a cold start
#
#  Nothing here imports the websocket library (the daemon
#  command does, inside handle()): every container of the
#  image loads this module.
############################################################


import json
import logging
import time
from datetime import datetime, timezone

import requests

logger = logging.getLogger(__name__)

# asset → (venue, Binance symbol)
ASSETS = {
    "BTC": ("spot", "BTCUSDT"),
    "ETH": ("spot", "ETHUSDT"),
    "SOL": ("spot", "SOLUSDT"),
    "XRP": ("spot", "XRPUSDT"),
    "DOGE": ("spot", "DOGEUSDT"),
    "BNB": ("spot", "BNBUSDT"),
    "ZEC": ("spot", "ZECUSDT"),
    "HYPE": ("perp", "HYPEUSDT"),
}
SYMBOL_ASSET = {symbol: asset for asset, (_venue, symbol) in ASSETS.items()}
SPOT_SYMBOLS = [symbol for venue, symbol in ASSETS.values() if venue == "spot"]
PERP_SYMBOLS = [symbol for venue, symbol in ASSETS.values() if venue == "perp"]

# The three hosts on the egress allowlist (exit/Caddyfile),
# all on port 443. fstream serves market streams under
# /market/ (its legacy /stream path accepts the connection
# but stays silent — verified 2026-09-28)
SPOT_WS = "wss://data-stream.binance.vision/stream?streams=" + "/".join(f"{s.lower()}@kline_1s" for s in SPOT_SYMBOLS)
PERP_WS = "wss://fstream.binance.com/market/stream?streams=" + "/".join(f"{s.lower()}@kline_1m" for s in PERP_SYMBOLS)
REST_KLINES = "https://data-api.binance.vision/api/v3/klines"

# A symbol whose newest second is older than this is stale
STALE_S = 10

# As-of lookups never reach further back than this
ASOF_WINDOW_S = 60

UPSERT_SQL = """
    INSERT INTO reference_kline_1s (symbol, time, open, high, low, close, volume)
    SELECT v.symbol, to_timestamp(v.t), v.o, v.h, v.l, v.c, v.v
    FROM jsonb_to_recordset(%s::jsonb) AS v(symbol text, t bigint, o float8, h float8, l float8, c float8, v float8)
    ON CONFLICT (symbol, time) DO UPDATE SET
        open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
        close = EXCLUDED.close, volume = EXCLUDED.volume
    WHERE (reference_kline_1s.open, reference_kline_1s.high, reference_kline_1s.low,
           reference_kline_1s.close, reference_kline_1s.volume)
          IS DISTINCT FROM (EXCLUDED.open, EXCLUDED.high, EXCLUDED.low, EXCLUDED.close, EXCLUDED.volume)
"""








############################################################
# parse_spot_kline
############################################################
#
# One combined-stream message of <symbol>@kline_1s → a row
# dict (symbol, t = open second, o/h/l/c/v), or None for
# anything else (subscription acks, other events).
#
# Used by:
#   - ingest_reference command — the spot reader
############################################################

def parse_spot_kline(message):
    data = message.get("data", message) if isinstance(message, dict) else None
    if not isinstance(data, dict) or data.get("e") != "kline":
        return None
    k = data["k"]
    return {"symbol": k["s"], "t": int(k["t"]) // 1000, "o": float(k["o"]), "h": float(k["h"]),
            "l": float(k["l"]), "c": float(k["c"]), "v": float(k["v"])}








############################################################
# PerpSampler
############################################################
#
# The HYPE per-second bars from the perpetual's 1 m kline
# updates (250 ms apart): feed() takes one message and
# returns the rows it completes — every update folds its
# close into the bar of the second it was sent in (event
# time E); a closed candle (x = true) additionally pins the
# minute's last second to the candle's final close. Volume
# per second = the increase of the candle's cumulative
# volume (reset at each new minute).
#
# Used by:
#   - ingest_reference command — the perp reader
############################################################

class PerpSampler:

    def __init__(self):
        self.bars = {}
        self.volume = {}






    ############################################################
    # PerpSampler.feed
    ############################################################

    def feed(self, message):
        data = message.get("data", message) if isinstance(message, dict) else None
        if not isinstance(data, dict) or data.get("e") != "kline":
            return []
        k = data["k"]
        symbol, minute, close = k["s"], int(k["t"]) // 1000, float(k["c"])
        second = int(data["E"]) // 1000
        cumulative = float(k["v"])
        last_minute, last_volume = self.volume.get(symbol, (None, 0.0))
        delta = cumulative - last_volume if last_minute == minute else cumulative
        self.volume[symbol] = (minute, cumulative)

        out = []
        if k.get("x"):
            second = minute + 59
        second = min(max(second, minute), minute + 59)
        bar = self.bars.get((symbol, second))
        if bar is None:
            bar = {"symbol": symbol, "t": second, "o": close, "h": close, "l": close, "c": close, "v": 0.0}
            self.bars[(symbol, second)] = bar
        bar["h"], bar["l"], bar["c"] = max(bar["h"], close), min(bar["l"], close), close
        bar["v"] += max(delta, 0.0)
        if k.get("x"):
            out.append(dict(bar))

        # Bars of seconds before this update are final
        for key in [key for key in self.bars if key[0] == symbol and key[1] < second]:
            out.append(self.bars.pop(key))
        return out








############################################################
# fetch_rest_klines
############################################################
#
# Spot klines from data-api.binance.vision for [start, end)
# (unix seconds), paginated by 1000: interval "1s" rows for
# the gap repair, or any Binance interval ("5m", "15m",
# "4h", "1m") as (open time, open, high, low, close, volume)
# tuples. `pace` seconds between requests; HTTP 400 (an
# unknown symbol) returns [].
#
# Used by:
#   - rest_rows (below) — the daemon's repair
#   - updown/learn.py — the candidates' outcome proxies
############################################################

def fetch_rest_klines(session, symbol, interval, start, end, pace=0.25, timeout=20):
    step = {"1s": 1, "1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400}[interval]
    out, cursor = [], int(start)
    while cursor < end:
        params = {"symbol": symbol, "interval": interval, "startTime": cursor * 1000,
                  "endTime": int(end) * 1000 - 1, "limit": 1000}
        for attempt in range(4):
            try:
                response = session.get(REST_KLINES, params=params, timeout=timeout)
                if response.status_code == 400:
                    return []
                response.raise_for_status()
                rows = response.json()
                break
            except (requests.RequestException, ValueError):
                if attempt == 3:
                    raise
                time.sleep(2 * (attempt + 1))
        if not rows:
            break
        out += [(int(r[0]) // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in rows]
        cursor = out[-1][0] + step
        time.sleep(pace)
    return [row for row in out if start <= row[0] < end]








############################################################
# rest_rows
############################################################
#
# The 1 s rows of one spot symbol over [start, end) from
# REST, as upsert dicts (`pace` s between requests) —
# closed seconds only: the second still forming would be
# stored half-built, and a late write could overwrite the
# stream's final bar.
#
# Used by:
#   - ingest_reference command — startup and gap repair,
#     --history
############################################################

def rest_rows(session, symbol, start, end, pace=0.25):
    closed = int(time.time()) - 1
    return [
        {"symbol": symbol, "t": t, "o": o, "h": h, "l": l, "c": c, "v": v}
        for t, o, h, l, c, v in fetch_rest_klines(session, symbol, "1s", start, min(end, closed), pace=pace)
        if t < closed
    ]








############################################################
# write_rows
############################################################
#
# Upserts row dicts into reference_kline_1s (the latest
# state per (symbol, second) wins; unchanged rows are not
# rewritten). One statement over a jsonb parameter, on the
# raw psycopg2 cursor (DEBUG's query log would keep every
# payload). Returns the rows changed.
#
# Used by:
#   - ingest_reference command, tests
############################################################

def write_rows(cur, rows):
    if not rows:
        return 0
    latest = {(r["symbol"], r["t"]): r for r in rows}
    raw = getattr(cur, "cursor", cur)
    raw.execute(UPSERT_SQL, [json.dumps(list(latest.values()))])
    return raw.rowcount








############################################################
# latest_seconds
############################################################
#
# symbol → newest stored second (aware datetime) over the
# last `hours`, one index probe per symbol.
#
# Used by:
#   - ingest_reference command — the startup repair
#   - updown/fairvalue.py, updown/monitors.py — freshness
############################################################

def latest_seconds(cur, symbols, hours=12):
    cur.execute("""
        SELECT s.symbol, k.time
        FROM unnest(%s::text[]) AS s(symbol)
        CROSS JOIN LATERAL (
            SELECT time FROM reference_kline_1s
            WHERE symbol = s.symbol AND time > now() - make_interval(hours => %s)
            ORDER BY time DESC LIMIT 1
        ) k
    """, [list(symbols), hours])
    return dict(cur.fetchall())








############################################################
# closes_asof
############################################################
#
# [(symbol, second)] → {(symbol, second): close} of the bar
# at or before that second (at most ASOF_WINDOW_S earlier —
# a second without a bar carries the previous close, as the
# research's forward-filled series does). Missing = no
# bar in reach. The literal outer bounds (all points ± the
# as-of reach) let TimescaleDB exclude chunks at plan time —
# the per-point bounds alone come from the join, so every
# probe would visit every chunk (17 s over a month of daily
# chunks, measured).
#
# Used by:
#   - updown/fairvalue.py — live_snapshot (S_open, S_t)
#   - updown/monitors.py — the proxy agreement
############################################################

def closes_asof(cur, points):
    points = sorted(set(points))
    if not points:
        return {}
    lo = datetime.fromtimestamp(min(t for _, t in points) - ASOF_WINDOW_S, timezone.utc)
    hi = datetime.fromtimestamp(max(t for _, t in points), timezone.utc)
    cur.execute(f"""
        SELECT p.symbol, extract(epoch FROM p.at)::bigint, k.close
        FROM unnest(%s::text[], %s::timestamptz[]) AS p(symbol, at)
        CROSS JOIN LATERAL (
            SELECT close FROM reference_kline_1s
            WHERE symbol = p.symbol AND time <= p.at AND time > p.at - INTERVAL '{ASOF_WINDOW_S} seconds'
              AND time > %s AND time <= %s
            ORDER BY time DESC LIMIT 1
        ) k
    """, [[s for s, _ in points], [datetime.fromtimestamp(t, timezone.utc) for _, t in points], lo, hi])
    return {(symbol, int(t)): close for symbol, t, close in cur.fetchall()}








############################################################
# second_closes
############################################################
#
# One symbol's 1 s closes over [start, end) as {second:
# close} (a single range read; compressed chunks prune by
# symbol segment and time).
#
# Used by:
#   - updown/fairvalue.py — window_series, proxy outcomes
############################################################

def second_closes(cur, symbol, start, end):
    cur.execute("""
        SELECT extract(epoch FROM time)::bigint, close FROM reference_kline_1s
        WHERE symbol = %s AND time >= %s AND time < %s ORDER BY time
    """, [symbol, datetime.fromtimestamp(start, timezone.utc), datetime.fromtimestamp(end, timezone.utc)])
    return dict(cur.fetchall())








############################################################
# minute_bars
############################################################
#
# symbol → {minute open second: (open, close)} from the 1 m
# view over [start, end) — closed minutes only when `end`
# is a minute boundary at or before now.
#
# Used by:
#   - updown/fairvalue.py — σ; updown/learn.py — the HYPE
#     proxy
############################################################

def minute_bars(cur, symbols, start, end):
    cur.execute("""
        SELECT symbol, extract(epoch FROM bucket)::bigint, open, close FROM reference_kline_1m
        WHERE symbol = ANY(%s) AND bucket >= %s AND bucket < %s ORDER BY symbol, bucket
    """, [list(symbols), datetime.fromtimestamp(start, timezone.utc), datetime.fromtimestamp(end, timezone.utc)])
    out = {symbol: {} for symbol in symbols}
    for symbol, t, o, c in cur.fetchall():
        out[symbol][int(t)] = (o, c)
    return out
