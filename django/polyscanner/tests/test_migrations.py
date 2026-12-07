############################################################
#  [*] Migration tests — 0011 to 0015 over data, 0019, 0021,
#  0022
#
#  The other tests meet the migrations on an empty database,
#  where a data migration has nothing to do — so its INSERT
#  never meets a NOT NULL column it forgot. These start from
#  the schema production had before them (polyscanner 0010),
#  load a little of every case its catalog held on
#  2026-10-29, and run the deploy's sequence:
#
#    - a seed event whose markets carry their neg-risk group
#      id, with a chain question of the same group
#    - a seed event no market names a group for, named by a
#      chain group's MarketPrepared (its Gamma event id)
#    - a seed event that holds a group already, named by
#      another group — which then gets an event of its own,
#      without the Gamma id
#    - a chain group with its MarketPrepared, one without
#      (an untitled event), two groups naming one Gamma id
#    - a plain chain market (no event), and the closed flag
#      of resolved and unresolved Gamma rows
#
#  0011 must link every one as the checks of the deploy
#  script expect; 0012 and 0013 then drop the columns it
#  read, the links intact. 0014 then gives every market
#  MarketStats knows a catalog row, stubs for the ones the
#  catalog lacks, and 0015 turns the catalog's empty
#  strings into NULL, drops the outcomes JSON for the token
#  labels and declares the keys and CHECKs — and back again.
#  0019 runs a second time over the index it built, as on
#  production, and leaves it alone. 0021 swaps the names of
#  the old trades hypertable and the compact one over rows
#  in both — a compressed chunk each, their candles
#  materialized — and must carry every name and policy
#  across, and back. 0022 then drops the old table and its
#  candles, and its reverse must build them again, empty,
#  for 0021's reverse to rename; a drop that loses a
#  deadlock must be tried again. Each test migrates the test
#  database back first and forward to the latest migrations
#  after it.
############################################################


import json

from datetime import datetime, timedelta, timezone
from importlib import import_module
from unittest import mock

from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TransactionTestCase

BEFORE = [("polyscanner", "0010_trades_columnstore_layout")]
EVENTS = [("polyscanner", "0011_neg_risk_group_events")]
BEFORE_STUBS = [("polyscanner", "0013_drop_trades_gamma_ids")]
STUBS = [("polyscanner", "0014_tape_stub_markets")]
NULLS = [("polyscanner", "0015_catalog_nulls_and_keys")]
COMPACT_BUILT = [("polyscanner", "0020_trades_compact_build"), ("analytics", "0019_candles_compact_build")]
SWITCHED = [("polyscanner", "0021_trades_compact_switch")]
DROPPED = [("polyscanner", "0022_trades_old_drop")]
TEXTS = ("slug", "question", "description", "question_id", "oracle", "gamma_id")

# neg-risk group ids (bytes32 hex, the question index byte 00)
G1, G2, G3, G4, G5, G6, G7, G8 = ("0x" + f"{n:02x}" * 31 + "00" for n in range(0xa1, 0xa9))








############################################################
# cid
############################################################
#
# The condition id of test market n.
#
# Used by:
#   - CatalogMigrationTests (below)
############################################################

def cid(n):
    return "0x" + f"{n:064x}"








############################################################
# CatalogMigrationTests
############################################################

