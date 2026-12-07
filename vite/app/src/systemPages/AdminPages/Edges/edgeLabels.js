// -----------------------------------------------------------
//  [*] Edges — the research vocabulary in words
//
//  The study tables are keyed by short machine values:
//
//    scope  — the market subset: a category ("sports"), the
//             pooled non-up/down set ("all_ex_updown") or a
//             crypto up/down window ("updown_15m")
//    anchor — WHEN the price is taken (research/calibration
//             §2): E−h before the scheduled end and W (share
//             of an up/down window left) are knowable in
//             advance; T−h before the last trade and L (share
//             of the market's life) use future information
//    src    — HOW the price is built: pit (last ask + last
//             bid before t, two-sided — the honest one), any
//             (window VWAP, else the last fill), vwap, mid
//
//  The crypto up/down study adds its own axes: the window
//  horizon (5m … 1d) and the forecaster (the market vs the
//  Binance fair values).
//
//  These tables give every value its label, a fixed display
//  order (so selectors and charts never reshuffle) and the
//  facts the pages need (is an anchor knowable, is a scope an
//  up/down window). Lookups fall back to the raw value.
// -----------------------------------------------------------

import { CATEGORIES } from '@/utils/constants';







// -----------------------------------------------------------
// SCOPES
// -----------------------------------------------------------
//
// Market subsets in display order: the pooled set, the
// categories (their app-wide labels), then the up/down
// windows shortest first.
//
// Used by:
//   - scopeLabel, isUpdownScope (below)
//   - Calibration — the scope filter
//   - CalibrationTrend, YesBias — the fixed series / row
//     order
// -----------------------------------------------------------

export const SCOPES = [
  { value: 'all_ex_updown', label: 'All markets (without Up/Down)' },
  ...CATEGORIES.filter((c) => c.value !== 'crypto_updown').map((c) => ({ value: c.value, label: c.label })),
  { value: 'updown_5m', label: 'Up/Down · 5 min', updown: true },
  { value: 'updown_15m', label: 'Up/Down · 15 min', updown: true },
  { value: 'updown_1h', label: 'Up/Down · 1 h', updown: true },
  { value: 'updown_4h', label: 'Up/Down · 4 h', updown: true },
  { value: 'updown_1d', label: 'Up/Down · 1 d', updown: true },
];







// -----------------------------------------------------------
// ANCHORS
// -----------------------------------------------------------
//
// Price-snapshot moments in display order, with a short and
// a long label and whether they are knowable in advance.
//
// Used by:
//   - anchorLabel (below)
//   - Calibration — the anchor filter
//   - HorizonScores — the row order of the horizon table
// -----------------------------------------------------------

export const ANCHORS = [
  { value: 'E7d', short: 'E−7 d', label: '7 d before the scheduled end', knowable: true },
  { value: 'E3d', short: 'E−3 d', label: '3 d before the scheduled end', knowable: true },
  { value: 'E24h', short: 'E−24 h', label: '24 h before the scheduled end', knowable: true },
  { value: 'T7d', short: 'T−7 d', label: '7 d before the last trade', knowable: false },
  { value: 'T3d', short: 'T−3 d', label: '3 d before the last trade', knowable: false },
  { value: 'T24h', short: 'T−24 h', label: '24 h before the last trade', knowable: false },
  { value: 'T6h', short: 'T−6 h', label: '6 h before the last trade', knowable: false },
  { value: 'T1h', short: 'T−1 h', label: '1 h before the last trade', knowable: false },
  { value: 'L10', short: 'L10', label: '10% of the market\'s life', knowable: false },
  { value: 'L25', short: 'L25', label: '25% of the market\'s life', knowable: false },
  { value: 'L50', short: 'L50', label: 'Middle of the market\'s life', knowable: false },
  { value: 'L75', short: 'L75', label: '75% of the market\'s life', knowable: false },
  { value: 'L90', short: 'L90', label: '90% of the market\'s life', knowable: false },
  { value: 'W100', short: 'W100', label: 'Start of the Up/Down window', knowable: true, updown: true },
  { value: 'W50', short: 'W50', label: '50% of the window elapsed', knowable: true, updown: true },
  { value: 'W20', short: 'W20', label: '80% of the window elapsed', knowable: true, updown: true },
  { value: 'W10', short: 'W10', label: '90% of the window elapsed', knowable: true, updown: true },
];







