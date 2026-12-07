############################################################
#  [*] Window map — identify_updown, one bounded run
#
#  Every crypto-resolver market in the catalog gets ONE
#  UpdownWindow row (FINDINGS D1–D3), newest creation block
#  first — so the markets created ~24 h ahead of their
#  window are always done at once, and the V2-era backlog
#  drains in bounded bites behind them:
#
#    0. V3         — the coin windows of the 2026 contract
#                    generation, which took the series over
#                    on 2026-12-01: their requests name the
#                    feed and the window, so their rows are
#                    one statement over polyscanner_v3condition
#                    (adopt_v3), no chain read, nothing to
#                    find out
#    1. pending    — resolver markets (polyscanner_market,
#                    oracle 0x58e1745b…, created_block known)
#                    without a row, newest block first
#                    (partial index updown_market_crypto_block)
#    2. clusters   — their blocks, merged when ≤ CLUSTER_GAP
#                    apart and padded by CLUSTER_PAD blocks, so
#                    one getLogs sees a slot's whole batch
#    3. logs       — ONE eth_getLogs per cluster over [CTF
#                    ConditionPreparation, EntryPoint
#                    UserOperationEvent], paced ≤ `rate`
#                    requests/s (drpc's free tier is shared
#                    with the production backfills)
#    4. classify   — slug (catalog truth) > registry >
#                    slot elimination > unknown; unknown
#                    creators become UpdownAccount rows with
#                    asset NULL
#    5. starts     — plain rounding of the creation time,
#                    always (identify.assign); the ambiguity
#                    flags look at a row's two neighbours, so
#                    the rows around each insertion are redone
#                    — rows arrive newest first and discovery
#                    backfills land late, yet every flag ends
#                    up as one in-order pass would set it
#    6. cadence    — an unknown creator with ≥ 3 creations
#                    gets its horizon (and every row a start)
#                    — checked every run for every creator
#                    still without one, so a horizon added to
#                    identify.HORIZON_S reaches the rows of
#                    accounts seen before it at once
#    7. sweeps     — rows of creators labelled meanwhile get
#                    the label (relabel_sweep); flagged starts
#                    are settled from the chain resolution
#                    once resolved (settle_flagged); markets
#                    whose preparation was missing from a
#                    getLogs answer are retried after 6 h
#
#  Each cluster commits on its own; a failed getLogs leaves
#  its markets pending for the next run. The exactly-once
#  ingestion streams are only read, never touched.
############################################################


import json
import logging
import time
from datetime import datetime, timedelta, timezone

from django.db import connection, transaction

from . import identify, reference
from .identify import CRYPTO_ORACLE, CTF_CONTRACT, ENTRY_POINT, TOPIC_PREP, TOPIC_USER_OP

logger = logging.getLogger(__name__)

# Pending blocks closer than this share one getLogs, and
# each call reaches this far around them (a slot's
# preparations land within 1-2 blocks; BATCH_S = 30 s is
# ~15-20 Polygon blocks)
CLUSTER_GAP = 20
CLUSTER_PAD = 20

# A cluster never spans more than this (drpc's free tier
# refuses getLogs above ~100 blocks)
CLUSTER_MAX = 90

# Research-labelled accounts identify as `registry`, the
# ones learned in production as `outcome_match`
RESEARCH_SOURCES = ("research_slugs", "research_outcomes")

PENDING_SQL = """
    SELECT m.created_block, m.condition_id, m.slug
    FROM polyscanner_market m
    WHERE m.oracle = %s AND m.created_block IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM updown_window w WHERE w.condition_id = m.condition_id)
    ORDER BY m.created_block DESC
    LIMIT %s
"""

ROW_KEY = "(created_ts, created_block, created_log_index, condition_id)"

# The V3 coin windows without a row yet, as rows: the asset
# is the feed's name up to its first underscore (a coin's
# feed is <COIN>_USD_TWAP_<seconds>; a commodity's has no
# TWAP and is no crypto window), the horizon the one whose
# length the request names, the end the start plus that
# length. Only windows that opened after %(since)s: the
# rows are made a day ahead, so a pass looks at the last
# days and no further (the feed index gives them in order);
# a request whose length is no known horizon, or whose
# asset has no reference feed, gets no row.
ADOPT_V3_SQL = """
    INSERT INTO updown_window (condition_id, asset, horizon, start, "end", method, confidence, ambiguous, creator,
                               created_block, created_ts, created_log_index, settled, updated_at)
    SELECT c.condition_id, split_part(c.feed, '_', 1), h.horizon, c.window_start,
           c.window_start + make_interval(secs => c.window_seconds), 'v3_request', %(confidence)s, false, NULL,
           c.created_block, c.created_at, 0, false, now()
    FROM polyscanner_v3condition c
    JOIN jsonb_each_text(%(horizons)s::jsonb) AS h(horizon, seconds) ON h.seconds::integer = c.window_seconds
    JOIN polyscanner_market m ON m.condition_id = c.condition_id
    WHERE c.feed LIKE '%%\\_USD\\_TWAP\\_%%'
      AND split_part(c.feed, '_', 1) = ANY(%(assets)s)
      AND c.window_start > %(since)s
      AND c.created_block IS NOT NULL AND c.created_at IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM updown_window w WHERE w.condition_id = c.condition_id)
    ORDER BY c.condition_id
    ON CONFLICT (condition_id) DO NOTHING
"""

