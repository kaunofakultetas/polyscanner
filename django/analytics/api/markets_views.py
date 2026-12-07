############################################################
#  [*] Market endpoints — catalog, stats, holders, candles
#
#  Markets as the analytics layer sees them: the catalog
#  (polyscanner Market / MarketToken / MarketResolution)
#  joined with MarketStats (maker-fill volume, first/last
#  trade, last price), the biggest holders from WalletMarket,
#  hourly candles from the market_candles_1h continuous
#  aggregate, and a bounded window of raw fills.
#
#  Prices are token1-equivalent throughout ("price1": the
#  probability of outcome 0 / answer1; outcome 1 trades at
#  1 − price1).
#
#    GET /django/api/markets                            — list / search
#    GET /django/api/markets/<condition_id>             — one market
#    GET /django/api/markets/<condition_id>/candles     — hourly OHLC
#    GET /django/api/markets/<condition_id>/trades      — recent fills
#    GET /django/api/markets/<condition_id>/smart-money — skilled wallets
############################################################


from datetime import timedelta

from django.db import connection
from django.http import JsonResponse
from django.utils import timezone

from analytics.models import MarketStats, WalletStats
from analytics.scores import TIER_PERCENTILES
from analytics.smart_money import market_panel, stale_bucket
from polyscanner.models import Market, MarketResolution, MarketToken

from .common import (
    DEFAULT_TIMEOUT_MS,
    ApiError,
    aggregates_ready,
    api_view,
    category_param,
    choice_param,
    condition_id_arg,
    fetch,
    int_param,
    outcome_labels,
    rnd,
    statement_timeout,
    time_param,
    time_window,
    to_api,
)
from .positions import POSITION_COLUMNS, POSITION_JOINS, position_row
from .trades import decode_cursor, trades_page


# Holders per side on the market page, and the dust floor:
# float sums of a closed position leave |tok1| ~ 1e-12
# behind, and one micro-token is the chain's unit
HOLDERS_PER_SIDE = 20
DUST_TOKENS = 1e-6

# Candles: one call spans at most this much; the continuous
# aggregate's real-time branch (raw trades after the
# materialization watermark) is only ever asked for data
# this recent — see plan_candles
CANDLES_MAX_SPAN = timedelta(days=90)
CANDLES_REALTIME = timedelta(hours=6)
HOUR = timedelta(hours=1)

# Market trades: only the uncompressed recent chunks —
# condition_id is not what compressed batches are ordered
# by, so an older window would decompress whole weeks
MARKET_TRADES_DEFAULT = timedelta(hours=24)
MARKET_TRADES_MAX = timedelta(days=7)

# markets_list ?sort= → ORDER BY; the market id breaks ties
# so offset pages never overlap
LIST_SORTS = {
    "volume": "s.volume_usd DESC, s.market_id",
    "recent": "s.last_at DESC, s.market_id",
}








############################################################
# escape_like
############################################################
#
# A client search string → a LIKE pattern matching it
# literally (PostgreSQL's default LIKE escape is the
# backslash).
#
# Used by:
#   - markets_list (below)
############################################################

def escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")








############################################################
# market_summary
############################################################
#
# One markets_list row and its outcome names → the list's
# market object. question and slug are NULL where the
# catalog does not know them.
#
# Used by:
#   - markets_list (below)
############################################################

def market_summary(row, outcomes):
    return {
        "condition_id": row["condition_id"],
        "question": row["question"],
        "slug": row["slug"],
        "category": row["category"] or None,
        "neg_risk": row["neg_risk"],
        "outcomes": outcomes,
        "status": "resolved" if row["resolved"] else "open",
        "winning_index": row["winning_index"],
        "resolved_at": to_api(row["resolved_at"]),
        "volume_usd": rnd(row["volume_usd"], 2),
        "n_fills": row["n_fills"],
        "first_trade_at": to_api(row["first_at"]),
        "last_trade_at": to_api(row["last_at"]),
        "last_price1": rnd(row["last_price1"], 4),
    }








