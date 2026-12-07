############################################################
#  [*] Analytics models — aggregates over the trades tape
#
#  Derived tables the API and the research-backed signals
#  read, so no request ever scans the 2B-row hypertable:
#
#    WalletMarket — one row per (wallet, market): activity,
#                   cash flow and the PnL legs. Maintained
#                   EXACTLY-ONCE: bootstrapped from the tape,
#                   then updated by an ingestion hook inside
#                   every fills write transaction (deltas.py)
#    MarketStats  — one row per traded market: maker-fill
#                   volume, first/last trade, last price,
#                   category; same maintenance path
#    WalletStats  — one row per wallet: results on resolved
#                   markets, behavior features, archetype and
#                   scores; rebuilt nightly from WalletMarket
#    AnalyticsState — named flags; `aggregates_ready` gates
#                   the ingestion hook (see deltas.py)
#
#  PnL convention (token1-equivalent, exact — see
#  research/README.md): pnl = cash + win1·tok1 once resolved,
#  cash + p·tok1 marked at price p.
############################################################


from django.db import models








############################################################
# WalletMarket
############################################################
#
# The per-(wallet, market) ledger, keyed by the catalog's
# integer ids (polyscanner.Wallet, Market) — the hex address
# and condition id live once, in their own tables. The
# *_long1 / *_short1 columns split activity by
# token1-equivalent direction (BUY token1 or SELL token2 =
# long); ptok_* / tok_* are the sums behind the average
# entry prices (vwap = ptok / tok), kept as sums so deltas
# stay additive. usd_vol is a stored generated column, the
# sum of usd_buy and usd_sell — declared, not kept by hand.
#
# Used by:
#   - deltas.apply_rows — incremental upserts
#   - analytics.tasks.rebuild_wallet_stats, the wallet API
############################################################

class WalletMarket(models.Model):
    pk = models.CompositePrimaryKey("wallet_id", "market_id")
    wallet = models.ForeignKey("polyscanner.Wallet", on_delete=models.PROTECT, db_index=False)
    market = models.ForeignKey("polyscanner.Market", on_delete=models.PROTECT, db_index=False)
    n_trades = models.IntegerField(default=0)
    n_maker = models.IntegerField(default=0)
    usd_vol = models.GeneratedField(expression=models.F("usd_buy") + models.F("usd_sell"),
                                    output_field=models.FloatField(), db_persist=True)
    usd_maker = models.FloatField(default=0)
    usd_buy = models.FloatField(default=0)
    usd_sell = models.FloatField(default=0)
    cash = models.FloatField(default=0)
    tok1 = models.FloatField(default=0)
    usd_long1 = models.FloatField(default=0)
    usd_short1 = models.FloatField(default=0)
    tok_long1 = models.FloatField(default=0)
    tok_short1 = models.FloatField(default=0)
    ptok_long1 = models.FloatField(default=0)
    ptok_short1 = models.FloatField(default=0)
    first_at = models.DateTimeField()
    last_at = models.DateTimeField()

    class Meta:
        # A fixed name (analytics 0015 builds it after the
        # load). tok1 second: a market's top holders long/short are an
        # index range scan from either end, not a read of every
        # holder of a big market (it also serves the market FK;
        # the primary key serves the wallet's)
        indexes = [models.Index(fields=["market", "tok1"], name="wm_market_tok1_idx")]


    def __str__(self):
        return f"wallet {self.wallet_id} × market {self.market_id}"








############################################################
# MarketStats
############################################################
#
# Per-market trading summary. Market-level volume counts
# role='maker' rows only (a match is k maker rows + 1 taker
# row); n_rows counts everything. last_price1 is the
# token1-equivalent price of the latest maker fill.
# category follows the shared rules in categories.py — NULL
# until categorize_markets has run over the market (a
# partial index finds those). Keyed by the market's id: one
# row per traded market, the market's own extension.
#
# Used by:
#   - deltas.apply_rows — the writer (categorize_markets
#     fills in category)
#   - the market API, WalletStats rebuild (category mix)
############################################################

