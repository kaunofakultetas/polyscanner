############################################################
#  [*] identify — asset, horizon and window of a crypto
#      "Up or Down" market from on-chain facts alone
#
#  Polymarket's crypto resolver (oracle 0x58e1745b…) puts no
#  text on chain: ConditionPreparation carries only a random
#  32-byte questionId. What does identify a market (study:
#  research/updown_identify, FINDINGS):
#
#    1. registry — every (asset, horizon) series is prepared
#       AND resolved by ONE dedicated ERC-4337 smart account:
#       the `sender` of the EntryPoint UserOperationEvent that
#       follows the ConditionPreparation in its transaction
#       (user_op_sender). sender → (asset, horizon) through
#       REGISTRY. Accounts rotate (all of them did in August
#       2026), so the registry is data that must be kept up
#       to date (learn_account) — see REGISTRY below.
#    2. lead — markets are prepared LEAD_S ≈ 23 h 54 min
#       before their window opens: start = the horizon grid
#       point nearest created_ts + LEAD_S (window_start).
#       SequenceTracker flags the ~0.3% prepared off schedule
#       (catch-up bursts after an outage), whose start is
#       ambiguous between neighbouring slots.
#    3. fallbacks for an account NOT in the registry:
#         slot    — the markets of one window slot are all
#                   prepared within seconds: when exactly one
#                   registered series is missing from the
#                   batch and exactly one account in it is
#                   unknown, that account is the missing series
#                   (eliminate) — a single rotated account is
#                   identified at its first creation
#         horizon — from the account's creation (or
#                   resolution) cadence: consecutive markets
#                   are exactly H apart (horizon_from_cadence)
#         asset   — from its resolved outcomes against the
#                   Binance 1m proxy of each candidate
#                   (asset_from_outcomes; 100% of held-out
#                   runs at ln 1000, after a median 18-22 5m
#                   windows). NOT from a single market's live
#                   price path: asset_from_prices is right only
#                   41% after 60 s, 74% at a 5m window's end
#       A labelled account goes into the registry
#       (learn_account); from then on method 1 applies.
#    4. live — a flagged start is settled from the market's
#       first fills (resolve_start: the candidate window whose
#       predicted price path fits best; 87% after 60 s).
#
#  Held-out (TEST windows 2026-04-22 → 05-05, 37,288 markets,
#  registry and lead from TRAIN): asset + horizon 100%, exact
#  window 99.81% (100% of the 99.70% unflagged) — at creation,
#  ~23.9 h before the window opens (14_validate_identify.py).
#
#  identify() returns an Identification (asset, horizon,
#  start, end, confidence, method) or None. Pure standard
#  library (math only), so it ports into production as is;
#  Binance data comes in as callables so any feed fits.
############################################################


import math
from collections import namedtuple

CRYPTO_ORACLE = "0x58e1745bedda7312c4cddb72618923da1b90efde"
ENTRY_POINT = "0x4337084d9e255ff0702461cf8895ce9e3b5ff108"

# CTF ConditionPreparation and EntryPoint UserOperationEvent
TOPIC_PREP = "0xab3760c3bd2bb38b5bcf54dc79802ed67338b4cf29f3054ded67ed24661e4177"
TOPIC_USER_OP = "0x49628fd1471006c1482da88028e9ce4dbb080b815c9b0344d39e5a8e6ec1419f"

HORIZON_S = {"5m": 300, "15m": 900, "4h": 14400}

# preparation → window start: the TRAIN median (2026-04-10 →
# 04-21); 99% of preparations within [−60, +65] s of it
LEAD_S = 86_064

# two creations of one account closer than this are a
# catch-up burst (their order is random)
BURST_S = 60

# slot elimination: preparations this close belong to one
# slot's batch (a slot's markets land within 1-2 blocks)
BATCH_S = 30

# cadence: a creation gap within this of H votes for H
CADENCE_TOL_S = 90

# outcome matching: ε per move bin (bp) [0, 0.5), [0.5, 1),
# [1, 2), [2, 5), [5, 10), ≥ 10 — tiny moves are coin flips
# between Binance and the resolving feed (the TRAIN fit of
# 11_outcome_match.py, results/outcome_eps.csv)
MOVE_BINS_BP = [0.5, 1, 2, 5, 10]
MOVE_EPS = [0.40, 0.19, 0.10, 0.012, 0.002, 0.002]

