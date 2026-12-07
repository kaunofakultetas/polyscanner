############################################################
#  [*] plan_v3_history — hand the V3 exchange to the live tail
#
#    manage.py plan_v3_history [--fills-from BLOCK]
#                              [--size 50000] [--dry-run]
#    manage.py plan_v3_history --reread [--size] [--dry-run]
#
#  The 2026 contract generation (V3) joined in the middle of
#  the chain's history. This plans the blocks before the live
#  tails read it, as backfill segments of two streams:
#
#    discovery_v3  V3's market events, from the generation's
#                  first block to the block before live
#                  discovery's cursor (reading them twice
#                  changes nothing, so the edge is not sharp)
#    fills_v3      the V3 exchange's fills, from --fills-from
#                  to the block before the live fills cursor
#
#  The second range is the sharp one. trades has no key that
#  would refuse a fill read twice, so the live tail reads the
#  V3 exchange from exactly the block after the last planned
#  "fills_v3" segment (segments.v3_fills_from) — planning that
#  range IS the handover. It is done under the live tail's
#  own lock, between two ticks, and only when the tail that
#  runs is one that knows V3: its heartbeat says so. A tail
#  from before V3 would walk on without the exchange and
#  leave a gap no stream covers.
#
#  A second run plans nothing new at the top. With a lower
#  --fills-from it extends the fills history downward, to
#  just below what is planned already — how the months
#  before the default are added later.
#
#  The default --fills-from is the first block of
#  2026-11-26 UTC: the start of the oldest trades chunk that
#  was neither compressed nor folded into the markouts when
#  V3 support was built. The V3 exchange's fills before it
#  go into chunks that are both, which takes more than a
#  backfill.
#
#  --reread is for a discovery that has learned to read
#  more than the one that read the history (groups and
#  parlays, 2026-12-04): every "discovery_v3" segment goes
#  back to its start, and the blocks the live tail has read
#  since the plan — with the code of then — are planned
#  anew, up to its cursor. Nothing is taken back first: the
#  stream changes nothing where it finds what it would
#  write, so the second reading only adds what the first
#  one skipped. It touches no fills segment, so the handover
#  stays where it is. Refused while the running live tail
#  does not read what this code reads — the blocks from its
#  cursor on would be left without.
#
#  backfill_v3 then reads what this plans.
############################################################


import json
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F, Max, Min
from django.utils import timezone

from polyscanner.ingest import segments
from polyscanner.ingest.contracts import V3_FIRST_BLOCK
from polyscanner.ingest.control import last_beat
from polyscanner.ingest.discovery_v3 import KINDS
from polyscanner.ingest.locks import advisory_lock
from polyscanner.models import ScanSegment

# The first block of 2026-11-26 00:00 UTC
FILLS_FROM = 97_963_820

