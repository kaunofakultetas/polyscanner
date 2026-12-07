############################################################
#  [*] Models — the up/down registry, windows and feed
#
#  The crypto resolver (oracle 0x58e1745b…) prepares its
#  5m / 15m / 4h "<Coin> Up or Down" markets — and since
#  2026-10-19 1h / 1d ones — with no text on chain. What
#  identifies them (research/updown_identify):
#
#    UpdownAccount — the registry: one dedicated ERC-4337
#                    smart account per (asset, horizon)
#                    series creates (and resolves) every
#                    market of it. Seeded with the study's 56
#                    accounts (migration 0002); accounts
#                    rotate, so unknown creators are recorded
#                    here with asset NULL and labelled later
#                    (learn_updown_accounts)
#    UpdownWindow  — one row per crypto-resolver market: the
#                    asset, horizon and [start, end) window,
#                    how it was identified and how sure that
#                    is (identify_updown)
#
#  The references between them are real foreign keys
#  (migrations 0008 and 0009): a window belongs to its
#  catalog market and to its creator's account, a blend
#  checkpoint to its window — which alone holds the asset,
#  horizon and start. CHECK constraints hold the code
#  columns to the codes the jobs write (migration 0010).
#
#  The Binance reference prices live in the hand-written
#  hypertable reference_kline_1s and its 1m continuous
#  aggregate reference_kline_1m (migration 0003, no Django
#  model — raw SQL only, like trades).
############################################################


from django.db import models

from .identify import HORIZON_S

# How a window's asset and start were found, with the
# held-out accuracy the study measured for each (FINDINGS §5)
METHODS = [
    ("slug", "catalog slug (ground truth)"),
    ("v3_request", "the V3 request names the feed and the window (exact)"),
    ("registry", "creator in the research registry"),
    ("outcome_match", "creator labelled by learn_updown_accounts"),
    ("slot_elimination", "the one missing series of its slot"),
    ("unknown", "creator not labelled yet"),
    ("no_sender", "no UserOperationEvent after the preparation"),
    ("no_preparation", "no ConditionPreparation in its created_block"),
]

# Where an account's label came from (UpdownAccount)
SOURCES = [
    ("research_slugs", "Research: catalog slug truth"),
    ("research_outcomes", "Research: outcome matching on chain"),
    ("learned", "learn_updown_accounts"),
    ("unknown", "Seen, not labelled"),
]

# The series' horizons (identify.HORIZON_S) and the blend's
# phases of a window (blend.phase_of). The CHECK constraints
# allow these codes only, so a horizon added to HORIZON_S
# needs the migration that widens them before any job may
# write it
HORIZONS = list(HORIZON_S)
PHASES = ["early", "mid", "late"]








############################################################
# UpdownAccount
############################################################
#
# One creating smart account (the userOp sender). source
# says where its label came from:
#
#   research_slugs    — the 21 April accounts, from catalog
#                       slugs (ground truth)
#   research_outcomes — the 35 August/September accounts,
#                       outcome-matched on chain by the study
#                       (margins 94-710 nats)
#   learned           — labelled in production by outcome
#                       matching (margin ≥ ln 1000)
#   unknown           — seen creating markets, not labelled:
#                       asset NULL, horizon from its cadence
#                       once it has ≥ 3 creations
#
# margin_nats / windows are the label's evidence (log-
# likelihood margin over the runner-up, resolved windows
# used); first/last_seen_block its creations as the
# identify job has seen them. CHECKs hold source to SOURCES
# and horizon to HORIZONS (or NULL).
#
# Used by:
#   - windows.run — lookups and unknown creators
#   - learn.run — labels and back-fill
#   - monitors, the updown health API
#   - UpdownWindow.creator — FK parent
############################################################

