############################################################
#  [*] learn_updown_accounts tests — labelling + back-fill
#
#  updown/learn.py against the throwaway database with the
#  Binance REST klines stubbed: an unknown 5m creator whose
#  resolved outcomes follow SOL's moves (and not the other
#  candidates') is labelled SOL at a margin ≥ ln 1000, and
#  its rows become outcome_match rows with windows; a
#  creator matching none of the candidates fails the guard
#  and stays unlabelled.
############################################################


import math
from datetime import datetime, timezone
from unittest import mock

from django.test import TestCase

from polyscanner.models import Market, MarketResolution
from updown import identify, learn
from updown.models import UpdownAccount, UpdownWindow

SENDER = "0x" + "5a" * 20
BASE = 1_790_000_100








############################################################
# LearnTests
############################################################

class LearnTests(TestCase):

    def make_rows(self, pattern):
        UpdownAccount.objects.create(sender=SENDER, source="unknown")
        for i in range(40):
            ts = BASE + 300 * i
            cid = "0x" + f"{0xabc000 + i:064x}"
            market = Market.objects.create(condition_id=cid, oracle=identify.CRYPTO_ORACLE, source="chain")
            UpdownWindow.objects.create(condition_id=cid, method="unknown", creator_id=SENDER, created_block=100 + i,
                                        created_ts=datetime.fromtimestamp(ts, timezone.utc))
            up = pattern(identify.window_start(ts, "5m"))
            MarketResolution.objects.create(market=market, payout_numerators=[1, 0] if up else [0, 1],
                                            winning_index=0 if up else 1, source="chain")


    def fake_klines(self, session, symbol, interval, start, end, pace=0.25, timeout=20):
        out = []
        for t in range(start - start % 300, end, 300):
            k = t // 300
            up = (k % 2 == 0) if symbol == "SOLUSDT" else ((k * 7 + len(symbol)) % 3 == 0)
            out.append((t, 100.0, 0, 0, 100.1 if up else 99.9, 1.0))
        return out


    def test_labels_and_back_fills(self):
        self.make_rows(lambda start: (start // 300) % 2 == 0)
        with mock.patch("updown.reference.fetch_rest_klines", self.fake_klines):
            result = learn.learn_one(SENDER, None, ["BTC", "ETH", "SOL", "XRP"])
        self.assertEqual((result["result"], result["asset"], result["horizon"]), ("learned", "SOL", "5m"))
        self.assertGreater(result["margin_nats"], math.log(1000))
        account = UpdownAccount.objects.get(sender=SENDER)
        self.assertEqual((account.asset, account.horizon, account.source), ("SOL", "5m", "learned"))
        rows = UpdownWindow.objects.filter(creator_id=SENDER)
        self.assertEqual(set(rows.values_list("asset", "horizon", "method", "confidence")),
                         {("SOL", "5m", "outcome_match", 0.998)})
        self.assertFalse(rows.filter(start__isnull=True).exists())


    def test_no_candidate_fits_the_guard(self):
        self.make_rows(lambda start: (start // 900) % 2 == 0)
        with mock.patch("updown.reference.fetch_rest_klines", self.fake_klines):
            result = learn.learn_one(SENDER, None, ["BTC", "SOL"])
        self.assertNotEqual(result["result"], "learned")
        self.assertIsNone(UpdownAccount.objects.get(sender=SENDER).asset)
