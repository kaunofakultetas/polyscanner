// -----------------------------------------------------------
//  [*] Constants — labels and tables shared across pages
//
//  The API speaks in machine values (category "sports",
//  archetype "market_maker", job "verify_ingestion", status
//  "failed"); these tables give each one its readable
//  English label (and, for states, the StatusChip tone). Lookups
//  fall back to the raw value, so a value the backend adds
//  later still shows up readable instead of blank.
//
//  Tones used by the state tables: good · warn · bad · info
//  · neutral (see StatusChip).
// -----------------------------------------------------------

import BalanceIcon from '@mui/icons-material/Balance';
import CurrencyBitcoinIcon from '@mui/icons-material/CurrencyBitcoin';
import PsychologyOutlinedIcon from '@mui/icons-material/PsychologyOutlined';
import SensorsIcon from '@mui/icons-material/Sensors';
import GroupsOutlinedIcon from '@mui/icons-material/GroupsOutlined';







// -----------------------------------------------------------
// CATEGORIES
// -----------------------------------------------------------
//
// The market categories of the API (analytics/categories.py
// classification, first matching rule wins), in the order
// the filter dropdowns list them.
//
// Used by:
//   - categoryLabel (below)
//   - Markets, Leaderboard, LiveDeviations — the category
//     filter
//   - edgeLabels — the SCOPES table
// -----------------------------------------------------------

export const CATEGORIES = [
  { value: 'politics', label: 'Politics' },
  { value: 'sports', label: 'Sports' },
  { value: 'crypto_updown', label: 'Crypto Up/Down' },
  { value: 'crypto_other', label: 'Other crypto' },
  { value: 'economics', label: 'Economics' },
  { value: 'culture', label: 'Culture' },
  { value: 'weather', label: 'Weather' },
  { value: 'other', label: 'Other' },
];







// -----------------------------------------------------------
// ARCHETYPES
// -----------------------------------------------------------
//
// The trader archetypes of research/traders, as the nightly
// wallet-stats rebuild assigns them, in the study's order:
// label and `hint` — the production rule in words (the
// chip's tooltip). insider_like is decided ex post (from a
// won bet) and says so: it is not a signal. Unknown labels
// fall back to the raw value.
//
// Used by:
//   - archetypeLabel, archetypeHint (below)
//   - ArchetypeChip — label + tooltip
//   - Leaderboard — the archetype filter suggestions
//   - TraderTaxonomy — the definitions table
// -----------------------------------------------------------

export const ARCHETYPES = [
  { value: 'market_maker', label: 'Market maker', hint: '≥ 1,000 trades, ≥ 75% of volume as maker, both sides in ≥ 50% of markets, close ratio ≥ 0.25' },
  { value: 'hft_updown_bot', label: 'Up/Down bot', hint: '≥ 80% of volume in crypto Up/Down, ≥ 5,000 trades, ≥ 100 trades per active day, trades around the clock' },
  { value: 'arbitrageur', label: 'Arbitrageur', hint: '≥ 30% of volume in neg-risk basket trades (≥ 3 outcomes of one event within 1 h) in ≥ 5 events, or buys both outcomes in ≥ 50% of ≥ 20 markets and ends almost flat' },
  { value: 'insider_like', label: 'Insider-like', hint: 'ex post — not a signal: ≤ 10 markets within ≤ 60 days, one won longshot position (< 20¢, ≥ $10k) that made ≥ half of the profit' },
  { value: 'pro_trader', label: 'Professional trader', hint: '≥ 5,000 trades, ≥ $100k volume, trades around the clock: algorithmic / professional flow, not a pure market maker' },
  { value: 'whale', label: 'Whale', hint: '≥ $1M lifetime volume or a median trade ≥ $2k (≥ 20 trades)' },
  { value: 'updown_retail', label: 'Up/Down retail', hint: '≥ 80% of volume in crypto Up/Down markets (not a bot)' },
  { value: 'category_specialist', label: 'Category specialist', hint: '≥ 20 markets, ≥ 90% of volume in one category (not Up/Down)' },
  { value: 'active_retail', label: 'Active retail', hint: '≥ 20 markets or ≥ $10k volume, no stronger trait' },
  { value: 'casual', label: 'Casual trader', hint: 'Everyone else: < 20 markets and < $10k volume' },
];







// -----------------------------------------------------------
// LEADERBOARD_METRICS
// -----------------------------------------------------------
//
// The leaderboard's ranking metrics: `value` is the API's
// ?metric=, `by` the phrase after "by" in a heading,
// `field` the row field it ranks on, `kind` how the value is
// printed (usd / percent / score). The skill scores are
// research/skill's ROI t-statistics, the informed scores
// research/traders' t-statistics of the +1 h taker markout —
// each outside and inside crypto up/down. The informed
// scores stay null until the markout history is folded in
// (`pending` says what the empty ranking means meanwhile).
//
// Used by:
//   - Leaderboard — the metric switch, the highlighted
//     column, the top-10 chart and the empty-list text
// -----------------------------------------------------------

