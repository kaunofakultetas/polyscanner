// -----------------------------------------------------------
//  [*] Tests — Market page: the hourly candles (MarketCandles)
//
//  "Hourly candles" against the backend double (GET
//  /markets/{id}/candles?since=…), the chart library replaced
//  by the recording double (support/c/lightweight-charts) —
//  what the chart draws is the series data it is handed: the
//  first request (no start — the API's "All time" window),
//  the window the server settled on as the subtitle;
//  the candles and the volume bars in their own pane, at
//  local wall-clock times; the readout row — the newest
//  candle, the hovered one while the crosshair is on the
//  plot — and the legend; the presets (24 h, 7 d, 30 d, 90 d
//  two hours short of the limit, "All time") and the
//  custom start date (local midnight) as since parameters,
//  fixed at the moment they are picked, the presets released
//  by a date and back on "All time" when it is cleared;
//  the previous window kept on screen while the next loads;
//  the note (the price's unit, the viewer's zone, the
//  not-yet-final part of a window); the empty window (and the
//  7-day default before the market has stats), the spinner,
//  the red QueryError with its retry — a failed switch to
//  another window too, the previous window's candles gone;
//  and the table view.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect, vi } from 'vitest';
import { act, fireEvent, waitFor, within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { renderPage } from '../../support/render';
import { holdRequests } from '../../support/c/requests';
import { headersOf, rowsOf, section } from '../../support/c/reading';
import { lastChart, moveCrosshair, resetCharts } from '../../support/c/lightweight-charts';
import * as f from '../../support/backend/fixtures';
import MarketCandles from '@/systemPages/AdminPages/MarketDetail/MarketCandles/MarketCandles';

vi.mock('lightweight-charts', () => import('../../support/c/lightweight-charts'));

beforeEach(() => {
  resetCharts();
});


// The viewer's UTC offset on the fixture's last day (EET,
// after the October change) — what the chart shifts by
const VILNIUS_OFFSET_S = 2 * 3600;

// The newest fixture candle as the readout prints it
const NEWEST = ['2026-10-26 13:00', 'Open 40.8¢', 'High 41.7¢', 'Low 40.3¢', 'Close 41.1¢', 'VWAP 40.9¢', 'Volume $11.3K', 'Trades 129'];

// The note under the chart, without its not-final line
const NOTE = 'Prices of "Yes" (outcome 1), in cents; the volume counts maker trades only. Times are in your local time zone (Europe/Vilnius).';







// -----------------------------------------------------------
// renderCandles
// -----------------------------------------------------------
//
// Draws the card for one market document, the clock frozen
// at FIXTURE_NOW so the presets' starts are known.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderCandles(market = f.marketDetail(f.MARKET_OPEN)) {
  freezeClock();
  return renderPage(<MarketCandles market={market} />);
}







// -----------------------------------------------------------
// card
// -----------------------------------------------------------
//
// The "Hourly candles" section.
//
// Used by:
//   - the helpers below and every test
// -----------------------------------------------------------

const card = () => section('Hourly candles');







// -----------------------------------------------------------
// drawn
// -----------------------------------------------------------
//
// Waits for the readout of the fixture's newest candle — the
// candles are on the chart.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

const drawn = () => within(card()).findByText('40.8¢');







// -----------------------------------------------------------
// candlesWith
// -----------------------------------------------------------
//
// Answers the candles route with an edited copy of the
// fixture's series for the rest of the test.
//
// Used by:
//   - the time, note and empty-window tests
// -----------------------------------------------------------

function candlesWith(edit) {
  const body = f.candleSeries(f.MARKET_OPEN);
  edit(body);
  given.json('get', '/markets/:conditionId/candles', body);
}







// -----------------------------------------------------------
// preset
// -----------------------------------------------------------
//
// One window toggle ("Period"), by its label.
//
// Used by:
//   - the window tests
// -----------------------------------------------------------

const preset = (name) => within(within(card()).getByRole('group', { name: 'Period' })).getByRole('button', { name });







// -----------------------------------------------------------
// dateField
// -----------------------------------------------------------
//
// The custom start date ("From").
//
// Used by:
//   - the window tests
// -----------------------------------------------------------

const dateField = () => within(card()).getByLabelText('From');







// -----------------------------------------------------------
// readout
// -----------------------------------------------------------
//
// The row above the plot as text: the time, then each label
// with its value — an item is a label and a value, the row
// holds the time and the items.
//
// Used by:
//   - the readout, window and table-view tests
// -----------------------------------------------------------

const readout = () => [...within(card()).getByText('Open').parentElement.parentElement.children].map((part) => part.textContent);