############################################################
# markets_list
############################################################
#
# GET /django/api/markets
#
# Traded markets (one MarketStats row each) with their
# catalog fields and resolution. Filters: q (question
# ILIKE, 3–200 chars, matched literally), category, status
# (open = no resolution yet, resolved, all); sort volume
# (maker-fill USD) or recent (last trade); limit ≤ 200,
# offset ≤ 10000; has_more says whether another page exists
# (limit + 1 rows are read — no COUNT).
#
# The page is cut from MarketStats FIRST (the MATERIALIZED
# CTE) and only then joined to the 2.7 GB market table, so
# an unfiltered list never scans the catalog. q and status
# need the catalog join inside the CTE — fast only with the
# indexes requested for them (see the report: MarketStats
# volume index, trigram index on question); until those
# exist the statement timeout turns a slow search into a
# 503. `ready` is false while a full load is (re)building
# MarketStats — the list is then partial.
#
# Used by:
#   - no frontend yet — swagger/swagger.yaml documents it
#   - analytics/tests/test_api.py (MarketsListTests)
############################################################

@api_view
def markets_list(request):
    q = request.GET.get("q", "").strip()
    if q and not 3 <= len(q) <= 200:
        raise ApiError(400, "q must be 3 to 200 characters long")
    category = category_param(request)
    status = choice_param(request, "status", ["open", "resolved", "all"], "all")
    sort = choice_param(request, "sort", list(LIST_SORTS), "volume")
    limit = int_param(request, "limit", 50, 1, 200)
    offset = int_param(request, "offset", 0, 0, 10000)

    joins, where, params = "", [], []
    if category:
        where.append("s.category = %s")
        params.append(category)
    if q or status != "all":
        joins = """
            JOIN polyscanner_market mf ON mf.id = s.market_id
            LEFT JOIN polyscanner_marketresolution rf ON rf.market_id = s.market_id
        """
    if q:
        where.append("mf.question ILIKE %s")
        params.append(f"%{escape_like(q)}%")
    if status == "open":
        where.append("rf.market_id IS NULL")
    elif status == "resolved":
        where.append("rf.market_id IS NOT NULL")

    order = LIST_SORTS[sort]
    rows = fetch(f"""
        WITH page AS MATERIALIZED (
            SELECT s.*
            FROM analytics_marketstats s
            {joins}
            {('WHERE ' + ' AND '.join(where)) if where else ''}
            ORDER BY {order}
            LIMIT %s OFFSET %s
        )
        SELECT s.market_id, m.condition_id, s.category, s.volume_usd, s.n_fills, s.first_at, s.last_at,
               s.last_price1, m.question, m.slug, m.neg_risk,
               r.market_id IS NOT NULL AS resolved, r.winning_index, r.resolved_at
        FROM page s
        JOIN polyscanner_market m ON m.id = s.market_id
        LEFT JOIN polyscanner_marketresolution r ON r.market_id = s.market_id
        ORDER BY {order}
    """, params + [limit + 1, offset])

    labels = outcome_labels([row["market_id"] for row in rows[:limit]])
    return JsonResponse({
        "ready": aggregates_ready(),
        "q": q or None,
        "category": category,
        "status": status,
        "sort": sort,
        "limit": limit,
        "offset": offset,
        "has_more": len(rows) > limit,
        "markets": [market_summary(row, labels.get(row["market_id"], [])) for row in rows[:limit]],
    })








############################################################
# market_detail
############################################################
#
# GET /django/api/markets/<condition_id>
#
# One market: catalog fields and its event, the outcome
# tokens (uint256 ids as strings), the resolution, the
# MarketStats row, and the top HOLDERS_PER_SIDE holders on
# each side — long = net long outcome 0 (tok1 > 0), short =
# net long outcome 1 — with entry prices and realized or
# marked PnL (positions.py has the formula). 404 when the
# condition id is not in the catalog.
#
# Holders read WalletMarket by wm_market_tok1_idx
# (market_id, tok1) — each side is one short index walk
# from its end — and only once aggregates_ready is on:
# during a full load that table has no indexes yet.
#
# Used by:
#   - vite MarketDetail page (/markets/:conditionId)
#   - analytics/tests/test_api.py (MarketDetailTests)
############################################################

