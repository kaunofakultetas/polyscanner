############################################################
#  [*] Account learning — label unknown creators (D4)
#
#  learn_updown_accounts, hourly. Accounts rotate (every one
#  did in August 2026, and an 8th asset appeared), so each
#  creator without a label is matched against Binance:
#
#    horizon — its creation cadence (3 agreeing gaps)
#    asset   — its resolved windows (winning_index) against
#              each candidate's Binance move over the window,
#              move-weighted (identify.asset_from_outcomes);
#              declared at a margin ≥ ln 1000 over the
#              runner-up (held out: 100% of runs; median 22
#              windows ≈ 2 h for 5m, ~5 h 15m, ~4 days 4h)
#
#  The 1h / 1d series that appeared on 2026-10-19 were put
#  through the same test offline (2026-10-27, the 8 resolver
#  assets, our feed at the 1h offset): each hourly account
#  wins by 41.8–98.4 nats on its last 120 windows with no
#  miss on 95–117 big moves — labelled by the first run that
#  knows the horizon. The daily ones cannot be told apart
#  yet (8 resolved windows each; the closest assets' daily
#  signs agree on up to 96% of days). Replayed over 56 days
#  of noon-to-noon moves against the other resolver assets
#  alone, a daily account declared after a median of 10–16
#  windows for BTC / BNB / DOGE / XRP / ZEC where it declared
#  at all, after about 50 for ETH and SOL, and HYPE not
#  within its 28 days of feed — weeks, and the REST
#  candidates only add rivals.
#
#  Proxy per candidate and window, at the resolving feed's
#  timing where we can:
#
#    offset — the resolver's own assets, from our 1 s feed
#             (reference_kline_1s): the mean of 3 closes
#             before fairvalue.open_at vs before settle_at,
#             exactly what the P2 monitor and the fair value
#             use (the resolving feed samples ~30 s before
#             the nominal boundaries for 5m / 15m / 1h)
#    plain  — other candidates, and the resolver's assets
#             where the feed has no data: Binance REST
#             klines, open of the window's first vs close of
#             its last (KLINE_INTERVAL: the window's own
#             interval where Binance's epoch-aligned klines
#             match the grid, 1h bars for the daily windows,
#             which run noon to noon New York time). HYPE
#             (USD-M only; the futures REST host is not
#             allowlisted) has only the feed
#
#  Each value carries its timing, and the likelihood uses
#  the error table fitted for it (identify.MOVE_EPS), so the
#  two kinds compare fairly. The research's TradFi
#  perpetuals are out of reach (futures REST).
#
#  Extra guard (not in the research): the winner's misses on
#  the windows that moved ≥ 5 bp must be plausible for the
#  TRUE asset — a binomial tail test against its measured
#  miss rate at each window's timing (GUARD_MISS: 0.6%
#  offset, 4.2% plain; September) at GUARD_ALPHA. A wrong,
#  correlated winner (the true asset outside the candidates)
#  misses 10-30% and fails; the true one passes with one or
#  two unlucky misses, which a fixed 95% agreement bar did
#  not allow on 10-19 windows.
#
#  A label goes into UpdownAccount (source "learned", margin
#  and windows as evidence) and back-fills the creator's
#  rows: asset, horizon, method outcome_match, starts.
############################################################


import logging

import requests
from django.db import connection, transaction

from . import fairvalue, identify, reference, windows

logger = logging.getLogger(__name__)

# Large Binance USDT spot pairs a new series could be about
# (research/updown_identify/09_binance.py), on top of the
# resolver's own assets
CANDIDATES = [
    "ADA", "LINK", "AVAX", "LTC", "TRX", "DOT", "BCH", "SUI", "TON", "SHIB", "PEPE", "XLM", "HBAR",
    "NEAR", "APT", "ARB", "OP", "UNI", "AAVE", "ETC", "FIL", "ATOM", "ICP", "WIF", "BONK", "ENA",
    "TAO", "SEI", "TIA", "INJ", "WLD", "ONDO", "FET", "RENDER", "PAXG", "TRUMP", "PENGU",
    "VIRTUAL", "POL", "ALGO", "JUP", "CRV", "LDO", "PUMP", "XAUT", "MNT", "KAS", "FLOKI", "WLFI",
]

