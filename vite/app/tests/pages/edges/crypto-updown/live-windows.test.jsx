// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: LiveWindows, the live up/down
//  windows (GET /updown/live)
//
//  The "Live" panel of the crypto up/down page against the
//  backend double: the snapshot's moment and how far the
//  chain trails it, the info banner (a forecast and a
//  monitor, not a trade), the Binance feed strip (closes,
//  lags, the stale chip, HYPE off the USD-M perpetual); the
//  windows — open ones first, soonest end first, then the
//  upcoming ones — each with its local times, the time left
//  or until it starts, the Binance move since the open, the
//  fair value, the market price with its age, the gap and
//  its reading (Up cheap / dear / the price is stale), the
//  flags, how the market was identified; an ambiguous start
//  and a stale price fading what they make unreliable (said
//  in the cells' tooltips); the blend column, shown once any
//  window has a fit, with the reason for every missing
//  value, the adopted fits under the table or the note that
//  none is adopted; the cards a narrow screen gets instead
//  of the table; the asset and horizon filters (the request
//  they send, the old answer kept while the new one loads);
//  the 3 s poll, paused while the tab is hidden; a row or a
//  card opening the window's page; the empty snapshot, a
//  failed first load and a failed poll; and the backend
//  contract of GET /updown/live.
//
//  Under jsdom no stylesheet hides the table on a phone or
//  the cards on a desktop, so both are on screen at once —
//  the tests read each where they mean it.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import { Route, Routes, useParams } from 'react-router-dom';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { freezeClock } from '../../../support/setup';
import { optionsOf, pick, select } from '../../../support/f/edges';
import * as f from '../../../support/backend/fixtures';
import LiveWindows from '@/systemPages/AdminPages/Edges/CryptoUpDown/LiveWindows/LiveWindows';


// The panel's title and the windows table's caption
const PANEL = 'Live windows: Binance fair value vs market';
const TABLE = 'Live Up/Down windows';

// The fixtures' upcoming ETH quarter-hour
const ETH_WINDOW = `0x${'c4'.repeat(32)}`;







// -----------------------------------------------------------
// liveWindow
// -----------------------------------------------------------
//
// A window of the snapshot as the API sends it: the
// fixtures' open BTC five-minute window with the changes the
// test makes.
//
// Used by:
//   - the tests that build their own snapshot (below)
// -----------------------------------------------------------

function liveWindow(changes = {}) {
  return { ...f.updownLive().windows[0], ...changes };
}







// -----------------------------------------------------------
// snapshot
// -----------------------------------------------------------
//
// The fixtures' snapshot with the windows given in place of
// its own, plus any top-level changes.
//
// Used by:
//   - the tests that build their own snapshot (below)
// -----------------------------------------------------------

function snapshot(windows, changes = {}) {
  return { ...f.updownLive(), windows, ...changes };
}







// -----------------------------------------------------------
// WindowProbe
// -----------------------------------------------------------
//
// Stands in for the window page (UpdownWindow, tested on its
// own): it shows which window the route opened.
//
// Used by:
//   - renderLive (below)
// -----------------------------------------------------------

function WindowProbe() {
  const { conditionId } = useParams();
  return <p>Window page: {conditionId}</p>;
}







// -----------------------------------------------------------
// renderLive
// -----------------------------------------------------------
//
// The panel on the crypto up/down page's route, beside the
// window page's route, as the app mounts them.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderLive() {
  return renderPage(
    <Routes>
      <Route path="/edges/crypto-updown" element={<LiveWindows />} />
      <Route path="/edges/crypto-updown/window/:conditionId" element={<WindowProbe />} />
    </Routes>,
    { route: '/edges/crypto-updown' },
  );
}







// -----------------------------------------------------------
// windowsTable
// -----------------------------------------------------------
//
// The windows table, found by its caption once it is there.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function windowsTable() {
  return screen.findByRole('table', { name: TABLE });
}







// -----------------------------------------------------------
// rowOf
// -----------------------------------------------------------
//
// The row of one asset in the windows table — its window
// cell leads with "<asset> · "; undefined when there is none.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function rowOf(table, asset) {
  return within(table).getAllByRole('row').find((row) => within(row).queryByText(new RegExp(`^${asset} · `)));
}







// -----------------------------------------------------------
// cellsOf
// -----------------------------------------------------------
//
// A row's cells, in the table's column order.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function cellsOf(row) {
  return within(row).getAllByRole('cell');
}







// -----------------------------------------------------------
// cardOf
// -----------------------------------------------------------
//
// The narrow-screen card of one asset: a button named after
// its window.
//
// Used by:
//   - the card tests (below)
// -----------------------------------------------------------

function cardOf(asset) {
  return screen.getByRole('button', { name: new RegExp(`^${asset} · `) });
}







// -----------------------------------------------------------
// The snapshot
// -----------------------------------------------------------
//
// When the snapshot was taken and how far the chain trails
// it, the banner, the stamps, the loading state.
// -----------------------------------------------------------

