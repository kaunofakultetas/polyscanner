############################################################
#  [*] export_v2 — the V2-era chain tape as research parquet
#
#  The V1 tape (users.parquet) stops at the exchange switch
#  of 2026-04-28; everything after it lives only in the
#  production TimescaleDB (decoded from chain, exact amounts,
#  with the fee each fill paid). Studies must not query the
#  production database, so this one-off export streams it
#  into parquet once, read by research_common's markets_v2 /
#  trades_v2 views:
#
#    psql … -c "\copy (<TRADES_SQL month>) TO STDOUT CSV" \
#      | docker run -i … python3 export_v2.py trades 2026-05
#    psql … -c "\copy (<MARKETS_SQL>) TO STDOUT CSV" \
#      | docker run -i … python3 export_v2.py markets
#
#  (`python3 export_v2.py sql trades 2026-05` / `sql markets`
#  prints the query to feed psql.) Reads CSV from stdin,
#  writes common/cache/v2/trades_<month>.parquet or
#  markets_v2.parquet with zstd.
############################################################


import os
import sys

import duckdb

OUT = "/research/common/cache/v2"

# Chain rows of one calendar month, attributed only (the
# ~22k unattributed fills name no market)
TRADES_SQL = """
    SELECT extract(epoch FROM time)::bigint, block_number, log_index, address, role, direction,
           usd_amount, token_amount, price, condition_id, nonusdc_side, coalesce(fee, 0), coalesce(counterparty, ''),
           exchange
    FROM trades
    WHERE source = 1 AND condition_id IS NOT NULL
      AND time >= '{month}-01'::timestamptz AND time < ('{month}-01'::timestamptz + interval '1 month')
"""

TRADES_COLUMNS = {
    "epoch": "BIGINT", "block": "BIGINT", "log_index": "INTEGER", "address": "VARCHAR", "role": "VARCHAR",
    "direction": "VARCHAR", "usd": "DOUBLE", "tok": "DOUBLE", "price": "DOUBLE", "condition_id": "VARCHAR",
    "side": "VARCHAR", "fee": "DOUBLE", "counterparty": "VARCHAR", "exchange": "SMALLINT",
}

# Every traded market: production category and stats, the
# resolution (win1 for 0/1 payouts, its exact chain time),
# the up/down window when it is one
MARKETS_SQL = """
    SELECT m.condition_id, m.id, coalesce(m.gamma_id, ''), coalesce(m.question, ''), coalesce(m.slug, ''),
           coalesce(e.polymarket_id, ''), coalesce(e.title, ''), coalesce(m.neg_risk, false),
           coalesce(e.neg_risk_market_id, ''), coalesce(m.source, ''), m.created_at, m.created_block,
           coalesce(s.category, ''), s.first_at, s.last_at, s.volume_usd, s.n_fills,
           CASE r.winning_index WHEN 0 THEN 1.0 WHEN 1 THEN 0.0 END, coalesce(r.payout_numerators::text, ''),
           r.resolved_at, coalesce(w.asset, ''), coalesce(w.horizon, ''), w.start, w."end", coalesce(m.question_id, '')
    FROM analytics_marketstats s
    JOIN polyscanner_market m ON m.id = s.market_id
    LEFT JOIN polyscanner_event e ON e.id = m.event_id
    LEFT JOIN polyscanner_marketresolution r ON r.market_id = s.market_id
    LEFT JOIN updown_window w ON w.condition_id = m.condition_id
"""

MARKETS_COLUMNS = {
    "condition_id": "VARCHAR", "market_pk": "BIGINT", "gamma_id": "VARCHAR", "question": "VARCHAR", "slug": "VARCHAR",
    "event_id": "VARCHAR", "event_title": "VARCHAR", "neg_risk": "BOOLEAN", "neg_risk_market_id": "VARCHAR",
    "source": "VARCHAR", "created_at": "TIMESTAMPTZ", "created_block": "BIGINT", "category": "VARCHAR",
    "first_at": "TIMESTAMPTZ", "last_at": "TIMESTAMPTZ", "maker_volume_usd": "DOUBLE", "maker_fills": "INTEGER",
    "win1": "DOUBLE", "payout": "VARCHAR", "resolved_at": "TIMESTAMPTZ", "updown_asset": "VARCHAR",
    "updown_horizon": "VARCHAR", "updown_start": "TIMESTAMPTZ", "updown_end": "TIMESTAMPTZ", "question_id": "VARCHAR",
}








############################################################
# write
############################################################
#
# stdin CSV with `columns` → `path` (zstd parquet), via a
# capped DuckDB — written under a .tmp name and renamed when
# complete, so the trades_v2 glob never reads a half file.
#
# Used by:
#   - __main__ (below)
############################################################

def write(columns, path):
    con = duckdb.connect()
    con.execute("SET threads=2")
    con.execute("SET memory_limit='6GB'")
    con.execute(f"SET temp_directory='{OUT}/tmp'")
    con.execute("SET preserve_insertion_order=false")
    spec = ", ".join(f"'{name}': '{kind}'" for name, kind in columns.items())
    con.execute(f"""
        COPY (SELECT * FROM read_csv('/dev/stdin', header = false, columns = {{{spec}}}, nullstr = '', allow_quoted_nulls = false))
        TO '{path}.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.rename(f"{path}.tmp", path)
    rows = con.execute(f"SELECT count(*) FROM read_parquet('{path}')").fetchone()[0]
    print(f"{path}: {rows:,} rows")








if __name__ == "__main__":
    os.makedirs(f"{OUT}/tmp", exist_ok=True)
    if sys.argv[1] == "sql":
        print(" ".join((TRADES_SQL.format(month=sys.argv[3]) if sys.argv[2] == "trades" else MARKETS_SQL).split()))
    elif sys.argv[1] == "trades":
        write(TRADES_COLUMNS, f"{OUT}/trades_{sys.argv[2]}.parquet")
    else:
        write(MARKETS_COLUMNS, f"{OUT}/markets_v2.parquet")
