############################################################
#  [*] Wallet stats tests — the nightly rebuild and scores
#
#  rebuild_wallet_stats on a hand-made ledger: the results
#  columns, the top category (mode()'s, without its sort),
#  research/skill's t-score per universe against a
#  direct port of the study's variance formula (clusters by
#  event and up/down window end, the pooled variance, the
#  fair-price floor, the 20-cluster floor), its percentile
#  tiers, research/traders' archetype rules one wallet per
#  rule, and the refusal before the aggregates handover;
#  the published table itself — exactly the indexes and
#  constraints a fresh migrate gives it, logged — and the
#  swap's patience with a reader holding the table.
############################################################


import math
import statistics
from datetime import timedelta
from unittest import mock

from django.db import connection, connections
from django.test import TestCase
from django.utils import timezone

from analytics import wallet_stats
from analytics.models import AnalyticsState, MarketStats, WalletMarket, WalletStats
from analytics.wallet_stats import BUILD_SCHEMA, rebuild_wallet_stats
from polyscanner.models import Event, Market, MarketResolution
from updown.models import UpdownWindow

from .support import market_of, wallet_of

# The swap tests' reader session ends itself this long into
# its open transaction — a swap that waits for it without a
# lock timeout fails the test instead of hanging it
READER_GUARD = "SET idle_in_transaction_session_timeout = '30s'"

# Test wallets: real addresses, all the wallet registry
# takes — numbered, and for ArchetypeTests one per rule
W1, W2, W3, W4, W5, W6, W7, W8, W9, W10 = (f"0x{n:040x}" for n in range(1, 11))
MAKER, HFT, ARBITRAGEUR, INSIDER, PRO, WHALE, UPDOWN, SPECIALIST, ACTIVE, CASUAL = (
    f"0x{n:040x}" for n in range(0xa1, 0xab))








############################################################
# RebuildTests
############################################################

