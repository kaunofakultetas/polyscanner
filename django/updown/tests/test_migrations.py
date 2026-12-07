############################################################
#  [*] Migration tests — 0008 to 0010 over up/down tables
#      with data
#
#  The other tests meet the migrations on an empty database,
#  where a foreign key has no row to check and a dropped
#  column no reader to fail. These start from the schema
#  production had before them (updown 0007), load a little
#  of every case its up/down tables held on 2026-11-03 —
#  and the cases the jobs write that production held none
#  of that day — and run the deploy's sequence:
#
#    - accounts of every source, an unlabelled one without a
#      horizon and one whose cadence gave it one
#    - windows of every horizon and every method, two
#      without a creator (no userOp sender, no preparation)
#      and an unknown creator's without asset, horizon or
#      start
#    - checkpoints of the three priced horizons in all three
#      phases: fresh prices, a stale one, a missing fair
#      value, an old fair-value version, windows older than
#      the panel's trailing days and than its retention
#    - blend fits of every phase and "all", efficiency rows
#
#  After 0008–0010 the copies and their index are gone,
#  blend's panel read and retention pick exactly the rows
#  the old ones did, the unique key is the same constraint,
#  the three foreign keys and eight CHECKs exist and refuse
#  what they must; an orphan stops the migration before it
#  drops anything, and migrating back restores the copies
#  from the window. Each test migrates the test database
#  back first and forward to the latest migrations after it.
############################################################


from datetime import datetime, timedelta, timezone

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from polyscanner.models import Market
from updown import blend
from updown.identify import CRYPTO_ORACLE, HORIZON_S

BEFORE = [("updown", "0007_window_settled")]
AFTER = [("updown", "0010_code_checks")]

# the deploy day, and the fair-value tag the panel rows carry
NOW = datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc)
VERSION = blend.fv_version()

# the creators: (sender, asset, horizon, source)
ACCOUNTS = [
    ("0x" + "a1" * 20, "BTC", "5m", "research_slugs"),
    ("0x" + "a2" * 20, "ETH", "15m", "research_outcomes"),
    ("0x" + "a3" * 20, "SOL", "4h", "learned"),
    ("0x" + "a4" * 20, None, None, "unknown"),
    ("0x" + "a5" * 20, None, "5m", "unknown"),
    ("0x" + "a6" * 20, "XRP", "1h", "learned"),
    ("0x" + "a7" * 20, "BNB", "1d", "learned"),
]
# the senders by their place in ACCOUNTS, from 1
A = {n + 1: row[0] for n, row in enumerate(ACCOUNTS)}

# the windows: (n, creator, asset, horizon, method, start in
# days before NOW, or None while unknown)
WINDOWS = [
    (1, A[1], "BTC", "5m", "registry", 2),
    (2, A[2], "ETH", "15m", "slug", 10),
    (3, A[3], "SOL", "4h", "outcome_match", 20),
    (4, A[1], "BTC", "5m", "registry", 35),
    (5, A[2], "ETH", "15m", "registry", 50),
    (6, A[1], "BTC", "5m", "registry", 3),
    (7, A[4], None, None, "unknown", None),
    (8, None, None, None, "no_sender", None),
    (9, None, None, None, "no_preparation", None),
    (10, A[5], "ZEC", "5m", "slot_elimination", 1),
    (11, A[6], "XRP", "1h", "outcome_match", 1),
    (12, A[7], "BNB", "1d", "outcome_match", 1),
]

# the panel: (window n, f, p_mkt, fv_cal, fv_version)
CHECKPOINTS = [
    (1, 0.1, 0.52, 0.55, VERSION), (1, 0.5, 0.61, 0.58, VERSION), (1, 0.9, 0.7, 0.72, VERSION),
    (1, 0.95, None, 0.8, VERSION), (1, 0.99, 0.9, None, VERSION),
    (2, 0.2, 0.4, 0.45, VERSION), (2, 0.6, 0.35, 0.3, VERSION),
    (3, 0.3, 0.5, 0.52, VERSION), (3, 0.8, 0.66, 0.6, VERSION),
    (4, 0.5, 0.5, 0.5, VERSION),
    (5, 0.5, 0.5, 0.5, VERSION), (5, 0.7, 0.5, 0.5, VERSION),
    (6, 0.5, 0.5, 0.5, "0123456789ab"),
]

# blend.refit's read and build_panel's retention as they ran
# on the 0007 schema, from the checkpoint's copies
OLD_PANEL_SQL = """
    SELECT horizon, phase, extract(epoch FROM start)::bigint, p_mkt, fv_cal, up
    FROM updown_checkpoint
    WHERE start >= %s AND fv_version = %s AND p_mkt IS NOT NULL AND fv_cal IS NOT NULL
"""
OLD_RETENTION_SQL = "SELECT id FROM updown_checkpoint WHERE start < %s OR fv_version <> %s"