# price paths: settlement lag (s) of the fills behind
# Binance (the TRAIN choice of 12_comovement.py)
LAG_S = 4

# the series accounts: sender → (asset, horizon), as of the
# chain head 2026-09-28. First the 21 accounts of the
# catalog overlap (slug truth, 2026-04-10 → 05-04; they
# created every market until 2026-08-15 12:00 UTC and were
# retired), then the 35 of the August generations, labelled
# on chain by outcome matching (13_census.py; margins 94-710
# nats, every generation × horizon one account per asset;
# results/registry_full.csv holds the evidence). Production
# keeps this as a table that learn_account extends.
REGISTRY = {
    "0x31bba258097a957c9a432303ba71c7db5a39bb7a": ("BTC", "5m"),
    "0x3364ac329bc1b2406176ffe938116d4e89859a8d": ("ETH", "5m"),
    "0xca5ed0f52ec291d612e3dafbc26fa42c250d8e1c": ("SOL", "5m"),
    "0x0e0c45531d9a2edbe1aec687f48423772186a39c": ("XRP", "5m"),
    "0x9c672ad4e1808a269b7aa35f1dc78332a00a6a26": ("DOGE", "5m"),
    "0xa1a023963104d4815b7983bb3f3444cb90c50af9": ("BNB", "5m"),
    "0x92e0fba001ff206402e5ff376dc6719061fe2e2c": ("HYPE", "5m"),
    "0xe01e9668062a225cb1ea7d6e52f890cacf5e3d7d": ("BTC", "15m"),
    "0x12a410014270f03488e6a43cab6243f01ff222c0": ("ETH", "15m"),
    "0xf33a972e95121c505323ee10e038e8d0e33e4ea1": ("SOL", "15m"),
    "0x4b3a91beecf810763e2ba779544db9173990fa9f": ("XRP", "15m"),
    "0xd695357c8e18123f82b2e61750939e6f725cd497": ("DOGE", "15m"),
    "0x9e91ff43407648a73231d60dfc87dc61621ed11f": ("BNB", "15m"),
    "0xdd6c2c038a12aa8e9e2c28ecb0db87887d7b5088": ("HYPE", "15m"),
    "0x5f998e9fd0cfa4ea906cf2e8ab42914ffb4d0057": ("BTC", "4h"),
    "0xe702a88c7fce518048882482b9ccb262dac25109": ("ETH", "4h"),
    "0xcf113902a88abc067e959e5a8631c73ecbae82f3": ("SOL", "4h"),
    "0xcd13d6a186b88a4251260c17c0589aad46dfa47e": ("XRP", "4h"),
    "0xa05c3136d05421f1f8660294314212a022ed940d": ("DOGE", "4h"),
    "0x9ad3c6ea268e4559e5b3ed5145f7c5002e5e60a3": ("BNB", "4h"),
    "0xf74d0d47a247145d6133f315a2fc547a309e4bdb": ("HYPE", "4h"),
    # seen 2026-08-06 → 2026-09-27 (chain outcome match)
    "0x3512c1267699bc033236fb7869a9514c484e1405": ("ZEC", "15m"),
    "0xa6f62772910bcca49ed4c5808d2d30c75e8e33b6": ("ZEC", "4h"),
    # seen 2026-08-06 → 2026-08-15 (chain outcome match)
    "0x96b9af8c69b0095985697c88e07ef4f8d9642ce0": ("ZEC", "5m"),
    "0xe14beb1b764ddeb5741c93e82927485d0fb644b6": ("ZEC", "15m"),
    "0xba7d23e4f5c6b24cb270682b5693e4172bb3e264": ("ZEC", "4h"),
    # seen 2026-08-06 → 2026-09-01 (chain outcome match)
    "0xa39d613323fafbbc6b4441e44120c3823a518d6d": ("ZEC", "5m"),
    # seen 2026-08-07 → 2026-09-01 (chain outcome match)
    "0x7f9ace7e35c7002483ef632130768af5b4971338": ("BNB", "5m"),
    "0x3606827667bcea86d8d5629700157f331a73cc57": ("BTC", "5m"),
    "0x8c6660e17d382e7a8b6cbaacc0f6b24bed48d338": ("DOGE", "5m"),
    "0x199bca23f3235d7b600b78fe835007f3bd321704": ("ETH", "5m"),
    "0xd81945761918e860c33468b8ff3dfe82d0cb6030": ("HYPE", "5m"),
    "0x5ea5b035125649e52ef9b2b229ed4726e3124da2": ("SOL", "5m"),
    "0xa7c95ace857e109f512c0b90bb4aec268d37b3ea": ("XRP", "5m"),
    # seen 2026-08-07 → 2026-09-27 (chain outcome match)
    "0xcb6fe0dd3a32f5de8f9c65d90b3965e7fa8870b7": ("BNB", "15m"),
    "0xb1d0e84348303646df24efb13e8f40cc685ba1df": ("BTC", "15m"),
    "0x3763e7ecb716a7e5bf395fcda836a7eb91ed3f24": ("DOGE", "15m"),
    "0x611a339677adbaca6dfd1b94a169ad54cf6fe34d": ("ETH", "15m"),
    "0x371b7a1ee7bbcbf605074fad4dd3ed313a8d66e1": ("HYPE", "15m"),
    "0x0677f83d634eec052e4f1a20cce9829e199bac4c": ("SOL", "15m"),
    "0x4922278838b3c5a8b8411252d4f2b5564c74514e": ("XRP", "15m"),
    "0xf117149e2c15d611cd94de03749f0e01571b1d7c": ("BNB", "4h"),
    "0x2a48577f3a3a507e9cc868d3343ecbec8c7e4f0d": ("BTC", "4h"),
    "0xeff9598247d190a2a26b208fa97dbb8b91bde9c3": ("DOGE", "4h"),
    "0x128ac7568ca7c3a3de6fd97c5a36ea9a8eda7b1d": ("ETH", "4h"),
    "0x4b131a4823aacd250b9d08c7dc37db80f8b6df92": ("HYPE", "4h"),
    "0x0f2914db8f24e8f85f5efb07626a9caae7275155": ("SOL", "4h"),
    "0x22ef5053513491a7f9029461168aa73100766485": ("XRP", "4h"),
    # seen 2026-08-14 → 2026-09-27 (chain outcome match)
    "0x0bbb7fe5a86cc6e824c1457b6bb9d2b066a42559": ("BNB", "5m"),
    "0xd5cb79fb5ada0468734268fb62c1c92dabbacb88": ("BTC", "5m"),
    "0x20578f75721f7c9c14202911af67852766d643ef": ("DOGE", "5m"),
    "0x472c7b76e055cbdf1ee5f88324ab684aadecc5ca": ("ETH", "5m"),
    "0x16749e85f86fcb00a3a2bfcbdecdc7e7d699084e": ("HYPE", "5m"),
    "0x04c8c7bf2888ab1bc236c9d339cb3018773f27bc": ("SOL", "5m"),
    "0xed46c67cb6f8d9f5d0eb1ac7dae282393edc9c19": ("XRP", "5m"),
    "0x4deee71c759f12649c38da5173976ba5b1404191": ("ZEC", "5m"),
}