class RebuildTests(TestCase):

    def setUp(self):
        self.now = timezone.now()
        AnalyticsState.objects.update_or_create(name="aggregates_ready", defaults={"enabled": True})
        self.markets = {}


    def market(self, name, category, won=True, event=None, window_end=None):
        # One resolved market of `category`, token1 winning when
        # `won`; optionally in an event, or an up/down window
        if name not in self.markets:
            cid = "0x" + format(len(self.markets) + 1, "064x")
            market = Market.objects.create(condition_id=cid, question=name, event=event)
            MarketResolution.objects.create(market=market, winning_index=0 if won else 1,
                                            payout_numerators=[1, 0] if won else [0, 1], source="chain")
            MarketStats.objects.create(market=market, category=category, first_at=self.now, last_at=self.now)
            if window_end is not None:
                UpdownWindow.objects.create(condition_id=cid, asset="BTC", horizon="5m", method="registry",
                                            start=window_end - timedelta(minutes=5), end=window_end,
                                            created_block=1, created_ts=window_end - timedelta(days=1))
            self.markets[name] = cid
        return self.markets[name]


    def bet(self, address, market):
        # $1000 on 2000 token1 at 0.5: ±$1000 at resolution, a
        # fair-price payoff variance of 2000² · 0.25
        WalletMarket.objects.create(wallet=wallet_of(address), market=market_of(market), n_trades=1,
                                    usd_buy=1000.0, cash=-1000.0, tok1=2000.0, usd_long1=1000.0,
                                    tok_long1=2000.0, ptok_long1=1000.0, first_at=self.now, last_at=self.now)


    def wallet(self, address, wins, losses, category="politics", per_cluster=1, window=None):
        # `wins` winning and `losses` losing bets, per_cluster of
        # them sharing one event (or one up/down window end);
        # returns the reference sufficient statistics
        units = []
        for i, won in enumerate([True] * wins + [False] * losses):
            k = i // per_cluster
            event = None
            if per_cluster > 1 and window is None:
                event, _ = Event.objects.get_or_create(polymarket_id=f"{address}-{k}",
                                                       defaults={"slug": f"{address}-{k}", "title": "E"})
            end = window + timedelta(minutes=5 * k) if window is not None else None
            self.bet(address, self.market(f"{address}-{i}", category, won=won, event=event, window_end=end))
            if i % per_cluster == 0:
                units.append([0.0, 0.0])
            units[-1][0] += 1000.0 if won else -1000.0
            units[-1][1] += 1000.0
        return {"units": units, "VP": (wins + losses) * 2000.0 ** 2 * 0.25}


    def expected_t(self, w, pool):
        # research/skill wf_lib.ratio_variance + the VP floor
        n = len(w["units"])
        P, U = sum(p for p, _ in w["units"]), sum(u for _, u in w["units"])
        PP = sum(p * p for p, _ in w["units"])
        PU = sum(p * u for p, u in w["units"])
        UU = sum(u * u for _, u in w["units"])
        roi = P / U
        resid = max(PP - 2 * roi * PU + roi * roi * UU, 0)
        v_own = resid / U ** 2 * n / (n - 1)
        v = max((n * v_own + 5 * pool * UU / U ** 2) / (n + 5), w["VP"] / U ** 2)
        return roi / math.sqrt(v) if n >= 20 else None, resid / UU


    def test_skill_t_score_clusters_and_tiers(self):
        rest = {
            W1: self.wallet(W1, 15, 5),
            W2: self.wallet(W2, 12, 8),
            W3: self.wallet(W3, 10, 10),
            W4: self.wallet(W4, 5, 15),
            W5: self.wallet(W5, 15, 4),                       # 19 clusters: unscored
            W6: self.wallet(W6, 30, 10, per_cluster=2),       # 40 bets in 20 events
            W7: self.wallet(W7, 20, 10, per_cluster=2),       # 15 events: unscored
        }
        window = self.now.replace(second=0, microsecond=0)
        updown = {
            W8: self.wallet(W8, 14, 8, "crypto_updown", per_cluster=2, window=window),   # 11 windows
            W9: self.wallet(W9, 13, 7, "crypto_updown", window=window + timedelta(days=1)),
            W10: self.wallet(W10, 8, 12, "crypto_updown", window=window + timedelta(days=2)),
        }
        rebuild_wallet_stats()
        stats = {s.wallet.address: s for s in WalletStats.objects.select_related("wallet")}

        # The pooled variance: the median per-dollar² residual of
        # the universe's wallets with ≥ 5 units (< 30 per stratum)
        for universe, column in ((rest, "skill_score"), (updown, "skill_score_ud")):
            pool = statistics.median(self.expected_t(w, 0)[1] for w in universe.values())
            for address, w in universe.items():
                want = self.expected_t(w, pool)[0]
                got = getattr(stats[address], column)
                if want is None:
                    self.assertIsNone(got, address)
                else:
                    self.assertAlmostEqual(got, want, places=9, msg=address)

        self.assertEqual(stats[W6].details["skill_units"], 20)
        self.assertEqual(stats[W7].details["skill_units"], 15)
        self.assertEqual(stats[W8].details["skill_units_ud"], 11)
        self.assertIsNone(stats[W8].skill_score_ud)

        # Tiers by percentile among the scored: the best of the
        # five is top1, the worst bot, the rest none (NULL)
        scored = sorted((stats[a].skill_score, a) for a in rest if stats[a].skill_score is not None)
        self.assertEqual(len(scored), 5)
        self.assertEqual([stats[a].skill_tier for _, a in scored], ["bot", None, None, None, "top1"])
        self.assertEqual(stats[scored[-1][1]].details["skill_pct"], 1.0)
        # …ranked within each universe on its own
        self.assertEqual((stats[W9].skill_tier_ud, stats[W10].skill_tier_ud), ("top1", "bot"))
        self.assertIsNone(stats[W9].skill_tier)

        # research/signals' older score rides along in details
        self.assertAlmostEqual(stats[W1].details["signals_skill"], 10_000 / (20_000 + 100_000))
        self.assertEqual((stats[W1].n_resolved, stats[W1].pnl_resolved), (20, 10_000.0))


    def test_top_category_is_the_mode(self):
        # The most frequent category of the wallet's markets,
        # ties to the alphabetically first; not categorized yet
        # (NULL) a group like any other and first in a tie — a
        # market without stats in it too — whose win leaves the
        # top category NULL: exactly mode() over the categories
        # with NULL read as ''
        for i, category in enumerate(("sports", "sports", "politics")):
            self.bet(W1, self.market(f"b{i}", category))
        for i, category in enumerate(("sports", "politics")):
            self.bet(W2, self.market(f"c{i}", category))
        for i, category in enumerate((None, None, "weather")):
            self.bet(W3, self.market(f"d{i}", category))
        self.bet(W4, "0x" + "e" * 64)
        rebuild_wallet_stats()
        top = dict(WalletStats.objects.values_list("wallet__address", "top_category"))
        self.assertEqual(top, {W1: "sports", W2: "politics", W3: None, W4: None})
        with connection.cursor() as cur:
            cur.execute("""
                SELECT wl.address, nullif(mode() WITHIN GROUP (ORDER BY coalesce(s.category, '')), '')
                FROM analytics_walletmarket w
                JOIN polyscanner_wallet wl ON wl.id = w.wallet_id
                LEFT JOIN analytics_marketstats s ON s.market_id = w.market_id
                GROUP BY wl.address
            """)
            self.assertEqual(top, dict(cur.fetchall()))


    def test_refuses_before_the_handover(self):
        AnalyticsState.objects.filter(name="aggregates_ready").update(enabled=False)
        self.bet(W1, self.market("p0", "politics"))
        self.assertIn("skipped", rebuild_wallet_stats())
        self.assertFalse(WalletStats.objects.exists())








