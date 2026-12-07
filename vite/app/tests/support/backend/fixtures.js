// -----------------------------------------------------------
//  [*] Test support — canonical backend answers
//
//  One realistic body per endpoint the SPA calls, in the
//  exact shape the Django API answers with: every object
//  carries the fields its swagger.yaml schema documents, no
//  more and no fewer — the API's own suite holds the backend
//  to the same spec, so the two sides meet in it.
//
//  The values describe one small, consistent world timed
//  around FIXTURE_NOW: three markets — an open sports market,
//  a resolved economics market and a live crypto up/down
//  window — and three wallets (a skilled trader, a market
//  maker, a casual account) whose positions, fills and
//  leaderboard rows agree with the markets' holders, plus the
//  ingestion pipeline as the system page sees it. Addresses,
//  ids and amounts are invented; no real wallet appears
//  anywhere.
//
//  The research studies and their result tables live in
//  edges.js, beside this file.
//
//  Every body comes from a builder, so each call hands back a
//  fresh copy: a test that needs a variation edits its own
//  copy and hands it to given.json, never a body other tests
//  share.
//
//  Used by:
//    - handlers.js — the default handlers
//    - page, component and core tests — the values they
//      assert on
// -----------------------------------------------------------

// The moment the fixtures are timed around. Pages that show
// ages or countdowns compare against the clock, so a test
// asserting one freezes Date here (setup.js freezeClock)
export const FIXTURE_NOW = Date.parse('2026-10-26T12:00:00Z');

// The signed-in administrator
export const ADMIN_EMAIL = 'admin@polyscanner.test';

// The three markets, and a well-formed id the API does not
// know (its answer is the 404 "unknown market")
export const MARKET_OPEN = `0x${'a1'.repeat(32)}`;
export const MARKET_RESOLVED = `0x${'b2'.repeat(32)}`;
export const MARKET_UPDOWN = `0x${'c3'.repeat(32)}`;
export const MARKET_UNKNOWN = `0x${'d4'.repeat(32)}`;

// The three wallets, and a well-formed address the API does
// not know (the 404 "unknown wallet")
export const WALLET_SHARP = `0x${'5a'.repeat(20)}`;
export const WALLET_MAKER = `0x${'6b'.repeat(20)}`;
export const WALLET_CASUAL = `0x${'7c'.repeat(20)}`;
export const WALLET_UNKNOWN = `0x${'8d'.repeat(20)}`;

// The questions the markets ask — the up/down window was
// discovered on chain and carries no text at all
export const QUESTION_OPEN = 'Will Žalgiris Kaunas reach the 2027 EuroLeague Final Four?';
export const QUESTION_RESOLVED = 'Will the ECB cut its deposit rate at the December 2026 meeting?';

// The outcome tokens, uint256 position ids as decimal strings
const TOKENS = {
  [MARKET_OPEN]: ['20006732765674855733524007935991362439352594042415161039767275461950712817548', '71321045679252212594626385532706912750332728571942532289631379312455583992563'],
  [MARKET_RESOLVED]: ['48331043336612883890938759509493159234755048973500640148014422747788308965732', '10237587436934217318233541022574213425316416893262539637812402187398274812736'],
  [MARKET_UPDOWN]: ['83955612885151370769947492812886282601680164705864046042194488203730621200472', '33156410999665902694582475179081311811237634802473224317151981425051342106245'],
};

// The keyset cursor of the second page of every fills list
export const SECOND_PAGE = 'cursor-page-2';

// The control panel's jobs, in the registry's order, with the
// schedule and the parameters a manual run may pass
const JOB_REGISTRY = [
  ['attribute_pending', 'Patch live fills whose market discovery had not seen yet', '*/5 * * * *', []],
  ['categorize_markets', 'Categorize newly traded markets', '*/10 * * * *', []],
  ['compress_backfilled', 'Compress the trades chunks the V2 backfill has finished writing', '20 * * * *', []],
  ['verify_ingestion', 'Reconcile random chain windows against the trades table', '15 4 * * *', []],
  ['rebuild_wallet_stats', 'Rebuild per-wallet results, archetypes and scores', '30 5 * * *', []],
  ['refresh_signals', "Rebuild the smart-money scanner: skilled wallets' positions and 24h flow per live market", '40 * * * *', []],
  ['identify_updown', 'Identify asset and window of new crypto up/down markets (backlog in bounded bites)', '*/5 * * * *', []],
  ['refresh_candles', 'Materialize hourly candles over a chosen date range', null, ['since', 'until']],
  ['load_research', 'Load the research findings and result tables shown on the edge pages', null, ['study']],
];

// Every wallet's ledger rows, per market — the holders lists
// and the wallets' positions are both read from here
const LEDGER = {
  [MARKET_OPEN]: {
    long: [
      position(WALLET_SHARP, MARKET_OPEN, { position1: 25000, cash: -8750, vwap_long1: 0.35, n_trades: 42, n_maker: 5, usd_vol: 9100, usd_buy: 8900, usd_sell: 200, first_at: at(-30 * 86400), last_at: at(-3 * 3600) }),
      position(WALLET_CASUAL, MARKET_OPEN, { position1: 1200, cash: -540, vwap_long1: 0.45, n_trades: 3, n_maker: 0, usd_vol: 540, usd_buy: 540, usd_sell: 0, first_at: at(-6 * 86400), last_at: at(-6 * 86400) }),
    ],
    short: [
      position(WALLET_MAKER, MARKET_OPEN, { position1: -8000, cash: 3400, vwap_short1: 0.425, n_trades: 610, n_maker: 598, usd_vol: 61200, usd_buy: 28900, usd_sell: 32300, first_at: at(-40 * 86400), last_at: at(-95) }),
    ],
  },
  [MARKET_RESOLVED]: {
    long: [
      position(WALLET_SHARP, MARKET_RESOLVED, { position1: 10000, cash: -6200, vwap_long1: 0.62, n_trades: 18, n_maker: 2, usd_vol: 6400, usd_buy: 6300, usd_sell: 100, first_at: at(-60 * 86400), last_at: at(-5 * 86400) }),
    ],
    short: [
      position(WALLET_CASUAL, MARKET_RESOLVED, { position1: -2000, cash: 1300, vwap_short1: 0.65, n_trades: 2, n_maker: 0, usd_vol: 1300, usd_buy: 0, usd_sell: 1300, first_at: at(-20 * 86400), last_at: at(-20 * 86400) }),
    ],
  },
  [MARKET_UPDOWN]: {
    long: [
      position(WALLET_MAKER, MARKET_UPDOWN, { position1: 900, cash: -540, vwap_long1: 0.6, n_trades: 37, n_maker: 37, usd_vol: 1820, usd_buy: 1180, usd_sell: 640, first_at: at(-140), last_at: at(-4) }),
    ],
    short: [
      position(WALLET_CASUAL, MARKET_UPDOWN, { position1: -300, cash: 117, vwap_short1: 0.39, n_trades: 1, n_maker: 0, usd_vol: 117, usd_buy: 0, usd_sell: 117, first_at: at(-60), last_at: at(-60) }),
    ],
  },
};