describe('LiveWindows — the snapshot', () => {

  it('titles the panel and dates the snapshot in local time, with how far the chain\'s fills trail it', async () => {
    renderLive();
    expect(await screen.findByText('Snapshot 14:00:00 · market fills through 13:59:56 (chain lag 4 s)')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: PANEL })).toBeInTheDocument();
  });


  it('leaves the chain lag out when the chain has no fill in the last day (fills_through null)', async () => {
    given.json('get', '/updown/live', { ...f.updownLive(), fills_through: null });
    renderLive();
    expect(await screen.findByText(/^Snapshot 14:00:00 · market fills through/)).not.toHaveTextContent('chain lag');
  });


  it('writes "—" for a missing newest-fill time after "market fills through"', async () => {
    given.json('get', '/updown/live', { ...f.updownLive(), fills_through: null });
    renderLive();
    expect(await screen.findByText(/^Snapshot 14:00:00 · market fills through/)).toHaveTextContent(/^Snapshot 14:00:00 · market fills through —$/);
  });


  it('never reports a negative lag — fills stamped after the snapshot read as no lag at all', async () => {
    given.json('get', '/updown/live', { ...f.updownLive(), fills_through: f.at(3) });
    renderLive();
    expect(await screen.findByText('Snapshot 14:00:00 · market fills through 14:00:03 (chain lag 0 s)')).toBeInTheDocument();
  });


  it('says it is a forecast and a monitor, not an automatic trade, before anything else', async () => {
    renderLive();
    const banner = (await screen.findAllByRole('alert'))[0];
    expect(banner).toHaveTextContent('A forecast and a monitor, not an automatic trade.');
    expect(banner).toHaveTextContent('A positive gap — "Up" is cheap against the fair value.');
  });


  it('counts down from the snapshot\'s own time left — a browser clock a minute off changes nothing', async () => {
    freezeClock(f.FIXTURE_NOW + 60000);
    renderLive();
    const table = await windowsTable();
    expect(cellsOf(rowOf(table, 'BTC'))[0]).toHaveTextContent(/3 min left$/);
    expect(cellsOf(rowOf(table, 'ETH'))[0]).toHaveTextContent(/starts in 5 min$/);
    expect(screen.getByText('Snapshot 14:00:00 · market fills through 13:59:56 (chain lag 4 s)')).toBeInTheDocument();
  });


  it('stamps the last good answer and the 3 s poll in the panel header', async () => {
    freezeClock();
    renderLive();
    expect(await screen.findByText('Updated 14:00:00')).toBeInTheDocument();
    expect(screen.getByText('· every 3 s')).toBeInTheDocument();
  });


  it('shows the spinner, the plain subtitle and "Loading…" while the first snapshot is on its way', async () => {
    given.hang('get', '/updown/live');
    renderLive();
    expect(await screen.findByText('Loading the live windows…')).toBeInTheDocument();
    expect(screen.getByText('The Binance fair value next to the market price')).toBeInTheDocument();
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(screen.queryByRole('table')).toBeNull();
  });


  it('counts the windows under the table and explains the formula and the 10 s freshness rule', async () => {
    renderLive();
    await windowsTable();
    expect(screen.getByText(/^2 windows\. Fair value — Φ\(ln\(S_t \/ S_open\)/)).toHaveTextContent(
      'A market price older than 10 s counts as stale — its gap is dimmed. A row (card) opens the window\'s page.',
    );
  });
});







// -----------------------------------------------------------
// The Binance feed strip
// -----------------------------------------------------------
//
// One pill per symbol: the last close, the lag of the
// newest 1 s bar, stale feeds, HYPE off the perpetual.
// -----------------------------------------------------------