# The most recent resolved windows used per account — few
# enough that one REST read (≤ 1000 klines) covers them: 40
# daily windows are 960–961 hourly bars
MAX_WINDOWS = {"5m": 240, "15m": 160, "1h": 120, "4h": 60, "1d": 40}

# The Binance REST kline interval of each horizon's plain
# proxy (a horizon name: identify.HORIZON_S gives its step)
KLINE_INTERVAL = {"5m": "5m", "15m": "15m", "1h": "1h", "4h": "4h", "1d": "1h"}

# The extra guard: big moves, the true asset's miss rate on
# them per timing (1 − agreement on ≥ 5 bp, the worst
# horizon, September refit), the test level and minimum
GUARD_MOVE_BP = 5.0
GUARD_MISS = {"offset": 0.006, "plain": 0.042}
GUARD_ALPHA = 0.01
GUARD_MIN_WINDOWS = 10

# A creator's rows in chain order (the order identify.assign
# reads them in)
WINDOWS_SQL = """
    SELECT w.condition_id, extract(epoch FROM w.created_ts)::bigint, extract(epoch FROM w.start)::bigint,
           w.ambiguous, r.winning_index
    FROM updown_window w
    JOIN polyscanner_market m ON m.condition_id = w.condition_id
    LEFT JOIN polyscanner_marketresolution r ON r.market_id = m.id
    WHERE w.creator = %s
    ORDER BY w.created_ts, w.created_block, w.created_log_index, w.condition_id
"""








############################################################
# Proxy
############################################################
#
# proxy(candidate, start, end) → (up 1/0, |move| bp, timing)
# or None, over one account's windows (the file header's
# two timings). Per candidate: one bounded as-of read of our
# 1 s feed for all its windows' open / settle samples (the
# resolver's assets), and one REST read of its
# KLINE_INTERVAL klines covering all windows (spot; the
# fallback where the feed has no data). The feed is cached
# for the account; the REST bars in `rest` — the run's
# dict, shared by every account of the run, keyed by
# candidate, interval and span, so accounts whose windows
# coincide (a generation's 8 series) read Binance once.
#
# Used by:
#   - learn_one (below)
############################################################

class Proxy:

    def __init__(self, cur, session, horizon, starts, rest=None):
        self.cur, self.session, self.horizon = cur, session, horizon
        self.starts = sorted(set(starts))
        self.lo, self.hi = min(starts), max(identify.window_end(s, horizon) for s in starts)
        self.interval = KLINE_INTERVAL[horizon]
        self.rest = {} if rest is None else rest
        self.feed = {}






    ############################################################
    # Proxy.klines
    ############################################################

    def klines(self, candidate):
        key = (candidate, self.interval, self.lo, self.hi)
        if key not in self.rest:
            venue, symbol = reference.ASSETS.get(candidate, ("spot", f"{candidate}USDT"))
            rows = []
            if venue == "spot":
                rows = reference.fetch_rest_klines(self.session, symbol, self.interval, self.lo, self.hi, pace=0.2)
            self.rest[key] = {t: (o, c) for t, o, _h, _l, c, _v in rows}
        return self.rest[key]






    ############################################################
    # Proxy.samples
    ############################################################
    #
    # {second: close} as of the three seconds before every
    # window's open and settle sample, for one of the
    # resolver's assets — one closes_asof read.
    ############################################################

    def samples(self, candidate):
        if candidate not in self.feed:
            symbol = reference.ASSETS[candidate][1]
            points = []
            for start in self.starts:
                end = identify.window_end(start, self.horizon)
                for at in (fairvalue.open_at(self.horizon, start), fairvalue.settle_at(self.horizon, end)):
                    points += [(symbol, at - j) for j in (1, 2, 3)]
            self.feed[candidate] = {t: c for (_s, t), c in reference.closes_asof(self.cur, points).items()}
        return self.feed[candidate]






    ############################################################
    # Proxy.__call__
    ############################################################
    #
    # The feed's answer where it has both samples, else the
    # REST klines: the open of the one starting at `start`
    # vs the close of the one ending at `end` (the same bar
    # unless the horizon reads finer klines than its window).
    ############################################################

    def __call__(self, candidate, start, end):
        if candidate in reference.ASSETS:
            feed = self.samples(candidate)
            opens = [feed.get(fairvalue.open_at(self.horizon, start) - j) for j in (1, 2, 3)]
            settles = [feed.get(fairvalue.settle_at(self.horizon, end) - j) for j in (1, 2, 3)]
            if all(opens) and all(settles):
                first, last = sum(opens) / 3, sum(settles) / 3
                return (1 if last >= first else 0), abs(last / first - 1) * 1e4, "offset"
        bars = self.klines(candidate)
        first, last = bars.get(start), bars.get(end - identify.HORIZON_S[self.interval])
        if not first or not last or not first[0] or not last[1]:
            return None
        return (1 if last[1] >= first[0] else 0), abs(last[1] / first[0] - 1) * 1e4, "plain"








