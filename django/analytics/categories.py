############################################################
#  [*] Categories — the shared market classification (SQL)
#
#  PostgreSQL port of research/common/research_common.py's
#  CATEGORY_SQL: the SAME rules, first match wins, slug
#  prefixes before free text — keep the two in sync, or
#  production scores stop matching the research that
#  validated them. The expression reads columns `slug` and
#  `question` of polyscanner_market aliased as `m`.
#
#  Chain-only rules lead — research's copy lacks them, since
#  every tape market has its Gamma text. They sort the price
#  markets ("Up or Down" on a feed), which carry no question
#  text on chain, by who resolves them:
#
#    the crypto Up/Down resolver oracle (ingest/discovery.py)
#        → crypto_updown
#    the V3 price reporter (ingest/discovery_v3.py), by the
#    feed its V3Condition row holds: a coin's feed is named
#    <COIN>_USD_TWAP_<seconds>, a commodity's (gold, silver,
#    oil, gas) <NAME>_USD
#        → crypto_updown for a TWAP feed, economics otherwise
#    the price resolver of the CTF's own commodity windows
#    (gold, October–November 2026)
#        → economics
#
#  The V3 rules must come before the text rules: a V3 price
#  market's title is spelled "… Up or Down …" whatever its
#  feed.
#
#  Contains literal % characters: only execute it WITHOUT
#  query parameters (psycopg2 would read them as
#  placeholders).
#
#    crypto_updown  — "X Up or Down" short windows
#    sports         — league-prefixed slugs, match-style text
#    crypto_other   — every other crypto question
#    economics, politics, weather, culture, other
############################################################


CATEGORY_SQL = r"""
    CASE
        WHEN m.oracle = '0x58e1745bedda7312c4cddb72618923da1b90efde'                    THEN 'crypto_updown'
        WHEN m.oracle = '0xc12ec12e0000326890ca5560def5eb5c22b16814'
         AND (SELECT c.feed FROM polyscanner_v3condition c WHERE c.condition_id = m.condition_id)
             LIKE '%\_USD\_TWAP\_%'                                                      THEN 'crypto_updown'
        WHEN m.oracle = '0xc12ec12e0000326890ca5560def5eb5c22b16814'
         AND (SELECT c.feed FROM polyscanner_v3condition c WHERE c.condition_id = m.condition_id)
             IS NOT NULL                                                                  THEN 'economics'
        WHEN m.oracle = '0x8c7c1a80d8347cc6315dbe8f1271a5ad8c5ea73c'                    THEN 'economics'
        WHEN m.slug LIKE '%-updown-%' OR m.question ILIKE '%up or down%'                THEN 'crypto_updown'
        WHEN m.slug ~ '^(nba|nfl|mlb|nhl|wnba|epl|ucl|uel|lal|sea|bun|fl1|itsb|mls|cbb|cfb|ncaab|ncaaf|atp|wta|ufc|pga|f1|nascar|lol|cs2|csgo|dota2|val|crint|ipl|bkbbl|kbo|npb|afl|nrl|rugby|box|mma|tennis|golf|cricket|esports)-'
          OR lower(m.question) ~ '( vs\.? |o/u [0-9]|spread:|anytime goalscorer|total kills|win on 20[0-9]{2}-[0-9]{2}-[0-9]{2}|super bowl|world cup|championship|playoffs|grand slam|toss )'
                                                                                          THEN 'sports'
        WHEN lower(m.question) ~ '(bitcoin|btc|ethereum|eth |solana|xrp|dogecoin|doge|bnb|hyperliquid|cardano|crypto|memecoin|token|airdrop|fdv)'
                                                                                          THEN 'crypto_other'
        WHEN lower(m.question) ~ '(fed |fomc|interest rate|rate cut|rate hike|cpi|inflation|gdp|unemployment|jobs report|nonfarm|recession|s&p|nasdaq|dow jones|stock|earnings|ipo|treasury|oil price|gold price)'
                                                                                          THEN 'economics'
        WHEN lower(m.question) ~ '(election|elected|president|senate|house seat|congress|governor|prime minister|parliament|trump|biden|harris|vance|putin|zelensky|netanyahu|xi jinping|vote|primary|nominee|mayor|tariff|supreme court|cabinet|impeach|democrat|republican|poll|minister|ceasefire|war |invade|nato|sanction)'
                                                                                          THEN 'politics'
        WHEN lower(m.question) ~ '(temperature|°c|°f|rain|snow|hurricane|weather|precipitation)'
                                                                                          THEN 'weather'
        WHEN lower(m.question) ~ '(billboard|oscar|grammy|emmy|golden globe|movie|film|album|song|box office|spotify|netflix|tweet|elon musk|mrbeast|taylor swift|youtube|tiktok|celebrity)'
                                                                                          THEN 'culture'
        ELSE 'other'
    END
"""








############################################################
# categorize_pending
############################################################
#
# Fills analytics_marketstats.category for rows that have
# none yet — category NULL, found by ms_uncategorized_idx:
# new markets, whose question may only arrive with discovery
# a little later (rows whose market has no text yet stay
# NULL and are retried; the price markets of the two
# text-less oracles are classified by their oracle alone).
# Returns rows updated.
#
# The ingestion hook upserts the same rows, in condition_id
# order: the pending rows are locked first in that order,
# skipping any the hook holds right now (the next run takes
# them) — so this never waits on ingestion, and the two can
# no longer deadlock. Only the rows it will categorize are
# locked (FOR UPDATE OF s: never the catalog row): pending
# rows whose market has no text yet (most of them) stay free
# for the hook, which upserts exactly those newest markets
# while the statement runs.
#
# Used by:
#   - the categorize_markets command (cron)
############################################################

def categorize_pending(cur):
    cur.execute(f"""
        WITH pending AS (
            SELECT s.market_id FROM analytics_marketstats s
            JOIN polyscanner_market m ON m.id = s.market_id
            WHERE s.category IS NULL
              AND (m.question IS NOT NULL OR m.slug IS NOT NULL
                   OR m.oracle IN ('0x58e1745bedda7312c4cddb72618923da1b90efde',
                                   '0x8c7c1a80d8347cc6315dbe8f1271a5ad8c5ea73c'))
            ORDER BY m.condition_id
            FOR UPDATE OF s SKIP LOCKED
        )
        UPDATE analytics_marketstats s
        SET category = {CATEGORY_SQL}
        FROM pending p, polyscanner_market m
        WHERE s.market_id = p.market_id
          AND m.id = s.market_id
    """)
    return cur.rowcount