describe('LiveWindows — the Binance feed strip', () => {

  // A feed pill by its symbol's tooltip
  const pill = (symbol) => screen.getByTitle(new RegExp(`^${symbol}`));


  it('lists each asset\'s last close and the lag of its newest 1 s bar, in the assets\' display order', async () => {
    renderLive();
    await windowsTable();
    expect(pill('BTCUSDT')).toHaveTextContent(/^BTC112,450\.51\.2 s$/);
    expect(pill('ETHUSDT')).toHaveTextContent(/^ETH4,021\.371\.2 s$/);
    const order = screen.getAllByRole('listitem').map((item) => item.getAttribute('title')?.split(' ')[0]).filter(Boolean);
    expect(order.slice(0, 3)).toEqual(['BTCUSDT', 'ETHUSDT', 'HYPEUSDT']);
  });


  it('marks HYPE as priced off the USD-M perpetual — Binance has no HYPE spot pair', async () => {
    renderLive();
    await windowsTable();
    expect(pill('HYPEUSDT')).toHaveTextContent(/^HYPE41\.821\.2 sperp$/);
    // the last 1 s bar in local time (Vilnius, UTC+2 in late October)
    expect(pill('HYPEUSDT')).toHaveAttribute('title', 'HYPEUSDT — USD-M perpetual (Binance has no HYPE spot pair) · last 1 s price 2026-10-26 13:59:58');
    expect(pill('BTCUSDT')).toHaveAttribute('title', 'BTCUSDT · last 1 s price 2026-10-26 13:59:58');
  });


  it('flags a feed whose newest bar is over 10 s old with a "Stale" chip', async () => {
    const body = f.updownLive();
    body.feed.ETHUSDT = { ...body.feed.ETHUSDT, lag_s: 14, stale: true };
    given.json('get', '/updown/live', body);
    renderLive();
    await windowsTable();
    expect(pill('ETHUSDT')).toHaveTextContent(/^ETH4,021\.3714 sStale$/);
    expect(within(pill('BTCUSDT')).queryByText('Stale')).toBeNull();
  });


  it('prints a close under 10 with five decimals and a dash for an unknown lag', async () => {
    const body = f.updownLive();
    body.feed = { DOGEUSDT: { asset: 'DOGE', venue: 'spot', last: null, lag_s: null, stale: false, close: 0.21734 } };
    given.json('get', '/updown/live', body);
    renderLive();
    await windowsTable();
    expect(pill('DOGEUSDT')).toHaveTextContent(/^DOGE0\.21734—$/);
    expect(pill('DOGEUSDT')).toHaveAttribute('title', 'DOGEUSDT · last 1 s price —');
  });


  it('draws no strip at all for a snapshot without a feed', async () => {
    given.json('get', '/updown/live', { ...f.updownLive(), feed: {} });
    renderLive();
    await windowsTable();
    expect(screen.queryByTitle(/USDT/)).toBeNull();
  });
});







// -----------------------------------------------------------
// The windows table
// -----------------------------------------------------------
//
// Every column of an open and an upcoming window, the
// order of the rows, the countdown and the move.
// -----------------------------------------------------------