// -----------------------------------------------------------
// at
// -----------------------------------------------------------
//
// A timestamp `seconds` after FIXTURE_NOW (before it when
// negative) written the way the API writes every time: ISO
// 8601 in UTC, whole seconds, a Z suffix.
//
// Used by:
//   - every builder below
//   - tests that assert a time the page derives from one
// -----------------------------------------------------------

export function at(seconds) {
  return new Date(FIXTURE_NOW + seconds * 1000).toISOString().replace(/\.\d{3}Z$/, 'Z');
}







// -----------------------------------------------------------
// me
// -----------------------------------------------------------
//
// The account behind the session — GET /auth/me and the
// answer of a successful POST /auth/login. Every account is
// an administrator.
//
// Used by:
//   - handlers.js — /auth/me, /auth/login
//   - the navbar, login and routing tests
// -----------------------------------------------------------

export function me() {
  return { email: ADMIN_EMAIL, admin: true };
}







// -----------------------------------------------------------
// loggedOut
// -----------------------------------------------------------
//
// The answer of POST /auth/logout, with or without a session.
//
// Used by:
//   - handlers.js — /auth/logout
// -----------------------------------------------------------

export function loggedOut() {
  return { ok: true };
}







// -----------------------------------------------------------
// health
// -----------------------------------------------------------
//
// GET /health while everything works: both chain streams'
// live tails a few seconds old with their backfills complete,
// a chain fill from seconds ago, the aggregates ready, the
// compression policy scheduled and the last reconciliation
// clean.
//
// Used by:
//   - handlers.js — /health
//   - the navbar's health dot, the overview's pipeline tiles
// -----------------------------------------------------------

export function health() {
  return {
    status: 'ok',
    problems: [],
    time: at(0),
    database: { reachable: true, latency_ms: 2.4 },
    streams: {
      fills: {
        enabled: true,
        live: { start_block: 86128600, next_block: 96412881, rows_written: 52794583, updated_at: at(-4), seconds_since_update: 4, last_error: null, error_count: 0 },
        backfill: { blocks_done: 8424242, blocks_total: 8424242, percent: 100.0, rows_written: 798780598, segments: { pending: 0, running: 0, done: 169, error: 0 } },
      },
      discovery: {
        enabled: true,
        live: { start_block: 85350000, next_block: 96412881, rows_written: 2821974, updated_at: at(-5), seconds_since_update: 5, last_error: null, error_count: 0 },
        backfill: { blocks_done: 9202842, blocks_total: 9202842, percent: 100.0, rows_written: 14922516, segments: { pending: 0, running: 0, done: 185, error: 0 } },
      },
    },
    last_chain_trade: { time: at(-6), seconds_ago: 6 },
    aggregates_ready: true,
    compression_policy: { job_id: 1000, scheduled: true },
    reconciliation: { checked_at: at(-28800), ok: true, windows: 20, events_chain: 41230, missing: 0, extra: 0, ledger_holes: [] },
  };
}







// -----------------------------------------------------------
// healthDegraded
// -----------------------------------------------------------
//
// GET /health with the fills tail stuck and erroring: status
// degraded, the backend's reasons in problems, the newest
// chain fill as old as the stall.
//
// Used by:
//   - the navbar, overview and system tests
// -----------------------------------------------------------

export function healthDegraded() {
  const body = health();
  body.status = 'degraded';
  body.problems = ['fills live tail idle for 412 s', 'fills live tail error: eth_getLogs timed out'];
  Object.assign(body.streams.fills.live, { updated_at: at(-412), seconds_since_update: 412, last_error: 'eth_getLogs timed out', error_count: 7 });
  body.last_chain_trade = { time: at(-415), seconds_ago: 415 };
  return body;
}







// -----------------------------------------------------------
// healthDown
// -----------------------------------------------------------
//
// The 503 document of an unreachable database — the one
// failure whose body a page reads (useFetchData keeps it on
// the error's response).
//
// Used by:
//   - the navbar, overview and system tests
// -----------------------------------------------------------

export function healthDown() {
  return { status: 'down', problems: ['database unreachable'], time: at(0), database: { reachable: false, latency_ms: null } };
}







// -----------------------------------------------------------
// marketSummaries
// -----------------------------------------------------------
//
// The three markets as one page of GET /markets lists them:
// the open sports market by volume first, then the resolved
// economics market, then the up/down window, which has no
// question or slug (discovered on chain).
//
// Used by:
//   - marketList (below)
//   - the markets page tests
// -----------------------------------------------------------

export function marketSummaries() {
  return [
    {
      condition_id: MARKET_OPEN, question: QUESTION_OPEN, slug: 'zalgiris-euroleague-final-four-2027', category: 'sports', neg_risk: false,
      outcomes: ['Yes', 'No'], status: 'open', winning_index: null, resolved_at: null,
      volume_usd: 1284530.42, n_fills: 18342, first_trade_at: at(-40 * 86400), last_trade_at: at(-95), last_price1: 0.41,
    },
    {
      condition_id: MARKET_RESOLVED, question: QUESTION_RESOLVED, slug: 'ecb-rate-cut-december-2026', category: 'economics', neg_risk: true,
      outcomes: ['Yes', 'No'], status: 'resolved', winning_index: 0, resolved_at: at(-2 * 86400),
      volume_usd: 532118.07, n_fills: 6120, first_trade_at: at(-90 * 86400), last_trade_at: at(-2 * 86400 - 600), last_price1: 0.998,
    },
    {
      condition_id: MARKET_UPDOWN, question: null, slug: null, category: 'crypto_updown', neg_risk: null,
      outcomes: ['Up', 'Down'], status: 'open', winning_index: null, resolved_at: null,
      volume_usd: 18450.5, n_fills: 412, first_trade_at: at(-140), last_trade_at: at(-4), last_price1: 0.63,
    },
  ];
}







