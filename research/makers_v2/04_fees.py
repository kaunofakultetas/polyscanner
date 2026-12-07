############################################################
#  [*] 04_fees — what each role paid in V2 (design months)
#
#  The maker's cost side and the mirror of the taker's: per
#  month × category (up/down per window) × role × direction
#  of the V2 chain tape before DESIGN_END:
#
#    fills, USD notional, fee USD, share of fills charged
#    rate        fee / notional
#    theta       median over charged fills of fee / (tok ·
#                p · (1 − p)) — the fee per token is θ ·
#                p(1−p), i.e. θ·(1−p) per $ (favorites_v2)
#
#  V1-contract fills after the switch took a BUY's fee in
#  tokens (fee · price in USD), the V2 contracts in USDC.
#  The test months are measured by 10_test.py itself.
#
#    cache/fees.parquet, results/fees_design.csv,
#    results/fees_roles.csv
#
#    python3 /research/makers_v2/04_fees.py
############################################################


from makers_common import study_connect, log, save, MARKETS_PATH, FEES_PATH, DESIGN_END, CUTOVER_EPOCH








############################################################
# fee_table
############################################################
#
# The grouped fee table for fills with lo <= epoch < hi.
#
# Used by:
#   - main (below), 10_test.py
############################################################

def fee_table(con, lo, hi):
    return con.execute(f"""
        WITH t AS (
            SELECT strftime(to_timestamp(t.epoch), '%Y-%m') AS month,
                   CASE WHEN m.updown THEN 'ud_' || m.ud_h ELSE m.category END AS cat,
                   t.role, t.direction, t.usd, t.tok, t.price,
                   CASE WHEN t.exchange IN (1, 2) AND t.direction = 'BUY' THEN t.fee * t.price ELSE t.fee END AS fee_usd
            FROM trades_v2 t JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
            WHERE t.epoch >= {lo} AND t.epoch < {hi}
        )
        SELECT month, cat, role, direction, count(*) AS fills, sum(usd) AS usd, sum(fee_usd) AS fee,
               avg((fee_usd > 0)::INTEGER) AS charged, sum(fee_usd) / nullif(sum(usd), 0) AS rate,
               median(fee_usd / nullif(tok * price * (1 - price), 0)) FILTER (WHERE fee_usd > 0 AND price > 0
                                                                              AND price < 1) AS theta
        FROM t GROUP BY ALL ORDER BY ALL
    """).df()








############################################################
# main
############################################################
#
# Design-month fee table → cache + the per-category and
# per-role summaries.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    log("V2 fees, design months")
    fees = fee_table(con, CUTOVER_EPOCH, DESIGN_END)
    fees.to_parquet(FEES_PATH, index=False)
    save(fees, "fees_design", echo=False)
    roles = fees.groupby(["role", "direction"]).agg(fills=("fills", "sum"), usd=("usd", "sum"),
                                                    fee=("fee", "sum")).reset_index()
    roles["rate"] = roles.fee / roles.usd
    save(roles, "fees_roles")
    taker = fees[fees.role == "taker"].groupby("cat").agg(usd=("usd", "sum"), fee=("fee", "sum"),
                                                         theta=("theta", "median")).reset_index()
    taker["rate"] = taker.fee / taker.usd
    maker = fees[fees.role == "maker"].groupby("cat").agg(maker_usd=("usd", "sum"),
                                                         maker_fee=("fee", "sum")).reset_index()
    out = taker.merge(maker, on="cat", how="outer")
    out["maker_rate"] = out.maker_fee / out.maker_usd
    # the taker fee pool per $ of maker notional: an upper
    # bound on any fee-funded maker rebate (rebates and
    # liquidity rewards are paid off the tape)
    out["taker_fee_per_maker_usd"] = out.fee / out.maker_usd
    save(out, "fees_by_category")








if __name__ == "__main__":
    main()
