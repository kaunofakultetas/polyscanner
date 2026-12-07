// -----------------------------------------------------------
//  [*] Tests — edgeLabels: the research vocabulary in
//  words
//
//  The tables and helpers every research page reads its
//  words from: the market scopes in their fixed order (the
//  pooled set, the categories with their app-wide names, the
//  up/down windows shortest first — never crypto up/down as a
//  category of its own), the price anchors with their short
//  and long names and whether each is knowable in advance,
//  the price constructions, the strategy and wording labels,
//  the horizons and forecasters of the crypto study; the
//  lookups that fall back to the raw value for anything they
//  do not know; the select options built from a table; the
//  price bins as cents; the headline findings a study's
//  summary leads with (bold leads of top-level points, four
//  words or more, markdown stripped, at most `limit`); and
//  the signed log-loss difference.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import {
  ANCHORS, EXEC_LABELS, FAMILY_LABELS, FORECASTERS, HORIZONS, MARKET_TYPES, SCOPES, SOURCES,
  anchorLabel, binLabel, formatLogLoss, horizonLabel, isUpdownScope, optionsFor, scopeLabel, studyHeadlines,
} from '@/systemPages/AdminPages/Edges/edgeLabels';


// A study summary the way the research writes one: numbered
// findings with a bold lead, a nested detail bullet, a topic
// lead too short to be a finding, then bulleted caveats
const SUMMARY = [
  '1. **To first order the price is a calibrated probability.** ECE is about 1 pp.',
  '   - **Nested details are never a headline.** They belong to point 1.',
  '2. **Universe.** Every resolved market since 2023.',
  '3. **A mild _favorite–longshot_ bias exists in `pit` prices.** About 1–2 pp.',
  '',
  '- **No rule survives realistic costs out of sample.** Not one.',
  '* **A fifth headline the limit leaves out of the list.** Ever.',
].join('\n');







// -----------------------------------------------------------
// The scopes
// -----------------------------------------------------------

describe('SCOPES, scopeLabel and isUpdownScope', () => {

  it('lists the pooled set first, then the categories, then the up/down windows shortest first', () => {
    expect(SCOPES.map((scope) => scope.value)).toEqual([
      'all_ex_updown', 'politics', 'sports', 'crypto_other', 'economics', 'culture', 'weather', 'other',
      'updown_5m', 'updown_15m', 'updown_1h', 'updown_4h', 'updown_1d',
    ]);
  });


  it('names the categories as the rest of the app does and the windows by their length', () => {
    expect(scopeLabel('all_ex_updown')).toBe('All markets (without Up/Down)');
    expect(scopeLabel('sports')).toBe('Sports');
    expect(scopeLabel('crypto_other')).toBe('Other crypto');
    expect(scopeLabel('updown_5m')).toBe('Up/Down · 5 min');
    expect(scopeLabel('updown_1h')).toBe('Up/Down · 1 h');
    expect(scopeLabel('updown_1d')).toBe('Up/Down · 1 d');
  });


  it('keeps the crypto up/down category out — its markets are measured per window', () => {
    expect(SCOPES.some((scope) => scope.value === 'crypto_updown')).toBe(false);
    expect(scopeLabel('crypto_updown')).toBe('crypto_updown');
  });


  it('shows a scope it does not know as the raw value', () => {
    expect(scopeLabel('esports')).toBe('esports');
    expect(scopeLabel(undefined)).toBeUndefined();
  });


  it('tells the up/down windows from every other scope', () => {
    expect(SCOPES.filter((scope) => isUpdownScope(scope.value)).map((scope) => scope.value))
      .toEqual(['updown_5m', 'updown_15m', 'updown_1h', 'updown_4h', 'updown_1d']);
    expect(isUpdownScope('all_ex_updown')).toBe(false);
    expect(isUpdownScope('esports')).toBe(false);
    expect(isUpdownScope(null)).toBe(false);
  });
});







// -----------------------------------------------------------
// The anchors and the price constructions
// -----------------------------------------------------------