// -----------------------------------------------------------
// marketList
// -----------------------------------------------------------
//
// GET /markets with its defaults echoed back (no search, every
// category and status, by volume, the first page of 50) and
// the three markets, the last page.
//
// Used by:
//   - handlers.js — /markets
//   - the markets page tests
// -----------------------------------------------------------

export function marketList() {
  return { ready: true, q: null, category: null, status: 'all', sort: 'volume', limit: 50, offset: 0, has_more: false, markets: marketSummaries() };
}







// -----------------------------------------------------------
// position
// -----------------------------------------------------------
//
// One wallet × market ledger row with its PnL, as the API
// derives it: realized at the payout once the market has
// resolved, marked at the last maker-fill price while it is
// open. `fields` carries the wallet's own numbers — position,
// cash, average prices, counts and volumes.
//
// Used by:
//   - marketDetail, walletPositions (below)
// -----------------------------------------------------------

function position(address, conditionId, fields) {
  const summary = marketSummaries().find((m) => m.condition_id === conditionId);
  const resolved = summary.status === 'resolved';
  const payout1 = resolved ? (summary.winning_index === 0 ? 1 : 0) : null;
  const mark = resolved ? null : summary.last_price1;
  const value = resolved ? payout1 : mark;
  return {
    address,
    condition_id: conditionId,
    position1: fields.position1,
    cash: fields.cash,
    vwap_long1: fields.vwap_long1 ?? null,
    vwap_short1: fields.vwap_short1 ?? null,
    n_trades: fields.n_trades,
    n_maker: fields.n_maker,
    usd_vol: fields.usd_vol,
    usd_buy: fields.usd_buy,
    usd_sell: fields.usd_sell,
    resolved,
    winning_index: summary.winning_index,
    payout1,
    mark_price1: mark,
    pnl: Math.round((fields.cash + value * fields.position1) * 100) / 100,
    pnl_kind: resolved ? 'realized' : 'marked',
    first_at: fields.first_at,
    last_at: fields.last_at,
  };
}







// -----------------------------------------------------------
// marketDetail
// -----------------------------------------------------------
//
// GET /markets/{condition_id} for one of the three markets:
// its catalog fields, event, tokens, resolution, stats and
// top holders on both sides. The up/down window has neither
// event nor text (a chain-discovered market); only the
// resolved market carries a resolution.
//
// Used by:
//   - handlers.js — /markets/:conditionId
//   - the market page tests
// -----------------------------------------------------------

export function marketDetail(conditionId = MARKET_OPEN) {
  const summary = marketSummaries().find((m) => m.condition_id === conditionId);
  const chain = conditionId === MARKET_UPDOWN;
  const [token1, token2] = TOKENS[conditionId];
  return {
    ready: true,
    condition_id: conditionId,
    question: summary.question ?? '',
    description: chain ? '' : `This market resolves to "Yes" if ${summary.question.replace(/^Will /, '').replace(/\?$/, '')}. Otherwise it resolves to "No".`,
    slug: summary.slug,
    source: chain ? 'chain' : 'gamma',
    neg_risk: summary.neg_risk ?? false,
    neg_risk_market_id: summary.neg_risk ? `0x${'e5'.repeat(32)}` : null,
    question_id: `0x${'f6'.repeat(32)}`,
    closed: summary.status === 'resolved',
    outcomes: summary.outcomes,
    tokens: [
      { outcome_index: 0, outcome: summary.outcomes[0], token_id: token1 },
      { outcome_index: 1, outcome: summary.outcomes[1], token_id: token2 },
    ],
    event: chain ? null : {
      id: conditionId === MARKET_OPEN ? '128834' : '131207',
      slug: summary.slug,
      title: conditionId === MARKET_OPEN ? 'EuroLeague 2026–27 Final Four' : 'ECB decision in December',
    },
    resolution: summary.status === 'resolved'
      ? { payout_numerators: [1, 0], winning_index: 0, winning_outcome: 'Yes', resolved_at: summary.resolved_at, resolved_block: 96330112, source: 'chain' }
      : null,
    stats: {
      category: summary.category, volume_usd: summary.volume_usd, n_fills: summary.n_fills, n_rows: Math.round(summary.n_fills * 1.6),
      first_trade_at: summary.first_trade_at, last_trade_at: summary.last_trade_at, last_price1: summary.last_price1,
    },
    holders: { ready: true, long: structuredClone(LEDGER[conditionId].long), short: structuredClone(LEDGER[conditionId].short) },
  };
}







// -----------------------------------------------------------
// candleSeries
// -----------------------------------------------------------
//
// GET /markets/{condition_id}/candles: the last day of hourly
// candles (24 buckets, the newest one still open), a gentle
// climb from 0.38 towards the market's last price with a
// little noise, all of it materialized but the last hour.
//
// Used by:
//   - handlers.js — /markets/:conditionId/candles
//   - the market candles tests
// -----------------------------------------------------------

export function candleSeries(conditionId = MARKET_OPEN) {
  const candles = Array.from({ length: 24 }, (_, i) => {
    const open = Math.round((0.38 + i * 0.0012) * 1000) / 1000;
    const close = Math.round((open + (i % 3 === 0 ? -0.004 : 0.003)) * 1000) / 1000;
    return {
      time: at(-24 * 3600 + i * 3600), open, high: Math.max(open, close) + 0.006, low: Math.min(open, close) - 0.005,
      close, vwap: Math.round(((open + close) / 2) * 10000) / 10000, volume_usd: 4200 + i * 310, n_fills: 60 + i * 3,
    };
  });
  return { condition_id: conditionId, interval: '1h', since: at(-24 * 3600), until: at(0), materialized_until: at(-3600), complete: true, candles };
}







// -----------------------------------------------------------
// trade
// -----------------------------------------------------------
//
// One on-chain fill as the fills lists carry it, from the
// signer's point of view: chain rows carry their token id,
// counterparty, fee and exchange; the token1-equivalent price
// follows from the side traded.
//
// Used by:
//   - marketTrades, walletTrades (below)
// -----------------------------------------------------------

