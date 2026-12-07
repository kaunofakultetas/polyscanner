############################################################
#  [*] Rekey migration tests — polyscanner 0018, analytics
#  0014 and 0015 over data, both ways
#
#  Every test starts from the address-keyed aggregates
#  (analytics 0013, polyscanner 0017), loads a little of
#  every case the six tables held in that shape — through
#  raw SQL, since today's models describe the rekeyed tables
#  — and migrates forward to the integer keys:
#
#    - WalletMarket rows of two wallets in two markets, one
#      wallet known only to the markouts
#    - MarketStats of a categorized and an uncategorized ('')
#      market, a MarketSignal
#    - WalletStats with a top category and a tier, and one
#      whose labels are all '' (none)
#    - WalletInformed in both universes, WalletMarkout rows
#
#  Pinned: the wallet registry holds every address once;
#  each row lands on its ids with every value intact (usd_vol
#  now generated, equal to usd_buy + usd_sell); '' becomes
#  NULL where the schema changed; the old tables wait aside
#  as *_old; the new keys and CHECKs refuse what they should;
#  a ledger row of a market the catalog lacks stops the
#  rekey whole; the parity query sees a changed row; the way
#  back restores the old tables exactly; once 0016 has
#  dropped them, the way back still finds the old shape
#  (empty); and 0017 / 0018 rebuild the tables keys first,
#  rows in key order, every value intact and every column,
#  index and constraint as it was but for its position —
#  the NOT NULLs under their plain names again.
############################################################


from datetime import datetime, timezone
from importlib import import_module

import psycopg2
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from polyscanner.models import Market

OLD = [("analytics", "0013_remove_marketsignal_category"), ("polyscanner", "0017_systemstate_account")]
NEW = [("analytics", "0015_rekey_build")]
REKEY = import_module("analytics.migrations.0015_rekey_build")
SET_ASIDE = import_module("analytics.migrations.0014_rekey_set_aside").TABLES
LATEST = [("analytics", "0016_drop_rekey_old")]
KEYS_FIRST = [("analytics", "0018_keys_first_build")]
KEYS_FIRST_MODULE = import_module("analytics.migrations.0018_keys_first_build")

# Each rekeyed table's key columns, which 0018 puts first
KEYS = {"analytics_walletmarket": ["wallet_id", "market_id"], "analytics_marketstats": ["market_id"],
        "analytics_marketsignal": ["market_id"], "analytics_walletstats": ["wallet_id"],
        "analytics_walletinformed": ["wallet_id", "updown"], "analytics_walletmarkout": ["market_id", "wallet_id"]}

# The six tables' schema but for the column order: each
# column's type, nullability, default and generation, each
# index's definition, each key's, foreign key's and CHECK's
# (the named NOT NULLs of PostgreSQL 18 are the columns'
# nullability; their names are pinned on their own)
SCHEMA_SQL = """
    SELECT table_name::text, column_name::text,
           concat_ws(' ', data_type, is_nullable, column_default, is_generated, generation_expression)
    FROM information_schema.columns WHERE table_name = ANY(%(tables)s)
    UNION ALL
    SELECT t.relname::text, c.relname::text, pg_get_indexdef(c.oid)
    FROM pg_index x JOIN pg_class c ON c.oid = x.indexrelid JOIN pg_class t ON t.oid = x.indrelid
    WHERE t.relname = ANY(%(tables)s)
    UNION ALL
    SELECT t.relname::text, k.conname::text, pg_get_constraintdef(k.oid)
    FROM pg_constraint k JOIN pg_class t ON t.oid = k.conrelid
    WHERE t.relname = ANY(%(tables)s) AND k.contype <> 'n'
"""

W1, W2, W3 = ("0x" + c * 40 for c in "abc")
M1, M2 = ("0x" + c * 64 for c in "de")
T0 = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc)

# The old WalletMarket rows: (address, condition_id, n_trades,
# usd_buy, usd_sell, cash, tok1) — usd_vol is their buy + sell
LEDGER = [(W1, M1, 3, 10.0, 2.5, -7.5, 12.0), (W2, M1, 1, 4.0, 0.0, -4.0, 8.0), (W1, M2, 2, 0.0, 6.0, 6.0, -9.0)]








############################################################
# RekeyMigrationTests
############################################################

