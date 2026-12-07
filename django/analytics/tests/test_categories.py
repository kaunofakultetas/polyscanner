############################################################
#  [*] Category tests — categorize_pending beside ingestion
#
#  Pending MarketStats rows (category NULL) get their
#  category from the catalog text (or the crypto oracle); a
#  row another session holds — the ingestion hook's upsert —
#  is skipped without waiting, and categorized on the next
#  run; the pending rows it cannot categorize yet (no text
#  yet, or a tape stub — what a traded market the catalog
#  lacked became, polyscanner 0014) are never locked at all.
#  The price markets are sorted by who resolves them, before
#  any text rule: a V3 price market by the feed its
#  V3Condition row holds — a coin's is crypto_updown, a
#  commodity's economics, though both are titled "… Up or
#  Down …" — and the CTF's text-less commodity windows by
#  their resolver.
############################################################


from django.db import connection, connections, transaction
from django.test import TransactionTestCase
from django.utils import timezone

from analytics.categories import categorize_pending
from analytics.models import MarketStats
from polyscanner.ingest.contracts import V3_PRICE_REPORTER
from polyscanner.ingest.discovery import PRICE_ORACLE
from polyscanner.models import Market, V3Condition

CRYPTO_ORACLE = "0x58e1745bedda7312c4cddb72618923da1b90efde"








############################################################
# CategorizeTests
############################################################

class CategorizeTests(TransactionTestCase):

    def setUp(self):
        now = timezone.now()
        rows = [("0x" + "1" * 64, "Will Trump win the election?", None),
                ("0x" + "2" * 64, None, CRYPTO_ORACLE),
                ("0x" + "3" * 64, "Will the Lakers win? NBA Finals", None)]
        for cid, question, oracle in rows:
            market = Market.objects.create(condition_id=cid, question=question, oracle=oracle)
            MarketStats.objects.create(market=market, first_at=now, last_at=now)


    def categories(self):
        return dict(MarketStats.objects.values_list("market__condition_id", "category"))


    def test_skips_a_row_held_elsewhere_without_waiting(self):
        other = connections.create_connection("default")
        try:
            with other.cursor() as locker:
                locker.execute("BEGIN")
                locker.execute("SELECT 1 FROM analytics_marketstats"
                               " WHERE market_id = (SELECT id FROM polyscanner_market WHERE condition_id = %s)"
                               " FOR UPDATE", ["0x" + "1" * 64])
                with connection.cursor() as cur:
                    cur.execute("SET lock_timeout = '2s'")
                    self.assertEqual(categorize_pending(cur), 2)
                    cur.execute("RESET lock_timeout")
                locker.execute("ROLLBACK")
        finally:
            other.close()
        self.assertIsNone(self.categories()["0x" + "1" * 64])
        self.assertEqual(self.categories()["0x" + "2" * 64], "crypto_updown")

        # The next run takes the row it skipped
        with connection.cursor() as cur:
            self.assertEqual(categorize_pending(cur), 1)
        self.assertEqual(self.categories()["0x" + "1" * 64], "politics")


    def test_locks_only_the_rows_it_categorizes(self):
        now = timezone.now()
        textless, stub = "0x" + "4" * 64, "0x" + "5" * 64
        Market.objects.create(condition_id=textless)
        Market.objects.create(condition_id=stub, source="tape")
        for cid in (textless, stub):
            MarketStats.objects.create(market=Market.objects.get(condition_id=cid), first_at=now, last_at=now)

        other = connections.create_connection("default")
        try:
            with transaction.atomic(), connection.cursor() as cur:
                self.assertEqual(categorize_pending(cur), 3)
                # Still inside the statement's transaction: the hook
                # can take every row it left alone
                with other.cursor() as hook:
                    hook.execute("BEGIN")
                    hook.execute("SELECT m.condition_id FROM analytics_marketstats s"
                                 " JOIN polyscanner_market m ON m.id = s.market_id WHERE s.category IS NULL"
                                 " ORDER BY 1 FOR UPDATE OF s SKIP LOCKED")
                    self.assertEqual([row[0] for row in hook.fetchall()], [textless, stub])
                    hook.execute("ROLLBACK")
        finally:
            other.close()
        categories = self.categories()
        self.assertEqual((categories[textless], categories[stub]), (None, None))
        self.assertEqual((categories["0x" + "1" * 64], categories["0x" + "2" * 64]), ("politics", "crypto_updown"))
        self.assertIsNotNone(categories["0x" + "3" * 64])


    def test_price_markets_are_sorted_by_feed_and_resolver(self):
        now = timezone.now()
        coin, metal, blind, gold = ("0x01" + f"{n:02x}" * 16 + "00" * 15 for n in (0xa1, 0xa2, 0xa3, 0xa4))
        rows = [(coin, "BTC Up or Down, 2026-12-04 10:10–10:15 UTC", V3_PRICE_REPORTER, "BTC_USD_TWAP_60"),
                (metal, "XAU Up or Down, 2026-12-04 10:15–10:30 UTC", V3_PRICE_REPORTER, "XAU_USD"),
                # a V3 price market whose window could not be read: no title, no feed
                (blind, None, V3_PRICE_REPORTER, None),
                # a commodity window of the CTF era: no text at all, the resolver alone
                (gold, None, PRICE_ORACLE, None)]
        for cid, question, oracle, feed in rows:
            market = Market.objects.create(condition_id=cid, question=question, oracle=oracle)
            MarketStats.objects.create(market=market, first_at=now, last_at=now)
            if oracle == V3_PRICE_REPORTER:
                V3Condition.objects.create(condition_id=cid, reporter=oracle, feed=feed,
                                           window_seconds=300 if feed else None, window_start=now if feed else None)
        with connection.cursor() as cur:
            self.assertEqual(categorize_pending(cur), 6)
        categories = self.categories()
        self.assertEqual((categories[coin], categories[metal], categories[blind], categories[gold]),
                         ("crypto_updown", "economics", None, "economics"))