# A heartbeat older than this is a live tail that is not
# running — nothing to hand over to yet, which is fine: the
# next one to start reads the ledger
BEAT_FRESH_S = 60








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Plan the V3 history segments and hand the V3 exchange's fills to the live tail"


    def add_arguments(self, parser):
        parser.add_argument("--fills-from", type=int, default=FILLS_FROM)
        parser.add_argument("--size", type=int, default=50_000, help="blocks per segment")
        parser.add_argument("--reread", action="store_true", help="read the discovery history again")
        parser.add_argument("--dry-run", action="store_true")






    ############################################################
    # Command.handle
    ############################################################
    #
    # Under the live tail's lock: the cursors cannot move
    # while the ranges are read off them and written.
    ############################################################

    def handle(self, *args, **opts):
        with advisory_lock("ingest_live") as acquired:
            if not acquired:
                raise CommandError("the live tail is in a tick — run this again in a few seconds")
            self.check_tail()
            fills, discovery = segments.live_segment("fills"), segments.live_segment("discovery")
            if fills is None or discovery is None:
                raise CommandError("no live tail to hand over to")
            if opts["reread"]:
                self.reread(discovery, opts)
                return


            # STEP 1: the ranges — the fills history ends below the
            # live cursor the first time, below itself ever after
            # ====================================================
            planned = ScanSegment.objects.filter(stream="fills_v3").aggregate(m=Min("start_block"))["m"]
            fills_end = (planned if planned is not None else fills.next_block) - 1
            ranges = []
            if opts["fills_from"] <= fills_end:
                ranges.append(("fills_v3", opts["fills_from"], fills_end))
            if not ScanSegment.objects.filter(stream="discovery_v3").exists():
                ranges.append(("discovery_v3", V3_FIRST_BLOCK, discovery.next_block - 1))
            if not ranges:
                self.stdout.write(f"nothing to plan: the V3 history is planned from block {planned:,} on, "
                                  f"the live tail reads the V3 exchange from {segments.v3_fills_from():,}")
                return


            # STEP 2: the segments, all or none
            # =================================
            for stream, start, end in ranges:
                self.stdout.write(f"{stream}: blocks {start:,} to {end:,} ({end - start + 1:,}) "
                                  f"in segments of {opts['size']:,}")
            if opts["dry_run"]:
                self.stdout.write("dry run — nothing planned")
                return
            with transaction.atomic():
                for stream, start, end in ranges:
                    count = segments.plan(stream, start, end, opts["size"])
                    self.stdout.write(f"{stream}: {count} segments planned")
            self.stdout.write(f"the live tail reads the V3 exchange from block {segments.v3_fills_from():,} on")






    ############################################################
    # Command.reread
    ############################################################
    #
    # The discovery history once more, under the same lock:
    # its segments back to pending at their start, new ones
    # from the block after the last of them to the block
    # before the live discovery cursor — all or none. A live
    # tail that beats without reporting the kinds this code
    # reads is one from before it: refused, as in check_tail.
    ############################################################

    def reread(self, discovery, opts):
        beat = last_beat("live")
        if beat and beat.get("at"):
            age = (timezone.now() - datetime.fromisoformat(beat["at"])).total_seconds()
            if age <= BEAT_FRESH_S and beat.get("v3_kinds") != KINDS:
                raise CommandError("the running live tail does not read what this code reads — restart "
                                   f"polyscanner-live first (its heartbeat, {age:.0f} s old, says "
                                   f"{json.dumps(beat)[:160]})")

        history = ScanSegment.objects.filter(stream="discovery_v3")
        top = history.aggregate(m=Max("end_block"))["m"]
        start, end = (V3_FIRST_BLOCK if top is None else top + 1), discovery.next_block - 1
        self.stdout.write(f"discovery_v3: {history.count()} segments back to their start")
        if start <= end:
            self.stdout.write(f"discovery_v3: blocks {start:,} to {end:,} ({end - start + 1:,}) "
                              f"in segments of {opts['size']:,}")
        if opts["dry_run"]:
            self.stdout.write("dry run — nothing planned")
            return
        with transaction.atomic():
            history.update(status="pending", next_block=F("start_block"), worker="", last_error="", error_count=0,
                           updated_at=timezone.now())
            if start <= end:
                segments.plan("discovery_v3", start, end, opts["size"])
        waiting = ScanSegment.objects.filter(stream="discovery_v3", status="pending").count()
        self.stdout.write(f"discovery_v3: {waiting} segments to read")






    ############################################################
    # Command.check_tail
    ############################################################
    #
    # Refuses the handover to a live tail that would not take
    # it: one that beats now and does not say what it knows
    # of V3. A tail that is not running passes — whichever
    # starts next reads the ledger first.
    ############################################################

    def check_tail(self):
        beat = last_beat("live")
        if not beat or not beat.get("at"):
            return
        age = (timezone.now() - datetime.fromisoformat(beat["at"])).total_seconds()
        if age <= BEAT_FRESH_S and "v3_fills_from" not in beat:
            raise CommandError("the running live tail is from before V3 — restart polyscanner-live on the new "
                               f"code first (its heartbeat, {age:.0f} s old, says {json.dumps(beat)[:120]})")
