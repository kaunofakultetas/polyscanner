############################################################
#  [*] Fees — the taker fee schedule, measured on chain
#
#  OrderFilled events carry the fee of every fill
#  (ingest/fills.py) — on the V2 exchanges in USDC in both
#  directions, charged on top of a BUY and out of a SELL's
#  proceeds (checked on transaction receipts); the V1 ones
#  charged it in the asset the signer receives (tokens on a
#  BUY, worth fee·price). Takers pay a rate that depends on
#  the market type and the price (2026-09: ~1.2% of notional
#  on most markets, ~2% on crypto up/down, far less near
#  certainty); makers almost never pay. So the schedule is
#  read off the chain instead of assumed:
#
#    refresh_fee_rates() — FeeRate from the trailing week of
#                          taker fills: Σ fee $ / Σ notional
#                          per category × direction × price
#                          decile, plus the pooled 'all' rows
#    load_rates()        — the table as a dict (cells with at
#                          least MIN_ROWS fills)
#    taker_fee()         — the rate of one prospective trade:
#                          its category's cell, else the
#                          pooled one, else FALLBACK
############################################################


from datetime import datetime, timedelta, timezone

from django.db import transaction

from .models import FeeRate

# Rate assumed where the table has no well-filled cell (the
# research studies' conservative flat taker fee)
FALLBACK = 0.01

# Fills a cell needs before its rate is trusted
MIN_ROWS = 500

# Taker rows only; the time window is a literal so only its
# chunks are read (and locked). Unattributed fills (no
# market yet) and markets not categorized yet count under
# 'other'.
REFRESH_SQL = """
    WITH f AS (
        SELECT coalesce(s.category, 'other') AS grp, t.direction,
               least(floor(t.price * 10), 9)::smallint AS price_bin, t.usd_amount AS usd,
               CASE WHEN t.exchange IN (1, 2) AND t.direction = 'BUY' THEN t.fee * t.price ELSE t.fee END AS fee_usd
        FROM trades t
        LEFT JOIN polyscanner_market mk ON mk.condition_id = t.condition_id
        LEFT JOIN analytics_marketstats s ON s.market_id = mk.id
        WHERE t.role = 'taker' AND t.source = 1 AND t.fee IS NOT NULL AND t.usd_amount > 0
          AND t.time >= %s AND t.time < %s
    )
    SELECT grp, direction, price_bin, sum(fee_usd) / sum(usd), count(*) FROM f GROUP BY 1, 2, 3
    UNION ALL
    SELECT 'all', direction, price_bin, sum(fee_usd) / sum(usd), count(*) FROM f GROUP BY 2, 3
"""








############################################################
# refresh_fee_rates
############################################################
#
# Rebuilds FeeRate from the `days` before now, in one
# transaction (readers see the old table or the new one).
# Returns the number of cells written.
#
# Used by:
#   - the refresh_fees command — cron job "refresh_fees"
############################################################

def refresh_fee_rates(cur, days=7):
    until = datetime.now(timezone.utc)
    cur.execute(REFRESH_SQL, [until - timedelta(days=days), until])
    rows = cur.fetchall()
    with transaction.atomic():
        FeeRate.objects.all().delete()
        FeeRate.objects.bulk_create([
            FeeRate(grp=grp, direction=direction, price_bin=price_bin, rate=rate, n=n)
            for grp, direction, price_bin, rate, n in rows if rate is not None
        ])
    return len(rows)








############################################################
# load_rates / taker_fee
############################################################
#
# taker_fee(grp, direction, price) → fee per $ of notional
# for a taker trade in a market of category grp at `price`
# (the traded token's price). Pass load_rates() when rating
# many trades — one query instead of one per call.
#
# Used by:
#   - analytics/calibration.py — live_gaps
############################################################

def load_rates():
    return {(r.grp, r.direction, r.price_bin): r.rate for r in FeeRate.objects.filter(n__gte=MIN_ROWS)}


def taker_fee(grp, direction, price, rates=None):
    rates = load_rates() if rates is None else rates
    price_bin = min(max(int(price * 10), 0), 9)
    for key in ((grp or "other", direction, price_bin), ("all", direction, price_bin)):
        if key in rates:
            return rates[key]
    return FALLBACK