describe('LiveWindows — the windows table', () => {

  it('heads its columns — the blend column only because a window has a fit — each with its explanation', async () => {
    renderLive();
    const table = await windowsTable();
    expect(within(table).getAllByRole('columnheader').map((header) => header.textContent)).toEqual(
      ['Window', 'Binance', 'Fair value', 'Market', 'Blend', 'Gap', 'Flags', 'Identification'],
    );
    expect(within(table).getByRole('columnheader', { name: 'Binance' })).toHaveAttribute('title', 'The price move since the window opened (bp) and the volatility σ');
    expect(within(table).getByRole('columnheader', { name: 'Fair value' })).toHaveAttribute('title', 'The Binance fair value FV_cal — the probability of "Up"');
    expect(within(table).getByRole('columnheader', { name: 'Market' })).toHaveAttribute('title', 'The "Up" price in the last maker fill and its age');
    expect(within(table).getByRole('columnheader', { name: 'Gap' })).toHaveAttribute('title', 'Fair value − market price; positive — "Up" is cheap');
    expect(within(table).getByRole('columnheader', { name: 'Blend' }).getAttribute('title')).toMatch(/^A blend of the market price and the fair value, σ\(b0 \+ b_m·logit\(p\) \+ b_f·logit\(FV\)\)/);
  });


  it('shows the open BTC window: its local times, the 3 minutes left, the move since the open, FV against the price, the gap', async () => {
    renderLive();
    const table = await windowsTable();
    const [window, move, fv, market, blend, gap, flags, method] = cellsOf(rowOf(table, 'BTC'));
    expect(window).toHaveTextContent(/^BTC · 5 min13:58–14:033 min left$/);
    expect(move).toHaveTextContent(/^\+5\.4 bpsince the open$/);
    expect(fv).toHaveTextContent(/^66¢$/);
    expect(market).toHaveTextContent(/^63¢just now$/);
    expect(blend).toHaveTextContent(/^64\.5¢$/);
    expect(gap).toHaveTextContent(/^\+3\.0 pp"Up" is cheap$/);
    expect(flags).toHaveTextContent(/^—$/);
    expect(method).toHaveTextContent(/^creator registryconfidence 99\.80%$/);
  });


  it('tells σ and its estimator in the move\'s tooltip and the creator in the identification\'s', async () => {
    renderLive();
    const table = await windowsTable();
    const cells = cellsOf(rowOf(table, 'BTC'));
    expect(within(cells[1]).getByTitle('σ = 0.000052 per √s (rv1h)')).toBeInTheDocument();
    expect(within(cells[7]).getByTitle(`Creator 0x${'9e'.repeat(20)}`)).toBeInTheDocument();
  });


  it('shows the upcoming ETH window: when it starts, no move yet, FV at 0.5, no fills and its flags', async () => {
    renderLive();
    const table = await windowsTable();
    const [window, move, fv, market, blend, gap, flags] = cellsOf(rowOf(table, 'ETH'));
    expect(window).toHaveTextContent(/^ETH · 15 min14:05–14:20starts in 5 min$/);
    expect(move).toHaveTextContent(/^—before the start$/);
    expect(fv).toHaveTextContent(/^50¢$/);
    expect(market).toHaveTextContent(/^—no fills$/);
    expect(within(blend).getByTitle('The blend is not shown before the window starts')).toHaveTextContent('—');
    expect(gap).toHaveTextContent(/^—$/);
    expect(within(flags).getByText('Not started yet')).toHaveAttribute('title', 'The window opens within the next 5 min; until it starts the fair value is 0.5');
    expect(within(flags).getByText('No fills')).toHaveAttribute('title', 'No maker fills in the market yet — there is no market price');
  });


  it('lists the open windows first, soonest end first, then the upcoming ones by their start, ties by asset', async () => {
    given.json('get', '/updown/live', snapshot([
      liveWindow({ condition_id: ETH_WINDOW, asset: 'ETH', horizon: '15m', phase: 'upcoming', t_rem: 1200 }),
      liveWindow({ condition_id: `0x${'e1'.repeat(32)}`, asset: 'XRP', phase: 'open', t_rem: 180 }),
      liveWindow({ condition_id: `0x${'e2'.repeat(32)}`, asset: 'SOL', phase: 'upcoming', t_rem: 500 }),
      liveWindow({ condition_id: `0x${'e3'.repeat(32)}`, asset: 'DOGE', phase: 'open', t_rem: 40 }),
      liveWindow({ condition_id: `0x${'e4'.repeat(32)}`, asset: 'BNB', phase: 'open', t_rem: 180 }),
    ]));
    renderLive();
    const table = await windowsTable();
    const order = within(table).getAllByRole('row').slice(1).map((row) => cellsOf(row)[0].textContent.split(' ')[0]);
    expect(order).toEqual(['DOGE', 'BNB', 'XRP', 'SOL', 'ETH']);
  });


  it('counts down in the largest units it needs and never before zero', async () => {
    given.json('get', '/updown/live', snapshot([
      liveWindow({ condition_id: `0x${'e1'.repeat(32)}`, asset: 'DOGE', t_rem: 42 }),
      liveWindow({ condition_id: `0x${'e2'.repeat(32)}`, asset: 'ETH', horizon: '4h', t_rem: 3725 }),
      liveWindow({ condition_id: `0x${'e3'.repeat(32)}`, asset: 'SOL', horizon: '4h', phase: 'upcoming', t_rem: 14520 }),
      liveWindow({ condition_id: `0x${'e4'.repeat(32)}`, asset: 'XRP', horizon: '5m', phase: 'upcoming', t_rem: 240 }),
    ]));
    renderLive();
    const table = await windowsTable();
    expect(cellsOf(rowOf(table, 'DOGE'))[0]).toHaveTextContent(/42 s left$/);
    expect(cellsOf(rowOf(table, 'ETH'))[0]).toHaveTextContent(/^ETH · 4 h.*1 h 2 min left$/);
    expect(cellsOf(rowOf(table, 'SOL'))[0]).toHaveTextContent(/starts in 2 min$/);
    expect(cellsOf(rowOf(table, 'XRP'))[0]).toHaveTextContent(/starts in 0 s$/);
  });


  it('prints a move with its true sign, and a dash before the open price exists', async () => {
    given.json('get', '/updown/live', snapshot([
      liveWindow({ condition_id: `0x${'e1'.repeat(32)}`, asset: 'DOGE', s_open: 100, s_t: 99.979 }),
      liveWindow({ condition_id: `0x${'e2'.repeat(32)}`, asset: 'SOL', s_open: 100, s_t: 100 }),
      liveWindow({ condition_id: `0x${'e3'.repeat(32)}`, asset: 'XRP', s_open: 0, s_t: 2.5 }),
    ]));
    renderLive();
    const table = await windowsTable();
    expect(cellsOf(rowOf(table, 'DOGE'))[1]).toHaveTextContent(/^−2\.1 bpsince the open$/);
    expect(cellsOf(rowOf(table, 'SOL'))[1]).toHaveTextContent(/^0\.0 bpsince the open$/);
    expect(cellsOf(rowOf(table, 'XRP'))[1]).toHaveTextContent(/^—since the open$/);
  });


  it('names every identification method in words, the raw value for one it does not know', async () => {
    given.json('get', '/updown/live', snapshot([
      liveWindow({ condition_id: `0x${'e1'.repeat(32)}`, asset: 'DOGE', method: 'slot_elimination', confidence: 0.97 }),
      liveWindow({ condition_id: `0x${'e2'.repeat(32)}`, asset: 'SOL', method: 'outcome_match', confidence: 0.4 }),
      liveWindow({ condition_id: `0x${'e3'.repeat(32)}`, asset: 'XRP', method: 'telepathy', confidence: 1 }),
    ]));
    renderLive();
    const table = await windowsTable();
    expect(cellsOf(rowOf(table, 'DOGE'))[7]).toHaveTextContent(/^slot eliminationconfidence 97%$/);
    expect(cellsOf(rowOf(table, 'SOL'))[7]).toHaveTextContent(/^outcome matchconfidence 40%$/);
    expect(cellsOf(rowOf(table, 'XRP'))[7]).toHaveTextContent(/^telepathyconfidence 100\.00%$/);
  });
});