class MarketStats(models.Model):
    market = models.OneToOneField("polyscanner.Market", primary_key=True, on_delete=models.PROTECT)
    category = models.CharField(max_length=20, null=True, blank=True)
    n_fills = models.IntegerField(default=0)
    n_rows = models.IntegerField(default=0)
    volume_usd = models.FloatField(default=0)
    first_at = models.DateTimeField()
    last_at = models.DateTimeField(db_index=True)
    last_price1 = models.FloatField(null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # The market list's sort=volume, overall and per
        # category, and the markets categorize_markets has yet
        # to reach
        indexes = [
            models.Index(fields=["-volume_usd"], name="ms_volume_idx"),
            models.Index(fields=["category", "-volume_usd"], name="ms_category_volume_idx"),
            models.Index(fields=["market"], condition=models.Q(category__isnull=True), name="ms_uncategorized_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(category__in=["sports", "politics", "crypto_other", "economics", "weather",
                                                 "culture", "other", "crypto_updown"]),
                name="marketstats_category_valid"),
        ]


    def __str__(self):
        return f"market {self.market_id} ({self.category})"








############################################################
# WalletStats
############################################################
#
# One row per wallet, rebuilt nightly (analytics/
# wallet_stats.py) from WalletMarket joined to resolutions
# and categories. Results cover RESOLVED markets only (pnl,
# roi, win_rate); activity covers all.
#
# skill_score is research/skill's t-score of the wallet's
# ROI over its resolved markets outside crypto up/down
# (skill_score_ud: inside), NULL under 20 clusters
# (analytics/skill.py); skill_tier / skill_tier_ud are its
# nightly percentile tiers — top1 / top / bot, NULL for the
# rest and the unscored
# (analytics/scores.py).
# archetype is research/traders' first-match rule cascade
# (market_maker … casual; its inputs ride in details).
# informed_score is research/traders' markout t-score
# outside crypto up/down (informed_score_ud: inside), NULL
# under 20 taker fills or 5 markets (analytics/markouts.py).
# There is no insider score: the study found no insider
# signal worth one.
#
# Used by:
#   - the wallet API (profile, leaderboards)
#   - analytics signals (the skilled-wallet set)
############################################################

class WalletStats(models.Model):
    # The wallet without a database FK: the nightly rebuild
    # replaces the table by a swap, and dropping a table that
    # holds an FK locks the wallet table against every reader
    # (a logical reference — check_references counts its
    # orphans nightly)
    wallet = models.OneToOneField("polyscanner.Wallet", primary_key=True, on_delete=models.DO_NOTHING,
                                  db_constraint=False)
    n_markets = models.IntegerField(default=0)
    n_resolved = models.IntegerField(default=0)
    n_trades = models.BigIntegerField(default=0)
    usd_vol = models.FloatField(default=0)
    maker_share = models.FloatField(default=0)
    pnl_resolved = models.FloatField(default=0)
    usd_buy_resolved = models.FloatField(default=0)
    roi = models.FloatField(null=True)
    win_rate = models.FloatField(null=True)
    top_category = models.CharField(max_length=20, null=True, blank=True)
    updown_share = models.FloatField(default=0)
    first_at = models.DateTimeField(null=True)
    last_at = models.DateTimeField(null=True, db_index=True)
    archetype = models.CharField(max_length=32, blank=True, default="", db_index=True)
    skill_score = models.FloatField(null=True, db_index=True)
    skill_tier = models.CharField(max_length=8, null=True, blank=True, db_index=True)
    skill_score_ud = models.FloatField(null=True, db_index=True)
    skill_tier_ud = models.CharField(max_length=8, null=True, blank=True)
    informed_score = models.FloatField(null=True, db_index=True)
    informed_score_ud = models.FloatField(null=True, db_index=True)
    details = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # The leaderboard's sort keys (skill_score is db_index'ed
        # above); the nightly rebuild creates every index of this
        # model under these names (analytics/wallet_stats.py)
        indexes = [
            models.Index(fields=["pnl_resolved"], name="ws_pnl_idx"),
            models.Index(fields=["roi"], name="ws_roi_idx"),
            models.Index(fields=["usd_vol"], name="ws_vol_idx"),
        ]
        # NULL = no tier / no category (the nightly rebuild
        # copies these with the table: LIKE … INCLUDING ALL)
        constraints = [
            models.CheckConstraint(condition=models.Q(skill_tier__in=["top1", "top", "bot"]),
                                   name="walletstats_skill_tier_valid"),
            models.CheckConstraint(condition=models.Q(skill_tier_ud__in=["top1", "top", "bot"]),
                                   name="walletstats_skill_tier_ud_valid"),
            models.CheckConstraint(
                condition=models.Q(top_category__in=["sports", "politics", "crypto_other", "economics", "weather",
                                                     "culture", "other", "crypto_updown"]),
                name="walletstats_top_category_valid"),
        ]


    def __str__(self):
        return f"wallet {self.wallet_id}"








