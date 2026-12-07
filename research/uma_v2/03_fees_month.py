############################################################
#  [*] uma_v2/03_fees_month — the taker fee constant θ per
#      category × month
#
#  favorites_v2 found the V2 fee to be fee = θ · tokens ·
#  p · (1 - p) with θ fixed per category — but θ moved
#  (sports and "other" 0.03 → 0.05 from the week of
#  2026-07-13, economics 0.04 → 0.05 from mid-June). This
#  study charges θ per category × calendar month, measured on
#  that month's taker fills of trades_v2:
#
#    θ = Σ fee_usd / Σ tokens · p · (1 - p)
#
#  (fee_usd: the V1 exchanges' BUY fee is in tokens, worth
#  fee · price — the production rule). The cost of buying at
#  q is then θ · (1 - q) per $ of notional. Months in which
#  the constant changed (July for sports / other) get the
#  fill-weighted mix — reported, with the weekly series as
#  the check.
#
#  Outputs: results/fee_theta_month.csv (category, month, θ,
#  fills) and results/fee_theta_week.csv.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/uma_v2/03_fees_month.py
############################################################


from uma_lib import MARKETS_PATH, open_con, save








############################################################
# main
############################################################
#
# One grouped pass over the taker rows of trades_v2 →
# θ per (category, week); the monthly table folds the weeks.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wk AS
        SELECT m.category, date_trunc('week', to_timestamp(t.epoch)) AS week,
               strftime(to_timestamp(t.epoch), '%Y-%m') AS month,
               count(*) AS n,
               sum(CASE WHEN t.exchange IN (1, 2) AND t.direction = 'BUY' THEN t.fee * t.price ELSE t.fee END) AS fee_usd,
               sum(t.tok * t.price * (1 - t.price)) AS base
        FROM trades_v2 t JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
        WHERE t.role = 'taker' AND t.tok > 0 AND t.price > 0 AND t.price < 1
        GROUP BY ALL
    """)
    save(con.execute("""
        SELECT category, month, sum(fee_usd) / sum(base) AS theta, sum(n) AS n FROM wk GROUP BY ALL ORDER BY 1, 2
    """).df(), "fee_theta_month")
    save(con.execute("""
        SELECT category, week, fee_usd / base AS theta, n FROM wk ORDER BY 1, 2
    """).df(), "fee_theta_week", echo=False)








if __name__ == "__main__":
    main()
