############################################################
#  [*] Reference tests — the up/down keys at commit
#
#  The foreign keys of migrations 0008 / 0009 are deferred:
#  a row may name a missing parent until its transaction
#  commits, and only the COMMIT refuses it. Django's
#  TestCase never commits, so these are TransactionTestCases
#  — every transaction here really ends:
#
#    - an orphan window (no catalog market, or a creator the
#      registry lacks) and an orphan checkpoint pass their
#      INSERT and fail at commit
#    - a bad horizon fails at once (a CHECK is never
#      deferred)
#    - the identify job's own write order commits: a new
#      creator's account row goes in before its windows, in
#      the same transaction, for markets the catalog holds
#    - a parent in use stays: a market or an account with a
#      window is not deleted (PROTECT in the ORM, the
#      commit refuses a raw DELETE), while a window deleted
#      through the ORM takes its checkpoints along
############################################################


from datetime import datetime, timezone

from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import TransactionTestCase

from polyscanner.models import Market
from updown import windows
from updown.identify import CRYPTO_ORACLE
from updown.models import UpdownAccount, UpdownCheckpoint, UpdownWindow

CREATED = datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc)
NEW_CREATOR = "0x" + "9a" * 20








############################################################
# cid
############################################################
#
# The condition id of test market n.
#
# Used by:
#   - ReferenceTests (below)
############################################################

def cid(n):
    return "0x" + f"{0x6000 + n:064x}"








############################################################
# ReferenceTests
############################################################

class ReferenceTests(TransactionTestCase):






    ############################################################
    # ReferenceTests.market
    ############################################################
    #
    # The catalog row of test market n, committed.
    ############################################################

    def market(self, n):
        return Market.objects.create(condition_id=cid(n), oracle=CRYPTO_ORACLE, source="chain")






    ############################################################
    # ReferenceTests.window
    ############################################################
    #
    # A bare window row of market n by `creator` (None: no
    # userOp sender) — whatever parents exist or not; `fields`
    # are its other columns.
    ############################################################

    def window(self, n, creator=None, **fields):
        return UpdownWindow.objects.create(condition_id=cid(n), creator_id=creator, method="unknown",
                                           created_block=n, created_ts=CREATED, **fields)






    ############################################################
    # ReferenceTests.checkpoint
    ############################################################
    #
    # A panel row at fraction f of window n, whether the window
    # exists or not.
    ############################################################

    def checkpoint(self, n, f=0.5):
        return UpdownCheckpoint.objects.create(window_id=cid(n), f=f, phase="mid", tau=CREATED, up=True,
                                               fv_version="x")


    def test_an_orphan_window_passes_its_insert_and_fails_at_commit(self):
        self.market(2)
        for n, creator in ((1, None), (2, NEW_CREATOR)):
            with self.subTest(n=n):
                inserted = False
                with self.assertRaises(IntegrityError), transaction.atomic():
                    self.window(n, creator)
                    inserted = True
                self.assertTrue(inserted)
        self.assertFalse(UpdownWindow.objects.exists())


    def test_an_orphan_checkpoint_passes_its_insert_and_fails_at_commit(self):
        inserted = False
        with self.assertRaises(IntegrityError) as caught, transaction.atomic():
            self.checkpoint(1)
            inserted = True
        self.assertTrue(inserted)
        self.assertIn("updown_checkpoint_condition_id_a9b51b57_fk_updown_wi", str(caught.exception))
        self.assertFalse(UpdownCheckpoint.objects.exists())


    def test_a_bad_horizon_fails_at_once(self):
        self.market(1)
        reached = False
        with self.assertRaises(IntegrityError) as caught, transaction.atomic():
            self.window(1, horizon="2h")
            reached = True
        self.assertFalse(reached)
        self.assertIn("updown_window_horizon_valid", str(caught.exception))
        with self.assertRaises(IntegrityError):
            UpdownAccount.objects.create(sender=NEW_CREATOR, horizon="1w")


    def test_the_identify_job_writes_an_account_before_its_windows(self):
        # a creator the registry has never seen, on a market the
        # catalog holds — committed by process_cluster itself
        self.market(1)
        creation = {"condition_id": cid(1), "block": 97_000_000, "ts": int(CREATED.timestamp()), "log_index": 1,
                    "creator": NEW_CREATOR}
        by_method, unknown = windows.process_cluster([creation], {cid(1): ""}, {}, {})
        self.assertEqual((by_method, unknown), ({"unknown": 1}, {NEW_CREATOR}))
        row = UpdownWindow.objects.get(condition_id=cid(1))
        self.assertEqual((row.creator.source, row.condition.oracle), ("unknown", CRYPTO_ORACLE))


    def test_a_parent_in_use_stays_and_a_window_takes_its_checkpoints(self):
        UpdownAccount.objects.create(sender=NEW_CREATOR)
        self.market(1)
        self.window(1, NEW_CREATOR)
        self.checkpoint(1)
        with self.assertRaises(ProtectedError):
            Market.objects.filter(condition_id=cid(1)).delete()
        with self.assertRaises(ProtectedError):
            UpdownAccount.objects.filter(sender=NEW_CREATOR).delete()
        with self.assertRaises(IntegrityError), transaction.atomic(), connection.cursor() as cur:
            cur.execute("DELETE FROM polyscanner_market WHERE condition_id = %s", [cid(1)])
        UpdownWindow.objects.filter(condition_id=cid(1)).delete()
        self.assertFalse(UpdownCheckpoint.objects.exists())
        self.assertTrue(Market.objects.filter(condition_id=cid(1)).exists())
