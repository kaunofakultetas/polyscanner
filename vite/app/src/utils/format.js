// -----------------------------------------------------------
//  [*] Formatting — money, numbers, prices, identifiers
//
//  One place for how every number looks on screen, so a
//  tile, a table and a chart tooltip never disagree:
//
//    formatUsd       — money, compact from $1K up
//    formatSignedUsd — PnL, with an explicit sign
//    formatNumber    — counts and block numbers
//    formatPercent   — a FRACTION as a percentage
//    formatPp        — a probability difference in points
//    formatScore     — a skill score (a t-statistic)
//    formatPrice     — a token price (0..1) in cents
//    formatTokens    — amounts in outcome-token units
//    formatBytes     — a byte count in binary units
//    shortHex        — a long hex id cut to head and tail
//
//  Grouping and decimals follow en-US on purpose — comma
//  thousands and a decimal point, the trading convention and
//  what the API's numbers look like everywhere else. Every
//  formatter answers EMPTY ("—") for null / undefined / NaN
//  instead of printing "NaN".
// -----------------------------------------------------------

// Money from $1K up: "$1.2K", "$3.4M"
const USD_COMPACT = new Intl.NumberFormat('en-US', {
  style: 'currency', currency: 'USD', notation: 'compact', maximumFractionDigits: 1,
});

// Money from $100 up to the compact range: "$950"
const USD_WHOLE = new Intl.NumberFormat('en-US', {
  style: 'currency', currency: 'USD', maximumFractionDigits: 0,
});

// Money under $100, to the cent: "$45.67"
const USD_CENTS = new Intl.NumberFormat('en-US', {
  style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2,
});

// Counts from 1,000 up: "12.3K", "1.2M"
const NUMBER_COMPACT = new Intl.NumberFormat('en-US', {
  notation: 'compact', maximumFractionDigits: 1,
});

// A true minus sign (U+2212) — the hyphen Intl prints is
// narrower than "+" and makes signed columns look ragged
const MINUS = '−';

// The binary units pg_size_pretty uses, so sizes match what
// an operator sees in psql
const BYTE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];







// -----------------------------------------------------------
// EMPTY
// -----------------------------------------------------------
//
// The placeholder for a value that does not exist (yet):
// an em dash, never "0" — a zero would claim a fact.
//
// Used by:
//   - every formatter below, timestamps.js
//   - most pages and panels — cells whose value is null
// -----------------------------------------------------------

export const EMPTY = '—';







// -----------------------------------------------------------
// isMissing
// -----------------------------------------------------------
//
// true for null, undefined, "" and anything that is not a
// finite number once coerced — the shared "print EMPTY"
// test of the formatters.
//
// Used by:
//   - the formatters below, timestamps.js (formatAgo,
//     formatDuration)
//   - SignedValue — neutral styling for a missing value
//   - WalletsSection — a wallet without a PnL CI
// -----------------------------------------------------------

export function isMissing(value) {
  return value === null || value === undefined || value === '' || !Number.isFinite(Number(value));
}







// -----------------------------------------------------------
// formatUsd
// -----------------------------------------------------------
//
// Money: compact from $1K up (one decimal and a K, M or B
// suffix), whole dollars from $100, cents below. With the
// `compact` option off the full amount prints instead — the
// tooltip twin of a compact cell.
//
// Used by:
//   - formatSignedUsd (below)
//   - Markets, MarketStats, WalletProfile, WalletPositions,
//     Leaderboard — volume and cash
//   - FillsTable, MarketCandles, CandleChart — fill amounts
//     and candle volume
//   - LatencySection, RuleSection, WalletsSection,
//     CoverageSection — turnover and volume in the crypto
//     up/down study
// -----------------------------------------------------------

export function formatUsd(value, { compact = true } = {}) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);
  const abs = Math.abs(amount);

  if (compact && abs >= 1000) return USD_COMPACT.format(amount);
  return (abs >= 100 ? USD_WHOLE : USD_CENTS).format(amount);
}







// -----------------------------------------------------------
// formatSignedUsd
// -----------------------------------------------------------
//
// Money with an explicit sign — "+" for a gain, the true
// minus for a loss, none for an amount that prints as zero
// — for PnL, where the sign is the point. The sign is also
// the non-color channel of SignedValue's green/red.
//
// Used by:
//   - SignedValue — every PnL cell and tile
//   - WalletsSection — PnL in takeaways, CIs and chart ticks
// -----------------------------------------------------------

export function formatSignedUsd(value, { compact = true } = {}) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);
  const body = formatUsd(Math.abs(amount), { compact });

  // Below half a cent the printed value is $0.00 — no sign
  if (Math.abs(amount) < 0.005) return body;
  return amount > 0 ? `+${body}` : `${MINUS}${body}`;
}







// -----------------------------------------------------------
// formatNumber
// -----------------------------------------------------------
//
// Counts and block numbers, grouped in thousands and whole
// by default. The `compact` option turns values of 1,000 and
// more into one decimal and a K or M suffix; `digits` allows
// up to that many decimals.
//
// Used by:
//   - most pages — fill counts, block numbers, rows written
//   - formatTokens (below)
// -----------------------------------------------------------

export function formatNumber(value, { compact = false, digits = 0 } = {}) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);

  if (compact && Math.abs(amount) >= 1000) return NUMBER_COMPACT.format(amount);
  return amount.toLocaleString('en-US', { maximumFractionDigits: digits });
}







