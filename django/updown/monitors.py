############################################################
#  [*] Monitors — is up/down identification and pricing sound?
#
#  FINDINGS D5 plus the feed and the daemon, one document
#  (GET /django/api/updown/health):
#
#    coverage        — markets created in the last `hours`:
#                      rows by method, the share with a
#                      registered creator or named by their
#                      own V3 request (alert < 100%), the
#                      catalog markets still without a row,
#                      the V3 coin requests without one
#                      (alert: any — a coin without a
#                      reference feed, a length that is no
#                      horizon)
#    unknown creators — accounts seen but not labelled
#                      (alert: any seen in the window)
#    lead            — median (start − created_ts) of the
#                      unflagged, registered windows against
#                      LEAD_S (alert beyond ±60 s)
#    proxy agreement — resolved windows of the last 6 h (a
#                      slot once: identify.NOT_SHADOWED_SQL,
#                      as in resolution below) whose
#                      Binance mean-of-3 move (P2, sampled at
#                      the re-validated open / settle offsets of
#                      fairvalue.REFERENCE_OFFSET_S) agrees with
#                      the chain outcome, per horizon (5m / 15m /
#                      1h / 4h): all windows for information;
#                      the alerts count moves ≥ 5 bp only
#                      (pooled below 96% with ≥ 50 windows, any
#                      asset below 85% with ≥ 15) — an
#                      end-to-end check of asset, window and
#                      feed together
#    resolution      — windows that ended in the last `hours`,
#                      per horizon: one resolved before its end,
#                      or more than 30 min after it, has the
#                      wrong window (alert: any) — what catches
#                      a grid that is off, such as a daily
#                      boundary not following New York time at
#                      a DST switch
#    feed            — per symbol: age of the newest second
#                      (alert > reference.STALE_S)
#    daemon          — the polyscanner-reference heartbeat
#                      (alert when older than 60 s)
#    jobs            — the last runs of identify_updown and
#                      learn_updown_accounts
############################################################


import math
from datetime import datetime, timedelta

from ops.models import JobRun
from polyscanner.ingest.control import last_beat

from . import fairvalue, reference
from .identify import CRYPTO_ORACLE, HORIZON_S, LEAD_S, NOT_SHADOWED_SQL

REGISTERED = ("slug", "registry", "outcome_match")
# What the coverage counts as identified: those, and the
# windows their own V3 request names (no creator to register)
IDENTIFIED = REGISTERED + ("v3_request",)
# identify.LEAD_S follows the account generations (April
# 86,064, August 86,003, September 86,033): a 30 s bar
# flapped on the September drift. 60 s still alerts well
# before rounding breaks (±150 s for 5m)
LEAD_DRIFT_S = 60
PROXY_HOURS = 6
# the alerts count moves ≥ PROXY_BIG_MOVE_BP only (as the
# learn guard): below it the proxy is near a coin flip, so an
# all-window share follows the volatility regime. Replayed
# hourly over September 2026 the old all-window bars (5m
# 92%, 15m 94%) went off in 4.4% / 2.9% of healthy hours
# (quiet days); the bars below never did (pooled minimum
# 97.3% / 97.1%, worst asset 90.3% / 89.5%) and still catch
# one account a slot off in 98.6% / 98.5% of 6 h windows, an
# account's asset swapped in 26% / 37% (the old bars: 36% /
# 35%). 1h and 4h resolve too few windows in 6 h to alert
# (at most 48 / 16): they are there for information
PROXY_BIG_MOVE_BP = 5.0
PROXY_MIN_WINDOWS = 50
PROXY_ALERT = 0.96
PROXY_ASSET_MIN_WINDOWS = 15
PROXY_ASSET_ALERT = 0.85
# the proxy check's horizons: not 1d — a day's 8 windows
# never reach the minimums above, and their open samples a
# day back would stretch the as-of read across compressed
# chunks. The longest of these (4h) bounds the start below
PROXY_HORIZONS = ["5m", "15m", "1h", "4h"]
BEAT_STALE = timedelta(seconds=60)
JOBS = ("identify_updown", "learn_updown_accounts")