############################################################
# AnalyticsState
############################################################
#
# Named boolean/text flags. `aggregates_ready` is taken FOR
# SHARE by every ingestion hook call and FOR UPDATE by a
# full load's catch-up — see deltas.py for why that makes
# the handover exactly-once (on since the September 2026
# load). bootstrap_progress holds that load's finished
# phases, which the control API still reports.
############################################################

class AnalyticsState(models.Model):
    name = models.CharField(max_length=64, primary_key=True)
    enabled = models.BooleanField(default=False)
    value = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)


    def __str__(self):
        return f"{self.name}={self.enabled}"








############################################################
# ResearchStudy
############################################################
#
# One research study under research/<study>/, loaded by
# `manage.py load_research`: its FINDINGS.md verbatim (the
# GUI renders the markdown), the executive summary section
# on its own, and when it was loaded. The evidence behind
# every edge the GUI shows.
#
# Used by:
#   - load_research command — writer
#   - the edges API — readers
############################################################

class ResearchStudy(models.Model):
    study = models.CharField(max_length=32, primary_key=True)
    title = models.CharField(max_length=255, blank=True, default="")
    summary_md = models.TextField(blank=True, default="")
    findings_md = models.TextField(blank=True, default="")
    loaded_at = models.DateTimeField(auto_now=True)


    def __str__(self):
        return self.study








############################################################
# ResearchResult
############################################################
#
# One results/*.csv table of a study (the small tables
# behind its findings, meant for charts): column names and
# the rows as JSON, numbers already parsed. Large files are
# capped at MAX_ROWS rows by the loader (meta.truncated).
#
# Used by:
#   - load_research command — writer
#   - the edges API — readers
############################################################

class ResearchResult(models.Model):
    study = models.ForeignKey(ResearchStudy, related_name="results", on_delete=models.CASCADE)
    name = models.CharField(max_length=128)
    columns = models.JSONField(default=list)
    rows = models.JSONField(default=list)
    meta = models.JSONField(default=dict, blank=True)
    loaded_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("study", "name")


    def __str__(self):
        return f"{self.study_id}/{self.name}"








############################################################
# CalibrationFit
############################################################
#
# One logistic recalibration of the market price for a
# market group at an anchor: logit P(win1) = a + b·logit(p),
# with its 95% CIs and sample size (research/calibration,
# point-in-time prices). b > 1: the group's prices are too
# timid (favorite–longshot bias); a < 0: token1 is rich.
# source says where it came from (the research study today,
# a calibration monitor later).
#
# Used by:
#   - analytics/calibration.py — seed_fits, live_gaps
#   - the calibration edge API
############################################################

class CalibrationFit(models.Model):
    grp = models.CharField(max_length=32)
    anchor = models.CharField(max_length=16)
    a = models.FloatField()
    a_lo = models.FloatField(null=True)
    a_hi = models.FloatField(null=True)
    b = models.FloatField()
    b_lo = models.FloatField(null=True)
    b_hi = models.FloatField(null=True)
    n = models.IntegerField(default=0)
    source = models.CharField(max_length=16, default="research")
    fitted_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("grp", "anchor")


    def __str__(self):
        return f"{self.grp}@{self.anchor}: a={self.a:.3f} b={self.b:.3f}"








############################################################
# FeeRate
############################################################
#
# The taker fee actually charged on chain, per $ of
# notional, for one category × direction × price decile
# of the traded token over the trailing week (grp 'all'
# pools the categories). V2 OrderFilled events carry the
# fee, so the schedule is measured, not assumed — it
# changed at the V2 switch and differs by market type.
#
# Used by:
#   - analytics/fees.py — refresh_fee_rates, load_rates
#   - analytics/calibration.py — the actionable test
############################################################

class FeeRate(models.Model):
    grp = models.CharField(max_length=20)
    direction = models.CharField(max_length=4)
    price_bin = models.SmallIntegerField()
    rate = models.FloatField()
    n = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("grp", "direction", "price_bin")


    def __str__(self):
        return f"{self.grp} {self.direction} [{self.price_bin / 10:.1f}, {(self.price_bin + 1) / 10:.1f}): {self.rate:.4%}"