class CatalogMigrationTests(TransactionTestCase):

    def setUp(self):
        MigrationExecutor(connection).migrate(BEFORE)
        self.load()
        MigrationExecutor(connection).migrate(EVENTS)


    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())






    ############################################################
    # CatalogMigrationTests.load / event / market / resolve
    ############################################################
    #
    # The 0010-era rows, every NOT NULL column spelled out as
    # the importer and discovery wrote them: seed events
    # (Gamma id, slug, title, the rest empty), Gamma and chain
    # markets (a chain neg-risk question carries its group id
    # and, where discovery saw the group's MarketPrepared,
    # raw_data.neg_risk_event), resolutions.
    ############################################################

    def load(self):
        self.e1 = self.event("100", "Seed event with a group")
        self.e2 = self.event("200", "Seed event named by a chain group")
        self.e3 = self.event("300", "Seed event holding a group already")
        self.market(1, "gamma", event=self.e1, group=G1)
        self.market(2, "gamma", event=self.e1, group=G1)
        self.market(3, "chain", group=G1)
        self.market(4, "chain", group=G2, info={"title": "On chain", "gamma_event_id": "200", "fee_bips": 0})
        self.market(5, "gamma", event=self.e3, group=G3)
        self.market(6, "chain", group=G4, info={"title": "Names a held id", "gamma_event_id": "300", "fee_bips": 0})
        self.market(7, "chain", group=G5, info={"title": "A new event", "gamma_event_id": "500", "fee_bips": 0})
        self.market(8, "chain", group=G5, info={"title": "A new event", "gamma_event_id": "500", "fee_bips": 0})
        self.market(9, "chain", group=G6)
        self.market(10, "chain", group=G7, info={"title": "First claim", "gamma_event_id": "700", "fee_bips": 0})
        self.market(11, "chain", group=G8, info={"title": "Second claim", "gamma_event_id": "700", "fee_bips": 0})
        self.market(12, "chain")
        self.resolve(self.market(13, "gamma", event=self.e1, closed=False))
        self.market(14, "gamma", event=self.e1, closed=False)
        self.market(15, "gamma", event=self.e1, closed=True)


    def event(self, gamma_id, title):
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO polyscanner_event (polymarket_id, slug, title, description, category, start_date, end_date,
                                               active, closed, volume, liquidity, neg_risk, raw_data, created_at,
                                               updated_at)
                VALUES (%s, %s, %s, '', '', NULL, NULL, true, false, 0, 0, false, '{}', now(), now())
                RETURNING id
            """, [gamma_id, f"event-{gamma_id}", title])
            return cur.fetchone()[0]


    def market(self, n, source, event=None, group="", info=None, closed=False):
        raw = {"neg_risk_index": 0, "neg_risk_event": info} if info else ({"neg_risk_index": 0} if group else {})
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO polyscanner_market (condition_id, slug, question, outcomes, outcome_prices, clob_token_ids,
                                                volume, liquidity, active, closed, neg_risk, tick_size, raw_data,
                                                created_at, updated_at, event_id, archived, created_block, description,
                                                gamma_id, neg_risk_market_id, oracle, outcome_slot_count, question_id,
                                                source)
                VALUES (%s, '', %s, '["Yes", "No"]', '[]', '[]', 0, 0, true, %s, %s, 0.01, %s, now(), now(), %s,
                        false, NULL, '', '', %s, '', 2, '', %s)
                RETURNING id
            """, [cid(n), f"Question {n}?", closed, bool(group), json.dumps(raw), event, group, source])
            return cur.fetchone()[0]


    def resolve(self, market_id):
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO polyscanner_marketresolution (market_id, payout_numerators, winning_index, resolved_block,
                                                          resolved_at, source, updated_at)
                VALUES (%s, '[1, 0]', 0, 1, now(), 'chain', now())
            """, [market_id])






    ############################################################
    # CatalogMigrationTests.events_of / group_event
    ############################################################
    #
    # Each test market's event id, and one group's event as
    # (id, polymarket_id, title).
    ############################################################

    def events_of(self):
        with connection.cursor() as cur:
            cur.execute("SELECT condition_id, event_id FROM polyscanner_market")
            return {condition: event for condition, event in cur.fetchall()}


    def group_event(self, group):
        with connection.cursor() as cur:
            cur.execute("SELECT id, polymarket_id, title FROM polyscanner_event WHERE neg_risk_market_id = %s", [group])
            return cur.fetchone()


    def test_every_group_is_one_event_and_every_question_points_at_it(self):
        events = self.events_of()
        self.assertEqual(self.group_event(G1)[0], self.e1)
        self.assertEqual(events[cid(3)], self.e1)
        self.assertEqual(self.group_event(G2), (self.e2, "200", "Seed event named by a chain group"))
        self.assertEqual(events[cid(4)], self.e2)
        self.assertEqual(self.group_event(G3)[0], self.e3)
        own = self.group_event(G4)
        self.assertEqual(own[1:], (None, "Names a held id"))
        self.assertEqual(events[cid(6)], own[0])
        fresh = self.group_event(G5)
        self.assertEqual(fresh[1:], ("500", "A new event"))
        self.assertEqual((events[cid(7)], events[cid(8)]), (fresh[0], fresh[0]))
        self.assertEqual(self.group_event(G6)[1:], (None, ""))
        self.assertEqual(events[cid(9)], self.group_event(G6)[0])
        self.assertEqual((self.group_event(G7)[1], self.group_event(G8)[1]), ("700", None))
        self.assertIsNone(events[cid(12)])
        with connection.cursor() as cur:
            cur.execute("SELECT count(*) FROM polyscanner_event")
            self.assertEqual(cur.fetchone()[0], 3 + 5)


    def test_the_deploy_checks_pass(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT (SELECT count(*) FROM polyscanner_market WHERE neg_risk_market_id <> '' AND event_id IS NULL),
                       (SELECT count(*) FROM polyscanner_market m JOIN polyscanner_event e ON e.id = m.event_id
                        WHERE m.source = 'chain' AND m.neg_risk_market_id <> ''
                          AND e.neg_risk_market_id IS DISTINCT FROM m.neg_risk_market_id),
                       (SELECT count(*) FROM (SELECT DISTINCT neg_risk_market_id FROM polyscanner_market
                                              WHERE neg_risk_market_id <> '') g
                        WHERE NOT EXISTS (SELECT 1 FROM polyscanner_event e
                                          WHERE e.neg_risk_market_id = g.neg_risk_market_id)),
                       (SELECT count(*) FROM polyscanner_market m
                        JOIN polyscanner_marketresolution r ON r.market_id = m.id WHERE NOT m.closed)
            """)
            self.assertEqual(cur.fetchone(), (0, 0, 0, 0))


    def test_a_resolution_closes_its_market_and_nothing_else_moves(self):
        with connection.cursor() as cur:
            cur.execute("SELECT condition_id, closed FROM polyscanner_market WHERE condition_id = ANY(%s)",
                        [[cid(13), cid(14), cid(15)]])
            self.assertEqual(dict(cur.fetchall()), {cid(13): True, cid(14): False, cid(15): True})


    def test_the_drops_keep_the_links(self):
        before = self.events_of()
        MigrationExecutor(connection).migrate([("polyscanner", "0013_drop_trades_gamma_ids")])
        self.assertEqual(self.events_of(), before)
        with connection.cursor() as cur:
            cur.execute("""
                SELECT table_name, column_name FROM information_schema.columns
                WHERE (table_name = 'polyscanner_market' AND column_name IN ('raw_data', 'neg_risk_market_id',
                                                                              'clob_token_ids', 'volume'))
                   OR (table_name = 'polyscanner_event' AND column_name IN ('description', 'raw_data', 'category'))
                   OR (table_name = 'trades' AND column_name IN ('market_id', 'event_id'))
            """)
            self.assertEqual(cur.fetchall(), [])








