############################################################
#  [*] Migration tests — ops 0002 to 0004 over tables with data
#
#  The other tests meet the migrations on an empty database,
#  where a data migration has nothing to do. These start
#  from the schema production had before them (ops 0001),
#  load a little of every case its ops tables held on
#  2026-11-03 and run the three migrations over it (the
#  post_migrate sync a deploy's migrate ends with is tested
#  in test_registry.py):
#
#    - registry jobs with runs and without, with a switch row
#      and without, one switched off, one never run at all
#    - retired names with runs (cron, and a manual run by a
#      deactivated account) and a retired switch row with
#      none
#    - cron runs (requested_by empty), a manual run with an
#      empty requested_by, manual runs by the account in
#      other letter case and by an address no account has
#    - logins, a logout and control actions of the account,
#      a failed login with its address (wrong password) and
#      one with an unknown address
#    - beyond what production held: two accounts whose
#      e-mails differ only in case
#
#  0002 must make the registry (every registry job and every
#  ledger name a row, retired_at on the names the code no
#  longer has) and the key; 0003 the two checks; 0004 the
#  account links. Each test migrates the test database back
#  first and forward to the latest migrations after it.
############################################################


from datetime import timedelta
from importlib import import_module

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

from ops.models import AuditLog, JobConfig, JobRun

BEFORE = [("ops", "0001_initial")]
AFTER = [("ops", "0004_actor_links")]

# The registry 0002 embeds
REGISTRY = import_module("ops.migrations.0002_job_registry").REGISTRY

RETIRED = {"sync_markets", "net_ledger_fees", "old_switch"}








############################################################
# OpsMigrationTests
############################################################