Identification = namedtuple("Identification", "asset horizon start end confidence method")








############################################################
# user_op_sender
############################################################
#
# The smart account that prepared a condition: among the
# logs of the preparation's transaction (receipt logs, or a
# getLogs answer over the block that includes the
# EntryPoint's UserOperationEvents), the first
# UserOperationEvent after the ConditionPreparation —
# EntryPoint executes a bundle's ops in order and emits each
# op's event right after its calls (verified on 1- to 3-op
# bundles). topic2 = sender. None when the transaction has
# no userOp event (not a 4337 creation).
#
# Used by:
#   - production discovery, per crypto-resolver preparation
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
# window_start
############################################################
#
# The window start of a market of `horizon` prepared at
# created_ts: the nearest horizon grid point to created_ts +
# LEAD_S (every grid is aligned to the epoch: 5m/15m on
# their own grid, 4h on 00/04/…/20 UTC).
#
# Used by:
#   - identify, eliminate, SequenceTracker (below)
############################################################

def window_start(created_ts, horizon):
    h = HORIZON_S[horizon]
    return int(round((created_ts + LEAD_S) / h) * h)








############################################################
# SequenceTracker
############################################################
#
# Per-account start assignment with the ambiguity flags of
# 05_creation_rule.repair_starts. An account prepares one
# market per slot, so:
#
#   burst — two of its creations within BURST_S: a catch-up
#           after an outage; their order is random, so both
#           keep window_start() and are flagged ambiguous
#   clash — a creation (outside a burst) that rounds onto
#           the previous start: prepared early → next slot,
#           flagged
#   gap   — a creation that rounds more than one slot past
#           the previous start: slots were skipped, it may
#           be a late one → flagged
#
# add() returns (start, ambiguous, updates) where updates =
# {condition_id: (start, ambiguous)} re-flags the previous
# market when this creation turns out to be its burst mate.
# Held-out: 100% of unflagged starts correct, 0.30% flagged.
#
# Used by:
#   - production discovery (one tracker per process)
#   - 14_validate_identify.py
############################################################