// -----------------------------------------------------------
// formatPercent
// -----------------------------------------------------------
//
// A FRACTION as a percentage: multiplied by 100 here, one
// decimal unless `digits` says otherwise. A negative value
// gets the true minus and `signed` adds "+" to a positive
// one (ROI, biases); a value that rounds to zero prints
// unsigned. The backfill's `percent` field is already ×100
// — divide it by 100 before calling.
//
// Used by:
//   - SignedValue (ROI), WalletProfile, MarketStats,
//     Leaderboard — ROI, win rate, shares
//   - Meter, LiveDeviations, StrategyVerdict
//   - CalibrationChart, ReliabilitySection, LongshotReturns —
//     axes, tooltips, tables
//   - CryptoUpDown and its sections — rates, returns per $
//     and shares
// -----------------------------------------------------------

export function formatPercent(value, { digits = 1, signed = false } = {}) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value) * 100;
  const body = `${Math.abs(amount).toFixed(digits)}%`;

  // A value that rounds to zero prints without a sign
  if (Math.abs(amount) < 0.5 * 10 ** -digits) return body;
  if (amount < 0) return `${MINUS}${body}`;
  return signed ? `+${body}` : body;
}







// -----------------------------------------------------------
// formatPp
// -----------------------------------------------------------
//
// A probability DIFFERENCE (fraction) in probability points:
// multiplied by 100, one decimal unless `digits` says
// otherwise, with a "pp" unit; a negative value gets the
// true minus and `signed` adds "+" to a positive one. The
// research reports calibration gaps and biases this way —
// "pp", not "%", because the base is already a probability.
//
// Used by:
//   - SignedValue (format "pp")
//   - Calibration, ReliabilitySection, HorizonScores, YesBias
//   - CryptoUpDown, FairValueSection, BiasSection — gaps and
//     biases
// -----------------------------------------------------------

export function formatPp(value, { digits = 1, signed = false } = {}) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value) * 100;
  const body = `${Math.abs(amount).toFixed(digits)} pp`;

  if (Math.abs(amount) < 0.5 * 10 ** -digits) return body;
  if (amount < 0) return `${MINUS}${body}`;
  return signed ? `+${body}` : body;
}







// -----------------------------------------------------------
// formatScore
// -----------------------------------------------------------
//
// A skill score — research/skill's t-statistic, typically
// −3 … +8 — with two fixed decimals and the true minus; a
// score that rounds to zero prints without one.
//
// Used by:
//   - WalletProfile, Leaderboard — the skill scores
//   - MarketSmartMoney — the skilled holders' scores
// -----------------------------------------------------------

export function formatScore(value) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);
  const body = Math.abs(amount).toFixed(2);
  return amount < 0 && body !== '0.00' ? `${MINUS}${body}` : body;
}







// -----------------------------------------------------------
// formatPrice
// -----------------------------------------------------------
//
// An outcome-token price (0..1 USD) in cents, the way
// Polymarket quotes it: one decimal, dropped when it is
// zero, and two for a sub-cent price so it does not round
// away. token1-equivalent prices (price1, candles) are the
// probability of outcome 0 in the same units.
//
// Used by:
//   - Markets (last price), MarketStats, MarketHolders,
//     WalletPositions, FillsTable, LiveDeviations (price,
//     spread, fee)
//   - CandleChart, MarketCandles — the price axis, legend row
//     and table view
//   - BiasSection, FeesSection — the pre-window price, the
//     price axis
// -----------------------------------------------------------

export function formatPrice(value) {

  if (isMissing(value)) return EMPTY;
  const cents = Number(value) * 100;

  if (cents > 0 && cents < 1) return `${cents.toFixed(2)}¢`;
  return `${cents.toFixed(1).replace(/\.0$/, '')}¢`;
}







// -----------------------------------------------------------
// formatTokens
// -----------------------------------------------------------
//
// Outcome-token amounts (shares): grouped with up to two
// decimals below 10,000, compact from there up; a negative
// amount gets the true minus, `signed` adds "+" to positive
// ones (net positions, where the sign is the side).
//
// Used by:
//   - FillsTable (token_amount), MarketHolders and
//     WalletPositions (position1)
//   - MarketSmartMoney, ScannerSection — signed net positions
// -----------------------------------------------------------

export function formatTokens(value, { signed = false } = {}) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);
  const abs = Math.abs(amount);
  const body = abs >= 10000 ? formatNumber(abs, { compact: true }) : formatNumber(abs, { digits: 2 });

  if (amount < 0 && body !== '0') return `${MINUS}${body}`;
  return signed && amount > 0 ? `+${body}` : body;
}







// -----------------------------------------------------------
// formatBytes
// -----------------------------------------------------------
//
// A byte count in binary units (steps of 1024, up to PB)
// with one decimal — whole bytes below 1 KB.
//
// Used by:
//   - Overview, System, ConfigPanel — the database size
// -----------------------------------------------------------

export function formatBytes(value) {

  if (isMissing(value)) return EMPTY;
  let amount = Number(value);
  let unit = 0;

  while (amount >= 1024 && unit < BYTE_UNITS.length - 1) {
    amount /= 1024;
    unit += 1;
  }
  return `${amount.toFixed(unit === 0 ? 0 : 1)} ${BYTE_UNITS[unit]}`;
}







// -----------------------------------------------------------
// shortHex
// -----------------------------------------------------------
//
// A long hex id shortened to its head and tail — the first
// six and the last four characters unless the caller asks
// for others, joined by an ellipsis. Values short enough to
// show whole are returned unchanged; null gives EMPTY.
//
// Used by:
//   - HexId — every address / tx / condition id on screen
//   - Leaderboard (bar-chart labels), MarketDetail and
//     WalletDetail (page titles)
// -----------------------------------------------------------

export function shortHex(value, head = 6, tail = 4) {

  if (!value) return EMPTY;
  const text = String(value);

  if (text.length <= head + tail + 1) return text;
  return `${text.slice(0, head)}…${text.slice(-tail)}`;
}