# How far back a regular pass looks for V3 windows without a
# row (by window start), and the floor no pass goes below:
# the day V3 took over the first coins' trading. The V3
# contracts prepared windows long before it (ZEC from
# 2026-09-22, five more coins 11-06 → 11-20) while those
# coins still traded on the old exchange — a row for one of
# them would hide the old window that carried the trading
# (identify.NOT_SHADOWED_SQL)
ADOPT_V3_DAYS = 10
ADOPT_V3_FLOOR = datetime(2026, 11, 23, tzinfo=timezone.utc)

# Slot elimination counts a registered series as due only
# while one of its accounts has created within this many
# blocks, per horizon (Polygon makes ~57,600 a day, ~1.5 s
# each: 20,000 ≈ 8 h is longer than a 4h series' cadence,
# 90,000 ≈ 37 h than a daily one's) — a discontinued series
# drops out
ACTIVE_MARGIN_BLOCKS = {"5m": 20_000, "15m": 20_000, "1h": 20_000, "4h": 20_000, "1d": 90_000}

# A no_preparation row (its preparation was not in the
# getLogs answer) is retried after this long
NO_PREPARATION_RETRY = "6 hours"

# A flagged window's start is re-derived from its chain
# resolution: end = the last grid point at least this long
# before the resolution (the research's resolver reported
# 22-36 s after the end, p99 88 s, and its after-the-fact
# rule was 99.87% (5m) - 100% (4h) right; 2026-10-13 → 10-27
# 46-686 s, median 80 s, over 43,648 5m / 15m / 4h windows,
# and 47-152 s for the 1h / 1d series)
SETTLE_DELAY_S = 5

# ... and only when the resolution came at most this long
# after that end: more says the grid itself is off (a daily
# boundary that did not follow New York time would leave the
# resolution 23 h after the derived end) — the row stays
# flagged, and updown/monitors.py reports it
SETTLE_MAX_DELAY_S = 1800

# A settled row's confidence: its method's, capped at the
# after-the-fact rule's accuracy. The start rule never
# rewrites a settled row, so a label arriving later
# (relabel_sweep, updown/learn.py) sets it in its own UPDATE
SETTLED_CONFIDENCE = 0.998








############################################################
# Pace
############################################################
#
# At most `rate` requests per second: wait() sleeps until
# the next request is due.
#
# Used by:
#   - run (below)
############################################################

class Pace:

    def __init__(self, rate):
        self.interval = 1.0 / rate if rate > 0 else 0.0
        self.next = 0.0






    ############################################################
    # Pace.wait
    ############################################################

    def wait(self):
        now = time.monotonic()
        if now < self.next:
            time.sleep(self.next - now)
        self.next = max(now, self.next) + self.interval








############################################################
# make_clusters
############################################################
#
# Pending blocks (newest first) → clusters [(lo, hi,
# blocks)], newest first: blocks within CLUSTER_GAP of the
# previous one join its cluster while it stays under
# CLUSTER_MAX; the getLogs range is padded by CLUSTER_PAD.
#
# Used by:
#   - run (below), tests
############################################################

def make_clusters(blocks):
    clusters = []
    for block in sorted(set(blocks), reverse=True):
        if clusters and clusters[-1][2][-1] - block <= CLUSTER_GAP and clusters[-1][2][0] - block <= CLUSTER_MAX:
            clusters[-1][2].append(block)
        else:
            clusters.append([None, None, [block]])
    return [(c[2][-1] - CLUSTER_PAD, c[2][0] + CLUSTER_PAD, c[2]) for c in clusters]








############################################################
# creations_from_logs
############################################################
#
# One getLogs answer → the crypto-resolver preparations in
# it: condition_id, block, ts (unix; the log's
# blockTimestamp, else from `stamps`), log_index and
# creator (the userOp sender, None without one).
# Reorg-removed logs are skipped.
#
# Used by:
#   - process_cluster (below), tests
############################################################