class SequenceTracker:

    def __init__(self):
        self.last = {}






    ############################################################
    # SequenceTracker.add
    ############################################################

    def add(self, sender, horizon, condition_id, created_ts):
        h = HORIZON_S[horizon]
        r = window_start(created_ts, horizon)
        prev = self.last.get(sender)
        updates = {}
        burst = prev is not None and created_ts - prev[2] < BURST_S
        if burst:
            updates[prev[0]] = (prev[1], True)
        clash = not burst and prev is not None and r <= prev[1]
        if clash:
            r = prev[1] + h
        gap = prev is not None and r > prev[1] + h
        self.last[sender] = (condition_id, r, created_ts)
        return r, burst or clash or gap, updates








############################################################
# resolve_start
############################################################
#
# The tie-break for a flagged (ambiguous) start: a market's
# price sits at ~0.5 before its window, follows that window's
# fair value while it runs, and sits at the settled 0/1
# after it. So each candidate start s predicts the whole
# price path, and the candidate whose path explains the
# market's maker fills before `now` best wins:
#
#   π_s(t) = 0.5                          t < s
#          = FV_s(t − LAG_S)              s ≤ t < s + H
#          = 1 if Binance ended ≥ opened  t ≥ s + H (else 0)
#
# fills = [(ts, p_up)], price / sigma as in asset_from_prices,
# `asset` = the account's asset. Returns (start, ratio of the
# runner-up's to the winner's squared error) or None while no
# fill has arrived. Held-out on the 135 flagged catalog
# markets on the tape (16_burst_tiebreak.py): right for 70%
# / 87% / 91% of them 30 / 60 / 120 s into their window
# (the flagged guess itself: 64%). Worse than window_start
# for UNFLAGGED markets (83% at 120 s) — use it only on
# flagged ones.
#
# Used by:
#   - production: the FV service, for flagged markets
#   - 16_burst_tiebreak.py
############################################################

def resolve_start(fills, starts, horizon, asset, price, sigma, now):
    h = HORIZON_S[horizon]
    seen = [(ts, p) for ts, p in fills if ts < now]
    if not seen:
        return None
    err = {}
    for s in starts:
        p0, sg = price(asset, s), sigma(asset, s)
        if not p0 or not sg:
            continue
        p1 = price(asset, s + h) if s + h <= now else None
        settled = None if p1 is None else (1.0 if p1 >= p0 else 0.0)
        e = 0.0
        for ts, p in seen:
            if ts < s:
                pred = 0.5
            elif ts < s + h:
                px = price(asset, int(ts) + 1 - LAG_S)
                pred = fair_value(math.log(px / p0), sg, s + h - ts) if px else 0.5
            else:
                pred = settled if settled is not None else 0.5
            e += (p - pred) ** 2
        err[s] = e
    if len(err) < 2:
        return None
    ranked = sorted(err, key=err.get)
    return ranked[0], err[ranked[1]] / max(err[ranked[0]], 1e-9)








############################################################
# eliminate
############################################################
#
# Slot elimination for an unknown account: `batch` = the
# (sender, created_ts) of every crypto-resolver preparation
# within BATCH_S of this one. The slot's 5m-grid start says
# which registered series must create a market in it (all
# 5m; 15m on quarter hours; 4h on 00/04/…/20 UTC). If
# exactly one of them is absent and this is the batch's only
# unknown account, it is that series: (asset, horizon), else
# None. A brand-new asset is never "missing", and a whole
# rotated generation leaves several unknowns — both fall
# through to the cadence / outcome methods.
#
# Used by:
#   - identify (below)
############################################################