############################################################
# MarketSignal
############################################################
#
# The smart-money scanner's table, rebuilt hourly
# (analytics/smart_money.refresh_market_signals): for every
# live, unresolved market, where the skilled wallets stand
# — holders long / short of token1 (|position| > 1 token),
# their net position and net USD flow since open — plus
# the last 24h of flow from the skilled and bottom tiers
# and all-row volume. Crypto up/down markets use the
# up/down skill tiers. The market's category is MarketStats'
# — the scanner reads it there, this table keeps no copy.
#
# Used by:
#   - analytics/api/signals_views.signals — the scanner
############################################################

class MarketSignal(models.Model):
    market = models.OneToOneField("polyscanner.Market", primary_key=True, on_delete=models.PROTECT)
    n_long = models.IntegerField(default=0)
    n_short = models.IntegerField(default=0)
    net_tokens = models.FloatField(default=0)
    net_usd_open = models.FloatField(default=0)
    net_usd_24h = models.FloatField(default=0)
    taker_usd_24h = models.FloatField(default=0)
    bottom_usd_24h = models.FloatField(default=0)
    usd_all_24h = models.FloatField(default=0)
    last_price1 = models.FloatField(null=True)
    last_at = models.DateTimeField(null=True)
    computed_at = models.DateTimeField()


    def __str__(self):
        return f"market {self.market_id}: {self.n_long} long / {self.n_short} short"








############################################################
# WalletMarkout
############################################################
#
# research/traders' informedness, per wallet × market still
# OPEN: of the wallet's taker fills there, how many (n) and
# the sum of their +1h markouts (mo_sum, token1-equivalent
# price points: long1 · (P_1h − p1), P_1h the market's maker
# VWAP an hour on, or its payout when it settled first).
# Folded one week-chunk at a time; once the market has
# resolved and gone quiet behind the folds, its rows collapse
# into WalletInformed (analytics/markouts.py). The market
# leads the key: the collapse deletes by market.
#
# Used by:
#   - analytics/markouts.py — fold, collapse, apply_informed
############################################################

class WalletMarkout(models.Model):
    pk = models.CompositePrimaryKey("market_id", "wallet_id")
    market = models.ForeignKey("polyscanner.Market", on_delete=models.PROTECT, db_index=False)
    wallet = models.ForeignKey("polyscanner.Wallet", on_delete=models.PROTECT, db_index=False)
    n = models.IntegerField(default=0)
    mo_sum = models.FloatField(default=0)


    def __str__(self):
        return f"wallet {self.wallet_id} × market {self.market_id}: {self.n} fills"








############################################################
# WalletInformed
############################################################
#
# The wallet's closed markets folded into the moments the
# t-statistic needs, per universe (updown: crypto up/down,
# else everything outside it): how many markets, their
# fills, and the sum and sum of squares of the per-market
# mean markouts. Together with the wallet's open
# WalletMarkout rows these give informed_score exactly.
#
# Used by:
#   - analytics/markouts.py — collapse, apply_informed
############################################################

class WalletInformed(models.Model):
    pk = models.CompositePrimaryKey("wallet_id", "updown")
    wallet = models.ForeignKey("polyscanner.Wallet", on_delete=models.PROTECT, db_index=False)
    updown = models.BooleanField()
    markets = models.IntegerField(default=0)
    fills = models.BigIntegerField(default=0)
    sx = models.FloatField(default=0)
    sxx = models.FloatField(default=0)


    def __str__(self):
        return f"wallet {self.wallet_id}{' (up/down)' if self.updown else ''}: {self.markets} markets"








############################################################
# MarkoutChunk
############################################################
#
# One trades chunk (a week) folded into WalletMarkout —
# written in the same transaction as its fold: the
# exactly-once ledger of the markout sums.
#
# Used by:
#   - analytics/markouts.py
############################################################

class MarkoutChunk(models.Model):
    range_start = models.DateTimeField(primary_key=True)
    range_end = models.DateTimeField()
    fills = models.BigIntegerField(default=0)
    folded_at = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        return f"markouts [{self.range_start:%Y-%m-%d} → {self.range_end:%Y-%m-%d}): {self.fills:,} fills"