// -----------------------------------------------------------
// The gap and what makes it unreliable
// -----------------------------------------------------------
//
// The reading of the gap, and what a stale price or an
// ambiguous start does to it.
// -----------------------------------------------------------

describe('LiveWindows — the gap, stale prices and ambiguous starts', () => {

  it('reads a gap of at least 1 pp as "Up" cheap or dear, and leaves a smaller one unread', async () => {
    given.json('get', '/updown/live', snapshot([
      liveWindow({ condition_id: `0x${'e1'.repeat(32)}`, asset: 'DOGE', gap: -0.02 }),
      liveWindow({ condition_id: `0x${'e2'.repeat(32)}`, asset: 'SOL', gap: 0.004 }),
      liveWindow({ condition_id: `0x${'e3'.repeat(32)}`, asset: 'XRP', gap: 0.01 }),
    ]));
    renderLive();
    const table = await windowsTable();
    const gapCell = (asset) => cellsOf(rowOf(table, asset))[5];
    expect(gapCell('DOGE')).toHaveTextContent(/^−2\.0 pp"Up" is expensive$/);
    expect(gapCell('SOL')).toHaveTextContent(/^\+0\.4 pp$/);
    expect(gapCell('XRP')).toHaveTextContent(/^\+1\.0 pp"Up" is cheap$/);
  });


  it('marks a price older than 10 s as stale — its age stands out and the gap says it means nothing', async () => {
    given.json('get', '/updown/live', snapshot([liveWindow({ p_last_age_s: 42, p_blend: null })]));
    renderLive();
    const table = await windowsTable();
    const cells = cellsOf(rowOf(table, 'BTC'));
    expect(cells[3]).toHaveTextContent(/^63¢42 s ago$/);
    expect(cells[5]).toHaveTextContent(/^\+3\.0 ppstale price$/);
    expect(within(cells[5]).getByTitle('The market price is older than 10 s — the gap means nothing')).toBeInTheDocument();
  });


  it('keeps a price exactly 10 s old fresh — the rule is "older than"', async () => {
    given.json('get', '/updown/live', snapshot([liveWindow({ p_last_age_s: 10 })]));
    renderLive();
    const table = await windowsTable();
    const cells = cellsOf(rowOf(table, 'BTC'));
    expect(cells[3]).toHaveTextContent(/^63¢10 s ago$/);
    expect(cells[5]).toHaveTextContent(/^\+3\.0 pp"Up" is cheap$/);
    expect(within(cells[5]).queryByTitle(/older than/)).toBeNull();
  });


  it('says a window with an ambiguous start has an unreliable fair value and gap', async () => {
    given.json('get', '/updown/live', snapshot([liveWindow({ ambiguous: true, flags: ['ambiguous_start'], confidence: 0.4 })]));
    renderLive();
    const table = await windowsTable();
    const cells = cellsOf(rowOf(table, 'BTC'));
    expect(within(cells[2]).getByTitle('Ambiguous window start — the value is unreliable')).toHaveTextContent('66¢');
    expect(within(cells[5]).getByTitle('Ambiguous window start — the gap is unreliable')).toBeInTheDocument();
    expect(within(cells[6]).getByText('Ambiguous start').getAttribute('title')).toMatch(/^The market was created in a burst after a creation outage/);
    expect(cells[7]).toHaveTextContent(/confidence 40%$/);
  });


  it('lets the ambiguous start speak over a stale price in the gap\'s tooltip', async () => {
    given.json('get', '/updown/live', snapshot([liveWindow({ ambiguous: true, p_last_age_s: 30 })]));
    renderLive();
    const table = await windowsTable();
    expect(within(cellsOf(rowOf(table, 'BTC'))[5]).getByTitle('Ambiguous window start — the gap is unreliable')).toBeInTheDocument();
  });


  it('shows "no fills" for an open window that has not traded yet', async () => {
    given.json('get', '/updown/live', snapshot([liveWindow({ p_last: null, p_last_at: null, p_last_age_s: null, gap: null, p_blend: null, flags: ['no_fills'] })]));
    renderLive();
    const table = await windowsTable();
    const cells = cellsOf(rowOf(table, 'BTC'));
    expect(cells[3]).toHaveTextContent(/^—no fills$/);
    expect(cells[5]).toHaveTextContent(/^—$/);
  });
});







// -----------------------------------------------------------
// Flags
// -----------------------------------------------------------
//
// Every flag a window can carry, known or not.
// -----------------------------------------------------------