@api_view
def market_detail(request, condition_id):
    condition_id = condition_id_arg(condition_id)
    market = (
        Market.objects.select_related("event")
        .filter(condition_id=condition_id)
        .first()
    )
    if market is None:
        raise ApiError(404, "unknown market")


    # STEP 1: catalog — event, tokens, resolution
    # ===========================================
    event = None
    if market.event is not None:
        event = {
            "id": market.event.polymarket_id,
            "slug": market.event.slug,
            "title": market.event.title,
        }

    tokens = [
        {"outcome_index": token.outcome_index, "outcome": token.outcome.strip(), "token_id": format(token.token_id, "f")}
        for token in MarketToken.objects.filter(market=market).order_by("outcome_index")
    ]
    names = [token["outcome"] for token in tokens]

    resolution = None
    found = MarketResolution.objects.filter(market=market).first()
    if found is not None:
        winner = found.winning_index
        resolution = {
            "payout_numerators": found.payout_numerators,
            "winning_index": winner,
            "winning_outcome": names[winner] if winner is not None and winner < len(names) else None,
            "resolved_at": to_api(found.resolved_at),
            "resolved_block": found.resolved_block,
            "source": found.source,
        }


    # STEP 2: trading stats and the holders (aggregates only)
    # =======================================================
    ready = aggregates_ready()
    stats = None
    found = MarketStats.objects.filter(market=market).first()
    if found is not None:
        stats = {
            "category": found.category or None,
            "volume_usd": rnd(found.volume_usd, 2),
            "n_fills": found.n_fills,
            "n_rows": found.n_rows,
            "first_trade_at": to_api(found.first_at),
            "last_trade_at": to_api(found.last_at),
            "last_price1": rnd(found.last_price1, 4),
        }

    holders = {"ready": ready, "long": [], "short": []}
    if ready:
        rows = fetch(f"""
            SELECT {POSITION_COLUMNS}
            FROM (
                (SELECT * FROM analytics_walletmarket
                 WHERE market_id = %s AND tok1 > %s ORDER BY tok1 DESC, wallet_id LIMIT %s)
                UNION ALL
                (SELECT * FROM analytics_walletmarket
                 WHERE market_id = %s AND tok1 < %s ORDER BY tok1, wallet_id LIMIT %s)
            ) w
            {POSITION_JOINS}
        """, [market.id, DUST_TOKENS, HOLDERS_PER_SIDE, market.id, -DUST_TOKENS, HOLDERS_PER_SIDE])
        rows.sort(key=lambda row: (-abs(row["tok1"]), row["address"]))
        holders["long"] = [position_row(row) for row in rows if row["tok1"] > 0]
        holders["short"] = [position_row(row) for row in rows if row["tok1"] < 0]

    return JsonResponse({
        "ready": ready,
        "condition_id": market.condition_id,
        "question": market.question,
        "description": market.description,
        "slug": market.slug,
        "source": market.source,
        "neg_risk": market.neg_risk,
        "neg_risk_market_id": market.event.neg_risk_market_id if market.event is not None else None,
        "question_id": market.question_id,
        "closed": market.closed,
        "outcomes": names,
        "tokens": tokens,
        "event": event,
        "resolution": resolution,
        "stats": stats,
        "holders": holders,
    })








############################################################
# candle_watermark
############################################################
#
# The materialization watermark of market_candles_1h: every
# bucket before it is served from the materialized
# hypertable, everything from it on is aggregated live from
# trades on each query (real-time mode). ONE value for the
# whole aggregate: the end of the newest materialized
# bucket that has data, over all markets (not the end of
# the last refresh window) — with the refresh policy
# running, about an hour ago. None while nothing is
# materialized (TimescaleDB's sentinel is the minimum
# timestamp, 4714 BC — Python cannot even hold it).
#
# Used by:
#   - market_candles (below)
############################################################

def candle_watermark():
    rows = fetch("""
        SELECT CASE WHEN wm > 0 THEN to_timestamp(wm / 1000000.0) END AS watermark
        FROM (SELECT _timescaledb_functions.cagg_watermark(mat_hypertable_id) AS wm
              FROM _timescaledb_catalog.continuous_agg
              WHERE user_view_schema = 'public' AND user_view_name = 'market_candles_1h') c
    """)
    return rows[0]["watermark"] if rows else None