export const LEADERBOARD_METRICS = [
  { value: 'pnl', label: 'PnL', by: 'PnL', field: 'pnl_resolved', kind: 'usd' },
  { value: 'roi', label: 'ROI', by: 'ROI', field: 'roi', kind: 'percent' },
  { value: 'volume', label: 'Volume', by: 'volume', field: 'usd_vol', kind: 'usd' },
  { value: 'skill_score', label: 'Skill', by: 'skill score', field: 'skill_score', kind: 'score' },
  { value: 'skill_score_ud', label: 'Skill (crypto)', by: 'crypto skill score', field: 'skill_score_ud', kind: 'score' },
  { value: 'informed_score', label: 'Informed', by: 'informed score', field: 'informed_score', kind: 'score', pending: true },
  { value: 'informed_score_ud', label: 'Informed (crypto)', by: 'crypto informed score', field: 'informed_score_ud', kind: 'score', pending: true },
];







// -----------------------------------------------------------
// STREAMS
// -----------------------------------------------------------
//
// The two chain streams of the ingestion ledger, keyed like
// the health and control documents.
//
// Used by:
//   - BackfillProgress (Overview)
//   - StreamsPanel (System)
// -----------------------------------------------------------

export const STREAMS = [
  {
    key: 'fills',
    label: 'Fills',
    description: 'OrderFilled events from the Polymarket exchange contracts',
  },
  {
    key: 'discovery',
    label: 'Market discovery',
    description: 'New markets, questions and resolutions from the chain',
  },
];







// -----------------------------------------------------------
// JOB_TEXTS
// -----------------------------------------------------------
//
// Short descriptions of the cron jobs (ops/jobs.py
// registry), worded for the System page; a job missing here
// shows the backend's own description instead.
//
// Used by:
//   - JobsPanel (System)
// -----------------------------------------------------------

export const JOB_TEXTS = {
  attribute_pending: 'Assigns live fills to markets that discovery had not reached yet',
  categorize_markets: 'Assigns categories to newly traded markets',
  refresh_candles_v2: 'Materializes hourly candles for the V2 era while the backfill fills it',
  verify_ingestion: 'Reconciles random chain windows against the fills table',
  rebuild_wallet_stats: 'Recomputes the wallets\' results, archetypes and scores',
  refresh_fees: 'Measures the taker fee rates from the last week of chain fills',
  refresh_signals: 'Recomputes the smart-money scanner: the skilled wallets\' positions and the 24 h flow in every live market',
  identify_updown: 'Identifies the asset and window of newly created chain Up/Down markets from the creator account and the block time',
  learn_updown_accounts: 'Relabels new creator accounts by how the outcomes of their resolved markets match Binance moves',
  refresh_candles: 'Materializes hourly candles for a chosen period',
  load_research: 'Loads the research findings and result tables the edges pages show',
  compress_backfilled: 'Compresses the fill chunks the V2 backfill has finished writing',
  housekeeping: 'Clears expired sessions, old job runs and old failed sign-ins',
  sync_markets: 'Gamma catalog sync — *.polymarket.com is blocked on this network',
};







// -----------------------------------------------------------
// JOB_STATUSES
// -----------------------------------------------------------
//
// A job run's life cycle (requested → running → ok |
// failed; skipped = a cron run of a disabled or still-
// running job) as label + StatusChip tone. `final` marks
// the states a run never leaves — the run tracker stops
// polling there.
//
// Used by:
//   - JobsPanel, JobRunsPanel, MaintenancePanel, RunProgress
//     (System)
//   - useJobRunTracker — the final-state test
// -----------------------------------------------------------

export const JOB_STATUSES = {
  requested: { label: 'Queued', tone: 'info', final: false },
  running: { label: 'Running', tone: 'info', final: false },
  ok: { label: 'Succeeded', tone: 'good', final: true },
  failed: { label: 'Failed', tone: 'bad', final: true },
  skipped: { label: 'Skipped', tone: 'neutral', final: true },
};







// -----------------------------------------------------------
// AUDIT_ACTIONS
// -----------------------------------------------------------
//
// The audit log's action names (ops AuditLog) in words.
//
// Used by:
//   - AuditPanel (System)
// -----------------------------------------------------------

