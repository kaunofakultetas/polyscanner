############################################################
#  [*] Calibration — the recalibrated probability per market
#
#  Production form of research/calibration's spec (P0, P1,
#  P3): the market's price at a point in time, corrected by
#  the logistic recalibration fitted for its group.
#
#    p_pit   — (last taker-bought fill + last taker-sold fill)
#              / 2, both within the window (NULL unless both
#              sides traded) — the only price construction the
#              study found unbiased; last trades look
#              over-confident, window averages timid
#    p_adj   — σ(a_g + b_g · logit(p_pit)), the fit of the
#              market's group (category, or the up/down window)
#    edge1   — p_adj − p_pit (positive: token1 cheap)
#    fee     — the taker fee per token of buying the cheap
#              side at its ask: the rate measured on chain
#              for the market's category and that price
#              (analytics/fees.py) × the ask
#    actionable — |edge1| > half-spread + fee + 1% margin
#
#  The study's verdict stands: these gaps are real but mostly
#  below trading costs — an INFORMATION feature, never an
#  automatic trade. No rule survived its out-of-sample test.
############################################################


import math
import re

from .fees import load_rates, taker_fee
from .models import CalibrationFit, MarketStats

# The up/down resolver oracle (no question text on chain)
CRYPTO_ORACLE = "0x58e1745bedda7312c4cddb72618923da1b90efde"

# Safety margin the actionable flag demands beyond the
# half-spread and the measured taker fee
MARGIN = 0.01

# Probabilities are clamped here before the logit
_EPS = 0.001

# Up/down question shapes: a clock range (5m/15m/…) or a
# single hour (hourly candles)
_RANGE = re.compile(r"(\d{1,2}):(\d{2})\s?(am|pm)\s?-\s?(\d{1,2}):(\d{2})\s?(am|pm)")
_HOUR = re.compile(r"\b\d{1,2}\s?(am|pm) et\b")
_WINDOWS = {5: "5m", 15: "15m", 60: "1h", 240: "4h"}








############################################################
# _range_minutes
############################################################
#
# Length in minutes of a matched "h:mm(am|pm)-h:mm(am|pm)"
# range, across noon/midnight.
############################################################

def _range_minutes(match):
    def clock(h, m, ampm):
        return (int(h) % 12 + (12 if ampm == "pm" else 0)) * 60 + int(m)
    start = clock(*match.group(1, 2, 3))
    end = clock(*match.group(4, 5, 6))
    return (end - start) % (24 * 60)








############################################################
# updown_horizon
############################################################
#
# The window of a crypto up/down market from its slug or
# question (research/calibration P2's rules — markets_v's
# `-updown-<h>-` pattern alone misses ~42k markets): 5m / 15m
# / 1h / 4h / 1d, or None when it cannot be told. A clock
# range in the question ("4:20AM-4:25AM ET") is measured, so
# a 5m window is never mistaken for an hourly candle ("7 PM
# ET"), whose question also ends in "… m et".
#
# Used by:
#   - group_of (below)
############################################################

def updown_horizon(slug, question):
    slug, question = (slug or "").lower(), (question or "").lower()
    for h in ("5m", "15m", "1h", "4h"):
        if f"-updown-{h}-" in slug or f"up-or-down-{h}-" in slug:
            return h

    # "… 4:20AM-4:25AM ET": the window is the range's length
    span = _RANGE.search(question)
    if span and "up or down" in question:
        minutes = _range_minutes(span)
        return _WINDOWS.get(minutes)
    if "up or down" in question and " on " in question:
        return "1d"
    # "… June 7, 7 PM ET": an hourly candle
    if "up or down" in question and _HOUR.search(question):
        return "1h"
    return None








############################################################
# group_of
############################################################
#
# (group, anchor) of the fit that applies to a market:
# "updown_<h>" at W10 for up/down windows, else the category
# at E24h, falling back to the pooled non-up/down fit.
#
# Used by:
#   - live_gaps (below)
############################################################

def group_of(category, slug, question, fits):
    if category == "crypto_updown":
        h = updown_horizon(slug, question)
        key = (f"updown_{h}", "W10") if h else None
        return key if key in fits else None
    key = (category, "E24h")
    return key if key in fits else ("all_ex_updown", "E24h")








############################################################
# recalibrate
############################################################
#
# p_adj for a price under fit (a, b).
#
# Used by:
#   - live_gaps (below), tests
############################################################

def recalibrate(p, a, b):
    p = min(max(p, _EPS), 1 - _EPS)
    x = a + b * math.log(p / (1 - p))
    return 1 / (1 + math.exp(-x))