function trade(conditionId, n, fields) {
  const price1 = fields.side === 'token1' ? fields.price : Math.round((1 - fields.price) * 1000) / 1000;
  const tokenAmount = Math.round((fields.usd / fields.price) * 100) / 100;
  return {
    time: at(fields.seconds),
    block_number: 96412800 + n,
    tx_hash: `0x${String(n).padStart(4, '0').repeat(16)}`,
    log_index: n % 7,
    address: fields.address,
    role: fields.role,
    direction: fields.direction,
    side: fields.side,
    price: fields.price,
    price1,
    usd_amount: fields.usd,
    token_amount: tokenAmount,
    condition_id: conditionId,
    token_id: TOKENS[conditionId][fields.side === 'token1' ? 0 : 1],
    counterparty: fields.counterparty,
    fee: fields.role === 'taker' ? Math.round(fields.usd * 0.0125 * 100) / 100 : 0,
    exchange: 3,
    source: 'chain',
  };
}







// -----------------------------------------------------------
// marketTrades
// -----------------------------------------------------------
//
// GET /markets/{condition_id}/trades, keyset paged: the first
// page (five fills, newest first) points on to SECOND_PAGE,
// the second page (three older fills) is the last.
//
// Used by:
//   - handlers.js — /markets/:conditionId/trades
//   - the market fills tests
// -----------------------------------------------------------

export function marketTrades(conditionId = MARKET_OPEN, cursor = null) {
  const first = [
    trade(conditionId, 1, { seconds: -95, address: WALLET_MAKER, role: 'maker', direction: 'SELL', side: 'token1', price: 0.41, usd: 820, counterparty: WALLET_SHARP }),
    trade(conditionId, 2, { seconds: -95, address: WALLET_SHARP, role: 'taker', direction: 'BUY', side: 'token1', price: 0.41, usd: 820, counterparty: '0xe111180000d2663c0091e4f400237545b87b996b' }),
    trade(conditionId, 3, { seconds: -1800, address: WALLET_MAKER, role: 'maker', direction: 'BUY', side: 'token2', price: 0.6, usd: 300, counterparty: WALLET_CASUAL }),
    trade(conditionId, 4, { seconds: -1800, address: WALLET_CASUAL, role: 'taker', direction: 'SELL', side: 'token2', price: 0.6, usd: 300, counterparty: '0xe111180000d2663c0091e4f400237545b87b996b' }),
    trade(conditionId, 5, { seconds: -7200, address: WALLET_MAKER, role: 'maker', direction: 'SELL', side: 'token1', price: 0.39, usd: 1560, counterparty: WALLET_SHARP }),
  ];
  const second = [
    trade(conditionId, 6, { seconds: -10800, address: WALLET_SHARP, role: 'taker', direction: 'BUY', side: 'token1', price: 0.38, usd: 950, counterparty: '0xe111180000d2663c0091e4f400237545b87b996b' }),
    trade(conditionId, 7, { seconds: -14400, address: WALLET_MAKER, role: 'maker', direction: 'BUY', side: 'token1', price: 0.37, usd: 740, counterparty: WALLET_CASUAL }),
    trade(conditionId, 8, { seconds: -18000, address: WALLET_CASUAL, role: 'taker', direction: 'SELL', side: 'token1', price: 0.37, usd: 740, counterparty: '0xe111180000d2663c0091e4f400237545b87b996b' }),
  ];
  const page = cursor === SECOND_PAGE ? second : first;
  return {
    condition_id: conditionId, since: at(-7 * 86400), until: at(0), role: 'all', limit: 50,
    trades: page, next_cursor: cursor === SECOND_PAGE ? null : SECOND_PAGE,
  };
}







// -----------------------------------------------------------
// walletStats
// -----------------------------------------------------------
//
// The nightly per-wallet stats of the three wallets, as the
// wallet profile carries them (details included): a skilled
// pro trader in the top 1 % of the skill score, a market
// maker, and a casual account too small to be scored. The
// leaderboard rows carry the same numbers without details.
//
// Used by:
//   - walletDetail, leaderboard (below)
//   - the wallet profile and leaderboard tests
// -----------------------------------------------------------

export function walletStats(address = WALLET_SHARP) {
  const base = {
    n_markets: 0, n_resolved: 0, n_trades: 0, usd_vol: 0, maker_share: 0, pnl_resolved: 0, usd_buy_resolved: 0,
    roi: null, win_rate: null, top_category: null, updown_share: 0, first_at: null, last_at: null, archetype: null,
    skill_score: null, skill_tier: null, skill_score_ud: null, skill_tier_ud: null, informed_score: null,
    informed_score_ud: null, computed_at: at(-6 * 3600), details: {},
  };
  if (address === WALLET_SHARP) {
    return {
      ...base, n_markets: 214, n_resolved: 171, n_trades: 3120, usd_vol: 2841000, maker_share: 0.18, pnl_resolved: 412300,
      usd_buy_resolved: 1904000, roi: 0.2166, win_rate: 0.61, top_category: 'sports', updown_share: 0.02,
      first_at: at(-400 * 86400), last_at: at(-3 * 3600), archetype: 'pro_trader', skill_score: 4.12, skill_tier: 'top1',
      skill_score_ud: null, skill_tier_ud: null, informed_score: 3.05, informed_score_ud: null,
      details: {
        skill_units: 128, skill_pct: 0.996, signals_skill: 0.14, informed_markets: 64, informed_fills: 811, informed_pct: 0.97,
        informed_tier: 'informed', two_sided_share: 0.07, round_trip_ratio: 0.12, top_category_vol: 'sports', top_cat_share_vol: 0.66,
      },
    };
  }
  if (address === WALLET_MAKER) {
    return {
      ...base, n_markets: 1830, n_resolved: 1702, n_trades: 412000, usd_vol: 38900000, maker_share: 0.94, pnl_resolved: 91800,
      usd_buy_resolved: 19300000, roi: 0.0048, win_rate: 0.52, top_category: 'crypto_updown', updown_share: 0.71,
      first_at: at(-600 * 86400), last_at: at(-4), archetype: 'market_maker', skill_score: 1.2, skill_tier: null,
      skill_score_ud: 2.4, skill_tier_ud: 'top', informed_score: -0.8, informed_score_ud: 0.4,
      details: { skill_units: 840, skill_pct: 0.71, skill_units_ud: 2210, skill_pct_ud: 0.962, two_sided_share: 0.81, round_trip_ratio: 0.88 },
    };
  }
  return {
    ...base, n_markets: 4, n_resolved: 2, n_trades: 6, usd_vol: 1997, maker_share: 0, pnl_resolved: -748,
    usd_buy_resolved: 540, roi: -1.385, win_rate: 0, top_category: 'sports', updown_share: 0.06,
    first_at: at(-20 * 86400), last_at: at(-60), archetype: 'casual', details: { skill_units: 2 },
  };
}