class OpsMigrationTests(TransactionTestCase):

    def setUp(self):
        MigrationExecutor(connection).migrate(BEFORE)
        self.load()
        MigrationExecutor(connection).migrate(AFTER)


    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())






    ############################################################
    # OpsMigrationTests.load / account / switch / job_run / audit
    ############################################################
    #
    # The 0001-era rows, every NOT NULL column spelled out as
    # the code wrote them then. The tables are emptied first:
    # they still hold the registry rows the post_migrate sync
    # wrote after migrate, and again after the flush that
    # ends every TransactionTestCase.
    ############################################################

    def load(self):
        with connection.cursor() as cur:
            cur.execute("DELETE FROM ops_auditlog; DELETE FROM ops_jobrun; DELETE FROM ops_jobconfig;"
                        "DELETE FROM ops_systemuser")
        self.admin = self.account("admin@polyscanner.test")
        self.former = self.account("former@polyscanner.test", active=False)
        self.twin_old = self.account("Twin@polyscanner.test")
        self.twin_new = self.account("twin@polyscanner.test")

        self.switch("compress_backfilled", True, "gone@polyscanner.test")
        self.switch("housekeeping", False, "ADMIN@polyscanner.test")
        self.switch("old_switch", False, "")

        self.runs = {
            "cron": self.job_run("attribute_pending", "ok", "cron"),
            "unknown": self.job_run("compress_backfilled", "ok", "manual", "gone@polyscanner.test"),
            "admin": self.job_run("rebuild_wallet_stats", "ok", "manual", "Admin@Polyscanner.Test"),
            "retired_1": self.job_run("sync_markets", "ok", "cron"),
            "retired_2": self.job_run("sync_markets", "failed", "cron"),
            "former": self.job_run("net_ledger_fees", "failed", "manual", "former@polyscanner.test"),
            "anonymous": self.job_run("categorize_markets", "skipped", "manual"),
        }

        self.audits = {
            "login": self.audit("admin@polyscanner.test", "login"),
            "job_run": self.audit("admin@polyscanner.test", "job_run"),
            "job_run_failed": self.audit("admin@polyscanner.test", "job_run", ok=False),
            "logout": self.audit("ADMIN@polyscanner.test", "logout"),
            "wrong_password": self.audit("admin@polyscanner.test", "login_failed", ok=False),
            "unknown": self.audit("nobody@polyscanner.test", "login_failed", ok=False),
            "twin_exact": self.audit("twin@polyscanner.test", "login"),
            "twin_neither": self.audit("TWIN@POLYSCANNER.TEST", "login"),
        }


    def account(self, email, active=True):
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO ops_systemuser (email, password, is_active, created_at, last_login)
                VALUES (%s, 'md5$x$y', %s, now(), NULL) RETURNING id
            """, [email, active])
            return cur.fetchone()[0]


    def switch(self, name, enabled, by):
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO ops_jobconfig (name, enabled, updated_at, updated_by)
                VALUES (%s, %s, now() - interval '30 days', %s)
            """, [name, enabled, by])


    def job_run(self, name, status, trigger, by=""):
        started = timezone.now() - timedelta(days=3)
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO ops_jobrun (name, status, trigger, args, requested_by, requested_at, started_at,
                                        finished_at, output_tail)
                VALUES (%s, %s, %s, '[]', %s, %s, %s, %s, '') RETURNING id
            """, [name, status, trigger, by, started, started, started + timedelta(seconds=5)])
            return cur.fetchone()[0]


    def audit(self, user, action, ok=True):
        with connection.cursor() as cur:
            cur.execute("""
                INSERT INTO ops_auditlog (at, "user", action, params, ok, detail)
                VALUES (now(), %s, %s, '{}', %s, '') RETURNING id
            """, [user, action, ok])
            return cur.fetchone()[0]






    ############################################################
    # OpsMigrationTests.registry / links
    ############################################################
    #
    # The registry as {name: (enabled, retired, updated_by)},
    # and every row's account link next to its snapshot, keyed
    # as load() keyed them.
    ############################################################

    def registry(self):
        return {name: (enabled, retired is not None, by) for name, enabled, retired, by in
                JobConfig.objects.values_list("name", "enabled", "retired_at", "updated_by")}


    def links(self):
        runs = dict(JobRun.objects.values_list("pk", "requested_by_account"))
        audits = dict(AuditLog.objects.values_list("pk", "user_account"))
        return ({key: runs[pk] for key, pk in self.runs.items()},
                {key: audits[pk] for key, pk in self.audits.items()},
                dict(JobConfig.objects.exclude(updated_by="").values_list("name", "updated_by_account")))


    def test_every_registry_job_and_every_ledger_name_is_a_row(self):
        registry = self.registry()
        self.assertEqual(set(registry), set(REGISTRY) | RETIRED)
        self.assertEqual({name for name, (_on, retired, _by) in registry.items() if retired}, RETIRED)
        # The switches as they were, the new rows enabled
        self.assertEqual(registry["housekeeping"], (False, False, "ADMIN@polyscanner.test"))
        self.assertEqual(registry["compress_backfilled"], (True, False, "gone@polyscanner.test"))
        self.assertEqual(registry["old_switch"], (False, True, ""))
        self.assertEqual(registry["load_research"], (True, False, ""))
        self.assertEqual(registry["sync_markets"], (True, True, ""))
        # One retirement instant: the migration's
        self.assertEqual(JobConfig.objects.filter(name__in=RETIRED).values("retired_at").distinct().count(), 1)


    def test_every_run_points_at_its_job_through_the_old_column(self):
        self.assertEqual(dict(JobRun.objects.values_list("pk", "job")), {
            self.runs["cron"]: "attribute_pending", self.runs["unknown"]: "compress_backfilled",
            self.runs["admin"]: "rebuild_wallet_stats", self.runs["retired_1"]: "sync_markets",
            self.runs["retired_2"]: "sync_markets", self.runs["former"]: "net_ledger_fees",
            self.runs["anonymous"]: "categorize_markets",
        })
        with connection.cursor() as cur:
            cur.execute("""
                SELECT a.attname, c.confrelid::regclass::text, c.condeferrable, c.condeferred
                FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
                WHERE c.conrelid = 'ops_jobrun'::regclass AND c.contype = 'f'
                  AND c.confrelid = 'ops_jobconfig'::regclass
            """)
            self.assertEqual(cur.fetchall(), [("name", "ops_jobconfig", True, True)])
            cur.execute("SELECT indexdef FROM pg_indexes WHERE indexname = 'jobrun_name_recent_idx'")
            self.assertTrue(cur.fetchone()[0].endswith("(name, requested_at DESC)"))


    def test_status_and_trigger_are_checked(self):
        with connection.cursor() as cur:
            cur.execute("""
                SELECT conname FROM pg_constraint WHERE conrelid = 'ops_jobrun'::regclass AND contype = 'c'
                ORDER BY conname
            """)
            self.assertEqual(cur.fetchall(), [("jobrun_status_valid",), ("jobrun_trigger_valid",)])


    def test_each_snapshot_links_its_account_case_insensitively(self):
        runs, audits, switches = self.links()
        self.assertEqual(runs, {"cron": None, "unknown": None, "admin": self.admin, "retired_1": None,
                                "retired_2": None, "former": self.former, "anonymous": None})
        self.assertEqual(audits, {
            "login": self.admin, "job_run": self.admin, "job_run_failed": self.admin, "logout": self.admin,
            # A failed login links nobody — not even the account
            # whose address was typed
            "wrong_password": None, "unknown": None,
            # The exact e-mail first, else the oldest account
            "twin_exact": self.twin_new, "twin_neither": self.twin_old,
        })
        self.assertEqual(switches, {"housekeeping": self.admin, "compress_backfilled": None})
        # The snapshots are untouched
        self.assertEqual(JobRun.objects.get(pk=self.runs["admin"]).requested_by, "Admin@Polyscanner.Test")
        self.assertEqual(AuditLog.objects.get(pk=self.audits["logout"]).user, "ADMIN@polyscanner.test")


    def test_back_and_forth_again_ends_the_same(self):
        before = (self.registry(), self.links())
        MigrationExecutor(connection).migrate(BEFORE)
        MigrationExecutor(connection).migrate(AFTER)
        self.assertEqual((self.registry(), self.links()), before)