class UpdownAccount(models.Model):
    sender = models.CharField(max_length=42, primary_key=True)
    asset = models.CharField(max_length=16, null=True, blank=True)
    horizon = models.CharField(max_length=8, null=True, blank=True)
    source = models.CharField(max_length=24, choices=SOURCES, default="unknown")
    margin_nats = models.FloatField(null=True, blank=True)
    windows = models.IntegerField(null=True, blank=True)
    first_seen_block = models.BigIntegerField(null=True, blank=True)
    last_seen_block = models.BigIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "updown_account"
        constraints = [
            models.CheckConstraint(condition=models.Q(source__in=[code for code, _label in SOURCES]),
                                   name="updown_account_source_valid"),
            models.CheckConstraint(condition=models.Q(horizon__isnull=True) | models.Q(horizon__in=HORIZONS),
                                   name="updown_account_horizon_valid"),
        ]


    def __str__(self):
        return f"{self.sender} = {self.asset or '?'} {self.horizon or '?'} ({self.source})"








############################################################
# UpdownWindow
############################################################
#
# One crypto-resolver market. start / end is the window
# (UTC; end = start + horizon, except 1d: noon to noon New
# York time, 23 or 25 h across a DST switch —
# identify.window_end), NULL while the horizon is unknown;
# asset NULL while the creator is unlabelled.
# start is always the plain rounding of created_ts (a
# slug's truth for catalog markets); ambiguous flags one
# the creation sequence cannot vouch for (a catch-up burst,
# two creations on one slot, a skipped slot, an off-
# schedule creation — identify.assign): confidence then
# drops to 0.4. settled = a flagged start re-derived from
# the chain resolution time once resolved (the resolver
# reports ~30 s after the end): the start is then known,
# the flag cleared, and the start rule never moves it again.
# created_ts is the preparation's block timestamp,
# created_log_index its position in the block (the order
# of an account's creations is chain order).
#
# The row hangs off its catalog market: `condition` is a
# one-to-one primary key to polyscanner_market.condition_id
# (the column keeps the name condition_id, which the raw
# SQL everywhere joins on), and creator points at the
# creator's account (NULL when the preparation had no
# userOp sender). Neither parent can be deleted while a
# window names it (PROTECT in the ORM, no action in the
# database), and like every Django FK both are checked at
# commit: the identify job writes a creator's account row
# before its windows, in the same transaction, and only for
# markets the catalog holds. CHECKs hold horizon to
# HORIZONS (or NULL) and method to METHODS.
#
# A window of the 2026 contract generation (method
# v3_request) needs none of that finding out: the request
# that made its market names the feed and the window
# (polyscanner_v3condition), so asset, start and end are the
# chain's own — end = start + the request's seconds, also
# for a daily one — it is never ambiguous, and it has no
# creator account (creator NULL; created_ts is the
# request's block time).
#
# Written by the identify job only (raw SQL, so updated_at
# is set there too); rows of an unknown creator are
# back-filled when learn_updown_accounts labels it.
#
# Used by:
#   - windows.run, learn.run — writers
#   - fairvalue, blend, efficiency, monitors, the updown
#     API, analytics/skill.py — readers
#   - UpdownCheckpoint.window — FK parent
############################################################

