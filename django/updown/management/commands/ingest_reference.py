############################################################
#  [*] ingest_reference — the Binance reference-price daemon
#
#    manage.py ingest_reference --loop   — polyscanner-reference
#    manage.py ingest_reference --seconds 30 — a bounded run
#    manage.py ingest_reference --history 2026-08-31T12:00:00Z
#                                        — back-fill the spot
#                                          1 s history, exit
#
#  Streams the per-second prices the up/down fair value is
#  priced against into reference_kline_1s (see updown/
#  reference.py for the sources and the HYPE difference):
#
#    spot reader  — wss data-stream.binance.vision, the
#                   <symbol>@kline_1s streams of the 7 spot
#                   assets on one combined connection
#    perp reader  — wss fstream.binance.com,
#                   hypeusdt@kline_1m, sampled per second
#    repairer     — REST 1 s klines from data-api.binance.
#                   vision for the spot symbols: at start (up
#                   to REPAIR_MAX back), after every spot
#                   reconnect (the outage), and for any hole
#                   the periodic scan finds in the last hour
#    main thread  — the only database writer: upserts closed
#                   seconds once a second, stamps
#                   heartbeat.reference every BEAT_S, and
#                   watches for one silent symbol on the
#                   combined spot stream (reconnect + REST
#                   repair). Its connection holds the single-
#                   instance advisory lock; after a reset the
#                   new session re-takes it (another instance
#                   holding it by then stops this one)
#
#  Readers reconnect with backoff (Binance also drops every
#  connection after 24 h); a reader that hears nothing for
#  RECV_TIMEOUT reconnects. SIGTERM flushes and exits. The
#  websocket library is imported here only — every other
#  container of the image loads the updown app without it.
#
#  --history fills every spot day window since the given time
#  that lacks seconds, from REST (the repairer's fetch and
#  upsert, paced, no daemon lock: idempotent), then
#  materializes the 1 m view over it and runs the
#  compression policy on the closed chunks. Used to give
#  the fair-value re-validation (updown/fairvalue.py) the
#  whole September generation.
############################################################


import json
import logging
import queue
import signal
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests
from django.core.management.base import BaseCommand
from django.db import connection

from polyscanner.ingest.control import beat
from polyscanner.ingest.locks import advisory_lock
from updown import reference

logger = logging.getLogger("updown.reference")

# The startup repair reaches this far back (the EWMA's
# history: 12 h of 1 m returns)
REPAIR_MAX = 12 * 3600

RECV_TIMEOUT = 15
BEAT_S = 10
HOLE_SCAN_S = 300
FLUSH_LAG_S = 2

# One spot symbol silent this long while the others stream:
# its stream is stuck — reconnect (at most every
# RECONNECT_MIN_S) and repair it from REST
SYMBOL_STALE_S = 30
RECONNECT_MIN_S = 120

# A hole already requested is requested again after this
# long if still there (a failed repair, a lost request);
# the repairer itself tries a request REPAIR_ATTEMPTS times
HOLE_RETRY_S = 1800
REPAIR_ATTEMPTS = 3

# The daemon's single-instance lock (session-level)
LOCK_NAME = "ingest_reference"








############################################################
# history_since
############################################################
#
# The --history argument as an aware UTC datetime: ISO-8601
# with or without an offset — a naive time is UTC, like every
# time parameter of the API (not the container's
# Europe/Vilnius clock).
#
# Used by:
#   - Command.handle (below), tests
############################################################

def history_since(text):
    since = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    return since if since.tzinfo else since.replace(tzinfo=timezone.utc)








############################################################
# Reader
############################################################
#
# One websocket connection in its own thread: messages →
# rows on the shared queue (spot: one row per kline update;
# perp: the PerpSampler's completed seconds). Keeps the
# connection's state for the heartbeat; after a reconnect
# it queues ("outage", since, until) so the spot outage is
# repaired from REST. `reconnect` (set by the writer loop
# when one symbol of the combined stream goes silent)
# drops the connection and opens a new one at once.
#
# Used by:
#   - Command.handle (below)
############################################################