export const AUDIT_ACTIONS = {
  login: 'Sign-in',
  login_failed: 'Failed sign-in',
  logout: 'Sign-out',
  job_toggle: 'Job switched on / off',
  job_run: 'Job run',
  stream_pause: 'Stream paused / resumed',
  segments_retry: 'Failed segments retried',
  reconcile: 'Reconciliation run',
  compression: 'Compression policy',
  candles_refresh: 'Candle refresh',
};







// -----------------------------------------------------------
// EDGE_SECTIONS
// -----------------------------------------------------------
//
// The "Edges" research areas — one route each under
// /edges/*, each backed by one study of the edges API
// (GET /django/api/edges/<study>; 404 until the research
// publishes it). This table is the single list the sidebar,
// the section home and the overview teaser share.
//
// Entry fields: key, study (the API's study name), path,
// icon (MUI icon component), title, summary (one sentence),
// and planned — what the page shows once its data lands.
//
// Used by:
//   - Sidebar — the EDGES link group
//   - EdgesHome — the section cards
//   - EdgesSummary (Overview) — the teaser links
//   - EdgePage — looks its own entry up by key
// -----------------------------------------------------------

export const EDGE_SECTIONS = [
  {
    key: 'calibration',
    study: 'calibration',
    path: '/edges/calibration',
    icon: BalanceIcon,
    title: 'Calibration and biases',
    summary: 'Whether market prices match how often outcomes really happen — the favorite–longshot and "Yes" biases and how they change over time.',
    planned: ['Calibration curve', 'Bias by price bin', 'Trend by quarter'],
  },
  {
    key: 'crypto-updown',
    study: 'crypto_updown',
    path: '/edges/crypto-updown',
    icon: CurrencyBitcoinIcon,
    title: 'Crypto Up/Down',
    summary: 'Short-horizon (5 min – 1 d) crypto markets: whether the price is a calibrated probability, whether the Binance fair value knows more, how fast news gets priced and who picks off stale quotes.',
    planned: ['Market vs Binance fair value', 'Latency and stale quotes', 'Fee regimes'],
  },
  {
    key: 'smart-money',
    study: 'skill',
    path: '/edges/smart-money',
    icon: PsychologyOutlinedIcon,
    title: 'Smart money',
    summary: 'Whether traders\' skill is real and whether it lasts: who funds whom, skill versus luck and how the best wallets do afterwards.',
    planned: ['Skill persistence', 'Top wallets\' results', 'Informed-flow indicators'],
  },
  {
    key: 'signals',
    study: 'signals',
    path: '/edges/signals',
    icon: SensorsIcon,
    title: 'Signals',
    summary: 'Whether skilled wallets\' flow predicts outcomes better than the price: skill persistence, the information in the flow, its decay, a trading test and the live smart-money scanner.',
    planned: ['Smart-money scanner', 'Where the flow helps', 'Trading test after costs'],
  },
  {
    key: 'traders',
    study: 'traders',
    path: '/edges/traders',
    icon: GroupsOutlinedIcon,
    title: 'Trader taxonomy',
    summary: 'Who trades on Polymarket: ten trader archetypes, their profit and loss, informedness and an insider test.',
    planned: ['Archetype distribution', 'Archetype traits', 'Profitability by archetype'],
  },
];







// -----------------------------------------------------------
// SUPPORTING_STUDIES
// -----------------------------------------------------------
//
// Published studies that are methods, not a research area
// of their own: where each is shown (a section of an edge
// page, by anchor) and its name. A study in
// neither EDGE_SECTIONS nor here is still listed by
// EdgesHome, without a link.
//
// Used by:
//   - EdgesHome — the supporting-studies panel
// -----------------------------------------------------------

export const SUPPORTING_STUDIES = {
  updown_identify: {
    title: 'How chain Up/Down markets are identified',
    summary: 'The asset and window from the creating account and the block time — the method the crypto Up/Down page relies on.',
    path: '/edges/crypto-updown#identification',
    where: 'Crypto Up/Down › Identification',
  },
};







// -----------------------------------------------------------
// UPDOWN_ASSETS
// -----------------------------------------------------------
//
// The crypto up/down assets the live fair value covers, in
// display order: `value` is the API's ?asset=, `label` the
// ticker the rows carry.
//
// Used by:
//   - LiveWindows, EfficiencyMonitor — the asset filter
// -----------------------------------------------------------

export const UPDOWN_ASSETS = [
  { value: 'btc', label: 'BTC' },
  { value: 'eth', label: 'ETH' },
  { value: 'sol', label: 'SOL' },
  { value: 'xrp', label: 'XRP' },
  { value: 'doge', label: 'DOGE' },
  { value: 'bnb', label: 'BNB' },
  { value: 'zec', label: 'ZEC' },
  { value: 'hype', label: 'HYPE' },
];