# what 0008–0010 add, by table
FOREIGN_KEYS = {
    ("updown_window", "updown_window_condition_id_3509836d_fk_polyscann", "polyscanner_market"),
    ("updown_window", "updown_window_creator_9422d039_fk_updown_account_sender", "updown_account"),
    ("updown_checkpoint", "updown_checkpoint_condition_id_a9b51b57_fk_updown_wi", "updown_window"),
}
CHECKS = {
    ("updown_account", "updown_account_source_valid"), ("updown_account", "updown_account_horizon_valid"),
    ("updown_window", "updown_window_horizon_valid"), ("updown_window", "updown_window_method_valid"),
    ("updown_checkpoint", "updown_checkpoint_phase_valid"), ("updown_blend", "updown_blend_horizon_valid"),
    ("updown_blend", "updown_blend_phase_valid"), ("updown_efficiency", "updown_efficiency_horizon_valid"),
}








############################################################
# cid
############################################################
#
# The condition id of test window n.
#
# Used by:
#   - ReferenceMigrationTests (below)
############################################################

def cid(n):
    return "0x" + f"{0x5000 + n:064x}"








############################################################
# start_of
############################################################
#
# The start of test window n — on the hour, its WINDOWS row's
# days before NOW — or None for a window whose horizon is
# unknown.
#
# Used by:
#   - ReferenceMigrationTests (below)
############################################################

def start_of(n):
    days = WINDOWS[n - 1][5]
    return None if days is None else (NOW - timedelta(days=days)).replace(minute=0)








############################################################
# ReferenceMigrationTests
############################################################