// -----------------------------------------------------------
// walletPositions
// -----------------------------------------------------------
//
// The wallet's ledger rows across the three markets, with the
// market fields a wallet position carries on top of Position
// (question, slug, category, outcomes), sorted by PnL (best
// first) or by the last fill, then cut to the requested page.
//
// Used by:
//   - walletDetail (below)
// -----------------------------------------------------------

export function walletPositions(address = WALLET_SHARP, { sort = 'pnl', limit = 50, offset = 0 } = {}) {
  const items = Object.values(LEDGER)
    .flatMap((side) => [...side.long, ...side.short])
    .filter((row) => row.address === address)
    .map((row) => {
      const summary = marketSummaries().find((m) => m.condition_id === row.condition_id);
      return { ...structuredClone(row), question: summary.question, slug: summary.slug, category: summary.category, outcomes: summary.outcomes };
    })
    .sort((a, b) => (sort === 'recent' ? Date.parse(b.last_at) - Date.parse(a.last_at) : b.pnl - a.pnl));
  return { sort, limit, offset, has_more: offset + limit < items.length, items: items.slice(offset, offset + limit) };
}







// -----------------------------------------------------------
// walletDetail
// -----------------------------------------------------------
//
// GET /wallets/{address}: the wallet's nightly stats and one
// page of its positions under the requested sort and page.
//
// Used by:
//   - handlers.js — /wallets/:address
//   - the wallet page tests
// -----------------------------------------------------------

export function walletDetail(address = WALLET_SHARP, query = {}) {
  return { address, ready: true, stats: walletStats(address), positions: walletPositions(address, query) };
}







// -----------------------------------------------------------
// walletWithoutStats
// -----------------------------------------------------------
//
// GET /wallets/{address} for a wallet the nightly rebuild has
// not reached yet: no stats, the note that says so, its
// positions all the same.
//
// Used by:
//   - the wallet profile tests
// -----------------------------------------------------------

export function walletWithoutStats(address = WALLET_CASUAL) {
  return {
    address, ready: true, stats: null,
    stats_note: 'no stats yet — wallet stats are rebuilt nightly',
    positions: walletPositions(address),
  };
}







// -----------------------------------------------------------
// walletTrades
// -----------------------------------------------------------
//
// GET /wallets/{address}/trades, keyset paged like the market
// fills: the wallet's own rows of the open market's fills
// (newest first), the second page under SECOND_PAGE.
//
// Used by:
//   - handlers.js — /wallets/:address/trades
//   - the wallet fills tests
// -----------------------------------------------------------

export function walletTrades(address = WALLET_SHARP, cursor = null) {
  const both = [...marketTrades(MARKET_OPEN).trades, ...marketTrades(MARKET_OPEN, SECOND_PAGE).trades].filter((t) => t.address === address);
  const page = cursor === SECOND_PAGE ? both.slice(2) : both.slice(0, 2);
  return {
    address, condition_id: null, since: at(-30 * 86400), until: at(0), limit: 50,
    trades: page, next_cursor: cursor === SECOND_PAGE || both.length <= 2 ? null : SECOND_PAGE,
  };
}







// -----------------------------------------------------------
// leaderboard
// -----------------------------------------------------------
//
// GET /leaderboard with its defaults echoed back (by PnL, at
// least 10 markets, every category, archetype and tier): the
// skilled trader first, then the market maker. Rows carry
// the wallet stats without details.
//
// Used by:
//   - handlers.js — /leaderboard
//   - the leaderboard tests
// -----------------------------------------------------------

export function leaderboard() {
  const row = (rank, address) => {
    const { details: _details, ...stats } = walletStats(address);
    return { rank, address, ...stats };
  };
  return {
    ready: true, metric: 'pnl', min_markets: 10, category: null, archetype: null, tier: null, limit: 100,
    computed_at: at(-6 * 3600), wallets: [row(1, WALLET_SHARP), row(2, WALLET_MAKER)],
  };
}







// -----------------------------------------------------------
// smartMoney
// -----------------------------------------------------------
//
// GET /markets/{condition_id}/smart-money for the open
// market: the skill tiers' cuts, its price, the skilled and
// bottom-tier wallets' positions and flows, the 24 h flow
// readings and the skilled holders — the trader the fixtures
// call skilled among them.
//
// Used by:
//   - handlers.js — /markets/:conditionId/smart-money
//   - the market smart-money tests
// -----------------------------------------------------------

export function smartMoney(conditionId = MARKET_OPEN) {
  return {
    condition_id: conditionId,
    domain: conditionId === MARKET_UPDOWN ? 'ud' : 'main',
    tier_cuts: { top1: 3.1, top: 2.2, bot: -1.9 },
    price: { last1: 0.41, last_at: at(-95), stale_bucket: '5m-1h' },
    note: 'Research (signals): skilled flow adds little beyond the price, mostly in stale markets; no trading rule survived costs.',
    stats_computed_at: at(-6 * 3600),
    ready: true,
    holders: 1284,
    skilled: { n_long: 7, n_short: 2, net_position_tokens: 41200, net_flow_open: 15800, net_flow_24h: 2300, net_flow_1h: 820, taker_net_24h: 1900, imbalance_24h: 0.21, share_of_volume: 0.06 },
    bottom: { n_long: 3, n_short: 11, net_position_tokens: -9200, net_flow_open: -4100, net_flow_24h: -600 },
    whales_24h: 5200,
    new_wallets_24h: -310,
    taker_imbalance_24h: 0.12,
    usd_all_24h: 10900,
    top_holders: [
      { address: WALLET_SHARP, skill: 4.12, tier: 'top1', n_resolved: 171, position_tokens: 25000, net_flow_open: 8750, last_trade: at(-95) },
    ],
  };
}