############################################################
# TapeStubMigrationTests
############################################################
#
# 0014 over a catalog that lacks two of the three markets
# MarketStats knows: each missing one gets its stub, the
# known one is left alone, and the deploy check (traded
# markets without a catalog row) reads 0 — also after the
# migration runs a second time. Back at 0013 analytics is
# back before its rekey too (its 0014 needs polyscanner
# 0018), so MarketStats is written as it was then — keyed
# by condition id, uncategorized as '' — in raw SQL, like
# the catalog: today's model is the rekeyed table.
############################################################

class TapeStubMigrationTests(TransactionTestCase):

    def setUp(self):
        MigrationExecutor(connection).migrate(BEFORE_STUBS)
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO polyscanner_market (condition_id, source, slug, question, description, outcomes, closed,
                                                neg_risk, question_id, oracle, created_block, gamma_id, event_id,
                                                created_at, updated_at)
                VALUES (%s, 'gamma', 'known', 'Known?', '', '["Yes", "No"]', true, false, '', '', NULL, '7', NULL,
                        now(), now())
            """, [cid(1)])
            for n in (1, 2, 3):
                cur.execute("""
                    INSERT INTO analytics_marketstats (condition_id, category, n_fills, n_rows, volume_usd, first_at,
                                                       last_at, last_price1, updated_at)
                    VALUES (%s, '', %s, 0, 0, now(), now(), NULL, now())
                """, [cid(n), n])
        MigrationExecutor(connection).migrate(STUBS)


    # Forward again, the MarketStats rows of setUp pass through
    # analytics_marketstats_old (0014 sets the table aside),
    # which analytics 0016 then drops — no model's table keeps
    # them past the test
    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())






    ############################################################
    # TapeStubMigrationTests.markets / missing
    ############################################################
    #
    # The catalog as (source, question, outcomes as JSON text,
    # closed, event_id) per condition id, and the deploy
    # check's count.
    ############################################################

    def markets(self):
        with connection.cursor() as cur:
            cur.execute("SELECT condition_id, source, question, outcomes::text, closed, event_id FROM polyscanner_market")
            return {row[0]: row[1:] for row in cur.fetchall()}


    def missing(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT count(*) FROM analytics_marketstats s
                WHERE NOT EXISTS (SELECT 1 FROM polyscanner_market m WHERE m.condition_id = s.condition_id)
            """)
            return cur.fetchone()[0]


    def test_every_traded_market_has_a_catalog_row(self):
        self.assertEqual(self.markets(), {
            cid(1): ("gamma", "Known?", '["Yes", "No"]', True, None),
            cid(2): ("tape", "", "[]", False, None),
            cid(3): ("tape", "", "[]", False, None),
        })
        self.assertEqual(self.missing(), 0)


    def test_a_second_run_adds_nothing(self):
        before = self.markets()
        MigrationExecutor(connection).migrate(BEFORE_STUBS)
        MigrationExecutor(connection).migrate(STUBS)
        self.assertEqual(self.markets(), before)








