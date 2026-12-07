// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: cryptoStats, the numbers the page
//  derives from its tables
//
//  The pure helpers the headline tiles and the sections share
//  (so a tile and its chart can never disagree): the
//  calibration error of a forecaster's bins weighted by
//  their size, the half-life of a fair-value jump
//  interpolated between the seconds around 50 %, the q5_test
//  lookup by horizon / slice / delay / window with the
//  study's headline D = 4, W = 5, the TRAIN / TEST label, and
//  the fee-regime dating — per horizon its first day, the
//  last fee-free day before it started charging, the first
//  regime-A and regime-B days, read only from days with
//  enough fills, ISO dates compared as text. The fee regime
//  dating also runs on the fixture table, the dates the page
//  shows.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import {
  FEE_HORIZONS, MIN_DAY_FILLS, REGIME_A_FROM, REGIME_B_FROM, findTest, halfLife, periodLabel, regimeStarts, weightedGap,
} from '@/systemPages/AdminPages/Edges/CryptoUpDown/cryptoStats';
import { fixtureRows } from '../../../support/f/edges';







// -----------------------------------------------------------
// feeDay
// -----------------------------------------------------------
//
// One fees_daily day of a horizon — its date, the measured
// fee over the regime-A curve and its fills, enough of them
// unless the test says otherwise.
//
// Used by:
//   - the regimeStarts tests (below)
// -----------------------------------------------------------

function feeDay(horizon, date, ratio, n = 500) {
  return { horizon, date, med_over_a: ratio, n };
}







// -----------------------------------------------------------
// point
// -----------------------------------------------------------
//
// One q2_event_response point: the second after the jump and
// the share absorbed by then.
//
// Used by:
//   - the halfLife tests (below)
// -----------------------------------------------------------

function point(lag, absorbed) {
  return { lag_s: lag, absorbed };
}







// -----------------------------------------------------------
// The thresholds
// -----------------------------------------------------------
//
// The constants the fee-regime dating reads.
// -----------------------------------------------------------

describe('cryptoStats — the thresholds the fee dating reads', () => {

  it('covers the four horizons fees_daily measures, fastest first — 1 d fees are assumed, not measured', () => {
    expect(FEE_HORIZONS).toEqual(['5m', '15m', '1h', '4h']);
  });


  it('reads a day only from 50 fully exited fills, regime A from 0.5 and regime B from 1.7 times the A curve', () => {
    expect(MIN_DAY_FILLS).toBe(50);
    expect(REGIME_A_FROM).toBe(0.5);
    expect(REGIME_B_FROM).toBe(1.7);
  });
});







// -----------------------------------------------------------
// weightedGap
// -----------------------------------------------------------
//
// The calibration error of a forecaster's bins.
// -----------------------------------------------------------

describe('cryptoStats — weightedGap, the calibration error of a forecaster', () => {

  it('weights each bin\'s |realized − priced| by its number of windows', () => {
    const rows = [
      { n: 100, mean_p: 0.5, mean_y: 0.53 },
      { n: 300, mean_p: 0.9, mean_y: 0.89 },
    ];
    expect(weightedGap(rows)).toBeCloseTo((100 * 0.03 + 300 * 0.01) / 400, 12);
  });


  it('counts an overpriced and an underpriced bin alike — the signs never cancel', () => {
    const rows = [
      { n: 10, mean_p: 0.4, mean_y: 0.42 },
      { n: 10, mean_p: 0.6, mean_y: 0.58 },
    ];
    expect(weightedGap(rows)).toBeCloseTo(0.02, 12);
  });


  it('is null for no bins and for bins without a single window', () => {
    expect(weightedGap([])).toBeNull();
    expect(weightedGap([{ n: 0, mean_p: 0.5, mean_y: 0.9 }])).toBeNull();
  });


  it('reads the fixture\'s 15 min TEST market bins as about 0.13 pp — the "Market calibration" tile', () => {
    const bins = fixtureRows('crypto_updown', 'q1_calibration').filter((row) => row.horizon === '15m' && row.period === 'test' && row.forecaster === 'p_mkt');
    expect(weightedGap(bins)).toBeCloseTo(0.0013385, 6);
  });
});







