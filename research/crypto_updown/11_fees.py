############################################################
#  [*] 11_fees — forensic evidence of the taker fee level
#
#  The tape has no fee column, but the V1 exchange charges a
#  taker BUY's fee in the RECEIVED asset: the wallet gets
#  `taking - fee` outcome tokens while OrderFilled (hence
#  the tape) reports `taking`. A wallet that buys B tokens
#  as a taker and later sells everything it holds can only
#  sell B·(1 - f): its tape position keeps a residual
#  R = B - S with R / B = the fee rate f (in token terms).
#  In a fee-free market R / B piles up at exactly 0.
#
#  Per (wallet, market) of the BTC/ETH 5m / 15m / 1h / 4h
#  markets: B = tokens of one outcome bought, ALL as taker;
#  S = tokens of that outcome sold (any role); a "full exit"
#  is S ≥ 0.9·B with no other buys of that outcome. The
#  share of full exits with R/B in each bin, by market
#  month × horizon, dates the fee and its level; R/B vs the
#  buy VWAP p tests the fee curve 0.25·(p(1-p))².
#
#  Outputs: results/fees_residual_hist.csv,
#  fees_residual_by_price.csv, fees_daily.csv (per window
#  day: zero-residual share, R/B over curve A, and the c of
#  curve B — dates the fee regimes)
############################################################


import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/crypto_updown")
from updown_common import FILLS, MARKETS_PATH, RESULTS, TEST_END, study_connect  # noqa: E402

BINS = [-1e-9, 1e-6, 0.0025, 0.005, 0.0075, 0.01, 0.0125, 0.015, 0.0175, 0.02, 0.025, 0.03, 0.04, 0.05, 0.1]








############################################################
# fee_curve_a
############################################################
#
# The Jan-Mar 2026 fee shape 0.25·(p(1-p))² — as a share of
# tokens bought (R/B) and equally of the $ notional.
#
# Used by:
#   - main (below)
############################################################

def fee_curve_a(p):
    return 0.25 * (p * (1 - p)) ** 2








############################################################
# exits
############################################################
#
# The full-exit (wallet, market, outcome) rows: taker-only
# buys B at VWAP p, sells S ≥ 0.9·B, residual ratio R/B.
# BUY = (side1 == (long1 = +1)); the outcome is side1.
# Month files are processed one by one (exits_month).
#
# Used by:
#   - main (below)
############################################################

def exits(con):
    parts = []
    for name in sorted(os.listdir(FILLS)):
        parts.append(exits_month(con, f"{FILLS}/{name}"))
    return pd.concat(parts, ignore_index=True)








############################################################
# exits_month
############################################################
#
# The full exits of one month file of cache/fills (one
# month at a time keeps the (mk, address, side) hash
# aggregate small — no spill on the 2-thread / 8GB budget).
#
# Used by:
#   - exits (above)
############################################################

def exits_month(con, path):
    return con.execute(f"""
        WITH m AS (
            SELECT mk, horizon, month, start_epoch // 86400 AS day FROM read_parquet('{MARKETS_PATH}')
            WHERE asset IN ('BTC', 'ETH') AND horizon IN ('5m', '15m', '1h', '4h') AND start_epoch < {TEST_END}
        ),
        f AS (
            SELECT f.mk, f.address, f.side1, f.maker, f.tok, f.usd, f.side1 = (f.long1 = 1) AS buy
            FROM read_parquet('{path}') f JOIN m USING (mk)
        ),
        a AS (
            SELECT mk, address, side1,
                   sum(tok) FILTER (WHERE buy AND NOT maker) AS b_taker,
                   sum(tok) FILTER (WHERE buy AND maker) AS b_maker,
                   sum(usd) FILTER (WHERE buy AND NOT maker) AS usd_b,
                   sum(tok) FILTER (WHERE NOT buy) AS s
            FROM f GROUP BY mk, address, side1
        )
        SELECT m.horizon, m.month, m.day, a.b_taker, a.s, a.usd_b / a.b_taker AS p,
               (a.b_taker - a.s) / a.b_taker AS ratio
        FROM a JOIN m USING (mk)
        WHERE a.b_taker >= 20 AND a.b_maker IS NULL AND a.s >= 0.9 * a.b_taker AND a.s <= a.b_taker + 0.01
    """).df()








############################################################
# main
############################################################
#
# Residual-ratio histograms by month × horizon and the
# ratio-vs-price table for the fee-bearing months.
#
# Used by:
#   - run_all.sh (step 11)
############################################################

def main():
    con = study_connect()
    e = exits(con)
    print(f"full exits: {len(e):,}")


    # STEP 1: histogram of R/B per market month × horizon
    # ===================================================
    e["bin"] = pd.cut(e.ratio.clip(upper=0.0999), BINS)
    h = e.groupby(["horizon", "month", "bin"], observed=False).size().rename("n").reset_index()
    h["share"] = h.n / h.groupby(["horizon", "month"]).n.transform("sum")
    h["bin"] = h.bin.astype(str)
    h.to_csv(f"{RESULTS}/fees_residual_hist.csv", index=False)
    summ = e.groupby(["horizon", "month"]).agg(n=("ratio", "size"), zero=("ratio", lambda x: (x.abs() < 1e-6).mean()),
                                               median=("ratio", "median"),
                                               in_fee_band=("ratio", lambda x: ((x > 0.002) & (x < 0.035)).mean()))
    print(summ.to_string())


    # STEP 2: R/B against the buy price where fees show up
    # (median ratio per price bucket vs the 0.25·(p(1-p))²
    # curve and flat rates)
    # ====================================================
    fee_rows = e[e.ratio > 1e-6].copy()
    fee_rows["p_bucket"] = pd.cut(fee_rows.p, np.arange(0, 1.05, 0.05))
    bp = fee_rows.groupby(["horizon", "month", "p_bucket"], observed=True).agg(
        n=("ratio", "size"), median_ratio=("ratio", "median"), mean_p=("p", "mean")).reset_index()
    bp["curve"] = fee_curve_a(bp.mean_p)
    bp["p_bucket"] = bp.p_bucket.astype(str)
    bp.to_csv(f"{RESULTS}/fees_residual_by_price.csv", index=False)
    print(bp[bp.n >= 30].to_string())


    # STEP 3: date the regimes — per window day, the median of
    # R/B over each candidate curve (1 = that curve fits):
    #   A  0.25·(p(1-p))²   (fee per $ = the same, peak 1.56%)
    #   B  c·(1-p)          (fee per $ = c·(1-p), i.e. c·p(1-p)
    #                        per share), c fitted per day
    # =========================================================
    f = e[e.ratio > 1e-6].copy()
    f["over_a"] = f.ratio / fee_curve_a(f.p)
    f["over_b"] = f.ratio / (1 - f.p)
    d = f.groupby(["horizon", "day"]).agg(n=("ratio", "size"), med_over_a=("over_a", "median"),
                                          c_b=("over_b", "median")).reset_index()
    z = e.groupby(["horizon", "day"]).ratio.apply(lambda x: (x.abs() < 1e-6).mean())
    d["zero_share"] = z.reindex(pd.MultiIndex.from_frame(d[["horizon", "day"]])).values
    d["date"] = pd.to_datetime(d.day * 86400, unit="s").dt.strftime("%Y-%m-%d")
    d.to_csv(f"{RESULTS}/fees_daily.csv", index=False)
    late = d[(d.date >= "2026-03-20") & (d.n >= 200)]
    print(late[["horizon", "date", "n", "zero_share", "med_over_a", "c_b"]].to_string())








if __name__ == "__main__":
    main()