############################################################
# CatalogNullsMigrationTests
############################################################
#
# 0015 over the 0014 catalog and back: a Gamma market with
# two empty chain columns, a chain market with an empty
# slug, description and Gamma id, a tape stub with nothing,
# token labels with Gamma's stray spaces, a titled and an
# untitled event. Forward, every empty string is NULL, the
# labels are trimmed, the outcomes JSON is gone and the new
# keys and CHECKs refuse what they should; back, the empty
# strings return and outcomes is rebuilt from the labels.
############################################################

class CatalogNullsMigrationTests(TransactionTestCase):

    def setUp(self):
        MigrationExecutor(connection).migrate(STUBS)
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO polyscanner_event (polymarket_id, neg_risk_market_id, slug, title, created_at, updated_at)
                VALUES ('11', NULL, 'titled', 'Titled', now(), now()), (NULL, %s, NULL, '', now(), now())
            """, [G1])
            for n, source, texts, outcomes in (
                (1, "gamma", ("nba-x", "Q1?", "Rules.", "", "", "77"), '["Yes", "No"]'),
                (2, "chain", ("", "Q2?", "", "0x" + "ab" * 32, "0x" + "cd" * 20, ""), '["Up", "Down"]'),
                (3, "tape", ("", "", "", "", "", ""), "[]"),
            ):
                cur.execute(f"""
                    INSERT INTO polyscanner_market (condition_id, source, {", ".join(TEXTS)}, outcomes, closed,
                                                    neg_risk, created_block, event_id, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, false, false, NULL, NULL, now(), now())
                    RETURNING id
                """, [cid(n), source, *texts, outcomes])
                market = cur.fetchone()[0]
                if n < 3:
                    names = [" Yes", "No "] if n == 1 else ["Up", "Down"]
                    for index, name in enumerate(names):
                        cur.execute("""
                            INSERT INTO polyscanner_markettoken (token_id, market_id, outcome, outcome_index)
                            VALUES (%s, %s, %s, %s)
                        """, [10 * n + index, market, name, index])
        MigrationExecutor(connection).migrate(NULLS)


    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())






    ############################################################
    # CatalogNullsMigrationTests.texts / labels / column_exists
    ############################################################
    #
    # The six text columns per condition id, each market's
    # token labels in outcome order, and whether a column is
    # in the schema.
    ############################################################

    def texts(self):
        with connection.cursor() as cur:
            cur.execute(f"SELECT condition_id, {', '.join(TEXTS)} FROM polyscanner_market")
            return {row[0]: row[1:] for row in cur.fetchall()}


    def labels(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT m.condition_id, array_agg(t.outcome ORDER BY t.outcome_index)
                FROM polyscanner_market m JOIN polyscanner_markettoken t ON t.market_id = m.id GROUP BY 1
            """)
            return dict(cur.fetchall())


    def column_exists(self, table, column):
        with connection.cursor() as cur:
            cur.execute("SELECT count(*) FROM information_schema.columns WHERE table_name = %s AND column_name = %s",
                        [table, column])
            return cur.fetchone()[0] == 1


    def test_empty_strings_become_null_and_labels_are_trimmed(self):
        self.assertEqual(self.texts(), {
            cid(1): ("nba-x", "Q1?", "Rules.", None, None, "77"),
            cid(2): (None, "Q2?", None, "0x" + "ab" * 32, "0x" + "cd" * 20, None),
            cid(3): (None, None, None, None, None, None),
        })
        self.assertEqual(self.labels(), {cid(1): ["Yes", "No"], cid(2): ["Up", "Down"]})
        self.assertFalse(self.column_exists("polyscanner_market", "outcomes"))
        with connection.cursor() as cur:
            cur.execute("SELECT title FROM polyscanner_event ORDER BY title NULLS LAST")
            self.assertEqual([row[0] for row in cur.fetchall()], ["Titled", None])


    def test_the_new_rules_refuse_what_they_should(self):
        refused = [
            ("UPDATE polyscanner_market SET question = '' WHERE condition_id = %s", [cid(3)]),
            ("UPDATE polyscanner_market SET slug = '' WHERE condition_id = %s", [cid(3)]),
            ("UPDATE polyscanner_market SET source = 'subgraph' WHERE condition_id = %s", [cid(3)]),
            ("UPDATE polyscanner_event SET title = '' WHERE polymarket_id = '11'", []),
            ("UPDATE polyscanner_marketresolution SET source = 'gamma'", []),
            ("""INSERT INTO polyscanner_markettoken (token_id, market_id, outcome, outcome_index)
                SELECT 99, market_id, 'Again', 0 FROM polyscanner_markettoken WHERE token_id = 10""", []),
        ]
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO polyscanner_marketresolution (market_id, payout_numerators, winning_index, resolved_block,
                                                          resolved_at, source, updated_at)
                SELECT id, '[1, 0]', 0, 1, now(), 'chain', now() FROM polyscanner_market WHERE condition_id = %s
            """, [cid(1)])
        for sql, params in refused:
            with self.subTest(sql=sql.split()[0:3]), self.assertRaises(IntegrityError), transaction.atomic():
                with connection.cursor() as cur:
                    cur.execute(sql, params)


    def test_the_reverse_restores_the_old_catalog(self):
        MigrationExecutor(connection).migrate(STUBS)
        self.assertEqual(self.texts(), {
            cid(1): ("nba-x", "Q1?", "Rules.", "", "", "77"),
            cid(2): ("", "Q2?", "", "0x" + "ab" * 32, "0x" + "cd" * 20, ""),
            cid(3): ("", "", "", "", "", ""),
        })
        with connection.cursor() as cur:
            cur.execute("SELECT condition_id, outcomes::text FROM polyscanner_market")
            self.assertEqual(dict(cur.fetchall()), {cid(1): '["Yes", "No"]', cid(2): '["Up", "Down"]', cid(3): "[]"})
            cur.execute("SELECT title FROM polyscanner_event ORDER BY title")
            self.assertEqual([row[0] for row in cur.fetchall()], ["", "Titled"])
            cur.execute("SELECT count(*) FROM pg_indexes WHERE indexname IN %s",
                        [("polyscanner_market_slug_d08ca462", "polyscanner_markettoken_market_id_eefb0274")])
            self.assertEqual(cur.fetchone()[0], 2)








############################################################
# UnattributedIndexMigrationTests
############################################################
#
# 0019 over the index it finds: a database built from the
# migrations has it from 0019 itself; back to 0018 (whose
# reverse keeps the index) and forward again is production's
# case — the index is there, prepare_chain_backfill's — and
# must stay exactly as it was, no second index beside it.
############################################################

class UnattributedIndexMigrationTests(TransactionTestCase):

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())






    ############################################################
    # UnattributedIndexMigrationTests.definitions
    ############################################################
    #
    # The definitions of the indexes on trades over token_id
    # alone — the one 0019 builds and any twin of it.
    ############################################################

    def definitions(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT indexdef FROM pg_indexes
                WHERE tablename = 'trades' AND indexdef LIKE '%(token_id)%' ORDER BY indexname
            """)
            return [row[0] for row in cur.fetchall()]


    def test_a_second_run_keeps_the_index_it_finds(self):
        built = ["CREATE INDEX trades_unattributed_idx ON public.trades USING btree (token_id) "
                 "WHERE (condition_id IS NULL)"]
        self.assertEqual(self.definitions(), built)
        MigrationExecutor(connection).migrate([("polyscanner", "0018_wallet")])
        self.assertEqual(self.definitions(), built)
        MigrationExecutor(connection).migrate([("polyscanner", "0019_trades_unattributed_index")])
        self.assertEqual(self.definitions(), built)








