############################################################
#  [*] API tests — every /django/api/* endpoint
#
#  Runs against the throwaway TimescaleDB of runTests.sh
#  (the migrations build the real trades hypertable and the
#  market_candles_1h continuous aggregate), with small
#  fixtures: catalog rows, MarketStats / WalletMarket /
#  WalletStats rows, a few trades rows INSERTed by hand.
#  Every test client carries an administrator's session —
#  every route but health and auth/* is behind the login
#  (ops/auth.py; the login itself is ops/tests/test_auth.py).
#
#  Pinned per endpoint: the response shape (top-level keys
#  compared with swagger/swagger.yaml's component schemas),
#  the parameter validation (400 with a message), 404s for
#  unknown ids, pagination (offset + has_more, keyset
#  cursors without gaps or overlaps), the ready flags and
#  the PnL arithmetic. Candles are checked on both sides of
#  the continuous aggregate: aggregated live from raw fills,
#  and materialized (a TransactionTestCase, since
#  refresh_continuous_aggregate cannot run inside a
#  transaction). RoutingTests pins the house rules for
#  EVERY route in config/urls.py (the ops control and auth
#  routes too), against each route's real methods: a view
#  banner opening with its `METHOD /path` lines, a swagger
#  entry with exactly those methods, nothing documented that
#  is not routed, and the session wall matching the spec's
#  security.
#
#  The swagger checks need the spec: runTests.sh mounts
#  ../swagger at /swagger; elsewhere they skip themselves
#  with a visible reason.
############################################################


import inspect
import logging
import re
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest import SkipTest, mock

from django.conf import settings
from django.db import OperationalError, connection, connections
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, TransactionTestCase
from django.urls import URLPattern, resolve
from django.utils import timezone as dj_timezone

from analytics.api.common import ApiError, statement_timeout, time_param, to_api
from analytics.api.markets_views import candle_watermark, plan_candles
from analytics.api.trades import decode_cursor, encode_cursor
from analytics.models import AnalyticsState, MarketStats, WalletMarket, WalletStats
from ops.tests.support import log_in, make_admin
from polyscanner.models import Event, IngestionCheck, Market, MarketResolution, MarketToken, ScanSegment
from polyscanner.tests.support import write_fills

from .support import market_of, wallet_of

# The mounted location (runTests.sh) first, the repo layout
# second — in the dev container ROOT_DIR is /app, so both
# resolve to /swagger/swagger.yaml
SPEC_CANDIDATES = [
    Path("/swagger/swagger.yaml"),
    Path(settings.ROOT_DIR).parent / "swagger" / "swagger.yaml",
]

# A path argument each converter accepts, for probing the
# routes (a converter not listed gets "x")
SAMPLE_ARGS = {"int": "1"}

# Fixture identifiers — lowercase hex like everything the
# ingestion writes
M1 = "0x" + "a1" * 32
M2 = "0x" + "a2" * 32
M3 = "0x" + "a3" * 32
M4 = "0x" + "a4" * 32
W1 = "0x" + "b1" * 20
W2 = "0x" + "b2" * 20
W3 = "0x" + "b3" * 20
W4 = "0x" + "b4" * 20
UNKNOWN_MARKET = "0x" + "ee" * 32
UNKNOWN_WALLET = "0x" + "ee" * 20

# uint256 ids far beyond 2^64 — they must survive as strings
TOKEN_BASE = 2 ** 255

TRADE_COLUMNS = [
    "time", "block_number", "tx_hash", "log_index", "address", "role", "direction", "usd_amount",
    "token_amount", "price", "condition_id", "nonusdc_side", "token_id", "counterparty", "fee", "exchange",
    "source",
]








############################################################
# Spec helpers
############################################################
#
# swagger.yaml is read as TEXT — the image carries no YAML
# parser — relying on the spec's fixed two-space layout:
# paths are the `  /django/api/…:` lines, their operations
# the `    get:` / `    post:` lines below (public when the
# operation says `      security: []`), a component schema
# is a `    Name:` line under `  schemas:` (which must stay
# the LAST components section) and its property names are
# the `        key:` lines of its own `      properties:`
# block. spec_operations returns {path: {method: public}}.
#
# Used by:
#   - ApiTestCase.assertMatchesSchema, RoutingTests (below)
#   - ops/tests/test_auth.py — AuthTestCase
############################################################

def spec_text():
    for candidate in SPEC_CANDIDATES:
        if candidate.is_file():
            return candidate.read_text()
    raise SkipTest("swagger/swagger.yaml not found — runTests.sh mounts it at /swagger")


def spec_operations(text):
    operations, path, method = {}, None, None
    for line in text.splitlines():
        if line.strip().startswith("#") or not line.strip():
            continue
        if re.match(r"^\S", line):
            path = method = None
            continue
        found = re.match(r"^  (/django/api/\S+):\s*$", line)
        if found:
            path, method = found.group(1), None
            operations[path] = {}
            continue
        found = re.match(r"^    (get|put|post|delete|patch|head|options|trace):\s*$", line)
        if found and path:
            method = found.group(1)
            operations[path][method] = False
            continue
        if path and method and re.match(r"^      security: \[\]\s*$", line):
            operations[path][method] = True
    return operations


def spec_schemas(text):
    schemas, current, in_schemas, in_properties = {}, None, False, False
    for line in text.splitlines():
        if line.strip().startswith("#") or not line.strip():
            continue
        if re.match(r"^  schemas:\s*$", line):
            in_schemas = True
            continue
        if not in_schemas:
            continue
        name = re.match(r"^    ([A-Za-z]\w*):\s*$", line)
        if name:
            current, in_properties = name.group(1), False
            schemas[current] = set()
            continue
        if re.match(r"^      properties:\s*$", line):
            in_properties = True
            continue
        if re.match(r"^      \S", line):
            in_properties = False
            continue
        prop = re.match(r"^        ([a-z_0-9]+):", line)
        if in_properties and prop:
            schemas[current].add(prop.group(1))
    return schemas








############################################################
# quiet_request_log
############################################################
#
# The suite provokes 400/404/405/503 answers on purpose;
# django.request would log every one of them (the 503 at
# ERROR) and bury the test report. Silenced per test class.
#
# Used by:
#   - ApiTestCase, MaterializedCandlesTests (below) —
#     setUpClass
#   - ops/tests/test_auth.py — AuthTestCase,
#     EnsureAdminTests (setUpClass)
############################################################

@contextmanager
def quiet_request_log():
    logger = logging.getLogger("django.request")
    level = logger.level
    logger.setLevel(logging.CRITICAL)
    try:
        yield
    finally:
        logger.setLevel(level)








############################################################
# insert_trades
############################################################
#
# Writes trades rows into the hypertable through the
# ingestion writer (polyscanner/tests/support.py — the
# Trade model is managed=False, there is no ORM insert).
# Each row is a dict of the columns the test cares about;
# everything else gets chain-row defaults (source=1,
# market M1, wallet W1, a maker BUY of token1 at 0.5) and a
# unique (tx_hash, log_index) from the row's position.
#
# Used by:
#   - HealthTests, MarketCandlesTests, MarketTradesTests,
#     WalletTradesTests, MaterializedCandlesTests (below)
############################################################

