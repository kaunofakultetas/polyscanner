// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: BiasSection (Q3), the cheap
//  biases
//
//  The section against the backend double: window-to-window
//  momentum per horizon (P(Up | previous Up) − P(Up |
//  previous Down)) with the reading of the page's horizon —
//  a reversal, a continuation or nothing, and how much of it
//  the opening price leaves unpriced (or that there were no
//  prices); the last pre-window price against the outcome
//  per asset, pooled first, with its verdict (no bias, Up
//  over- or underpriced) and the 5 min TRAIN gap in prices;
//  the Up frequency by hour of day (ET) or weekday, counting
//  the cells whose CI excludes 50 % against what chance
//  gives; every value in the table views; the empty, loading
//  and failed cards; and the backend contracts of its four
//  tables (the weekday table read through its toggle).
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import BiasSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/BiasSection/BiasSection';


// The cards' titles
const MOMENTUM = 'Reversal between consecutive windows';
const OPEN_BIAS = 'Before the window: is "Up" overpriced?';
const CLOCK = 'Are there time-of-day effects?';

// The takeaways of the default setting
const MOMENTUM_15M = '15 min: −5.8 pp [−7.2, −4.5] — an "Up" window is more often followed by "Down", and vice versa; the opening price prices most of it in, −1.6 pp [−3.0, −0.1] stays unpriced.';
const OPEN_BIAS_15M = 'All assets pooled: mean pre-window price 50.1¢, realized "Up" frequency 49.9%, bias +0.3 pp [−0.6, +1.3] — no "Up" bias.';
const HOURS_15M = 'In 1 of 4 hours the CI excludes 50% — chance alone would give ~0.2; the study\'s verdict: no time-of-day or weekday effect survives multiple testing.';
const DAYS_15M = 'In 1 of 3 days the CI excludes 50% — chance alone would give ~0.2; the study\'s verdict: no time-of-day or weekday effect survives multiple testing.';