############################################################
# TwoTradesTablesCase
############################################################
#
# The state the deploy ran 0021 in, for the tests of 0021
# and 0022: the old trades table and the compact one each
# holding a week, compressed, their candles materialized.
# The fill is the same in both but for its dollars (10 in
# the old table, 30 in the compact one), so every read tells
# which table answered. Holds no test of its own; the latest
# migrations it returns to have dropped the old table, so
# only the compact one is left to empty.
#
# Used by:
#   - TradesSwitchMigrationTests (below)
#   - TradesDropMigrationTests (below)
############################################################

class TwoTradesTablesCase(TransactionTestCase):

    def setUp(self):
        MigrationExecutor(connection).migrate(COMPACT_BUILT)
        week = timedelta(days=7)
        epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
        self.at = epoch + (datetime.now(timezone.utc) - 10 * week - epoch) // week * week + timedelta(days=1)
        with connection.cursor() as cur:
            self.empty(cur, "trades", "trades_compact")
            cur.execute("INSERT INTO polyscanner_wallet (address) VALUES (%s) RETURNING id", ["0x" + "b1" * 20])
            wallet = cur.fetchone()[0]
            cur.execute("""
                INSERT INTO trades (time, block_number, tx_hash, log_index, address, role, direction, usd_amount,
                                    token_amount, price, condition_id, nonusdc_side, source)
                VALUES (%s, 1, %s, 0, %s, 'maker', 'BUY', 10, 20, 0.5, 'c1', 'token1', 1)
            """, [self.at, "ab" * 32, "0x" + "b1" * 20])
            cur.execute("""
                INSERT INTO trades_compact (time, block_number, tx, log_index, wallet_id, role, direction, usd_micro,
                                            token_micro, price, condition_id, nonusdc_side, source)
                VALUES (%s, 1, %s, 0, %s, 'maker', 'BUY', 30000000, 60000000, 0.5, 'c1', 'token1', 1)
            """, [self.at, bytes.fromhex("ab" * 32), wallet])
            for table, candles in (("trades", "market_candles_1h"), ("trades_compact", "market_candles_1h_compact")):
                cur.execute(f"SELECT compress_chunk(c) FROM show_chunks('{table}') c")
                cur.execute(f"CALL refresh_continuous_aggregate('{candles}', %s, %s)",
                            [self.at - timedelta(days=1), self.at + timedelta(days=1)])


    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        with connection.cursor() as cur:
            self.empty(cur, "trades")


    def empty(self, cur, *tables):
        for table in tables:
            cur.execute(f"SELECT drop_chunks('{table}', older_than => now() + INTERVAL '100 years')")






    ############################################################
    # TwoTradesTablesCase.names / dollars / policies
    ############################################################
    #
    # What the catalog and the tables say: the index and NOT
    # NULL constraint names of a table; the dollars a table and
    # a candles view hold; the policies as (procedure, the
    # relation it serves).
    ############################################################

    def names(self, table):
        with connection.cursor() as cur:
            cur.execute("SELECT indexname FROM pg_indexes WHERE tablename = %s", [table])
            indexes = {row[0] for row in cur.fetchall()}
            cur.execute("SELECT conname FROM pg_constraint WHERE conrelid = %s::regclass AND contype = 'n'", [table])
            return indexes, {row[0] for row in cur.fetchall()}


    def dollars(self, table, candles):
        with connection.cursor() as cur:
            cur.execute(f"SELECT (SELECT sum(usd_amount) FROM {table}), (SELECT sum(volume_usd) FROM {candles})")
            return cur.fetchone()


    def policies(self):
        with connection.cursor() as cur:
            cur.execute("SELECT proc_name, hypertable_name FROM timescaledb_information.jobs "
                        "WHERE hypertable_name LIKE 'trades%%' OR hypertable_name LIKE 'market_candles%%'")
            return set(cur.fetchall())