describe('ANCHORS, anchorLabel and SOURCES', () => {

  it('orders the anchors from far to near within each family: E, T, L, then the up/down W', () => {
    expect(ANCHORS.map((anchor) => anchor.value)).toEqual([
      'E7d', 'E3d', 'E24h', 'T7d', 'T3d', 'T24h', 'T6h', 'T1h',
      'L10', 'L25', 'L50', 'L75', 'L90', 'W100', 'W50', 'W20', 'W10',
    ]);
  });


  it('marks the scheduled-end and window anchors knowable in advance, the last-trade and life ones not', () => {
    const knowable = ANCHORS.filter((anchor) => anchor.knowable).map((anchor) => anchor.value);
    expect(knowable).toEqual(['E7d', 'E3d', 'E24h', 'W100', 'W50', 'W20', 'W10']);
  });


  it('marks only the W anchors as up/down ones', () => {
    expect(ANCHORS.filter((anchor) => anchor.updown).map((anchor) => anchor.value)).toEqual(['W100', 'W50', 'W20', 'W10']);
  });


  it('writes an anchor as its short name and what it means, or the short name alone', () => {
    expect(anchorLabel('E24h')).toBe('E−24 h · 24 h before the scheduled end');
    expect(anchorLabel('T1h')).toBe('T−1 h · 1 h before the last trade');
    expect(anchorLabel('L50')).toBe("L50 · Middle of the market's life");
    expect(anchorLabel('W20')).toBe('W20 · 80% of the window elapsed');
    expect(anchorLabel('E24h', { short: true })).toBe('E−24 h');
    expect(anchorLabel('T7d', { short: true })).toBe('T−7 d');
  });


  it('shows an anchor it does not know as the raw value, short or long', () => {
    expect(anchorLabel('T12h')).toBe('T12h');
    expect(anchorLabel('T12h', { short: true })).toBe('T12h');
  });


  it('lists the honest two-sided price first, each construction with what it is', () => {
    expect(SOURCES).toEqual([
      { value: 'pit', label: 'pit — the instantaneous two-sided mid price' },
      { value: 'any', label: 'any — the window VWAP or the last trade' },
      { value: 'vwap', label: 'vwap — the window VWAP' },
      { value: 'mid', label: 'mid — the midpoint of the window\'s buys and sells' },
    ]);
  });
});







// -----------------------------------------------------------
// The other label tables
// -----------------------------------------------------------

describe('the strategy, wording, horizon and forecaster labels', () => {

  it('names the three fill assumptions of the strategy test', () => {
    expect(EXEC_LABELS).toEqual({
      'pre_vwap+h (registered)': 'Recorded price (VWAP up to the window + half the spread)',
      prev_ask: 'Real ask before the signal',
      next_ask: 'Real ask after the signal (~2 s)',
    });
  });


  it('names the two tested rule families', () => {
    expect(FAMILY_LABELS.main_relaxed).toBe('Main markets — exploratory rules (t ≥ 2)');
    expect(FAMILY_LABELS.updown).toBe('Up/Down — "buy the late favorite"');
  });


  it('lists the market wordings of the "Yes" bias, Yes / No first', () => {
    expect(MARKET_TYPES.map((type) => type.value)).toEqual(['yes_no', 'over_under', 'other', 'up_down']);
    expect(MARKET_TYPES[2].label).toBe('Other (e.g. team names)');
  });


  it('orders the up/down horizons shortest first and names them, a horizon it does not know as is', () => {
    expect(HORIZONS.map((horizon) => horizon.value)).toEqual(['5m', '15m', '1h', '4h', '1d']);
    expect(horizonLabel('15m')).toBe('15 min');
    expect(horizonLabel('4h')).toBe('4 h');
    expect(horizonLabel('1d')).toBe('1 d');
    expect(horizonLabel('2h')).toBe('2h');
  });


  it('names the market and the calibrated Binance fair value among the forecasters', () => {
    expect(FORECASTERS.p_mkt).toBe('Market (last trade)');
    expect(FORECASTERS.fv_cal).toBe('Binance fair value');
    expect(FORECASTERS.fv_rv1h_k1).toBe('Fair value (1 h σ, k = 1)');
  });
});







// -----------------------------------------------------------
// optionsFor
// -----------------------------------------------------------