class UpdownWindow(models.Model):
    condition = models.OneToOneField("polyscanner.Market", on_delete=models.PROTECT, primary_key=True,
                                     to_field="condition_id", db_column="condition_id",
                                     related_name="updown_window")
    asset = models.CharField(max_length=16, null=True, blank=True)
    horizon = models.CharField(max_length=8, null=True, blank=True)
    start = models.DateTimeField(null=True, blank=True)
    end = models.DateTimeField(null=True, blank=True)
    method = models.CharField(max_length=24)
    confidence = models.FloatField(default=0)
    ambiguous = models.BooleanField(default=False)
    # no index of its own: updown_window_creator_ts leads with it
    creator = models.ForeignKey(UpdownAccount, on_delete=models.PROTECT, to_field="sender", db_column="creator",
                                null=True, blank=True, db_index=False, related_name="created_windows")
    created_block = models.BigIntegerField()
    created_ts = models.DateTimeField()
    created_log_index = models.IntegerField(default=0)
    settled = models.BooleanField(default=False, db_default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "updown_window"
        indexes = [
            # a creator's sequence (tracker state, cadence, back-fill)
            models.Index(fields=["creator", "created_ts"], name="updown_window_creator_ts"),
            # the live windows (start within [now − 4 h, now + 5 min])
            # and the blend panel's trailing days
            models.Index(fields=["start"], name="updown_window_start"),
            # coverage and lead monitors over recent creations
            models.Index(fields=["created_ts"], name="updown_window_created_ts"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(horizon__isnull=True) | models.Q(horizon__in=HORIZONS),
                                   name="updown_window_horizon_valid"),
            models.CheckConstraint(condition=models.Q(method__in=[code for code, _label in METHODS]),
                                   name="updown_window_method_valid"),
        ]


    def __str__(self):
        return f"{self.condition_id} = {self.asset or '?'} {self.horizon or '?'} {self.start} ({self.method})"








############################################################
# UpdownCheckpoint
############################################################
#
# The blend's panel: one research checkpoint (f of the
# window: 0.1 … 0.9, 0.95, 0.99) of one resolved, unflagged
# window, built once its fills are ingested
# (updown/blend.py): the outcome, the fair value FV_cal the
# live endpoint would have shown at that second (tagged
# with the FV parameter version it was computed under — a
# parameter change rebuilds the rows), and p_mkt, the p1 of
# the market's last maker fill at most FRESH_S old (NULL
# when there is none). phase = early (f ≤ 0.35), mid
# (≤ 0.75), late — a CHECK allows PHASES only.
#
# The asset, horizon and start are the window's own (window
# → updown_window, column condition_id): the panel reads
# them through the join. A window deleted through the ORM
# takes its checkpoints along (CASCADE); the database
# constraint has no action, so a raw DELETE that would
# orphan them fails at commit. No index of its own on the
# column: the unique (condition_id, f) key leads with it.
#
# Used by:
#   - updown/blend.py — build_panel (writer), refit (reader)
############################################################

class UpdownCheckpoint(models.Model):
    window = models.ForeignKey(UpdownWindow, on_delete=models.CASCADE, db_column="condition_id", db_index=False,
                               related_name="checkpoints")
    f = models.FloatField()
    phase = models.CharField(max_length=8)
    tau = models.DateTimeField()
    up = models.BooleanField()
    fv_cal = models.FloatField(null=True, blank=True)
    p_mkt = models.FloatField(null=True, blank=True)
    age_s = models.IntegerField(null=True, blank=True)
    fv_version = models.CharField(max_length=16)
    built_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "updown_checkpoint"
        constraints = [
            models.UniqueConstraint(fields=["window", "f"], name="updown_checkpoint_cid_f"),
            models.CheckConstraint(condition=models.Q(phase__in=PHASES), name="updown_checkpoint_phase_valid"),
        ]


    def __str__(self):
        return f"{self.window_id} f={self.f} fv={self.fv_cal} mkt={self.p_mkt} up={self.up}"








############################################################
# UpdownBlend
############################################################
#
# One nightly fit of the market + fair value blend
# logit(P) = b0 + b_m·logit(p_mkt) + b_f·logit(FV_cal) for
# one horizon × phase (or "all"), with its TEST scores and
# the adoption decision (updown/blend.py documents the
# rule): adopted rows are what the live endpoint serves —
# the newest adopted one per horizon × phase — rejected
# ones keep `reason`. d_market / d_fv = TEST log-loss of
# the blend minus the market's / FV's, with their
# day-bootstrap 95% CI. CHECKs hold horizon to HORIZONS and
# phase to PHASES or "all".
#
# Used by:
#   - updown/blend.py — refit (writer), serving_fits (reader)
############################################################

class UpdownBlend(models.Model):
    horizon = models.CharField(max_length=8)
    phase = models.CharField(max_length=8)
    b0 = models.FloatField(null=True, blank=True)
    b_m = models.FloatField(null=True, blank=True)
    b_f = models.FloatField(null=True, blank=True)
    n_train = models.IntegerField(default=0)
    n_test = models.IntegerField(default=0)
    days_test = models.IntegerField(default=0)
    ll_blend = models.FloatField(null=True, blank=True)
    ll_market = models.FloatField(null=True, blank=True)
    ll_fv = models.FloatField(null=True, blank=True)
    d_market = models.FloatField(null=True, blank=True)
    d_market_lo = models.FloatField(null=True, blank=True)
    d_market_hi = models.FloatField(null=True, blank=True)
    d_fv = models.FloatField(null=True, blank=True)
    d_fv_lo = models.FloatField(null=True, blank=True)
    d_fv_hi = models.FloatField(null=True, blank=True)
    adopted = models.BooleanField(default=False)
    reason = models.TextField(blank=True, default="")
    fv_version = models.CharField(max_length=16)
    train_start = models.DateTimeField(null=True, blank=True)
    train_end = models.DateTimeField(null=True, blank=True)
    test_start = models.DateTimeField(null=True, blank=True)
    test_end = models.DateTimeField(null=True, blank=True)
    fitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "updown_blend"
        indexes = [models.Index(fields=["horizon", "phase", "fitted_at"], name="updown_blend_cell")]
        constraints = [
            models.CheckConstraint(condition=models.Q(horizon__in=HORIZONS), name="updown_blend_horizon_valid"),
            models.CheckConstraint(condition=models.Q(phase__in=PHASES + ["all"]), name="updown_blend_phase_valid"),
        ]


    def __str__(self):
        state = "adopted" if self.adopted else "rejected"
        return f"blend {self.horizon}/{self.phase} {self.fitted_at:%Y-%m-%d} {state}"








############################################################
# UpdownEfficiency
############################################################
#
# The P5 efficiency monitor (research/crypto_updown §10):
# one row per UTC day × asset × horizon of resolved windows.
# events = fair-value jumps |ΔFV over 3 s| ≥ 0.10 with a
# fresh market price; absorbed_L = the share of those jumps
# the market price has absorbed L seconds later (TEST 2026
# reference: 15% / 62% / 84% / 95% at 2 / 4 / 6 / 30 s);
# pickoff_usd / pickoff_pnl_per_usd = taker volume in the
# jump direction 1–10 s after an event and its realized
# PnL per $; mispriced_share_05 / _20 = the share of all
# taker notional executed at least 0.05 / 0.20 better than
# the same-second fair value (reference 13–14% / 0.7–1.7%).
# A CHECK holds horizon to HORIZONS.
#
# Used by:
#   - updown/efficiency.py (writer), the efficiency API
############################################################

class UpdownEfficiency(models.Model):
    day = models.DateField()
    asset = models.CharField(max_length=16)
    horizon = models.CharField(max_length=8)
    windows = models.IntegerField(default=0)
    events = models.IntegerField(default=0)
    absorbed_2 = models.FloatField(null=True, blank=True)
    absorbed_4 = models.FloatField(null=True, blank=True)
    absorbed_6 = models.FloatField(null=True, blank=True)
    absorbed_30 = models.FloatField(null=True, blank=True)
    pickoff_usd = models.FloatField(default=0)
    pickoff_pnl_per_usd = models.FloatField(null=True, blank=True)
    taker_usd = models.FloatField(default=0)
    mispriced_share_05 = models.FloatField(null=True, blank=True)
    mispriced_share_20 = models.FloatField(null=True, blank=True)
    fv_version = models.CharField(max_length=16)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "updown_efficiency"
        constraints = [
            models.UniqueConstraint(fields=["day", "asset", "horizon"], name="updown_efficiency_cell"),
            models.CheckConstraint(condition=models.Q(horizon__in=HORIZONS), name="updown_efficiency_horizon_valid"),
        ]


    def __str__(self):
        return f"efficiency {self.day} {self.asset} {self.horizon}: {self.events} events"