// -----------------------------------------------------------
// SOURCES
// -----------------------------------------------------------
//
// Price constructions, the honest one (pit) first.
//
// Used by:
//   - Calibration — the price-construction filter
// -----------------------------------------------------------

export const SOURCES = [
  { value: 'pit', label: 'pit — the instantaneous two-sided mid price' },
  { value: 'any', label: 'any — the window VWAP or the last trade' },
  { value: 'vwap', label: 'vwap — the window VWAP' },
  { value: 'mid', label: 'mid — the midpoint of the window\'s buys and sells' },
];







// -----------------------------------------------------------
// EXEC_LABELS
// -----------------------------------------------------------
//
// How a strategy trade is assumed to be filled: the price
// the rule was registered with, or the asks really traded.
//
// Used by:
//   - StrategyVerdict — the execution matrix and the equity
//     chart
// -----------------------------------------------------------

export const EXEC_LABELS = {
  'pre_vwap+h (registered)': 'Recorded price (VWAP up to the window + half the spread)',
  prev_ask: 'Real ask before the signal',
  next_ask: 'Real ask after the signal (~2 s)',
};







// -----------------------------------------------------------
// FAMILY_LABELS
// -----------------------------------------------------------
//
// The two tested rule families.
//
// Used by:
//   - StrategyVerdict
// -----------------------------------------------------------

export const FAMILY_LABELS = {
  main_relaxed: 'Main markets — exploratory rules (t ≥ 2)',
  updown: 'Up/Down — "buy the late favorite"',
};







// -----------------------------------------------------------
// MARKET_TYPES
// -----------------------------------------------------------
//
// Market wording types of the "Yes" bias table (atype).
//
// Used by:
//   - YesBias — its type toggle
// -----------------------------------------------------------

export const MARKET_TYPES = [
  { value: 'yes_no', label: 'Yes / No' },
  { value: 'over_under', label: 'Over / Under' },
  { value: 'other', label: 'Other (e.g. team names)' },
  { value: 'up_down', label: 'Up / Down' },
];







// -----------------------------------------------------------
// HORIZONS
// -----------------------------------------------------------
//
// The crypto up/down window lengths, shortest first — the
// order also fixes each horizon's chart color.
//
// Used by:
//   - horizonLabel (below)
//   - CryptoUpDown (the horizon filter), FairValueSection,
//     BiasSection — rows in horizon order
//   - UpdownHealthPanel (System) — proxy agreement in horizon
//     order
// -----------------------------------------------------------

export const HORIZONS = [
  { value: '5m', label: '5 min' },
  { value: '15m', label: '15 min' },
  { value: '1h', label: '1 h' },
  { value: '4h', label: '4 h' },
  { value: '1d', label: '1 d' },
];







// -----------------------------------------------------------
// FORECASTERS
// -----------------------------------------------------------
//
// The probability forecasts compared by the crypto up/down
// study: the market's last trade and the Binance fair values
// (a driftless diffusion; σ from realized or EWMA volatility,
// "_k1" = without the fitted k shrink, "cal" = the fitted,
// tail-floored one the study reports).
//
// Used by:
//   - FairValueSection — series names and the scores table
// -----------------------------------------------------------

export const FORECASTERS = {
  p_mkt: 'Market (last trade)',
  fv_cal: 'Binance fair value',
  fv_ewma: 'Fair value (EWMA σ)',
  fv_rv15m: 'Fair value (15 min σ)',
  fv_rv1h: 'Fair value (1 h σ)',
  fv_rv24h: 'Fair value (24 h σ)',
  fv_ewma_k1: 'Fair value (EWMA σ, k = 1)',
  fv_rv15m_k1: 'Fair value (15 min σ, k = 1)',
  fv_rv1h_k1: 'Fair value (1 h σ, k = 1)',
  fv_rv24h_k1: 'Fair value (24 h σ, k = 1)',
};







// -----------------------------------------------------------
// horizonLabel
// -----------------------------------------------------------
//
// A horizon value's label from HORIZONS, or the
// raw value when the table does not know it.
//
// Used by:
//   - ValidationSection, FairValueSection, RuleSection,
//     BiasSection, WalletsSection, FeesSection,
//     CoverageSection — labels, series names, takeaways
//   - LiveWindows, EfficiencyMonitor, UpdownWindow,
//     UpdownHealthPanel — the live up/down views
// -----------------------------------------------------------

export function horizonLabel(value) {
  return HORIZONS.find((h) => h.value === value)?.label ?? value;
}