############################################################
# floor_hour
############################################################
#
# A datetime truncated to its hour — candle buckets are
# whole UTC hours.
#
# Used by:
#   - market_candles (below)
############################################################

def floor_hour(value):
    return value.replace(minute=0, second=0, microsecond=0)








############################################################
# plan_candles
############################################################
#
# Decides which parts of the (hour-aligned) window
# [since, until) market_candles_1h may be asked for without
# an expensive plan. Returns ([(from, to), …], complete).
#
#   - until ≤ watermark: fully materialized — the planner
#     excludes the real-time branch outright
#   - the real-time part [max(since, watermark), until)
#     starts within CANDLES_REALTIME of now: one range, it
#     only reads the newest (uncompressed) chunk
#   - otherwise that gap would be aggregated from raw,
#     possibly compressed trades on every call (measured:
#     one month of one market ≈ 200M rows decompressed), so
#     it is skipped: [since, watermark) from the
#     materialization plus the last CANDLES_REALTIME live,
#     and complete = false
#
# Each range lies wholly below the watermark or wholly in
# the recent real-time part, which is what keeps every
# query cheap. A pure function — unit-tested directly.
#
# Used by:
#   - market_candles (below)
#   - analytics/tests/test_api.py (UnitTests)
############################################################

def plan_candles(since, until, watermark, now):
    if watermark is not None and until <= watermark:
        return [(since, until)], True

    recent = floor_hour(now - CANDLES_REALTIME)
    realtime_from = since if watermark is None else max(since, watermark)
    if realtime_from >= recent:
        return [(since, until)], True

    ranges = []
    if watermark is not None and watermark > since:
        ranges.append((since, watermark))
    if until > recent:
        ranges.append((max(since, recent), until))
    return ranges, False








############################################################
# market_candles
############################################################
#
# GET /django/api/markets/<condition_id>/candles
#
# Hourly token1-equivalent OHLC, VWAP, maker volume and fill
# count from market_candles_1h, always filtered by
# condition_id and a time range. Without since/until the
# window is the market's life (MarketStats first/last
# trade; the last 7 days when it has no stats), capped to
# its last CANDLES_MAX_SPAN; with only since it runs
# CANDLES_MAX_SPAN from there (at most until now); an
# explicit window longer than that is a 400. The window is
# widened to whole hours.
#
# plan_candles guards the real-time branch; `complete` is
# false and `materialized_until` says how far the answer
# goes when part of the window is not materialized yet
# (history appears once refresh_candles has materialized
# it). Buckets below the watermark that were never
# refreshed are simply absent — TimescaleDB cannot tell
# them from hours without trades.
#
# Used by:
#   - no frontend yet — swagger/swagger.yaml documents it
#   - analytics/tests/test_api.py (MarketCandlesTests)
############################################################

