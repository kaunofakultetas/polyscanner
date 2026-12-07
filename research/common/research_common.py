############################################################
#  [*] research_common — shared DuckDB views for all studies
#
#  Every research study imports this module so the whole
#  project shares ONE definition of the clean trade tape,
#  market resolution, categories and PnL arithmetic. Studies
#  run in throwaway containers of the polyscanner-django
#  image, reading the read-only parquet tape:
#
#    docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v $PWD/_DOWNLOAD:/download:ro -v $PWD/research:/research \
#      polyscanner-django python3 /research/<study>/<script>.py
#
#  Views registered by connect():
#
#    markets_v — one row per market (1.02M), with win1,
#                resolved, category, horizon
#    trades_v  — the tape BEFORE CUTOVER_BLOCK (V1 era,
#                reconciled 99.4-100% against chain, values
#                exact), with token1-normalized price and
#                PnL legs
#    wallet_market — cached per (wallet, market) aggregate
#                (see build_wallet_market below), when built
#    markets_v2 — every market the production pipeline has
#                seen (2.58M, V1 and V2 era): production
#                category, win1, the exact chain resolution
#                time, the up/down window; end_date from the
#                catalog where it has one — when exported
#    trades_v2 — the V2-era chain tape (2026-04-28 → the
#                export), same columns as trades_v plus the
#                fee each fill paid (fee, and fee_cash: its
#                cash leg — pnl net = cash + fee_cash + win1 ·
#                tok1), counterparty and exchange — when
#                exported (common/export_v2.py)
#
#  Tape semantics (verified against chain, 2026-09-27):
#    - ONE row per OrderFilled event; `address` is the order
#      signer; role='taker' iff the event's taker is the
#      exchange (the taker order's own aggregate fill), else
#      'maker'. A match = k maker rows + 1 taker row, so for
#      MARKET-level volume/price series use role='maker'
#      rows only; for WALLET-level accounting use all rows.
#    - usd/tok are rounded to 2 decimals, price is exact.
#    - nonusdc_side says which outcome token traded (token1 =
#      answer1, usually "Yes"/"Up").
#    - After CUTOVER_BLOCK (V1→V2 exchange switch) the tape
#      has no SELL fill at all (its builder never decoded V2
#      sells), so it is cut off here; the V2 era comes from
#      chain.
#
#  PnL (token1-equivalent accounting): one token2 is worth
#  $1 - one token1 at resolution, so every row is re-expressed
#  as a cash leg plus a token1 leg:
#
#    pnl(resolved)   = sum(cash) + win1 * sum(tok1)
#    pnl(mark @ p)   = sum(cash) + p    * sum(tok1)
#
#  Split/merge are value-neutral (a full set is always $1),
#  so this is exact even for wallets that short by split &
#  sell; only wallet-to-wallet transfers and neg-risk
#  conversions (not on the tape) can bias it.
############################################################


import os

import duckdb

DOWNLOAD = os.environ.get("DOWNLOAD_DIR", "/download")
RESEARCH = os.environ.get("RESEARCH_DIR", "/research")

# V1→V2 exchange switch: last V1 fills end ~86,128,6xx, V2
# starts at 86,128,697 (2026-04-28 11:57 UTC)
CUTOVER_BLOCK = 86_128_600
CUTOVER_EPOCH = 1777377000  # 2026-04-28 11:50 UTC, just before the switch

WALLET_MARKET_PATH = f"{RESEARCH}/common/cache/wallet_market.parquet"

# The V2-era export (common/export_v2.py)
V2_DIR = f"{RESEARCH}/common/cache/v2"