############################################################
# guard
############################################################
#
# The binomial guard of the file header: over the windows
# where the winner's proxy moved ≥ GUARD_MOVE_BP, the chance
# that the TRUE asset would miss at least as often as the
# winner did (a Poisson-binomial tail, each window at its
# timing's GUARD_MISS). Returns (passes, agreement, windows,
# tail probability).
#
# Used by:
#   - learn_one (below)
############################################################

def guard(asset, outcomes, proxy):
    rates, misses = [], 0
    for start, end, up in outcomes:
        p = proxy(asset, start, end)
        if p and p[1] >= GUARD_MOVE_BP:
            rates.append(GUARD_MISS[p[2] if len(p) > 2 else "offset"])
            misses += p[0] != up
    n = len(rates)
    # P(X = k) for X = Σ Bernoulli(rate) by dynamic programming
    dist = [1.0]
    for rate in rates:
        dist = [(dist[k] if k < len(dist) else 0.0) * (1 - rate) + (dist[k - 1] * rate if k else 0.0)
                for k in range(len(dist) + 1)]
    tail = sum(dist[misses:]) if n else 1.0
    agreement = 1 - misses / n if n else None
    return n >= GUARD_MIN_WINDOWS and tail >= GUARD_ALPHA, agreement, n, tail








############################################################
# learn_one
############################################################
#
# Tries to label one unknown creator. Returns a result dict
# (label or why not) — the label is written and its rows
# back-filled only when learn_account declares it and the
# guard passes. `rest` = the run's shared REST klines
# (Proxy).
#
# Used by:
#   - run (below)
############################################################