@api_view
def market_candles(request, condition_id):
    condition_id = condition_id_arg(condition_id)
    if not Market.objects.filter(condition_id=condition_id).exists():
        raise ApiError(404, "unknown market")
    now = timezone.now()


    # STEP 1: the window — explicit, or the market's life
    # ===================================================
    since, until = time_param(request, "since"), time_param(request, "until")
    if since is not None and until is not None:
        if until - since > CANDLES_MAX_SPAN:
            raise ApiError(400, f"the window may span at most {CANDLES_MAX_SPAN.days} days")
    elif since is not None:
        until = min(since + CANDLES_MAX_SPAN, now)
    else:
        stats = MarketStats.objects.filter(market__condition_id=condition_id).only("first_at", "last_at").first()
        if until is None:
            until = floor_hour(stats.last_at) + HOUR if stats else now
        since = max(stats.first_at if stats else until - timedelta(days=7), until - CANDLES_MAX_SPAN)
    if since >= until:
        raise ApiError(400, "since must be before until")
    since = floor_hour(since)
    until = until if floor_hour(until) == until else floor_hour(until) + HOUR


    # STEP 2: read the parts that are cheap to read
    # =============================================
    watermark = candle_watermark()
    ranges, complete = plan_candles(since, until, watermark, now)
    rows = []
    for range_from, range_to in ranges:
        rows += fetch("""
            SELECT bucket, open1, high1, low1, close1, vwap1, volume_usd, n_fills
            FROM market_candles_1h
            WHERE condition_id = %s AND bucket >= %s AND bucket < %s
            ORDER BY bucket
        """, [condition_id, range_from, range_to])

    body = {
        "condition_id": condition_id,
        "interval": "1h",
        "since": to_api(since),
        "until": to_api(until),
        "materialized_until": to_api(watermark),
        "complete": complete,
        "candles": [
            {
                "time": to_api(row["bucket"]),
                "open": rnd(row["open1"], 4),
                "high": rnd(row["high1"], 4),
                "low": rnd(row["low1"], 4),
                "close": rnd(row["close1"], 4),
                "vwap": rnd(row["vwap1"], 4),
                "volume_usd": rnd(row["volume_usd"], 2),
                "n_fills": row["n_fills"],
            }
            for row in rows
        ],
    }
    if not complete:
        body["note"] = (
            "part of the window is not materialized yet and too old to aggregate on the fly: served are the "
            "buckets before materialized_until (none while it is null) and the last 6 hours — the rest "
            "appears once the refresh policy or refresh_candles has materialized it"
        )
    return JsonResponse(body)








############################################################
# market_trades
############################################################
#
# GET /django/api/markets/<condition_id>/trades
#
# The market's raw fills, newest first, in a window inside
# the last MARKET_TRADES_MAX (default: the last 24 h) —
# longer history is what /candles is for (400 with that
# hint). role = maker | taker | all (default all; a match
# is k maker rows + 1 taker row — count maker rows for
# volume). limit ≤ 1000, keyset pagination via cursor = the
# previous page's next_cursor (trades.py). 404 for a
# condition id not in the catalog.
#
# Index: trades_condition_time_idx (polyscanner 0007) on
# uncompressed chunks; compressed chunks in the current
# market-ordered layout (0010) find the market's batches
# by index too. The limit stays while the history is still
# in 0004's address-segmented layout, where an older window
# decompresses whole weeks — compress_backfilled relayouts
# it once the V2 backfill is done, and the limit can go.
#
# Used by:
#   - no frontend yet — swagger/swagger.yaml documents it
#   - analytics/tests/test_api.py (MarketTradesTests)
############################################################

@api_view
def market_trades(request, condition_id):
    condition_id = condition_id_arg(condition_id)
    if not Market.objects.filter(condition_id=condition_id).exists():
        raise ApiError(404, "unknown market")
    now = timezone.now()
    requested = time_param(request, "since")
    if requested is not None and requested < now - MARKET_TRADES_MAX:
        raise ApiError(400, "market trades cover the last 7 days only — use /candles for older history")
    since, until = time_window(request, now, MARKET_TRADES_DEFAULT, MARKET_TRADES_MAX)
    if since < now - MARKET_TRADES_MAX:
        raise ApiError(400, "market trades cover the last 7 days only — use /candles for older history")
    role = choice_param(request, "role", ["maker", "taker", "all"], "all")
    limit = int_param(request, "limit", 100, 1, 1000)
    cursor = decode_cursor(request.GET.get("cursor"))

    filter_sql, params = "condition_id = %s", [condition_id]
    if role != "all":
        filter_sql += " AND role = %s"
        params.append(role)
    items, next_cursor = trades_page(filter_sql, params, since, until, cursor, limit)

    return JsonResponse({
        "condition_id": condition_id,
        "since": to_api(since),
        "until": to_api(until),
        "role": role,
        "limit": limit,
        "trades": items,
        "next_cursor": next_cursor,
    })