// -----------------------------------------------------------
// signals
// -----------------------------------------------------------
//
// GET /signals with its defaults echoed back (by net open
// flow, at least 3 skilled holders, any staleness): the open
// market leaning towards Yes, then the up/down window, which
// carries no question.
//
// Used by:
//   - handlers.js — /signals
//   - the scanner and overview tests
// -----------------------------------------------------------

export function signals() {
  return {
    ready: true, computed_at: at(-20 * 60), sort: 'net_open', category: null, min_holders: 3, stale: 'any', limit: 100,
    note: 'Research (signals): skilled flow adds little beyond the price, mostly in stale markets; no trading rule survived costs.',
    markets: [
      {
        condition_id: MARKET_OPEN, question: QUESTION_OPEN, slug: 'zalgiris-euroleague-final-four-2027', category: 'sports', last_price1: 0.41, last_at: at(-95), stale_bucket: '5m-1h',
        skilled: { n_long: 7, n_short: 2, net_position_tokens: 41200, net_flow_open: 15800, net_flow_24h: 2300, taker_net_24h: 1900 },
        bottom_net_24h: -600, usd_all_24h: 10900,
      },
      {
        condition_id: MARKET_UPDOWN, question: null, slug: null, category: 'crypto_updown', last_price1: 0.63, last_at: at(-4), stale_bucket: '<=5m',
        skilled: { n_long: 3, n_short: 0, net_position_tokens: 2700, net_flow_open: 1650, net_flow_24h: 1650, taker_net_24h: 400 },
        bottom_net_24h: 0, usd_all_24h: 18450.5,
      },
    ],
  };
}







// -----------------------------------------------------------
// calibrationLive
// -----------------------------------------------------------
//
// GET /edges/calibration/live: the live recalibration gaps
// over the last hour, each fitted the way the API groups
// markets — by category at the 24 h anchor, falling back to
// the pooled non-up/down fit where the category has none,
// from the research's fits. The open market's gap clears the
// spread, fee and margin (actionable), the resolved one's
// last pre-resolution reading does not.
//
// Used by:
//   - handlers.js — /edges/calibration/live
//   - the calibration page tests
// -----------------------------------------------------------

export function calibrationLive() {
  return {
    window_minutes: 60,
    fits: 12,
    markets: [
      {
        condition_id: MARKET_OPEN, question: QUESTION_OPEN, category: 'sports', group: 'sports', anchor: 'E24h',
        p_pit: 0.41, p_adj: 0.468, edge1: 0.058, half_spread: 0.01, fee: 0.012, actionable: true, last_fill_at: at(-95),
        fit: { a: 0.04, b: 1.06, n: 18342, source: 'research' },
      },
      {
        condition_id: MARKET_RESOLVED, question: QUESTION_RESOLVED, category: 'economics', group: 'all_ex_updown', anchor: 'E24h',
        p_pit: 0.91, p_adj: 0.917, edge1: 0.007, half_spread: 0.005, fee: 0.004, actionable: false, last_fill_at: at(-2 * 86400 - 600),
        fit: { a: -0.02, b: 1.01, n: 6120, source: 'research' },
      },
    ],
  };
}







// -----------------------------------------------------------
// updownFeed
// -----------------------------------------------------------
//
// The Binance feed of one asset as the up/down routes report
// it: spot for every asset but HYPE, whose price comes off
// the USD-M perpetual; fresh unless the test says otherwise.
//
// Used by:
//   - updownLive, updownHealth (below)
// -----------------------------------------------------------

function updownFeed(asset, close, { lag = 1.2, perp = false } = {}) {
  return { asset, venue: perp ? 'perp' : 'spot', last: at(-2), lag_s: lag, stale: lag > 10, close };
}







// -----------------------------------------------------------
// updownLive
// -----------------------------------------------------------
//
// GET /updown/live: the snapshot of the moment — the feeds,
// then the windows: the up/down market of the fixtures (BTC,
// five minutes, open, three minutes left, Up priced at 0.63
// against a fair value of 0.66) and an ETH quarter-hour that
// has not opened yet.
//
// Used by:
//   - handlers.js — /updown/live
//   - the live windows tests
// -----------------------------------------------------------

export function updownLive() {
  return {
    time: at(0),
    fills_through: at(-4),
    feed: {
      BTCUSDT: updownFeed('BTC', 112450.5),
      ETHUSDT: updownFeed('ETH', 4021.37),
      HYPEUSDT: updownFeed('HYPE', 41.82, { perp: true }),
    },
    windows: [
      {
        condition_id: MARKET_UPDOWN, asset: 'BTC', horizon: '5m', symbol: 'BTCUSDT', start: at(-120), end: at(180), phase: 'open', t_rem: 180,
        s_open: 112390.2, s_t: 112450.5, sigma: 0.000052, sigma_estimator: 'rv1h', k: 1.0, eps: 0.01, noise_bp: 0.8,
        fv: 0.672, fv_cal: 0.66, p_last: 0.63, p_last_at: at(-4), p_last_age_s: 4, gap: 0.03, flags: [],
        method: 'registry', confidence: 0.998, ambiguous: false, creator: `0x${'9e'.repeat(20)}`,
        p_blend: 0.645, blend: { fitted_at: at(-7 * 3600), n_train: 182000, ll_blend: 0.512, ll_market: 0.519 },
      },
      {
        condition_id: `0x${'c4'.repeat(32)}`, asset: 'ETH', horizon: '15m', symbol: 'ETHUSDT', start: at(300), end: at(1200), phase: 'upcoming', t_rem: 1200,
        s_open: null, s_t: 4021.37, sigma: 0.000061, sigma_estimator: 'ewma', k: 1.0, eps: 0.01, noise_bp: 1.1,
        fv: 0.5, fv_cal: 0.5, p_last: null, p_last_at: null, p_last_age_s: null, gap: null, flags: ['upcoming', 'no_fills'],
        method: 'registry', confidence: 0.998, ambiguous: false, creator: `0x${'9f'.repeat(20)}`,
        p_blend: null, blend: null,
      },
    ],
  };
}







// -----------------------------------------------------------
// updownWindow
// -----------------------------------------------------------
//
// GET /updown/windows/{condition_id} for the fixtures' BTC
// window: who made it and how it was identified, the pricing
// parameters, and the fair value against the market every 30
// seconds from the open to now — unresolved, the outcome
// fields all empty.
//
// Used by:
//   - handlers.js — /updown/windows/:conditionId
//   - the window page tests
// -----------------------------------------------------------