class Reader(threading.Thread):

    def __init__(self, name, url, rows, stopping):
        super().__init__(name=name, daemon=True)
        self.venue, self.url, self.rows, self.stopping = name, url, rows, stopping
        self.state = {"connected": False, "reconnects": 0, "messages": 0, "last_message_at": None,
                      "last_error": None}
        self.sampler = reference.PerpSampler()
        self.reconnect = threading.Event()






    ############################################################
    # Reader.run
    ############################################################

    def run(self):
        from websockets.sync.client import connect

        delay, last_seen = 1.0, None
        while not self.stopping.is_set():
            try:
                with connect(self.url, open_timeout=15, close_timeout=5, ping_interval=20, ping_timeout=20,
                             max_size=2 ** 20) as ws:
                    self.state["connected"] = True
                    first = True
                    while not self.stopping.is_set() and not self.reconnect.is_set():
                        message = json.loads(ws.recv(timeout=RECV_TIMEOUT))
                        now = time.time()
                        if first and last_seen is not None and self.venue == "spot":
                            self.rows.put(("outage", int(last_seen) - 2, int(now) + 2))
                        first, last_seen = False, now
                        delay = 1.0
                        self.state["messages"] += 1
                        self.state["last_message_at"] = now
                        if self.venue == "spot":
                            row = reference.parse_spot_kline(message)
                            if row:
                                self.rows.put(("row", row))
                        else:
                            for row in self.sampler.feed(message):
                                self.rows.put(("row", row))
            except Exception as error:
                self.state["last_error"] = f"{type(error).__name__}: {error}"[:300]
                logger.warning("%s stream: %s — reconnecting in %.0f s", self.venue, self.state["last_error"], delay)
            if self.reconnect.is_set():
                # asked to (a stuck symbol): reconnect at once
                self.reconnect.clear()
                delay = 0.0
            self.state["connected"] = False
            self.state["reconnects"] += 1
            self.stopping.wait(delay)
            delay = min(max(delay * 2, 1.0), 30)








############################################################
# Repairer
############################################################
#
# Fetches REST 1 s klines for (symbol, start, end) requests
# and queues their rows for the writer (closed seconds only —
# reference.rest_rows drops the one still forming). Ranges
# are split into ≤ 1000-second calls by
# reference.fetch_rest_klines; a failed request is tried
# REPAIR_ATTEMPTS times, then left to the next hole scan.
#
# Used by:
#   - Command.handle (below)
############################################################