// -----------------------------------------------------------
// halfLife
// -----------------------------------------------------------
//
// Seconds until half a fair-value jump is priced.
// -----------------------------------------------------------

describe('cryptoStats — halfLife, seconds until half a jump is priced', () => {

  it('interpolates linearly between the last second below 50 % and the first one at or above it', () => {
    expect(halfLife([point(2, 0.134), point(3, 0.335), point(4, 0.599), point(6, 0.836)])).toBeCloseTo(3 + 0.165 / 0.264, 10);
  });


  it('sorts the points by their lag first', () => {
    expect(halfLife([point(6, 0.9), point(4, 0.6), point(2, 0.2), point(3, 0.4)])).toBeCloseTo(3.5, 10);
  });


  it('returns the very second the curve reaches exactly 50 %', () => {
    expect(halfLife([point(2, 0.4), point(3, 0.5), point(4, 0.7)])).toBe(3);
  });


  it('interpolates across a missing second', () => {
    expect(halfLife([point(2, 0.3), point(6, 0.7)])).toBeCloseTo(4, 10);
  });


  it('skips the seconds without a value — 5 min TRAIN has no market prices at all', () => {
    expect(halfLife([point(2, 0.2), point(3, null), point(4, undefined), point(5, 0.8)])).toBeCloseTo(3.5, 10);
    expect(halfLife([point(2, null), point(4, null)])).toBeNull();
  });


  it('takes the first crossing when the curve dips back below half afterwards', () => {
    expect(halfLife([point(1, 0.2), point(2, 0.6), point(3, 0.45), point(4, 0.8)])).toBeCloseTo(1.75, 10);
  });


  it('is null when the curve never reaches half, and for no points at all', () => {
    expect(halfLife([point(0, 0.1), point(30, 0.45)])).toBeNull();
    expect(halfLife([])).toBeNull();
  });


  it('is null when the first point already sits at or above half — there is no second below it to interpolate from', () => {
    expect(halfLife([point(0, 0.55), point(1, 0.8)])).toBeNull();
  });


  it('reads the fixture\'s TEST curves as ~3.6 s for 15 min and ~3.5 s for 5 min — the half-life tile', () => {
    const curve = (horizon) => fixtureRows('crypto_updown', 'q2_event_response').filter((row) => row.horizon === horizon && row.period === 'test');
    expect(halfLife(curve('15m')).toFixed(1)).toBe('3.6');
    expect(halfLife(curve('5m')).toFixed(1)).toBe('3.5');
  });
});







// -----------------------------------------------------------
// findTest
// -----------------------------------------------------------
//
// One q5_test row by horizon, slice, delay and window.
// -----------------------------------------------------------

describe('cryptoStats — findTest, one q5_test row', () => {

  const rows = [
    { horizon: '15m', slice: 'ALL', D: 4, W: 5, net_sched: 0.17 },
    { horizon: '15m', slice: 'ALL', D: 4, W: 2, net_sched: 0.28 },
    { horizon: '15m', slice: 'ALL', D: 6, W: 5, net_sched: 0.04 },
    { horizon: '5m', slice: 'ALL', D: '4', W: '5', net_sched: 0.06 },
    { horizon: '15m', slice: 'asset=BTC', D: 4, W: 5, net_sched: 0.24 },
  ];


  it('defaults to the study\'s headline setting, a 4 s fill delay in a 5 s window', () => {
    expect(findTest(rows, '15m', 'ALL').net_sched).toBe(0.17);
  });


  it('picks the delay and window it is asked for', () => {
    expect(findTest(rows, '15m', 'ALL', 6).net_sched).toBe(0.04);
    expect(findTest(rows, '15m', 'ALL', 4, 2).net_sched).toBe(0.28);
  });


  it('matches the slice exactly and compares D and W as numbers', () => {
    expect(findTest(rows, '15m', 'asset=BTC').net_sched).toBe(0.24);
    expect(findTest(rows, '5m', 'ALL').net_sched).toBe(0.06);
  });


  it('gives undefined for a combination the table does not have', () => {
    expect(findTest(rows, '5m', 'ALL', 8)).toBeUndefined();
    expect(findTest(rows, '1h', 'ALL')).toBeUndefined();
    expect(findTest([], '15m', 'ALL')).toBeUndefined();
  });
});







