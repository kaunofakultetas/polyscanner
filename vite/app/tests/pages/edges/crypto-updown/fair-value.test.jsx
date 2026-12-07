// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: FairValueSection (Q1), the market
//  against the Binance fair value
//
//  The section against the backend double, fed the page
//  root's q1_calibration and q1_scores tables through the
//  real result-table hook (as the root feeds it) and reading
//  q1_residual_by_age and q1_blend itself: the reliability
//  diagram of the market and the fitted fair value for the
//  page's horizon × period (and its per-bin gap view), with
//  the calibration takeaway and every bin in the table view;
//  the out-of-sample Δ log-loss per horizon and which
//  horizons the fair value wins, ties or loses; how much of
//  the fair-value gap even the freshest price leaves
//  unpriced; the blend of market and fair value per horizon
//  × window phase; the empty states of 5 min windows, which
//  have no TRAIN period; each card's loading and failure;
//  and the backend contracts of the two tables the section
//  reads itself (the root's two are in page-tables/).
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import FairValueSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/FairValueSection/FairValueSection';


// The cards' titles
const CALIBRATION = 'Calibration: market vs fair value';
const SCORES = 'Does the fair value beat the market?';
const BY_AGE = 'How much even the freshest price leaves unpriced';
const BLEND = 'Blend of market and fair value';

// The default setting's takeaways
const CALIBRATION_15M = 'Mean calibration error: market 0.1 pp, fair value 0.3 pp — both almost on the diagonal.';
const SCORES_TEST = 'The fair value beats the market: 15 min, 1 h, 4 h, 1 d; ties: 5 min.';
const AGE_15M = 'Even when the last trade is ≤ 1 s old, the outcome follows 0.41× [0.34, 0.49] of the fair-value gap — the market does not fully price it in.';
const BLEND_TEST = 'The blend beats the market in 4 of 5 horizon × phase cells (CI below 0) — the fair value adds information the price does not have.';







// -----------------------------------------------------------
// FairValue
// -----------------------------------------------------------
//
// The section as the page root mounts it: the root's two
// tables fetched with the app's own hook and handed down,
// with the filters the test gives.
//
// Used by:
//   - renderFairValue (below), the re-render tests
// -----------------------------------------------------------

function FairValue({ horizon = '15m', period = 'test' }) {
  return (
    <ResultTable study="crypto_updown" name="q1_calibration">
      {(calibration) => (
        <ResultTable study="crypto_updown" name="q1_scores">
          {(scores) => <FairValueSection filters={{ horizon, period }} calibration={calibration} scores={scores} />}
        </ResultTable>
      )}
    </ResultTable>
  );
}