############################################################
# TradesSwitchMigrationTests
############################################################
#
# 0021 over the two tables: the compact one must take every
# name and policy of the old, and give them back.
############################################################

class TradesSwitchMigrationTests(TwoTradesTablesCase):

    def test_the_compact_table_takes_every_name(self):
        MigrationExecutor(connection).migrate(SWITCHED)
        self.assertEqual(self.dollars("trades", "market_candles_1h"), (30.0, 30.0))
        self.assertEqual(self.dollars("trades_old", "market_candles_1h_old"), (10.0, 10.0))
        indexes, not_nulls = self.names("trades")
        self.assertEqual(indexes, {"trades_time_idx", "trades_condition_time_idx", "trades_unattributed_idx"})
        self.assertEqual(not_nulls, {f"trades_{column}_not_null" for column in (
            "time", "block_number", "tx", "log_index", "wallet_id", "role", "direction")})
        indexes, not_nulls = self.names("trades_old")
        self.assertEqual(indexes,
                         {"trades_old_time_idx", "trades_old_condition_time_idx", "trades_old_unattributed_idx"})
        self.assertEqual(not_nulls, {f"trades_old_{column}_not_null" for column in (
            "time", "block_number", "tx_hash", "log_index", "address", "role", "direction")})
        with connection.cursor() as cur:
            cur.execute("SELECT view_name, hypertable_name FROM timescaledb_information.continuous_aggregates "
                        "WHERE view_name LIKE 'market_candles%%' ORDER BY 1")
            self.assertEqual(cur.fetchall(), [("market_candles_1h", "trades"), ("market_candles_1h_old", "trades_old")])
            cur.execute("SELECT hypertable_name, count(*) FILTER (WHERE is_compressed) "
                        "FROM timescaledb_information.chunks WHERE hypertable_name LIKE 'trades%%' "
                        "GROUP BY 1 ORDER BY 1")
            self.assertEqual(cur.fetchall(), [("trades", 1), ("trades_old", 1)])


    def test_the_policies_follow_the_names(self):
        # the candles' refresh policy is every database's; the
        # compression policy only production's (its loader's)
        self.assertEqual(self.policies(), {("policy_refresh_continuous_aggregate", "market_candles_1h")})
        MigrationExecutor(connection).migrate(SWITCHED)
        self.assertEqual(self.policies(), {("policy_refresh_continuous_aggregate", "market_candles_1h")})
        MigrationExecutor(connection).migrate(COMPACT_BUILT)
        with connection.cursor() as cur:
            cur.execute("SELECT add_compression_policy('trades', compress_after => INTERVAL '7 days')")
        MigrationExecutor(connection).migrate(SWITCHED)
        self.assertEqual(self.policies(), {("policy_refresh_continuous_aggregate", "market_candles_1h"),
                                           ("policy_compression", "trades")})
        self.assertEqual(self.dollars("trades", "market_candles_1h"), (30.0, 30.0))
        with connection.cursor() as cur:
            cur.execute("SELECT remove_compression_policy('trades')")


    def test_the_reverse_puts_the_old_table_back(self):
        before = self.names("trades"), self.names("trades_compact")
        MigrationExecutor(connection).migrate(SWITCHED)
        MigrationExecutor(connection).migrate(COMPACT_BUILT)
        self.assertEqual((self.names("trades"), self.names("trades_compact")), before)
        self.assertEqual(self.dollars("trades", "market_candles_1h"), (10.0, 10.0))
        self.assertEqual(self.dollars("trades_compact", "market_candles_1h_compact"), (30.0, 30.0))
        self.assertEqual(self.policies(), {("policy_refresh_continuous_aggregate", "market_candles_1h")})