PROXY_WINDOWS_SQL = """
    SELECT w.horizon, w.asset, extract(epoch FROM w.start)::bigint, extract(epoch FROM w."end")::bigint,
           r.winning_index
    FROM updown_window w
    JOIN polyscanner_market m ON m.condition_id = w.condition_id
    JOIN polyscanner_marketresolution r ON r.market_id = m.id
    WHERE w.start >= %(since)s - interval '4 hours' AND w."end" > %(since)s AND w."end" <= %(until)s
      AND w.asset = ANY(%(assets)s) AND w.horizon = ANY(%(horizons)s) AND NOT w.ambiguous
      AND r.winning_index IN (0, 1)
      AND {not_shadowed}
""".format(not_shadowed=NOT_SHADOWED_SQL.format(w="w"))

# The resolution check: the resolver reported 46–686 s after
# the end (median 80 s) for all 43,648 5m / 15m / 4h windows
# that started 2026-10-13 → 10-27 (1h / 1d: 47–152 s), so a
# window resolved before its end or more than RESOLVE_LATE_S
# after it has the wrong window. Windows that ended in the
# last RESOLVE_GRACE_S wait (a flagged one is settled from
# its resolution first); the start bound reaches back by the
# longest window (a daily one across the autumn DST switch,
# 25 h), and the query walks the start index (the
# resolution's resolved_at index would visit every market
# resolved meanwhile: 25 s for a week)
RESOLVE_LATE_S = 1800
RESOLVE_GRACE_S = 900
LONGEST_WINDOW_S = max(HORIZON_S.values()) + 3600

RESOLUTION_SQL = """
    SELECT w.horizon, count(*),
           count(*) FILTER (WHERE r.resolved_at < w."end"
                            OR r.resolved_at > w."end" + make_interval(secs => %(late)s))
    FROM updown_window w
    JOIN polyscanner_market m ON m.condition_id = w.condition_id
    JOIN polyscanner_marketresolution r ON r.market_id = m.id
    WHERE w.start >= %(since)s - make_interval(secs => %(longest)s) AND w."end" >= %(since)s
      AND w."end" < %(until)s AND r.source = 'chain' AND r.resolved_at IS NOT NULL
      AND {not_shadowed}
    GROUP BY 1 ORDER BY 1
""".format(not_shadowed=NOT_SHADOWED_SQL.format(w="w"))

# The V3 coin requests whose window opens after %(since)s and
# that still have no UpdownWindow row, by feed and length:
# the identify job gives every such request a row within
# minutes (windows.adopt_v3), so one left over for
# V3_ADOPT_GRACE is one it cannot place — a coin without a
# reference feed, or a length that is no horizon
V3_ADOPT_GRACE = timedelta(minutes=30)

V3_UNADOPTED_SQL = """
    SELECT c.feed, c.window_seconds, count(*)
    FROM polyscanner_v3condition c
    WHERE c.feed LIKE '%%\\_USD\\_TWAP\\_%%' AND c.window_start > %(since)s AND c.created_at < %(settled)s
      AND NOT EXISTS (SELECT 1 FROM updown_window w WHERE w.condition_id = c.condition_id)
    GROUP BY 1, 2 ORDER BY 1, 2
"""








############################################################
# health_report
############################################################
#
# The whole monitor document at `now` over the last `hours`
# of creations. Every read is index-backed (updown_window
# created_ts / start, the crypto market index, the 1 s
# (symbol, time) index); the view caches the result.
#
# Used by:
#   - updown/api/updown_views.py — updown_health
############################################################