// -----------------------------------------------------------
// candleSeries
// -----------------------------------------------------------
//
// The candle series the chart double was handed.
//
// Used by:
//   - the chart and window tests
// -----------------------------------------------------------

const candleSeries = () => lastChart().series.find((series) => series.type === 'Candlestick');







// -----------------------------------------------------------
// volumeSeries
// -----------------------------------------------------------
//
// The volume series the chart double was handed.
//
// Used by:
//   - the volume test
// -----------------------------------------------------------

const volumeSeries = () => lastChart().series.find((series) => series.type === 'Histogram');







// -----------------------------------------------------------
// chartTime
// -----------------------------------------------------------
//
// A candle's time as the chart takes it: UTC seconds shifted
// to the viewer's wall clock on the fixture's last day.
//
// Used by:
//   - the chart tests
// -----------------------------------------------------------

const chartTime = (iso) => Date.parse(iso) / 1000 + VILNIUS_OFFSET_S;







// -----------------------------------------------------------
// The chart
// -----------------------------------------------------------
//
// What the chart double is handed — the candles, the volume
// bars, their times — and the readout and legend above it.
// -----------------------------------------------------------

describe('MarketCandles — the chart', () => {

  it('asks for the API\'s own window first — no start — with "All time" pressed', async () => {
    const calls = given.capture('get', '/markets/:conditionId/candles', f.candleSeries(f.MARKET_OPEN));
    renderCandles();
    await drawn();
    expect(calls).toHaveLength(1);
    expect(calls[0].query).toEqual({});
    expect(preset('All time')).toHaveAttribute('aria-pressed', 'true');
    expect(preset('All time')).toHaveAttribute('title', 'From the first to the last trade (at most 90 d)');
  });


  it('subtitles the card with the window the server settled on, in the viewer\'s time', async () => {
    renderCandles();
    await drawn();
    expect(within(card()).getByText('2026-10-25 14:00 – 2026-10-26 14:00')).toBeInTheDocument();
  });


  it('hands the chart every candle, oldest first, at the viewer\'s wall-clock time', async () => {
    renderCandles();
    await drawn();
    const rows = candleSeries().data;
    const source = f.candleSeries(f.MARKET_OPEN).candles;
    expect(rows).toHaveLength(24);
    for (const i of [0, 23]) {
      const { time, open, high, low, close } = source[i];
      expect(rows[i]).toEqual({ time: chartTime(time), open, high, low, close });
    }
    expect(rows[0].time).toBe(chartTime('2026-10-25T12:00:00Z'));
    expect(rows.every((row, i) => i === 0 || row.time === rows[i - 1].time + 3600)).toBe(true);
  });


  it('draws the maker volume as bars in a pane of their own, tinted by the candle\'s direction', async () => {
    renderCandles();
    await drawn();
    expect(candleSeries().pane).toBe(0);
    expect(volumeSeries().pane).toBe(1);
    expect(lastChart().paneHeights[1]).toBe(86);
    const bars = volumeSeries().data;
    expect(bars.map((bar) => bar.value).slice(0, 3)).toEqual([4200, 4510, 4820]);
    // candle 0 closed down, candle 1 up
    expect(bars[0].color).not.toBe(bars[1].color);
    expect(bars[1].color).toBe(bars[2].color);
  });


  it('fits the time range to the candles each time they change', async () => {
    const { user } = renderCandles();
    await drawn();
    const before = lastChart().fits;
    expect(before).toBeGreaterThan(0);
    await user.click(preset('7 d'));
    await waitFor(() => expect(lastChart().fits).toBeGreaterThan(before));
  });


  it('reads out the newest candle above the plot, with the legend beside it', async () => {
    renderCandles();
    await drawn();
    expect(readout()).toEqual(NEWEST);
    for (const key of ['Rise', 'Fall', 'Volume (maker, USD)']) expect(within(card()).getByText(key)).toBeInTheDocument();
  });


  it('reads out the candle under the crosshair, and the newest again once it leaves the plot', async () => {
    renderCandles();
    await drawn();
    act(() => moveCrosshair(lastChart(), candleSeries().data[0].time));
    expect(readout()).toEqual(['2026-10-25 14:00', 'Open 38¢', 'High 38.6¢', 'Low 37.1¢', 'Close 37.6¢', 'VWAP 37.8¢', 'Volume $4.2K', 'Trades 60']);
    act(() => moveCrosshair(lastChart()));
    expect(readout()).toEqual(NEWEST);
  });


  it('keeps strictly increasing times through the autumn hour that happens twice', async () => {
    candlesWith((body) => {
      // 00:00 and 01:00 UTC on 25 October are both 03:xx in Vilnius
      body.candles = [
        { ...body.candles[0], time: '2026-10-25T00:00:00Z' },
        { ...body.candles[1], time: '2026-10-25T01:00:00Z' },
      ];
    });
    renderCandles();
    await within(card()).findByText('Open');
    const [first, second] = candleSeries().data;
    expect(first.time).toBe(Date.parse('2026-10-25T00:00:00Z') / 1000 + 3 * 3600);
    expect(second.time).toBe(first.time + 60);
  });


  it('removes the chart when the card goes away', async () => {
    const { unmount } = renderCandles();
    await drawn();
    const chart = lastChart();
    unmount();
    expect(chart.removed).toBe(true);
    expect(chart.crosshair.size).toBe(0);
  });
});