def insert_trades(rows):
    values = []
    for index, row in enumerate(rows):
        full = {
            "block_number": 1000 + index, "tx_hash": f"{index:064x}", "log_index": index, "role": "maker",
            "direction": "BUY", "usd_amount": 10.0, "token_amount": 20.0, "price": 0.5,
            "nonusdc_side": "token1", "token_id": TOKEN_BASE, "counterparty": None,
            "fee": 0.0, "exchange": 3, "source": 1, "condition_id": M1, "address": W1,
        }
        full.update(row)
        values.append([full[column] for column in TRADE_COLUMNS])
    write_fills(TRADE_COLUMNS, values)








############################################################
# ApiTestCase
############################################################
#
# The fixture factories and assertions every endpoint test
# uses. self.client is logged in as self.admin (one account
# per class, its session set per test). Timestamps are
# aware UTC; `now` is taken once per test so relative
# fixtures (trades in the last hours) sit safely inside the
# endpoints' default windows.
#
# Used by:
#   - every endpoint test class below
#   - ops/tests/test_control.py — ControlTestCase
############################################################

class ApiTestCase(TestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.enterClassContext(quiet_request_log())


    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()


    def setUp(self):
        self.now = dj_timezone.now().replace(microsecond=0)
        log_in(self.client, self.admin)






    ############################################################
    # get
    ############################################################
    #
    # GET a path, assert the status and the JSON content type,
    # return the decoded body.
    #
    # Used by:
    #   - every endpoint test, assertBadRequest (below)
    ############################################################

    def get(self, path, status=200):
        response = self.client.get(path)
        self.assertEqual(response.status_code, status, response.content[:500])
        self.assertTrue(response["Content-Type"].startswith("application/json"), response["Content-Type"])
        return response.json()






    ############################################################
    # assertBadRequest
    ############################################################
    #
    # A 400 whose error message contains `fragment` — the
    # messages are part of the contract (they say which
    # parameter is wrong).
    #
    # Used by:
    #   - every endpoint's validation test
    ############################################################

    def assertBadRequest(self, path, fragment):
        body = self.get(path, status=400)
        self.assertIn(fragment, body["error"])






    ############################################################
    # assertMatchesSchema
    ############################################################
    #
    # The object's keys are exactly the union of the named
    # swagger component schemas' properties — nothing missing
    # (unless listed in `optional`), nothing undocumented.
    #
    # Used by:
    #   - the shape tests of every endpoint
    ############################################################

    def assertMatchesSchema(self, obj, *schema_names, optional=()):
        schemas = spec_schemas(spec_text())
        expected = set().union(*(schemas[name] for name in schema_names))
        missing = expected - set(obj) - set(optional)
        extra = set(obj) - expected
        self.assertFalse(missing or extra, f"{schema_names}: missing {sorted(missing)}, undocumented {sorted(extra)}")






    ############################################################
    # set_ready
    ############################################################
    #
    # Flips the aggregates_ready flag (migration 0002 seeds it
    # off).
    #
    # Used by:
    #   - the tests of everything aggregate-backed
    ############################################################

    def set_ready(self, enabled=True):
        AnalyticsState.objects.update_or_create(name="aggregates_ready", defaults={"enabled": enabled})






    ############################################################
    # make_market
    ############################################################
    #
    # A catalog market with its outcome tokens (uint256 ids
    # above 2^255, derived from the condition id so they stay
    # unique), labelled `outcomes` — the market's outcome
    # names live there — and, when `winning` or `payout` is
    # given, its resolution. The bare row make_stats or
    # make_position made for the condition id, if they ran
    # first, is given these fields.
    #
    # Used by:
    #   - the market and wallet tests
    ############################################################

    def make_market(self, condition_id, question="Will it happen?", slug=None, tokens=2, winning=None,
                    payout=None, event=None, outcomes=("Yes", "No")):
        market, _created = Market.objects.update_or_create(
            condition_id=condition_id, defaults={"question": question, "slug": slug, "event": event})
        for index in range(tokens):
            MarketToken.objects.create(
                token_id=Decimal(TOKEN_BASE + int(condition_id[2:6], 16) * 10 + index),
                market=market, outcome=outcomes[index], outcome_index=index,
            )
        if winning is not None or payout is not None:
            MarketResolution.objects.create(
                market=market, winning_index=winning, source="catalog",
                payout_numerators=payout if payout is not None else ([1, 0] if winning == 0 else [0, 1]),
            )
        return market






    ############################################################
    # make_stats
    ############################################################
    #
    # A MarketStats row of the condition id's catalog market
    # (support.market_of: the one make_market made, else a bare
    # row); first/last trade default to 10 days and 1 hour
    # ago.
    #
    # Used by:
    #   - the market and wallet tests
    ############################################################

    def make_stats(self, condition_id, category="other", volume=100.0, first=None, last=None, price=None, n_fills=10):
        return MarketStats.objects.create(
            market=market_of(condition_id), category=category, n_fills=n_fills, n_rows=n_fills * 2,
            volume_usd=volume, first_at=first or self.now - timedelta(days=10),
            last_at=last or self.now - timedelta(hours=1), last_price1=price,
        )






    ############################################################
    # make_position
    ############################################################
    #
    # A WalletMarket ledger row with the given net position
    # and cash, its wallet and market made when missing
    # (support.wallet_of, market_of); the entry-price sums are
    # chosen so that vwap_long1 = 0.4 and vwap_short1 = 0.6
    # always, and usd_vol — the table's generated usd_buy +
    # usd_sell — comes to |cash| + 10.
    #
    # Used by:
    #   - MarketDetailTests, WalletDetailTests,
    #     StatsReadTimeoutTests
    #   - test_smart_money — SmartMoneyTestCase, ScannerTests
    ############################################################

    def make_position(self, address, condition_id, tok1, cash, last=None, **fields):
        defaults = dict(
            n_trades=4, n_maker=1, usd_maker=5.0, usd_buy=abs(cash), usd_sell=10.0,
            usd_long1=0.0, usd_short1=0.0, tok_long1=max(tok1, 0.0) + 10, tok_short1=max(-tok1, 0.0) + 10,
            ptok_long1=(max(tok1, 0.0) + 10) * 0.4, ptok_short1=(max(-tok1, 0.0) + 10) * 0.6,
            first_at=self.now - timedelta(days=5), last_at=last or self.now - timedelta(days=1),
        )
        defaults.update(fields)
        return WalletMarket.objects.create(wallet=wallet_of(address), market=market_of(condition_id), tok1=tok1,
                                           cash=cash, **defaults)








############################################################
# RoutingTests
############################################################
#
# The house rules for routes, checked against each route's
# REAL methods: no route answers OPTIONS, so an OPTIONS
# request gets the view's 405 whose Allow header names
# them. Pinned: each view's banner opens with the bare URL
# block — one `# METHOD /path` line per method and route,
# methods aligned, then a blank `#` line — and has a Used
# by list; swagger documents every route with exactly those
# methods, and nothing that is not routed; the session wall
# matches the spec (health and auth/* reachable anonymously
# and `security: []`, every other route 401 before its
# view, under the global cookieAuth). Plus unknown paths: a
# JSON 404 behind the wall, a 401 in front of it (DEBUG is
# off in tests, so handler404 answers).
############################################################

class RoutingTests(ApiTestCase):

    def routes(self):
        from config.urls import urlpatterns
        for pattern in urlpatterns:
            self.assertIsInstance(pattern, URLPattern)
            route = "/" + re.sub(r"<\w+:(\w+)>", r"<\1>", pattern.pattern._route)
            sample = "/" + re.sub(r"<(\w+):\w+>", lambda m: SAMPLE_ARGS.get(m.group(1), "x"), pattern.pattern._route)
            self.assertIs(resolve(sample).func, pattern.callback, f"{sample} is caught by another route")
            yield route, sample, pattern.callback


    def methods(self, sample):
        response = self.client.options(sample)
        self.assertEqual(response.status_code, 405, f"OPTIONS {sample}: {response.content[:200]}")
        return [method.strip() for method in response["Allow"].split(",") if method.strip() != "HEAD"]


    def test_every_route_has_a_banner_opening_with_its_url(self):
        blocks = {}
        for route, sample, callback in self.routes():
            # A route whose probe fails is reported here and
            # left out below — the others are still checked
            with self.subTest(route=route):
                methods = self.methods(sample)
                blocks.setdefault(inspect.unwrap(callback), []).extend((method, route) for method in methods)
        for view, lines in blocks.items():
            with self.subTest(view=f"{view.__module__}.{view.__name__}"):
                source = inspect.getsource(sys.modules[view.__module__])
                banner = re.search(
                    rf"^#{{60}}\n# {view.__name__}\n#{{60}}\n((?:#.*\n)*?)#{{60}}\n\n(?:@.*\n)*def {view.__name__}\(",
                    source, re.M,
                )
                self.assertIsNotNone(banner, f"{view.__module__}.{view.__name__} has no banner")
                width = max(len(method) for method, _route in lines)
                url_block = "".join(f"# {method:<{width}} {route}\n" for method, route in lines)
                self.assertTrue(banner.group(1).startswith(f"#\n{url_block}#\n"), banner.group(1)[:300])
                self.assertIn("# Used by:", banner.group(1))


    def test_every_route_is_documented_with_its_methods(self):
        documented = spec_operations(spec_text())
        routed = {}
        for route, sample, _callback in self.routes():
            path = re.sub(r"<(\w+)>", r"{\1}", route)
            routed[path] = None
            with self.subTest(path=path):
                routed[path] = {method.lower() for method in self.methods(sample)}
        self.assertEqual(set(routed) - set(documented), set(), "routes missing from swagger.yaml")
        self.assertEqual(set(documented) - set(routed), set(), "swagger.yaml documents unrouted paths")
        for path, methods in routed.items():
            # None: its probe already failed above
            if methods is not None and path in documented:
                with self.subTest(path=path):
                    self.assertEqual(set(documented[path]), methods, "documented methods differ from the real ones")


    def test_the_session_wall_matches_the_spec(self):
        text = spec_text()
        documented = spec_operations(text)
        anonymous = Client()
        for route, sample, _callback in self.routes():
            path = re.sub(r"<(\w+)>", r"{\1}", route)
            with self.subTest(path=path):
                # The wall answers before any view: its 401 means
                # login required, the view's own 405 means public
                status = anonymous.options(sample).status_code
                self.assertIn(status, (401, 405))
                public = status == 405
                self.assertEqual(public, path == "/django/api/health" or path.startswith("/django/api/auth/"))
                for method, documented_public in documented.get(path, {}).items():
                    self.assertEqual(documented_public, public, f"{method} {path}: `security: []` iff public")
        self.assertRegex(text, r"(?m)^security:\n  - cookieAuth: \[\]$")
        scheme = re.search(r"(?m)^    cookieAuth:\n((?:      .*\n)+)", text)
        self.assertIsNotNone(scheme, "components.securitySchemes.cookieAuth is missing")
        self.assertIn("in: cookie\n", scheme.group(1))
        self.assertIn(f"name: {settings.SESSION_COOKIE_NAME}\n", scheme.group(1))


    def test_unknown_paths_are_a_404_behind_the_wall_and_a_401_before_it(self):
        response = self.client.get("/django/api/does/not/exist")
        self.assertEqual((response.status_code, response.json()), (404, {"error": "not found"}))
        anonymous = Client()
        response = anonymous.get("/django/api/does/not/exist")
        self.assertEqual((response.status_code, response.json()), (401, {"error": "not logged in"}))
        # Outside /django/api/ nothing is walled
        response = anonymous.get("/does/not/exist")
        self.assertEqual((response.status_code, response.json()), (404, {"error": "not found"}))








############################################################
# UnitTests
############################################################
#
# The pure pieces: the candle window planner, the keyset
# cursor round trip, time parameter parsing.
############################################################

class UnitTests(SimpleTestCase):

    def test_plan_candles(self):
        now = datetime(2026, 9, 27, 12, 30, tzinfo=timezone.utc)
        hour = timedelta(hours=1)
        recent = datetime(2026, 9, 27, 6, tzinfo=timezone.utc)
        old_since, until = now - timedelta(days=30), datetime(2026, 9, 27, 13, tzinfo=timezone.utc)

        # Fully materialized: one range, complete
        self.assertEqual(plan_candles(old_since, until - hour, until, now), ([(old_since, until - hour)], True))
        # Watermark current: the live part is recent — one range
        self.assertEqual(plan_candles(old_since, until, now - hour, now), ([(old_since, until)], True))
        # Nothing materialized, window recent — real-time only
        self.assertEqual(plan_candles(recent, until, None, now), ([(recent, until)], True))
        # Nothing materialized, old window reaching now — only the last 6 h
        self.assertEqual(plan_candles(old_since, until, None, now), ([(recent, until)], False))
        # Stale watermark — materialized part + last 6 h, a gap between
        stale = now - timedelta(days=3)
        stale = stale.replace(minute=0)
        self.assertEqual(plan_candles(old_since, until, stale, now), ([(old_since, stale), (recent, until)], False))
        # Old window, nothing materialized, nothing recent — no query at all
        self.assertEqual(plan_candles(old_since, old_since + hour, None, now), ([], False))


    def test_cursor_round_trip(self):
        at = datetime(2026, 9, 27, 12, 0, 1, 250, tzinfo=timezone.utc)
        row = {"time": at, "tx_hash": "ab" * 32, "log_index": 17}
        self.assertEqual(decode_cursor(encode_cursor(row)), (at, "ab" * 32, 17))
        # a cursor from before November 2026, when some tape rows
        # were stored with their 0x: it meets the column without
        self.assertEqual(decode_cursor(encode_cursor({**row, "tx_hash": "0x" + "ab" * 32})), (at, "ab" * 32, 17))
        self.assertIsNone(decode_cursor(""))
        for bad in ("nope", "123_xyz_1", "1_" + "a" * 65 + "_1", "1_0x_1", "1_0x0x" + "a" * 64 + "_1",
                    "99999999999999999999_ab_1"):
            with self.subTest(bad=bad), self.assertRaises(ApiError):
                decode_cursor(bad)


    def test_time_param_formats(self):
        factory = RequestFactory()

        def parse(raw):
            return time_param(factory.get("/x", {"t": raw}), "t")

        self.assertEqual(parse("2026-09-01"), datetime(2026, 9, 1, tzinfo=timezone.utc))
        self.assertEqual(parse("2026-09-01T03:00:00+03:00"), datetime(2026, 9, 1, tzinfo=timezone.utc))
        self.assertEqual(parse("2026-09-01T00:00:00Z"), datetime(2026, 9, 1, tzinfo=timezone.utc))
        self.assertEqual(parse("1788220800"), datetime(2026, 9, 1, tzinfo=timezone.utc))
        # An unencoded + arrives as a space
        self.assertEqual(time_param(factory.get("/x?t=2026-09-01T03:00:00+03:00"), "t"), datetime(2026, 9, 1, tzinfo=timezone.utc))
        with self.assertRaises(ApiError):
            parse("yesterday")








############################################################
# PlumbingTests
############################################################
#
# The request plumbing with a database: non-GET methods,
# the statement timeout, the health "down" answer.
############################################################

class PlumbingTests(ApiTestCase):

    def test_non_get_is_a_json_405(self):
        response = self.client.post("/django/api/markets")
        self.assertEqual(response.status_code, 405)
        self.assertEqual(response["Allow"], "GET")
        self.assertIn("not allowed", response.json()["error"])


    def test_statement_timeout_becomes_a_503(self):
        with self.assertRaises(ApiError) as caught:
            with statement_timeout(50), connection.cursor() as cur:
                cur.execute("SELECT pg_sleep(2)")
        self.assertEqual(caught.exception.status, 503)
        # The request transaction survived the cancelled savepoint
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            self.assertEqual(cur.fetchone(), (1,))


    def test_health_reports_a_dead_database_as_503_down(self):
        with mock.patch("analytics.api.system_views.health_report", side_effect=OperationalError("gone")):
            body = self.get("/django/api/health", status=503)
        self.assertEqual(body["status"], "down")
        self.assertFalse(body["database"]["reachable"])
        self.assertMatchesSchema(body, "HealthDown")








############################################################
# HealthTests
############################################################

class HealthTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.live = ScanSegment.objects.create(stream="fills", start_block=200, end_block=None, next_block=250,
                                               status="running", rows_written=7)
        ScanSegment.objects.create(stream="fills", start_block=0, end_block=99, next_block=100, status="done", rows_written=5)
        ScanSegment.objects.create(stream="fills", start_block=100, end_block=199, next_block=150, status="running", rows_written=3)
        ScanSegment.objects.create(stream="discovery", start_block=200, end_block=None, next_block=200, status="running")
        ScanSegment.objects.filter(stream="discovery").update(updated_at=self.now - timedelta(hours=5))
        IngestionCheck.objects.create(windows=15, events_chain=1234, missing=0, extra=0, ledger_holes=[], ok=True)
        insert_trades([{"time": self.now - timedelta(seconds=30)}])


    def test_healthy_pipeline(self):
        body = self.get("/django/api/health")
        self.assertMatchesSchema(body, "Health")
        self.assertEqual(body["status"], "ok", body["problems"])
        self.assertEqual(body["problems"], [])
        self.assertTrue(body["database"]["reachable"])

        fills = body["streams"]["fills"]
        self.assertMatchesSchema(fills, "HealthStream")
        self.assertMatchesSchema(fills["live"], "HealthLive")
        self.assertMatchesSchema(fills["backfill"], "HealthBackfill")
        self.assertEqual(fills["live"]["next_block"], 250)
        self.assertEqual(fills["backfill"]["blocks_total"], 200)
        self.assertEqual(fills["backfill"]["blocks_done"], 150)
        self.assertEqual(fills["backfill"]["percent"], 75.0)
        self.assertEqual(fills["backfill"]["rows_written"], 8)
        self.assertEqual(fills["backfill"]["segments"], {"pending": 0, "running": 1, "done": 1, "error": 0})

        # Discovery is disabled: its idle tail is no problem
        self.assertFalse(body["streams"]["discovery"]["enabled"])
        self.assertEqual(body["streams"]["discovery"]["backfill"]["blocks_total"], 0)

        self.assertLess(body["last_chain_trade"]["seconds_ago"], 120)
        self.assertFalse(body["aggregates_ready"])
        self.assertIn("compression_policy", body)
        self.assertMatchesSchema(body["reconciliation"], "Reconciliation")
        self.assertTrue(body["reconciliation"]["ok"])


    def test_degraded_reasons(self):
        ScanSegment.objects.filter(pk=self.live.pk).update(
            last_error="RpcError: boom", updated_at=self.now - timedelta(minutes=30),
        )
        ScanSegment.objects.create(stream="fills", start_block=300, end_block=399, next_block=300, status="error")
        IngestionCheck.objects.create(windows=3, events_chain=10, missing=2, extra=1, ledger_holes=[[5, 6]], ok=False)
        self.set_ready()

        body = self.get("/django/api/health")
        self.assertEqual(body["status"], "degraded")
        problems = " | ".join(body["problems"])
        self.assertIn("last step failed", problems)
        self.assertIn("idle for", problems)
        self.assertIn("backfill segment(s) in error", problems)
        self.assertIn("2 missing, 1 extra, 1 ledger hole(s)", problems)
        self.assertTrue(body["aggregates_ready"])
        self.assertEqual(body["streams"]["fills"]["live"]["last_error"], "RpcError: boom")


    def test_no_fresh_chain_fill(self):
        with connection.cursor() as cur:
            cur.execute("DELETE FROM trades")
        body = self.get("/django/api/health")
        self.assertIn("no chain fill in the last 24 h", body["problems"])
        self.assertIsNone(body["last_chain_trade"]["time"])








############################################################
# MarketsListTests
############################################################

class MarketsListTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.make_market(M1, "Will the Lakers win the 50% game?", slug="nba-lakers", winning=0)
        self.make_market(M2, "Will Trump win 2028?", slug="trump-2028")
        self.make_market(M3, "Bitcoin Up or Down 5m", slug="btc-updown-5m")
        self.make_stats(M1, "sports", 500.0, last=self.now - timedelta(days=1), price=0.97)
        self.make_stats(M2, "politics", 900.0, last=self.now - timedelta(days=2), price=0.4)
        self.make_stats(M3, "crypto_updown", 100.0, last=self.now - timedelta(hours=1), price=None)


    def ids(self, query=""):
        return [market["condition_id"] for market in self.get("/django/api/markets" + query)["markets"]]


    def test_shape_and_default_sort_by_volume(self):
        body = self.get("/django/api/markets")
        self.assertMatchesSchema(body, "MarketList")
        self.assertFalse(body["ready"])
        self.assertEqual([m["condition_id"] for m in body["markets"]], [M2, M1, M3])
        lakers = body["markets"][1]
        self.assertMatchesSchema(lakers, "MarketSummary")
        self.assertEqual((lakers["status"], lakers["winning_index"], lakers["category"]), ("resolved", 0, "sports"))
        self.assertEqual(lakers["outcomes"], ["Yes", "No"])
        self.assertEqual(lakers["volume_usd"], 500.0)
        self.assertTrue(lakers["last_trade_at"].endswith("Z"))


    def test_filters_and_sorts(self):
        self.assertEqual(self.ids("?sort=recent"), [M3, M1, M2])
        self.assertEqual(self.ids("?status=resolved"), [M1])
        self.assertEqual(self.ids("?status=open"), [M2, M3])
        self.assertEqual(self.ids("?category=sports"), [M1])
        self.assertEqual(self.ids("?q=TRUMP"), [M2])
        self.assertEqual(self.ids("?q=50%25"), [M1])
        # LIKE wildcards in q are literal
        self.assertEqual(self.ids("?q=%25%25%25"), [])
        self.assertEqual(self.ids("?q=win&status=open&sort=recent"), [M2])


    def test_offset_pagination(self):
        first = self.get("/django/api/markets?limit=2")
        self.assertTrue(first["has_more"])
        self.assertEqual([m["condition_id"] for m in first["markets"]], [M2, M1])
        second = self.get("/django/api/markets?limit=2&offset=2")
        self.assertFalse(second["has_more"])
        self.assertEqual([m["condition_id"] for m in second["markets"]], [M3])


    def test_validation(self):
        self.assertBadRequest("/django/api/markets?q=ab", "q must be 3 to 200")
        self.assertBadRequest("/django/api/markets?category=memes", "category must be one of")
        self.assertBadRequest("/django/api/markets?status=closed", "status must be one of")
        self.assertBadRequest("/django/api/markets?sort=name", "sort must be one of")
        self.assertBadRequest("/django/api/markets?limit=0", "limit must be between 1 and 200")
        self.assertBadRequest("/django/api/markets?limit=ten", "limit must be an integer")
        self.assertBadRequest("/django/api/markets?offset=-1", "offset must be between")








############################################################
# MarketDetailTests
############################################################

class MarketDetailTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        event = Event.objects.create(polymarket_id="ev1", slug="lakers-event", title="Lakers")
        self.make_market(M1, "Will the Lakers win?", slug="nba-lakers", winning=0, event=event,
                         outcomes=(" Lakers", "Celtics "))
        self.make_stats(M1, "sports", 500.0, price=0.97)
        self.make_position(W1, M1, tok1=100.0, cash=-40.0)
        self.make_position(W2, M1, tok1=30.0, cash=-20.0)
        self.make_position(W3, M1, tok1=-70.0, cash=35.0)
        self.make_position(W4, M1, tok1=1e-9, cash=2.0)


    def test_catalog_shape_and_tokens(self):
        body = self.get(f"/django/api/markets/{M1.upper().replace('0X', '0x')}")
        self.assertMatchesSchema(body, "MarketDetail")
        self.assertEqual(body["condition_id"], M1)
        self.assertEqual(body["outcomes"], ["Lakers", "Celtics"])
        self.assertMatchesSchema(body["tokens"][0], "MarketToken")
        # uint256 ids travel as exact decimal strings
        self.assertEqual([token["token_id"] for token in body["tokens"]],
                         [str(TOKEN_BASE + 0xa1a1 * 10), str(TOKEN_BASE + 0xa1a1 * 10 + 1)])
        self.assertMatchesSchema(body["event"], "MarketEvent")
        self.assertMatchesSchema(body["resolution"], "MarketResolution")
        self.assertEqual(body["resolution"]["winning_outcome"], "Lakers")
        self.assertMatchesSchema(body["stats"], "MarketStats")
        self.assertEqual(body["stats"]["last_price1"], 0.97)


    def test_a_neg_risk_question_shows_its_groups_event(self):
        group = "0x" + "9f" * 31 + "00"
        event = Event.objects.create(neg_risk_market_id=group, title="Who will win?")
        self.make_market(M2, "Will Alice win?", event=event)
        body = self.get(f"/django/api/markets/{M2}")
        self.assertMatchesSchema(body["event"], "MarketEvent")
        self.assertEqual(body["event"], {"id": None, "slug": None, "title": "Who will win?"})
        self.assertEqual(body["neg_risk_market_id"], group)


    def test_an_untitled_group_and_no_event_at_all(self):
        self.make_market(M2, "Will Bob win?", event=Event.objects.create(neg_risk_market_id="0x" + "8e" * 32))
        self.make_market(M3, "Standalone?")
        self.assertEqual(self.get(f"/django/api/markets/{M2}")["event"], {"id": None, "slug": None, "title": None})
        body = self.get(f"/django/api/markets/{M3}")
        self.assertEqual((body["event"], body["neg_risk_market_id"]), (None, None))


    def test_holders_need_the_aggregates(self):
        body = self.get(f"/django/api/markets/{M1}")
        self.assertFalse(body["ready"])
        self.assertEqual(body["holders"], {"ready": False, "long": [], "short": []})


    def test_holders_sorted_with_realized_pnl_and_no_dust(self):
        self.set_ready()
        holders = self.get(f"/django/api/markets/{M1}")["holders"]
        self.assertMatchesSchema(holders, "Holders")
        self.assertEqual([h["address"] for h in holders["long"]], [W1, W2])
        self.assertEqual([h["address"] for h in holders["short"]], [W3])
        top = holders["long"][0]
        self.assertMatchesSchema(top, "Position")
        # Outcome 0 won: pnl = cash + 1 · tok1
        self.assertEqual((top["pnl"], top["pnl_kind"], top["payout1"]), (60.0, "realized", 1.0))
        self.assertEqual(holders["short"][0]["pnl"], 35.0 - 70.0)
        self.assertEqual(top["vwap_long1"], 0.4)


    def test_bad_and_unknown_ids(self):
        self.assertBadRequest("/django/api/markets/0x1234", "condition_id must be 0x followed by 64 hex")
        self.assertEqual(self.get(f"/django/api/markets/{UNKNOWN_MARKET}", status=404), {"error": "unknown market"})








############################################################
# MarketCandlesTests
############################################################
#
# These fills are never materialized, so their candles come
# from the real-time branch — which plan_candles only
# allows for the last 6 hours. (The materialized side is
# MaterializedCandlesTests below.)
############################################################

class MarketCandlesTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.make_market(M1)
        self.bucket = (self.now - timedelta(hours=2)).replace(minute=0, second=0)
        at = self.bucket + timedelta(minutes=10)
        insert_trades([
            {"time": at, "price": 0.40, "token_amount": 100.0, "usd_amount": 40.0},
            {"time": at + timedelta(minutes=1), "nonusdc_side": "token2", "price": 0.55, "token_amount": 50.0, "usd_amount": 27.5},
            {"time": at + timedelta(minutes=2), "direction": "SELL", "price": 0.42, "token_amount": 10.0, "usd_amount": 4.2},
            # Taker rows never count in candles
            {"time": at + timedelta(minutes=3), "role": "taker", "price": 0.99, "token_amount": 1.0, "usd_amount": 0.99},
            {"time": at + timedelta(minutes=4), "condition_id": M2, "price": 0.10},
        ])


    def test_recent_candles_from_the_real_time_branch(self):
        body = self.get(f"/django/api/markets/{M1}/candles")
        self.assertMatchesSchema(body, "CandleSeries", optional=["note"])
        # The default window (7 days without stats) is mostly not materialized
        self.assertFalse(body["complete"])
        self.assertIn("note", body)
        [candle] = body["candles"]
        self.assertMatchesSchema(candle, "Candle")
        self.assertEqual(candle["time"], self.bucket.isoformat().replace("+00:00", "Z"))
        self.assertEqual((candle["open"], candle["high"], candle["low"], candle["close"]), (0.40, 0.45, 0.40, 0.42))
        self.assertEqual(candle["vwap"], round((0.40 * 100 + 0.45 * 50 + 0.42 * 10) / 160, 4))
        self.assertEqual((candle["volume_usd"], candle["n_fills"]), (71.7, 3))


    def test_explicit_recent_window_is_complete(self):
        since = (self.now - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        body = self.get(f"/django/api/markets/{M1}/candles?since={since}")
        self.assertTrue(body["complete"])
        self.assertNotIn("note", body)
        self.assertEqual(len(body["candles"]), 1)


    def test_old_window_is_skipped_not_scanned(self):
        body = self.get(f"/django/api/markets/{M1}/candles?since=2025-01-01&until=2025-02-01")
        self.assertEqual((body["complete"], body["candles"]), (False, []))


    def test_window_validation(self):
        self.assertBadRequest(f"/django/api/markets/{M1}/candles?since=2025-01-01&until=2025-06-01", "at most 90 days")
        self.assertBadRequest(f"/django/api/markets/{M1}/candles?since=2025-02-01&until=2025-01-01", "since must be before")
        self.assertBadRequest(f"/django/api/markets/{M1}/candles?since=soon", "ISO-8601")
        self.get(f"/django/api/markets/{UNKNOWN_MARKET}/candles", status=404)








############################################################
# MaterializedCandlesTests
############################################################
#
# The materialized side of the candles. Two hours of fills
# two days ago are materialized with refresh_continuous_
# aggregate — which refuses to run inside a transaction,
# hence a TransactionTestCase (Django runs those after
# every TestCase). It cleans up trades and the
# materialization itself: neither is a table Django's flush
# empties. Pinned: the watermark is read and reported,
# materialized buckets are served, a fill in the gap
# between the watermark and the last 6 hours is NOT
# aggregated on the fly, a fill of the last hours is.
############################################################

class MaterializedCandlesTests(TransactionTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.enterClassContext(quiet_request_log())


    def setUp(self):
        log_in(self.client, make_admin())
        now = dj_timezone.now()
        self.base = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=48)
        self.recent = now - timedelta(minutes=30)
        Market.objects.create(condition_id=M1, question="Materialized market")
        insert_trades([
            {"time": self.base + timedelta(minutes=10), "price": 0.20},
            {"time": self.base + timedelta(hours=1, minutes=5), "price": 0.30},
            {"time": self.base + timedelta(hours=5), "price": 0.90},
            {"time": self.recent, "price": 0.60},
        ])
        with connection.cursor() as cur:
            cur.execute("CALL refresh_continuous_aggregate('market_candles_1h', %s, %s)",
                        [self.base, self.base + timedelta(hours=3)])


    def tearDown(self):
        with connection.cursor() as cur:
            cur.execute("DELETE FROM trades")
            cur.execute("CALL refresh_continuous_aggregate('market_candles_1h', NULL, NULL)")


    def candles(self, since, until):
        response = self.client.get(
            f"/django/api/markets/{M1}/candles?since={since:%Y-%m-%dT%H:%M:%SZ}&until={until:%Y-%m-%dT%H:%M:%SZ}"
        )
        self.assertEqual(response.status_code, 200, response.content[:300])
        return response.json()


    def test_materialized_window_is_complete(self):
        # The watermark is the end of the newest materialized
        # bucket WITH data — not the end of the refresh window
        watermark = candle_watermark()
        self.assertEqual(watermark, self.base + timedelta(hours=2))
        body = self.candles(self.base, watermark)
        self.assertTrue(body["complete"])
        self.assertEqual(body["materialized_until"], to_api(watermark))
        self.assertEqual([c["close"] for c in body["candles"]], [0.20, 0.30])


    def test_gap_is_skipped_and_the_last_hours_are_live(self):
        body = self.candles(self.base, dj_timezone.now())
        self.assertFalse(body["complete"])
        # The 0.90 fill sits after the watermark but before the
        # last 6 hours: skipped, not aggregated from raw trades
        self.assertEqual([c["close"] for c in body["candles"]], [0.20, 0.30, 0.60])








############################################################
# MarketTradesTests
############################################################

class MarketTradesTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.make_market(M1)
        base = self.now - timedelta(hours=1)
        # Two rows share a time (the keyset tie-break), one is
        # a taker row, one belongs to another market, one is
        # older than the default 24 h window; the tape row
        # keeps the 0x its January–April 2026 rows were stored
        # with, and the second page of two ends on it
        insert_trades([
            {"time": base, "log_index": 1},
            {"time": base, "log_index": 2, "role": "taker", "direction": "SELL"},
            {"time": base - timedelta(minutes=5), "nonusdc_side": "token2", "price": 0.3},
            {"time": base - timedelta(minutes=9), "source": None, "token_id": None, "exchange": None, "fee": None,
             "tx_hash": "0x" + "cd" * 32},
            {"time": base - timedelta(minutes=12)},
            {"time": base - timedelta(minutes=7), "condition_id": M2},
            {"time": self.now - timedelta(days=2)},
        ])


    def test_keyset_pages_cover_the_window_exactly_once(self):
        seen, cursor, pages = [], None, 0
        while True:
            body = self.get(f"/django/api/markets/{M1}/trades?limit=2" + (f"&cursor={cursor}" if cursor else ""))
            seen += [(t["time"], t["tx_hash"], t["log_index"]) for t in body["trades"]]
            pages += 1
            cursor = body["next_cursor"]
            if cursor is None:
                break
        self.assertEqual(pages, 3)
        self.assertEqual(len(seen), 5)
        self.assertEqual(seen, sorted(seen, reverse=True))
        self.assertEqual(len(set(seen)), 5)


    def test_shape_and_row_fields(self):
        body = self.get(f"/django/api/markets/{M1}/trades")
        self.assertMatchesSchema(body, "MarketTrades")
        trades = body["trades"]
        self.assertEqual(len(trades), 5)
        for trade in trades:
            self.assertMatchesSchema(trade, "Trade")
            self.assertRegex(trade["tx_hash"], r"^0x[0-9a-f]{64}$")
        by_side = {t["side"]: t for t in trades}
        self.assertEqual(by_side["token2"]["price1"], 0.7)
        tape = [t for t in trades if t["source"] == "tape"]
        self.assertEqual(len(tape), 1)
        self.assertIsNone(tape[0]["token_id"])
        chain = [t for t in trades if t["source"] == "chain"]
        self.assertEqual(chain[0]["token_id"], str(TOKEN_BASE))


    def test_role_filter(self):
        body = self.get(f"/django/api/markets/{M1}/trades?role=taker")
        self.assertEqual([t["role"] for t in body["trades"]], ["taker"])
        self.assertEqual(len(self.get(f"/django/api/markets/{M1}/trades?role=maker")["trades"]), 4)


    def test_window_rules(self):
        since = (self.now - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(len(self.get(f"/django/api/markets/{M1}/trades?since={since}")["trades"]), 6)
        self.assertBadRequest(f"/django/api/markets/{M1}/trades?since=2026-01-01", "last 7 days only")
        self.assertBadRequest(f"/django/api/markets/{M1}/trades?limit=1001", "limit must be between 1 and 1000")
        self.assertBadRequest(f"/django/api/markets/{M1}/trades?cursor=abc", "cursor is malformed")
        self.assertBadRequest(f"/django/api/markets/{M1}/trades?role=bot", "role must be one of")
        self.get(f"/django/api/markets/{UNKNOWN_MARKET}/trades", status=404)








############################################################
# WalletDetailTests
############################################################
#
# Four positions, one per PnL case: realized (0/1 winner),
# marked at the last price, unmarkable (no price yet),
# realized on a split payout (win1 = ½).
############################################################

class WalletDetailTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        self.make_market(M1, "Resolved market", winning=0)
        self.make_market(M2, "Open market")
        self.make_market(M3, "Unpriced market")
        self.make_market(M4, "Cancelled market", payout=[1, 1])
        self.make_stats(M1, "sports", price=0.99)
        self.make_stats(M2, "politics", price=0.3)
        self.make_position(W1, M1, tok1=100.0, cash=-40.0, last=self.now - timedelta(days=3))
        self.make_position(W1, M2, tok1=-50.0, cash=20.0, last=self.now - timedelta(days=1))
        self.make_position(W1, M3, tok1=10.0, cash=-5.0, last=self.now - timedelta(days=2))
        self.make_position(W1, M4, tok1=40.0, cash=-30.0, last=self.now - timedelta(days=4))


    def test_positions_by_abs_pnl_with_every_pnl_kind(self):
        self.set_ready()
        body = self.get(f"/django/api/wallets/{W1}")
        self.assertMatchesSchema(body, "WalletDetail", optional=["stats_note"])
        self.assertTrue(body["ready"])
        self.assertIsNone(body["stats"])
        self.assertIn("stats_note", body)
        self.assertMatchesSchema(body["positions"], "WalletPositions")

        items = body["positions"]["items"]
        self.assertMatchesSchema(items[0], "Position", "WalletPositionMarket")
        self.assertEqual([p["condition_id"] for p in items], [M1, M4, M2, M3])
        pnl = {p["condition_id"]: (p["pnl"], p["pnl_kind"]) for p in items}
        self.assertEqual(pnl[M1], (60.0, "realized"))
        self.assertEqual(pnl[M4], (-10.0, "realized"))
        self.assertEqual(pnl[M2], (5.0, "marked"))
        self.assertEqual(pnl[M3], (None, None))
        self.assertEqual(items[0]["question"], "Resolved market")
        self.assertEqual(items[0]["category"], "sports")


    def test_recent_sort_and_pagination(self):
        self.set_ready()
        first = self.get(f"/django/api/wallets/{W1}?sort=recent&limit=3")["positions"]
        self.assertEqual([p["condition_id"] for p in first["items"]], [M2, M3, M1])
        self.assertTrue(first["has_more"])
        second = self.get(f"/django/api/wallets/{W1}?sort=recent&limit=3&offset=3")["positions"]
        self.assertEqual([p["condition_id"] for p in second["items"]], [M4])
        self.assertFalse(second["has_more"])


    def test_stats_row(self):
        self.set_ready()
        WalletStats.objects.create(wallet=wallet_of(W1), n_markets=4, n_resolved=2, n_trades=16, usd_vol=200.0,
                                   pnl_resolved=60.0, roi=0.5, win_rate=0.5, top_category="sports",
                                   archetype="maker", details={"k": 1})
        body = self.get(f"/django/api/wallets/{W1}")
        self.assertMatchesSchema(body["stats"], "WalletStats")
        self.assertNotIn("stats_note", body)
        self.assertEqual((body["stats"]["roi"], body["stats"]["archetype"], body["stats"]["details"]), (0.5, "maker", {"k": 1}))


    def test_not_ready_and_unknown(self):
        body = self.get(f"/django/api/wallets/{W1}")
        self.assertFalse(body["ready"])
        self.assertEqual(body["positions"]["items"], [])
        # Not ready: an unknown wallet cannot be told apart yet
        self.get(f"/django/api/wallets/{UNKNOWN_WALLET}")
        self.set_ready()
        self.assertEqual(self.get(f"/django/api/wallets/{UNKNOWN_WALLET}", status=404), {"error": "unknown wallet"})
        self.assertBadRequest("/django/api/wallets/0x12", "address must be 0x followed by 40 hex")
        self.assertBadRequest(f"/django/api/wallets/{W1}?sort=size", "sort must be one of")








############################################################
# StatsReadTimeoutTests
############################################################
#
# The two WalletStats reads that ran without a statement
# timeout — the wallet page's stats row, the smart-money
# panel's stats stamp — against a session holding the table
# exclusively (what a reader meets while the nightly swap
# waits for its lock): a 503 after the timeout, never a
# backend pinned until the lock goes. The locking session
# ends itself after 30 s idle in its transaction, so a read
# without the timeout fails the test instead of hanging it.
# No WalletStats row is written here: the test transaction
# must hold no lock on the table.
############################################################

class StatsReadTimeoutTests(ApiTestCase):

    @contextmanager
    def walletstats_locked(self):
        other = connections.create_connection("default")
        try:
            with other.cursor() as cur:
                cur.execute("SET idle_in_transaction_session_timeout = '30s'")
                cur.execute("BEGIN")
                cur.execute("LOCK TABLE analytics_walletstats IN ACCESS EXCLUSIVE MODE NOWAIT")
                yield
                cur.execute("ROLLBACK")
        finally:
            other.close()


    def test_wallet_detail_and_smart_money_give_up_on_the_lock(self):
        self.set_ready()
        self.make_market(M1)
        self.make_position(W1, M1, tok1=10.0, cash=-5.0)
        with self.walletstats_locked(), \
             mock.patch("analytics.api.wallets_views.DEFAULT_TIMEOUT_MS", 300), \
             mock.patch("analytics.api.markets_views.DEFAULT_TIMEOUT_MS", 300):
            self.assertIn("took too long", self.get(f"/django/api/wallets/{W1}", status=503)["error"])
            self.assertIn("took too long", self.get(f"/django/api/markets/{M1}/smart-money", status=503)["error"])

        # The lock gone, both answer again
        self.assertIsNone(self.get(f"/django/api/wallets/{W1}")["stats"])
        self.assertFalse(self.get(f"/django/api/markets/{M1}/smart-money")["ready"])








############################################################
# WalletTradesTests
############################################################

class WalletTradesTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        insert_trades([
            {"time": self.now - timedelta(hours=1), "address": W1, "condition_id": M1},
            {"time": self.now - timedelta(hours=2), "address": W1, "condition_id": M2},
            {"time": self.now - timedelta(days=3), "address": W1, "condition_id": M1},
            {"time": self.now - timedelta(days=40), "address": W1, "condition_id": M1},
            {"time": self.now - timedelta(hours=1), "address": W2, "condition_id": M1},
        ])


    def test_default_window_and_shape(self):
        body = self.get(f"/django/api/wallets/{W1.upper().replace('0X', '0x')}/trades")
        self.assertMatchesSchema(body, "WalletTrades")
        self.assertEqual(body["address"], W1)
        self.assertEqual(len(body["trades"]), 3)
        self.assertTrue(all(t["address"] == W1 for t in body["trades"]))
        self.assertIsNone(body["next_cursor"])


    def test_market_filter_pages_and_history(self):
        body = self.get(f"/django/api/wallets/{W1}/trades?condition_id={M1}&limit=1")
        self.assertEqual(len(body["trades"]), 1)
        page2 = self.get(f"/django/api/wallets/{W1}/trades?condition_id={M1}&limit=1&cursor={body['next_cursor']}")
        self.assertEqual(len(page2["trades"]), 1)
        self.assertIsNone(page2["next_cursor"])
        self.assertLess(page2["trades"][0]["time"], body["trades"][0]["time"])

        since = (self.now - timedelta(days=60)).strftime("%Y-%m-%d")
        self.assertEqual(len(self.get(f"/django/api/wallets/{W1}/trades?since={since}")["trades"]), 4)


    def pages(self, query):
        # Every page at limit=1: (time, market) of each fill served
        served, cursor = [], ""
        while True:
            body = self.get(f"/django/api/wallets/{W1}/trades?limit=1{query}" + (f"&cursor={cursor}" if cursor else ""))
            served += [(t["time"], t["condition_id"]) for t in body["trades"]]
            cursor = body["next_cursor"]
            if not cursor:
                return served


    def test_market_by_market_matches_the_address_scan(self):
        query = "&since=" + (self.now - timedelta(days=60)).strftime("%Y-%m-%d")
        scanned = self.pages(query)
        self.assertEqual(len(scanned), 4)

        self.set_ready()
        WalletMarket.objects.create(wallet=wallet_of(W1), market=market_of(M1), first_at=self.now - timedelta(days=40),
                                    last_at=self.now - timedelta(hours=1))
        WalletMarket.objects.create(wallet=wallet_of(W1), market=market_of(M2), first_at=self.now - timedelta(hours=2),
                                    last_at=self.now - timedelta(hours=2))
        self.assertEqual(self.pages(query), scanned)

        # Proof the ledger drives it: a market it does not list is
        # not probed; over the market cap the address scan returns
        WalletMarket.objects.filter(market__condition_id=M2).delete()
        self.assertEqual([m for _, m in self.pages(query)], [M1] * 3)
        with mock.patch("analytics.api.wallets_views.WALLET_TRADES_MARKETS", 0):
            self.assertEqual(self.pages(query), scanned)


    def test_window_validation(self):
        self.assertBadRequest(f"/django/api/wallets/{W1}/trades?since=2025-01-01&until=2025-06-01", "at most 90 days")
        self.assertBadRequest(f"/django/api/wallets/{W1}/trades?since=2025-01-01", "at most 90 days")
        self.assertBadRequest(f"/django/api/wallets/{W1}/trades?condition_id=0x12", "condition_id must be")
        self.assertBadRequest("/django/api/wallets/nope/trades", "address must be")








############################################################
# LeaderboardTests
############################################################

class LeaderboardTests(ApiTestCase):

    def setUp(self):
        super().setUp()
        WalletStats.objects.create(wallet=wallet_of(W1), n_markets=30, n_resolved=25, pnl_resolved=100.0, roi=0.5,
                                   usd_vol=12_000.0, top_category="sports", archetype="maker", skill_score=0.9)
        WalletStats.objects.create(wallet=wallet_of(W2), n_markets=40, n_resolved=30, pnl_resolved=300.0, roi=None,
                                   usd_vol=5000.0, top_category="politics")
        WalletStats.objects.create(wallet=wallet_of(W3), n_markets=5, n_resolved=5, pnl_resolved=1000.0, roi=3.0,
                                   usd_vol=10.0)
        WalletStats.objects.create(wallet=wallet_of(W4), n_markets=60, n_resolved=50, pnl_resolved=-50.0, roi=-0.1,
                                   usd_vol=15_000.0, skill_score=0.1)


    def ranking(self, query=""):
        return [row["address"] for row in self.get("/django/api/leaderboard" + query)["wallets"]]


    def test_default_ranking_and_shape(self):
        body = self.get("/django/api/leaderboard")
        self.assertMatchesSchema(body, "Leaderboard")
        self.assertTrue(body["ready"])
        self.assertEqual([row["address"] for row in body["wallets"]], [W2, W1, W4])
        self.assertEqual([row["rank"] for row in body["wallets"]], [1, 2, 3])
        self.assertMatchesSchema(body["wallets"][0], "LeaderboardRank", "WalletStats", optional=["details"])
        self.assertNotIn("details", body["wallets"][0])


    def test_skill_tiers_and_updown_skill(self):
        WalletStats.objects.filter(wallet__address=W1).update(skill_tier="top1")
        WalletStats.objects.filter(wallet__address=W4).update(skill_tier="bot", skill_score_ud=0.05,
                                                              skill_tier_ud="top1")
        self.assertEqual(self.ranking("?metric=skill_score&tier=top1"), [W1])
        self.assertEqual(self.ranking("?metric=skill_score&tier=top"), [])
        self.assertEqual(self.ranking("?metric=skill_score_ud"), [W4])
        self.assertEqual(self.ranking("?metric=skill_score_ud&tier=top1"), [W4])
        row = self.get("/django/api/leaderboard?metric=skill_score_ud")["wallets"][0]
        self.assertEqual((row["skill_tier"], row["skill_tier_ud"]), ("bot", "top1"))
        self.assertBadRequest("/django/api/leaderboard?tier=best", "tier must be one of")

        # Under $10k of turnover a wallet is left out of the skill
        # rankings (near-zero-variance siblings), not the others
        WalletStats.objects.filter(wallet__address=W4).update(usd_vol=9000.0)
        self.assertEqual(self.ranking("?metric=skill_score"), [W1])
        self.assertEqual(self.ranking("?metric=skill_score_ud"), [])
        self.assertIn(W4, self.ranking("?metric=volume"))


    def test_informed_rankings(self):
        WalletStats.objects.filter(wallet__address=W1).update(informed_score=0.4, informed_score_ud=2.0)
        WalletStats.objects.filter(wallet__address=W4).update(informed_score=1.2)
        WalletStats.objects.filter(wallet__address=W2).update(informed_score=5.0)       # under $10k of turnover
        self.assertEqual(self.ranking("?metric=informed_score"), [W4, W1])
        self.assertEqual(self.ranking("?metric=informed_score_ud"), [W1])
        row = self.get("/django/api/leaderboard?metric=informed_score_ud")["wallets"][0]
        self.assertEqual((row["informed_score"], row["informed_score_ud"]), (0.4, 2.0))

        # tier narrows by the skill tier of the metric's domain
        WalletStats.objects.filter(wallet__address=W1).update(skill_tier_ud="top")
        self.assertEqual(self.ranking("?metric=informed_score_ud&tier=top"), [W1])
        self.assertEqual(self.ranking("?metric=informed_score&tier=top"), [])


    def test_metrics_and_filters(self):
        self.assertEqual(self.ranking("?metric=roi"), [W1, W4])
        self.assertEqual(self.ranking("?metric=volume"), [W4, W1, W2])
        self.assertEqual(self.ranking("?metric=skill_score"), [W1, W4])
        self.assertEqual(self.ranking("?min_markets=0"), [W3, W2, W1, W4])
        self.assertEqual(self.ranking("?category=sports"), [W1])
        self.assertEqual(self.ranking("?archetype=maker"), [W1])
        self.assertEqual(self.ranking("?limit=1"), [W2])


    def test_validation_and_empty_table(self):
        self.assertBadRequest("/django/api/leaderboard?metric=luck", "metric must be one of")
        self.assertBadRequest("/django/api/leaderboard?min_markets=-1", "min_markets must be between")
        self.assertBadRequest("/django/api/leaderboard?archetype=a%20b", "archetype must be")
        WalletStats.objects.all().delete()
        body = self.get("/django/api/leaderboard")
        self.assertEqual((body["ready"], body["wallets"], body["computed_at"]), (False, [], None))
