############################################################
#  [*] Models — Polymarket catalog, trades, ingestion state
#
#  Three layers in one TimescaleDB database:
#
#    catalog   — Event, Market, MarketToken, MarketResolution,
#                Wallet (plain relational tables). Seeded from
#                markets.parquet, extended live by on-chain
#                market discovery (ingest/discovery.py) —
#                Gamma's API is unreachable from this network.
#    trades    — Trade: the `trades` hypertable, one row per
#                OrderFilled event. History before the V1→V2
#                exchange switch is the parquet tape; from
#                CUTOVER_BLOCK on, rows are decoded from chain
#                by ingest/fills.py (source=1).
#    ingestion — ScanSegment (resumable block ranges for the
#                backfill and the live tail).
#
#  uint256 chain ids ride in DecimalField(max_digits=78) —
#  they overflow every integer type.
############################################################


from django.contrib.postgres.indexes import GinIndex
from django.db import models

# A V3 condition id as the catalog writes it (ingest/
# v3_ids.py): 0x, the kind byte, the 16-byte key, then
# fourteen zero bytes for a binary market and for a parlay,
# or a group's count of questions, ten zero bytes and the
# question's index — and the zero byte that pads 31 to 32
V3_CONDITION_PATTERN = "^0x(01[0-9a-f]{32}0{28}|02[0-9a-f]{36}0{20}[0-9a-f]{4}|03[0-9a-f]{32}0{28})00$"








############################################################
# Event
############################################################
#
# One event: the question group its markets belong to (an
# election, a match, a neg-risk "who will win" set). Three
# kinds of rows share the table:
#
#   Gamma events    — seeded from markets.parquet: the Gamma
#                     event id (polymarket_id), slug and
#                     title. Never updated since: the Gamma
#                     API is unreachable from this network.
#   neg-risk groups — found on chain by ingest/discovery.py:
#                     neg_risk_market_id is the NegRisk group
#                     id; the title and the Gamma event id
#                     come from the group's MarketPrepared
#                     text. Whichever arrives first, the group
#                     or one of its questions, creates the
#                     row, so a group prepared before the
#                     scanned range stays untitled (title
#                     NULL).
#   V3 groups       — found on chain by ingest/
#                     discovery_v3.py: neg_risk_market_id is
#                     the group's request id (ingest/
#                     v3_ids.py — no hash, so it cannot meet a
#                     NegRisk id). The chain has words for
#                     each question and none for the group:
#                     the row stays untitled.
#
# A Gamma event whose markets are neg-risk carries its group
# id as well, so a question added to an old group later
# joins it. Each of the three keys is unique where it is
# set. What is not known is NULL, never an empty string —
# a CHECK refuses the empty title (polyscanner 0015).
#
# Used by:
#   - ingest/discovery.py — the writer, for ingest/
#     discovery_v3.py's groups too (the Gamma rows came from
#     the markets.parquet seed, loaded once)
#   - Market.event — FK parent
#   - the market API (the title), analytics/skill.py and
#     analytics/scores.py (event clusters), research's
#     common/export_v2.py
############################################################

class Event(models.Model):
    polymarket_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    neg_risk_market_id = models.CharField(max_length=66, unique=True, null=True, blank=True)
    slug = models.SlugField(max_length=255, unique=True, null=True, blank=True)
    title = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=~models.Q(title=""), name="event_title_not_empty")]


    def __str__(self):
        return self.title or self.polymarket_id or self.neg_risk_market_id or f"event {self.pk}"








############################################################
# Market
############################################################
#
# One tradable condition, keyed by condition_id. Two
# sources fill it (the `source` column):
#
#   gamma — markets.parquet: slug, event, gamma_id (the Gamma
#           market id), outcomes and the closed flag
#   chain — ingest/discovery.py: question_id, oracle,
#           created_block, the question text parsed from the
#           oracle's ancillary data (question/description)
#           and, for a neg-risk question, its group's event
#
# plus a third that fills nothing: tape — a stub for a
# market the tape traded that neither source holds
# (migration 0014), only its condition id known. A market
# known to both keeps its Gamma fields; discovery only
# fills the chain columns in — and fills a stub wholly,
# making it a chain row. A field neither source knows is
# NULL, never an empty string (a CHECK refuses those,
# polyscanner 0015); the outcome names live on the
# market's MarketToken rows. closed = trading has
# ended: every chain resolution sets it, on Gamma rows too,
# so a resolved market is always closed — the only rows
# closed without a resolution are Gamma markets the catalog
# saw closed and the chain never resolved.
#
# Used by:
#   - ingest/discovery.py — the writer
#   - MarketToken, MarketResolution — FK parent
############################################################

