############################################################
#  [*] Test support — up/down rows with their parents
#
#  Since migrations 0008 / 0009 a window needs its catalog
#  market and its creator's account, and Django's TestCase
#  checks those deferred foreign keys when each test ends —
#  so a test that stores a window must store its parents
#  too. These write them in the order production does
#  (market, account, window), each parent only when it is
#  missing: a test may make the market or the account itself
#  first, with the fields it is about.
############################################################


from polyscanner.models import Market
from updown.identify import CRYPTO_ORACLE
from updown.models import UpdownAccount, UpdownWindow








############################################################
# make_market
############################################################
#
# The catalog row of a crypto-resolver market (a chain
# market of the resolver's oracle, nothing else known), or
# the one the test made already.
#
# Used by:
#   - make_window (below)
#   - test_horizons, test_review, test_windows — the pending
#     markets the identify job is handed (test_horizons also
#     the market a resolution is stored for)
############################################################

def make_market(cid):
    market, _created = Market.objects.get_or_create(condition_id=cid,
                                                    defaults={"oracle": CRYPTO_ORACLE, "source": "chain"})
    return market








############################################################
# make_window
############################################################
#
# A stored window of market `cid` (make_market) created by
# `creator` — the account added when the registry lacks it:
# labelled with the window's asset and horizon when the row
# has both (a learned account, as an identified window's
# creator is), else unknown. `fields` are the window's other
# columns.
#
# Used by:
#   - test_api, test_blend, test_efficiency, test_fairvalue,
#     test_horizons, test_review
############################################################

def make_window(cid, creator=None, **fields):
    make_market(cid)
    if creator is not None:
        labelled = fields.get("asset") and fields.get("horizon")
        UpdownAccount.objects.get_or_create(sender=creator, defaults={
            "asset": fields.get("asset") if labelled else None,
            "horizon": fields.get("horizon") if labelled else None,
            "source": "learned" if labelled else "unknown",
        })
    return UpdownWindow.objects.create(condition_id=cid, creator_id=creator, **fields)