def health_report(cur, now, hours=24):
    problems = []
    since = now - timedelta(hours=hours)


    # STEP 1: coverage of the window's creations
    # ==========================================
    cur.execute("""
        SELECT method, count(*), count(*) FILTER (WHERE ambiguous), min(created_block)
        FROM updown_window WHERE created_ts >= %s GROUP BY method
    """, [since])
    by_method, ambiguous, first_block = {}, 0, None
    for method, n, amb, block in cur.fetchall():
        by_method[method] = n
        ambiguous += amb
        first_block = block if first_block is None else min(first_block, block)
    total = sum(by_method.values())
    registered = sum(by_method.get(m, 0) for m in IDENTIFIED)
    pending = 0
    if first_block is not None:
        # serial, like identify_updown: parallel workers take
        # /dev/shm the analytics builds need
        cur.execute("SET LOCAL max_parallel_workers_per_gather = 0")
        cur.execute("""
            SELECT count(*) FROM polyscanner_market m
            WHERE m.oracle = %s AND m.created_block IS NOT NULL AND m.created_block >= %s
              AND NOT EXISTS (SELECT 1 FROM updown_window w WHERE w.condition_id = m.condition_id)
        """, [CRYPTO_ORACLE, first_block])
        pending = cur.fetchone()[0]
    share = registered / total if total else None
    if total == 0:
        problems.append(f"no crypto-resolver market identified in the last {hours} h")
    elif registered < total:
        problems.append(f"{total - registered} of {total} markets of the last {hours} h lack a registered creator")
    cur.execute(V3_UNADOPTED_SQL, {"since": since, "settled": now - V3_ADOPT_GRACE})
    unadopted = [{"feed": feed, "window_seconds": seconds, "windows": n} for feed, seconds, n in cur.fetchall()]
    if unadopted:
        kinds = ", ".join(f"{u['feed']} / {u['window_seconds']} s" for u in unadopted)
        problems.append(f"{sum(u['windows'] for u in unadopted)} V3 coin window(s) of the last {hours} h have no "
                        f"row ({kinds})")


    # STEP 2: unknown creators
    # ========================
    cur.execute("""
        SELECT a.sender, a.horizon, a.first_seen_block, a.last_seen_block, count(w.condition_id),
               min(w.created_ts), max(w.created_ts)
        FROM updown_account a LEFT JOIN updown_window w ON w.creator = a.sender
        WHERE a.asset IS NULL
        GROUP BY a.sender ORDER BY max(w.created_ts) DESC NULLS LAST
    """)
    unknown = [
        {"sender": s, "horizon": h, "first_seen_block": fb, "last_seen_block": lb, "markets": n,
         "first_created_at": first, "last_created_at": last}
        for s, h, fb, lb, n, first, last in cur.fetchall()
    ]
    recent = [u for u in unknown if u["last_created_at"] and u["last_created_at"] >= since]
    if recent:
        problems.append(f"{len(recent)} unlabelled creator(s) active in the last {hours} h")


    # STEP 3: the lead
    # ================
    cur.execute("""
        SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM start - created_ts)), count(*)
        FROM updown_window
        WHERE created_ts >= %s AND method = ANY(%s) AND NOT ambiguous AND start IS NOT NULL
    """, [since, list(REGISTERED)])
    median, n_lead = cur.fetchone()
    drift = median - LEAD_S if median is not None else None
    if drift is not None and abs(drift) > LEAD_DRIFT_S:
        problems.append(f"median creation lead drifted {drift:+.0f} s from {LEAD_S}")


    # STEP 4: Binance proxy vs chain outcome, last hours —
    # the mean of the 3 closes before the open / settle sample
    # (fairvalue.open_at / settle_at), one as-of read, tallied
    # by proxy_agreement (below)
    # =====================================================
    cur.execute(PROXY_WINDOWS_SQL, {"since": now - timedelta(hours=PROXY_HOURS), "until": now,
                                    "assets": list(reference.ASSETS), "horizons": PROXY_HORIZONS})
    resolved = cur.fetchall()
    points = []
    for horizon, asset, start, end, _winning in resolved:
        symbol = reference.ASSETS[asset][1]
        for at in (fairvalue.open_at(horizon, start), fairvalue.settle_at(horizon, end)):
            points += [(symbol, at - j) for j in (1, 2, 3)]
    closes = reference.closes_asof(cur, points)
    samples = []
    for horizon, asset, start, end, winning in resolved:
        symbol = reference.ASSETS[asset][1]
        o = [closes.get((symbol, fairvalue.open_at(horizon, start) - j)) for j in (1, 2, 3)]
        c = [closes.get((symbol, fairvalue.settle_at(horizon, end) - j)) for j in (1, 2, 3)]
        if all(o) and all(c):
            samples.append((horizon, asset, sum(c) >= sum(o), abs(math.log(sum(c) / sum(o))) * 1e4, winning == 0))
    proxy, proxy_problems = proxy_agreement(samples)
    problems += proxy_problems


    # STEP 5: resolution timing of the windows that ended in
    # the last hours (all horizons, flagged ones included)
    # ======================================================
    cur.execute(RESOLUTION_SQL, {"since": since, "until": now - timedelta(seconds=RESOLVE_GRACE_S),
                                 "late": RESOLVE_LATE_S, "longest": LONGEST_WINDOW_S})
    resolution = {}
    for horizon, n, off in cur.fetchall():
        resolution[horizon] = {"windows": n, "off": off}
        if off:
            problems.append(f"{off} of {n} {horizon} windows of the last {hours} h resolved before their end "
                            f"or more than {RESOLVE_LATE_S // 60} min after it")


    # STEP 6: feed, daemon, jobs
    # ==========================
    newest = reference.latest_seconds(cur, list(reference.SYMBOL_ASSET), hours=24)
    # a fresh clock: the reads above can take seconds
    now = datetime.now(now.tzinfo)
    feed = {}
    for symbol, asset in reference.SYMBOL_ASSET.items():
        last = newest.get(symbol)
        lag = (now - last).total_seconds() - 1 if last else None
        feed[symbol] = {"asset": asset, "venue": reference.ASSETS[asset][0], "last": last, "lag_s": lag,
                        "stale": lag is None or lag > reference.STALE_S}
        if feed[symbol]["stale"]:
            problems.append(f"reference feed {symbol} is stale ({'no data' if lag is None else f'{lag:.0f} s'})")

    beat = last_beat("reference") or {}
    beat_at = datetime.fromisoformat(beat["at"]) if beat.get("at") else None
    alive = bool(beat_at and now - beat_at < BEAT_STALE)
    if not alive:
        problems.append("the polyscanner-reference daemon has not reported in the last minute")

    jobs = {}
    for name in JOBS:
        run = JobRun.objects.filter(job=name).exclude(status="skipped").order_by("-pk").first()
        jobs[name] = None if run is None else {"status": run.status, "started_at": run.started_at,
                                               "finished_at": run.finished_at}
        if run is not None and run.status == "failed":
            problems.append(f"the last {name} run failed")

    return {
        "status": "degraded" if problems else "ok",
        "problems": problems,
        "hours": hours,
        "coverage": {"markets": total, "registered": registered, "registered_share": share,
                     "by_method": by_method, "ambiguous": ambiguous, "pending": pending,
                     "v3_unadopted": unadopted},
        "unknown_creators": unknown,
        "lead": {"median_s": median, "expected_s": LEAD_S, "drift_s": drift, "windows": n_lead},
        "proxy_agreement": proxy,
        "resolution": resolution,
        "feed": feed,
        "daemon": {"alive": alive, "last_beat_at": beat_at, "connections": beat.get("connections"),
                   "rows_written": beat.get("rows_written"), "repairs": beat.get("repairs")},
        "jobs": jobs,
    }








