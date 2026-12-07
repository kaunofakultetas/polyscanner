############################################################
#  [*] Signals endpoint — the smart-money scanner
#
#  research/signals' production spec, scanner half: every
#  live, unresolved market with where its skilled wallets
#  stand (MarketSignal, rebuilt hourly by refresh_signals):
#  how many skilled holders are long / short token1, their
#  net position and flow since open, the last 24h of skilled
#  and bottom-tier flow. The study's verdict rides along in
#  `note`: the flow is a little informative beyond the price
#  (mostly where the price is stale), no rule on it beat
#  costs, and its information half-life is ~5 minutes.
#
#    GET /django/api/signals — the scanner
############################################################


from django.http import JsonResponse
from django.utils import timezone

from analytics.models import MarketSignal
from analytics.smart_money import stale_bucket

from .common import api_view, category_param, choice_param, fetch, int_param, rnd, to_api

# Scanner orderings, biggest first
SORTS = {
    "net_open": "abs(s.net_usd_open)",
    "net_24h": "abs(s.net_usd_24h)",
    "holders": "s.n_long + s.n_short",
    "lean": "abs(s.n_long - s.n_short)",
}

# stale = the market's last fill is older than this (the
# study's flow increment lives past 1h, most of it past 24h)
STALE = {"1h": "1 hour", "24h": "24 hours"}

NOTE = ("research/signals: skilled-wallet flow adds a little information beyond the price, almost all "
        "where the price is stale; no rule built on it beat costs out of sample, and its information "
        "half-life is ~5 minutes — read it, do not trade it")








############################################################
# signals
############################################################
#
# GET /django/api/signals
#
# The scanner page: sort = net_open (|skilled net USD flow
# since open|, default) | net_24h | holders (skilled
# holders long + short) | lean (|long − short| holders);
# filters category, min_holders (default 3 skilled holders
# long or short), stale = any | 1h | 24h (last fill older
# than that); limit ≤ 200. `ready` is false (the list
# empty) until the first hourly refresh — which itself
# waits for the nightly wallet stats.
#
# Used by:
#   - vite signals page — the scanner table
#   - analytics/tests/test_smart_money.py (ScannerTests)
############################################################

@api_view
def signals(request):
    sort = choice_param(request, "sort", list(SORTS), "net_open")
    category = category_param(request)
    min_holders = int_param(request, "min_holders", 3, 0, 1000000)
    stale = choice_param(request, "stale", ["any", *STALE], "any")
    limit = int_param(request, "limit", 50, 1, 200)

    where, params = ["s.n_long + s.n_short >= %s"], [min_holders]
    if category:
        where.append("ms.category = %s")
        params.append(category)
    if stale != "any":
        where.append(f"s.last_at < now() - interval '{STALE[stale]}'")

    rows = fetch(f"""
        SELECT s.*, m.condition_id, m.question, m.slug, ms.category
        FROM analytics_marketsignal s
        JOIN polyscanner_market m ON m.id = s.market_id
        LEFT JOIN analytics_marketstats ms ON ms.market_id = s.market_id
        WHERE {' AND '.join(where)}
        ORDER BY {SORTS[sort]} DESC, s.market_id
        LIMIT %s
    """, params + [limit])

    now = timezone.now()
    computed = MarketSignal.objects.values_list("computed_at", flat=True).first()
    return JsonResponse({
        "ready": computed is not None,
        "computed_at": to_api(computed),
        "sort": sort,
        "category": category,
        "min_holders": min_holders,
        "stale": stale,
        "limit": limit,
        "note": NOTE,
        "markets": [
            {
                "condition_id": row["condition_id"],
                "question": row["question"],
                "slug": row["slug"],
                "category": row["category"] or None,
                "last_price1": rnd(row["last_price1"], 4),
                "last_at": to_api(row["last_at"]),
                "stale_bucket": stale_bucket(row["last_at"], now),
                "skilled": {
                    "n_long": row["n_long"],
                    "n_short": row["n_short"],
                    "net_position_tokens": rnd(row["net_tokens"], 2),
                    "net_flow_open": rnd(row["net_usd_open"], 2),
                    "net_flow_24h": rnd(row["net_usd_24h"], 2),
                    "taker_net_24h": rnd(row["taker_usd_24h"], 2),
                },
                "bottom_net_24h": rnd(row["bottom_usd_24h"], 2),
                "usd_all_24h": rnd(row["usd_all_24h"], 2),
            }
            for row in rows
        ],
    })