describe('LiveWindows — flags', () => {

  it('shows every flag as a chip with what it means for the fair value', async () => {
    given.json('get', '/updown/live', snapshot([
      liveWindow({ flags: ['stale_feed', 'no_open_price', 'no_sigma'] }),
    ]));
    renderLive();
    const table = await windowsTable();
    const flags = cellsOf(rowOf(table, 'BTC'))[6];
    expect(within(flags).getByText('Stale Binance')).toHaveAttribute('title', 'The Binance 1 s price lags by > 10 s — the fair value is stale');
    expect(within(flags).getByText('No open price')).toHaveAttribute('title', 'The 1 s prices before the window start are missing — the fair value cannot be computed');
    expect(within(flags).getByText('No σ')).toHaveAttribute('title', 'Not enough minute returns to estimate the volatility');
  });


  it('marks a HYPE window as priced off the perpetual', async () => {
    given.json('get', '/updown/live', snapshot([
      liveWindow({ condition_id: `0x${'e5'.repeat(32)}`, asset: 'HYPE', symbol: 'HYPEUSDT', flags: ['perp_feed'] }),
    ]));
    renderLive();
    const table = await windowsTable();
    expect(within(cellsOf(rowOf(table, 'HYPE'))[6]).getByText('Perpetual')).toHaveAttribute(
      'title', 'HYPE has no Binance spot pair — the price comes from the USD-M HYPEUSDT perpetual',
    );
  });


  it('shows a flag the page does not know raw, never hiding it', async () => {
    given.json('get', '/updown/live', snapshot([liveWindow({ flags: ['resolver_paused'] })]));
    renderLive();
    const table = await windowsTable();
    expect(within(cellsOf(rowOf(table, 'BTC'))[6]).getByText('resolver_paused')).toHaveAttribute('title', 'resolver_paused');
  });
});







// -----------------------------------------------------------
// The blend forecast
// -----------------------------------------------------------
//
// The blend column, the reason for every missing value, the
// adopted fits under the table.
// -----------------------------------------------------------

describe('LiveWindows — the blend forecast', () => {

  it('dates the fit behind a blend value in its tooltip', async () => {
    renderLive();
    const table = await windowsTable();
    expect(within(cellsOf(rowOf(table, 'BTC'))[4]).getByTitle(
      'Blend fitted 2026-10-26 07:00, 182,000 training rows, held-out log-loss 0.5120 (market 0.5190)',
    )).toHaveTextContent('64.5¢');
  });


  it('lists the adopted fit under the table', async () => {
    renderLive();
    await windowsTable();
    expect(screen.getByText('Blend, 5 min: fitted 2026-10-26 07:00, 182,000 training rows, held-out log-loss 0.5120 (market 0.5190).')).toBeInTheDocument();
    expect(screen.queryByText('No blend adopted yet.')).toBeNull();
  });


  it('drops the blend column and says no fit is adopted while no window has one', async () => {
    given.json('get', '/updown/live', snapshot(f.updownLive().windows.map((window) => ({ ...window, p_blend: null, blend: null }))));
    renderLive();
    const table = await windowsTable();
    expect(within(table).queryByRole('columnheader', { name: 'Blend' })).toBeNull();
    expect(screen.getByText('No blend adopted yet.').closest('p')).toHaveTextContent(
      'No blend adopted yet. The nightly refit shows the blend forecast of market price and fair value only when it beats both the market and the fair value on held-out days — no fit has managed that so far.',
    );
  });


  it('keeps the column for a fit even while every blend value is missing', async () => {
    given.json('get', '/updown/live', snapshot([liveWindow({ p_blend: null, p_last_age_s: 25 })]));
    renderLive();
    const table = await windowsTable();
    expect(within(table).getByRole('columnheader', { name: 'Blend' })).toBeInTheDocument();
    expect(within(cellsOf(rowOf(table, 'BTC'))[4]).getByTitle(
      'The market price is older than 10 s — the blend was trained on fresh prices only',
    )).toHaveTextContent('—');
  });


  it('says why an open window has no blend value: no price, or no fit for its horizon', async () => {
    given.json('get', '/updown/live', snapshot([
      liveWindow(),
      liveWindow({ condition_id: `0x${'e1'.repeat(32)}`, asset: 'DOGE', p_last: null, p_last_age_s: null, p_blend: null, blend: null }),
      liveWindow({ condition_id: `0x${'e2'.repeat(32)}`, asset: 'SOL', horizon: '15m', p_blend: null, blend: null }),
    ]));
    renderLive();
    const table = await windowsTable();
    expect(within(cellsOf(rowOf(table, 'DOGE'))[4]).getByTitle('No market price')).toBeInTheDocument();
    expect(within(cellsOf(rowOf(table, 'SOL'))[4]).getByTitle('No blend fitted for this horizon')).toBeInTheDocument();
  });


  it('lists each distinct fit once, shortest horizon first', async () => {
    const quarter = { fitted_at: f.at(-6 * 3600), n_train: 96000, ll_blend: 0.4405, ll_market: 0.4477 };
    given.json('get', '/updown/live', snapshot([
      liveWindow({ condition_id: `0x${'e1'.repeat(32)}`, asset: 'ETH', horizon: '15m', p_blend: 0.52, blend: quarter }),
      liveWindow(),
      liveWindow({ condition_id: `0x${'e2'.repeat(32)}`, asset: 'SOL' }),
    ]));
    renderLive();
    await windowsTable();
    const fits = screen.getAllByText(/^Blend, /).map((item) => item.textContent);
    expect(fits).toEqual([
      'Blend, 5 min: fitted 2026-10-26 07:00, 182,000 training rows, held-out log-loss 0.5120 (market 0.5190).',
      'Blend, 15 min: fitted 2026-10-26 08:00, 96,000 training rows, held-out log-loss 0.4405 (market 0.4477).',
    ]);
  });
});