class Market(models.Model):
    SOURCES = [("gamma", "Gamma API / markets.parquet"), ("chain", "On-chain discovery"),
               ("tape", "Traded on the tape, in neither catalog source")]

    event = models.ForeignKey(Event, related_name="markets", on_delete=models.CASCADE, null=True, blank=True)
    condition_id = models.CharField(max_length=66, unique=True, db_index=True)
    gamma_id = models.CharField(max_length=32, null=True, blank=True)
    slug = models.SlugField(max_length=255, null=True, blank=True, db_index=False)
    question = models.TextField(null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    closed = models.BooleanField(default=False, db_index=True)
    neg_risk = models.BooleanField(default=False)
    question_id = models.CharField(max_length=66, null=True, blank=True)
    oracle = models.CharField(max_length=42, null=True, blank=True)
    created_block = models.BigIntegerField(null=True, blank=True)
    source = models.CharField(max_length=16, choices=SOURCES, default="gamma")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # Trigram GIN: the API's substring search (question
        # ILIKE '%…%') without scanning 1M questions (pg_trgm,
        # migration 0008)
        indexes = [GinIndex(fields=["question"], opclasses=["gin_trgm_ops"], name="market_question_trgm")]
        constraints = [
            models.CheckConstraint(condition=models.Q(source__in=["gamma", "chain", "tape"]),
                                   name="market_source_valid"),
            models.CheckConstraint(condition=~models.Q(slug="") & ~models.Q(question="") & ~models.Q(description="")
                                   & ~models.Q(question_id="") & ~models.Q(oracle="") & ~models.Q(gamma_id=""),
                                   name="market_texts_not_empty"),
        ]


    def __str__(self):
        return self.question or self.condition_id








############################################################
# MarketToken
############################################################
#
# ERC-1155 position id → market + outcome: the join between
# chain rows (token_id) and the catalog. outcome_index 0 is
# the CTF index set 1 (token1 / answer1, usually "Yes"),
# outcome_index 1 is index set 2 (token2). The outcome
# labels are the market's outcome names — one token per
# (market, outcome_index), the unique key whose index also
# serves the market FK. A market made in the 2026 contract
# generation (V3) has its two V3 positions here, outcome 0
# first; a CTF market moved over to V3 keeps its CTF
# positions here and gets its V3 ones as TokenAlias rows.
#
# Used by:
#   - ingest/discovery.py, ingest/discovery_v3.py — inserts
#   - ingest/fills.py — attributes every decoded fill
############################################################

class MarketToken(models.Model):
    token_id = models.DecimalField(max_digits=78, decimal_places=0, unique=True)  # uint256
    market = models.ForeignKey(Market, related_name="tokens", on_delete=models.CASCADE, db_index=False)
    outcome = models.CharField(max_length=255)
    outcome_index = models.SmallIntegerField()  # 0 = token1, 1 = token2

    class Meta:
        constraints = [models.UniqueConstraint(fields=["market", "outcome_index"],
                                               name="markettoken_market_outcome_uniq")]


    def __str__(self):
        return f"{self.token_id} = {self.outcome}"








############################################################
# TokenAlias
############################################################
#
# A second token id of a market's outcome. The market's own
# tokens are its MarketToken rows; this holds the V3
# positions of a CTF market that was moved over to the 2026
# contract generation (MigrationConditionRegistered): the
# same market and the same two outcomes, tradable under two
# more ids on the V3 exchange. A fill on either id is a fill
# of that market — attribution reads both tables, everything
# that lists a market's tokens reads MarketToken alone.
#
# Used by:
#   - ingest/discovery_v3.py — inserts
#   - ingest/fills.py — attributes every decoded fill
#   - analytics/repair.py, ops check_references — the same
#     join, for late attributions and for the orphan count
############################################################

class TokenAlias(models.Model):
    token_id = models.DecimalField(max_digits=78, decimal_places=0, primary_key=True)  # uint256
    market = models.ForeignKey(Market, related_name="token_aliases", on_delete=models.CASCADE)
    outcome_index = models.SmallIntegerField()  # 0 = token1, 1 = token2

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(outcome_index__in=[0, 1]),
                                              name="tokenalias_outcome_valid")]


    def __str__(self):
        return f"{self.token_id} = outcome {self.outcome_index} of market {self.market_id}"








