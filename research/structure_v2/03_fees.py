############################################################
#  [*] structure_v2/03_fees — the V2 taker fee schedule
#
#  Every trade the study evaluates is a taker BUY of a token
#  (Yes legs, No legs, single tokens), so the cost model is
#  the fee a taker paid per $ of notional when buying a
#  token at price q, measured on the V2 tape (trades_v2,
#  DESIGN window only: fills before 2026-07-01):
#
#    rate(q, category) = Σ fee / Σ usd over taker BUY fills
#                        whose token price is in q's bin
#
#  1c bins (0.1c below 2c and above 98c, where the tick is
#  finer); a category bin with under MIN_USD of notional
#  falls back to the pooled curve. Also reported: the same
#  for taker SELL fills (vs. the sold token's price), the
#  share of maker fills that paid any fee, and the implied
#  shape fee / (tok · q · (1 − q)) — a constant per category
#  would mean the schedule is the textbook p(1-p) formula.
#
#  Outputs: cache/fee_schedule.parquet (category, q_mid,
#  rate; read by fees_lib), results/fee_schedule.csv (5c
#  bins, BUY and SELL, per category), results/fee_makers.csv.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/03_fees.py
############################################################


import os

import numpy as np
import pandas as pd

from structure_lib import FEES_PATH, MARKETS_PATH, TEST_START, log, open_con, save

# a category's own bin needs this much notional, else the
# pooled curve is used there
MIN_USD = 20_000

# fine bins: 0.1c below 2c (bins 0-19), 1c in the body
# (20-115), 0.1c above 98c (116-135)
BIN_SQL = """
    CASE WHEN q < 0.02 THEN floor(q * 1000)
         WHEN q < 0.98 THEN 20 + floor((q - 0.02) * 100)
         ELSE 116 + least(floor((q - 0.98) * 1000), 19) END
"""








############################################################
# bin_mid
############################################################
#
# The price at the middle of a BIN_SQL bin.
#
# Used by:
#   - main (below)
############################################################

def bin_mid(b):
    return np.where(b < 20, (b + 0.5) / 1000, np.where(b < 116, 0.02 + (b - 20 + 0.5) / 100, 0.98 + (b - 116 + 0.5) / 1000))








############################################################
# taker_bins
############################################################
#
# Σ fee, Σ usd, Σ tok·q·(1−q) and fills of V2 taker fills
# (design window, non-up/down unless `updown`) per category
# × direction × fine price bin.
#
# Used by:
#   - main (below)
############################################################

def taker_bins(con):
    return con.execute(f"""
        WITH t AS (
            SELECT t.direction, t.price AS q, t.usd, t.tok, t.fee, coalesce(m.category, 'other') AS category,
                   t.exchange
            FROM trades_v2 t
            JOIN (SELECT condition_id, category FROM read_parquet('{MARKETS_PATH}')) m USING (condition_id)
            WHERE t.role = 'taker' AND t.epoch < {TEST_START} AND t.usd > 0
        )
        SELECT category, direction, exchange, ({BIN_SQL})::INTEGER AS bin,
               count(*) AS fills, sum(usd) AS usd, sum(fee) AS fee, sum(tok * q * (1 - q)) AS tqq,
               count(*) FILTER (WHERE fee > 0) AS fills_fee
        FROM t GROUP BY ALL
    """).df()








############################################################
# main
############################################################
#
# Fine bins → the BUY schedule per category (with the
# pooled fallback) → cache; 5c report bins; maker fees.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    b = taker_bins(con)
    log(f"{b.fills.sum():,} taker fills, ${b.usd.sum() / 1e9:.2f}B, fee ${b.fee.sum() / 1e6:.2f}M")
    b["q_mid"] = bin_mid(b.bin.to_numpy())


    # STEP 1: the BUY schedule — category bins with enough
    # notional, the pooled curve elsewhere
    # ====================================================
    buy = b[b.direction == "BUY"].groupby(["category", "bin", "q_mid"])[["usd", "fee", "fills"]].sum().reset_index()
    pooled = buy.groupby(["bin", "q_mid"])[["usd", "fee", "fills"]].sum().reset_index().assign(category="all")
    pooled["rate"] = pooled.fee / pooled.usd
    buy = buy[buy.usd >= MIN_USD].copy()
    buy["rate"] = buy.fee / buy.usd
    sched = pd.concat([pooled[pooled.usd > 0], buy], ignore_index=True)
    sched[["category", "q_mid", "rate", "usd", "fills"]].to_parquet(f"{FEES_PATH}.part", index=False)
    os.replace(f"{FEES_PATH}.part", FEES_PATH)


    # STEP 2: report bins (5c) for BUY and SELL, plus shape
    # =====================================================
    b["q5"] = (np.floor(b.q_mid * 20) / 20).clip(0, 0.95)
    rep = pd.concat([b.assign(category="ALL"), b]).groupby(["category", "direction", "q5"])[["usd", "fee", "tqq", "fills", "fills_fee"]].sum().reset_index()
    rep["rate"] = rep.fee / rep.usd
    rep["fee_per_tqq"] = rep.fee / rep.tqq
    rep["share_fills_with_fee"] = rep.fills_fee / rep.fills
    save(rep, "fee_schedule", max_rows=120)
    ex = b.groupby(["exchange", "direction"])[["usd", "fee", "fills", "fills_fee"]].sum().reset_index()
    ex["rate"] = ex.fee / ex.usd
    save(ex, "fee_by_exchange")


    # STEP 3: do makers pay?
    # ======================
    mk = con.execute(f"""
        SELECT count(*) AS fills, count(*) FILTER (WHERE fee > 0) AS fills_fee, sum(usd) AS usd, sum(fee) AS fee
        FROM trades_v2 WHERE role = 'maker' AND epoch < {TEST_START}
    """).df()
    mk["rate"] = mk.fee / mk.usd
    save(mk, "fee_makers")








if __name__ == "__main__":
    main()
