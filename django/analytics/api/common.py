############################################################
#  [*] API plumbing — errors, parameters, wire formats, SQL
#
#  Shared by every view in analytics/api/, so all endpoints
#  validate, fail and format the same way:
#
#    ApiError, api_view  — a view raises ApiError(status,
#                          message) and the client gets
#                          {"error": message} with that
#                          status; api_view also answers
#                          405 to anything but GET/HEAD
#    statement_timeout,  — every heavy statement runs in a
#    fetch                 savepoint under SET LOCAL
#                          statement_timeout, so a bad plan
#                          costs the client a 503, never a
#                          pinned database backend
#    aggregates_ready    — the analytics handover flag that
#                          gates every WalletMarket read
#    to_api, rnd,        — the wire formats: ISO-8601 UTC
#    outcome_labels        timestamps ending in Z, rounded
#                          floats (NaN/inf become null), the
#                          outcome names of a page's markets
#    *_param, *_arg,     — query-string / path validation,
#    time_window           400 with a readable message
#    not_found,          — the JSON handler404/handler500
#    server_error          registered in config/urls.py
############################################################


import math
import re
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import wraps

from django.db import OperationalError, connection, transaction
from django.http import JsonResponse

from analytics.models import AnalyticsState


# Path identifiers, compared lowercase — the database
# stores every address and condition id that way
ADDRESS_RE = re.compile(r"0x[0-9a-f]{40}")
CONDITION_ID_RE = re.compile(r"0x[0-9a-f]{64}")

# The values categories.CATEGORY_SQL can produce
CATEGORIES = ["crypto_updown", "sports", "crypto_other", "economics", "politics", "weather", "culture", "other"]

# The ceiling for one API statement unless the caller
# passes its own
DEFAULT_TIMEOUT_MS = 5000

# SQLSTATE of a statement cancelled by statement_timeout
QUERY_CANCELED = "57014"








############################################################
# ApiError
############################################################
#
# The one way a view refuses a request: 400 (bad
# parameter), 404 (unknown market or wallet), 503 (a
# statement ran into its timeout). api_view turns it into
# the JSON error body.
#
# Used by:
#   - the *_param / *_arg helpers and statement_timeout
#     (below), trades.decode_cursor
#   - every view in analytics/api/
############################################################

class ApiError(Exception):

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message








############################################################
# api_view
############################################################
#
# Decorator for every endpoint: GET (and HEAD) only —
# anything else is a JSON 405 with an Allow header — and an
# ApiError raised anywhere inside the view becomes its JSON
# error response.
#
# Used by:
#   - every view in analytics/api/*_views.py
#   - ops/api: control_views' GET routes, auth_views.me_view
############################################################

