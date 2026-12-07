############################################################
#  [*] Wallet endpoints — profiles, fills, the leaderboard
#
#  Traders as the analytics layer sees them: WalletStats
#  (one row per wallet, rebuilt nightly — results over
#  resolved markets, behavior features, archetype, scores),
#  the wallet's WalletMarket ledger rows as positions with
#  realized / marked PnL (positions.py), its raw fills from
#  the trades hypertable, and WalletStats ranked.
#
#    GET /django/api/wallets/<address>          — profile + positions
#    GET /django/api/wallets/<address>/trades   — the wallet's fills
#    GET /django/api/leaderboard                — ranked wallets
############################################################


import re
from datetime import timedelta

from django.db.models import F
from django.http import JsonResponse
from django.utils import timezone

from analytics.models import WalletMarket, WalletStats
from polyscanner.models import Wallet

from .common import (
    DEFAULT_TIMEOUT_MS,
    ApiError,
    address_arg,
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
    time_window,
    to_api,
)
from .positions import POSITION_COLUMNS, POSITION_JOINS, position_row
from .trades import decode_cursor, trades_page, wallet_trades_page


# Wallet trades: any window of at most 90 days, read market
# by market (trades.wallet_trades_page) — up to this many
# markets in the window; a wallet active in more (market
# makers, bots) is scanned by its wallet id instead,
# bounded by the statement timeout
WALLET_TRADES_DEFAULT = timedelta(days=30)
WALLET_TRADES_MAX = timedelta(days=90)
WALLET_TRADES_MARKETS = 2000

# Leaderboard metric → WalletStats column (all ranked
# descending, NULLs never ranked)
METRICS = {
    "pnl": "pnl_resolved",
    "roi": "roi",
    "volume": "usd_vol",
    "skill_score": "skill_score",
    "skill_score_ud": "skill_score_ud",
    "informed_score": "informed_score",
    "informed_score_ud": "informed_score_ud",
}

# The t-score metrics: ranked only over wallets with at
# least SCORE_LIST_MIN_VOLUME of turnover
T_SCORES = ("skill_score", "skill_score_ud", "informed_score", "informed_score_ud")

# Skill tiers a leaderboard can be narrowed to (analytics/
# scores.py; top1 ⊂ top)
TIERS = ("top1", "top", "bot")

# Turnover a wallet needs to appear in a t-score ranking:
# research/skill §7 — the top of a raw t-score list is small
# wallets with near-zero variance (sibling bots among them)
SCORE_LIST_MIN_VOLUME = 10_000

ARCHETYPE_RE = re.compile(r"[a-z0-9_]{1,32}")








############################################################
# stats_row
############################################################
#
# One WalletStats row → the API's stats object. Results
# (pnl_resolved, roi, win_rate) cover RESOLVED markets
# only; activity covers everything. archetype and the
# *_score fields stay null until analytics.scores fills
# them in the nightly rebuild. `details` (free-form JSON
# from the scores) only rides along on the profile.
#
# Used by:
#   - wallet_detail, leaderboard (below)
############################################################

def stats_row(stats, details=False):
    row = {
        "n_markets": stats.n_markets,
        "n_resolved": stats.n_resolved,
        "n_trades": stats.n_trades,
        "usd_vol": rnd(stats.usd_vol, 2),
        "maker_share": rnd(stats.maker_share, 4),
        "pnl_resolved": rnd(stats.pnl_resolved, 2),
        "usd_buy_resolved": rnd(stats.usd_buy_resolved, 2),
        "roi": rnd(stats.roi, 4),
        "win_rate": rnd(stats.win_rate, 4),
        "top_category": stats.top_category or None,
        "updown_share": rnd(stats.updown_share, 4),
        "first_at": to_api(stats.first_at),
        "last_at": to_api(stats.last_at),
        "archetype": stats.archetype or None,
        "skill_score": rnd(stats.skill_score, 6),
        "skill_tier": stats.skill_tier or None,
        "skill_score_ud": rnd(stats.skill_score_ud, 6),
        "skill_tier_ud": stats.skill_tier_ud or None,
        "informed_score": rnd(stats.informed_score, 4),
        "informed_score_ud": rnd(stats.informed_score_ud, 4),
        "computed_at": to_api(stats.updated_at),
    }
    if details:
        row["details"] = stats.details
    return row








