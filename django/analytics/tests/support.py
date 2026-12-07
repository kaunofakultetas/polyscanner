############################################################
#  [*] Test support — the wallets and markets of fixtures
#
#  Since the rekey (polyscanner 0018, analytics 0014 and
#  0015) the aggregates name their wallet and their market
#  by catalog id: WalletMarket, MarketStats, MarketSignal,
#  WalletInformed and WalletMarkout through foreign keys,
#  which Django's TestCase checks when each test ends, and
#  WalletStats through a wallet the API joins (it keeps no
#  database FK). So a test that stores an aggregate row
#  stores its wallet and its market first. These give the
#  row of an address or a condition id, made only when it is
#  missing: a test may make the market itself first, with
#  the fields it is about.
############################################################


from polyscanner.models import Market, Wallet








############################################################
# wallet_of
############################################################
#
# The wallet registry's row of `address`, made when it is
# missing. The registry's CHECK takes what trades stores
# and nothing else — lowercase 0x + 40 hex — so every test
# wallet is a real-looking address.
#
# Used by:
#   - analytics/tests/test_api.py — ApiTestCase.make_position,
#     WalletDetailTests, WalletTradesTests, LeaderboardTests
#   - test_smart_money, test_markouts, test_wallet_stats
############################################################

def wallet_of(address):
    wallet, _created = Wallet.objects.get_or_create(address=address)
    return wallet








############################################################
# market_of
############################################################
#
# The catalog row of `condition_id` — nothing but the
# condition id known — or the one the test made already.
#
# Used by:
#   - analytics/tests/test_api.py — ApiTestCase.make_stats
#     and make_position, WalletTradesTests
#   - test_markouts, test_wallet_stats
############################################################

def market_of(condition_id):
    market, _created = Market.objects.get_or_create(condition_id=condition_id)
    return market