############################################################
# V3Condition
############################################################
#
# What the chain has said about one condition of the 2026
# contract generation (ingest/v3_ids.py tells the id and its
# three kinds). Its facts come from different contracts in
# different blocks — the request that makes it, a question's
# text, a CTF condition's registration, the price reporter's
# two prices, the resolution — and the backfill reads those
# blocks in no particular order. So each fact is kept here
# as it arrives, and the catalog is written from the row
# whenever enough of it is known:
#
#   reporter set, ctf_condition_id NULL
#       a market made in V3 — a binary one or one question
#       of a group: the catalog row is the Market with this
#       condition_id, its tokens are MarketToken rows, its
#       resolution is written from the payouts here
#   ctf_condition_id set
#       a CTF market moved over (a binary one, or a question
#       of a neg-risk group): the catalog row is the Market
#       with THAT condition id, the V3 tokens are its
#       TokenAlias rows; its resolution comes from the CTF
#   legs set
#       a parlay: the positions it was put together from, as
#       decimal token ids in the chain's order. Nothing asks
#       an oracle about it and it has no market yet — its
#       fills stay without one
#   none of them yet
#       a resolution or a price that arrived before the
#       condition's origin — kept until the origin does
#
# A price market ("Up or Down") carries its question in the
# three window columns, read from the call that made it (the
# only place the chain has them, ingest/v3_requests.py): is
# the feed higher at window_start + window_seconds than at
# window_start? open_price and close_price are the two
# values the price reporter resolved it with.
# payout_numerators is the chain's vector as it was reported
# (millionths), outcome order.
#
# Used by:
#   - ingest/discovery_v3.py — writes; reads the payouts back
#   - analytics categorize_markets — the feed of a price market
############################################################

class V3Condition(models.Model):
    condition_id = models.CharField(max_length=66)
    reporter = models.CharField(max_length=42, null=True, blank=True)
    created_block = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True)
    ctf_condition_id = models.CharField(max_length=66, null=True, blank=True)
    feed = models.CharField(max_length=32, null=True, blank=True)
    window_seconds = models.IntegerField(null=True, blank=True)
    window_start = models.DateTimeField(null=True, blank=True)
    open_price = models.DecimalField(max_digits=38, decimal_places=18, null=True, blank=True)
    close_price = models.DecimalField(max_digits=38, decimal_places=18, null=True, blank=True)
    payout_numerators = models.JSONField(null=True, blank=True)
    resolved_block = models.BigIntegerField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    legs = models.JSONField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # unique as constraints, not field options: Django would
            # add a pattern-ops twin index to a unique CharField
            models.UniqueConstraint(fields=["condition_id"], name="v3condition_condition_key"),
            models.UniqueConstraint(fields=["ctf_condition_id"], name="v3condition_ctf_condition_key"),
            # the three layouts of ingest/v3_ids.py: a binary market, a
            # group's question (count, ten zero bytes, index), a parlay
            models.CheckConstraint(
                condition=models.Q(condition_id__regex=V3_CONDITION_PATTERN), name="v3condition_kind_valid"),
            # only a parlay has legs
            models.CheckConstraint(
                condition=models.Q(legs__isnull=True) | models.Q(condition_id__startswith="0x03"),
                name="v3condition_legs_parlay"),
            # the three window columns come together or not at all
            models.CheckConstraint(
                condition=(models.Q(feed__isnull=True, window_seconds__isnull=True, window_start__isnull=True)
                           | models.Q(feed__isnull=False, window_seconds__gt=0, window_start__isnull=False)),
                name="v3condition_window_whole"),
        ]
        indexes = [
            # the windows of a feed in time order: what the up/down pages walk
            models.Index(fields=["feed", "window_start"], name="v3condition_feed_start_idx",
                         condition=models.Q(feed__isnull=False)),
        ]


    def __str__(self):
        return self.condition_id








############################################################
# MarketResolution
############################################################
#
# How a market paid out. payout_numerators is the CTF
# payout vector (outcome order = outcome_index), e.g.
# [1, 0] = token1 won; winning_index is the sole winner, or
# NULL for split payouts (50/50 cancellations). Two sources:
#
#   chain   — a ConditionResolution event (authoritative;
#             resolved_block/resolved_at set)
#   catalog — an exact 0/1 outcome_prices vector in
#             markets.parquet (no resolution time known)
#
# Used by:
#   - migration 0005 — the catalog resolutions
#   - ingest/discovery.py — chain resolutions
#   - the analytics layer — every PnL / skill computation
############################################################