############################################################
# wallet_detail
############################################################
#
# GET /django/api/wallets/<address>
#
# The wallet's WalletStats row (null + a note until the
# nightly rebuild has computed it) and one page of its
# positions — every WalletMarket row of the wallet, closed
# ones included, with the market's question and category
# and the realized / marked PnL. sort = pnl (by |pnl|,
# biggest first; the default) or recent (last trade);
# limit ≤ 500, offset ≤ 100000.
#
# Positions only once aggregates_ready is on; until then
# `ready` is false and the list stays empty. The address is
# looked up once in the wallet registry: 404 when the
# aggregates are live and the registry has no such wallet,
# or it has neither stats nor ledger rows.
#
# Cost: both sorts read ALL the wallet's ledger rows (the
# primary key's wallet_id prefix). recent cuts the page
# before the catalog joins; pnl has to join every row to
# know its PnL — a bot with 100k markets pays for that,
# bounded by the statement timeout.
#
# Used by:
#   - no frontend yet — swagger/swagger.yaml documents it
#   - analytics/tests/test_api.py (WalletDetailTests)
############################################################

@api_view
def wallet_detail(request, address):
    address = address_arg(address)
    sort = choice_param(request, "sort", ["pnl", "recent"], "pnl")
    limit = int_param(request, "limit", 50, 1, 500)
    offset = int_param(request, "offset", 0, 0, 100000)

    ready = aggregates_ready()
    wallet = Wallet.objects.filter(address=address).only("id").first()
    # Bounded like every other read: while the nightly swap
    # waits for its lock, even this key lookup queues
    with statement_timeout(DEFAULT_TIMEOUT_MS):
        stats = WalletStats.objects.filter(wallet=wallet).first() if wallet else None

    rows = []
    if ready:
        if wallet is None:
            raise ApiError(404, "unknown wallet")
        if sort == "recent":
            rows = fetch(f"""
                WITH page AS MATERIALIZED (
                    SELECT * FROM analytics_walletmarket
                    WHERE wallet_id = %s
                    ORDER BY last_at DESC, market_id
                    LIMIT %s OFFSET %s
                )
                SELECT {POSITION_COLUMNS}
                FROM page w
                {POSITION_JOINS}
                ORDER BY w.last_at DESC, w.market_id
            """, [wallet.id, limit + 1, offset])
        else:
            try:
                rows = fetch(f"""
                    SELECT * FROM (
                        SELECT {POSITION_COLUMNS}
                        FROM analytics_walletmarket w
                        {POSITION_JOINS}
                        WHERE w.wallet_id = %s
                    ) p
                    ORDER BY abs(p.pnl) DESC NULLS LAST, p.market_id
                    LIMIT %s OFFSET %s
                """, [wallet.id, limit + 1, offset])
            except ApiError as error:
                if error.status == 503:
                    raise ApiError(503, "too many positions to rank by PnL in time — use sort=recent") from error
                raise

        if not rows and stats is None and not WalletMarket.objects.filter(wallet=wallet).exists():
            raise ApiError(404, "unknown wallet")

    positions = []
    labels = outcome_labels([row["market_id"] for row in rows[:limit]])
    for row in rows[:limit]:
        position = position_row(row)
        position.update({
            "question": row["question"],
            "slug": row["slug"],
            "category": row["category"] or None,
            "outcomes": labels.get(row["market_id"], []),
        })
        positions.append(position)

    body = {
        "address": address,
        "ready": ready,
        "stats": stats_row(stats, details=True) if stats is not None else None,
        "positions": {
            "sort": sort,
            "limit": limit,
            "offset": offset,
            "has_more": len(rows) > limit,
            "items": positions,
        },
    }
    if stats is None:
        body["stats_note"] = "not computed yet — wallet stats are rebuilt nightly once the aggregates are ready"
    return JsonResponse(body)








############################################################
# wallet_trades
############################################################
#
# GET /django/api/wallets/<address>/trades
#
# The wallet's own fills (address = the order signer),
# newest first, in a window of at most WALLET_TRADES_MAX
# (default: the last 30 days) — any 90 days of history.
# Optional condition_id narrows it to one market. limit ≤
# 1000, keyset pagination via cursor = the previous page's
# next_cursor (trades.py). An address without fills just
# gets an empty page — telling "unknown" apart would cost a
# scan.
#
# Access path: trades is market-ordered (compressed batches
# indexed by condition_id), so once aggregates_ready is on
# the page is read market by market — the wallet's
# WalletMarket rows whose [first_at, last_at] overlaps the
# window (primary key prefix), one index probe each. Before
# the handover, for one market, or for a wallet in more
# than WALLET_TRADES_MARKETS markets, it is one scan on
# the wallet's id (the per-batch bloom filters), which
# TRADES_TIMEOUT_MS bounds.
#
# Used by:
#   - no frontend yet — swagger/swagger.yaml documents it
#   - analytics/tests/test_api.py (WalletTradesTests)
############################################################