// -----------------------------------------------------------
// renderBias
// -----------------------------------------------------------
//
// The section with the page's filters, on the page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderBias(horizon = '15m', period = 'test') {
  return renderPage(<BiasSection filters={{ horizon, period }} />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// Momentum
// -----------------------------------------------------------
//
// Does a window's outcome predict the next one's — and does
// the opening price already price it?
// -----------------------------------------------------------

describe('BiasSection — momentum between neighbouring windows', () => {

  beforeEach(() => quietCharts());


  it('reads a 15 min reversal that the opening price mostly prices', async () => {
    renderBias();
    const momentum = await findCard(MOMENTUM);
    expect(await within(momentum).findByText(MOMENTUM_15M)).toBeInTheDocument();
    expect(within(momentum).getByText('P(Up | previous Up) − P(Up | previous Down), pp · TEST')).toBeInTheDocument();
    expect(within(momentum).getByText(/^A negative value — an "Up" window is more often followed by "Down", and vice versa; the effect is in the Binance price itself\./)).toBeInTheDocument();
  });


  it('lists each horizon\'s difference and its unpriced residual in horizon order — the difference rows only', async () => {
    const { user } = renderBias();
    const momentum = await findCard(MOMENTUM);
    await within(momentum).findByText(MOMENTUM_15M);
    const table = await openTable(user, momentum);
    expect(tableHeaders(table)).toEqual(['Horizon', 'Windows', 'Difference', 'Unpriced']);
    expect(tableRows(table)).toEqual([
      ['5 min', '95,382', '−0.7 pp [−1.8, +0.4]', '−0.5 pp [−1.8, +0.8]'],
      ['15 min', '37,989', '−5.8 pp [−7.2, −4.5]', '−1.6 pp [−3.0, −0.1]'],
      ['1 h', '9,613', '−3.8 pp [−6.3, −1.5]', '−0.2 pp [−3.6, +3.1]'],
    ]);
  });


  it('finds no relation for a horizon whose interval straddles 0', async () => {
    renderBias('5m');
    expect(await screen.findByText('5 min: −0.7 pp [−1.8, +0.4] — no significant link between consecutive windows.')).toBeInTheDocument();
  });


  it('says the opening price prices a reversal whose residual is not significant', async () => {
    renderBias('1h');
    expect(await screen.findByText('1 h: −3.8 pp [−6.3, −1.5] — an "Up" window is more often followed by "Down", and vice versa; the opening price prices it in (the unpriced part −0.2 pp [−3.6, +3.1] is not significant).')).toBeInTheDocument();
  });


  it('reads a continuation when the interval sits above 0', async () => {
    answerTable('crypto_updown', 'q3_momentum', (rows) => rows.map((row) => (row.horizon === '1h' && row.prev === 'diff' && row.period === 'test' ? { ...row, p_up: 0.031, lo: 0.012, hi: 0.052 } : row)));
    renderBias('1h');
    expect(await screen.findByText(/^1 h: \+3\.1 pp \[\+1\.2, \+5\.2\] — the direction tends to repeat; the opening price prices it in/)).toBeInTheDocument();
  });


  it('says it cannot tell how much is priced when the period had no prices', async () => {
    const { user } = renderBias('5m', 'train');
    const momentum = await findCard(MOMENTUM);
    expect(await within(momentum).findByText('5 min: −1.8 pp [−2.8, −0.7] — an "Up" window is more often followed by "Down", and vice versa; there are no prices for this period, so how much of it is priced in is unknown.')).toBeInTheDocument();
    expect(tableRows(await openTable(user, momentum))[0]).toEqual(['5 min', '45,678', '−1.8 pp [−2.8, −0.7]', '—']);
  });


  it('falls back to the 15 min reading for a horizon without momentum rows', async () => {
    renderBias('4h');
    expect(await screen.findByText(MOMENTUM_15M)).toBeInTheDocument();
  });


  it('says "No data" when the period has no difference rows', async () => {
    answerTable('crypto_updown', 'q3_momentum', (rows) => rows.filter((row) => row.prev !== 'diff'));
    renderBias();
    const momentum = await findCard(MOMENTUM);
    expect(await within(momentum).findByText('No data')).toBeInTheDocument();
    expect(within(momentum).queryByText(/^15 min:/)).toBeNull();
  });
});







// -----------------------------------------------------------
// The pre-window bias
// -----------------------------------------------------------
//
// The last price before the window against how it resolved,
// per asset, the pooled row first.
// -----------------------------------------------------------

describe('BiasSection — is "Up" overpriced before the window', () => {

  beforeEach(() => quietCharts());


  it('reads the pooled row: the mean pre-window price, the Up frequency and no bias', async () => {
    renderBias();
    const openBias = await findCard(OPEN_BIAS);
    expect(await within(openBias).findByText(OPEN_BIAS_15M)).toBeInTheDocument();
    expect(within(openBias).getByText('Last pre-window price − realized "Up" frequency, pp · 15 min · TEST')).toBeInTheDocument();
  });


  it('lists the pooled row first, then the assets alphabetically, in the table view', async () => {
    const { user } = renderBias();
    const openBias = await findCard(OPEN_BIAS);
    await within(openBias).findByText(OPEN_BIAS_15M);
    const table = await openTable(user, openBias);
    expect(tableHeaders(table)).toEqual(['Asset', 'Windows', 'P(Up)', 'With price', 'Bias']);
    expect(tableRows(table)).toEqual([
      ['All', '37,992', '49.9%', '28,730', '+0.3 pp [−0.6, +1.3]'],
      ['BTC', '7,107', '50.7%', '7,092', '−0.9 pp [−2.0, +0.2]'],
      ['ETH', '7,107', '50.1%', '7,079', '+0.2 pp [−0.9, +1.2]'],
    ]);
  });


  it('says Up is overpriced or underpriced when the interval leaves 0', async () => {
    answerTable('crypto_updown', 'q3_open_bias', (rows) => rows.map((row) => (row.asset === 'ALL' && row.horizon === '15m' ? { ...row, bias: 0.012, bias_lo: 0.004, bias_hi: 0.02 } : row)));
    renderBias();
    expect(await screen.findByText(/— "Up" is overpriced\.$/)).toBeInTheDocument();
  });


  it('says Up is underpriced for an interval below 0', async () => {
    answerTable('crypto_updown', 'q3_open_bias', (rows) => rows.map((row) => (row.asset === 'ALL' && row.horizon === '15m' ? { ...row, bias: -0.012, bias_lo: -0.02, bias_hi: -0.004 } : row)));
    renderBias();
    expect(await screen.findByText(/bias −1\.2 pp \[−2\.0, −0\.4\] — "Up" is underpriced\.$/)).toBeInTheDocument();
  });


  it('says 5 min TRAIN had no prices — and still quotes the Up frequency', async () => {
    renderBias('5m', 'train');
    const openBias = await findCard(OPEN_BIAS);
    expect(await within(openBias).findByText('No pre-window prices')).toBeInTheDocument();
    expect(within(openBias).getByText('5 min markets only started trading on 2026-02-12, so they have no prices in TRAIN — choose TEST.')).toBeInTheDocument();
    expect(within(openBias).getByText('No pre-window prices for this period; realized "Up" frequency 50.5% [49.8%, 51.0%].')).toBeInTheDocument();
  });


  it('lists an asset without prices with a dash among those with them', async () => {
    answerTable('crypto_updown', 'q3_open_bias', (rows) => [...rows, { horizon: '15m', asset: 'ZEC', period: 'test', n: 400, p_up: 0.49, p_up_lo: 0.44, p_up_hi: 0.54, n_open: 0, mean_p_open: null, bias: null, bias_lo: null, bias_hi: null }]);
    const { user } = renderBias();
    const openBias = await findCard(OPEN_BIAS);
    await within(openBias).findByText(OPEN_BIAS_15M);
    expect(tableRows(await openTable(user, openBias)).at(-1)).toEqual(['ZEC', '400', '49.0%', '0', '—']);
  });
});







// -----------------------------------------------------------
// Clock effects
// -----------------------------------------------------------
//
// The Up frequency by hour of day (ET) or weekday, and how
// many cells exclude 50 % against chance.
// -----------------------------------------------------------

describe('BiasSection — clock effects', () => {

  beforeEach(() => quietCharts());


  it('counts the hours whose interval excludes 50 % against what chance alone gives', async () => {
    renderBias();
    const clock = await findCard(CLOCK);
    expect(await within(clock).findByText(HOURS_15M)).toBeInTheDocument();
    expect(within(clock).getByText('"Up" frequency by hour (ET) · 15 min · TEST · 95% CI band')).toBeInTheDocument();
    expect(within(clock).getByText(/^Hours in New York time \(ET\), as in the markets' windows\./)).toBeInTheDocument();
  });


  it('lists each hour, zero-padded, with its windows and Up frequency in the table view', async () => {
    const { user } = renderBias();
    const clock = await findCard(CLOCK);
    await within(clock).findByText(HOURS_15M);
    const table = await openTable(user, clock);
    expect(tableHeaders(table)).toEqual(['Hour (ET)', 'Windows', '"Up" frequency']);
    expect(tableRows(table)).toEqual([
      ['00', '1,580', '48.5% [44.3%, 52.8%]'],
      ['06', '1,580', '46.4% [42.8%, 50.3%]'],
      ['15', '1,583', '53.3% [49.5%, 57.2%]'],
      ['23', '1,580', '45.7% [41.4%, 49.4%]'],
    ]);
  });


  it('orders the hours whatever order the table sends them in', async () => {
    answerTable('crypto_updown', 'q3_hour', (rows) => [...rows].reverse());
    const { user } = renderBias();
    const clock = await findCard(CLOCK);
    await within(clock).findByText(HOURS_15M);
    expect(tableRows(await openTable(user, clock)).map(([hour]) => hour)).toEqual(['00', '06', '15', '23']);
  });


  it('switches to the weekdays, Monday first', async () => {
    const { user } = renderBias();
    const clock = await findCard(CLOCK);
    await within(clock).findByText(HOURS_15M);
    await user.click(within(clock).getByRole('button', { name: 'Weekday' }));
    expect(within(clock).getByText(DAYS_15M)).toBeInTheDocument();
    expect(within(clock).getByText('"Up" frequency by weekday · 15 min · TEST · 95% CI band')).toBeInTheDocument();
    const table = await openTable(user, clock);
    expect(tableHeaders(table)).toEqual(['Day', 'Windows', '"Up" frequency']);
    expect(tableRows(table)).toEqual([
      ['Mon', '5,664', '50.2% [48.2%, 52.2%]'],
      ['Thu', '4,992', '47.2% [45.4%, 49.3%]'],
      ['Sun', '5,648', '50.2% [48.2%, 52.2%]'],
    ]);
  });


  it('shows a weekday number it has no name for as it is', async () => {
    answerTable('crypto_updown', 'q3_dow', (rows) => [...rows, { ...rows[0], dow: 7, n: 12 }]);
    const { user } = renderBias();
    const clock = await findCard(CLOCK);
    await within(clock).findByText(HOURS_15M);
    await user.click(within(clock).getByRole('button', { name: 'Weekday' }));
    expect(tableRows(await openTable(user, clock)).at(-1)[0]).toBe('7');
  });


  it('follows the period: TRAIN reads its own hours', async () => {
    renderBias('15m', 'train');
    expect(await screen.findByText(/^In 0 of 1 hour the CI excludes 50% — chance alone would give ~0\.1;/)).toBeInTheDocument();
  });


  it('says which horizons the clock effects cover when the page\'s horizon is not one of them', async () => {
    renderBias('4h');
    const clock = await findCard(CLOCK);
    expect(await within(clock).findByText('No data for this horizon')).toBeInTheDocument();
    expect(within(clock).getByText('Time-of-day effects were computed for the 5 min, 15 min and 1 h markets.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// Each card follows its own table — the clock card the one
// its toggle shows.
// -----------------------------------------------------------

describe('BiasSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds the clock card\'s spinner while the hour table loads, the others drawn', async () => {
    given.hang('get', '/edges/crypto_updown/results/q3_hour');
    renderBias();
    await screen.findByText(MOMENTUM_15M);
    expect(within(card(CLOCK)).getByRole('progressbar')).toBeInTheDocument();
    expect(within(card(OPEN_BIAS)).queryByRole('progressbar')).toBeNull();
  });


  it('shows a failed weekday read only once the weekday view is on', async () => {
    given.error('get', '/edges/crypto_updown/results/q3_dow', 'internal server error', 500);
    const { user } = renderBias();
    const clock = await findCard(CLOCK);
    await within(clock).findByText(HOURS_15M);
    expect(screen.queryByText(SAYS.server)).toBeNull();
    await user.click(within(clock).getByRole('button', { name: 'Weekday' }));
    expect(within(clock).getByRole('alert')).toHaveTextContent(SAYS.server);
  });


  it('shows a failed momentum read in its own card', async () => {
    given.error('get', '/edges/crypto_updown/results/q3_momentum', 'internal server error', 500);
    renderBias();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(MOMENTUM)).getByRole('alert')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// biasContract
// -----------------------------------------------------------
//
// The backend contract of one of the section's tables: its
// failure is the QueryError of the card it feeds, its
// loading that card's spinner, its data the takeaway the
// test names. `render` mounts the section (and switches a
// view on when the table is read only there).
//
// Used by:
//   - the backend contracts (below)
// -----------------------------------------------------------

function biasContract(name, title, landed, render = () => { quietCharts(); renderBias(); }) {
  describeEndpointContract({
    path: `/edges/crypto_updown/results/${name}`,
    fixture: RESULT_TABLES[`crypto_updown/${name}`],
    route: '/edges/crypto-updown',
    render,
    chrome: () => card(title),
    loaded: async () => { expect(await screen.findByText(landed)).toBeInTheDocument(); },
    failed: expectQueryError,
    loading: () => within(card(title)).getByRole('progressbar'),
  });
}







// -----------------------------------------------------------
// Backend contracts
// -----------------------------------------------------------
//
// Each table fails into its card's QueryError; the weekday
// table is read with its view switched on.
// -----------------------------------------------------------

biasContract('q3_momentum', MOMENTUM, MOMENTUM_15M);


biasContract('q3_open_bias', OPEN_BIAS, OPEN_BIAS_15M);


biasContract('q3_hour', CLOCK, HOURS_15M);


biasContract('q3_dow', CLOCK, DAYS_15M, async () => {
  quietCharts();
  const { user } = renderBias();
  await user.click(await screen.findByRole('button', { name: 'Weekday' }));
});