class RekeyMigrationTests(TransactionTestCase):

    def setUp(self):
        MigrationExecutor(connection).migrate(OLD)
        self.market_ids = {cid: Market.objects.create(condition_id=cid, source="chain").id for cid in (M1, M2)}
        self.load()
        MigrationExecutor(connection).migrate(NEW)


    # To the latest migrations, which end with 0016 dropping the
    # *_old tables — the flush between tests would not empty
    # them (they are no model's)
    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())






    ############################################################
    # RekeyMigrationTests.load / execute / rows
    ############################################################
    #
    # The old-shape rows (every NOT NULL column spelled out:
    # Django defaults are not database defaults), one raw
    # statement, and a table's rows as sorted tuples.
    ############################################################

    def load(self):
        for address, cid, n, buy, sell, cash, tok1 in LEDGER:
            self.execute("""
                INSERT INTO analytics_walletmarket (address, condition_id, n_trades, n_maker, usd_vol, usd_maker,
                    usd_buy, usd_sell, cash, tok1, usd_long1, usd_short1, tok_long1, tok_short1, ptok_long1,
                    ptok_short1, first_at, last_at)
                VALUES (%s, %s, %s, 1, %s, 1.0, %s, %s, %s, %s, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, %s, %s)
            """, [address, cid, n, buy + sell, buy, sell, cash, tok1, T0, T1])
        for cid, category in ((M1, "sports"), (M2, "")):
            self.execute("""
                INSERT INTO analytics_marketstats (condition_id, category, n_fills, n_rows, volume_usd, first_at,
                                                   last_at, last_price1, updated_at)
                VALUES (%s, %s, 4, 8, 100.0, %s, %s, 0.4, %s)
            """, [cid, category, T0, T1, T1])
        self.execute("""
            INSERT INTO analytics_marketsignal (condition_id, n_long, n_short, net_tokens, net_usd_open, net_usd_24h,
                                                taker_usd_24h, bottom_usd_24h, usd_all_24h, last_price1, last_at,
                                                computed_at)
            VALUES (%s, 2, 1, 5.0, 3.0, 1.0, 0.5, -0.5, 9.0, 0.4, %s, %s)
        """, [M1, T1, T1])
        for address, top, tier, tier_ud in ((W1, "sports", "top", ""), (W2, "", "", "")):
            self.execute("""
                INSERT INTO analytics_walletstats (address, n_markets, n_resolved, n_trades, usd_vol, maker_share,
                    pnl_resolved, usd_buy_resolved, roi, win_rate, top_category, updown_share, first_at, last_at,
                    archetype, skill_score, skill_tier, skill_score_ud, skill_tier_ud, informed_score,
                    informed_score_ud, details, updated_at)
                VALUES (%s, 2, 1, 5, 18.5, 0.5, 3.0, 10.0, 0.3, 1.0, %s, 0.0, %s, %s, 'casual', 1.5, %s, NULL, %s,
                        NULL, NULL, '{}', %s)
            """, [address, top, T0, T1, tier, tier_ud, T1])
        for address, updown in ((W1, False), (W2, True)):
            self.execute("""
                INSERT INTO analytics_walletinformed (address, updown, markets, fills, sx, sxx)
                VALUES (%s, %s, 3, 30, 0.2, 0.05)
            """, [address, updown])
        for cid, address in ((M1, W1), (M2, W3)):
            self.execute("INSERT INTO analytics_walletmarkout (condition_id, address, n, mo_sum) VALUES (%s, %s, 2, 0.1)",
                         [cid, address])


    def execute(self, sql, params=None):
        with connection.cursor() as cur:
            cur.execute(sql, params)


    def rows(self, sql, params=None):
        with connection.cursor() as cur:
            cur.execute(sql, params)
            return sorted(cur.fetchall())


    def wallet_ids(self):
        return dict(self.rows("SELECT address, id FROM polyscanner_wallet"))


    def test_every_address_gets_one_wallet(self):
        self.assertEqual(sorted(self.wallet_ids()), [W1, W2, W3])


    def test_the_ledger_lands_on_its_ids_intact(self):
        wallets = self.wallet_ids()
        got = self.rows("""
            SELECT wallet_id, market_id, n_trades, usd_buy, usd_sell, cash, tok1, usd_vol, first_at, last_at
            FROM analytics_walletmarket
        """)
        want = sorted((wallets[a], self.market_ids[c], n, buy, sell, cash, tok1, buy + sell, T0, T1)
                      for a, c, n, buy, sell, cash, tok1 in LEDGER)
        self.assertEqual(got, want)


    def test_the_small_tables_follow_and_empty_strings_become_null(self):
        wallets, markets = self.wallet_ids(), self.market_ids
        self.assertEqual(self.rows("SELECT market_id, category, n_fills FROM analytics_marketstats"),
                         sorted([(markets[M1], "sports", 4), (markets[M2], None, 4)]))
        self.assertEqual(self.rows("SELECT market_id, n_long FROM analytics_marketsignal"), [(markets[M1], 2)])
        self.assertEqual(self.rows("SELECT wallet_id, top_category, skill_tier, skill_tier_ud, archetype"
                                   " FROM analytics_walletstats"),
                         sorted([(wallets[W1], "sports", "top", None, "casual"),
                                 (wallets[W2], None, None, None, "casual")]))
        self.assertEqual(self.rows("SELECT wallet_id, updown, fills FROM analytics_walletinformed"),
                         sorted([(wallets[W1], False, 30), (wallets[W2], True, 30)]))
        self.assertEqual(self.rows("SELECT market_id, wallet_id, n FROM analytics_walletmarkout"),
                         sorted([(markets[M1], wallets[W1], 2), (markets[M2], wallets[W3], 2)]))


    def test_the_old_tables_wait_aside(self):
        self.assertEqual(self.rows("SELECT count(*) FROM analytics_walletmarket_old"), [(3,)])
        self.assertEqual(self.rows("SELECT category FROM analytics_marketstats_old"), [("",), ("sports",)])
        self.assertEqual(self.rows("SELECT count(*) FROM pg_indexes WHERE indexname = 'wm_condition_tok1_idx_old'"),
                         [(1,)])


    def test_the_new_keys_and_checks_refuse_what_they_should(self):
        wallets, markets = self.wallet_ids(), self.market_ids
        refused = [
            ("INSERT INTO analytics_walletmarket (wallet_id, market_id, n_trades, n_maker, usd_maker, usd_buy,"
             " usd_sell, cash, tok1, usd_long1, usd_short1, tok_long1, tok_short1, ptok_long1, ptok_short1,"
             " first_at, last_at) VALUES (%s, 999999, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, now(), now())",
             [wallets[W2]]),
            ("INSERT INTO analytics_walletmarkout (market_id, wallet_id, n, mo_sum) VALUES (%s, 999999, 1, 0)",
             [markets[M1]]),
            ("UPDATE analytics_marketstats SET category = 'gossip' WHERE market_id = %s", [markets[M1]]),
            ("UPDATE analytics_walletstats SET skill_tier = 'mid' WHERE wallet_id = %s", [wallets[W1]]),
            ("INSERT INTO polyscanner_wallet (address) VALUES ('0xABC')", None),
        ]
        for sql, params in refused:
            with self.subTest(sql=sql[:40]), self.assertRaises(IntegrityError), transaction.atomic():
                self.execute(sql, params)


    def test_the_parity_query_sees_a_changed_row(self):
        parity = REKEY.PARITY["WalletMarket"]
        self.assertEqual(self.rows(parity), [(0,)])
        self.execute("UPDATE analytics_walletmarket SET cash = cash + 1 WHERE market_id = %s", [self.market_ids[M2]])
        self.assertEqual(self.rows(parity), [(1,)])


    def test_a_ledger_row_of_an_unknown_market_stops_the_rekey(self):
        MigrationExecutor(connection).migrate(OLD)
        self.execute("""
            INSERT INTO analytics_walletmarket (address, condition_id, n_trades, n_maker, usd_vol, usd_maker, usd_buy,
                usd_sell, cash, tok1, usd_long1, usd_short1, tok_long1, tok_short1, ptok_long1, ptok_short1,
                first_at, last_at)
            VALUES (%s, %s, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, now(), now())
        """, [W1, "0x" + "f" * 64])
        # the NOT NULL market_id refuses the row inside the COPY
        # (a raw psycopg2 call, so its error is psycopg2's)
        with self.assertRaises((IntegrityError, psycopg2.IntegrityError)):
            MigrationExecutor(connection).migrate(NEW)
        # 0014 committed, 0015 rolled back whole: the data is all
        # in the old tables, no rekeyed table exists
        self.assertEqual(self.rows("SELECT count(*) FROM analytics_walletmarket_old"), [(4,)])
        self.assertEqual(self.rows("SELECT to_regclass('analytics_walletmarket')"), [(None,)])
        self.execute("DELETE FROM analytics_walletmarket_old WHERE condition_id = %s", ["0x" + "f" * 64])


    def test_the_way_back_restores_the_old_tables(self):
        MigrationExecutor(connection).migrate(OLD)
        self.assertEqual(self.rows("SELECT address, condition_id, n_trades, usd_vol, cash FROM analytics_walletmarket"),
                         sorted((a, c, n, buy + sell, cash) for a, c, n, buy, sell, cash, _ in LEDGER))
        self.assertEqual(self.rows("SELECT condition_id, category FROM analytics_marketstats"),
                         sorted([(M1, "sports"), (M2, "")]))
        self.assertEqual(self.rows("SELECT to_regclass('polyscanner_wallet'), to_regclass('analytics_walletmarket_old')"),
                         [(None, None)])
        self.assertEqual(self.rows("SELECT count(*) FROM pg_indexes WHERE indexname = 'wm_condition_tok1_idx'"), [(1,)])


    def test_0016_drops_the_old_tables_and_the_way_back_still_finds_them(self):
        MigrationExecutor(connection).migrate(LATEST)
        self.assertEqual(self.rows(f"SELECT count(*) FROM pg_class WHERE relname = ANY(%s)",
                                   [[table + "_old" for table in SET_ASIDE]]), [(0,)])
        MigrationExecutor(connection).migrate(OLD)
        self.assertEqual(self.rows("SELECT count(*) FROM analytics_walletmarket"), [(0,)])
        self.assertEqual(self.rows("SELECT count(*) FROM pg_indexes WHERE indexname = 'wm_condition_tok1_idx'"), [(1,)])
        self.assertEqual(self.rows("SELECT column_name FROM information_schema.columns"
                                   " WHERE table_name = 'analytics_marketstats' AND column_name = 'condition_id'"),
                         [("condition_id",)])


    def test_0018_puts_the_keys_first_and_the_rows_in_key_order(self):
        ledger = self.rows("SELECT wallet_id, market_id, n_trades, usd_buy, usd_sell, cash, tok1, usd_vol"
                           " FROM analytics_walletmarket")
        stats = self.rows("SELECT market_id, category, n_fills FROM analytics_marketstats")
        schema = self.rows(SCHEMA_SQL, {"tables": list(KEYS)})
        MigrationExecutor(connection).migrate(KEYS_FIRST)
        self.assertEqual(self.rows(SCHEMA_SQL, {"tables": list(KEYS)}), schema)
        # 0015 built beside the *_old tables, which held the plain
        # names, and got *_not_null1; 0018 builds once 0017 has
        # set every old name aside
        self.assertEqual(self.rows("""
            SELECT k.conname::text FROM pg_constraint k JOIN pg_class t ON t.oid = k.conrelid
            WHERE k.contype = 'n' AND t.relname = ANY(%s) AND k.conname <> t.relname || '_' || (
                SELECT a.attname FROM pg_attribute a WHERE a.attrelid = t.oid AND a.attnum = k.conkey[1]
            ) || '_not_null'
        """, [list(KEYS)]), [])
        for table, keys in KEYS.items():
            with self.subTest(table=table):
                self.assertEqual(self.rows("SELECT ordinal_position, column_name FROM information_schema.columns"
                                           " WHERE table_name = %s AND ordinal_position <= %s", [table, len(keys)]),
                                 list(enumerate(keys, start=1)))
        declared = KEYS_FIRST_MODULE.ORDER["WalletStats"]
        self.assertEqual([c for _, c in self.rows("SELECT ordinal_position, column_name FROM information_schema.columns"
                                                  " WHERE table_name = 'analytics_walletstats'")], declared)
        self.assertEqual(self.rows("SELECT wallet_id, market_id, n_trades, usd_buy, usd_sell, cash, tok1, usd_vol"
                                   " FROM analytics_walletmarket"), ledger)
        self.assertEqual(self.rows("SELECT market_id, category, n_fills FROM analytics_marketstats"), stats)
        with connection.cursor() as cur:
            cur.execute("SELECT wallet_id, market_id FROM analytics_walletmarket ORDER BY ctid")
            physical = cur.fetchall()
        self.assertEqual(physical, sorted(physical))
        self.assertEqual(self.rows("SELECT count(*) FROM pg_class WHERE relname LIKE '%%_keys_last'"), [(0,)])