def learn_one(sender, session, candidates, rest=None):
    with connection.cursor() as cur:
        cur.execute(WINDOWS_SQL, [sender])
        rows = cur.fetchall()
    stamps = [ts for _cid, ts, _s, _a, _w in rows]
    horizon = identify.horizon_from_cadence(stamps, need=3)
    if horizon is None:
        return {"sender": sender, "result": "no cadence yet", "creations": len(rows)}


    # STEP 1: the resolved windows, most recent first — rows
    # written while the creator had no horizon carry neither
    # a start nor a flag: the start rule gives them both (in
    # chain order), so a bootstrap burst's stacked creations
    # stay out
    # ======================================================
    derived = {}
    if any(start is None for _cid, _ts, start, _a, _w in rows):
        derived = identify.assign([{"condition_id": cid, "ts": ts, "fixed": None} for cid, ts, *_rest in rows],
                                  horizon)
    outcomes = []
    for cid, _ts, start, ambiguous, winning in rows:
        if start is None:
            start, ambiguous = derived[cid]
        if winning not in (0, 1) or ambiguous:
            continue
        outcomes.append((start, identify.window_end(start, horizon), 1 if winning == 0 else 0))
    outcomes = sorted(set(outcomes))[-MAX_WINDOWS[horizon]:]
    if len(outcomes) < 3:
        return {"sender": sender, "result": "too few resolved windows", "horizon": horizon, "windows": len(outcomes)}


    # STEP 2: outcome matching + the guard
    # ====================================
    with connection.cursor() as cur:
        proxy = Proxy(cur, session, horizon, [s for s, _e, _u in outcomes], rest)
        label = identify.learn_account(stamps, outcomes, candidates, proxy)
        if label is None:
            return {"sender": sender, "result": "no decisive asset yet", "horizon": horizon,
                    "windows": len(outcomes)}
        asset, horizon, margin, used = label
        passes, agreement, n, tail = guard(asset, outcomes, proxy)
    if not passes:
        logger.warning("updown: %s fits %s best (margin %.1f) but misses %s of %d big moves (true-asset "
                       "chance %.4f) — its asset may be outside the candidates", sender, asset, margin,
                       None if agreement is None else round((1 - agreement) * n), n, tail)
        return {"sender": sender, "result": "guard failed", "asset": asset, "horizon": horizon,
                "margin_nats": margin, "agreement": agreement, "tail": tail}
    if asset not in reference.ASSETS:
        logger.warning("updown: %s is %s %s — an asset the reference feed does not carry", sender, asset, horizon)


    # STEP 3: the label and the back-fill
    # ===================================
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("""
            UPDATE updown_account SET asset = %s, horizon = %s, source = 'learned', margin_nats = %s,
                   windows = %s, updated_at = now()
            WHERE sender = %s AND asset IS NULL
        """, [asset, horizon, margin, used, sender])
        # a settled row's confidence is set here: the start rule
        # below never rewrites a settled row
        cur.execute("""
            UPDATE updown_window SET asset = %s, horizon = %s, method = 'outcome_match', updated_at = now(),
                   confidence = CASE WHEN settled THEN %s ELSE confidence END
            WHERE creator = %s AND method IN ('unknown', 'slot_elimination')
        """, [asset, horizon, min(identify.CONFIDENCE["outcome_match"], windows.SETTLED_CONFIDENCE), sender])
        assigned, stored = windows.resequence(cur, sender, horizon, [], all_rows=True)
        # every other row rewritten: its confidence changes with the method
        stored = {cid: (None, None, method) for cid, (_s, _a, method) in stored.items()}
        windows.write_starts(cur, horizon, assigned, stored)
    logger.warning("updown: learned %s = %s %s (margin %.1f nats over %d windows)", sender, asset, horizon,
                   margin, used)
    return {"sender": sender, "result": "learned", "asset": asset, "horizon": horizon, "margin_nats": margin,
            "windows": used, "agreement": agreement}








############################################################
# run
############################################################
#
# One learn_updown_accounts pass over every unlabelled
# creator (oldest seen first), the REST klines shared across
# them (Proxy). Returns the result dicts.
#
# Used by:
#   - learn_updown_accounts command (cron, hourly)
############################################################

def run(say=print):
    with connection.cursor() as cur:
        cur.execute("SELECT sender FROM updown_account WHERE asset IS NULL ORDER BY first_seen_block NULLS LAST")
        senders = [s for (s,) in cur.fetchall()]
    candidates = list(reference.ASSETS) + [c for c in CANDIDATES if c not in reference.ASSETS]
    session = requests.Session()
    rest = {}
    results = []
    for sender in senders:
        try:
            results.append(learn_one(sender, session, candidates, rest))
        except Exception as error:
            logger.warning("updown: learning %s failed: %s", sender, error)
            results.append({"sender": sender, "result": f"failed: {error}"})
        say(f"{results[-1]}")
    # rows inserted as unknown by an identify run racing a label
    relabelled = windows.relabel_sweep(say=say)
    say(f"learn_updown_accounts: {len(senders)} unlabelled creator(s), "
        f"{sum(r['result'] == 'learned' for r in results)} learned, {relabelled} row(s) relabelled")
    return results
