############################################################
#  [*] Backup tests — backup_config round-trips
#
#  The dump holds what it promises (an account, a job
#  switch and a run with their account links, a ledger
#  segment, an up/down account), loaddata restores it after
#  a wipe, and only the newest --keep files survive.
############################################################


import io
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from ops import jobs
from ops.models import JobConfig, JobRun, SystemUser
from ops.tests.support import make_admin
from polyscanner.models import ScanSegment
from updown.models import UpdownAccount








############################################################
# BackupTests
############################################################

class BackupTests(TestCase):

    def test_dump_restores_and_rotates(self):
        admin = make_admin()
        jobs.set_enabled("housekeeping", False, by=admin)
        run = jobs.request("housekeeping", by=admin)
        ScanSegment.objects.create(stream="fills", start_block=1, end_block=100, next_block=50)
        UpdownAccount.objects.update_or_create(sender="0x" + "ab" * 20,
                                               defaults={"asset": "ZEC", "horizon": "5m", "source": "learned"})

        with tempfile.TemporaryDirectory() as folder:
            for stale in ("config-2020-01-01-0000.json.gz", "config-2020-01-02-0000.json.gz"):
                (Path(folder) / stale).write_bytes(b"")
            call_command("backup_config", dir=folder, keep=2, stdout=io.StringIO())
            dumps = sorted(p.name for p in Path(folder).glob("config-*.json.gz"))
            self.assertEqual(len(dumps), 2)
            self.assertNotIn("config-2020-01-01-0000.json.gz", dumps)

            JobRun.objects.all().delete()
            JobConfig.objects.all().delete()
            SystemUser.objects.all().delete()
            ScanSegment.objects.all().delete()
            UpdownAccount.objects.filter(sender="0x" + "ab" * 20).delete()
            call_command("loaddata", str(Path(folder) / dumps[-1]), verbosity=0)

        switch = JobConfig.objects.get(name="housekeeping")
        self.assertEqual((switch.enabled, switch.updated_by_account_id), (False, admin.pk))
        self.assertEqual(JobRun.objects.get(pk=run.pk).requested_by_account_id, admin.pk)
        self.assertEqual(ScanSegment.objects.get(stream="fills").next_block, 50)
        self.assertEqual(UpdownAccount.objects.get(sender="0x" + "ab" * 20).asset, "ZEC")