def creations_from_logs(logs, stamps=None):
    logs = [log for log in logs if not log.get("removed")]
    out = []
    for log in logs:
        topics = log["topics"]
        if len(topics) < 4 or topics[0].lower() != TOPIC_PREP or log["address"].lower() != CTF_CONTRACT:
            continue
        if "0x" + topics[2][-40:].lower() != CRYPTO_ORACLE:
            continue
        block = int(log["blockNumber"], 16)
        ts = int(log["blockTimestamp"], 16) if log.get("blockTimestamp") else (stamps or {}).get(block)
        out.append({
            "condition_id": "0x" + topics[1][2:].lower().rjust(64, "0"),
            "block": block,
            "ts": ts,
            "log_index": int(log["logIndex"], 16),
            "creator": identify.user_op_sender(log, logs),
        })
    return out








############################################################
# load_registry
############################################################
#
# The labelled accounts: sender → (asset, horizon, source),
# plus the horizons of unlabelled ones (from cadence).
#
# Used by:
#   - run (below)
############################################################

def load_registry(cur):
    cur.execute("SELECT sender, asset, horizon, source, first_seen_block, last_seen_block FROM updown_account")
    labelled, horizons, seen = {}, {}, {}
    for sender, asset, horizon, source, first, last in cur.fetchall():
        if asset and horizon:
            labelled[sender] = (asset, horizon, source)
            if first is not None and last is not None:
                seen[sender] = (first, last)
        elif horizon:
            horizons[sender] = horizon
    return labelled, horizons, seen








############################################################
# active_series
############################################################
#
# The registered series (asset, horizon) running at `block`:
# one of their accounts was first seen at or before it and
# last seen at most its horizon's ACTIVE_MARGIN_BLOCKS
# before it (a series whose accounts are all past that is
# discontinued, or not seen that far yet — conservative
# either way).
#
# Used by:
#   - process_cluster (below)
############################################################

def active_series(labelled, seen, block):
    return {labelled[s][:2] for s, (first, last) in seen.items()
            if s in labelled and first <= block <= last + ACTIVE_MARGIN_BLOCKS[labelled[s][1]]}








############################################################
# classify
############################################################
#
# One creation → (asset, horizon, method, fixed start):
# the slug when the catalog has one (truth), else the
# creator's registry label, else slot elimination against
# the batch (only series in `active` count as due), else
# unknown (asset NULL, the horizon of the creator's cadence
# if known).
#
# Used by:
#   - process_cluster (below)
############################################################

def classify(creation, slug, labelled, horizons, batch, active=None):
    parsed = identify.parse_slug(slug)
    if parsed:
        return parsed[0], parsed[1], "slug", parsed[2]
    creator = creation["creator"]
    if creator is None:
        return None, None, "no_sender", None
    if creator in labelled:
        asset, horizon, source = labelled[creator]
        return asset, horizon, "registry" if source in RESEARCH_SOURCES else "outcome_match", None
    registry = {s: (a, h) for s, (a, h, _src) in labelled.items()}
    series = identify.eliminate(creator, creation["ts"], batch, registry, active)
    if series:
        return series[0], series[1], "slot_elimination", None
    return None, horizons.get(creator), "unknown", None








############################################################
# resequence
############################################################
#
# (start, ambiguous) for a creator's new rows and the stored
# rows whose flags they change (identify.assign: the start
# is plain rounding, the flags look at the two neighbours).
# Reads the stored rows interleaved with the new ones plus
# TWO on each side — the outer one only as context, so the
# inner neighbour's own flags come out complete; results
# for the outer context rows are dropped. all_rows=True
# replays every stored row of the creator (a horizon just
# learned, a re-derivation). `new_rows` = dicts with
# condition_id, ts, block, log_index, fixed. Returns
# ({condition_id: (start, ambiguous)}, {condition_id:
# (stored start, stored ambiguous, method)} of the stored
# rows covered).
#
# Used by:
#   - process_cluster, apply_cadence, rederive (below),
#     updown/learn.py — the back-fill
############################################################