// -----------------------------------------------------------
// renderFairValue
// -----------------------------------------------------------
//
// FairValue (above) on the page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderFairValue(horizon, period) {
  return renderPage(<FairValue horizon={horizon} period={period} />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// The calibration card
// -----------------------------------------------------------
//
// The market's last trade and the fitted fair value per 5 %
// bin, as a reliability diagram or as each bin's gap.
// -----------------------------------------------------------

describe('FairValueSection — the calibration of the market and the fair value', () => {

  beforeEach(() => quietCharts());


  it('reads both forecasters\' weighted error and finds them on the diagonal', async () => {
    renderFairValue();
    const calibration = await findCard(CALIBRATION);
    expect(await within(calibration).findByText(CALIBRATION_15M)).toBeInTheDocument();
    expect(within(calibration).getByText('15 min · TEST · 5% price bins')).toBeInTheDocument();
    expect(within(calibration).getByText('Diagonal — perfect calibration; dot size — sample size.')).toBeInTheDocument();
  });


  it('names both series in the legend — the market and the Binance fair value', async () => {
    renderFairValue();
    const calibration = await findCard(CALIBRATION);
    await within(calibration).findByText(CALIBRATION_15M);
    expect(within(calibration).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Market (last trade)', 'Binance fair value']);
  });


  it('lists every market bin with its price, outcome and both forecasters\' gaps in the table view', async () => {
    const { user } = renderFairValue();
    const calibration = await findCard(CALIBRATION);
    await within(calibration).findByText(CALIBRATION_15M);
    const table = await openTable(user, calibration);
    expect(tableHeaders(table)).toEqual(['Bin', 'n', 'Mean price', 'Realized "Up" frequency', 'Market gap', 'FV gap']);
    expect(tableRows(table)).toEqual([
      ['0–5%', '50,000', '1.3%', '1.4%', '+0.1 pp', '+0.6 pp'],
      ['50–55%', '20,000', '51.8%', '52.0%', '+0.2 pp', '0.0 pp'],
      ['95–100%', '60,000', '98.5%', '98.6%', '+0.1 pp', '−0.1 pp'],
    ]);
  });


  it('pulls the two curves apart in the gap view, with its own subtitle and note', async () => {
    const { user } = renderFairValue();
    const calibration = await findCard(CALIBRATION);
    await within(calibration).findByText(CALIBRATION_15M);
    await user.click(within(calibration).getByRole('button', { name: 'Gap' }));
    expect(within(calibration).getByRole('button', { name: 'Gap' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(calibration).getByText('15 min · TEST · 5% price bins · realized frequency − forecast, pp')).toBeInTheDocument();
    expect(within(calibration).getByText('Positive — "Up" wins more often than forecast; 0 — perfect calibration.')).toBeInTheDocument();
    expect(within(calibration).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Market (last trade)', 'Binance fair value']);
    await user.click(within(calibration).getByRole('button', { name: 'Curve' }));
    expect(within(calibration).getByText('Diagonal — perfect calibration; dot size — sample size.')).toBeInTheDocument();
  });


  it('stops calling them "on the diagonal" once either error passes 1.5 pp', async () => {
    renderFairValue('1h');
    const calibration = await findCard(CALIBRATION);
    expect(await within(calibration).findByText('Mean calibration error: market 1.7 pp, fair value 1.9 pp.')).toBeInTheDocument();
    expect(within(calibration).getByText('1 h · TEST · 5% price bins')).toBeInTheDocument();
  });


  it('reads the TRAIN period when the filter row asks for it', async () => {
    const { user } = renderFairValue('15m', 'train');
    const calibration = await findCard(CALIBRATION);
    expect(await within(calibration).findByText('15 min · TRAIN · 5% price bins')).toBeInTheDocument();
    expect(tableRows(await openTable(user, calibration))).toEqual([['50–55%', '22,000', '51.9%', '51.9%', '0.0 pp', '+0.1 pp']]);
  });


  it('says 5 min windows have no TRAIN period instead of drawing an empty diagram', async () => {
    renderFairValue('5m', 'train');
    const calibration = await findCard(CALIBRATION);
    expect(await within(calibration).findByText('No data for this selection')).toBeInTheDocument();
    expect(within(calibration).getByText('5 min markets have no TRAIN period — choose TEST.')).toBeInTheDocument();
    expect(within(calibration).queryByText(/^Mean calibration error/)).toBeNull();
  });


  it('shows a dash for the fair value\'s gap in a bin it has no row for', async () => {
    answerTable('crypto_updown', 'q1_calibration', (rows) => rows.filter((row) => !(row.forecaster === 'fv_cal' && row.bin === 19)));
    const { user } = renderFairValue();
    const calibration = await findCard(CALIBRATION);
    await within(calibration).findByText(/^Mean calibration error/);
    expect(tableRows(await openTable(user, calibration)).at(-1)).toEqual(['95–100%', '60,000', '98.5%', '98.6%', '+0.1 pp', '—']);
  });


  it('does not call them "on the diagonal" without fair-value bins — the missing error is a dash, not a zero', async () => {
    answerTable('crypto_updown', 'q1_calibration', (rows) => rows.filter((row) => row.forecaster !== 'fv_cal'));
    renderFairValue();
    const calibration = await findCard(CALIBRATION);
    const takeaway = await within(calibration).findByText(/^Mean calibration error: market 0\.1 pp, fair value —/);
    expect(takeaway).not.toHaveTextContent('both almost on the diagonal');
  });
});







// -----------------------------------------------------------
// The scores card
// -----------------------------------------------------------
//
// The out-of-sample Δ log-loss of the fair value against the
// market per horizon, with its interval.
// -----------------------------------------------------------

describe('FairValueSection — does the fair value beat the market', () => {

  beforeEach(() => quietCharts());


  it('names the horizons the fair value wins and the ones it ties, out of sample', async () => {
    renderFairValue();
    const scores = await findCard(SCORES);
    expect(await within(scores).findByText(SCORES_TEST)).toBeInTheDocument();
    expect(within(scores).getByText('Δ log-loss: fair value − market · TEST (out of sample) · lower is better')).toBeInTheDocument();
    expect(within(scores).getByText(/^Fair value — a diffusion model of the Binance price, Φ\(r \/ √\(k²σ²t \+ s²\)\)/)).toBeInTheDocument();
  });


  it('lists each horizon\'s windows, log-loss and Δ against the market — the pooled fair-value rows only', async () => {
    const { user } = renderFairValue();
    const scores = await findCard(SCORES);
    await within(scores).findByText(SCORES_TEST);
    const table = await openTable(user, scores);
    expect(tableHeaders(table)).toEqual(['Horizon', 'n', 'Log-loss (FV)', 'Δ vs market']);
    expect(tableRows(table)).toEqual([
      ['5 min', '933,251', '0.4307', '−0.0012 [−0.0042, +0.0017]'],
      ['15 min', '371,605', '0.3946', '−0.0050 [−0.0074, −0.0025]'],
      ['1 h', '88,766', '0.3729', '−0.0065 [−0.0099, −0.0024]'],
      ['4 h', '21,336', '0.3973', '−0.0152 [−0.0209, −0.0096]'],
      ['1 d', '3,649', '0.4110', '−0.0285 [−0.0439, −0.0138]'],
    ]);
  });


  it('adds the horizons where the market is better in sample (TRAIN)', async () => {
    renderFairValue('15m', 'train');
    const scores = await findCard(SCORES);
    expect(await within(scores).findByText(/^The fair value beats the market: 4 h; ties: 15 min, 1 h; the market is better: 1 d\./)).toBeInTheDocument();
    expect(within(scores).getByText('Δ log-loss: fair value − market · TRAIN · lower is better')).toBeInTheDocument();
  });


  it('closes a takeaway ending on "1 h" or "1 d" with a single full stop, never a second one', async () => {
    renderFairValue('15m', 'train');
    const scores = await findCard(SCORES);
    expect(await within(scores).findByText(/^The fair value beats the market: 4 h;/)).toHaveTextContent(/^The fair value beats the market: 4 h; ties: 15 min, 1 h; the market is better: 1 d\.$/);
  });


  it('starts the sentence with a capital whatever comes first', async () => {
    answerTable('crypto_updown', 'q1_scores', (rows) => rows.filter((row) => row.period === 'train' && row.horizon === '15m').map((row) => ({ ...row, d_lo: 0.0004 })));
    renderFairValue('15m', 'train');
    expect(await screen.findByText('The market is better: 15 min.')).toBeInTheDocument();
  });


  it('says "No data" when the table has no pooled fair-value row for the period', async () => {
    answerTable('crypto_updown', 'q1_scores', (rows) => rows.filter((row) => row.f !== 'all'));
    renderFairValue();
    const scores = await findCard(SCORES);
    expect(await within(scores).findByText('No data')).toBeInTheDocument();
  });


  // The loader writes an infinite log-loss as an empty cell
  it('writes a dash for a score row\'s empty log-loss cell in the table view', async () => {
    answerTable('crypto_updown', 'q1_scores', (rows) => rows.map((row) => (row.horizon === '1d' ? { ...row, logloss: null } : row)));
    const { user } = renderFairValue();
    const scores = await findCard(SCORES);
    await within(scores).findByText(SCORES_TEST);
    await user.click(within(scores).getByRole('button', { name: 'Table' }));
    expect(screen.queryByTestId('render-crashed')).toBeNull();
    expect(tableRows(within(scores).getByRole('table')).at(-1)).toEqual(['1 d', '3,649', '—', '−0.0285 [−0.0439, −0.0138]']);
  });
});







// -----------------------------------------------------------
// The price-age card
// -----------------------------------------------------------
//
// How far the outcome follows the fair-value gap, by the age
// of the last fill (q1_residual_by_age).
// -----------------------------------------------------------

describe('FairValueSection — how much even the freshest price leaves unpriced', () => {

  beforeEach(() => quietCharts());


  it('reads the ≤ 1 s bucket\'s slope as the gap the market leaves unpriced', async () => {
    renderFairValue();
    const byAge = await findCard(BY_AGE);
    expect(await within(byAge).findByText(AGE_15M)).toBeInTheDocument();
    expect(within(byAge).getByText('How far the outcome follows the FV gap, by the age of the last trade · 15 min · TEST')).toBeInTheDocument();
    expect(within(byAge).getByText('0 — the market has already priced the gap in; 1 — the outcome follows the fair value, not the price. 95% CI.')).toBeInTheDocument();
  });


  it('lists every age bucket with its size, mean gap and slope in the table view', async () => {
    const { user } = renderFairValue();
    const byAge = await findCard(BY_AGE);
    await within(byAge).findByText(AGE_15M);
    const table = await openTable(user, byAge);
    expect(tableHeaders(table)).toEqual(['Trade age', 'n', 'Mean |gap|', 'Slope']);
    expect(tableRows(table)).toEqual([
      ['0–1 s', '137,862', '4.1 pp', '0.41 [0.34, 0.49]'],
      ['1–3 s', '92,546', '4.3 pp', '0.44 [0.37, 0.50]'],
      ['> 6 min', '18,000', '11.2 pp', '0.97 [0.94, 1.00]'],
    ]);
  });


  it('says the slope is not significant when its interval reaches 0', async () => {
    answerTable('crypto_updown', 'q1_residual_by_age', (rows) => rows.map((row) => (row === rows[0] ? { ...row, slope: 0.12, lo: 0, hi: 0.29 } : row)));
    renderFairValue();
    expect(await screen.findByText('When the last trade is ≤ 1 s old, the slope 0.12× [0.00, 0.29] is not significantly different from zero — the sample is too small or the fresh price prices the gap in.')).toBeInTheDocument();
  });


  it('writes a dash for a slope bound the table leaves empty', async () => {
    answerTable('crypto_updown', 'q1_residual_by_age', (rows) => rows.map((row) => (row === rows[0] ? { ...row, lo: null } : row)));
    renderFairValue();
    expect(await screen.findByText(/^When the last trade is ≤ 1 s old, the slope 0\.41× \[—, 0\.49\] is not significantly different from zero/)).toBeInTheDocument();
  });


  it('writes a negative slope bound with the true minus, like every other signed figure', async () => {
    answerTable('crypto_updown', 'q1_residual_by_age', (rows) => rows.map((row) => (row === rows[0] ? { ...row, slope: 0.12, lo: -0.05, hi: 0.29 } : row)));
    renderFairValue();
    expect(await screen.findByText(/^When the last trade is ≤ 1 s old, the slope 0\.12×/)).toHaveTextContent('0.12× [−0.05, 0.29]');
  });


  // The loader writes a fit that failed (NaN) as an empty cell
  it('writes a dash for an age bucket\'s empty slope bound in the table view', async () => {
    answerTable('crypto_updown', 'q1_residual_by_age', (rows) => rows.map((row) => (row === rows[0] ? { ...row, lo: null } : row)));
    const { user } = renderFairValue();
    const byAge = await findCard(BY_AGE);
    await within(byAge).findByText(/^When the last trade is ≤ 1 s old/);
    await user.click(within(byAge).getByRole('button', { name: 'Table' }));
    expect(screen.queryByTestId('render-crashed')).toBeNull();
    expect(tableRows(within(byAge).getByRole('table'))[0]).toEqual(['0–1 s', '137,862', '4.1 pp', '0.41 [—, 0.49]']);
  });


  it('shows an age bucket it has no label for as it is', async () => {
    answerTable('crypto_updown', 'q1_residual_by_age', (rows) => [...rows, { horizon: '15m', period: 'test', age_s: '(1000000000.0, inf]', n: 12, mean_abs_gap: 0.2, slope: 0.99, lo: 0.6, hi: 1.38 }]);
    const { user } = renderFairValue();
    const byAge = await findCard(BY_AGE);
    await within(byAge).findByText(AGE_15M);
    expect(tableRows(await openTable(user, byAge)).at(-1)).toEqual(['(1000000000.0, inf]', '12', '20.0 pp', '0.99 [0.60, 1.38]']);
  });


  it('says 5 min windows have no TRAIN period', async () => {
    renderFairValue('5m', 'train');
    const byAge = await findCard(BY_AGE);
    expect(await within(byAge).findByText('5 min markets have no TRAIN period — choose TEST.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The blend card
// -----------------------------------------------------------
//
// A logistic blend of market and fair value fitted on TRAIN,
// against the market in TEST, per horizon × window phase.
// -----------------------------------------------------------

describe('FairValueSection — the blend of market and fair value', () => {

  beforeEach(() => quietCharts());


  it('counts the horizon × phase cells where the blend beats the market', async () => {
    renderFairValue();
    const blend = await findCard(BLEND);
    expect(await within(blend).findByText(BLEND_TEST)).toBeInTheDocument();
    expect(within(blend).getByText('Δ log-loss: blend fitted on TRAIN − market · TEST · by window phase')).toBeInTheDocument();
    expect(within(blend).getByText(/^Blend — a logistic combination of market and fair value, its coefficients \(weights\) fitted on TRAIN/)).toBeInTheDocument();
  });


  it('lists the cells in horizon and phase order with both weights and the Δ in the table view', async () => {
    const { user } = renderFairValue();
    const blend = await findCard(BLEND);
    await within(blend).findByText(BLEND_TEST);
    const table = await openTable(user, blend);
    expect(tableHeaders(table)).toEqual(['Horizon · phase', 'n (TEST)', 'Market weight', 'FV weight', 'Δ vs market']);
    expect(tableRows(table)).toEqual([
      ['15 min · start', '99,301', '0.61', '0.41', '−0.0056 [−0.0073, −0.0039]'],
      ['15 min · middle', '133,461', '0.54', '0.50', '−0.0072 [−0.0087, −0.0057]'],
      ['15 min · end', '138,843', '0.54', '0.61', '−0.0089 [−0.0118, −0.0060]'],
      ['1 h · start', '22,963', '0.58', '0.46', '−0.0042 [−0.0065, −0.0021]'],
      ['1 d · end', '1,414', '0.80', '0.20', '−0.0054 [−0.0112, +0.0015]'],
    ]);
  });


  it('keeps to TEST whatever the period filter says', async () => {
    renderFairValue('1h', 'train');
    expect(await screen.findByText(BLEND_TEST)).toBeInTheDocument();
  });


  // The loader writes a fit that failed as an empty cell
  it('writes a dash for a weight the table leaves empty in the table view', async () => {
    answerTable('crypto_updown', 'q1_blend', (rows) => rows.map((row) => (row.horizon === '1d' ? { ...row, b_mkt: null, b_fv: null } : row)));
    const { user } = renderFairValue();
    const blend = await findCard(BLEND);
    await within(blend).findByText(BLEND_TEST);
    const table = await openTable(user, blend);
    expect(screen.queryByTestId('render-crashed')).toBeNull();
    expect(tableRows(table)[4]).toEqual(['1 d · end', '1,414', '—', '—', '−0.0054 [−0.0112, +0.0015]']);
  });


  it('leaves the clause out when the blend beats the market nowhere', async () => {
    answerTable('crypto_updown', 'q1_blend', (rows) => rows.filter((row) => row.horizon === '1d'));
    renderFairValue();
    expect(await screen.findByText('The blend beats the market in 0 of 1 horizon × phase cell (CI below 0).')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// Each card follows its own table: a spinner while it loads,
// its own QueryError with a retry when it fails.
// -----------------------------------------------------------

describe('FairValueSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds the calibration card\'s spinner while the root\'s table loads, the other cards drawn', async () => {
    given.hang('get', '/edges/crypto_updown/results/q1_calibration');
    renderFairValue();
    await screen.findByText(SCORES_TEST);
    expect(within(card(CALIBRATION)).getByRole('progressbar')).toBeInTheDocument();
    expect(within(card(SCORES)).queryByRole('progressbar')).toBeNull();
  });


  it('shows a failed scores read in its own card and recovers on its retry', async () => {
    given.error('get', '/edges/crypto_updown/results/q1_scores', 'internal server error', 500);
    const { user } = renderFairValue();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    const scores = card(SCORES);
    expect(within(scores).getByRole('alert')).toBeInTheDocument();
    expect(within(card(CALIBRATION)).queryByRole('alert')).toBeNull();
    given.json('get', '/edges/crypto_updown/results/q1_scores', RESULT_TABLES['crypto_updown/q1_scores']);
    await user.click(within(scores).getByRole('button', { name: 'Try again' }));
    expect(await within(scores).findByText(SCORES_TEST)).toBeInTheDocument();
  });


  it('shows a failed blend read in the blend card only', async () => {
    given.error('get', '/edges/crypto_updown/results/q1_blend', 'the query took too long — narrow the time window or the filters', 503);
    renderFairValue();
    await expectQueryError({ summary: SAYS.timeout, detail: 'the query took too long — narrow the time window or the filters' });
    expect(within(card(BLEND)).getByRole('alert')).toBeInTheDocument();
    expect(within(card(BY_AGE)).queryByRole('alert')).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contracts
// -----------------------------------------------------------
//
// The two tables the section reads itself, each failing into
// its own card.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/crypto_updown/results/q1_residual_by_age',
  fixture: RESULT_TABLES['crypto_updown/q1_residual_by_age'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderFairValue(); },
  chrome: () => card(BY_AGE),
  loaded: async () => { expect(await screen.findByText(AGE_15M)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(BY_AGE)).getByRole('progressbar'),
});


describeEndpointContract({
  path: '/edges/crypto_updown/results/q1_blend',
  fixture: RESULT_TABLES['crypto_updown/q1_blend'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderFairValue(); },
  chrome: () => card(BLEND),
  loaded: async () => { expect(await screen.findByText(BLEND_TEST)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(BLEND)).getByRole('progressbar'),
});
