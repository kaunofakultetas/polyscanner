############################################################
#  [*] 03_fees — the V2 taker fee schedule, measured
#
#  The V1 tape carries no fees; the V2 chain fills carry the
#  exact fee each one paid. A follower buys as a TAKER, so
#  its cost is the taker fee on a BUY of the signalled token
#  at the entry price. Measured on the non-updown V2 tape
#  (02_tape.py v2) as Σ fee $ / Σ notional per
#
#    period    'design' = the validation months (switch →
#              2026-06-30; it also prices the fee-less V1
#              design tape), and each calendar month on its
#              own ('2026-07' … — a test bet pays its own
#              month's rate: the live schedule, a public
#              parameter, not an outcome)
#    category  production category, plus 'all' pooled
#    price_bin decile of the bought token's price
#
#  One aggregate pass to (month, category, price cent)
#  cells; every table is built from those. Checks of the
#  schedule's shape: per-cent price bins and the share of
#  taker buys that paid no fee, per category and month.
#
#    cache/fees.parquet, results/fee_schedule.csv,
#    results/fee_by_cent.csv, results/fee_free_share.csv
#
#    python3 /research/insiders_v2/03_fees.py
############################################################


import numpy as np
import pandas as pd

from insiders_common import study_connect, log, save, tape_path, MARKETS_PATH, FEES_PATH

# months priced by the 'design' schedule (the validation
# months; 2026-04 is the 2.5 days after the switch)
DESIGN_MONTHS = ("2026-04", "2026-05", "2026-06")








############################################################
# rate_table
############################################################
#
# Σ fee / Σ notional and fill counts of the cent cells
# grouped by `by`.
#
# Used by:
#   - main (below)
############################################################

def rate_table(cells, by):
    g = cells.groupby(by, observed=True)[["fee", "usd", "n", "n_free"]].sum().reset_index()
    g["rate"] = g.fee / g.usd
    g["share_free"] = g.n_free / g.n
    return g








############################################################
# main
############################################################
#
# One pass to cent cells → the decile schedule per period
# and category (+ 'all') → cache/fees.parquet; the shape
# checks go to results only.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()


    # STEP 1: every V2 taker BUY into (month, category, cent)
    # =======================================================
    cells = con.execute(f"""
        SELECT m.category, strftime(to_timestamp(t.epoch), '%Y-%m') AS month,
               least(floor(t.price * 100), 99)::INTEGER AS cent,
               sum(t.fee) AS fee, sum(t.usd) AS usd, count(*) AS n, count(*) FILTER (WHERE t.fee = 0) AS n_free
        FROM read_parquet('{tape_path("v2")}') t
        JOIN read_parquet('{MARKETS_PATH}') m USING (mid)
        WHERE NOT is_maker(t.flags) AND is_buy(t.flags) AND t.usd > 0
        GROUP BY ALL
    """).df()
    cells["price_bin"] = np.minimum(cells.cent // 10, 9)
    log(f"taker buys: {cells.n.sum():,} in {len(cells):,} cells")


    # STEP 2: the decile schedule — design pool and each month
    # ========================================================
    design = cells[cells.month.isin(DESIGN_MONTHS)].assign(period="design")
    monthly = cells.assign(period=cells.month)
    both = pd.concat([design, monthly])
    sched = pd.concat([rate_table(both, ["period", "category", "price_bin"]),
                       rate_table(both, ["period", "price_bin"]).assign(category="all")])
    sched[["period", "category", "price_bin", "rate", "n"]].to_parquet(FEES_PATH, index=False)
    save(sched.pivot_table(index=["period", "category"], columns="price_bin", values="rate").reset_index(),
         "fee_schedule")


    # STEP 3: shape checks — per cent, and fee-free fills
    # ===================================================
    save(rate_table(cells, ["category", "cent"]), "fee_by_cent", echo=False)
    save(rate_table(cells, ["category", "month"]), "fee_free_share")








if __name__ == "__main__":
    main()
