// -----------------------------------------------------------
//  [*] Tests — the live up/down window page
//  (/edges/crypto-updown/window/:conditionId)
//
//  One crypto up/down window against GET
//  /updown/windows/{condition_id}, the clock frozen where the
//  fixtures are timed: the BTC five-minute window of the
//  fixtures, open with three minutes left — its heading with
//  the local start and end times (Europe/Vilnius) and the tab
//  titled the same, the breadcrumb back to the edges, the
//  state chip and the 5 s refresh stamp; the five tiles (fair
//  value, market price with its age, the gap, the Binance
//  move, the outcome); the details list (the market and
//  creator ids with their links, creation, identification,
//  the pricing parameters, open level, points, resolution,
//  the Binance proxy).
//
//  Then every state the window can be in: ended and waiting,
//  resolved Up or Down with the proxy agreeing, disagreeing
//  or silent; an ambiguous start; a stale market price; no
//  fills; a window that cannot be priced (params null); one
//  the identification could not place (headed just
//  "Unknown"); an id that is not a condition id (no
//  request at all), one in capitals (asked lowercased), the
//  404 "no up/down window"; the loading filler, a failure and
//  its retry, a failed re-read that keeps the window.
//
//  And the schedule: re-read every 5 s while open, every 60 s
//  once ended, never once resolved — a switch of schedule
//  re-arms the timer without an extra read.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, within, waitFor } from '@testing-library/react';
import { given, apiError } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { advance, pollingClock, tile } from '../../support/d/screen';
import { AFTER_END, detail, renderWindow, resolvedAs, windowLoaded, windowWith } from '../../support/d/window';


// The fixtures' window as the page titles it
const TITLE = 'BTC · 5 min · 13:58–14:03';

// The window route as the double answers it
const WINDOW = '/updown/windows/:conditionId';