############################################################
# seed_fits
############################################################
#
# (Re)writes CalibrationFit from the calibration study's
# calib_scores table: point-in-time prices, E24h for the
# categories and the pooled scope, W10 for the up/down
# windows. Returns how many fits were written.
#
# Used by:
#   - load_research command — after loading calibration
############################################################

def seed_fits(result):
    col = {name: i for i, name in enumerate(result.columns)}
    written = 0
    for row in result.rows:
        scope, anchor, src = row[col["scope"]], row[col["anchor"]], row[col["src"]]
        wanted = "W10" if str(scope).startswith("updown_") else "E24h"
        if src != "pit" or anchor != wanted or row[col["slope"]] is None:
            continue
        CalibrationFit.objects.update_or_create(grp=scope, anchor=anchor, defaults={
            "a": row[col["intercept"]], "a_lo": row[col["intercept_lo"]], "a_hi": row[col["intercept_hi"]],
            "b": row[col["slope"]], "b_lo": row[col["slope_lo"]], "b_hi": row[col["slope_hi"]],
            "n": row[col["n"]] or 0, "source": "research",
        })
        written += 1
    return written








############################################################
# live_gaps
############################################################
#
# The recalibration gap of every market with two-sided maker
# fills in the last `window_minutes`: one pass over the
# recent (uncompressed, index-backed) fills computes each
# market's last taker-bought and taker-sold price, then each
# gets its group's fit. Returns dicts sorted by |edge1|,
# biggest first.
#
# Used by:
#   - analytics/api/edges_views.edges_calibration_live
############################################################

LIVE_SQL = """
    WITH f AS (
        SELECT condition_id, time, token_amount AS tok,
               CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END AS p1,
               NOT ((direction = 'BUY') = (nonusdc_side = 'token1')) AS tb1
        FROM trades
        WHERE role = 'maker' AND condition_id IS NOT NULL
          AND time > now() - make_interval(mins => %s)
    ), last_t AS (
        SELECT condition_id, tb1, max(time) AS t FROM f GROUP BY 1, 2
    ), side AS (
        SELECT f.condition_id, f.tb1, sum(f.p1 * f.tok) / nullif(sum(f.tok), 0) AS p, max(f.time) AS t
        FROM f JOIN last_t ON last_t.condition_id = f.condition_id AND last_t.tb1 = f.tb1 AND f.time = last_t.t
        GROUP BY 1, 2
    )
    SELECT a.condition_id, (a.p + b.p) / 2, (a.p - b.p) / 2, greatest(a.t, b.t)
    FROM side a JOIN side b ON a.condition_id = b.condition_id AND a.tb1 AND NOT b.tb1
    WHERE a.p IS NOT NULL AND b.p IS NOT NULL
"""


def live_gaps(cur, window_minutes=60, category=None, limit=100):
    cur.execute(LIVE_SQL, [window_minutes])
    prices = {cid: (p, hs, t) for cid, p, hs, t in cur.fetchall()}
    if not prices:
        return []

    fits = {(f.grp, f.anchor): f for f in CalibrationFit.objects.all()}
    rates = load_rates()
    stats = MarketStats.objects.filter(market__condition_id__in=list(prices)).values_list("market__condition_id",
                                                                                          "category")
    categories = dict(stats)
    cur.execute("""
        SELECT condition_id, slug, question FROM polyscanner_market WHERE condition_id = ANY(%s)
    """, [list(prices)])
    texts = {cid: (slug, question) for cid, slug, question in cur.fetchall()}

    out = []
    for cid, (p_pit, half_spread, last_fill) in prices.items():
        cat = categories.get(cid)
        if category and cat != category:
            continue
        slug, question = texts.get(cid, (None, None))
        key = group_of(cat, slug, question, fits)
        if key is None or p_pit is None:
            continue
        fit = fits[key]
        p_adj = recalibrate(p_pit, fit.a, fit.b)
        edge1 = p_adj - p_pit
        half_spread = max(half_spread or 0.0, 0.0)
        # A taker BUY of the cheap side (token1 when edge1 > 0,
        # else token2) at its ask; the fee rate is per $, so per
        # token it is the rate × that price
        ask = min((p_pit if edge1 > 0 else 1 - p_pit) + half_spread, 1.0)
        fee = taker_fee(cat, "BUY", ask, rates) * ask
        out.append({
            "condition_id": cid, "question": question, "category": cat,
            "group": key[0], "anchor": key[1],
            "p_pit": p_pit, "p_adj": p_adj, "edge1": edge1,
            "half_spread": half_spread, "fee": fee,
            "actionable": abs(edge1) > half_spread + fee + MARGIN,
            "last_fill_at": last_fill,
            "fit": {"a": fit.a, "b": fit.b, "n": fit.n, "source": fit.source},
        })
    out.sort(key=lambda g: -abs(g["edge1"]))
    return out[:limit]
