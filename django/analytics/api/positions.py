############################################################
#  [*] Positions — wallet × market ledger rows with PnL
#
#  WalletMarket rows as the API shows them, shared by the
#  market holders list and the wallet positions list. The
#  PnL convention is research/README.md's (token1-
#  equivalent, exact):
#
#    resolved  pnl = cash + win1 · tok1   ("realized")
#    open      pnl = cash + p · tok1      ("marked" at the
#                    market's last maker price,
#                    p = MarketStats.last_price1)
#
#  win1 is the payout of one token1: 1 when outcome 0 won,
#  0 when outcome 1 won, payout[0] / Σ payout for a split
#  (cancelled, e.g. 50/50) resolution — one formula, exact
#  for any payout vector. It is computed in SQL (the x.win1
#  column of POSITION_JOINS) so lists can ORDER BY the PnL.
#  WalletStats.pnl_resolved (the nightly rebuild) counts
#  only 0/1 winners, so split-resolved markets show a
#  realized PnL here that the wallet totals leave out.
#
#  position1 = tok1 is the net position in token1 units:
#  positive = long outcome 0 (answer1), negative = long
#  outcome 1. vwap_long1 / vwap_short1 are the average
#  token1-equivalent prices of the wallet's long / short
#  fills (the ledger keeps ptok / tok sums).
############################################################


from .common import rnd, to_api


# The join tail for a WalletMarket row aliased `w`: its
# wallet's address (wl), its market (m), resolution (r) and
# stats (s), plus x.win1 — NULL while the market is
# unresolved. Each lookup is a LATERAL … LIMIT 1 subquery by
# the row's ids, which the planner cannot flatten into a
# hash join: a wallet with 100k positions costs four primary-
# key probes per row, never a scan of the catalog tables
POSITION_JOINS = """
    LEFT JOIN LATERAL (
        SELECT address FROM polyscanner_wallet
        WHERE id = w.wallet_id LIMIT 1
    ) wl ON true
    LEFT JOIN LATERAL (
        SELECT id, condition_id, question, slug FROM polyscanner_market
        WHERE id = w.market_id LIMIT 1
    ) m ON true
    LEFT JOIN LATERAL (
        SELECT market_id, winning_index, payout_numerators FROM polyscanner_marketresolution
        WHERE market_id = w.market_id LIMIT 1
    ) r ON true
    LEFT JOIN LATERAL (
        SELECT category, last_price1 FROM analytics_marketstats
        WHERE market_id = w.market_id LIMIT 1
    ) s ON true
    CROSS JOIN LATERAL (
        SELECT CASE
            WHEN r.winning_index = 0 THEN 1.0::float
            WHEN r.winning_index = 1 THEN 0.0::float
            WHEN jsonb_typeof(r.payout_numerators -> 0) = 'number'
                 AND jsonb_typeof(r.payout_numerators -> 1) = 'number'
            THEN CASE WHEN (r.payout_numerators ->> 0)::float + (r.payout_numerators ->> 1)::float > 0
                      THEN (r.payout_numerators ->> 0)::float
                           / ((r.payout_numerators ->> 0)::float + (r.payout_numerators ->> 1)::float)
                 END
        END AS win1
    ) x
"""

# Everything position_row reads, over POSITION_JOINS
POSITION_COLUMNS = """
    w.market_id, wl.address, m.condition_id, w.n_trades, w.n_maker, w.usd_vol, w.usd_buy, w.usd_sell,
    w.cash, w.tok1,
    w.tok_long1, w.tok_short1, w.ptok_long1, w.ptok_short1, w.first_at, w.last_at,
    m.question, m.slug, s.category, s.last_price1,
    r.market_id IS NOT NULL AS resolved, r.winning_index, x.win1,
    w.cash + coalesce(x.win1, s.last_price1) * w.tok1 AS pnl
"""








############################################################
# position_row
############################################################
#
# One POSITION_COLUMNS row → the API's position object (the
# ledger, both entry prices and the PnL with its kind).
# pnl is null only for an unresolved market that never had
# a maker fill to mark it at.
#
# Used by:
#   - markets_views.market_detail — the holders lists
#   - wallets_views.wallet_detail — the positions list
############################################################

def position_row(row):
    if row["win1"] is not None:
        pnl_kind = "realized"
    elif row["last_price1"] is not None:
        pnl_kind = "marked"
    else:
        pnl_kind = None

    return {
        "address": row["address"],
        "condition_id": row["condition_id"],
        "position1": rnd(row["tok1"], 4),
        "cash": rnd(row["cash"], 2),
        "vwap_long1": rnd(row["ptok_long1"] / row["tok_long1"], 4) if row["tok_long1"] else None,
        "vwap_short1": rnd(row["ptok_short1"] / row["tok_short1"], 4) if row["tok_short1"] else None,
        "n_trades": row["n_trades"],
        "n_maker": row["n_maker"],
        "usd_vol": rnd(row["usd_vol"], 2),
        "usd_buy": rnd(row["usd_buy"], 2),
        "usd_sell": rnd(row["usd_sell"], 2),
        "resolved": row["resolved"],
        "winning_index": row["winning_index"],
        "payout1": rnd(row["win1"], 4),
        "mark_price1": rnd(row["last_price1"], 4),
        "pnl": rnd(row["pnl"], 2),
        "pnl_kind": pnl_kind,
        "first_at": to_api(row["first_at"]),
        "last_at": to_api(row["last_at"]),
    }