############################################################
# TradesDropMigrationTests
############################################################
#
# 0022 over the switched tables: the old table and its
# candles must go and leave the compact ones as they were —
# rows, candles, policy — also when a first run stopped
# after the view; and the reverse must build an empty old
# table that 0021's reverse can give the name trades again,
# fit for a fill of the old layout.
############################################################

class TradesDropMigrationTests(TwoTradesTablesCase):

    def setUp(self):
        super().setUp()
        MigrationExecutor(connection).migrate(SWITCHED)


    def relations(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT relname FROM pg_class
                WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'v')
                  AND (relname LIKE 'trades%%' OR relname LIKE 'market_candles%%')
                ORDER BY 1
            """)
            return [row[0] for row in cur.fetchall()]


    def test_the_old_table_and_its_candles_go(self):
        self.assertEqual(self.relations(), ["market_candles_1h", "market_candles_1h_old", "trades", "trades_old"])
        MigrationExecutor(connection).migrate(DROPPED)
        self.assertEqual(self.relations(), ["market_candles_1h", "trades"])
        self.assertEqual(self.dollars("trades", "market_candles_1h"), (30.0, 30.0))
        self.assertEqual(self.policies(), {("policy_refresh_continuous_aggregate", "market_candles_1h")})
        with connection.cursor() as cur:
            cur.execute("SELECT hypertable_name FROM timescaledb_information.hypertables "
                        "WHERE hypertable_name LIKE 'trades%%'")
            self.assertEqual(cur.fetchall(), [("trades",)])
            cur.execute("SELECT view_name, hypertable_name FROM timescaledb_information.continuous_aggregates "
                        "WHERE view_name LIKE 'market_candles%%'")
            self.assertEqual(cur.fetchall(), [("market_candles_1h", "trades")])


    def test_a_run_that_stopped_after_the_view_can_be_repeated(self):
        with connection.cursor() as cur:
            cur.execute("DROP MATERIALIZED VIEW market_candles_1h_old")
        MigrationExecutor(connection).migrate(DROPPED)
        self.assertEqual(self.relations(), ["market_candles_1h", "trades"])
        self.assertEqual(self.dollars("trades", "market_candles_1h"), (30.0, 30.0))


    def test_the_reverse_builds_an_empty_old_table_0021_can_rename_back(self):
        MigrationExecutor(connection).migrate(DROPPED)
        MigrationExecutor(connection).migrate(SWITCHED)
        indexes, not_nulls = self.names("trades_old")
        self.assertEqual(indexes,
                         {"trades_old_time_idx", "trades_old_condition_time_idx", "trades_old_unattributed_idx"})
        self.assertEqual(not_nulls, {f"trades_old_{column}_not_null" for column in (
            "time", "block_number", "tx_hash", "log_index", "address", "role", "direction")})
        self.assertEqual(self.dollars("trades_old", "market_candles_1h_old"), (None, None))
        self.assertEqual(self.dollars("trades", "market_candles_1h"), (30.0, 30.0))
        with connection.cursor() as cur:
            cur.execute("SELECT view_name, hypertable_name FROM timescaledb_information.continuous_aggregates "
                        "WHERE view_name LIKE 'market_candles%%' ORDER BY 1")
            self.assertEqual(cur.fetchall(), [("market_candles_1h", "trades"), ("market_candles_1h_old", "trades_old")])
        # below 0021 the rebuilt table is trades: it takes a fill
        # of the old layout, compresses it, and its candles see it
        MigrationExecutor(connection).migrate(COMPACT_BUILT)
        self.assertEqual(self.dollars("trades_compact", "market_candles_1h_compact"), (30.0, 30.0))
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO trades (time, block_number, tx_hash, log_index, address, role, direction, usd_amount,
                                    token_amount, price, condition_id, nonusdc_side, token_id, counterparty, fee,
                                    exchange, source)
                VALUES (%s, 1, %s, 0, %s, 'maker', 'BUY', 10, 20, 0.5, 'c1', 'token1', 77, %s, 0.01, 3, 1)
            """, [self.at, "ab" * 32, "0x" + "b1" * 20, "0x" + "b2" * 20])
            cur.execute("SELECT compress_chunk(c) FROM show_chunks('trades') c")
        self.assertEqual(self.dollars("trades", "market_candles_1h"), (10.0, 10.0))
        self.assertEqual(self.policies(), {("policy_refresh_continuous_aggregate", "market_candles_1h")})