############################################################
# ArchetypeTests
############################################################
#
# One wallet per research/traders rule, each built to meet
# exactly its rule (and miss the ones above it), through the
# real rebuild: the inputs in details, the neg-risk set
# trades, the first-match cascade.
############################################################

class ArchetypeTests(TestCase):

    def setUp(self):
        self.now = timezone.now()
        AnalyticsState.objects.update_or_create(name="aggregates_ready", defaults={"enabled": True})
        self.count = 0


    def market(self, category, resolved=False, neg_risk_id=""):
        self.count += 1
        cid = "0x" + format(self.count, "064x")
        event = Event.objects.get_or_create(neg_risk_market_id=neg_risk_id)[0] if neg_risk_id else None
        market = Market.objects.create(condition_id=cid, question=f"Q{self.count}", neg_risk=bool(neg_risk_id),
                                       event=event)
        if resolved:
            MarketResolution.objects.create(market=market, winning_index=0, payout_numerators=[1, 0], source="chain")
        MarketStats.objects.create(market=market, category=category, first_at=self.now, last_at=self.now)
        return cid


    def position(self, address, cid, usd_vol=100.0, n_trades=2, maker=0.0, tok_long1=10.0, tok_short1=0.0,
                 cash=-5.0, tok1=10.0, ptok_long1=5.0, first_at=None):
        # usd_vol is the table's generated usd_buy + usd_sell: the
        # position's volume is bought
        at = first_at or self.now
        WalletMarket.objects.create(wallet=wallet_of(address), market=market_of(cid), n_trades=n_trades,
                                    usd_buy=usd_vol, usd_maker=maker * usd_vol, cash=cash, tok1=tok1,
                                    tok_long1=tok_long1, tok_short1=tok_short1, ptok_long1=ptok_long1, first_at=at,
                                    last_at=at)


    def test_every_rule_in_its_order(self):
        for _ in range(2):
            self.position(MAKER, self.market("politics"), usd_vol=10_000, n_trades=600, maker=0.9,
                          tok_long1=100.0, tok_short1=100.0)
        self.position(HFT, self.market("crypto_updown"), usd_vol=10_000, n_trades=6000, maker=0.3)
        for event in range(5):
            for _ in range(3):
                self.position(ARBITRAGEUR, self.market("politics", neg_risk_id=f"0x{event:064x}"),
                              first_at=self.now + timedelta(minutes=event * 120))
        self.position(INSIDER, self.market("politics", resolved=True), usd_vol=1000, cash=-1000.0, tok1=20_000.0,
                      tok_long1=20_000.0, ptok_long1=1000.0)
        self.position(INSIDER, self.market("sports"))
        for category in ("politics", "sports"):
            self.position(PRO, self.market(category), usd_vol=100_000, n_trades=3000, maker=0.5)
        self.position(WHALE, self.market("sports"), usd_vol=2_000_000, n_trades=50)
        for _ in range(3):
            self.position(UPDOWN, self.market("crypto_updown"))
        for _ in range(20):
            self.position(SPECIALIST, self.market("sports"))
        for i in range(20):
            self.position(ACTIVE, self.market("sports" if i % 2 else "politics"))
        self.position(CASUAL, self.market("weather"))

        rebuild_wallet_stats()
        labels = dict(WalletStats.objects.values_list("wallet__address", "archetype"))
        self.assertEqual(labels, {
            MAKER: "market_maker", HFT: "hft_updown_bot", ARBITRAGEUR: "arbitrageur", INSIDER: "insider_like",
            PRO: "pro_trader", WHALE: "whale", UPDOWN: "updown_retail", SPECIALIST: "category_specialist",
            ACTIVE: "active_retail", CASUAL: "casual",
        })
        details = WalletStats.objects.get(wallet__address=ARBITRAGEUR).details
        self.assertEqual((details["n_set_events"], details["set_share"]), (5, 1.0))
        self.assertEqual(WalletStats.objects.get(wallet__address=MAKER).details["round_trip_ratio"], 1.0)
        self.assertEqual(WalletStats.objects.get(wallet__address=SPECIALIST).details["top_category_vol"], "sports")
        self.assertEqual(WalletStats.objects.get(wallet__address=INSIDER).details["max_longshot_win"], 19_000.0)