def eliminate(sender, created_ts, batch, registry):
    near = [(s, t) for s, t in batch if abs(t - created_ts) <= BATCH_S]
    unknown = {s for s, _ in near if s not in registry}
    if unknown != {sender}:
        return None
    slot = window_start(created_ts, "5m")
    due = {v for v in registry.values() if slot % HORIZON_S[v[1]] == 0}
    present = {registry[s] for s, _ in near if s in registry}
    missing = due - present
    return missing.pop() if len(missing) == 1 else None








############################################################
# horizon_from_cadence
############################################################
#
# An unknown account's horizon from the timestamps of its
# consecutive creations (or resolutions): each gap is matched
# to the nearest horizon (within ±CADENCE_TOL_S); the
# majority wins once at least `need` gaps agree. None until
# then.
#
# Used by:
#   - identify, learn_account (below)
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
# asset_from_outcomes
############################################################
#
# An account's asset from its resolved windows [(start,
# end, up)] and a Binance proxy proxy(candidate, start, end)
# → (up 1/0, |move| in bp) or None — 1m klines: the open of
# the start minute vs the close of the last minute. Per
# candidate the log-likelihood Σ log(1 − ε) on agreement,
# log ε on disagreement, with ε from the candidate's move
# size (MOVE_EPS), over the windows every candidate
# has a proxy for. Returns (best, margin in nats, windows
# used) or None; declare at margin ≥ ln 1000.
#
# Used by:
#   - identify, learn_account (below)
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
            up, move = v[i]
            e = next((x for edge, x in zip(MOVE_BINS_BP, MOVE_EPS) if move < edge), MOVE_EPS[-1])
            total += math.log(1 - e) if up == windows[i][2] else math.log(e)
        ll[c] = total
    ranked = sorted(ll, key=ll.get, reverse=True)
    return ranked[0], ll[ranked[0]] - ll[ranked[1]], len(common)








############################################################
# fair_value
############################################################
#
# The crypto_updown diffusion P(Up) = Φ(r / √(k²σ²·t_rem +
# s²)), Φ via math.erf.
#
# Used by:
#   - resolve_start (above), asset_from_prices (below)
############################################################

def fair_value(r, sigma, t_rem, k=0.85, noise=0.8e-4):
    sd = math.sqrt((k * sigma) ** 2 * max(t_rem, 0) + noise ** 2)
    return 0.5 * (1 + math.erf(r / max(sd, 1e-12) / math.sqrt(2)))








############################################################
# asset_from_prices
############################################################
#
# Live, WEAK: which candidate's fair value the market's
# price path follows. fills = [(ts, p_up)] maker fills in
# [start, now); price(candidate, t) = the last Binance trade
# price strictly before second t; sigma(candidate, t) = σ per
# √s (trailing 1h realized volatility of 1m returns). Per
# second with fills, the mean p_up is compared with each
# candidate's FV at (second − LAG_S); the score is the
# variance of the difference (the "centered" statistic of
# 12_comovement.py — the market's persistent offset from the
# model is not evidence). Returns (best, ratio second-best /
# best, seconds used) or None. Held-out single-market
# accuracy: 41% after 60 s, 74% at the end of a 5m window —
# too weak to serve a fair value on; kept for monitoring
# (e.g. flag a registry account whose markets stop following
# its asset).
#
# Used by:
#   - nothing in the identify() path at the moment
#   - 14_validate_identify.py (its held-out accuracy)
############################################################

def asset_from_prices(fills, start, end, candidates, price, sigma):
    per_second = {}
    for ts, p in fills:
        if start <= ts < end:
            per_second.setdefault(int(ts), []).append(p)
    if len(per_second) < 2:
        return None
    score = {}
    for c in candidates:
        p0, sg = price(c, start), sigma(c, start)
        if not p0 or not sg:
            continue
        diffs = []
        for sec, ps in per_second.items():
            px = price(c, sec + 1 - LAG_S)
            if px:
                diffs.append(sum(ps) / len(ps) - fair_value(math.log(px / p0), sg, end - sec))
        if len(diffs) >= 2:
            mean = sum(diffs) / len(diffs)
            score[c] = sum((d - mean) ** 2 for d in diffs) / len(diffs) + 1e-6
    if len(score) < 2:
        return None
    ranked = sorted(score, key=score.get)
    return ranked[0], score[ranked[1]] / score[ranked[0]], len(per_second)