############################################################
# TradesDropRetryTests
############################################################
#
# 0022's drops against an editor that fails the way
# PostgreSQL does: a drop cancelled by a deadlock is
# repeated until it goes through, the pause between the
# tries skipped; a deadlock on every try and any other
# error come out as they are. failure is the error Django
# raises for a failed statement, over the driver's error
# with the SQLSTATE the server sent.
############################################################

class TradesDropRetryTests(SimpleTestCase):

    def setUp(self):
        self.migration = import_module("polyscanner.migrations.0022_trades_old_drop")
        patcher = mock.patch.object(self.migration.time, "sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)


    def failure(self, pgcode):
        error = OperationalError("statement failed")
        error.__cause__ = type("DriverError", (Exception,), {"pgcode": pgcode})()
        return error


    def test_a_drop_that_loses_a_deadlock_is_tried_again(self):
        editor = mock.Mock()
        editor.execute.side_effect = [self.failure("40P01"), self.failure("40P01"), None, None]
        self.migration.drop_old(None, editor)
        view, table = self.migration.DROP_SQL
        self.assertEqual([call.args[0] for call in editor.execute.call_args_list], [view, view, view, table])
        self.assertEqual(self.sleep.call_count, 2)


    def test_a_deadlock_every_time_is_raised(self):
        editor = mock.Mock()
        editor.execute.side_effect = [self.failure("40P01")] * self.migration.ATTEMPTS
        with self.assertRaises(OperationalError):
            self.migration.drop_old(None, editor)
        self.assertEqual(editor.execute.call_count, self.migration.ATTEMPTS)


    def test_another_error_is_raised_at_once(self):
        editor = mock.Mock()
        editor.execute.side_effect = self.failure("57014")
        with self.assertRaises(OperationalError):
            self.migration.drop_old(None, editor)
        self.assertEqual(editor.execute.call_count, 1)