def api_view(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.method not in ("GET", "HEAD"):
            return JsonResponse({"error": f"method {request.method} not allowed"}, status=405, headers={"Allow": "GET"})
        try:
            return view(request, *args, **kwargs)
        except ApiError as error:
            return JsonResponse({"error": error.message}, status=error.status)
    return wrapper








############################################################
# statement_timeout
############################################################
#
# Context manager: everything inside runs in a savepoint
# with SET LOCAL statement_timeout = `ms`. A cancelled
# statement rolls back only that savepoint — the request's
# ATOMIC_REQUESTS transaction stays usable — and surfaces
# as ApiError(503). Works for raw SQL and ORM querysets
# alike (evaluate the queryset inside the block).
#
# Used by:
#   - fetch (below)
#   - wallets_views.leaderboard — the ORM ranking query;
#     wallets_views.wallet_detail — the WalletStats row
#   - markets_views.market_smart_money — the stats stamp and
#     the panel; edges_views.edges_calibration_live
############################################################

@contextmanager
def statement_timeout(ms):
    try:
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(f"SET LOCAL statement_timeout = {int(ms)}")
            yield
    except OperationalError as error:
        if getattr(error.__cause__, "pgcode", None) == QUERY_CANCELED:
            raise ApiError(503, "the query took too long — narrow the time window or the filters") from error
        raise








############################################################
# fetch
############################################################
#
# One raw SQL statement → its rows as dicts, under
# statement_timeout. Values are always bound (%s) — nothing
# a client sends is ever formatted into the SQL text. jsonb
# columns come back as TEXT (Django's psycopg2 backend
# disables the driver's JSON decoding).
#
# Used by:
#   - every analytics/api view that reads with raw SQL
#   - trades.trades_page
############################################################

def fetch(sql, params=None, timeout_ms=DEFAULT_TIMEOUT_MS):
    with statement_timeout(timeout_ms), connection.cursor() as cur:
        cur.execute(sql, params)
        columns = [column.name for column in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]








############################################################
# aggregates_ready
############################################################
#
# The analytics handover flag (analytics/deltas.py): until a
# full load of WalletMarket/MarketStats has turned it on,
# those tables are empty or half loaded — and a load builds
# their indexes last — so nothing may query them by wallet
# or market before this says True.
#
# Used by:
#   - system_views.health, markets_views (list, detail),
#     wallets_views.wallet_detail
############################################################

def aggregates_ready():
    return AnalyticsState.objects.filter(name="aggregates_ready", enabled=True).exists()








############################################################
# to_api
############################################################
#
# A timestamp as the API publishes it: ISO-8601 in UTC with
# a Z suffix, whole seconds (every trade time is a block
# timestamp — seconds anyway). None stays None.
#
# Used by:
#   - every serializer in analytics/api/
############################################################

def to_api(value):
    if value is None:
        return None
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")








############################################################
# rnd
############################################################
#
# A float rounded for the wire; None, NaN and ±inf become
# None (JSON has no NaN), and -0.0 becomes 0.0.
#
# Used by:
#   - every serializer in analytics/api/
############################################################

def rnd(value, digits):
    if value is None:
        return None
    value = float(value)
    if math.isnan(value) or math.isinf(value):
        return None
    return round(value, digits) + 0.0








############################################################
# outcome_labels
############################################################
#
# The outcome names of each given market (by catalog id),
# in outcome order, from its MarketToken rows — the catalog
# keeps them nowhere else — in one query for a whole page.
# A market without token rows (a tape stub) is missing from
# the result, so callers default to no names. Names are
# stripped: Gamma's labels carried stray spaces (" Fingers
# Crossed Female") until polyscanner 0015 trimmed the
# stored ones.
#
# Used by:
#   - markets_views.markets_list, wallets_views.wallet_detail
############################################################

def outcome_labels(market_ids):
    if not market_ids:
        return {}
    rows = fetch("""
        SELECT market_id, array_agg(outcome ORDER BY outcome_index) AS labels
        FROM polyscanner_markettoken
        WHERE market_id = ANY(%s)
        GROUP BY market_id
    """, [list(market_ids)])
    return {row["market_id"]: [label.strip() for label in row["labels"]] for row in rows}








############################################################
# int_param
############################################################
#
# An integer query parameter within [low, high]; missing or
# empty means `default`. Out-of-range values are refused
# (400), never silently clamped.
#
# Used by:
#   - the limit / offset / min_markets parameters of every
#     list endpoint
############################################################

def int_param(request, name, default, low, high):
    raw = request.GET.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ApiError(400, f"{name} must be an integer")
    if not low <= value <= high:
        raise ApiError(400, f"{name} must be between {low} and {high}")
    return value








############################################################
# choice_param
############################################################
#
# A lowercase enum query parameter; missing or empty means
# `default`.
#
# Used by:
#   - status / sort / role / metric parameters
############################################################

def choice_param(request, name, choices, default):
    raw = request.GET.get(name, "").strip().lower()
    if not raw:
        return default
    if raw not in choices:
        raise ApiError(400, f"{name} must be one of: {', '.join(choices)}")
    return raw








############################################################
# category_param
############################################################
#
# Optional market category filter — one of CATEGORIES, or
# None when absent.
#
# Used by:
#   - markets_views.markets_list, wallets_views.leaderboard
############################################################

def category_param(request, name="category"):
    raw = request.GET.get(name, "").strip().lower()
    if not raw:
        return None
    if raw not in CATEGORIES:
        raise ApiError(400, f"{name} must be one of: {', '.join(CATEGORIES)}")
    return raw








############################################################
# time_param
############################################################
#
# A timestamp query parameter: unix seconds, or ISO-8601
# (a date, or a date-time with or without offset — naive
# means UTC). Returns an aware UTC datetime, or None when
# absent. An unencoded "+03:00" offset reaches Django as
# " 03:00" (a query-string + is a space), so a space before
# a trailing offset is read back as +.
#
# Used by:
#   - time_window (below), markets_views.market_candles
############################################################

def time_param(request, name):
    raw = request.GET.get(name, "").strip()
    if not raw:
        return None
    raw = re.sub(r"(T[0-9:.]+) ([0-9]{2}:?[0-9]{2})$", r"\1+\2", raw)
    try:
        if raw.isdigit():
            value = datetime.fromtimestamp(int(raw), timezone.utc)
        else:
            value = datetime.fromisoformat(raw)
    except (ValueError, OverflowError, OSError):
        raise ApiError(400, f"{name} must be an ISO-8601 timestamp or unix seconds")
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)








