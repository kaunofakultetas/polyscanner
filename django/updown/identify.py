############################################################
#  [*] identify — asset, horizon and window of a crypto
#      "Up or Down" market from on-chain facts alone
#
#  Production port of research/updown_identify/identify.py
#  (FINDINGS §7, D1–D5). Pure standard library, no I/O but
#  the time-zone database — updown/windows.py (the
#  identify_updown job) and updown/learn.py
#  (learn_updown_accounts) feed it:
#
#    1. creator — every (asset, horizon) series is prepared
#       by ONE ERC-4337 smart account: the `sender` of the
#       EntryPoint UserOperationEvent that follows the CTF
#       ConditionPreparation in its transaction
#       (user_op_sender) → the registry (UpdownAccount)
#    2. lead — markets are prepared LEAD_S ≈ 23 h 54 min
#       before their window: start = the horizon grid point
#       nearest created_ts + LEAD_S (window_start) — ALWAYS;
#       assign() only FLAGS the creations whose neighbours
#       or timing say the rounding may be off (bursts, two
#       creations on one slot, a skipped slot, a creation
#       far from its grid phase)
#    3. unknown creators — slot elimination at creation
#       (eliminate), the horizon from the creation cadence
#       (horizon_from_cadence), the asset from resolved
#       outcomes against Binance (asset_from_outcomes,
#       learn_account; margin ≥ ln 1000)
#
#  The horizons are the study's 5m / 15m / 4h plus the
#  hourly and daily series the resolver has run since
#  2026-10-19 (16 new accounts, 8 assets × 1h / 1d; their
#  creations ride in the same per-slot batches at the same
#  lead). The 5m / 15m / 1h grids are aligned to the epoch;
#  the 4h and the daily one follow New York's clock (every
#  fourth hour of its day; noon to noon), so both move by an
#  hour in UTC at a DST switch — a window's start comes from
#  grid_floor / window_start and its end from window_end,
#  never from a division by HORIZON_S.
#
#  Held-out (TEST 2026-04-22 → 05-05, 37,288 markets):
#  asset + horizon 100%, exact window 99.81% — 100% of the
#  unflagged ones. The research's price co-movement guess
#  (asset_from_prices) and the flagged-start tie-break
#  (resolve_start) are not ported: nothing here guesses an
#  asset from one market's prices.
############################################################


import math
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

CRYPTO_ORACLE = "0x58e1745bedda7312c4cddb72618923da1b90efde"
ENTRY_POINT = "0x4337084d9e255ff0702461cf8895ce9e3b5ff108"
CTF_CONTRACT = "0x4d97dcd97ec945f40cf65f87097ace5ea0476045"

# CTF ConditionPreparation and EntryPoint UserOperationEvent
TOPIC_PREP = "0xab3760c3bd2bb38b5bcf54dc79802ed67338b4cf29f3054ded67ed24661e4177"
TOPIC_USER_OP = "0x49628fd1471006c1482da88028e9ce4dbb080b815c9b0344d39e5a8e6ec1419f"