export function updownWindow(conditionId = MARKET_UPDOWN) {
  const series = Array.from({ length: 5 }, (_, i) => ({
    t: at(-120 + i * 30), t_rem: 300 - i * 30, s: 112390.2 + i * 15, sigma: 0.000052,
    fv: 0.5 + i * 0.04, fv_cal: 0.5 + i * 0.038, p_last: i === 0 ? null : 0.5 + i * 0.033, age_s: i === 0 ? null : 3, gap: i === 0 ? null : Math.round(i * 0.005 * 1000) / 1000,
  }));
  return {
    window: {
      condition_id: conditionId, asset: 'BTC', horizon: '5m', start: at(-120), end: at(180), method: 'registry', confidence: 0.998,
      ambiguous: false, creator: `0x${'9e'.repeat(20)}`, created_block: 96370410, created_at: at(-120 - 86040),
    },
    params: { symbol: 'BTCUSDT', sigma: 'rv1h', k: 1.0, eps: 0.01, noise_bp: 0.8 },
    s_open: 112390.2,
    step: 30,
    fills: 412,
    series,
    outcome: { resolved: false, winning_index: null, up: null, resolved_at: null, proxy_up: null, proxy_move_bp: null, agrees: null },
  };
}







// -----------------------------------------------------------
// updownHealth
// -----------------------------------------------------------
//
// GET /updown/health over the last 24 hours while all is
// well: every market of the window identified, no unknown
// creator, the creation lead on schedule, the Binance proxy
// agreeing with the resolutions, the feed daemon alive with
// both venues' streams connected (per venue the state its
// reader keeps: connected, reconnects, messages, the last
// message and error), and both identification jobs fresh.
//
// Used by:
//   - handlers.js — /updown/health
//   - the system page's up/down card tests
// -----------------------------------------------------------

export function updownHealth() {
  return {
    status: 'ok',
    problems: [],
    time: at(0),
    hours: 24,
    coverage: { markets: 2304, registered: 2304, registered_share: 1.0, by_method: { registry: 2290, slug: 14 }, ambiguous: 0, pending: 0 },
    unknown_creators: [],
    lead: { median_s: 86064, expected_s: 86064, drift_s: 0, windows: 2304 },
    proxy_agreement: {
      '5m': { windows: 576, agree: 571, share: 0.991, big_windows: 310, big_agree: 309, big_share: 0.997, worst_asset: { asset: 'XRP', windows: 41, agree: 40, share: 0.976 } },
      '15m': { windows: 192, agree: 191, share: 0.995, big_windows: 140, big_agree: 140, big_share: 1.0, worst_asset: null },
    },
    resolution: { '5m': { windows: 288, off: 0 }, '15m': { windows: 96, off: 0 } },
    feed: { BTCUSDT: updownFeed('BTC', 112450.5), ETHUSDT: updownFeed('ETH', 4021.37), HYPEUSDT: updownFeed('HYPE', 41.82, { perp: true }) },
    daemon: {
      alive: true, last_beat_at: at(-3), rows_written: 18233021, repairs: 4,
      connections: {
        spot: { connected: true, reconnects: 1, messages: 512330, last_message_at: at(-1), last_error: null },
        perp: { connected: true, reconnects: 0, messages: 86110, last_message_at: at(-1), last_error: null },
      },
    },
    jobs: {
      identify_updown: { status: 'ok', started_at: at(-150), finished_at: at(-120) },
      learn_updown_accounts: { status: 'ok', started_at: at(-35 * 60 - 40), finished_at: at(-35 * 60) },
    },
  };
}







// -----------------------------------------------------------
// updownEfficiency
// -----------------------------------------------------------
//
// GET /updown/efficiency over the last 30 days (two days are
// enough to draw it): BTC's five-minute windows per day — how
// much of a fair-value jump the price absorbed within 2, 4, 6
// and 30 seconds, and what the stale-quote pick-offs cost.
//
// Used by:
//   - handlers.js — /updown/efficiency
//   - the efficiency monitor tests
// -----------------------------------------------------------

export function updownEfficiency() {
  const day = (offsetDays, absorbed) => ({
    day: at(-offsetDays * 86400).slice(0, 10), asset: 'BTC', horizon: '5m', windows: 288, events: 1720,
    absorbed_2: absorbed, absorbed_4: absorbed + 0.12, absorbed_6: absorbed + 0.18, absorbed_30: 0.94,
    pickoff_usd: 58200, pickoff_pnl_per_usd: 0.071, taker_usd: 2210000, mispriced_share_05: 0.031, mispriced_share_20: 0.004,
    computed_at: at(-6 * 3600),
  });
  return { days: 30, rows: [day(2, 0.58), day(1, 0.61)] };
}







// -----------------------------------------------------------
// jobRun
// -----------------------------------------------------------
//
// One job run as the run lists carry it: a finished cron run
// unless `fields` says otherwise — a manual run names who
// queued it and its arguments, a running one has neither a
// finish time nor a duration yet.
//
// Used by:
//   - controlOverview, jobRuns, jobRunDetail (below)
//   - the system page tests — runs in other states
// -----------------------------------------------------------

export function jobRun(fields = {}) {
  return {
    id: 12066, name: 'rebuild_wallet_stats', status: 'ok', trigger: 'cron', args: [], requested_by: null,
    requested_at: at(-6 * 3600), started_at: at(-6 * 3600 + 20), finished_at: at(-6 * 3600 + 9860), duration_s: 9840.0,
    ...fields,
  };
}







// -----------------------------------------------------------
// controlOverview
// -----------------------------------------------------------
//
// GET /control/overview while the pipeline runs normally:
// both streams' tails at the head and unpaused, the backfills
// complete, the job registry with each job's last run, the
// daemons alive, compression scheduled, candles materialized
// up to the last hour, the aggregates ready, ten clean
// reconciliations, the database's size and the ingestion
// settings in effect.
//
// Used by:
//   - handlers.js — /control/overview
//   - the system and overview page tests
// -----------------------------------------------------------

