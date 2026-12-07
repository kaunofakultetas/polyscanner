############################################################
#  [*] Identification tests — the research port, pinned
#
#  updown/identify.py against known answers of research/
#  updown_identify:
#
#    - the September sanity check: the 8 crypto-resolver
#      preparations of block 94,567,882 (REAL logs, fixtures/
#      block_94567882.json — 1-, 2- and 3-op bundles) pair
#      with their userOp senders, map through the seeded
#      registry to BTC/ETH/SOL/XRP/DOGE/BNB/HYPE/ZEC 5m and
#      open the window 2026-09-29 00:50–00:55 UTC
#    - the seeded registry is registry_full.csv: 56 accounts,
#      the April generation 7 assets × 3 horizons, one account
#      per (generation, asset, horizon)
#    - the start rule: plain rounding always, burst / clash /
#      gap / off-schedule only flag — and a clash never
#      cascades (the 2026-09-28 production bug)
#    - slot elimination, cadence, outcome matching, slugs
#
#  Pure SimpleTestCases — no database, no network.
############################################################


import importlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from django.test import SimpleTestCase

from updown import identify
from updown.windows import creations_from_logs, make_clusters

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "block_94567882.json").read_text())
REGISTRY = importlib.import_module("updown.migrations.0002_registry_seed").REGISTRY
LABELS = {sender: (asset, horizon) for sender, asset, horizon, *_rest in REGISTRY}

# A 15m series on its grid phase (created_ts + LEAD_S = 27 s
# past a slot): twice two creations on one slot, then 200
# regular ones — the pattern that cascaded in production
CASCADE_BASE = 1_790_000_127 - identify.LEAD_S
CASCADE_STAMPS = ([CASCADE_BASE, CASCADE_BASE + 290, CASCADE_BASE + 900, CASCADE_BASE + 1190]
                  + [CASCADE_BASE + 900 * k for k in range(2, 202)])








############################################################
# SanityBlockTests
############################################################

