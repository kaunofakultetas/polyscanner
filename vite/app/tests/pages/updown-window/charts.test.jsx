// -----------------------------------------------------------
//  [*] Tests — the up/down window page's two charts
//
//  What the window page plots, read from the props its two
//  line charts are handed (the chart component wrapped in a
//  spy that keeps rendering the real thing — jsdom draws no
//  SVG to read a series from) and from what a reader sees
//  around them: the legend, the takeaway above the plot, the
//  subtitle, the note and the table view behind "Table".
//
//  The probability chart: FV_cal against the market's last
//  price, every point at its seconds into the window on a
//  0–300 s axis (0–4 h for a four-hour window, then read as
//  h:mm), a 0–100% axis, the 50% line while unresolved and
//  the outcome line at 1 or 0 once resolved; the ambiguous
//  start's fair value dashed and named unreliable; the
//  takeaway's every reading of the latest point (Up cheap, Up
//  dear, too close to call, no price, a stale price, the
//  ambiguous warning, the outcome with the proxy's agreement).
//
//  The Binance chart: the price against the open level, its
//  move in bp as the takeaway (above, below, none without an
//  open), its symbol — the asset's when the window has no
//  parameters.
//
//  A window without points yet: both charts empty, no table
//  to switch to, no takeaway.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { panel } from '../../support/d/screen';
import { AFTER_END, chartOf, renderWindow, resolvedAs, windowLoaded, windowWith } from '../../support/d/window';
import LineChart from '@/components/Charts/LineChart/LineChart';


// The chart component, spied on with its real rendering kept
vi.mock('@/components/Charts/LineChart/LineChart', async (importOriginal) => {
  const actual = await importOriginal();
  return { default: vi.fn(actual.default) };
});

// The two chart cards
const PROBABILITY = 'Fair value and market price';
const BINANCE = 'Binance price and the open level';

// The window route as the double answers it
const WINDOW = '/updown/windows/:conditionId';


// Every test starts with a chart spy holding only its own
// calls, and the clock frozen where the fixtures are timed
beforeEach(() => {
  vi.mocked(LineChart).mockClear();
  freezeClock();
});







// -----------------------------------------------------------
// renderAnswered
// -----------------------------------------------------------
//
// Mounts the page with the window answered by an edited copy
// of the fixture, and waits for it to be drawn.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

async function renderAnswered(edit) {
  given.json('get', WINDOW, windowWith(edit));
  const rendered = renderWindow();
  await windowLoaded();
  return rendered;
}







// -----------------------------------------------------------
// takeaway
// -----------------------------------------------------------
//
// The line a chart card prints above its plot — the paragraph
// that opens the card's body, when there is one; the note is
// a paragraph too, but it comes after the plot. Null when the
// card says nothing.
//
// Used by:
//   - the takeaway tests
// -----------------------------------------------------------

function takeaway(title) {
  const first = panel(title).children[1].firstElementChild;
  return first?.tagName === 'P' ? first.textContent : null;
}







// -----------------------------------------------------------
// tableOf
// -----------------------------------------------------------
//
// Switches a chart card to its table view with "Table" and
// reads the table's rows, the header first, as the texts of
// their cells.
//
// Used by:
//   - the table view tests
// -----------------------------------------------------------

async function tableOf(user, title) {
  await user.click(within(panel(title)).getByRole('button', { name: 'Table' }));
  const table = screen.getByRole('table', { name: title });
  return within(table).getAllByRole('row').map((row) => [...row.children].map((cell) => cell.textContent));
}







// -----------------------------------------------------------
// The probability chart
// -----------------------------------------------------------
//
// Its series, axes, reference line and legend, and its table
// view.
// -----------------------------------------------------------