// -----------------------------------------------------------
// The window
// -----------------------------------------------------------
//
// A preset's start is fixed when it is picked; the custom
// date starts at the viewer's local midnight; a window that
// fails to load says so.
// -----------------------------------------------------------

describe('MarketCandles — the window', () => {

  it.each([
    ['24 h', '2026-10-25T12:00:00Z'],
    ['7 d', '2026-10-19T12:00:00Z'],
    ['30 d', '2026-09-26T12:00:00Z'],
    ['90 d', '2026-07-28T14:00:00Z'],
  ])('asks for "%s" back from the moment it is picked', async (label, since) => {
    const calls = given.capture('get', '/markets/:conditionId/candles', f.candleSeries(f.MARKET_OPEN));
    const { user } = renderCandles();
    await drawn();
    await user.click(preset(label));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ since }));
    expect(preset(label)).toHaveAttribute('aria-pressed', 'true');
    expect(preset('All time')).toHaveAttribute('aria-pressed', 'false');
  });


  it('goes back to the API\'s own window with "All time"', async () => {
    const calls = given.capture('get', '/markets/:conditionId/candles', f.candleSeries(f.MARKET_OPEN));
    const { user } = renderCandles();
    await drawn();
    await user.click(preset('7 d'));
    await waitFor(() => expect(calls).toHaveLength(2));
    await user.click(preset('All time'));
    await waitFor(() => expect(calls).toHaveLength(3));
    expect(calls[2].query).toEqual({});
  });


  it('starts a custom window at the chosen day\'s local midnight, releasing the presets', async () => {
    const calls = given.capture('get', '/markets/:conditionId/candles', f.candleSeries(f.MARKET_OPEN));
    renderCandles();
    await drawn();
    fireEvent.change(dateField(), { target: { value: '2026-10-01' } });
    // midnight in Vilnius on 1 October is 21:00 UTC the day before (summer time)
    await waitFor(() => expect(calls.at(-1).query).toEqual({ since: '2026-09-30T21:00:00Z' }));
    expect(dateField()).toHaveValue('2026-10-01');
    for (const label of ['24 h', '7 d', '30 d', '90 d', 'All time']) expect(preset(label)).toHaveAttribute('aria-pressed', 'false');
  });


  it('goes back to "All time" when the date is cleared', async () => {
    const calls = given.capture('get', '/markets/:conditionId/candles', f.candleSeries(f.MARKET_OPEN));
    renderCandles();
    await drawn();
    fireEvent.change(dateField(), { target: { value: '2026-10-01' } });
    await waitFor(() => expect(calls).toHaveLength(2));
    fireEvent.change(dateField(), { target: { value: '' } });
    await waitFor(() => expect(calls).toHaveLength(3));
    expect(calls[2].query).toEqual({});
    expect(preset('All time')).toHaveAttribute('aria-pressed', 'true');
  });


  it('clears the custom date when a preset is picked', async () => {
    const { user } = renderCandles();
    await drawn();
    fireEvent.change(dateField(), { target: { value: '2026-10-01' } });
    await user.click(preset('30 d'));
    expect(dateField()).toHaveValue('');
  });


  it('offers no start date after today', async () => {
    renderCandles();
    await drawn();
    expect(dateField()).toHaveAttribute('max', '2026-10-26');
  });


  it('hands the new window\'s candles to the chart in place of the old', async () => {
    candlesWith(() => {});
    const { user } = renderCandles();
    await drawn();
    const sets = candleSeries().sets;
    given.json('get', '/markets/:conditionId/candles', { ...f.candleSeries(f.MARKET_OPEN), candles: f.candleSeries(f.MARKET_OPEN).candles.slice(0, 2) });
    await user.click(preset('7 d'));
    await waitFor(() => expect(candleSeries().data).toHaveLength(2));
    expect(candleSeries().sets).toBeGreaterThan(sets);
  });


  it('keeps the previous window on screen while the next one loads', async () => {
    const { user } = renderCandles();
    await drawn();
    holdRequests('get', '/markets/:conditionId/candles');
    await user.click(preset('30 d'));
    await settle(150);
    expect(readout()).toEqual(NEWEST);
    expect(within(card()).getByText('2026-10-25 14:00 – 2026-10-26 14:00')).toBeInTheDocument();
    expect(within(card()).queryByRole('progressbar')).toBeNull();
  });


  it('says so when a switch to another window fails', async () => {
    const { user } = renderCandles();
    await drawn();
    given.error('get', '/markets/:conditionId/candles', 'internal server error', 500);
    await user.click(preset('7 d'));
    await settle(200);
    expect(within(card()).queryByText(SAYS.server)).not.toBeNull();
    // the previous window's candles and range are gone, and
    // nothing claims to be loading
    expect(within(card()).queryByText('40.8¢')).toBeNull();
    expect(within(card()).queryByText('2026-10-25 14:00 – 2026-10-26 14:00')).toBeNull();
    expect(within(card()).queryByText('Loading…')).toBeNull();
  });
});