// -----------------------------------------------------------
// The cards
// -----------------------------------------------------------
//
// What a narrow screen shows instead of the table.
// -----------------------------------------------------------

describe('LiveWindows — the cards a narrow screen gets', () => {

  it('puts the window, its timing, FV, price, gap, blend, move and identification on one card', async () => {
    renderLive();
    await windowsTable();
    expect(cardOf('BTC')).toHaveTextContent(
      /^BTC · 5 min13:58–14:03 · 3 min leftFair value66¢Market63¢just nowGap\+3\.0 pp"Up" is cheapBlend 64\.5¢ · Binance \+5\.4 bp · creator registry · confidence 99\.80%$/,
    );
  });


  it('shows an upcoming window\'s flags on its card and no blend line', async () => {
    renderLive();
    await windowsTable();
    const eth = cardOf('ETH');
    expect(within(eth).getByText('Not started yet')).toBeInTheDocument();
    expect(within(eth).getByText('No fills')).toBeInTheDocument();
    expect(eth).toHaveTextContent(/Binance — · creator registry · confidence 99\.80%$/);
    expect(eth).not.toHaveTextContent('Blend');
  });


  it('marks a stale price on its card with its age', async () => {
    given.json('get', '/updown/live', snapshot([liveWindow({ p_last_age_s: 75, p_blend: null })]));
    renderLive();
    await windowsTable();
    expect(cardOf('BTC')).toHaveTextContent(/Market63¢1 min agoGap\+3\.0 ppstale price/);
  });


  it('says "No windows right now" in the cards as in the table when the snapshot has no windows', async () => {
    given.json('get', '/updown/live', snapshot([]));
    renderLive();
    await windowsTable();
    expect(screen.getAllByText('No windows right now')).toHaveLength(2);
    expect(screen.queryByRole('button', { name: / · / })).toBeNull();
  });
});







// -----------------------------------------------------------
// Opening a window
// -----------------------------------------------------------
//
// A row or a card opens the window's own page.
// -----------------------------------------------------------