class MarketResolution(models.Model):
    SOURCES = [("chain", "ConditionResolution event"), ("catalog", "markets.parquet outcome_prices")]

    market = models.OneToOneField(Market, related_name="resolution", on_delete=models.CASCADE, primary_key=True)
    payout_numerators = models.JSONField(default=list)
    winning_index = models.SmallIntegerField(null=True, blank=True)
    resolved_block = models.BigIntegerField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True, db_index=True)
    source = models.CharField(max_length=16, choices=SOURCES)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(source__in=["chain", "catalog"]),
                                              name="marketresolution_source_valid")]


    def __str__(self):
        return f"{self.market_id} → {self.payout_numerators}"








############################################################
# Wallet
############################################################
#
# One address seen in a fill — its order signer or the
# event's taker, the exchange contracts themselves among the
# latter — under a compact integer id that trades and the
# aggregates reference in place of the 42-character address
# (step 2 of the 2026-11 model plan: WalletMarket alone
# shrank from 211 GB to about 80 GB; trades followed). The
# address is text in one canonical form, lowercase 0x + 40
# hex (a CHECK holds it to that). An address gets its row in
# the transaction that writes its first fill
# (ingest/fills.py wallet_ids); rows are never deleted.
# The unique address is a constraint, not a field option:
# Django adds a pattern-ops twin index to a unique CharField,
# and nothing searches addresses by prefix.
#
# Used by:
#   - ingest/fills.py — inserts new wallets; trades rows
#     (wallet_id, counterparty_id)
#   - analytics/deltas.py — its upsert finds the ids
#   - WalletMarket, WalletStats, WalletInformed, WalletMarkout
#     — their wallet
#   - the wallet API — address ↔ id
############################################################

class Wallet(models.Model):
    address = models.CharField(max_length=42)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["address"], name="wallet_address_key"),
            models.CheckConstraint(condition=models.Q(address__regex=r"^0x[0-9a-f]{40}$"),
                                   name="wallet_address_valid"),
        ]


    def __str__(self):
        return self.address








############################################################
# Trade
############################################################
#
# The `trades` hypertable: ONE row per OrderFilled event,
# in the parquet tape's semantics (verified against chain):
# the wallet is the order signer, role='taker' iff the
# event's taker is the exchange contract (the taker order's
# own aggregate record), direction is the signer's side.
# A match is k maker rows + 1 taker row — market volume
# must count one role only.
#
# Stored compactly since November 2026 (migrations 0020 and
# 0021 — a third less disk): the hash as its bytes (tx),
# the signer and the counterparty as Wallet ids, the amounts
# as integer micro-units. tx_hash, usd_amount, token_amount
# and fee are VIRTUAL generated columns over those, with the
# values the old text and float columns held; price is
# stored, since the tape rounded its prices on their own.
#
# History before CUTOVER_BLOCK is the tape (source NULL,
# usd/token rounded to 2 decimals, chain columns NULL);
# chain-decoded rows (source=1) carry exact amounts plus
# token_id, counterparty (the event's taker), fee and the
# exchange code (ingest/contracts.py). condition_id and
# nonusdc_side are the attribution: on chain rows they come
# from token_id through MarketToken (the V1 tape has no
# token_id, so they are stored, not joined). A chain row
# whose token was not yet in the catalog is written with
# condition_id NULL and patched by attribute_pending.
#
# managed=False: hand-written DDL (migration 0020). No
# primary key and no unique index — exactly-once comes
# from the loader committing rows together with its ledger
# (ScanSegment). The tape rows were loaded once, in
# September 2026, by an importer removed with its source
# files (polyscanner 0016): they exist only here now.
#
# Used by:
#   - ingest/fills.py — the writer
#   - the analytics layer and API — readers
############################################################

class Trade(models.Model):
    time = models.DateTimeField(primary_key=True)  # state-only pk: Django needs one, the real table has none
    block_number = models.BigIntegerField()
    tx = models.BinaryField()
    log_index = models.IntegerField()
    wallet_id = models.BigIntegerField()  # Wallet.id; no database FK (ops check_references counts orphans)
    role = models.TextField()  # maker | taker
    direction = models.TextField()  # BUY | SELL
    usd_micro = models.BigIntegerField(null=True)
    token_micro = models.BigIntegerField(null=True)
    price = models.FloatField(null=True)
    condition_id = models.TextField(null=True)
    nonusdc_side = models.TextField(null=True)  # token1 | token2
    token_id = models.DecimalField(max_digits=78, decimal_places=0, null=True)
    counterparty_id = models.BigIntegerField(null=True)  # Wallet.id of the event's taker
    fee_micro = models.BigIntegerField(null=True)
    exchange = models.SmallIntegerField(null=True)
    source = models.SmallIntegerField(null=True)  # NULL = tape, 1 = chain

    class Meta:
        managed = False
        db_table = "trades"


    def __str__(self):
        return f"wallet {self.wallet_id} {self.direction} {self.token_micro} µ @ {self.price}"