def resequence(cur, creator, horizon, new_rows, all_rows=False):
    def fetch(where, params, order, limit):
        cur.execute(f"""
            SELECT condition_id, extract(epoch FROM created_ts)::bigint, created_block, created_log_index,
                   extract(epoch FROM start)::bigint, ambiguous, CASE WHEN settled THEN 'settled' ELSE method END
            FROM updown_window
            WHERE creator = %s AND coalesce(horizon, %s) = %s {where}
            ORDER BY created_ts {order}, created_block {order}, created_log_index {order}, condition_id {order}
            LIMIT %s
        """, [creator, horizon, horizon, *params, limit])
        return [
            {"condition_id": cid, "ts": ts, "block": block, "log_index": li,
             "stored": (start, amb), "method": method,
             "fixed": start if method in ("slug", "settled") else None}
            for cid, ts, block, li, start, amb, method in cur.fetchall()
        ]

    def order(row):
        return row["ts"], row["block"], row["log_index"], row["condition_id"]

    new_rows = sorted(new_rows, key=order)
    if all_rows:
        rows = sorted(fetch("", [], "ASC", 10_000_000) + new_rows, key=order)
        return identify.assign(rows, horizon), {r["condition_id"]: (*r["stored"], r["method"]) for r in rows
                                                 if "stored" in r}

    def key(row):
        return [datetime.fromtimestamp(row["ts"], timezone.utc), row["block"], row["log_index"], row["condition_id"]]

    before = fetch(f"AND {ROW_KEY} < (%s, %s, %s, %s)", key(new_rows[0]), "DESC", 2)
    between = fetch(f"AND {ROW_KEY} > (%s, %s, %s, %s) AND {ROW_KEY} < (%s, %s, %s, %s)",
                    key(new_rows[0]) + key(new_rows[-1]), "ASC", 10_000_000) if len(new_rows) > 1 else []
    after = fetch(f"AND {ROW_KEY} > (%s, %s, %s, %s)", key(new_rows[-1]), "ASC", 2)
    rows = sorted(before + between + new_rows + after, key=order)
    assigned = identify.assign(rows, horizon)
    context = ([before[-1]] if len(before) == 2 else []) + ([after[-1]] if len(after) == 2 else [])
    for row in context:
        assigned.pop(row["condition_id"])
    stored = {r["condition_id"]: (*r["stored"], r["method"]) for r in before + between + after
              if r["condition_id"] in assigned}
    return assigned, stored








############################################################
# write_starts
############################################################
#
# Applies resequence's results to the STORED rows whose
# start or flag changed (slug and settled rows keep their
# start), in one statement; the end is identify.window_end
# of the start. Returns how many changed.
#
# Used by:
#   - process_cluster, apply_cadence, rederive (below),
#     updown/learn.py
############################################################

def write_starts(cur, horizon, assigned, stored):
    changes = []
    for cid, (start, ambiguous) in assigned.items():
        if cid not in stored:
            continue
        old_start, old_ambiguous, method = stored[cid]
        if method in ("slug", "settled") or (old_start, old_ambiguous) == (start, ambiguous):
            continue
        changes.append({"condition_id": cid, "start": start, "end": identify.window_end(start, horizon),
                        "ambiguous": ambiguous, "confidence": identify.confidence(method, ambiguous)})
    if changes:
        cur.execute("""
            UPDATE updown_window w SET start = to_timestamp(v.start), "end" = to_timestamp(v."end"),
                   ambiguous = v.ambiguous, horizon = coalesce(w.horizon, %s),
                   confidence = CASE WHEN w.asset IS NULL THEN 0 ELSE v.confidence END, updated_at = now()
            FROM jsonb_to_recordset(%s::jsonb) AS v(condition_id text, start bigint, "end" bigint,
                                                    ambiguous boolean, confidence float8)
            WHERE w.condition_id = v.condition_id
        """, [horizon, json.dumps(changes)])
    return len(changes)








############################################################
# process_cluster
############################################################
#
# One cluster's creations → rows, in one transaction:
# upsert the creators (reading their labels back), classify
# every pending market, run the start rule per (creator,
# horizon) and insert the rows. `pending` = {condition_id:
# slug} of the cluster's pending markets; `labelled` /
# `horizons` = the run's registry (a creator's label is
# re-read here); `seen` = the accounts' seen ranges (the
# active series of slot elimination); `missing` = {cid:
# (block, timestamp)} of pending markets whose preparation
# was not in the logs (written as no_preparation, retried
# after NO_PREPARATION_RETRY). Returns (rows by method,
# touched unknown creators).
#
# Used by:
#   - run (below), tests
############################################################