@api_view
def wallet_trades(request, address):
    address = address_arg(address)
    since, until = time_window(request, timezone.now(), WALLET_TRADES_DEFAULT, WALLET_TRADES_MAX)
    condition_id = request.GET.get("condition_id", "").strip()
    condition_id = condition_id_arg(condition_id) if condition_id else None
    limit = int_param(request, "limit", 100, 1, 1000)
    cursor = decode_cursor(request.GET.get("cursor"))

    # Fills carry the wallet's registry id; an address the
    # registry lacks has no fills
    wallet = Wallet.objects.filter(address=address).only("id").first()

    markets = None
    if wallet and condition_id is None and aggregates_ready():
        # Served rows are < until and, past page 1, ≤ the cursor
        upper = min(until, cursor[0] + timedelta(microseconds=1)) if cursor else until
        markets = list(WalletMarket.objects.filter(wallet=wallet, last_at__gte=since, first_at__lt=upper)
                       .values_list("market__condition_id", flat=True)[:WALLET_TRADES_MARKETS + 1])
        if len(markets) > WALLET_TRADES_MARKETS:
            markets = None

    if wallet is None:
        items, next_cursor = [], None
    elif markets is not None:
        items, next_cursor = wallet_trades_page(wallet.id, markets, since, until, cursor, limit)
    else:
        filter_sql, params = "wallet_id = %s", [wallet.id]
        if condition_id:
            filter_sql += " AND condition_id = %s"
            params.append(condition_id)
        items, next_cursor = trades_page(filter_sql, params, since, until, cursor, limit)

    return JsonResponse({
        "address": address,
        "condition_id": condition_id,
        "since": to_api(since),
        "until": to_api(until),
        "limit": limit,
        "trades": items,
        "next_cursor": next_cursor,
    })








############################################################
# leaderboard
############################################################
#
# GET /django/api/leaderboard
#
# WalletStats ranked by metric = pnl (pnl_resolved, the
# default) | roi | volume (usd_vol) | skill_score |
# skill_score_ud (crypto up/down skill) | informed_score |
# informed_score_ud (markout informedness), best first;
# wallets whose metric is null are not ranked. Filters:
# min_markets (default 20) = minimum number of RESOLVED
# markets traded (n_resolved — the sample every result
# metric is computed on, so a lucky single market cannot
# top the board), category (the wallet's top_category),
# archetype, tier = top1 | top | bot (the skill tier of the
# metric's domain — up/down for the *_ud metrics); limit ≤
# 500. The t-score rankings also leave out wallets under
# SCORE_LIST_MIN_VOLUME of turnover (research/skill: their
# near-zero variance tops a raw t-score list). `ready` is
# false (and the list empty) until the first nightly
# rebuild. Every metric column is indexed.
#
# Used by:
#   - no frontend yet — swagger/swagger.yaml documents it
#   - analytics/tests/test_api.py (LeaderboardTests)
############################################################

@api_view
def leaderboard(request):
    metric = choice_param(request, "metric", list(METRICS), "pnl")
    min_markets = int_param(request, "min_markets", 20, 0, 1000000)
    category = category_param(request)
    archetype = request.GET.get("archetype", "").strip().lower() or None
    if archetype is not None and not ARCHETYPE_RE.fullmatch(archetype):
        raise ApiError(400, "archetype must be 1-32 characters of a-z, 0-9 and _")
    tier = choice_param(request, "tier", list(TIERS), None)
    limit = int_param(request, "limit", 50, 1, 500)

    column = METRICS[metric]
    wallets = WalletStats.objects.filter(n_resolved__gte=min_markets, **{f"{column}__isnull": False})
    if category:
        wallets = wallets.filter(top_category=category)
    if archetype:
        wallets = wallets.filter(archetype=archetype)
    if tier:
        # The skill tier of the metric's domain: the up/down
        # metrics rank up/down tiers
        field = "skill_tier_ud" if metric.endswith("_ud") else "skill_tier"
        wallets = wallets.filter(**{field: tier})
    if metric in T_SCORES:
        wallets = wallets.filter(usd_vol__gte=SCORE_LIST_MIN_VOLUME)

    with statement_timeout(8000):
        ready = WalletStats.objects.exists()
        ranked = list(wallets.defer("details").select_related("wallet")
                      .order_by(F(column).desc(), "wallet_id")[:limit])

    return JsonResponse({
        "ready": ready,
        "metric": metric,
        "min_markets": min_markets,
        "category": category,
        "archetype": archetype,
        "tier": tier,
        "limit": limit,
        "computed_at": to_api(ranked[0].updated_at) if ranked else None,
        "wallets": [
            {"rank": rank, "address": stats.wallet.address, **stats_row(stats)}
            for rank, stats in enumerate(ranked, start=1)
        ],
    })