describe('Up/down window — the probability chart', () => {

  it("plots FV_cal and the market's last price at their seconds into the window, on a 0–300 s axis", async () => {
    renderWindow();
    await windowLoaded();

    const chart = chartOf('fv_cal');
    expect(chart.xKey).toBe('elapsed');
    expect(chart.xType).toBe('number');
    expect(chart.xDomain).toEqual([0, 300]);
    expect(chart.data.map((point) => [point.elapsed, point.fv_cal, point.p_last])).toEqual(
      f.updownWindow().series.map((point, i) => [i * 30, point.fv_cal, point.p_last]),
    );
    expect(chart.series).toEqual([
      { key: 'fv_cal', name: 'Binance fair value', colorIndex: 0, dashed: false },
      { key: 'p_last', name: 'Market price (last fill)', colorIndex: 1 },
    ]);
    expect(chart.curve).toBe('linear');
  });


  it('reads the x axis as minutes and seconds and the y axis as a 0–100% probability', async () => {
    renderWindow();
    await windowLoaded();

    const chart = chartOf('fv_cal');
    expect([0, 30, 125, 300, -3].map(chart.xFormat)).toEqual(['0:00', '0:30', '2:05', '5:00', '0:00']);
    expect(chart.yDomain).toEqual([0, 1]);
    expect(chart.yTicks).toEqual([0, 0.25, 0.5, 0.75, 1]);
    expect(chart.yFormat(0.25)).toBe('25%');
  });


  it('names both series in the legend, and draws the 50% line while the window is unresolved', async () => {
    renderWindow();
    await windowLoaded();

    const card = panel(PROBABILITY);
    expect(within(card).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Binance fair value', 'Market price (last fill)']);
    expect(chartOf('fv_cal').reference).toEqual({ y: 0.5, label: '50%' });
    expect(within(card).getByText('The probability of "Up" through the window · x — time since the start')).toBeInTheDocument();
  });


  it.each([
    ['Up', true, { y: 1, label: 'Outcome: Up' }],
    ['Down', false, { y: 0, label: 'Outcome: Down' }],
  ])('draws the outcome line for a window resolved %s, and says so in the subtitle', async (_, up, line) => {
    freezeClock(AFTER_END);
    await renderAnswered((body) => { body.outcome = resolvedAs(up); });

    expect(chartOf('fv_cal').reference).toEqual(line);
    expect(within(panel(PROBABILITY)).getByText('The probability of "Up" through the window · x — time since the start · line — outcome')).toBeInTheDocument();
  });


  it('dashes the fair value of an ambiguous window and names it unreliable', async () => {
    await renderAnswered((body) => { body.window.ambiguous = true; });

    expect(chartOf('fv_cal').series[0]).toEqual({ key: 'fv_cal', name: 'Binance fair value (unreliable)', colorIndex: 0, dashed: true });
    expect(within(panel(PROBABILITY)).getByText('Binance fair value (unreliable)')).toBeInTheDocument();
  });


  it('spreads a four-hour window over its 14,400 s and reads the axis as hours and minutes', async () => {
    await renderAnswered((body) => {
      Object.assign(body.window, { horizon: '4h', start: f.at(-5400), end: f.at(9000) });
      body.step = 10;
      body.series = body.series.map((point, i) => ({ ...point, t: f.at(-5400 + i * 1350), t_rem: 14400 - i * 1350 }));
    });

    const chart = chartOf('fv_cal');
    expect(chart.xDomain).toEqual([0, 14400]);
    expect(chart.data.map((point) => point.elapsed)).toEqual([0, 1350, 2700, 4050, 5400]);
    expect([0, 5400, 14400].map(chart.xFormat)).toEqual(['0:00', '1:30', '4:00']);
  });


  it('notes where the market price comes from and that it is no trade signal', async () => {
    renderWindow();
    await windowLoaded();

    expect(within(panel(PROBABILITY)).getByText('Market price — the last maker fill up to that moment (chain time); a forecast to watch, not an automatic trade: the gaps of stale quotes close within seconds.')).toBeInTheDocument();
  });


  it('lists every point in its table view: local time, seconds in, fair value, price, its age, the gap', async () => {
    const { user } = renderWindow();
    await windowLoaded();

    expect(await tableOf(user, PROBABILITY)).toEqual([
      ['Time', 'Since start', 'Fair value', 'Market', 'Fill age', 'Gap'],
      ['13:58:00', '0:00', '50¢', '—', '—', '—'],
      ['13:58:30', '0:30', '53.8¢', '53.3¢', '3 s', '+0.5 pp'],
      ['13:59:00', '1:00', '57.6¢', '56.6¢', '3 s', '+1.0 pp'],
      ['13:59:30', '1:30', '61.4¢', '59.9¢', '3 s', '+1.5 pp'],
      ['14:00:00', '2:00', '65.2¢', '63.2¢', '3 s', '+2.0 pp'],
    ]);
  });


  it('switches back from the table to the chart', async () => {
    const { user } = renderWindow();
    await windowLoaded();
    await tableOf(user, PROBABILITY);

    await user.click(within(panel(PROBABILITY)).getByRole('button', { name: 'Chart' }));

    expect(screen.queryByRole('table', { name: PROBABILITY })).toBeNull();
    expect(within(panel(PROBABILITY)).getAllByRole('listitem')).toHaveLength(2);
  });
});







// -----------------------------------------------------------
// The probability chart's takeaway
// -----------------------------------------------------------
//
// Every reading of the latest point, and the outcome after
// it.
// -----------------------------------------------------------

describe('Up/down window — what the probability chart says', () => {

  it('reads a fair value above the price as "Up" cheap', async () => {
    renderWindow();
    await windowLoaded();

    expect(takeaway(PROBABILITY)).toBe('Latest point: fair value 65.2¢, market 63.2¢ — the gap is +2.0 pp, so "Up" is cheap.');
  });


  it('reads a fair value below the price as "Up" dear', async () => {
    await renderAnswered((body) => { Object.assign(body.series[4], { p_last: 0.69, gap: -0.038 }); });

    expect(takeaway(PROBABILITY)).toBe('Latest point: fair value 65.2¢, market 69¢ — the gap is −3.8 pp, so "Up" is expensive.');
  });


  it('calls nothing when the gap is under one point', async () => {
    await renderAnswered((body) => { Object.assign(body.series[4], { p_last: 0.648, gap: 0.004 }); });

    expect(takeaway(PROBABILITY)).toBe('Latest point: fair value 65.2¢, market 64.8¢ — the gap is +0.4 pp.');
  });


  it('gives only the two values when the latest point has no gap', async () => {
    await renderAnswered((body) => { Object.assign(body.series[4], { p_last: null, age_s: null, gap: null }); });

    expect(takeaway(PROBABILITY)).toBe('Latest point: fair value 65.2¢, market —.');
  });


  it('says a gap over a stale price means nothing, with the price\'s age', async () => {
    await renderAnswered((body) => { body.series[4].age_s = 75; });

    expect(takeaway(PROBABILITY)).toBe('Latest point: fair value 65.2¢, market 63.2¢ — the gap is +2.0 pp, but the market price was 1 min 15 s old at that moment, so the gap means nothing.');
  });


  it('warns first that the start of an ambiguous window may be wrong', async () => {
    await renderAnswered((body) => { body.window.ambiguous = true; });

    expect(takeaway(PROBABILITY)).toBe('Ambiguous window start — the fair value may be computed from the wrong open. Latest point: fair value 65.2¢, market 63.2¢ — the gap is +2.0 pp, so "Up" is cheap.');
  });


  it.each([
    ['Up, the proxy agreeing', resolvedAs(true), 'Resolved: "Up". The Binance proxy agrees.'],
    ['Down, the proxy calling Up', resolvedAs(false, { proxyUp: true }), 'Resolved: "Down". The Binance proxy disagrees.'],
    ['Down, the proxy silent', resolvedAs(false, { proxyUp: null }), 'Resolved: "Down".'],
  ])('ends with the outcome of a window resolved %s', async (_, outcome, ending) => {
    freezeClock(AFTER_END);
    await renderAnswered((body) => { body.outcome = outcome; });

    expect(takeaway(PROBABILITY)).toBe(`Latest point: fair value 65.2¢, market 63.2¢ — the gap is +2.0 pp, so "Up" is cheap. ${ending}`);
  });
});







// -----------------------------------------------------------
// The Binance chart
// -----------------------------------------------------------
//
// The price against the open level, its takeaway, its
// subtitle and its table view.
// -----------------------------------------------------------

describe('Up/down window — the Binance chart', () => {

  it('plots the Binance price at its seconds into the window against the open level', async () => {
    renderWindow();
    await windowLoaded();

    const chart = chartOf('s');
    expect(chart.series).toEqual([{ key: 's', name: 'Binance price', colorIndex: 0 }]);
    expect(chart.data.map((point) => [point.elapsed, point.s])).toEqual(f.updownWindow().series.map((point, i) => [i * 30, point.s]));
    expect(chart.xDomain).toEqual([0, 300]);
    expect(chart.reference).toEqual({ y: 112390.2, label: 'Open' });
    expect(within(panel(BINANCE)).getByText('BTCUSDT · 1 s closes · line — S_open')).toBeInTheDocument();
  });


  it('reads its axis with two decimals for big prices and five for small ones', async () => {
    renderWindow();
    await windowLoaded();

    const chart = chartOf('s');
    expect(chart.yFormat(112390.234)).toBe('112,390.23');
    expect(chart.yFormat(0.2345678)).toBe('0.23457');
  });


  it('says how far above the open the price is, in bp', async () => {
    renderWindow();
    await windowLoaded();

    expect(takeaway(BINANCE)).toBe('The Binance price is above the open level: +5.3 bp — the direction the window is resolving in right now.');
  });


  it('says how far below the open a falling price is', async () => {
    await renderAnswered((body) => { body.series[4].s = 112350.0; });

    expect(takeaway(BINANCE)).toBe('The Binance price is below the open level: −3.6 bp — the direction the window is resolving in right now.');
  });


  it('draws no open line and says nothing without an open level', async () => {
    await renderAnswered((body) => { body.s_open = null; });

    expect(chartOf('s').reference).toBeUndefined();
    expect(takeaway(BINANCE)).toBeNull();
  });


  it('lists every Binance point in its table view: local time, price, σ', async () => {
    const { user } = renderWindow();
    await windowLoaded();

    expect(await tableOf(user, BINANCE)).toEqual([
      ['Time', 'Price', 'σ'],
      ['13:58:00', '112,390.2', '5.20e-5'],
      ['13:58:30', '112,405.2', '5.20e-5'],
      ['13:59:00', '112,420.2', '5.20e-5'],
      ['13:59:30', '112,435.2', '5.20e-5'],
      ['14:00:00', '112,450.2', '5.20e-5'],
    ]);
  });


  it("names the asset in the subtitle when the window has no parameters", async () => {
    await renderAnswered((body) => { body.params = null; });

    expect(within(panel(BINANCE)).getByText('BTC · 1 s closes · line — S_open')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// A window without points
// -----------------------------------------------------------
//
// Both cards empty — the window has not started yet.
// -----------------------------------------------------------

describe('Up/down window — before the first point', () => {

  it('shows both charts empty, with nothing to switch to and nothing to say', async () => {
    await renderAnswered((body) => { body.series = []; });

    const probability = panel(PROBABILITY);
    expect(within(probability).getByText('No points yet')).toBeInTheDocument();
    expect(within(probability).getByText('The path appears once the window starts.')).toBeInTheDocument();
    expect(within(probability).queryByRole('button', { name: 'Table' })).toBeNull();
    expect(takeaway(PROBABILITY)).toBeNull();

    const binance = panel(BINANCE);
    expect(within(binance).getByText('No Binance prices')).toBeInTheDocument();
    expect(within(binance).queryByRole('button', { name: 'Table' })).toBeNull();
    expect(takeaway(BINANCE)).toBeNull();
    expect(vi.mocked(LineChart)).not.toHaveBeenCalled();
  });
});