describe('LiveWindows — opening a window\'s page', () => {

  it('opens the window\'s page from its table row', async () => {
    const { user } = renderLive();
    const table = await windowsTable();
    await user.click(cellsOf(rowOf(table, 'BTC'))[2]);
    expect(await screen.findByText(`Window page: ${f.MARKET_UPDOWN}`)).toBeInTheDocument();
  });


  it('opens an upcoming window\'s page from its card', async () => {
    const { user } = renderLive();
    await windowsTable();
    await user.click(cardOf('ETH'));
    expect(await screen.findByText(`Window page: ${ETH_WINDOW}`)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Filters
// -----------------------------------------------------------
//
// The asset and horizon the panel asks for.
// -----------------------------------------------------------

describe('LiveWindows — the asset and horizon filters', () => {

  it('offers every covered asset and the three chain-only horizons, all of them by default', async () => {
    const { user } = renderLive();
    await windowsTable();
    expect(select('Asset')).toHaveTextContent('All');
    expect(select('Horizon')).toHaveTextContent('All');
    expect(await optionsOf(user, 'Asset')).toEqual(['All', 'BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'BNB', 'ZEC', 'HYPE']);
    expect(await optionsOf(user, 'Horizon')).toEqual(['All', '5 min', '15 min', '4 h']);
  });


  it('asks for every window first, then for the asset and the horizon chosen', async () => {
    const calls = given.capture('get', '/updown/live', f.updownLive());
    const { user } = renderLive();
    await windowsTable();
    expect(calls[0].query).toEqual({});
    await pick(user, 'Asset', 'ETH');
    await waitFor(() => expect(calls.at(-1).query).toEqual({ asset: 'eth' }));
    await pick(user, 'Horizon', '15 min');
    await waitFor(() => expect(calls.at(-1).query).toEqual({ asset: 'eth', horizon: '15m' }));
    await pick(user, 'Asset', 'All');
    await waitFor(() => expect(calls.at(-1).query).toEqual({ horizon: '15m' }));
  });


  it('shows only the windows the backend answers for the filter', async () => {
    const { user } = renderLive();
    const table = await windowsTable();
    await pick(user, 'Horizon', '15 min');
    await waitFor(() => expect(rowOf(table, 'BTC')).toBeUndefined());
    expect(rowOf(table, 'ETH')).toBeDefined();
    expect(screen.getByText(/^1 window\./)).toBeInTheDocument();
  });


  it('keeps the last answer on screen, faded, while the filtered one is on its way', async () => {
    const { user } = renderLive();
    const table = await windowsTable();
    given.hang('get', '/updown/live');
    await pick(user, 'Asset', 'SOL');
    await settle(100);
    expect(rowOf(table, 'BTC')).toBeDefined();
    expect(screen.queryByText('Loading the live windows…')).toBeNull();
    // the fade is the table's own dim class — it is how "loading" shows
    expect(table).toHaveClass('opacity-50');
  });


  it('says "no windows now" when the filter matches none', async () => {
    const { user } = renderLive();
    await windowsTable();
    await pick(user, 'Asset', 'ZEC');
    expect((await screen.findAllByText('No windows right now'))[0].parentElement).toHaveTextContent(
      'Windows show from 5 min before they start and while they are open; there may be none while market identification catches up with the chain — the System page shows its status.',
    );
    expect(screen.getByText(/^0 windows\./)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Polling
// -----------------------------------------------------------
//
// The 3 s re-read, paused while the tab is hidden.
// -----------------------------------------------------------

describe('LiveWindows — the 3 s poll', () => {

  // Moves the faked timers on, letting the requests they start answer
  const advance = (ms) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });


  it('asks for a new snapshot every 3 s and shows it in place of the old one', async () => {
    vi.useFakeTimers({ now: f.FIXTURE_NOW, shouldAdvanceTime: true });
    const next = snapshot([liveWindow({ p_last: 0.65, gap: 0.01, p_last_age_s: 1 })], { time: f.at(3) });
    let answers = 0;
    given.capture('get', '/updown/live', () => (++answers === 1 ? f.updownLive() : next));
    renderLive();
    const table = await windowsTable();
    expect(cellsOf(rowOf(table, 'BTC'))[3]).toHaveTextContent(/^63¢/);
    await advance(3000);
    await waitFor(() => expect(cellsOf(rowOf(table, 'BTC'))[3]).toHaveTextContent(/^65¢just now$/));
    expect(screen.getByText(/^Snapshot 14:00:03 · /)).toBeInTheDocument();
    expect(answers).toBe(2);
  });


  it('skips the poll while the tab is hidden and asks again the moment it is back', async () => {
    vi.useFakeTimers({ now: f.FIXTURE_NOW, shouldAdvanceTime: true });
    const calls = given.capture('get', '/updown/live', f.updownLive());
    renderLive();
    await windowsTable();
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
    await advance(6500);
    expect(calls).toHaveLength(1);
    hidden.mockReturnValue(false);
    act(() => { document.dispatchEvent(new Event('visibilitychange')); });
    await waitFor(() => expect(calls).toHaveLength(2));
  });


  it('keeps the windows on screen and shows no error when a poll fails', async () => {
    vi.useFakeTimers({ now: f.FIXTURE_NOW, shouldAdvanceTime: true });
    given.sequence('get', '/updown/live', [{ body: f.updownLive() }, { status: 500, body: { error: 'internal server error' } }]);
    renderLive();
    const table = await windowsTable();
    await advance(3000);
    await settle(100);
    expect(rowOf(table, 'BTC')).toBeDefined();
    expect(screen.queryByText(SAYS.server)).toBeNull();
  });
});







// -----------------------------------------------------------
// A failed first load
// -----------------------------------------------------------
//
// The panel with no answer of its own to fall back on.
// -----------------------------------------------------------

describe('LiveWindows — a failed first load', () => {

  it('shows the failure with the backend\'s sentence and recovers on "Try again"', async () => {
    given.error('get', '/updown/live', 'asset must be one of btc, eth, sol, xrp, doge, bnb, zec, hype');
    const { user } = renderLive();
    await expectQueryError({ summary: SAYS.badRequest, detail: 'asset must be one of btc, eth, sol, xrp, doge, bnb, zec, hype' });
    given.json('get', '/updown/live', f.updownLive());
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await windowsTable()).toBeInTheDocument();
    expect(screen.queryByText(SAYS.badRequest)).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// Every response variant of GET /updown/live: the failures
// reach the screen as QueryError (the panel has no data of
// its own to fall back on), the loading state is the
// spinner, and the windows table lands with the data.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/updown/live',
  fixture: f.updownLive(),
  route: '/edges/crypto-updown',
  render: () => { renderLive(); },
  chrome: () => screen.getByRole('heading', { level: 2, name: PANEL }),
  loaded: async () => {
    const table = await windowsTable();
    expect(cellsOf(rowOf(table, 'BTC'))[2]).toHaveTextContent('66¢');
  },
  failed: expectQueryError,
  loading: () => screen.getByText('Loading the live windows…'),
});