class SanityBlockTests(SimpleTestCase):

    def test_block_94567882_maps_to_the_eight_5m_series(self):
        creations = creations_from_logs(FIXTURE["logs"])
        self.assertEqual(len(creations), 8)
        self.assertTrue(all(c["block"] == 94_567_882 for c in creations))
        series = sorted(LABELS[c["creator"]] for c in creations)
        self.assertEqual(series, sorted((a, "5m") for a in ("BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "HYPE", "ZEC")))
        starts = {identify.window_start(c["ts"], "5m") for c in creations}
        self.assertEqual(starts, {int(datetime(2026, 9, 29, 0, 50, tzinfo=timezone.utc).timestamp())})


    def test_bundle_pairing_takes_the_next_user_op_of_the_same_tx(self):
        creations = {c["log_index"]: c["creator"] for c in creations_from_logs(FIXTURE["logs"])}
        # the 3-op bundle 0xad75…: preparations 6121/6123/6125
        self.assertEqual(creations[6121], "0x4deee71c759f12649c38da5173976ba5b1404191")
        self.assertEqual(creations[6123], "0x20578f75721f7c9c14202911af67852766d643ef")
        self.assertEqual(creations[6125], "0x04c8c7bf2888ab1bc236c9d339cb3018773f27bc")
        # without its userOp event a preparation has no sender
        prep = next(log for log in FIXTURE["logs"] if int(log["logIndex"], 16) == 6093)
        self.assertIsNone(identify.user_op_sender(prep, [prep]))


    def test_clusters_pad_and_merge(self):
        self.assertEqual(make_clusters([100, 101, 300]), [(280, 320, [300]), (80, 121, [101, 100])])








############################################################
# RegistrySeedTests
############################################################

class RegistrySeedTests(SimpleTestCase):

    def test_the_56_accounts(self):
        self.assertEqual(len(REGISTRY), 56)
        self.assertEqual(len(LABELS), 56)
        april = [row for row in REGISTRY if row[3] == "research_slugs"]
        self.assertEqual(sorted((a, h) for _s, a, h, *_r in april),
                         sorted((a, h) for a in ("BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "HYPE")
                                for h in ("5m", "15m", "4h")))
        chain = [row for row in REGISTRY if row[3] == "research_outcomes"]
        self.assertEqual(len(chain), 35)
        self.assertTrue(all(row[4] >= 90 and row[5] > 0 for row in chain))
        self.assertTrue(all(s == s.lower() and len(s) == 42 for s in LABELS))








############################################################
# TrackerTests
############################################################
#
# identify.assign: the start is plain rounding, always; the
# neighbours only flag. The cascade test pins the
# 2026-09-28 production bug: the research tracker's clash
# shift turned one early double creation into a +1-slot
# offset for every later window of the series.
############################################################

class TrackerTests(SimpleTestCase):

    BASE = 1_790_000_000 - identify.LEAD_S


    def rows(self, stamps):
        return [{"condition_id": f"c{i}", "ts": ts, "fixed": None} for i, ts in enumerate(stamps)]


    def test_on_schedule_creations_are_unflagged(self):
        stamps = [self.BASE + 300 * i for i in range(5)]
        out = identify.assign(self.rows(stamps), "5m")
        self.assertEqual([out[f"c{i}"][1] for i in range(5)], [False] * 5)
        self.assertEqual(out["c1"][0] - out["c0"][0], 300)


    def test_burst_clash_and_gap_are_flagged_never_moved(self):
        b = self.BASE
        out = identify.assign(self.rows([b, b + 300, b + 320, b + 900 + 400 + 1200]), "5m")
        # c1 and c2 are 20 s apart: a burst — both flagged
        self.assertTrue(out["c1"][1] and out["c2"][1])
        self.assertFalse(out["c0"][1])
        # c3 skips slots: a gap
        self.assertTrue(out["c3"][1])
        # a clash: both creations round onto one slot — both
        # flagged, both keep the rounded start
        clash = identify.assign(self.rows([b, b + 120]), "5m")
        self.assertEqual(clash["c0"], (identify.window_start(b, "5m"), True))
        self.assertEqual(clash["c1"], (identify.window_start(b, "5m"), True))
        for i, row in enumerate(self.rows([b, b + 300, b + 320, b + 2500])):
            self.assertEqual(out[f"c{i}"][0], identify.window_start(row["ts"], "5m"))


    def test_a_clash_never_cascades(self):
        # the August launch pattern: twice two creations ~5 min
        # apart on one slot, then the regular cadence. The research
        # tracker ends this series two slots late, every row
        # flagged (the production state of 2026-09-28)
        stamps = CASCADE_STAMPS
        out = identify.assign(self.rows(stamps), "15m")
        for i, ts in enumerate(stamps):
            self.assertEqual(out[f"c{i}"][0], identify.window_start(ts, "15m"), f"row {i}")
        # c0/c1 and c2/c3 share a slot; everything after is on schedule
        flagged = [i for i in range(len(stamps)) if out[f"c{i}"][1]]
        self.assertEqual(flagged, [0, 1, 2, 3])






    def test_off_schedule_creations_are_flagged(self):
        b = self.BASE
        out = identify.assign(self.rows([b, b + 900, b + 1800 + 400, b + 2700 + 400]), "15m")
        self.assertEqual([out[f"c{i}"][1] for i in range(4)], [False, False, True, True])


    def test_a_slug_row_is_an_anchor(self):
        b = self.BASE
        truth = identify.window_start(b, "5m") + 300
        rows = self.rows([b, b + 300])
        rows[0]["fixed"] = truth
        out = identify.assign(rows, "5m")
        self.assertEqual(out["c0"], (truth, False))
        # the next creation rounds onto the anchor's slot: flagged, not moved
        self.assertEqual(out["c1"], (identify.window_start(b + 300, "5m"), True))








############################################################
# FallbackTests
############################################################

class FallbackTests(SimpleTestCase):

    def test_slot_elimination_names_the_one_missing_series(self):
        creations = creations_from_logs(FIXTURE["logs"])
        batch = [(c["creator"], c["ts"]) for c in creations]
        # ZEC's 5m account "rotated": unknown to the registry
        rotated = "0x4deee71c759f12649c38da5173976ba5b1404191"
        registry = {s: v for s, v in LABELS.items() if s != rotated}
        ts = next(c["ts"] for c in creations if c["creator"] == rotated)
        self.assertEqual(identify.eliminate(rotated, ts, batch, registry), ("ZEC", "5m"))
        # two unknowns in the batch: no answer
        other = "0x20578f75721f7c9c14202911af67852766d643ef"
        registry.pop(other)
        self.assertIsNone(identify.eliminate(rotated, ts, batch, registry))


    def test_cadence(self):
        self.assertEqual(identify.horizon_from_cadence([0, 900, 1800]), "15m")
        self.assertIsNone(identify.horizon_from_cadence([0, 900]))
        self.assertEqual(identify.horizon_from_cadence([0, 300, 610, 900, 1200], need=3), "5m")


    def test_outcome_matching_declares_at_ln_1000(self):
        windows = [(i * 300, i * 300 + 300, i % 2) for i in range(12)]

        def proxy(candidate, start, end):
            i = start // 300
            up = i % 2 if candidate == "BTC" else (i // 3) % 2
            return up, 8.0

        best, margin, used = identify.asset_from_outcomes(windows, ["BTC", "ETH"], proxy)
        self.assertEqual((best, used), ("BTC", 12))
        self.assertGreater(margin, math.log(1000))
        self.assertEqual(identify.learn_account([0, 300, 600, 900, 1200], windows, ["BTC", "ETH"], proxy)[:2],
                         ("BTC", "5m"))


    def test_slugs_and_confidence(self):
        self.assertEqual(identify.parse_slug("btc-updown-5m-1777852800"), ("BTC", "5m", 1777852800))
        self.assertEqual(identify.parse_slug("eth-up-or-down-15m-1758000000"), ("ETH", "15m", 1758000000))
        self.assertIsNone(identify.parse_slug("bitcoin-up-or-down-july-24-4pm-et"))
        self.assertEqual(identify.confidence("registry", False), 0.9999)
        self.assertEqual(identify.confidence("registry", True), 0.4)
        self.assertEqual(identify.confidence("unknown", False), 0.0)