class Repairer(threading.Thread):

    def __init__(self, rows, stopping):
        super().__init__(name="repair", daemon=True)
        self.rows, self.stopping = rows, stopping
        self.requests = queue.Queue()
        self.session = requests.Session()
        self.done = 0






    ############################################################
    # Repairer.run
    ############################################################

    def run(self):
        while not self.stopping.is_set():
            try:
                symbol, start, end = self.requests.get(timeout=1)
            except queue.Empty:
                continue
            for attempt in range(1, REPAIR_ATTEMPTS + 1):
                try:
                    rows = reference.rest_rows(self.session, symbol, start, end)
                    for row in rows:
                        self.rows.put(("row", row))
                    self.done += 1
                    if end - start > 5:
                        logger.info("repaired %s [%d, %d): %d seconds from REST", symbol, start, end, len(rows))
                    break
                except Exception as error:
                    logger.warning("repair of %s [%d, %d) failed (attempt %d): %s", symbol, start, end, attempt,
                                   error)
                    self.stopping.wait(5 * attempt)








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Stream Binance per-second reference prices into reference_kline_1s (--loop = the daemon)"


    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true")
        parser.add_argument("--seconds", type=float, default=30.0, help="run length without --loop")
        parser.add_argument("--history", help="ISO time: back-fill the spot 1 s history from then, then exit")


    def handle(self, *args, **opts):
        logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                            format="%(asctime)s %(levelname)s %(name)s %(message)s")
        stopping = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stopping.set())
        signal.signal(signal.SIGINT, lambda *_: stopping.set())
        if opts["history"]:
            self._history(history_since(opts["history"]), stopping)
            return

        with advisory_lock(LOCK_NAME) as acquired:
            if not acquired:
                self.stdout.write("another ingest_reference holds the lock — exiting")
                return
            self._serve(opts, stopping)






    ############################################################
    # Command._serve
    ############################################################

    def _serve(self, opts, stopping):
        rows = queue.Queue()
        readers = [Reader("spot", reference.SPOT_WS, rows, stopping),
                   Reader("perp", reference.PERP_WS, rows, stopping)]
        repairer = Repairer(rows, stopping)


        # STEP 1: the startup repair — every spot second
        # missing from the last REPAIR_MAX (before the first
        # stored one, holes, after the newest)
        # ================================================
        now = int(time.time())
        with connection.cursor() as cur:
            cur.execute("""
                SELECT symbol, extract(epoch FROM min(time))::bigint, extract(epoch FROM max(time))::bigint
                FROM reference_kline_1s WHERE symbol = ANY(%s) AND time > to_timestamp(%s) GROUP BY symbol
            """, [reference.SPOT_SYMBOLS, now - REPAIR_MAX])
            stored = {symbol: (first, last) for symbol, first, last in cur.fetchall()}
        for symbol in reference.SPOT_SYMBOLS:
            first, last = stored.get(symbol, (None, None))
            if first is None:
                repairer.requests.put((symbol, now - REPAIR_MAX, now + 5))
                continue
            if first > now - REPAIR_MAX + 1:
                repairer.requests.put((symbol, now - REPAIR_MAX, first))
            repairer.requests.put((symbol, last + 1, now + 5))
        self._scan_holes(repairer, {}, hours=REPAIR_MAX // 3600)
        for thread in (*readers, repairer):
            thread.start()


        # STEP 2: the writer loop
        # =======================
        buffer, written, repaired_holes = {}, 0, {}
        last_row, lock_lost, last_reconnect = {}, False, 0.0
        deadline = None if opts["loop"] else time.monotonic() + opts["seconds"]
        next_beat = next_scan = time.monotonic()
        next_scan += HOLE_SCAN_S
        while not stopping.is_set() and (deadline is None or time.monotonic() < deadline):
            try:
                item = rows.get(timeout=0.5)
                while True:
                    if item[0] == "row":
                        buffer[(item[1]["symbol"], item[1]["t"])] = item[1]
                        last_row[item[1]["symbol"]] = max(last_row.get(item[1]["symbol"], 0), item[1]["t"])
                    elif item[0] == "outage":
                        for symbol in reference.SPOT_SYMBOLS:
                            repairer.requests.put((symbol, item[1], item[2]))
                    item = rows.get_nowait()
            except queue.Empty:
                pass

            cutoff = int(time.time()) - FLUSH_LAG_S
            ready = [row for key, row in buffer.items() if key[1] <= cutoff]
            if ready:
                try:
                    if lock_lost:
                        # the new session must hold the single-instance lock again
                        if not self._relock():
                            logger.error("another ingest_reference took the lock while the database "
                                         "connection was down — stopping")
                            stopping.set()
                            break
                        lock_lost = False
                    with connection.cursor() as cur:
                        written += reference.write_rows(cur, ready)
                    for row in ready:
                        buffer.pop((row["symbol"], row["t"]), None)
                except Exception as error:
                    # a broken connection is reopened on the next try —
                    # and with it goes the session's advisory lock
                    logger.warning("write failed (%d rows kept for the next try): %s", len(ready), error)
                    connection.close()
                    lock_lost = True

            # one spot symbol silent while the others stream
            now_s = int(time.time())
            fresh = [sym for sym in reference.SPOT_SYMBOLS if now_s - last_row.get(sym, 0) <= SYMBOL_STALE_S]
            stuck = [sym for sym in reference.SPOT_SYMBOLS
                     if sym in last_row and now_s - last_row[sym] > SYMBOL_STALE_S]
            if stuck and fresh and time.monotonic() - last_reconnect > RECONNECT_MIN_S:
                last_reconnect = time.monotonic()
                logger.warning("spot stream silent for %s — reconnecting and repairing", ", ".join(stuck))
                readers[0].reconnect.set()
                for sym in stuck:
                    repairer.requests.put((sym, last_row[sym] + 1, now_s - 1))

            if time.monotonic() >= next_scan:
                next_scan = time.monotonic() + HOLE_SCAN_S
                self._scan_holes(repairer, repaired_holes)

            if time.monotonic() >= next_beat:
                next_beat = time.monotonic() + BEAT_S
                try:
                    beat("reference", rows_written=written, repairs=repairer.done, buffered=len(buffer),
                         connections={r.venue: dict(r.state) for r in readers})
                except Exception as error:
                    logger.warning("heartbeat failed: %s", error)


        # STEP 3: shutdown — flush what is complete
        # =========================================
        stopping.set()
        if buffer:
            try:
                with connection.cursor() as cur:
                    written += reference.write_rows(cur, list(buffer.values()))
            except Exception as error:
                logger.warning("final flush failed: %s", error)
        self.stdout.write(f"ingest_reference: {written} rows written, {repairer.done} repairs")






    ############################################################
    # Command._relock
    ############################################################
    #
    # Re-takes the single-instance advisory lock on a new
    # database session (after a reset closed the old one):
    # True when this daemon holds it again.
    ############################################################

    def _relock(self):
        with connection.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", [zlib.crc32(LOCK_NAME.encode())])
            return cur.fetchone()[0]






    ############################################################
    # Command._history
    ############################################################
    #
    # The --history back-fill: per spot symbol (one thread
    # each), every day window from `since` that lacks seconds
    # (one count per day, index-backed) is fetched again — a
    # day of REST calls per upsert (87 × 1000 seconds, the
    # upsert skips unchanged rows) — then the 1 m view is
    # refreshed over the whole range and the table's
    # compression policy run once.
    ############################################################

    def _history(self, since, stopping):
        start, now = int(since.timestamp()), int(time.time())

        def one_symbol(symbol):
            session, written = requests.Session(), 0
            try:
                for day in range(start, now, 86400):
                    if stopping.is_set():
                        break
                    end = min(day + 86400, now)
                    with connection.cursor() as cur:
                        cur.execute("SELECT count(*) FROM reference_kline_1s WHERE symbol = %s AND time >= %s "
                                    "AND time < %s", [symbol, datetime.fromtimestamp(day, timezone.utc),
                                                      datetime.fromtimestamp(end, timezone.utc)])
                        if cur.fetchone()[0] >= end - day:
                            continue
                    rows = reference.rest_rows(session, symbol, day, end, pace=0.1)
                    with connection.cursor() as cur:
                        written += reference.write_rows(cur, rows)
                    logger.info("history %s %s: %d seconds", symbol,
                                datetime.fromtimestamp(day, timezone.utc).date(), len(rows))
            finally:
                connection.close()
            return written

        # one thread (own session, own connection) per symbol:
        # ~2,100 of Binance's 6,000 weight a minute
        with ThreadPoolExecutor(max_workers=len(reference.SPOT_SYMBOLS)) as pool:
            total = sum(pool.map(one_symbol, reference.SPOT_SYMBOLS))
        if stopping.is_set():
            return
        with connection.cursor() as cur:
            cur.execute("CALL refresh_continuous_aggregate('reference_kline_1m', %s, %s)",
                        [datetime.fromtimestamp(start, timezone.utc), datetime.fromtimestamp(now, timezone.utc)])
            cur.execute("""
                SELECT job_id FROM timescaledb_information.jobs
                WHERE hypertable_name = 'reference_kline_1s' AND proc_name = 'policy_compression'
            """)
            for (job_id,) in cur.fetchall():
                cur.execute("CALL run_job(%s)", [job_id])
        self.stdout.write(f"ingest_reference --history: {total} seconds written since {since.isoformat()}")






    ############################################################
    # Command._scan_holes
    ############################################################
    #
    # Missing seconds of the spot symbols in the last `hours`
    # (up to 10 s ago) and trailing gaps (nothing since a
    # symbol's newest second) → REST repair requests; a hole
    # still there after HOLE_RETRY_S is requested again (a
    # second Binance has no kline for stays a hole — asked
    # about twice an hour).
    ############################################################

    def _scan_holes(self, repairer, repaired, hours=1):
        now = int(time.time())
        try:
            with connection.cursor() as cur:
                cur.execute("""
                    SELECT symbol, extract(epoch FROM prev)::bigint + 1, extract(epoch FROM time)::bigint
                    FROM (
                        SELECT symbol, time, lag(time) OVER (PARTITION BY symbol ORDER BY time) AS prev
                        FROM reference_kline_1s
                        WHERE symbol = ANY(%s) AND time > now() - make_interval(hours => %s)
                          AND time < now() - interval '10 seconds'
                    ) g
                    WHERE time - prev > interval '1 second'
                """, [reference.SPOT_SYMBOLS, hours])
                holes = cur.fetchall()
                # trailing gaps: nothing after a symbol's newest second
                newest = reference.latest_seconds(cur, reference.SPOT_SYMBOLS, hours=hours)
        except Exception as error:
            logger.warning("hole scan failed: %s", error)
            return
        for symbol in reference.SPOT_SYMBOLS:
            last = newest.get(symbol)
            first = int(last.timestamp()) + 1 if last else now - hours * 3600
            if now - first > 10:
                holes.append((symbol, first, now - 1))
        for hole in holes:
            # keyed by where the hole starts: a trailing gap's end moves
            key = tuple(hole[:2])
            if time.monotonic() - repaired.get(key, -HOLE_RETRY_S) >= HOLE_RETRY_S:
                repaired[key] = time.monotonic()
                repairer.requests.put(tuple(hole))