############################################################
# identify
############################################################
#
# One market at time `now` → Identification or None.
#
#   created_ts  block timestamp of its ConditionPreparation
#   sender      user_op_sender() of that preparation
#   registry    sender → (asset, horizon); REGISTRY default
#   start       optional (start, ambiguous) from the
#               SequenceTracker (default: window_start,
#               unflagged)
#   batch       optional: (sender, created_ts) of the other
#               preparations of the same moment (elimination)
#   history     optional: created_ts of the sender's other
#               markets (cadence → horizon when unknown)
#   outcomes    optional: the sender's resolved windows
#               [(start, end, up)] + proxy(candidate, s, e)
#               → (up, move bp) and candidates
#   fills, price, sigma, now — optional live data: settles an
#               ambiguous start (resolve_start over start − 3H
#               … start + H)
#
# Methods in order: registry (held-out 2026-04-22 → 05-05:
# 100% of 37,288 series, windows 100% where unflagged),
# slot_elimination (99.97-100%), outcome_match (100% of
# declared runs). confidence = the method's held-out
# accuracy; an ambiguous start caps it at 0.4 (0.9 once
# resolve_start has seen the market trade). The price
# path is NOT used to guess the asset: a single market's
# co-movement is right only 41% after 60 s (12_comovement,
# asset_from_prices) — an unknown account without resolved
# outcomes returns None.
#
# Used by:
#   - production: discovery (at creation) and the FV service
#   - 14_validate_identify.py
############################################################

def identify(created_ts, sender, registry=None, start=None, batch=None, history=None, outcomes=None,
             proxy=None, candidates=None, fills=None, price=None, sigma=None, now=None):
    registry = REGISTRY if registry is None else registry
    sender = (sender or "").lower()

    def window(asset, horizon, confidence):
        s, ambiguous = (window_start(created_ts, horizon), False) if start is None else start
        if not ambiguous:
            return s, s + HORIZON_S[horizon], confidence
        if fills and price and sigma and now is not None:
            h = HORIZON_S[horizon]
            best = resolve_start(fills, [s + j * h for j in (-3, -2, -1, 0, 1)], horizon, asset, price, sigma, now)
            if best:
                return best[0], best[0] + h, 0.9
        return s, s + HORIZON_S[horizon], 0.4


    # STEP 1: a known series account — everything at creation
    # =======================================================
    if sender in registry:
        asset, horizon = registry[sender]
        return Identification(asset, horizon, *window(asset, horizon, 0.9999), "registry")


    # STEP 2: unknown account — slot elimination at creation
    # ======================================================
    if batch:
        series = eliminate(sender, created_ts, batch, registry)
        if series:
            return Identification(series[0], series[1], *window(series[0], series[1], 0.999), "slot_elimination")


    # STEP 3: the horizon from the account's cadence, the
    # asset from its resolved outcomes
    # ===================================================
    horizon = horizon_from_cadence((history or []) + [created_ts])
    if horizon is None or not (outcomes and proxy and candidates):
        return None
    m = asset_from_outcomes(outcomes, candidates, proxy)
    if m and m[1] >= math.log(1000):
        return Identification(m[0], horizon, *window(m[0], horizon, 0.998), "outcome_match")
    return None








############################################################
# learn_account
############################################################
#
# Registry maintenance for an unknown account: (asset,
# horizon, margin) once its creation or resolution cadence
# gives the horizon and its resolved outcomes give the asset
# with margin ≥ ln 1000, else None. Production stores the
# result as a new registry row (with the evidence) and every
# later market of the account is then identified at
# creation.
#
# Used by:
#   - production: a periodic job over unregistered accounts
#   - 14_validate_identify.py
############################################################

def learn_account(timestamps, outcomes, candidates, proxy):
    horizon = horizon_from_cadence(timestamps, need=3)
    if horizon is None or not outcomes:
        return None
    m = asset_from_outcomes(outcomes, candidates, proxy)
    if not m or m[1] < math.log(1000):
        return None
    return m[0], horizon, m[1]