############################################################
# time_window
############################################################
#
# The [since, until) window of a trades endpoint: until
# defaults to now, since to until − default_span; since
# must precede until and the span may not exceed max_span.
# Both bounds become literal parameters of the query, which
# is what lets TimescaleDB exclude chunks at plan time.
#
# Used by:
#   - markets_views.market_trades, wallets_views.wallet_trades
############################################################

def time_window(request, now, default_span, max_span):
    until = time_param(request, "until") or now
    since = time_param(request, "since") or until - default_span
    if since >= until:
        raise ApiError(400, "since must be before until")
    if until - since > max_span:
        raise ApiError(400, f"the window may span at most {max_span // timedelta(days=1)} days")
    return since, until








############################################################
# address_arg
############################################################
#
# A wallet address from the path (or a filter), lowercased
# and format-checked: 0x + 40 hex, else 400. Well-formed
# but unknown is the view's 404 to decide.
#
# Used by:
#   - wallets_views.wallet_detail, wallets_views.
#     wallet_trades
############################################################

def address_arg(value):
    value = value.strip().lower()
    if not ADDRESS_RE.fullmatch(value):
        raise ApiError(400, "address must be 0x followed by 40 hex characters")
    return value








############################################################
# condition_id_arg
############################################################
#
# A market condition id from the path (or a filter),
# lowercased and format-checked: 0x + 64 hex, else 400.
#
# Used by:
#   - every markets_views /markets/<condition_id>… view
#   - wallets_views.wallet_trades — its condition_id filter
############################################################

def condition_id_arg(value):
    value = value.strip().lower()
    if not CONDITION_ID_RE.fullmatch(value):
        raise ApiError(400, "condition_id must be 0x followed by 64 hex characters")
    return value








############################################################
# not_found
############################################################
#
# Django's handler404 in JSON, so unknown paths answer in
# the API's format. Only active with DEBUG off — the dev
# server shows Django's debug page instead.
#
# Used by:
#   - config/urls.py (handler404)
############################################################

def not_found(request, exception=None):
    return JsonResponse({"error": "not found"}, status=404)








############################################################
# server_error
############################################################
#
# Django's handler500 in JSON (DEBUG off only, like
# not_found).
#
# Used by:
#   - config/urls.py (handler500)
############################################################

def server_error(request):
    return JsonResponse({"error": "internal server error"}, status=500)