############################################################
# ScanSegment
############################################################
#
# One resumable block range of one chain stream:
#
#   fills        — exchange OrderFilled events → trades
#   discovery    — CTF + oracle events → catalog/resolutions
#   fills_v3     — the V3 exchange's fills from before the
#                  live tail carried them (backfill only)
#   discovery_v3 — the V3 contracts' events from before the
#                  live tail read them (backfill only)
#
# Backfill segments are fixed [start_block, end_block]
# ranges claimed by backfill workers (SELECT … FOR UPDATE
# SKIP LOCKED); the live tail is the one row per stream
# with end_block NULL. next_block advances in the SAME
# transaction as the rows written for the step, which is
# the whole exactly-once guarantee — a crashed step leaves
# nothing behind and is simply redone.
#
# Used by:
#   - ingest/segments.py — claim / advance / plan
#   - ingest_live task, backfill command, health endpoint
############################################################

class ScanSegment(models.Model):
    STREAMS = [("fills", "Exchange fills"), ("discovery", "Market discovery & resolution"),
               ("fills_v3", "V3 exchange fills (history)"), ("discovery_v3", "V3 market discovery (history)")]
    # backfill ranges only: these never have a live tail
    HISTORY_STREAMS = ("fills_v3", "discovery_v3")
    STATUSES = [("pending", "pending"), ("running", "running"), ("done", "done"), ("error", "error")]

    stream = models.CharField(max_length=16, choices=STREAMS)
    start_block = models.BigIntegerField()
    end_block = models.BigIntegerField(null=True, blank=True)  # NULL = the live tail
    next_block = models.BigIntegerField()
    status = models.CharField(max_length=12, choices=STATUSES, default="pending", db_index=True)
    rows_written = models.BigIntegerField(default=0)
    worker = models.CharField(max_length=64, blank=True, default="")
    last_error = models.TextField(blank=True, default="")
    error_count = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("stream", "start_block")


    def __str__(self):
        end = self.end_block if self.end_block is not None else "live"
        return f"{self.stream} [{self.start_block}–{end}] @ {self.next_block} ({self.status})"








############################################################
# IngestionCheck
############################################################
#
# One reconciliation run of the chain streams (see
# ingest/verify.py): how many random covered block windows
# were re-fetched from the RPC and compared event-by-event
# with the trades hypertable, how many events were missing
# from / extra in the table, and any holes found in the
# segment ledger. The newest row is what the health API
# reports.
#
# Used by:
#   - ingest/verify.py (run_check) — writer
#   - tasks.verify_ingestion, the health API — readers
############################################################

class IngestionCheck(models.Model):
    checked_at = models.DateTimeField(auto_now_add=True, db_index=True)
    windows = models.IntegerField(default=0)
    events_chain = models.IntegerField(default=0)
    missing = models.IntegerField(default=0)
    extra = models.IntegerField(default=0)
    ledger_holes = models.JSONField(default=list)
    ok = models.BooleanField(default=False)
    details = models.JSONField(default=dict)


    def __str__(self):
        return f"check {self.checked_at:%Y-%m-%d %H:%M} ok={self.ok} missing={self.missing} extra={self.extra}"








############################################################
# SystemState
############################################################
#
# Named switches and heartbeats of the ingestion processes,
# written by the control API and the daemons, read by the
# daemons:
#
#   pause.live.<stream>     — enabled: the live daemon skips
#                             that stream's tail
#   pause.backfill.<stream> — enabled: backfill workers hand
#                             their segments back and idle
#   heartbeat.live          — value: ISO time of the live
#                             daemon's latest tick
#
# Who flipped a pause switch is kept as in ops: updated_by
# is the e-mail as recorded then (empty for a daemon's own
# rows), updated_by_account the account behind it —
# deleting the account empties the link, the e-mail stays.
#
# Used by:
#   - ingest/control.py (is_paused / beat) — readers/writers
#   - ops control API — the pause toggles, daemon liveness
############################################################

class SystemState(models.Model):
    name = models.CharField(max_length=64, primary_key=True)
    enabled = models.BooleanField(default=False)
    value = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=254, blank=True, default="")
    updated_by_account = models.ForeignKey("ops.SystemUser", null=True, blank=True, on_delete=models.SET_NULL)


    def __str__(self):
        return f"{self.name}={'on' if self.enabled else 'off'}"
