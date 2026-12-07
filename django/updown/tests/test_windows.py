############################################################
#  [*] identify_updown tests — the job against the database
#
#  updown/windows.py on the throwaway TimescaleDB of
#  runTests.sh, with a fake RPC that answers getLogs from
#  the real block 94,567,882 fixture: pending markets become
#  registry rows with the right window, an account missing
#  from the registry is found by slot elimination and
#  recorded unlabelled, a re-run finds nothing pending, an
#  unknown creator gets its horizon from 3 creations, rows
#  written newest-first carry the in-order flags, and — the
#  2026-09-28 regression — a series written newest first and
#  then back-filled older keeps plain-rounded starts (no
#  cascaded offset), which rederive restores on shifted rows.
############################################################


import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.test import TestCase

from polyscanner.models import Market
from updown import identify, windows
from updown.identify import CRYPTO_ORACLE
from updown.models import UpdownAccount, UpdownWindow
from updown.tests.support import make_market
from updown.tests.test_identify import CASCADE_STAMPS

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "block_94567882.json").read_text())
BLOCK = 94_567_882
START = datetime(2026, 9, 29, 0, 50, tzinfo=timezone.utc)
ZEC_5M = "0x4deee71c759f12649c38da5173976ba5b1404191"
BTC_5M = "0xd5cb79fb5ada0468734268fb62c1c92dabbacb88"








############################################################
# FakeRpc
############################################################
#
# getLogs from the fixture (the logs inside the asked
# range), counted like PolygonRpc.
#
# Used by:
#   - WindowJobTests (below)
############################################################

class FakeRpc:

    def __init__(self):
        self.calls = 0


    def get_logs(self, addresses, topics, a, b):
        self.calls += 1
        return [log for log in FIXTURE["logs"] if a <= int(log["blockNumber"], 16) <= b]


    def block_timestamps(self, blocks):
        return {b: 1_790_556_963 for b in blocks}








############################################################
# WindowJobTests
############################################################