def process_cluster(creations, pending, labelled, horizons, missing=None, seen=None):
    by_method, unknown = {}, set()
    batch = [(c["creator"], c["ts"]) for c in creations if c["creator"]]
    mine = [c for c in creations if c["condition_id"] in pending]

    with transaction.atomic(), connection.cursor() as cur:


        # STEP 1: the creators — unknown ones enter the
        # registry unlabelled, everyone's seen range moves,
        # and their CURRENT labels come back under the row
        # locks: a learn_updown_accounts label committed since
        # this run started is used, and one committed after
        # this transaction sees these rows in its back-fill
        # (it updates the account row first). Every creator
        # of a row STEP 3 inserts is upserted here, in the
        # same transaction — the window's creator key
        # (migration 0008) holds at commit
        # ====================================================
        ranges = {}
        for c in mine:
            if c["creator"]:
                lo, hi = ranges.get(c["creator"], (c["block"], c["block"]))
                ranges[c["creator"]] = (min(lo, c["block"]), max(hi, c["block"]))
        labelled, horizons = dict(labelled), dict(horizons)
        for creator, (lo, hi) in ranges.items():
            cur.execute("""
                INSERT INTO updown_account (sender, source, first_seen_block, last_seen_block, updated_at)
                VALUES (%s, 'unknown', %s, %s, now())
                ON CONFLICT (sender) DO UPDATE SET
                    first_seen_block = least(coalesce(updown_account.first_seen_block, EXCLUDED.first_seen_block),
                                             EXCLUDED.first_seen_block),
                    last_seen_block = greatest(coalesce(updown_account.last_seen_block, EXCLUDED.last_seen_block),
                                               EXCLUDED.last_seen_block),
                    updated_at = now()
                RETURNING asset, horizon, source, first_seen_block, last_seen_block
            """, [creator, lo, hi])
            asset, horizon, source, first, last = cur.fetchone()
            labelled.pop(creator, None)
            horizons.pop(creator, None)
            if asset and horizon:
                labelled[creator] = (asset, horizon, source)
                if seen is not None:
                    seen = {**seen, creator: (first, last)}
            elif horizon:
                horizons[creator] = horizon


        # STEP 1.5: classify with those labels
        # ====================================
        active = None
        if seen is not None and mine:
            active = active_series(labelled, seen, max(c["block"] for c in mine))
        rows = []
        for creation in mine:
            asset, horizon, method, fixed = classify(creation, pending[creation["condition_id"]], labelled,
                                                     horizons, batch, active)
            rows.append({**creation, "asset": asset, "horizon": horizon, "method": method, "fixed": fixed})
            if method in ("unknown", "slot_elimination"):
                unknown.add(creation["creator"])


        # STEP 2: starts — the tracker per creator and horizon
        # ====================================================
        starts = {}
        groups = {}
        for row in rows:
            if row["horizon"] and row["creator"]:
                groups.setdefault((row["creator"], row["horizon"]), []).append(row)
            elif row["fixed"] is not None:
                starts[row["condition_id"]] = (row["fixed"], False)
        for (creator, horizon), group in groups.items():
            assigned, stored = resequence(cur, creator, horizon, [
                {"condition_id": r["condition_id"], "ts": r["ts"], "block": r["block"],
                 "log_index": r["log_index"], "fixed": r["fixed"]} for r in group])
            write_starts(cur, horizon, assigned, stored)
            for r in group:
                starts[r["condition_id"]] = assigned[r["condition_id"]]


        # STEP 3: the new rows (and the markets whose
        # preparation the logs did not carry)
        # ===========================================
        records = []
        for row in rows:
            start, ambiguous = starts.get(row["condition_id"], (None, False))
            end = identify.window_end(start, row["horizon"]) if start is not None else None
            records.append({
                "condition_id": row["condition_id"], "asset": row["asset"], "horizon": row["horizon"],
                "start": start, "end": end, "method": row["method"],
                "confidence": identify.confidence(row["method"], ambiguous) if row["asset"] else 0.0,
                "ambiguous": ambiguous, "creator": row["creator"], "created_block": row["block"],
                "created_ts": row["ts"], "created_log_index": row["log_index"],
            })
            by_method[row["method"]] = by_method.get(row["method"], 0) + 1
        for cid, (block, ts) in (missing or {}).items():
            records.append({
                "condition_id": cid, "asset": None, "horizon": None, "start": None, "end": None,
                "method": "no_preparation", "confidence": 0.0, "ambiguous": False, "creator": None,
                "created_block": block, "created_ts": ts, "created_log_index": 0,
            })
            by_method["no_preparation"] = by_method.get("no_preparation", 0) + 1
        if records:
            cur.execute("""
                INSERT INTO updown_window (condition_id, asset, horizon, start, "end", method, confidence,
                                           ambiguous, creator, created_block, created_ts, created_log_index,
                                           settled, updated_at)
                SELECT v.condition_id, v.asset, v.horizon, to_timestamp(v.start), to_timestamp(v."end"),
                       v.method, v.confidence, v.ambiguous, v.creator, v.created_block,
                       to_timestamp(v.created_ts), v.created_log_index, false, now()
                FROM jsonb_to_recordset(%s::jsonb) AS v(
                    condition_id text, asset text, horizon text, start bigint, "end" bigint, method text,
                    confidence float8, ambiguous boolean, creator text, created_block bigint,
                    created_ts bigint, created_log_index int)
                ON CONFLICT (condition_id) DO NOTHING
            """, [json.dumps(records)])
    return by_method, unknown