############################################################
# FakeClock
############################################################
#
# Stands in for the time module inside analytics.wallet_
# stats: sleep() records the pause and moves monotonic()
# forward at once (then runs on_pause), so the swap's
# 30-minute patience plays out in the lock waits alone.
#
# Used by:
#   - PublishTests (below) — the swap tests
############################################################

class FakeClock:

    def __init__(self, on_pause=None):
        self.now = 0.0
        self.pauses = []
        self.on_pause = on_pause


    def monotonic(self):
        return self.now


    def sleep(self, seconds):
        self.pauses.append(seconds)
        self.now += seconds
        if self.on_pause:
            self.on_pause()








############################################################
# PublishTests
############################################################
#
# The table the rebuild swaps in, against what the
# migrations built (captured before the first rebuild):
# the same columns, indexes and constraints, names and
# definitions — also when the live table came with other
# index names (production's did: LIKE … INCLUDING ALL named
# them after the side table) — and nothing left behind.
# Then the swap against a reader of the live table: waited
# out, or given up on loudly with the old table still live.
############################################################

class PublishTests(TestCase):

    def setUp(self):
        now = timezone.now()
        AnalyticsState.objects.update_or_create(name="aggregates_ready", defaults={"enabled": True})
        market = Market.objects.create(condition_id="0x" + "1" * 64, question="Q")
        MarketResolution.objects.create(market=market, winning_index=0, payout_numerators=[1, 0], source="chain")
        MarketStats.objects.create(market=market, category="politics", first_at=now, last_at=now)
        WalletMarket.objects.create(wallet=wallet_of(W1), market=market, n_trades=1, usd_buy=10.0, cash=-10.0,
                                    tok1=20.0, tok_long1=20.0, ptok_long1=10.0, first_at=now, last_at=now)


    def shape(self):
        # The live table as the catalog describes it: columns,
        # indexes (name and full definition), constraints,
        # persistence — and whether the build schema is left
        with connection.cursor() as cur:
            cur.execute("""
                SELECT column_name, data_type, character_maximum_length, is_nullable, column_default
                FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'analytics_walletstats'
                ORDER BY column_name
            """)
            columns = cur.fetchall()
            cur.execute("SELECT indexname, indexdef FROM pg_indexes"
                        " WHERE schemaname = current_schema() AND tablename = 'analytics_walletstats' ORDER BY 1")
            indexes = cur.fetchall()
            cur.execute("SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint"
                        " WHERE conrelid = 'analytics_walletstats'::regclass ORDER BY 1")
            constraints = cur.fetchall()
            cur.execute("SELECT relpersistence FROM pg_class WHERE oid = 'analytics_walletstats'::regclass")
            persistence = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM pg_namespace WHERE nspname = %s", [BUILD_SCHEMA])
            leftover = cur.fetchone()[0]
        return {"columns": columns, "indexes": indexes, "constraints": constraints,
                "persistence": persistence, "build_schema": leftover}


    def test_the_migrated_names_survive_every_rebuild(self):
        migrated = self.shape()
        names = [name for name, _ in migrated["indexes"]]
        # What a RemoveIndex / RenameIndex migration will look for
        for name in ("analytics_walletstats_pkey", "ws_pnl_idx", "ws_roi_idx", "ws_vol_idx",
                     "analytics_walletstats_informed_score_ud_040e4454"):
            self.assertIn(name, names)
        # The key, seven db_index fields (two of them text, with
        # their _like twins) and the three Meta indexes — the
        # integer wallet_id key has no _like twin, the old
        # address key had one
        self.assertEqual(len(names), 13)
        self.assertEqual((migrated["persistence"], migrated["build_schema"]), ("p", 0))

        # Production's table after the LIKE … INCLUDING ALL swaps:
        # its indexes named after the side table
        with connection.cursor() as cur:
            for i, name in enumerate(names):
                cur.execute(f'ALTER INDEX "{name}" RENAME TO "analytics_walletstats_next_{i}_idx"')
        rebuild_wallet_stats()
        self.assertEqual(self.shape(), migrated)

        # …and from its own canonical names, night after night
        rebuild_wallet_stats()
        self.assertEqual(self.shape(), migrated)
        stats = WalletStats.objects.get()
        self.assertEqual((stats.wallet.address, stats.n_markets, stats.pnl_resolved), (W1, 1, 10.0))


    def test_the_swap_waits_out_a_reader(self):
        other = connections.create_connection("default")
        try:
            with other.cursor() as reader:
                reader.execute(READER_GUARD)
                reader.execute("BEGIN")
                reader.execute("SELECT count(*) FROM analytics_walletstats")
                # The reader finishes during the first pause
                clock = FakeClock(on_pause=lambda: reader.execute("ROLLBACK"))
                with mock.patch.object(wallet_stats, "SWAP_LOCK_TIMEOUT_MS", 100), \
                     mock.patch.object(wallet_stats, "time", clock):
                    result = rebuild_wallet_stats()
        finally:
            other.close()
        self.assertEqual(clock.pauses, [1])
        self.assertIn("swapped in at attempt 2", result)
        # The swap's lock timeout and the index build's search
        # path do not outlive them
        with connection.cursor() as cur:
            cur.execute("SELECT current_setting('lock_timeout'), current_setting('search_path')")
            self.assertEqual(cur.fetchone(), ("0", '"$user", public'))
        self.assertEqual(WalletStats.objects.get().wallet.address, W1)
        self.assertEqual(self.shape()["build_schema"], 0)


    def test_the_swap_gives_up_loudly_on_a_reader_that_stays(self):
        # A row only the old table has: W2 has no ledger rows
        WalletStats.objects.create(wallet=wallet_of(W2))
        other = connections.create_connection("default")
        clock = FakeClock()
        try:
            with other.cursor() as reader:
                reader.execute(READER_GUARD)
                reader.execute("BEGIN")
                reader.execute("SELECT count(*) FROM analytics_walletstats")
                with mock.patch.object(wallet_stats, "SWAP_LOCK_TIMEOUT_MS", 100), \
                     mock.patch.object(wallet_stats, "time", clock), \
                     self.assertRaisesRegex(RuntimeError, "old table is still live"):
                    rebuild_wallet_stats()
                reader.execute("ROLLBACK")
        finally:
            other.close()
        # Pauses doubling to the cap, as long as the next still
        # fits in the patience: 1 … 32 s, then 60 s
        self.assertEqual(clock.pauses, [1, 2, 4, 8, 16, 32] + [60] * 28)
        self.assertLessEqual(sum(clock.pauses), wallet_stats.SWAP_PATIENCE)
        self.assertEqual(list(WalletStats.objects.values_list("wallet__address", flat=True)), [W2])
        self.assertEqual(self.shape()["build_schema"], 0)