class WindowJobTests(TestCase):

    def setUp(self):
        for creation in windows.creations_from_logs(FIXTURE["logs"]):
            Market.objects.create(condition_id=creation["condition_id"], oracle=CRYPTO_ORACLE,
                                  created_block=BLOCK, source="chain")


    def run_job(self):
        return windows.run(FakeRpc(), rate=0, say=lambda line: None)


    def test_registry_rows_with_the_window(self):
        stats = self.run_job()
        self.assertEqual(stats["rows"], {"registry": 8})
        rows = UpdownWindow.objects.all()
        self.assertEqual(sorted(r.asset for r in rows), sorted(["BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "HYPE", "ZEC"]))
        for row in rows:
            self.assertEqual((row.horizon, row.start, row.method, row.ambiguous), ("5m", START, "registry", False))
            self.assertEqual((row.end - row.start).total_seconds(), 300)
            self.assertEqual(row.confidence, 0.9999)
        self.assertEqual(UpdownAccount.objects.get(sender=BTC_5M).last_seen_block, BLOCK)
        self.assertEqual(self.run_job()["rows"], {})


    def test_a_rotated_account_is_eliminated_and_recorded(self):
        UpdownAccount.objects.filter(sender=ZEC_5M).delete()
        # the account it replaced created a moment ago: ZEC 5m is an active series
        UpdownAccount.objects.filter(asset="ZEC", horizon="5m").update(first_seen_block=BLOCK - 50_000,
                                                                       last_seen_block=BLOCK - 200)
        stats = self.run_job()
        self.assertEqual(stats["rows"], {"registry": 7, "slot_elimination": 1})
        row = UpdownWindow.objects.get(creator_id=ZEC_5M)
        self.assertEqual((row.asset, row.horizon, row.start, row.confidence), ("ZEC", "5m", START, 0.999))
        account = UpdownAccount.objects.get(sender=ZEC_5M)
        self.assertEqual((account.asset, account.source, account.first_seen_block), (None, "unknown", BLOCK))


    def test_an_unknown_creator_gets_its_horizon_from_cadence(self):
        sender = "0x" + "77" * 20
        base = 1_790_556_963
        for i in range(3):
            creation = {"condition_id": "0x" + f"{i:064x}", "block": BLOCK + 200 * i, "ts": base + 300 * i,
                        "log_index": 1, "creator": sender}
            make_market(creation["condition_id"])
            windows.process_cluster([creation], {creation["condition_id"]: ""}, {}, {})
        self.assertEqual(set(UpdownWindow.objects.filter(creator_id=sender).values_list("method", "horizon")),
                         {("unknown", None)})
        self.assertEqual(windows.apply_cadence({sender}), {sender: "5m"})
        rows = UpdownWindow.objects.filter(creator_id=sender).order_by("created_ts")
        self.assertEqual([r.start for r in rows], [START + timedelta(minutes=5 * i) for i in range(3)])
        self.assertEqual(UpdownAccount.objects.get(sender=sender).horizon, "5m")


    def test_newest_first_writes_keep_the_in_order_flags(self):
        base = 1_790_556_963
        labelled = {BTC_5M: ("BTC", "5m", "research_outcomes")}
        stamps = [base, base + 300, base + 330, base + 900]
        creations = [{"condition_id": "0x" + f"{0xb0 + i:064x}", "block": BLOCK + 10 * i, "ts": ts,
                      "log_index": 1, "creator": BTC_5M} for i, ts in enumerate(stamps)]
        # newest first, one cluster at a time — as the job goes
        for creation in reversed(creations):
            make_market(creation["condition_id"])
            windows.process_cluster([creation], {creation["condition_id"]: ""}, labelled, {})
        flags = [UpdownWindow.objects.get(condition_id=c["condition_id"]).ambiguous for c in creations]
        # 300 and 330 are a burst; 900 skips a slot after it
        self.assertEqual(flags, [False, True, True, True])
        self.assertEqual(UpdownWindow.objects.get(condition_id=creations[1]["condition_id"]).confidence, 0.4)






    def creation(self, i, ts, sender=BTC_5M):
        # a pending market's creation: the catalog holds the market
        cid = make_market("0x" + f"{0xc000 + i:064x}").condition_id
        return {"condition_id": cid, "block": BLOCK + 10 * i, "ts": ts, "log_index": 1, "creator": sender}


    def test_newest_first_then_older_backfill_keeps_plain_starts(self):
        sender = "0xb1d0e84348303646df24efb13e8f40cc685ba1df"
        labelled = {sender: ("BTC", "15m", "research_outcomes")}
        stamps = CASCADE_STAMPS[:64]
        creations = [self.creation(i, ts, sender) for i, ts in enumerate(stamps)]
        # the job's order: the newest 30 first (newest first), then
        # discovery back-fills the older ones, again newest first
        for creation in reversed(creations[34:]):
            windows.process_cluster([creation], {creation["condition_id"]: ""}, labelled, {})
        for creation in reversed(creations[:34]):
            windows.process_cluster([creation], {creation["condition_id"]: ""}, labelled, {})
        rows = {w.condition_id: w for w in UpdownWindow.objects.filter(creator_id=sender)}
        for creation in creations:
            row = rows[creation["condition_id"]]
            expected = identify.window_start(creation["ts"], "15m")
            self.assertEqual(int(row.start.timestamp()), expected, creation)
            self.assertEqual((row.end - row.start).total_seconds(), 900)
        # only the launch rows: c0/c1 and c2/c3 share a slot
        flagged = sorted(i for i, c in enumerate(creations) if rows[c["condition_id"]].ambiguous)
        self.assertEqual(flagged, [0, 1, 2, 3])






    def test_rederive_undoes_a_cascaded_offset(self):
        labelled = {BTC_5M: ("BTC", "5m", "research_outcomes")}
        base = 1_790_556_963
        creations = [self.creation(i, base + 300 * i) for i in range(10)]
        for creation in creations:
            windows.process_cluster([creation], {creation["condition_id"]: ""}, labelled, {})
        # what the old tracker left behind: every start two slots late, flagged
        UpdownWindow.objects.filter(creator_id=BTC_5M).update(ambiguous=True, confidence=0.4)
        for row in UpdownWindow.objects.filter(creator_id=BTC_5M):
            row.start += timedelta(minutes=10)
            row.end += timedelta(minutes=10)
            row.save()
        changed, groups = windows.rederive(say=lambda line: None)
        self.assertEqual((changed, groups), (10, 1))
        for creation in creations:
            row = UpdownWindow.objects.get(condition_id=creation["condition_id"])
            self.assertEqual((int(row.start.timestamp()), row.ambiguous, row.confidence),
                             (identify.window_start(creation["ts"], "5m"), False, 0.9999))
        self.assertEqual(windows.rederive(say=lambda line: None), (0, 1))