############################################################
# adopt_v3
############################################################
#
# Gives every V3 coin window that opened in the last `days`
# (with days=None: since ADOPT_V3_FLOOR, below which no pass
# reaches) its UpdownWindow row, exact by construction:
# method v3_request, never ambiguous, no creator. Returns
# the rows written; a second call writes none.
#
# Used by:
#   - run (below) — every identify_updown pass
#   - the deploy that brought V3 to the up/down pages — once
#     without a bound
############################################################

def adopt_v3(cur, days=ADOPT_V3_DAYS, now=None):
    since = ADOPT_V3_FLOOR
    if days is not None:
        since = max(since, (now or datetime.now(timezone.utc)) - timedelta(days=days))
    cur.execute(ADOPT_V3_SQL, {
        "confidence": identify.confidence("v3_request", False),
        "horizons": json.dumps(identify.HORIZON_S),
        "assets": sorted(reference.ASSETS),
        "since": since,
    })
    return cur.rowcount








############################################################
# apply_cadence
############################################################
#
# Unlabelled creators without a horizon: once ≥ 3
# creations show a cadence (2 agreeing gaps), the account
# and its rows get the horizon and every row a start (a
# full tracker replay — flags included, so a bootstrap
# burst's stacked creations come out flagged and settle
# from their resolutions). Accounts that already have a
# horizon or a label are skipped. Returns {sender: horizon}
# set.
#
# Used by:
#   - run (below)
############################################################

def apply_cadence(creators):
    learned = {}
    for creator in sorted(c for c in creators if c):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("SELECT horizon, asset FROM updown_account WHERE sender = %s FOR UPDATE", [creator])
            found = cur.fetchone()
            if not found or found[0] or found[1]:
                continue
            cur.execute("SELECT extract(epoch FROM created_ts)::bigint FROM updown_window WHERE creator = %s",
                        [creator])
            stamps = [ts for (ts,) in cur.fetchall()]
            horizon = identify.horizon_from_cadence(stamps, need=2) if len(stamps) >= 3 else None
            if horizon is None:
                continue
            cur.execute("UPDATE updown_account SET horizon = %s, updated_at = now() WHERE sender = %s",
                        [horizon, creator])
            cur.execute("UPDATE updown_window SET horizon = %s WHERE creator = %s AND horizon IS NULL",
                        [horizon, creator])
            assigned, stored = resequence(cur, creator, horizon, [], all_rows=True)
            write_starts(cur, horizon, assigned, stored)
            learned[creator] = horizon
            logger.warning("updown: unknown creator %s has a %s cadence (%d creations)", creator, horizon,
                           len(stamps))
    return learned








############################################################
# relabel_sweep
############################################################
#
# Rows still without an asset whose creator HAS a label now
# (a label that landed between an identify run's registry
# read and its insert, or any other race) get it: asset,
# horizon, the label's method and confidence (a settled
# row's capped at SETTLED_CONFIDENCE right here — the replay
# never rewrites it), then a full start / flag replay of the
# creator. Returns the rows relabelled.
#
# Used by:
#   - run (below), updown/learn.py — run
############################################################

def relabel_sweep(say=print):
    with connection.cursor() as cur:
        cur.execute("""
            SELECT DISTINCT a.sender, a.asset, a.horizon, a.source
            FROM updown_window w JOIN updown_account a ON a.sender = w.creator
            WHERE w.asset IS NULL AND a.asset IS NOT NULL AND a.horizon IS NOT NULL
        """)
        stale = cur.fetchall()
    total = 0
    for sender, asset, horizon, source in stale:
        method = "registry" if source in RESEARCH_SOURCES else "outcome_match"
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("""
                UPDATE updown_window SET asset = %s, horizon = %s, method = %s, updated_at = now(),
                       confidence = CASE WHEN settled THEN %s ELSE confidence END
                WHERE creator = %s AND asset IS NULL
            """, [asset, horizon, method, min(identify.CONFIDENCE[method], SETTLED_CONFIDENCE), sender])
            total += cur.rowcount
            assigned, stored = resequence(cur, sender, horizon, [], all_rows=True)
            # every other row rewritten: the method (and so the confidence) changed
            write_starts(cur, horizon, assigned, {cid: (None, None, m) for cid, (_s, _a, m) in stored.items()})
        say(f"relabelled {sender}: {asset} {horizon}")
    return total