// -----------------------------------------------------------
// periodLabel
// -----------------------------------------------------------
//
// The sample split as the subtitles print it.
// -----------------------------------------------------------

describe('cryptoStats — periodLabel', () => {

  it('prints the out-of-sample period as TEST and anything else as TRAIN', () => {
    expect(periodLabel('test')).toBe('TEST');
    expect(periodLabel('train')).toBe('TRAIN');
    expect(periodLabel(undefined)).toBe('TRAIN');
  });
});







// -----------------------------------------------------------
// regimeStarts
// -----------------------------------------------------------
//
// The fee regimes' dates per horizon.
// -----------------------------------------------------------

describe('cryptoStats — regimeStarts, the fee regimes dated from the tape', () => {

  it('dates the fixture\'s regimes per horizon, fastest first — B began on 2026-03-31 everywhere', () => {
    expect(regimeStarts(fixtureRows('crypto_updown', 'fees_daily'))).toEqual([
      { horizon: '5m', first: '2026-02-12', freeUntil: null, a: '2026-02-12', b: '2026-03-31' },
      { horizon: '15m', first: '2025-09-15', freeUntil: '2026-01-06', a: '2026-01-07', b: '2026-03-31' },
      { horizon: '1h', first: '2025-05-29', freeUntil: '2026-03-05', a: '2026-03-06', b: '2026-03-31' },
      { horizon: '4h', first: '2026-02-01', freeUntil: '2026-03-05', a: '2026-03-06', b: '2026-03-31' },
    ]);
  });


  it('reads nothing from a day with fewer than 50 fills — not even its date as the first day', () => {
    const [start] = regimeStarts([
      feeDay('15m', '2025-09-01', 1.2, 49),
      feeDay('15m', '2025-09-02', 0.02),
      feeDay('15m', '2025-09-03', 1.01),
    ]);
    expect(start).toEqual({ horizon: '15m', first: '2025-09-02', freeUntil: '2025-09-02', a: '2025-09-03', b: null });
  });


  it('sorts the days by date before reading them', () => {
    const [start] = regimeStarts([feeDay('1h', '2026-03-31', 3.2), feeDay('1h', '2026-03-06', 1.0), feeDay('1h', '2026-03-05', 0.03)]);
    expect(start).toEqual({ horizon: '1h', first: '2026-03-05', freeUntil: '2026-03-05', a: '2026-03-06', b: '2026-03-31' });
  });


  it('says "never free" for a horizon that charged from its first day', () => {
    const [start] = regimeStarts([feeDay('5m', '2026-02-12', 1.0), feeDay('5m', '2026-03-31', 2.6)]);
    expect(start.freeUntil).toBeNull();
  });


  it('leaves regime A out when B came first — and the last free day is the one before B', () => {
    const [start] = regimeStarts([feeDay('4h', '2026-03-01', 0.02), feeDay('4h', '2026-03-31', 4.1), feeDay('4h', '2026-04-02', 1.0)]);
    expect(start).toEqual({ horizon: '4h', first: '2026-03-01', freeUntil: '2026-03-01', a: null, b: '2026-03-31' });
  });


  it('keeps the last free day before charging began, not a fee-free dip afterwards', () => {
    const [start] = regimeStarts([
      feeDay('15m', '2026-01-05', 0.03), feeDay('15m', '2026-01-06', 0.02), feeDay('15m', '2026-01-07', 1.0),
      feeDay('15m', '2026-02-01', 0.1), feeDay('15m', '2026-03-31', 2.7),
    ]);
    expect(start.freeUntil).toBe('2026-01-06');
  });


  it('reports a horizon that never charged without a free-until date or a regime', () => {
    const [start] = regimeStarts([feeDay('15m', '2025-09-15', 0.02), feeDay('15m', '2025-09-16', 0.03)]);
    expect(start).toEqual({ horizon: '15m', first: '2025-09-15', freeUntil: null, a: null, b: null });
  });


  it('leaves out the horizons without a readable day and ignores the 1 d series it never measures', () => {
    expect(regimeStarts([feeDay('1d', '2026-03-31', 3.0), feeDay('15m', '2026-03-31', 2.7, 10)])).toEqual([]);
    expect(regimeStarts([])).toEqual([]);
  });
});