export function controlOverview() {
  const stream = (rows) => ({
    live: { next_block: 96412881, blocks_behind: 2, rows, last_error: null, updated_at: at(-4) },
    backfill: { blocks_done: 8424242, blocks_total: 8424242, percent: 100.0, rows: rows * 15, segments: { pending: 0, running: 0, done: 169, error: 0 }, workers: 0, errors: [] },
    paused: { live: false, backfill: false },
  });
  return {
    time: at(0),
    head_block: 96412883,
    streams: { fills: stream(52794583), discovery: stream(2821974) },
    jobs: JOB_REGISTRY.map(([name, description, schedule, params], i) => ({
      name, description, schedule, params, enabled: true, running: false,
      last_run: schedule ? jobRun({ id: 12000 + i, name, requested_at: at(-3600 - i * 60), started_at: at(-3600 - i * 60 + 5), finished_at: at(-3600 - i * 60 + 35), duration_s: 30.0 }) : null,
    })),
    daemons: { live: { alive: true, last_tick_at: at(-4) }, backfill: { fills: { workers: 0 }, discovery: { workers: 0 } } },
    compression: { job_id: 1000, scheduled: true },
    candles: { materialized_until: at(-3600) },
    analytics: { aggregates_ready: true, bootstrap_progress: ['markets', 'wm0', 'wm1', 'wm2', 'wm3'] },
    reconciliation: Array.from({ length: 10 }, (_, i) => ({
      checked_at: at(-(i + 1) * 86400), ok: true, windows: 20, events_chain: 40000 + i * 113, missing: 0, extra: 0, ledger_holes: [],
    })),
    database: { size_bytes: 423100000000, trades_estimate: 1903000000 },
    config: { rpc_urls: ['https://polygon.drpc.org'], chunk_size: 100, confirmations: 3, discovery_enabled: true },
  };
}







// -----------------------------------------------------------
// jobRuns
// -----------------------------------------------------------
//
// GET /control/jobs/runs: the newest runs, newest first — a
// manual candles refresh still running, then two finished
// cron runs, one of them failed.
//
// Used by:
//   - handlers.js — /control/jobs/runs
//   - the system page's run list tests
// -----------------------------------------------------------

export function jobRuns() {
  return {
    runs: [
      jobRun({ id: 12071, name: 'refresh_candles', status: 'running', trigger: 'manual', args: ['--since', '2026-10-01'], requested_by: ADMIN_EMAIL, requested_at: at(-300), started_at: at(-240), finished_at: null, duration_s: null }),
      jobRun({ id: 12070, name: 'refresh_signals', status: 'ok', requested_at: at(-1200), started_at: at(-1195), finished_at: at(-1100), duration_s: 95.0 }),
      jobRun({ id: 12069, name: 'verify_ingestion', status: 'failed', requested_at: at(-28800), started_at: at(-28795), finished_at: at(-28500), duration_s: 295.0 }),
    ],
  };
}







// -----------------------------------------------------------
// jobRunDetail
// -----------------------------------------------------------
//
// GET /control/jobs/runs/{run_id}: a run of jobRuns with the
// tail of its output — the failed reconciliation's ends with
// its traceback.
//
// Used by:
//   - handlers.js — /control/jobs/runs/:runId
//   - the run dialog and run tracker tests
// -----------------------------------------------------------

export function jobRunDetail(runId = 12069) {
  const run = jobRuns().runs.find((r) => r.id === Number(runId)) ?? jobRun({ id: Number(runId) });
  const output = run.status === 'failed'
    ? 'checking 20 windows…\nTraceback (most recent call last):\n  File "verify_ingestion.py", line 88, in handle\nRpcError: eth_getLogs failed after 8 attempts'
    : 'done';
  return { ...run, output_tail: output };
}







// -----------------------------------------------------------
// auditLog
// -----------------------------------------------------------
//
// GET /control/audit: the newest entries, newest first — a
// manual run queued, a stream pause refused, a sign-in and a
// failed one.
//
// Used by:
//   - handlers.js — /control/audit
//   - the audit panel tests
// -----------------------------------------------------------

export function auditLog() {
  return {
    entries: [
      { at: at(-300), user: ADMIN_EMAIL, action: 'job_run', params: { name: 'refresh_candles', since: '2026-10-01' }, ok: true, detail: null },
      { at: at(-900), user: ADMIN_EMAIL, action: 'stream_pause', params: { stream: 'fills', target: 'sideways', paused: true }, ok: false, detail: 'body must be {"target": "live"|"backfill", "paused": bool}' },
      { at: at(-3600), user: ADMIN_EMAIL, action: 'login', params: {}, ok: true, detail: null },
      { at: at(-3700), user: 'someone@example.test', action: 'login_failed', params: {}, ok: false, detail: 'unknown account' },
    ],
  };
}







// -----------------------------------------------------------
// jobToggled
// -----------------------------------------------------------
//
// The answer of POST /control/jobs/{name}: the job and its new
// switch position.
//
// Used by:
//   - handlers.js — the job toggle
// -----------------------------------------------------------

export function jobToggled(name, enabled) {
  return { name, enabled };
}







// -----------------------------------------------------------
// runQueued
// -----------------------------------------------------------
//
// The answer of every POST that queues a run — a manual job
// run, a reconciliation, a candles refresh: the id of the run
// the dispatcher will start within a minute.
//
// Used by:
//   - handlers.js — /control/jobs/{name}/run, /control/reconcile,
//     /control/candles/refresh
// -----------------------------------------------------------

export function runQueued(id = 12072) {
  return { job_run_id: id };
}







// -----------------------------------------------------------
// streamPaused
// -----------------------------------------------------------
//
// The answer of POST /control/streams/{stream}/pause: the
// stream, the switch it flipped and where it now stands.
//
// Used by:
//   - handlers.js — the stream pause
// -----------------------------------------------------------

export function streamPaused(stream, target, paused) {
  return { stream, target, paused };
}







// -----------------------------------------------------------
// segmentsRetried
// -----------------------------------------------------------
//
// The answer of POST /control/segments/retry: how many failed
// backfill segments of the stream went back to pending.
//
// Used by:
//   - handlers.js — the segment retry
// -----------------------------------------------------------

export function segmentsRetried(stream, reset = 3) {
  return { stream, reset };
}







// -----------------------------------------------------------
// compressionState
// -----------------------------------------------------------
//
// The answer of POST /control/compression: the trades
// compression job, scheduled or paused.
//
// Used by:
//   - handlers.js — the compression switch
// -----------------------------------------------------------

export function compressionState(scheduled) {
  return { job_id: 1000, scheduled };
}