// Every test starts with the clock frozen where the
// fixtures are timed — the window open, three minutes left
beforeEach(() => {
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
//   - the state tests
// -----------------------------------------------------------

async function renderAnswered(edit) {
  given.json('get', WINDOW, windowWith(edit));
  const rendered = renderWindow();
  await windowLoaded();
  return rendered;
}







// -----------------------------------------------------------
// heading
// -----------------------------------------------------------
//
// The page's h1 — the window's title.
//
// Used by:
//   - the heading tests
// -----------------------------------------------------------

const heading = () => screen.getByRole('heading', { level: 1 });







// -----------------------------------------------------------
// The open window
// -----------------------------------------------------------
//
// The fixtures' BTC window, three minutes before its end:
// heading, stamp, tiles and details.
// -----------------------------------------------------------

describe('Up/down window — the open window of the fixtures', () => {

  it('titles the window by its asset, horizon and local start and end, and names the tab the same', async () => {
    renderWindow();
    await windowLoaded();

    expect(heading()).toHaveTextContent(TITLE);
    expect(screen.getByText('Crypto Up/Down window · 2026-10-26 13:58 – 2026-10-26 14:03')).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe(`${TITLE} · Polyscanner`));
  });


  it('leads back to the edges and to the crypto up/down live list', async () => {
    renderWindow();
    await windowLoaded();

    const trail = screen.getByRole('navigation', { name: 'Breadcrumb' });
    expect(within(trail).getByRole('link', { name: 'Edges' })).toHaveAttribute('href', '/edges');
    expect(within(trail).getByRole('link', { name: 'Crypto Up/Down' })).toHaveAttribute('href', '/edges/crypto-updown#live');
    expect(within(trail).getByText('Window')).toBeInTheDocument();
  });


  it('says "In progress" and that it refreshes every 5 s', async () => {
    renderWindow();
    await windowLoaded();

    expect(screen.getByText('In progress')).toBeInTheDocument();
    expect(screen.getByText('Updated 14:00:00')).toBeInTheDocument();
    expect(screen.getByText('· every 5 s')).toBeInTheDocument();
  });


  it('shows the latest fair value, the market price with its age, the gap, the Binance move and no outcome yet', async () => {
    renderWindow();
    await windowLoaded();

    expect(tile('Fair value')).toMatchObject({ value: '65.2¢', sub: 'Binance FV_cal, the probability of "Up"', status: null });
    expect(tile('Market price')).toMatchObject({ value: '63.2¢', sub: 'Last maker fill just now', status: null });
    expect(tile('Gap')).toMatchObject({ value: '+2.0 pp', sub: 'Fair value − market; positive — "Up" is cheap' });
    expect(tile('Binance move')).toMatchObject({ value: '+5.3 bp', sub: 'Since the window opened' });
    expect(tile('Result')).toMatchObject({ value: '—', sub: 'Awaiting resolution' });
  });


  it('lists the window\'s details: ids, creation, identification, parameters, open level, points, no resolution yet', async () => {
    renderWindow();
    await windowLoaded();

    expect(detail('Market')).toBe('0xc3c3…c3c3');
    expect(detail('Creator')).toBe('0x9e9e…9e9e');
    expect(detail('Created')).toBe('2026-10-25 14:04:00 · block 96,370,410');
    expect(detail('Identification')).toBe('creator registry · confidence 99.80%');
    expect(detail('Parameters')).toBe('BTCUSDT · σ rv1h · k 1 · ε 0.01 · noise 0.8 bp');
    expect(detail('Open level S_open')).toBe('112,390.2');
    expect(detail('Points')).toBe('5 · every 30 s · maker fills in the window: 412');
    expect(detail('Resolution')).toBe('Not resolved yet');
    expect(detail('Binance proxy')).toBe('—');
  });


  it('links the market to its page and the creator to Polygonscan', async () => {
    renderWindow();
    await windowLoaded();

    const details = screen.getByRole('heading', { level: 2, name: 'Window details' }).closest('section');
    expect(within(details).getByRole('link', { name: '0xc3c3…c3c3' })).toHaveAttribute('href', `/markets/${f.MARKET_UPDOWN}`);
    expect(within(details).getByRole('link', { name: 'Open in Polygonscan' })).toHaveAttribute('href', `https://polygonscan.com/address/0x${'9e'.repeat(20)}`);
  });


  it('shows a dash for a window without a known creator', async () => {
    await renderAnswered((body) => { body.window.creator = null; });

    expect(detail('Creator')).toBe('—');
    expect(screen.queryByRole('link', { name: 'Open in Polygonscan' })).toBeNull();
  });


  it('names an identification method it has no words for as sent, its confidence in whole percent', async () => {
    await renderAnswered((body) => { Object.assign(body.window, { method: 'oracle', confidence: 0.7 }); });

    expect(detail('Identification')).toBe('oracle · confidence 70%');
  });
});







// -----------------------------------------------------------
// Ended and resolved
// -----------------------------------------------------------
//
// After the end: waiting for the chain, then resolved Up or
// Down with the proxy's verdict.
// -----------------------------------------------------------

describe('Up/down window — ended and resolved', () => {

  it('says "Ended — awaiting resolution" and refreshes every minute once the window is over', async () => {
    freezeClock(AFTER_END);
    renderWindow();
    await windowLoaded();

    expect(screen.getByText('Ended — awaiting resolution')).toBeInTheDocument();
    expect(await screen.findByText('· every 60 s')).toBeInTheDocument();
    expect(tile('Result')).toMatchObject({ value: '—', sub: 'Awaiting resolution' });
  });


  it('shows a window resolved Up with the proxy agreeing — chip, tile and details — and no refresh stamp', async () => {
    freezeClock(AFTER_END);
    await renderAnswered((body) => { body.outcome = resolvedAs(true); });

    expect(screen.getByText('Resolved: Up')).toBeInTheDocument();
    expect(tile('Result')).toMatchObject({ value: 'Up', sub: 'Resolved on chain' });
    expect(detail('Resolution')).toBe('Up · 2026-10-26 14:04');
    expect(detail('Binance proxy')).toBe('Up · move 5.34 bp · agrees');
    await waitFor(() => expect(screen.queryByText(/^Updated/)).toBeNull());
  });


  it('shows a window resolved Down that the Binance proxy called Up — the disagreement in the tile and details', async () => {
    freezeClock(AFTER_END);
    await renderAnswered((body) => { body.outcome = resolvedAs(false, { proxyUp: true, moveBp: 2.1 }); });

    expect(screen.getByText('Resolved: Down')).toBeInTheDocument();
    expect(tile('Result')).toMatchObject({ value: 'Down', sub: 'The Binance proxy disagrees' });
    expect(detail('Resolution')).toBe('Down · 2026-10-26 14:04');
    expect(detail('Binance proxy')).toBe('Up · move 2.1 bp · disagrees');
  });


  it('says "Resolved on chain" when the proxy had no verdict, and a dash for the proxy', async () => {
    freezeClock(AFTER_END);
    await renderAnswered((body) => { body.outcome = resolvedAs(false, { proxyUp: null }); });

    expect(tile('Result')).toMatchObject({ value: 'Down', sub: 'Resolved on chain' });
    expect(detail('Binance proxy')).toBe('—');
  });


  it("shows the proxy's verdict alone while the chain has not resolved the window", async () => {
    freezeClock(AFTER_END);
    await renderAnswered((body) => { Object.assign(body.outcome, { proxy_up: false, proxy_move_bp: -3.25 }); });

    expect(detail('Binance proxy')).toBe('Down · move -3.25 bp');
    expect(detail('Resolution')).toBe('Not resolved yet');
  });
});







// -----------------------------------------------------------
// Windows that need a caveat
// -----------------------------------------------------------
//
// An ambiguous start, a stale market price, no fills, a
// missing latest fair value.
// -----------------------------------------------------------

describe('Up/down window — an ambiguous start, a stale price, no fills', () => {

  it('flags an ambiguous start in the heading and calls the fair value and the gap unreliable', async () => {
    await renderAnswered((body) => { Object.assign(body.window, { ambiguous: true, confidence: 0.4 }); });

    const flag = screen.getByText('Ambiguous start');
    expect(flag).toHaveAttribute('title', expect.stringMatching(/^The market was created in a burst after a creation outage/));
    expect(tile('Fair value').sub).toBe('Unreliable — ambiguous start');
    expect(tile('Gap').sub).toBe('Unreliable — ambiguous start');
    expect(detail('Identification')).toBe('creator registry · confidence 40% · ambiguous start');
  });


  it('marks a market price older than 10 s "Stale" and calls the gap unreliable with the age', async () => {
    await renderAnswered((body) => { body.series[4].age_s = 42; });

    expect(tile('Market price')).toMatchObject({ value: '63.2¢', sub: 'Last maker fill 42 s ago', status: 'Stale' });
    expect(tile('Gap')).toMatchObject({ value: '+2.0 pp', sub: 'Unreliable — the market price is 42 s old' });
  });


  it('keeps a price exactly 10 s old fresh', async () => {
    await renderAnswered((body) => { body.series[4].age_s = 10; });

    expect(tile('Market price').status).toBeNull();
    expect(tile('Gap').sub).toBe('Fair value − market; positive — "Up" is cheap');
  });


  it('says "No fills in the window" and shows no gap while the window has had no fills', async () => {
    await renderAnswered((body) => {
      body.fills = 0;
      for (const point of body.series) Object.assign(point, { p_last: null, age_s: null, gap: null });
    });

    expect(tile('Market price')).toMatchObject({ value: '—', sub: 'No fills in the window' });
    expect(tile('Gap').value).toBe('—');
    expect(detail('Points')).toBe('5 · every 30 s · maker fills in the window: 0');
  });


  it('reads the fair value of the latest point that has one', async () => {
    await renderAnswered((body) => { body.series[4].fv_cal = null; });

    expect(tile('Fair value').value).toBe('61.4¢');
  });
});







// -----------------------------------------------------------
// Windows that cannot be priced
// -----------------------------------------------------------
//
// No fair-value model for the horizon (the hourly and daily
// series are identified, not priced), or a window the
// identification could not place.
// -----------------------------------------------------------

describe('Up/down window — windows that cannot be priced', () => {

  it('says a window of a horizon without a fair-value model cannot be priced, with dashes and empty charts', async () => {
    given.json('get', WINDOW, {
      ...f.updownWindow(),
      window: { ...f.updownWindow().window, horizon: '1h', end: f.at(3480) },
      params: null, s_open: null, step: 1, fills: 0, series: [],
    });
    renderWindow();
    await windowLoaded();

    expect(heading()).toHaveTextContent('BTC · 1 h · 13:58–14:58');
    expect(detail('Parameters')).toBe('Not priced — the fair value covers the 5 min, 15 min and 4 h windows, not 1 h ones');
    expect(detail('Open level S_open')).toBe('—');
    expect(detail('Points')).toBe('0 · every 1 s · maker fills in the window: 0');
    for (const label of ['Fair value', 'Market price', 'Gap', 'Binance move', 'Result']) {
      expect(tile(label).value).toBe('—');
    }
    expect(screen.getByText('No points yet')).toBeInTheDocument();
    expect(screen.getByText('No Binance prices')).toBeInTheDocument();
  });


  // horizonLabel() hands a null horizon back as it got it,
  // so the heading leaves out the horizon and the times the
  // identification could not place
  it('titles a window the identification could not place without printing "null"', async () => {
    given.json('get', WINDOW, {
      ...f.updownWindow(),
      window: { ...f.updownWindow().window, asset: null, horizon: null, start: null, end: null, method: 'unknown', confidence: 0 },
      params: null, s_open: null, step: 1, fills: 0, series: [],
    });
    renderWindow();
    await windowLoaded();

    expect(heading().textContent).toBe('Unknown');
    await waitFor(() => expect(document.title).toBe('Unknown · Polyscanner'));
    expect(detail('Parameters')).toBe('The window is not priced (unknown asset or start)');
  });
});







// -----------------------------------------------------------
// The condition id in the URL
// -----------------------------------------------------------
//
// Ids that are no condition id, one in capitals, and ids the
// API knows no window for.
// -----------------------------------------------------------

describe('Up/down window — the condition id in the URL', () => {

  it.each([
    ['a short id', '0x1234'],
    ['text', 'not-a-window'],
    ['an address', f.WALLET_SHARP],
  ])('says "Invalid market identifier" for %s, asks nothing, and keeps the breadcrumb', async (_, id) => {
    const calls = given.capture('get', WINDOW, f.updownWindow());
    renderWindow(id);

    expect(await screen.findByText('Invalid market identifier')).toBeInTheDocument();
    expect(screen.getByText('A market condition id must be "0x" followed by 64 hexadecimal characters.')).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Breadcrumb' })).toBeInTheDocument();
    await new Promise((resolve) => { setTimeout(resolve, 50); });
    expect(calls).toHaveLength(0);
  });


  it('asks for an id written in capitals in lowercase', async () => {
    const calls = given.capture('get', WINDOW, f.updownWindow());
    renderWindow(f.MARKET_UPDOWN.toUpperCase().replace('0X', '0x'));
    await windowLoaded();

    expect(calls.map((call) => call.params.conditionId)).toEqual([f.MARKET_UPDOWN]);
  });


  it('says "Window not found" for a condition id that is not an up/down window', async () => {
    renderWindow(f.MARKET_UNKNOWN);

    expect(await screen.findByText('Window not found')).toBeInTheDocument();
    expect(screen.getByText('This condition id is not among the identified Up/Down windows.')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
  });


  it('says "Window not found" for the open market of the fixtures — a market, but not a window', async () => {
    renderWindow(f.MARKET_OPEN);

    expect(await screen.findByText('Window not found')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// The loading filler, a failed read and its retry, a failed
// or a 404 re-read.
// -----------------------------------------------------------

describe('Up/down window — loading and failures', () => {

  it('says "Loading the window…" under the breadcrumb while the window is on its way', async () => {
    given.hang('get', WINDOW);
    renderWindow();

    expect(await screen.findByText('Loading the window…')).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Breadcrumb' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
  });


  it("shows the red alert with the backend's sentence when the window cannot be read, and draws it on retry", async () => {
    pollingClock();
    given.sequence('get', WINDOW, [
      { status: 503, body: apiError('the query took too long — narrow the time window or the filters') },
      { body: f.updownWindow() },
    ]);
    const { user } = renderWindow();

    expect(await screen.findByText('The query took too long')).toBeInTheDocument();
    expect(screen.getByText('the query took too long — narrow the time window or the filters')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Try again' }));

    await windowLoaded();
    expect(heading()).toHaveTextContent(TITLE);
    expect(screen.queryByText('The query took too long')).toBeNull();
  });


  it('keeps the window through a failed re-read, with the alert over the tiles, until a good one clears it', async () => {
    pollingClock();
    given.sequence('get', WINDOW, [
      { body: f.updownWindow() },
      { status: 500, body: apiError('internal server error') },
      { body: f.updownWindow() },
    ]);
    renderWindow();
    await windowLoaded();

    await advance(5000);
    expect(await screen.findByText('Server error')).toBeInTheDocument();
    expect(heading()).toHaveTextContent(TITLE);
    expect(tile('Fair value').value).toBe('65.2¢');

    await advance(5000);
    await waitFor(() => expect(screen.queryByText('Server error')).toBeNull());
  });


  it('turns into "Window not found" when a re-read answers that the window is gone', async () => {
    pollingClock();
    given.sequence('get', WINDOW, [
      { body: f.updownWindow() },
      { status: 404, body: apiError(`no up/down window ${f.MARKET_UPDOWN}`) },
    ]);
    renderWindow();
    await windowLoaded();

    await advance(5000);

    expect(await screen.findByText('Window not found')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The schedule
// -----------------------------------------------------------
//
// Fake intervals; the clock moves with them.
// -----------------------------------------------------------

describe('Up/down window — the re-read schedule', () => {

  it('re-reads an open window every 5 s, the stamp moving with each answer', async () => {
    pollingClock();
    const calls = given.capture('get', WINDOW, f.updownWindow());
    renderWindow();
    await windowLoaded();
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    expect(screen.getByText('Updated 14:00:00')).toBeInTheDocument();

    await advance(5000);
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(await screen.findByText('Updated 14:00:05')).toBeInTheDocument();
    await advance(5000);
    await vi.waitFor(() => expect(calls).toHaveLength(3));
  });


  it('slows to a minute once the window has ended, and says so', async () => {
    pollingClock();
    const calls = given.capture('get', WINDOW, f.updownWindow());
    renderWindow();
    await windowLoaded();

    await advance(181000);
    await advance(5000);
    expect(await screen.findByText('Ended — awaiting resolution')).toBeInTheDocument();
    expect(await screen.findByText('· every 60 s')).toBeInTheDocument();
    await advance(1000);
    const settled = calls.length;

    await advance(30000);
    expect(calls).toHaveLength(settled);
    await advance(30000);
    await vi.waitFor(() => expect(calls).toHaveLength(settled + 1));
  });


  it('re-reads an ended window every 60 s until the outcome lands, then never again', async () => {
    pollingClock(AFTER_END);
    const resolved = windowWith((body) => { body.outcome = resolvedAs(true); });
    let answers = 0;
    const calls = given.capture('get', WINDOW, () => { answers += 1; return answers <= 2 ? f.updownWindow() : resolved; });
    renderWindow();
    await windowLoaded();
    await vi.waitFor(() => expect(calls).toHaveLength(1));

    // a minute on, the second read — still unresolved
    await advance(60000);
    await vi.waitFor(() => expect(calls).toHaveLength(2));
    expect(screen.queryByText('Resolved: Up')).toBeNull();

    // another minute, the third read — the outcome has landed
    await advance(60000);
    expect(await screen.findByText('Resolved: Up')).toBeInTheDocument();
    await advance(1000);
    const final = calls.length;

    await advance(180000);
    expect(calls).toHaveLength(final);
    expect(screen.queryByText(/^Updated/)).toBeNull();
  });


  // UpdownWindow.jsx switches the poll interval from the first
  // answer; useFetchData's effect depends on the interval and
  // fetches again at once when it changes
  it('reads a resolved window once', async () => {
    pollingClock(AFTER_END);
    const calls = given.capture('get', WINDOW, windowWith((body) => { body.outcome = resolvedAs(true); }));
    renderWindow();
    await windowLoaded();
    await advance(1000);

    expect(calls).toHaveLength(1);
  });
});
