############################################################
#  [*] Discovery write tests — events, links, closed flags
#
#  DiscoveryStream.write against the database, with payloads
#  built by hand (test_discovery.py covers build_payload on
#  real logs): every neg-risk group is one Event row whatever
#  order its questions and its MarketPrepared arrive in, a
#  Gamma event of the catalog seed takes over its group
#  instead of being duplicated, a Gamma event id is never
#  claimed twice, a resolution closes Gamma rows too, a
#  tape stub (polyscanner 0014) is filled wholly and becomes
#  a chain row, and a re-run of a payload changes nothing.
############################################################


from django.db import connection
from django.test import TestCase

from polyscanner.ingest.discovery import DiscoveryStream
from polyscanner.models import Event, Market, MarketResolution

GROUP = "0x" + "4a" * 31 + "00"
OTHER_GROUP = "0x" + "4b" * 31 + "00"








############################################################
# record / event / payload
############################################################
#
# A market record as build_payload makes one — a neg-risk
# question of `group` when one is given — a group's event
# entry (title and Gamma id None = the step holds no
# MarketPrepared for it), and a payload around them.
#
# Used by:
#   - DiscoveryWriteTests (below)
############################################################

def record(n, group=None, **fields):
    question_id = (group[:-2] + f"{n:02x}") if group else "0x" + f"{n:064x}"
    return {
        "condition_id": "0x" + f"{n:064x}", "may_create": True, "question_id": question_id,
        "oracle": "0xd91e80cf2e7be2e162c6513ced06f1dd0da35296", "outcome_slot_count": 2, "created_block": 100 + n,
        "question": f"Question {n}?", "description": "", "outcomes": ["Yes", "No"], "fallback_outcomes": ["Yes", "No"],
        "neg_risk": group is not None, "neg_risk_market_id": group, "gamma_id": None, "closed": None,
        **fields,
    }


def event(group, title=None, gamma_event_id=None):
    return {"neg_risk_market_id": group, "title": title, "gamma_event_id": gamma_event_id}


def payload(markets=(), events=(), resolutions=()):
    return {"markets": list(markets), "tokens": [], "resolutions": list(resolutions), "events": list(events),
            "stats": {}}








############################################################
# DiscoveryWriteTests
############################################################

class DiscoveryWriteTests(TestCase):

    def write(self, step):
        with connection.cursor() as cur:
            return DiscoveryStream().write(cur, step)


    def event_of(self, n):
        return Market.objects.select_related("event").get(condition_id="0x" + f"{n:064x}").event


    def test_a_question_before_its_group_starts_the_event_the_group_titles(self):
        self.write(payload([record(1, GROUP)], [event(GROUP)]))
        untitled = self.event_of(1)
        self.assertEqual((untitled.neg_risk_market_id, untitled.title, untitled.polymarket_id), (GROUP, None, None))

        self.write(payload(events=[event(GROUP, "Who wins?", "9001")]))
        self.write(payload([record(2, GROUP)], [event(GROUP)]))
        titled = self.event_of(2)
        self.assertEqual((titled.pk, titled.title, titled.polymarket_id), (untitled.pk, "Who wins?", "9001"))
        self.assertEqual(self.event_of(1).pk, untitled.pk)
        self.assertEqual(Event.objects.count(), 1)


    def test_a_group_before_its_questions_links_them_on_insert(self):
        self.write(payload(events=[event(GROUP, "Who wins?", "9001")]))
        self.write(payload([record(1, GROUP), record(2, GROUP)], [event(GROUP)]))
        self.assertEqual({self.event_of(1).title, self.event_of(2).title}, {"Who wins?"})
        self.assertEqual(Event.objects.count(), 1)


    def test_a_seed_event_takes_over_its_group(self):
        seed = Event.objects.create(polymarket_id="77", slug="old-event", title="Old event")
        Market.objects.create(condition_id="0x" + f"{1:064x}", source="gamma", event=seed, neg_risk=True)
        # the old question's resolution names its group; a new question joins later
        self.write(payload([record(1, GROUP, may_create=False, closed=True)], [event(GROUP)]))
        self.write(payload([record(2, GROUP)], [event(GROUP)]))
        seed.refresh_from_db()
        self.assertEqual(seed.neg_risk_market_id, GROUP)
        self.assertEqual((self.event_of(1).pk, self.event_of(2).pk), (seed.pk, seed.pk))
        self.assertEqual(Event.objects.count(), 1)


    def test_a_group_naming_a_seed_events_gamma_id_joins_it(self):
        seed = Event.objects.create(polymarket_id="77", slug="old-event", title="Old event")
        self.write(payload([record(1, GROUP)], [event(GROUP, "Old event, on chain", "77")]))
        seed.refresh_from_db()
        self.assertEqual((seed.neg_risk_market_id, seed.title), (GROUP, "Old event"))
        self.assertEqual(self.event_of(1).pk, seed.pk)
        self.assertEqual(Event.objects.count(), 1)


    def test_a_gamma_event_id_is_never_claimed_twice(self):
        held = Event.objects.create(polymarket_id="55", neg_risk_market_id="0x" + "ee" * 32, title="Held")
        self.write(payload(events=[event(GROUP, "A", "55"), event(OTHER_GROUP, "B", "66"),
                                   event("0x" + "4c" * 31 + "00", "C", "66")]))
        ids = dict(Event.objects.exclude(pk=held.pk).values_list("neg_risk_market_id", "polymarket_id"))
        self.assertEqual(ids, {GROUP: None, OTHER_GROUP: "66", "0x" + "4c" * 31 + "00": None})


    def test_a_resolution_closes_gamma_rows_too(self):
        Market.objects.create(condition_id="0x" + f"{1:064x}", source="gamma", closed=False)
        self.write(payload([record(1, may_create=False, closed=True)]))
        self.assertTrue(Market.objects.get(condition_id="0x" + f"{1:064x}").closed)


    def test_a_gamma_rows_event_is_kept(self):
        seed = Event.objects.create(polymarket_id="77", slug="old-event", title="Old event")
        Event.objects.create(neg_risk_market_id=GROUP, title="Placeholder")
        Market.objects.create(condition_id="0x" + f"{1:064x}", source="gamma", event=seed)
        self.write(payload([record(1, GROUP, may_create=False)], [event(GROUP)]))
        self.assertEqual(self.event_of(1).pk, seed.pk)


    def test_a_tape_stub_is_filled_and_becomes_a_chain_row(self):
        Market.objects.create(condition_id="0x" + f"{1:064x}", source="tape")
        self.write(payload([record(1, GROUP)], [event(GROUP, "Who wins?", "9001")]))
        market = Market.objects.get(condition_id="0x" + f"{1:064x}")
        self.assertEqual((market.source, market.question, market.neg_risk, market.created_block),
                         ("chain", "Question 1?", True, 101))
        self.assertEqual(market.question_id, GROUP[:-2] + "01")
        self.assertEqual(self.event_of(1).title, "Who wins?")
        self.assertEqual(Market.objects.count(), 1)


    def test_a_rerun_changes_nothing(self):
        step = payload([record(1, GROUP, closed=True), record(2)], [event(GROUP, "Who wins?", "9001")],
                       [{"condition_id": "0x" + f"{1:064x}", "payout_numerators": [1, 0], "winning_index": 0,
                         "resolved_block": 200, "resolved_at": "2026-10-27T12:00:00+00:00"}])
        self.assertGreater(self.write(step), 0)
        self.assertEqual(self.write(step), 0)
        self.assertEqual(MarketResolution.objects.count(), 1)
        self.assertIsNone(self.event_of(2))
