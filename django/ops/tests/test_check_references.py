############################################################
#  [*] check_references tests — the logical joins' orphans
#
#  A clean database passes; each kind of orphan, planted
#  alone, fails the run and is named: a fill on a token
#  unknown for a day, a fill left unattributed on a known
#  token, an attributed fill whose wallet the registry lacks,
#  a wallet stats row without its wallet, a CTF condition
#  moved to V3 whose market never got the V3 tokens. Young
#  unknown fills pass (list_traded_markets has not had its
#  chance yet). A fill on a market's V3 alias is a fill on a
#  known token; fills on V3's parlays, which have no market
#  yet, are counted in a note and fail nothing — a token of
#  a V3 binary market or of a group's question, unknown for
#  a day, does.
############################################################


from datetime import datetime, timedelta, timezone
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase

from analytics.models import WalletStats
from polyscanner.models import Market, MarketToken, TokenAlias, V3Condition, Wallet
from polyscanner.tests.support import write_fills

COLUMNS = ["time", "block_number", "tx_hash", "log_index", "address", "role", "direction",
           "condition_id", "token_id", "source"]
SIGNER = "0x" + "cd" * 20

# V3 token ids: a binary market's outcome 0, a position of a
# group's question and one of a parlay
V3_CONDITION = "0x01" + "4e" * 16 + "00" * 15
V3_BINARY = int(V3_CONDITION, 16)
V3_GROUP = int("0202b10b8d0063e356f20bb06224775def000b00000000000000000000000500", 16)
V3_PARLAY = int("03dbfcdd8fd6e1e17e9a9838cde71338d2000000000000000000000000000000", 16)








############################################################
# CheckReferencesTests
############################################################

class CheckReferencesTests(TestCase):

    def setUp(self):
        with connection.cursor() as cur:
            cur.execute("SELECT drop_chunks('trades', older_than => now() + INTERVAL '100 years')")
        self.market = Market.objects.create(condition_id="0x" + "e" * 64)
        MarketToken.objects.create(token_id=11, market=self.market, outcome="Yes", outcome_index=0)
        Wallet.objects.create(address=SIGNER)


    def fill(self, hours_ago, token, condition=None, address=SIGNER):
        write_fills(COLUMNS, [[
            datetime.now(timezone.utc) - timedelta(hours=hours_ago), 1, "ab" * 32, 0, address, "taker", "BUY",
            condition, token, 1,
        ]])


    def fill_of_a_lost_wallet(self):
        # The writer registers every signer, so the orphan is a
        # fill whose wallet row went afterwards
        self.fill(2, 11, self.market.condition_id, address="0x" + "ef" * 20)
        Wallet.objects.filter(address="0x" + "ef" * 20).delete()


    def check(self):
        out = StringIO()
        try:
            call_command("check_references", stdout=out)
        except CommandError as error:
            return out.getvalue(), str(error)
        return out.getvalue(), None


    def test_a_clean_database_passes(self):
        self.fill(2, 11, self.market.condition_id)
        self.fill(2, 99)                                       # unknown, but only for two hours
        out, error = self.check()
        self.assertIsNone(error)
        self.assertNotIn("FAIL", out)


    def test_each_orphan_is_named(self):
        cases = [
            (lambda: self.fill(30, 99), "unknown tokens"),
            (lambda: self.fill(2, 11), "late fills"),
            (self.fill_of_a_lost_wallet, "trades → wallet"),
            (lambda: WalletStats.objects.create(wallet_id=987654), "wallet stats → wallet"),
            (lambda: self.fill(30, V3_BINARY), "unknown tokens"),
            (lambda: self.fill(30, V3_GROUP), "unknown tokens"),
            (lambda: V3Condition.objects.create(condition_id=V3_CONDITION, ctf_condition_id="0x" + "f" * 64),
             "moved markets → their V3 tokens"),
        ]
        for plant, name in cases:
            with self.subTest(orphan=name):
                with connection.cursor() as cur:
                    cur.execute("SAVEPOINT planted")
                plant()
                out, error = self.check()
                self.assertIn(f"FAIL {name}", out)
                self.assertIn(name, error)
                self.assertEqual(out.count("FAIL"), 1)
                with connection.cursor() as cur:
                    cur.execute("ROLLBACK TO SAVEPOINT planted")


    def test_a_fill_on_a_v3_alias_is_a_fill_on_a_known_token(self):
        TokenAlias.objects.create(token_id=V3_BINARY, market=self.market, outcome_index=0)
        V3Condition.objects.create(condition_id=V3_CONDITION, ctf_condition_id=self.market.condition_id)
        self.fill(30, V3_BINARY, self.market.condition_id)
        out, error = self.check()
        self.assertIsNone(error)
        self.assertNotIn("FAIL", out)

        # left unattributed it is late, not unknown
        self.fill(30, V3_BINARY)
        out, error = self.check()
        self.assertIn("FAIL late fills", out)
        self.assertEqual(out.count("FAIL"), 1)


    def test_fills_on_v3_parlays_are_noted_and_fail_nothing(self):
        self.fill(30, V3_PARLAY)
        self.fill(40, V3_PARLAY + 1)
        self.fill(50, V3_PARLAY + 1)
        out, error = self.check()
        self.assertIsNone(error)
        self.assertNotIn("FAIL", out)
        self.assertIn("note V3 parlays have no market yet (fills of the last 7 days): 2 tokens, 3 fills", out)