############################################################
# market_smart_money
############################################################
#
# GET /django/api/markets/<condition_id>/smart-money
#
# Where the skilled wallets stand in one market
# (analytics/smart_money.market_panel): holders long /
# short of token1 among the skilled tiers (top1 + top) and
# the bottom tier, their net position and net USD flow
# since open / 24h / 1h, the skilled taker flow, whale and
# new-wallet flow, the overall taker imbalance, and the ten
# biggest skilled holders (by |position| × skill). The tiers
# are percentiles of research/skill's t-score (tier_cuts); a
# crypto up/down market is rated with the up/down ones. The
# price context says how stale the market is — the study
# measured the flow's value there: none while it trades,
# most of it past 24h. `ready` is false (every section null)
# until the aggregates are live and the nightly stats have
# run. 404 for a condition id not in the catalog.
#
# Research, not a signal: research/signals found no rule on
# this flow that beat costs out of sample.
#
# Used by:
#   - vite market page — the smart-money panel
#   - analytics/tests/test_smart_money.py
############################################################

@api_view
def market_smart_money(request, condition_id):
    condition_id = condition_id_arg(condition_id)
    market = Market.objects.filter(condition_id=condition_id).only("id").first()
    if market is None:
        raise ApiError(404, "unknown market")
    stats = MarketStats.objects.filter(market=market).first()
    category = stats.category if stats else None
    now = timezone.now()

    body = {
        "condition_id": condition_id,
        "domain": "ud" if category == "crypto_updown" else "main",
        "tier_cuts": TIER_PERCENTILES,
        "price": {
            "last1": rnd(stats.last_price1, 4) if stats else None,
            "last_at": to_api(stats.last_at) if stats else None,
            "stale_bucket": stale_bucket(stats.last_at, now) if stats else None,
        },
        "note": "research/signals: no rule on this flow beat costs out of sample — analytics, not a trade signal",
    }
    # Every row of a nightly rebuild carries the same stamp
    # (bounded: it queues behind the nightly swap's lock)
    with statement_timeout(DEFAULT_TIMEOUT_MS):
        computed = WalletStats.objects.values_list("updated_at", flat=True).first()
    body["stats_computed_at"] = to_api(computed)
    body["ready"] = bool(aggregates_ready() and computed)
    if not body["ready"]:
        return JsonResponse({**body, "holders": None, "skilled": None, "bottom": None, "whales_24h": None,
                             "new_wallets_24h": None, "taker_imbalance_24h": None, "usd_all_24h": None,
                             "top_holders": []})

    with statement_timeout(15000), connection.cursor() as cur:
        panel = market_panel(cur, market.id, condition_id, category, now=now)
    skilled, bottom = panel["skilled"], panel["bottom"]
    return JsonResponse({
        **body,
        "holders": panel["holders"],
        "skilled": {
            "n_long": skilled["n_long"],
            "n_short": skilled["n_short"],
            "net_position_tokens": rnd(skilled["net_position_tokens"], 2),
            "net_flow_open": rnd(skilled["net_flow_open"], 2),
            "net_flow_24h": rnd(skilled["net_flow_24h"], 2),
            "net_flow_1h": rnd(skilled["net_flow_1h"], 2),
            "taker_net_24h": rnd(skilled["taker_net_24h"], 2),
            "imbalance_24h": rnd(skilled["imbalance_24h"], 4),
            "share_of_volume": rnd(skilled["share_of_volume"], 4),
        },
        "bottom": {
            "n_long": bottom["n_long"],
            "n_short": bottom["n_short"],
            "net_position_tokens": rnd(bottom["net_position_tokens"], 2),
            "net_flow_open": rnd(bottom["net_flow_open"], 2),
            "net_flow_24h": rnd(bottom["net_flow_24h"], 2),
        },
        "whales_24h": rnd(panel["whales_24h"], 2),
        "new_wallets_24h": rnd(panel["new_wallets_24h"], 2),
        "taker_imbalance_24h": rnd(panel["taker_imbalance_24h"], 4),
        "usd_all_24h": rnd(panel["usd_all_24h"], 2),
        "top_holders": [
            {"address": h["address"], "skill": rnd(h["skill"], 6), "tier": h["tier"], "n_resolved": h["n_resolved"],
             "position_tokens": rnd(h["position_tokens"], 2), "net_flow_open": rnd(h["net_flow_open"], 2),
             "last_trade": to_api(h["last_trade"])}
            for h in panel["top_holders"]
        ],
    })