// -----------------------------------------------------------
// scopeLabel
// -----------------------------------------------------------
//
// A scope value → its label (raw value when unknown).
//
// Used by:
//   - the calibration sections, LiveDeviations
// -----------------------------------------------------------

export function scopeLabel(value) {
  return SCOPES.find((s) => s.value === value)?.label ?? value;
}







// -----------------------------------------------------------
// isUpdownScope
// -----------------------------------------------------------
//
// true for the crypto up/down window scopes (their anchors
// are the W family).
//
// Used by:
//   - Calibration — keeps the anchor valid for the scope
//   - CalibrationTrend — which scope group to plot
// -----------------------------------------------------------

export function isUpdownScope(value) {
  return Boolean(SCOPES.find((s) => s.value === value)?.updown);
}







// -----------------------------------------------------------
// anchorLabel
// -----------------------------------------------------------
//
// An anchor value's label from ANCHORS: its short tag, a
// middle dot and the long description — the tag alone with
// the `short` option; the raw value when the anchor is
// unknown.
//
// Used by:
//   - the calibration sections, LiveDeviations
// -----------------------------------------------------------

export function anchorLabel(value, { short = false } = {}) {

  const anchor = ANCHORS.find((a) => a.value === value);
  if (!anchor) return value;
  return short ? anchor.short : `${anchor.short} · ${anchor.label}`;
}







// -----------------------------------------------------------
// optionsFor
// -----------------------------------------------------------
//
// Select options for one of the tables above: every entry,
// in its fixed order, as its value and label (with the
// `short` option, the short tag leads the label).
//
// Used by:
//   - Calibration — the scope / anchor / price filters
//   - CryptoUpDown — the horizon filter
// -----------------------------------------------------------

export function optionsFor(table, { short = false } = {}) {
  return table.map((entry) => ({ value: entry.value, label: short && entry.short ? `${entry.short} · ${entry.label}` : entry.label }));
}







// -----------------------------------------------------------
// binLabel
// -----------------------------------------------------------
//
// A price bin — two token prices joined by a hyphen — as
// its range in cents joined by an en dash (the bins are
// token prices, so cents read naturally); anything else
// comes back unchanged.
//
// Used by:
//   - LongshotReturns, ReliabilitySection
// -----------------------------------------------------------

export function binLabel(value) {

  const match = /^(\d*\.?\d+)-(\d*\.?\d+)$/.exec(String(value ?? ''));
  if (!match) return value;
  const cents = (text) => String(Math.round(Number(text) * 1000) / 10).replace(/\.0$/, '');
  return `${cents(match[1])}–${cents(match[2])}¢`;
}







// -----------------------------------------------------------
// studyHeadlines
// -----------------------------------------------------------
//
// The bold lead sentence of each top-level finding in a
// study's summary_md — numbered ("1. **To first order the
// price is a calibrated probability.** …") or bulleted
// ("- **Skill persists, but weakly.** …"); nested bullets
// are details, not headlines. The study's own headline list,
// at most `limit` of them, markdown stripped. Leads under
// four words ("Universe.", "Main caveats.") name a topic,
// not a finding, and are skipped.
//
// Used by:
//   - EdgesHome — the published study cards
//   - EdgesSummary (Overview) — the newest findings
// -----------------------------------------------------------

export function studyHeadlines(summary, limit = 3) {

  const out = [];
  const pattern = /^(?:\d+\.|[-*])\s+\*\*(.+?)\*\*/gm;
  let match = pattern.exec(summary ?? '');
  while (match && out.length < limit) {
    const lead = match[1].replace(/[*_`]/g, '').trim();
    if (lead.split(/\s+/).length >= 4) out.push(lead);
    match = pattern.exec(summary ?? '');
  }
  return out;
}







// -----------------------------------------------------------
// formatLogLoss
// -----------------------------------------------------------
//
// A log-loss difference with an explicit sign (true minus)
// and four decimals, the scale the studies report; "—" for
// a missing value. A difference that rounds to zero prints
// without a sign, as formatPercent and formatPp do.
//
// Used by:
//   - FairValueSection (crypto up/down) — scores and blend
//   - CryptoUpDown — the fair-value tile
//   - the signals page — every forecast-quality chart
// -----------------------------------------------------------

export function formatLogLoss(value) {

  if (value === null || value === undefined) return '—';
  if (Math.abs(value) < 0.00005) return '0.0000';
  const sign = value > 0 ? '+' : value < 0 ? '−' : '';
  return `${sign}${Math.abs(value).toFixed(4)}`;
}