// -----------------------------------------------------------
// UPDOWN_FLAGS
// -----------------------------------------------------------
//
// The live window flags as chips: tone, label and the
// tooltip that says what the flag means for the fair value.
// ambiguous_start matters most — the window's start (and so
// its open price) may be off by a slot, so FV and gap are
// shown de-emphasised.
//
// Used by:
//   - UpdownFlags — the flag chips
// -----------------------------------------------------------

export const UPDOWN_FLAGS = {
  upcoming: { tone: 'neutral', label: 'Not started yet', hint: 'The window opens within the next 5 min; until it starts the fair value is 0.5' },
  ambiguous_start: { tone: 'warn', label: 'Ambiguous start', hint: 'The market was created in a burst after a creation outage — the window may start one slot off, so the open price and the fair value are unreliable (confidence 0.4)' },
  stale_feed: { tone: 'warn', label: 'Stale Binance', hint: 'The Binance 1 s price lags by > 10 s — the fair value is stale' },
  no_open_price: { tone: 'warn', label: 'No open price', hint: 'The 1 s prices before the window start are missing — the fair value cannot be computed' },
  no_sigma: { tone: 'warn', label: 'No σ', hint: 'Not enough minute returns to estimate the volatility' },
  no_fills: { tone: 'neutral', label: 'No fills', hint: 'No maker fills in the market yet — there is no market price' },
  perp_feed: { tone: 'info', label: 'Perpetual', hint: 'HYPE has no Binance spot pair — the price comes from the USD-M HYPEUSDT perpetual' },
};







// -----------------------------------------------------------
// UPDOWN_METHODS
// -----------------------------------------------------------
//
// How a chain-only up/down market's asset and window were
// identified (research/updown_identify), in words.
//
// Used by:
//   - LiveWindows, UpdownWindow — the small method line
//   - UpdownHealthPanel — coverage by method
// -----------------------------------------------------------

export const UPDOWN_METHODS = {
  slug: 'slug',
  registry: 'creator registry',
  outcome_match: 'outcome match',
  slot_elimination: 'slot elimination',
  unknown: 'unknown creator',
  no_sender: 'no sender',
  no_preparation: 'no preparation',
};







// -----------------------------------------------------------
// UPDOWN_STALE_PRICE_S
// -----------------------------------------------------------
//
// The research's freshness rule: a market price whose last
// fill is older than this many seconds is stale — its gap to
// the fair value means nothing (an hour-old fill of a 4 h
// window can sit 50 pp away), so the gap is shown faded with
// the price's age.
//
// Used by:
//   - LiveWindows — the gap of a row / card
//   - UpdownWindow — the gap tile and the takeaway
// -----------------------------------------------------------

export const UPDOWN_STALE_PRICE_S = 10;







// -----------------------------------------------------------
// PNL_FEE_NOTE
// -----------------------------------------------------------
//
// The footnote wherever PnL / ROI are explained: they are
// net of the on-chain fees the fills carry — V2 era only,
// the historical tape before the 2026-04-28 cutover has no
// fee field.
//
// Used by:
//   - WalletProfile — under the result tiles
//   - Leaderboard — under the ranking
//   - WalletPositions, MarketHolders — the panel subtitles
//     (short form "net of fees")
// -----------------------------------------------------------

export const PNL_FEE_NOTE = 'PnL and ROI are net of on-chain fees (V2 era); the fill tape has no fees before 2026-04-28, so earlier fills count without them.';







// -----------------------------------------------------------
// categoryLabel
// -----------------------------------------------------------
//
// A category value → its label; null → null (the
// caller prints EMPTY), unknown → the raw value.
//
// Used by:
//   - Markets, MarketDetail, WalletProfile, WalletPositions,
//     Leaderboard, LiveDeviations
// -----------------------------------------------------------

export function categoryLabel(value) {

  if (!value) return null;
  return CATEGORIES.find((c) => c.value === value)?.label ?? value;
}







// -----------------------------------------------------------
// archetypeLabel
// -----------------------------------------------------------
//
// An archetype value → its label; null → null,
// unknown → the raw value as text, with underscores as
// spaces (a malformed answer may send a number).
//
// Used by:
//   - WalletProfile, Leaderboard
// -----------------------------------------------------------

export function archetypeLabel(value) {

  if (!value) return null;
  return ARCHETYPES.find((a) => a.value === value)?.label ?? String(value).replaceAll('_', ' ');
}







// -----------------------------------------------------------
// archetypeHint
// -----------------------------------------------------------
//
// An archetype value → its rule in words (the chip's
// tooltip); null for unknown values.
//
// Used by:
//   - ArchetypeChip
// -----------------------------------------------------------

export function archetypeHint(value) {
  return ARCHETYPES.find((a) => a.value === value)?.hint ?? null;
}