############################################################
# settle_flagged
############################################################
#
# Flagged (ambiguous) windows whose market has a chain
# resolution: the window re-derived from it — the one of the
# horizon that ended last, SETTLE_DELAY_S or more before the
# resolution (identify.window_ending) —
# settled (never moved by the start rule again), the flag
# cleared, the confidence capped at the rule's accuracy
# (SETTLED_CONFIDENCE; 0 while the creator is unlabelled);
# then the creators' neighbours re-flagged. Plain rounding
# had put most flagged September windows on the wrong slot
# (7% right for 5m, 24% for 15m in the episodes of 09-03 /
# 09-09…10 / 09-19 / 09-21 / 09-27). A resolution more than
# SETTLE_MAX_DELAY_S after its derived end settles nothing:
# the row keeps its flag (and the health report's
# resolution check counts it). Returns the rows settled.
#
# Used by:
#   - run (below)
############################################################

def settle_flagged(say=print):
    with connection.cursor() as cur:
        cur.execute("""
            SELECT w.condition_id, w.creator, w.horizon, w.method, extract(epoch FROM r.resolved_at)::bigint
            FROM updown_window w
            JOIN polyscanner_market m ON m.condition_id = w.condition_id
            JOIN polyscanner_marketresolution r ON r.market_id = m.id
            WHERE w.ambiguous AND NOT w.settled AND w.horizon IS NOT NULL
              AND r.source = 'chain' AND r.resolved_at IS NOT NULL
        """)
        flagged = cur.fetchall()
    records, creators = [], set()
    for cid, creator, horizon, method, resolved in flagged:
        start, end = identify.window_ending(resolved - SETTLE_DELAY_S, horizon)
        if resolved - end > SETTLE_MAX_DELAY_S:
            continue
        records.append({"condition_id": cid, "start": start, "end": end,
                        "confidence": min(identify.CONFIDENCE.get(method, 0.0), SETTLED_CONFIDENCE)})
        if creator:
            creators.add((creator, horizon))
    if len(records) < len(flagged):
        logger.warning("updown: %d flagged window(s) resolved more than %d s after a grid point of their horizon "
                       "— left flagged", len(flagged) - len(records), SETTLE_MAX_DELAY_S)
    if not records:
        return 0
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("""
            UPDATE updown_window w SET start = to_timestamp(v.start), "end" = to_timestamp(v."end"),
                   ambiguous = false, settled = true,
                   confidence = CASE WHEN w.asset IS NULL THEN 0 ELSE v.confidence END, updated_at = now()
            FROM jsonb_to_recordset(%s::jsonb) AS v(condition_id text, start bigint, "end" bigint, confidence float8)
            WHERE w.condition_id = v.condition_id
        """, [json.dumps(records)])
        for creator, horizon in sorted(creators):
            assigned, stored = resequence(cur, creator, horizon, [], all_rows=True)
            write_starts(cur, horizon, assigned, stored)
    say(f"settled {len(records)} flagged window(s) from their resolution")
    return len(records)








############################################################
# rederive
############################################################
#
# Recomputes the start and flag of EVERY stored row, creator
# by creator (one full identify.assign replay each). Used
# once after the 2026-09-28 fix of the start rule (the old
# tracker had cascaded clash shifts through whole series);
# safe to re-run — unchanged rows are not written. Returns
# (rows changed, creators).
#
# Used by:
#   - identify_updown --rederive
############################################################

def rederive(say=print):
    with connection.cursor() as cur:
        cur.execute("""
            SELECT DISTINCT creator, horizon FROM updown_window
            WHERE creator IS NOT NULL AND horizon IS NOT NULL ORDER BY 1, 2
        """)
        groups = cur.fetchall()
    changed = 0
    for creator, horizon in groups:
        with transaction.atomic(), connection.cursor() as cur:
            assigned, stored = resequence(cur, creator, horizon, [], all_rows=True)
            n = write_starts(cur, horizon, assigned, stored)
        changed += n
        say(f"{creator} {horizon}: {len(assigned)} rows, {n} changed")
    return changed, len(groups)