############################################################
# proxy_agreement
############################################################
#
# Tally (horizon, asset, proxy up, |move| bp, chain up)
# samples into the per-horizon document and its problems:
# the share over all windows, over the big moves (≥
# PROXY_BIG_MOVE_BP) and the big-move share of the worst
# asset with PROXY_ASSET_MIN_WINDOWS of them. Only the big
# moves alert.
#
# Used by:
#   - health_report (above), STEP 4
#   - updown/tests/test_review.py
############################################################

def proxy_agreement(samples):
    tally = {}
    for horizon, asset, proxy_up, move_bp, up in samples:
        t = tally.setdefault(horizon, {"all": [0, 0], "big": [0, 0], "assets": {}})
        pairs = [t["all"]]
        if move_bp >= PROXY_BIG_MOVE_BP:
            pairs += [t["big"], t["assets"].setdefault(asset, [0, 0])]
        for pair in pairs:
            pair[0] += 1
            pair[1] += proxy_up == up
    proxy, problems = {}, []
    moves = f"moves ≥ {PROXY_BIG_MOVE_BP:g} bp"
    for horizon, t in sorted(tally.items()):
        (n, agree), (n_big, agree_big) = t["all"], t["big"]
        assets = {a: (m, k) for a, (m, k) in t["assets"].items() if m >= PROXY_ASSET_MIN_WINDOWS}
        worst = min(sorted(assets), key=lambda a: assets[a][1] / assets[a][0], default=None)
        proxy[horizon] = {
            "windows": n, "agree": agree, "share": agree / n if n else None,
            "big_windows": n_big, "big_agree": agree_big, "big_share": agree_big / n_big if n_big else None,
            "worst_asset": None if worst is None else {
                "asset": worst, "windows": assets[worst][0], "agree": assets[worst][1],
                "share": assets[worst][1] / assets[worst][0]},
        }
        if n_big >= PROXY_MIN_WINDOWS and agree_big / n_big < PROXY_ALERT:
            problems.append(f"{horizon} Binance proxy agrees with only {agree_big}/{n_big} outcomes of {moves}")
        for a, (m, k) in sorted(assets.items()):
            if k / m < PROXY_ASSET_ALERT:
                problems.append(f"{horizon} {a}: Binance proxy agrees with only {k}/{m} outcomes of {moves}")
    return proxy, problems