describe('optionsFor', () => {

  it('turns a table into select options in its own order', () => {
    expect(optionsFor(SCOPES).slice(0, 3)).toEqual([
      { value: 'all_ex_updown', label: 'All markets (without Up/Down)' },
      { value: 'politics', label: 'Politics' },
      { value: 'sports', label: 'Sports' },
    ]);
  });


  it('leads with the short name when asked, for the tables that have one', () => {
    expect(optionsFor(ANCHORS, { short: true })[2]).toEqual({ value: 'E24h', label: 'E−24 h · 24 h before the scheduled end' });
    expect(optionsFor(ANCHORS)[2]).toEqual({ value: 'E24h', label: '24 h before the scheduled end' });
    expect(optionsFor(SOURCES, { short: true })[0]).toEqual({ value: 'pit', label: 'pit — the instantaneous two-sided mid price' });
  });
});







// -----------------------------------------------------------
// binLabel
// -----------------------------------------------------------

describe('binLabel', () => {

  it.each([
    ['0.05-0.10', '5–10¢'],
    ['0.00-0.01', '0–1¢'],
    ['0.50-0.55', '50–55¢'],
    ['0.95-0.98', '95–98¢'],
    ['0.99-1.00', '99–100¢'],
    ['0.005-0.01', '0.5–1¢'],
  ])('writes the price bin %s as %s', (bin, label) => {
    expect(binLabel(bin)).toBe(label);
  });


  it('hands back anything that is not a bin as it came', () => {
    expect(binLabel('ALL')).toBe('ALL');
    expect(binLabel('0.05–0.10')).toBe('0.05–0.10');
    expect(binLabel(null)).toBeNull();
    expect(binLabel(undefined)).toBeUndefined();
    expect(binLabel(0.5)).toBe(0.5);
  });
});







// -----------------------------------------------------------
// studyHeadlines
// -----------------------------------------------------------

describe('studyHeadlines', () => {

  it('reads the bold leads of the numbered and bulleted top-level findings, three at most', () => {
    expect(studyHeadlines(SUMMARY)).toEqual([
      'To first order the price is a calibrated probability.',
      'A mild favorite–longshot bias exists in pit prices.',
      'No rule survives realistic costs out of sample.',
    ]);
  });


  it('takes as many as the caller asks for', () => {
    expect(studyHeadlines(SUMMARY, 1)).toEqual(['To first order the price is a calibrated probability.']);
    expect(studyHeadlines(SUMMARY, 10)).toHaveLength(4);
    expect(studyHeadlines(SUMMARY, 10)[3]).toBe('A fifth headline the limit leaves out of the list.');
  });


  it('skips nested details and leads under four words — they name a topic, not a finding', () => {
    const headlines = studyHeadlines(SUMMARY, 10);
    expect(headlines).not.toContain('Nested details are never a headline.');
    expect(headlines).not.toContain('Universe.');
    expect(studyHeadlines('- **Main caveats.** Few.\n- **Too short here.** Yes.')).toEqual([]);
  });


  it('ignores bold text that does not lead a list item', () => {
    expect(studyHeadlines('**Verdict (calibration):** no automated strategy survived costs out of sample.\n\n- The measured effects are real but smaller than the spread.')).toEqual([]);
  });


  it('finds nothing in an empty or missing summary', () => {
    expect(studyHeadlines('')).toEqual([]);
    expect(studyHeadlines(null)).toEqual([]);
    expect(studyHeadlines(undefined)).toEqual([]);
  });
});







// -----------------------------------------------------------
// formatLogLoss
// -----------------------------------------------------------

describe('formatLogLoss', () => {

  it.each([
    [-0.005, '−0.0050'],
    [0.01234, '+0.0123'],
    [0, '0.0000'],
  ])('writes %s as %s — an explicit sign, four decimals', (value, text) => {
    expect(formatLogLoss(value)).toBe(text);
  });


  it('writes a difference that rounds to zero without a sign, as formatPercent and formatPp do', () => {
    expect(formatLogLoss(-0.00004)).toBe('0.0000');
    expect(formatLogLoss(0.00004)).toBe('0.0000');
    expect(formatLogLoss(-0.00005)).toBe('−0.0001');
  });


  it('writes a missing difference as a dash', () => {
    expect(formatLogLoss(null)).toBe('—');
    expect(formatLogLoss(undefined)).toBe('—');
  });
});