# Category rules, first match wins. Slugs carry structured
# league/asset prefixes, so they are matched before the
# free-text question.
CATEGORY_SQL = r"""
    CASE
        WHEN slug LIKE '%-updown-%' OR question ILIKE '%up or down%'                  THEN 'crypto_updown'
        WHEN regexp_matches(slug, '^(nba|nfl|mlb|nhl|wnba|epl|ucl|uel|lal|sea|bun|fl1|itsb|mls|cbb|cfb|ncaab|ncaaf|atp|wta|ufc|pga|f1|nascar|lol|cs2|csgo|dota2|val|crint|ipl|bkbbl|kbo|npb|afl|nrl|rugby|box|mma|tennis|golf|cricket|esports)-')
          OR regexp_matches(lower(question), '( vs\.? |o/u [0-9]|spread:|anytime goalscorer|total kills|win on 20[0-9]{2}-[0-9]{2}-[0-9]{2}|super bowl|world cup|championship|playoffs|grand slam|toss )')
                                                                                            THEN 'sports'
        WHEN regexp_matches(lower(question), '(bitcoin|btc|ethereum|eth |solana|xrp|dogecoin|doge|bnb|hyperliquid|cardano|crypto|memecoin|token|airdrop|fdv)')
                                                                                            THEN 'crypto_other'
        WHEN regexp_matches(lower(question), '(fed |fomc|interest rate|rate cut|rate hike|cpi|inflation|gdp|unemployment|jobs report|nonfarm|recession|s&p|nasdaq|dow jones|stock|earnings|ipo|treasury|oil price|gold price)')
                                                                                            THEN 'economics'
        WHEN regexp_matches(lower(question), '(election|elected|president|senate|house seat|congress|governor|prime minister|parliament|trump|biden|harris|vance|putin|zelensky|netanyahu|xi jinping|vote|primary|nominee|mayor|tariff|supreme court|cabinet|impeach|democrat|republican|poll|minister|ceasefire|war |invade|nato|sanction)')
                                                                                            THEN 'politics'
        WHEN regexp_matches(lower(question), '(temperature|°c|°f|rain|snow|hurricane|weather|precipitation)')
                                                                                            THEN 'weather'
        WHEN regexp_matches(lower(question), '(billboard|oscar|grammy|emmy|golden globe|movie|film|album|song|box office|spotify|netflix|tweet|elon musk|mrbeast|taylor swift|youtube|tiktok|celebrity)')
                                                                                            THEN 'culture'
        ELSE 'other'
    END
"""








############################################################
# connect
############################################################
#
# Opens a DuckDB connection capped at `threads` cores and
# `memory` RAM (several studies run side by side on an
# 8-core / 61GB host that also runs the production stack —
# stay inside your budget), spilling to `temp`, and
# registers the shared views. `wallet_market` is registered
# only if the cache file exists.
#
# Used by:
#   - every study script under research/
############################################################