############################################################
# run
############################################################
#
# One bounded identify_updown pass: at most `max_blocks`
# pending creation blocks, `rate` getLogs per second,
# `budget` seconds. `say` receives progress lines. Returns
# the stats dict the command prints.
#
# Used by:
#   - identify_updown command (cron job "identify_updown")
############################################################

def run(rpc, max_blocks=300, rate=2.0, budget=240.0, say=print):
    deadline = time.monotonic() + budget
    pace = Pace(rate)
    stats = {"blocks": 0, "clusters": 0, "rows": {}, "failed_clusters": 0, "cadence": {}}


    # STEP 0: the V3 coin windows — their requests say it all
    # =======================================================
    with transaction.atomic(), connection.cursor() as cur:
        adopted = adopt_v3(cur)
    if adopted:
        stats["rows"]["v3_request"] = adopted


    # STEP 1: the pending markets, newest block first (with
    # the no_preparation rows due for a retry back in)
    # ====================================================
    with connection.cursor() as cur:
        # no parallel workers: their shared memory (/dev/shm)
        # is what the analytics builds run short of first
        cur.execute("SET max_parallel_workers_per_gather = 0")
        # a no_preparation row has no asset, so the blend panel
        # never took it: no checkpoint row hangs off it (their
        # key would refuse this raw DELETE at commit)
        cur.execute(f"""
            DELETE FROM updown_window
            WHERE method = 'no_preparation' AND updated_at < now() - interval '{NO_PREPARATION_RETRY}'
        """)
        stats["retried"] = cur.rowcount
        cur.execute(PENDING_SQL, [CRYPTO_ORACLE, max_blocks * 40])
        pending_rows = cur.fetchall()
        labelled, horizons, seen = load_registry(cur)
    by_block = {}
    for block, cid, slug in pending_rows:
        by_block.setdefault(block, {})[cid] = slug
    blocks = sorted(by_block, reverse=True)[:max_blocks]
    stats["pending_seen"] = len(pending_rows)
    touched = set()


    # STEP 2: cluster by cluster — one getLogs, one commit
    # ====================================================
    for lo, hi, members in make_clusters(blocks):
        if time.monotonic() > deadline:
            break
        pending = {cid: slug for block in members for cid, slug in by_block[block].items()}
        try:
            pace.wait()
            logs = rpc.get_logs([CTF_CONTRACT, ENTRY_POINT], [[TOPIC_PREP, TOPIC_USER_OP]], lo, hi)
            undated = {int(log["blockNumber"], 16) for log in logs if not log.get("blockTimestamp")}
            stamps = rpc.block_timestamps(undated) if undated else {}
            creations = creations_from_logs(logs, stamps)
            found = {c["condition_id"] for c in creations}
            lost = [cid for cid in pending if cid not in found]
            missing = {}
            if lost:
                block_of = {cid: block for block in members for cid in by_block[block]}
                pace.wait()
                times = rpc.block_timestamps({block_of[cid] for cid in lost})
                missing = {cid: (block_of[cid], times[block_of[cid]]) for cid in lost}
                logger.warning("updown: %d pending market(s) without a preparation in [%d, %d]", len(lost), lo, hi)
            by_method, unknown = process_cluster(creations, pending, labelled, horizons, missing, seen)
        except Exception as error:
            stats["failed_clusters"] += 1
            logger.warning("updown: cluster [%d, %d] failed: %s", lo, hi, error)
            continue
        touched |= unknown
        stats["clusters"] += 1
        stats["blocks"] += len(members)
        for method, n in by_method.items():
            stats["rows"][method] = stats["rows"].get(method, 0) + n


    # STEP 3: unknown creators — horizons from cadence (this
    # run's, and every account still without a horizon: its
    # rows may predate the horizon in identify.HORIZON_S);
    # late labels onto their rows; flagged starts from
    # resolutions
    # ======================================================
    with connection.cursor() as cur:
        cur.execute("SELECT sender FROM updown_account WHERE asset IS NULL AND horizon IS NULL")
        touched |= {sender for (sender,) in cur.fetchall()}
    stats["cadence"] = apply_cadence(touched)
    stats["relabelled"] = relabel_sweep(say=say)
    stats["settled"] = settle_flagged(say=say)
    stats["rpc_calls"] = rpc.calls
    say(f"identify_updown: {stats['blocks']} blocks in {stats['clusters']} clusters "
        f"({stats['failed_clusters']} failed), rows {stats['rows']}, cadence {stats['cadence']}, "
        f"relabelled {stats['relabelled']}, settled {stats['settled']}, retried {stats['retried']} "
        f"no_preparation, {stats['rpc_calls']} RPC calls, {stats['pending_seen']} pending markets seen")
    return stats