class ReferenceMigrationTests(TransactionTestCase):

    def setUp(self):
        MigrationExecutor(connection).migrate(BEFORE)
        self.load()
        with connection.cursor() as cur:
            cur.execute(OLD_PANEL_SQL, [NOW - timedelta(days=blend.TRAILING_DAYS), VERSION])
            self.panel_before = cur.fetchall()
            cur.execute(OLD_RETENTION_SQL, [NOW - timedelta(days=blend.KEEP_DAYS), VERSION])
            self.retired_before = {row[0] for row in cur.fetchall()}
            cur.execute("SELECT id, condition_id, f, asset, horizon, start FROM updown_checkpoint")
            self.copies_before = {row[0]: row[1:] for row in cur.fetchall()}
        self.unique_before = self.unique_key()
        MigrationExecutor(connection).migrate(AFTER)


    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())






    ############################################################
    # ReferenceMigrationTests.load
    ############################################################
    #
    # The 0007-era rows, every NOT NULL column spelled out as
    # the jobs wrote them: the accounts, each window with its
    # catalog market, the checkpoints with the copies of their
    # window's asset, horizon and start, blend fits and
    # efficiency rows.
    ############################################################

    def load(self):
        with connection.cursor() as cur:
            for sender, asset, horizon, source in ACCOUNTS:
                cur.execute("""
                    INSERT INTO updown_account (sender, asset, horizon, source, first_seen_block, last_seen_block,
                                                updated_at)
                    VALUES (%s, %s, %s, %s, 1, 2, now())
                """, [sender, asset, horizon, source])
            for n, creator, asset, horizon, method, _days in WINDOWS:
                Market.objects.create(condition_id=cid(n), oracle=CRYPTO_ORACLE, source="chain")
                start = start_of(n)
                end = None if start is None else start + timedelta(seconds=HORIZON_S[horizon])
                cur.execute("""
                    INSERT INTO updown_window (condition_id, asset, horizon, start, "end", method, confidence,
                                               ambiguous, creator, created_block, created_ts, created_log_index,
                                               updated_at, settled)
                    VALUES (%s, %s, %s, %s, %s, %s, 0.9, false, %s, %s, %s, 0, now(), false)
                """, [cid(n), asset, horizon, start, end, method, creator, 1000 + n,
                      (start or NOW) - timedelta(seconds=86_033)])
            for i, (n, f, p_mkt, fv_cal, version) in enumerate(CHECKPOINTS):
                _n, _creator, asset, horizon, _method, _days = WINDOWS[n - 1]
                tau = start_of(n) + timedelta(seconds=round(f * HORIZON_S[horizon]))
                cur.execute("""
                    INSERT INTO updown_checkpoint (condition_id, f, asset, horizon, phase, start, tau, up, fv_cal,
                                                   p_mkt, age_s, fv_version, built_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 2, %s, now())
                """, [cid(n), f, asset, horizon, blend.phase_of(f), start_of(n), tau, i % 2 == 0, fv_cal, p_mkt,
                      version])
            for horizon, phase in (("5m", "early"), ("5m", "mid"), ("5m", "late"), ("5m", "all"), ("15m", "all"),
                                   ("4h", "all")):
                cur.execute("""
                    INSERT INTO updown_blend (horizon, phase, n_train, n_test, days_test, adopted, reason, fv_version,
                                              fitted_at)
                    VALUES (%s, %s, 0, 0, 0, false, 'too few rows', %s, now())
                """, [horizon, phase, VERSION])
            for asset, horizon in (("BTC", "5m"), ("ETH", "15m"), ("SOL", "4h")):
                cur.execute("""
                    INSERT INTO updown_efficiency (day, asset, horizon, windows, events, pickoff_usd, taker_usd,
                                                   fv_version, computed_at)
                    VALUES ('2026-11-02', %s, %s, 1, 0, 0, 0, %s, now())
                """, [asset, horizon, VERSION])






    ############################################################
    # ReferenceMigrationTests.unique_key
    ############################################################
    #
    # The unique (condition_id, f) key as (constraint oid,
    # index oid, definition): the same oids before and after
    # say the key was never rebuilt.
    ############################################################

    def unique_key(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT oid, conindid, pg_get_constraintdef(oid) FROM pg_constraint
                WHERE conname = 'updown_checkpoint_cid_f'
            """)
            return cur.fetchone()






    ############################################################
    # ReferenceMigrationTests.constraints
    ############################################################
    #
    # The up/down constraints of one kind: the foreign keys
    # ("f") as (table, name, referenced table) — each asserted
    # DEFERRABLE INITIALLY DEFERRED — or the CHECKs ("c") as
    # (table, name).
    ############################################################

    def constraints(self, kind):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT conrelid::regclass::text, conname, confrelid::regclass::text, condeferrable, condeferred
                FROM pg_constraint
                WHERE contype = %s AND conrelid::regclass::text LIKE 'updown%%'
            """, [kind])
            rows = cur.fetchall()
        if kind == "f":
            self.assertTrue(all(deferrable and deferred for *_name, deferrable, deferred in rows), rows)
            return {(table, name, parent) for table, name, parent, _d, _i in rows}
        return {(table, name) for table, name, *_rest in rows}






    ############################################################
    # ReferenceMigrationTests.columns
    ############################################################
    #
    # updown_checkpoint's columns in their physical order, each
    # with information_schema's is_nullable.
    ############################################################

    def columns(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT column_name, is_nullable FROM information_schema.columns
                WHERE table_name = 'updown_checkpoint' ORDER BY ordinal_position
            """)
            return cur.fetchall()


    def test_the_copies_and_their_index_are_gone(self):
        self.assertEqual([name for name, _null in self.columns()],
                         ["id", "condition_id", "f", "phase", "tau", "up", "fv_cal", "p_mkt", "age_s", "fv_version",
                          "built_at"])
        with connection.cursor() as cur:
            cur.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'updown_checkpoint' ORDER BY 1")
            self.assertEqual([row[0] for row in cur.fetchall()], ["updown_checkpoint_cid_f", "updown_checkpoint_pkey"])
            cur.execute("SELECT id, condition_id, f FROM updown_checkpoint")
            self.assertEqual({row[0]: row[1:] for row in cur.fetchall()},
                             {i: copy[:2] for i, copy in self.copies_before.items()})


    def test_the_panel_read_and_the_retention_take_the_same_rows(self):
        with connection.cursor() as cur:
            read = blend.read_panel(cur, NOW - timedelta(days=blend.TRAILING_DAYS), VERSION)
        self.assertEqual(len(read), 7)
        self.assertEqual(sorted(read), sorted(self.panel_before))
        self.assertEqual([row[2] for row in read], sorted(row[2] for row in read))
        # the nightly build with nothing to add: only its retention runs
        stats = blend.build_panel(now=NOW, say=lambda line: None)
        self.assertEqual((stats["deleted"], stats["rows"]), (3, 0))
        with connection.cursor() as cur:
            cur.execute("SELECT id FROM updown_checkpoint")
            self.assertEqual({row[0] for row in cur.fetchall()}, set(self.copies_before) - self.retired_before)


    def test_the_keys_and_checks_exist(self):
        self.assertEqual(self.unique_key(), self.unique_before)
        self.assertEqual(self.unique_before[2], "UNIQUE (condition_id, f)")
        self.assertEqual(self.constraints("f"), FOREIGN_KEYS)
        self.assertEqual(self.constraints("c"), CHECKS)


    def test_the_keys_and_checks_refuse_bad_rows(self):
        Market.objects.create(condition_id=cid(97), oracle=CRYPTO_ORACLE, source="chain")
        window = """
            INSERT INTO updown_window (condition_id, asset, horizon, method, confidence, ambiguous, creator,
                                       created_block, created_ts, created_log_index, updated_at, settled)
            VALUES (%s, NULL, %s, %s, 0, false, %s, 1, now(), 0, now(), false)
        """
        checkpoint = """
            INSERT INTO updown_checkpoint (condition_id, f, phase, tau, up, fv_version, built_at)
            VALUES (%s, %s, %s, now(), true, 'x', now())
        """
        account = "INSERT INTO updown_account (sender, horizon, source, updated_at) VALUES (%s, %s, %s, now())"
        blend_row = """
            INSERT INTO updown_blend (horizon, phase, n_train, n_test, days_test, adopted, reason, fv_version,
                                      fitted_at)
            VALUES (%s, %s, 0, 0, 0, false, '', 'x', now())
        """
        efficiency = """
            INSERT INTO updown_efficiency (day, asset, horizon, windows, events, pickoff_usd, taker_usd, fv_version,
                                           computed_at)
            VALUES ('2026-11-02', 'BTC', %s, 0, 0, 0, 0, 'x', now())
        """
        cases = {
            "updown_window_condition_id_3509836d_fk_polyscann": (window, [cid(99), None, "no_sender", None]),
            "updown_window_creator_9422d039_fk_updown_account_sender": (window, [cid(97), None, "unknown",
                                                                                 "0x" + "99" * 20]),
            "updown_checkpoint_condition_id_a9b51b57_fk_updown_wi": (checkpoint, [cid(98), 0.5, "mid"]),
            "updown_checkpoint_cid_f": (checkpoint, [cid(1), 0.5, "mid"]),
            "updown_account_source_valid": (account, ["0x" + "98" * 20, None, "guessed"]),
            "updown_account_horizon_valid": (account, ["0x" + "98" * 20, "2h", "unknown"]),
            "updown_window_horizon_valid": (window, [cid(97), "2h", "unknown", None]),
            "updown_window_method_valid": (window, [cid(97), None, "guess", None]),
            "updown_checkpoint_phase_valid": (checkpoint, [cid(1), 0.42, "all"]),
            "updown_blend_horizon_valid": (blend_row, ["2h", "all"]),
            "updown_blend_phase_valid": (blend_row, ["5m", "pooled"]),
            "updown_efficiency_horizon_valid": (efficiency, ["1w"]),
        }
        for name, (sql, params) in cases.items():
            with self.subTest(name):
                with self.assertRaises(IntegrityError) as caught, transaction.atomic(), connection.cursor() as cur:
                    cur.execute(sql, params)
                self.assertIn(name, str(caught.exception))


    def test_an_orphan_stops_the_migration_before_it_drops_anything(self):
        MigrationExecutor(connection).migrate(BEFORE)
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO updown_checkpoint (condition_id, f, asset, horizon, phase, start, tau, up, fv_version,
                                               built_at)
                VALUES (%s, 0.5, 'BTC', '5m', 'mid', now(), now(), true, 'x', now())
            """, [cid(98)])
        with self.assertRaises(IntegrityError):
            MigrationExecutor(connection).migrate(AFTER)
        # 0008 committed, 0009 rolled back whole: the copies are still there
        self.assertEqual(self.constraints("f"), {key for key in FOREIGN_KEYS if key[0] == "updown_window"})
        self.assertIn(("asset", "NO"), self.columns())
        with connection.cursor() as cur:
            cur.execute("DELETE FROM updown_checkpoint WHERE condition_id = %s", [cid(98)])


    def test_migrating_back_restores_the_copies_from_the_window(self):
        MigrationExecutor(connection).migrate(BEFORE)
        with connection.cursor() as cur:
            cur.execute("SELECT id, condition_id, f, asset, horizon, start FROM updown_checkpoint")
            self.assertEqual({row[0]: row[1:] for row in cur.fetchall()}, self.copies_before)
            cur.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'updown_checkpoint_start'")
            self.assertEqual(cur.fetchone()[0],
                             "CREATE INDEX updown_checkpoint_start ON public.updown_checkpoint USING btree (start)")
        self.assertTrue({("asset", "NO"), ("horizon", "NO"), ("start", "NO")} <= set(self.columns()))
        self.assertEqual(self.constraints("f"), set())
        self.assertEqual(self.constraints("c"), set())