// -----------------------------------------------------------
// The note, the empty window and failures
// -----------------------------------------------------------
//
// The note under the chart, an empty window (with and
// without stats), the first load, and a failed one.
// -----------------------------------------------------------

describe('MarketCandles — the note, the empty window and failures', () => {

  it('says what the price is, which candles count and in which zone the times are', async () => {
    renderCandles();
    await drawn();
    expect(within(card()).getByText(/^Prices of "Yes"/)).toHaveTextContent(new RegExp(`^${NOTE.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`));
  });


  it('says up to when the candles are final while part of the window is not materialized', async () => {
    candlesWith((body) => { body.complete = false; });
    renderCandles();
    await drawn();
    expect(within(card()).getByText(/^Part of the period is not materialized yet/)).toHaveTextContent(
      'Part of the period is not materialized yet: the candles are final up to 2026-10-26 13:00; later ones appear after the next refresh.',
    );
  });


  it('says no fills happened in an empty window, and offers no table', async () => {
    candlesWith((body) => { body.candles = []; });
    renderCandles();
    expect(await within(card()).findByText('No candles')).toBeInTheDocument();
    expect(within(card()).getByText('There were no trades in this period — pick another period.')).toBeInTheDocument();
    expect(within(card()).queryByRole('button', { name: 'Table' })).toBeNull();
  });


  it('explains the 7-day default of a market without stats, and how to reach older candles', async () => {
    candlesWith((body) => { body.candles = []; });
    renderCandles({ ...f.marketDetail(f.MARKET_OPEN), stats: null });
    expect(await within(card()).findByText('Until the market statistics are computed, the default period is the last 7 days. Pick an earlier start date ("From").')).toBeInTheDocument();
  });


  it('says "Loading…" and shows the spinner while the first window loads', async () => {
    given.hang('get', '/markets/:conditionId/candles');
    renderCandles();
    await settle(100);
    expect(within(card()).getByText('Loading…')).toBeInTheDocument();
    expect(within(card()).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows the red QueryError in the card, and "Try again" loads the candles', async () => {
    given.sequence('get', '/markets/:conditionId/candles', [
      { status: 400, body: { error: 'the window spans at most 90 days' } },
      { body: f.candleSeries(f.MARKET_OPEN) },
    ]);
    const { user } = renderCandles();
    await expectQueryError({ summary: SAYS.badRequest, detail: 'the window spans at most 90 days' });
    await user.click(within(card()).getByRole('button', { name: 'Try again' }));
    expect(await drawn()).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The table view
// -----------------------------------------------------------
//
// The accessible twin of the chart: every candle as a table
// row, one toggle away.
// -----------------------------------------------------------

describe('MarketCandles — the table view', () => {

  it('lists every candle newest first in the table view, and goes back to the chart', async () => {
    const { user } = renderCandles();
    await drawn();
    await user.click(within(card()).getByRole('button', { name: 'Table' }));
    const table = within(card()).getByRole('table', { name: 'Hourly candles' });
    expect(headersOf(table)).toEqual(['Hour', 'Open', 'High', 'Low', 'Close', 'VWAP', 'Volume', 'Trades']);
    const rows = rowsOf(table);
    expect(rows).toHaveLength(24);
    expect(rows[0]).toEqual(['2026-10-26 13:00', '40.8¢', '41.7¢', '40.3¢', '41.1¢', '40.9¢', '$11.3K', '129']);
    expect(rows[23]).toEqual(['2026-10-25 14:00', '38¢', '38.6¢', '37.1¢', '37.6¢', '37.8¢', '$4.2K', '60']);
    await user.click(within(card()).getByRole('button', { name: 'Chart' }));
    expect(within(card()).queryByRole('table')).toBeNull();
    expect(readout()).toEqual(NEWEST);
  });
});