# Nominal window lengths (s) — what the creation cadence
# matches. A daily window lasts 23 or 25 h across a DST
# switch (grid_floor), so ends come from window_end; a 4h
# window always lasts 4 h, but its grid follows New York's
# clock (LOCAL_GRIDS). The
# up/down tables' CHECK constraints allow exactly these
# names (models.HORIZONS): a horizon added here needs its
# migration (makemigrations sees the change) before a job
# can store it
HORIZON_S = {"5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}

# The grids that follow New York's clock (grid_floor): the
# daily one at noon, the 4h one on every fourth hour of the
# New York day
DAILY_TZ = ZoneInfo("America/New_York")
DAILY_HOUR = 12
LOCAL_GRIDS = ("4h", "1d")

# preparation → window start. The creators' bots set it and
# it moves per account generation (weekly medians of the
# registered, unflagged creations): the research's April
# TRAIN median 86,064 (99% within [−60, +65] s), August
# 2026 86,003, September 86,033 (64k creations, W37–W39) —
# the value in force. Rounding tolerates ±150 s (5m), so
# either value maps the same slots: 99.479% vs 99.476% of
# September's resolved windows end where their resolution
# says (updown/monitors.py alerts beyond LEAD_DRIFT_S). The
# 1h / 1d series share it: 2026-10-19 → 10-27 their regular
# creations came 85,944–86,044 s (1h) and 86,010–86,011 s
# (1d) before the window their resolution names — the
# median of every horizon that week was 86,011
LEAD_S = 86_033

# two creations of one account closer than this are a
# catch-up burst (their order is random)
BURST_S = 60

# a creation this far from its slot's grid phase (created_ts
# + LEAD_S − start) is off schedule — the research's 99%
# band is [−60, +65] s; the 1h / 1d creations of 2026-10-19
# → 10-27 stayed within 89 s. Only 15m and longer can exceed
# it: a 5m creation more than 150 s off rounds to another
# slot
OFF_SCHEDULE_S = 180

# slot elimination: preparations this close belong to one
# slot's batch (a slot's markets land within 1-2 blocks)
BATCH_S = 30

# cadence: a creation gap within this of H votes for H
CADENCE_TOL_S = 90

# outcome matching: ε per move bin (bp) [0, 0.5), [0.5, 1),
# [1, 2), [2, 5), [5, 10), ≥ 10 = the chance the TRUE
# asset's Binance proxy disagrees with the chain outcome —
# tiny moves are coin flips between Binance and the
# resolving feed. Refit 2026-09-29 on 76,719 unflagged
# September windows of the 7 spot assets, per proxy timing:
#
#   offset — mean of 3 closes before open_at / settle_at
#            (fairvalue.REFERENCE_OFFSET_S), the resolving
#            feed's timing; ≥ 5 bp moves agree 99.45% (5m) /
#            99.56% (15m) / 99.73% (4h)
#   plain  — a kline's open vs close over [start, end) (the
#            REST fallback for assets without a local feed);
#            ≥ 5 bp agree only 95.85% / 98.15% / 99.64%
#
# The research's April table (0.40, 0.19, 0.10, 0.012,
# 0.002, 0.002) understates both — 0.2% modelled vs 1.3% /
# 7.4% observed in [5, 10) bp. The last bin is floored at
# 0.002 (one miss must not be decisive). Both tables also
# hold for the hourly series (1,536 windows of 2026-10-19 →
# 10-27): ≥ 5 bp moves missed 0 of 1,369 at its offset and 4
# of 1,356 at the nominal boundaries; the daily accounts
# could not be checked yet (no asset known).
MOVE_BINS_BP = [0.5, 1, 2, 5, 10]
MOVE_EPS = {
    "offset": [0.43, 0.28, 0.18, 0.064, 0.013, 0.002],
    "plain": [0.52, 0.39, 0.30, 0.18, 0.074, 0.017],
}

# the decision margin of an outcome-matched label (nats)
MARGIN_NATS = math.log(1000)

# per-method confidence = its held-out accuracy; an
# ambiguous start caps any method at AMBIGUOUS_CONFIDENCE
CONFIDENCE = {
    "slug": 1.0,
    "v3_request": 1.0,
    "registry": 0.9999,
    "slot_elimination": 0.999,
    "outcome_match": 0.998,
}
AMBIGUOUS_CONFIDENCE = 0.4

# The test that takes an old window out where a V3 one
# stands in its slot (same asset, horizon and start). The
# old resolver still makes and resolves a market for every
# slot of a series that has moved to the 2026 contracts,
# but nobody trades it: the V3 window is the market, and
# whatever lists or counts windows takes the slot once.
# `{w}` is the alias of the updown_window row under test;
# the start index finds the few rows of its slot.
NOT_SHADOWED_SQL = """({w}.method = 'v3_request' OR NOT EXISTS (
        SELECT 1 FROM updown_window v3
        WHERE v3.start = {w}.start AND v3.horizon = {w}.horizon AND v3.asset = {w}.asset
          AND v3.method = 'v3_request'))"""

# catalog slugs of the resolver's families: <a>-updown-<h>-
# <epoch> and the Sep–Oct 2025 <a>-up-or-down-15m-<epoch>.
# The 1h / 1d series have none (all 1,816 markets of
# 2026-10-19 → 10-27 are chain-only), so no slug shape of
# theirs is guessed here
_SLUG = re.compile(r"^([a-z]+)-(?:updown|up-or-down)-(5m|15m|4h)-(\d{9,10})$")








############################################################
# user_op_sender
############################################################
#
# The smart account that prepared a condition: among the
# logs of the preparation's transaction (a getLogs answer
# over the block that includes the EntryPoint's
# UserOperationEvents), the first UserOperationEvent after
# the ConditionPreparation — EntryPoint executes a bundle's
# ops in order and emits each op's event right after its
# calls (verified on 1- to 3-op bundles). topic2 = sender.
# None when the transaction has no userOp event.
#
# Used by:
#   - updown/windows.py — creations_from_logs
############################################################

def user_op_sender(prep_log, tx_logs):
    tx = prep_log["transactionHash"]
    at = int(prep_log["logIndex"], 16)
    best = None
    for log in tx_logs:
        if log["transactionHash"] != tx or log["topics"][0].lower() != TOPIC_USER_OP:
            continue
        if log["address"].lower() != ENTRY_POINT:
            continue
        i = int(log["logIndex"], 16)
        if i > at and (best is None or i < best[0]):
            best = (i, "0x" + log["topics"][2][-40:].lower())
    return best[1] if best else None








############################################################
# _noon_new_york
############################################################
#
# One calendar day's daily grid point: noon New York time
# in unix seconds — 16:00 UTC under EDT, 17:00 UTC under EST
# (a DST switch happens at 02:00 local, never at noon).
#
# Used by:
#   - grid_floor, window_end (below)
############################################################

def _noon_new_york(day):
    return int(datetime(day.year, day.month, day.day, DAILY_HOUR, tzinfo=DAILY_TZ).timestamp())








############################################################
# grid_floor
############################################################
#
# The last grid point of `horizon` at or before t (unix
# seconds). The 5m / 15m / 1h grids are aligned to the
# epoch.
#
# The 4h grid is every fourth hour of the New York day
# (midnight, 4, 8, noon, 16, 20 o'clock there): 00/04/…/20
# UTC under EDT, 01/05/…/21 UTC under EST. Until 2026-11-01
# the two could not be told apart and this was an epoch
# grid; then New York left DST, every 4h market was created
# an hour later in UTC and resolved an hour after its
# epoch-grid end (all 8 series, every window since), and
# the V3 requests of 2026-12 name the starts outright:
# 01:00, 05:00, … UTC. On the day of the switch the window
# from midnight EDT still lasted 4 h and the next began at
# 4 o'clock EST, an hour after it ended — the grid points
# are 5 h apart there (3 h in March), a window is always
# 4 h.
#
# The daily grid is noon New
# York time: every daily market of 2026-10-19 → 10-27 was
# created at 16:06:29 UTC on day D for [16:00 UTC D+1, 16:00
# UTC D+2) and resolved at 16:01:20 on D+2 — noon EDT, the
# boundary of the tape era's "<coin> Up or Down on <date>"
# family (noon ET to noon ET, 1,611 of 1,611 windows across
# two DST switches, research/crypto_updown §2). The grid
# therefore moves to 17:00 UTC when New York leaves DST
# (2026-11-01) and the window spanning the switch, [10-31
# 16:00, 11-01 17:00) UTC, lasts 25 h (23 h in March). The
# creation time after the switch is not known yet: if it
# stays at 16:06 UTC, the target still lies within an hour
# of the right noon (the daily rounding has ±11.5 h of
# slack), but each such window is flagged off-schedule until
# its resolution settles it. That the boundary follows New
# York at all is an inference from those facts, checked live
# by updown/monitors.py (a window resolved before its end or
# long after it alerts).
#
# Used by:
#   - next_start, window_ending, window_start, eliminate
#     (below)
############################################################

def grid_floor(t, horizon):
    if horizon == "4h":
        local = datetime.fromtimestamp(t, DAILY_TZ)
        return int(local.replace(hour=local.hour // 4 * 4, minute=0, second=0, microsecond=0, fold=0).timestamp())
    if horizon != "1d":
        h = HORIZON_S[horizon]
        return t // h * h
    day = datetime.fromtimestamp(t, DAILY_TZ).date()
    noon = _noon_new_york(day)
    return noon if noon <= t else _noon_new_york(day - timedelta(days=1))








############################################################
# window_end
############################################################
#
# The end of the window starting at grid point `start`:
# start + the horizon, except 1d — the next day's noon New
# York time (23 or 25 h later across a DST switch).
#
# Used by:
#   - next_start, window_ending (below)
#   - updown/windows.py — every start written; updown/
#     learn.py — the outcome windows
############################################################

def window_end(start, horizon):
    if horizon != "1d":
        return start + HORIZON_S[horizon]
    return _noon_new_york(datetime.fromtimestamp(start, DAILY_TZ).date() + timedelta(days=1))








############################################################
# next_start
############################################################
#
# The grid point after grid point `start`: where the next
# window of the series begins. That is the window's end for
# every horizon but 4h, whose grid points lie 5 h apart on
# the day New York leaves DST and 3 h on the day it enters
# it — found as the grid point at or before start + 5 h,
# which is the next one in all three cases.
#
# Used by:
#   - window_start, assign (below)
############################################################

def next_start(start, horizon):
    if horizon == "4h":
        return grid_floor(start + 5 * 3600, horizon)
    return window_end(start, horizon)








############################################################
# window_ending
############################################################
#
# The window (start, end) of `horizon` that ended last at or
# before t. The daily one is the noon at or before t and the
# noon before it. Every other is found from its start — the
# grid point one horizon or more before t — because a 4h
# window need not end on a grid point (the one from midnight
# on the day New York leaves DST ends an hour before the
# next begins); on the epoch grids both ways give the same.
#
# Used by:
#   - updown/windows.py — settle_flagged
############################################################

def window_ending(t, horizon):
    if horizon == "1d":
        end = grid_floor(t, horizon)
        return grid_floor(end - 1, horizon), end
    start = grid_floor(t - HORIZON_S[horizon], horizon)
    return start, window_end(start, horizon)








############################################################
# window_start
############################################################
#
# The window start of a market of `horizon` prepared at
# created_ts (unix seconds): the grid point nearest to
# created_ts + LEAD_S (grid_floor). The epoch grids keep the
# plain rounding of the division; the 4h and the daily one
# (LOCAL_GRIDS) compare the two grid points around the
# target.
#
# Used by:
#   - assign, eliminate (below)
############################################################

def window_start(created_ts, horizon):
    if horizon not in LOCAL_GRIDS:
        h = HORIZON_S[horizon]
        return int(round((created_ts + LEAD_S) / h) * h)
    target = created_ts + LEAD_S
    before = grid_floor(target, horizon)
    after = next_start(before, horizon)
    return before if target - before <= after - target else after








############################################################
# parse_slug
############################################################
#
# A catalog slug of the resolver's families → (asset,
# horizon, start) — the window as Polymarket named it
# (truth), or None for any other slug (chain markets have
# none).
#
# Used by:
#   - updown/windows.py — catalog markets win over the rule
############################################################

def parse_slug(slug):
    found = _SLUG.match((slug or "").strip().lower())
    if not found:
        return None
    return found.group(1).upper(), found.group(2), int(found.group(3))








############################################################
# confidence
############################################################
#
# A row's confidence from its method and start flag; 0 for
# rows without an asset.
#
# Used by:
#   - updown/windows.py, updown/learn.py — every row write
############################################################

def confidence(method, ambiguous):
    base = CONFIDENCE.get(method, 0.0)
    return min(base, AMBIGUOUS_CONFIDENCE) if ambiguous and base else base








############################################################
# assign
############################################################
#
# (start, ambiguous) for one account's rows in chain order
# (dicts: condition_id, ts = unix created_ts, fixed = a
# slug's true start or None). The start is ALWAYS
# window_start(ts) — a slug row keeps its truth, and
# nothing is ever moved because of a neighbour. A row is
# flagged ambiguous when
#
#   burst     — a neighbour was created < BURST_S away (a
#               catch-up after an outage: order is random)
#   clash     — it shares a slot with a neighbour (or rounds
#               before its predecessor): one of the two is on
#               the wrong slot and nothing says which — both
#               are flagged
#   gap       — it rounds more than one slot past its
#               predecessor (past next_start of its start: a
#               daily slot across a DST switch is 23 or 25
#               h, two 4h starts 3 or 5 h apart): slots were
#               skipped, it may be a late one
#   off-sched — |ts + LEAD_S − start| > OFF_SCHEDULE_S
#
# DEVIATION from the research's SequenceTracker, which
# moved a clashing creation to prev.start + H: once one
# row sat too late, every on-schedule successor "clashed"
# and inherited the offset — in production the August 2026
# generation launch (accounts back-creating a day of
# windows ~5 min apart) seeded +1/+2-slot offsets that ran
# through each series for weeks (identify_updown then held
# 20% of 15m and 53% of 5m starts consistent with their
# resolution time; plain rounding: 97% / 95%, and 99.8% /
# 100% of its unflagged rows). A flag is local — it
# depends on the row and its two neighbours only — so rows
# written out of order need just their neighbours redone.
# Slug rows are never flagged but count as neighbours. The
# first and last row of `rows` lack one neighbour: callers
# pass context rows and keep only the inner results.
#
# Used by:
#   - updown/windows.py — resequence
############################################################

def assign(rows, horizon):
    starts = [row["fixed"] if row.get("fixed") is not None else window_start(row["ts"], horizon) for row in rows]
    out = {}
    for i, row in enumerate(rows):
        if row.get("fixed") is not None:
            out[row["condition_id"]] = (starts[i], False)
            continue
        ambiguous = abs(row["ts"] + LEAD_S - starts[i]) > OFF_SCHEDULE_S
        if i > 0:
            ambiguous |= (row["ts"] - rows[i - 1]["ts"] < BURST_S or starts[i] <= starts[i - 1]
                          or starts[i] > next_start(starts[i - 1], horizon))
        if i + 1 < len(rows):
            ambiguous |= rows[i + 1]["ts"] - row["ts"] < BURST_S or starts[i + 1] <= starts[i]
        out[row["condition_id"]] = (starts[i], bool(ambiguous))
    return out








############################################################
# eliminate
############################################################
#
# Slot elimination for an unknown account: `batch` = the
# (sender, created_ts) of every crypto-resolver preparation
# around this one. The slot's 5m-grid start says which
# registered series must create a market in it (all 5m;
# 15m on quarter hours; 1h on the hour; 4h on every fourth
# hour of the New York day; 1d at noon New York time —
# grid_floor). If exactly
# one of them is absent and this is the batch's only
# unknown account, it is that series: (asset, horizon),
# else None. A brand-new asset is never "missing", and a
# whole rotated generation leaves several unknowns — both
# fall through to outcome matching. `active` = the series
# (asset, horizon) still running at this time: a series
# Polymarket discontinued is always "missing" and would
# label every new account it — only active series are due
# (default: every registered one).
#
# Used by:
#   - updown/windows.py — classify
############################################################

def eliminate(sender, created_ts, batch, registry, active=None):
    near = [(s, t) for s, t in batch if abs(t - created_ts) <= BATCH_S]
    unknown = {s for s, _ in near if s not in registry}
    if unknown != {sender}:
        return None
    slot = window_start(created_ts, "5m")
    series = set(registry.values()) if active is None else set(active)
    due = {v for v in series if grid_floor(slot, v[1]) == slot}
    present = {registry[s] for s, _ in near if s in registry}
    missing = due - present
    return missing.pop() if len(missing) == 1 else None








############################################################
# horizon_from_cadence
############################################################
#
# An unknown account's horizon from the timestamps of its
# consecutive creations: each gap is matched to the nearest
# horizon (within ±CADENCE_TOL_S); the majority wins once at
# least `need` gaps agree. None until then.
#
# Used by:
#   - updown/windows.py (need=2: ≥ 3 creations), learn_account,
#     updown/learn.py — learn_one
############################################################

def horizon_from_cadence(timestamps, need=2):
    ts = sorted(timestamps)
    votes = {}
    for a, b in zip(ts, ts[1:]):
        gap = b - a
        for name, h in HORIZON_S.items():
            if abs(gap - h) <= CADENCE_TOL_S:
                votes[name] = votes.get(name, 0) + 1
    if not votes:
        return None
    name = max(votes, key=votes.get)
    return name if votes[name] >= need else None








############################################################
# move_eps
############################################################
#
# ε of one window: the chance the Binance proxy and the
# resolving feed disagree, by the size of the move in bp,
# for the proxy's timing ("offset" or "plain").
#
# Used by:
#   - asset_from_outcomes (below), updown/learn.py — guard
############################################################

def move_eps(move_bp, timing="offset"):
    table = MOVE_EPS[timing]
    return next((x for edge, x in zip(MOVE_BINS_BP, table) if move_bp < edge), table[-1])








############################################################
# asset_from_outcomes
############################################################
#
# An account's asset from its resolved windows [(start,
# end, up)] and a Binance proxy proxy(candidate, start, end)
# → (up 1/0, |move| in bp[, timing]) or None. Per candidate
# the log-likelihood Σ log(1 − ε) on agreement, log ε on
# disagreement, ε from the candidate's move size and proxy
# timing (MOVE_EPS; default "offset"), over the
# windows every candidate has a proxy for (candidates
# covering < 90% of the windows are dropped). Returns (best,
# margin in nats, windows used) or None; declare at margin
# ≥ MARGIN_NATS.
#
# Used by:
#   - learn_account (below)
############################################################

def asset_from_outcomes(windows, candidates, proxy):
    table = {c: [proxy(c, s, e) for s, e, _ in windows] for c in candidates}
    table = {c: v for c, v in table.items() if sum(p is not None for p in v) >= 0.9 * len(windows)}
    if len(table) < 2:
        return None
    common = [i for i in range(len(windows)) if all(v[i] is not None for v in table.values())]
    if len(common) < 3:
        return None
    ll = {}
    for c, v in table.items():
        total = 0.0
        for i in common:
            up, move, *timing = v[i]
            e = move_eps(move, *timing)
            total += math.log(1 - e) if up == windows[i][2] else math.log(e)
        ll[c] = total
    ranked = sorted(ll, key=ll.get, reverse=True)
    return ranked[0], ll[ranked[0]] - ll[ranked[1]], len(common)








############################################################
# learn_account
############################################################
#
# Registry maintenance for an unknown account: (asset,
# horizon, margin, windows) once its creation cadence gives
# the horizon (3 agreeing gaps) and its resolved outcomes
# give the asset with margin ≥ MARGIN_NATS, else None.
#
# Used by:
#   - updown/learn.py — learn_one
############################################################

def learn_account(timestamps, outcomes, candidates, proxy):
    horizon = horizon_from_cadence(timestamps, need=3)
    if horizon is None or not outcomes:
        return None
    m = asset_from_outcomes(outcomes, candidates, proxy)
    if not m or m[1] < MARGIN_NATS:
        return None
    return m[0], horizon, m[1], m[2]