def connect(threads=2, memory="8GB", temp="/tmp/duckdb"):
    os.makedirs(temp, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET threads={threads}")
    con.execute(f"SET memory_limit='{memory}'")
    con.execute(f"SET temp_directory='{temp}'")
    con.execute("SET preserve_insertion_order=false")
    con.execute("SET enable_progress_bar=false")


    # STEP 1: markets_v — resolution, category, horizon
    # =================================================
    con.execute(f"""
        CREATE OR REPLACE VIEW markets_v AS
        SELECT
            condition_id, id AS market_id, event_id, question, slug, event_slug, event_title,
            neg_risk = 1 AS neg_risk, closed = 1 AS closed, active = 1 AS active, archived = 1 AS archived,
            created_at, end_date, updated_at, token1, token2, answer1, answer2, volume AS gamma_volume,
            CASE outcome_prices WHEN '[''1'', ''0'']' THEN 1.0 WHEN '[''0'', ''1'']' THEN 0.0 END AS win1,
            outcome_prices IN ('[''1'', ''0'']', '[''0'', ''1'']') AS resolved,
            {CATEGORY_SQL} AS category,
            regexp_extract(slug, '-updown-([0-9]+[mh])-', 1) AS updown_horizon
        FROM read_parquet('{DOWNLOAD}/markets.parquet')
    """)


    # STEP 2: trades_v — the clean V1-era tape with
    # token1-normalized price, direction and PnL legs
    # ===============================================
    con.execute(f"""
        CREATE OR REPLACE VIEW trades_v AS
        SELECT
            to_timestamp(timestamp) AS ts, timestamp::BIGINT AS epoch, block_number AS block,
            transaction_hash AS tx, log_index, address, role, direction,
            usd_amount AS usd, token_amount AS tok, price,
            condition_id, market_id, event_id, nonusdc_side AS side,
            CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END AS p1,
            CASE WHEN (direction = 'BUY') = (nonusdc_side = 'token1') THEN 1 ELSE -1 END AS long1,
            CASE WHEN nonusdc_side = 'token1'
                 THEN CASE WHEN direction = 'BUY' THEN -usd_amount ELSE usd_amount END
                 ELSE CASE WHEN direction = 'BUY' THEN token_amount - usd_amount ELSE usd_amount - token_amount END
            END AS cash,
            CASE WHEN nonusdc_side = 'token1'
                 THEN CASE WHEN direction = 'BUY' THEN token_amount ELSE -token_amount END
                 ELSE CASE WHEN direction = 'BUY' THEN -token_amount ELSE token_amount END
            END AS tok1
        FROM read_parquet('{DOWNLOAD}/users.parquet')
        WHERE block_number < {CUTOVER_BLOCK}
    """)


    # STEP 3: the shared per-(wallet, market) cache, if built
    # =======================================================
    if os.path.exists(WALLET_MARKET_PATH):
        con.execute(f"CREATE OR REPLACE VIEW wallet_market AS SELECT * FROM read_parquet('{WALLET_MARKET_PATH}')")


    # STEP 4: the V2 era from chain, if exported
    # ==========================================
    if os.path.exists(f"{V2_DIR}/markets_v2.parquet"):
        con.execute(f"""
            CREATE OR REPLACE VIEW markets_v2 AS
            SELECT m.*, c.end_date
            FROM read_parquet('{V2_DIR}/markets_v2.parquet') m
            LEFT JOIN (SELECT condition_id, max(end_date) AS end_date FROM read_parquet('{DOWNLOAD}/markets.parquet')
                       GROUP BY 1) c USING (condition_id)
        """)
    if os.path.isdir(V2_DIR) and any(name.startswith("trades_") and name.endswith(".parquet")
                                     for name in os.listdir(V2_DIR)):
        con.execute(f"""
            CREATE OR REPLACE VIEW trades_v2 AS
            SELECT
                to_timestamp(epoch) AS ts, epoch, block, log_index, address, role, direction, usd, tok, price,
                condition_id, side, fee, counterparty, exchange,
                CASE WHEN side = 'token1' THEN price ELSE 1 - price END AS p1,
                CASE WHEN (direction = 'BUY') = (side = 'token1') THEN 1 ELSE -1 END AS long1,
                CASE WHEN side = 'token1'
                     THEN CASE WHEN direction = 'BUY' THEN -usd ELSE usd END
                     ELSE CASE WHEN direction = 'BUY' THEN tok - usd ELSE usd - tok END
                END AS cash,
                CASE WHEN side = 'token1'
                     THEN CASE WHEN direction = 'BUY' THEN tok ELSE -tok END
                     ELSE CASE WHEN direction = 'BUY' THEN -tok ELSE tok END
                END AS tok1,
                -- V2 charges USDC both ways; V1's BUY fee came out of the tokens
                CASE WHEN fee = 0 THEN 0
                     WHEN exchange IN (1, 2) AND direction = 'BUY' AND side <> 'token2' THEN 0
                     ELSE -fee END AS fee_cash
            FROM read_parquet('{V2_DIR}/trades_*.parquet')
        """)

    return con








############################################################
# build_wallet_market
############################################################
#
# One-off: aggregates the clean tape into one row per
# (wallet, market) — the building block of every wallet
# study (PnL, skill, taxonomy). ~1.2B rows in, a few
# hundred million out; run once with a big budget, then
# everyone reads the parquet. Columns:
#
#   n_trades, n_maker, usd_vol, usd_maker — activity
#   usd_buy, usd_sell                     — gross cash flow
#   cash, tok1                            — PnL legs (header)
#   usd_long1, usd_short1                 — directional mix
#   first_epoch, last_epoch               — holding window
#   vwap_long1, vwap_short1               — avg entry prices
#
# Used by:
#   - `python3 research_common.py build` (the __main__ below)
############################################################

def build_wallet_market(con):
    os.makedirs(os.path.dirname(WALLET_MARKET_PATH), exist_ok=True)
    con.execute(f"""
        COPY (
            SELECT
                address, condition_id,
                count(*) AS n_trades,
                count(*) FILTER (WHERE role = 'maker') AS n_maker,
                sum(usd) AS usd_vol,
                sum(usd) FILTER (WHERE role = 'maker') AS usd_maker,
                sum(usd) FILTER (WHERE direction = 'BUY') AS usd_buy,
                sum(usd) FILTER (WHERE direction = 'SELL') AS usd_sell,
                sum(cash) AS cash,
                sum(tok1) AS tok1,
                sum(usd) FILTER (WHERE long1 = 1) AS usd_long1,
                sum(usd) FILTER (WHERE long1 = -1) AS usd_short1,
                min(epoch) AS first_epoch,
                max(epoch) AS last_epoch,
                sum(p1 * tok) FILTER (WHERE long1 = 1) / nullif(sum(tok) FILTER (WHERE long1 = 1), 0) AS vwap_long1,
                sum(p1 * tok) FILTER (WHERE long1 = -1) / nullif(sum(tok) FILTER (WHERE long1 = -1), 0) AS vwap_short1
            FROM trades_v
            GROUP BY address, condition_id
        ) TO '{WALLET_MARKET_PATH}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 1000000)
    """)








if __name__ == "__main__":
    import sys
    import time

    if sys.argv[1:] == ["build"]:
        t = time.time()
        c = connect(threads=8, memory="40GB", temp=f"{RESEARCH}/common/cache/tmp")
        build_wallet_market(c)
        n = c.execute(f"SELECT count(*) FROM read_parquet('{WALLET_MARKET_PATH}')").fetchone()[0]
        print(f"wallet_market: {n:,} rows in {time.time() - t:.0f}s")
    else:
        c = connect()
        print(c.execute("SELECT category, count(*), count(*) FILTER (WHERE resolved) FROM markets_v GROUP BY 1 ORDER BY 2 DESC").fetchall())
