// -----------------------------------------------------------
//  [*] Tests — Market page: the newest fills (MarketFills)
//
//  "Latest fills" against the backend double (GET
//  /markets/{id}/trades, keyset paged), fed the market
//  document: the first request (the API's default 24 hours,
//  100 a page, both roles); one row per fill — the local time
//  to the second with its age on hover, the signer linked to
//  its wallet page and to Polygonscan, maker or taker, what
//  was done to which outcome ("Bought Yes", "Sold No"; the
//  up/down window's Up / Down, "Outcome 1" without names, "—"
//  for a fill without a side), the price of the token traded,
//  the exact sum, the token amount, the transaction linked to
//  Polygonscan; the line under the table (how many, over
//  which window the server settled on, "all fills of this
//  period" on the last page) and "Show more" — the next page
//  asked with the cursor and the first page's window pinned,
//  "Loading…" meanwhile, a failed page kept
//  as a retry beside the rows; the role filter and the window
//  presets (1 h, 24 h, 7 d — five minutes short of the API's
//  limit) as parameters, the old rows kept faded while the
//  new ones load; the empty window, the spinner and the red
//  QueryError with its retry.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { renderRouted } from '../../support/c/router';
import { holdRequests } from '../../support/c/requests';
import { columnOf, headersOf, rowElements, rowsOf, section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import MarketFills from '@/systemPages/AdminPages/MarketDetail/MarketFills/MarketFills';


// The table's columns, in order
const COLUMNS = ['Time', 'Wallet', 'Role', 'Action', 'Price', 'Amount', 'Size', 'Transaction'];

// The first page of the open market's fills as its rows read
const FIRST_PAGE = [
  ['2026-10-26 13:58:25', '0x6b6b…6b6b', 'Maker', 'Sold Yes', '41¢', '$820', '2,000', '0x000100…0001'],
  ['2026-10-26 13:58:25', '0x5a5a…5a5a', 'Taker', 'Bought Yes', '41¢', '$820', '2,000', '0x000200…0002'],
  ['2026-10-26 13:30:00', '0x6b6b…6b6b', 'Maker', 'Bought No', '60¢', '$300', '500', '0x000300…0003'],
  ['2026-10-26 13:30:00', '0x7c7c…7c7c', 'Taker', 'Sold No', '60¢', '$300', '500', '0x000400…0004'],
  ['2026-10-26 12:00:00', '0x6b6b…6b6b', 'Maker', 'Sold Yes', '39¢', '$1,560', '4,000', '0x000500…0005'],
];

// The line under the first page: five fills of the 7-day
// window the fixture's server settles on
const FIRST_LINE = 'Showing 5 fills · 2026-10-19 15:00 – 2026-10-26 14:00';







// -----------------------------------------------------------
// renderFills
// -----------------------------------------------------------
//
// Draws the panel for one market document, mounted on the
// market's route so a wallet link can be followed, the clock
// frozen at FIXTURE_NOW so the presets' starts are known.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderFills(id = f.MARKET_OPEN, market = f.marketDetail(id)) {
  freezeClock();
  return renderRouted(<MarketFills market={market} />, { route: `/markets/${id}`, path: '/markets/:conditionId' });
}







// -----------------------------------------------------------
// panel
// -----------------------------------------------------------
//
// The "Latest fills" section.
//
// Used by:
//   - the helpers below and every test
// -----------------------------------------------------------

const panel = () => section('Latest fills');







// -----------------------------------------------------------
// table
// -----------------------------------------------------------
//
// The fills table inside the panel.
//
// Used by:
//   - the row, paging and loading tests
// -----------------------------------------------------------

const table = () => within(panel()).getByRole('table');







// -----------------------------------------------------------
// listed
// -----------------------------------------------------------
//
// Waits for the count line under the table — a page is in.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

const listed = () => within(panel()).findByText(/^Showing \d+ fills/);







// -----------------------------------------------------------
// roleButton
// -----------------------------------------------------------
//
// One toggle of the role filter ("Role"), by its label.
//
// Used by:
//   - the role tests
// -----------------------------------------------------------

const roleButton = (name) => within(within(panel()).getByRole('group', { name: 'Role' })).getByRole('button', { name });







// -----------------------------------------------------------
// windowButton
// -----------------------------------------------------------
//
// One toggle of the window presets ("Period"), by its
// label.
//
// Used by:
//   - the window tests
// -----------------------------------------------------------

const windowButton = (name) => within(within(panel()).getByRole('group', { name: 'Period' })).getByRole('button', { name });







// -----------------------------------------------------------
// line
// -----------------------------------------------------------
//
// The count line under the table, once it is there.
//
// Used by:
//   - the count and paging tests
// -----------------------------------------------------------

const line = () => within(panel()).getByText(/^Showing \d+ fills/);







// -----------------------------------------------------------
// The first page
// -----------------------------------------------------------
//
// The default request and what its rows show: the columns,
// the values, the links, the outcome names, the count line.
// -----------------------------------------------------------

describe('MarketFills — the first page', () => {

  it('titles the panel and says where older history lives', () => {
    renderFills();
    expect(within(panel()).getByText('Raw OrderFilled events from the chain; older history lives in the candles')).toBeInTheDocument();
  });


  it('asks for 100 fills of the API\'s default window, both roles', async () => {
    const calls = given.capture('get', '/markets/:conditionId/trades', ({ params }) => f.marketTrades(params.conditionId));
    renderFills();
    await listed();
    expect(calls).toHaveLength(1);
    expect(calls[0].params.conditionId).toBe(f.MARKET_OPEN);
    expect(calls[0].query).toEqual({ limit: '100' });
  });


  it('names its columns, the time column in the viewer\'s zone', async () => {
    renderFills();
    await listed();
    expect(headersOf(table())).toEqual(COLUMNS);
    expect(within(table()).getByRole('columnheader', { name: 'Time' })).toHaveAttribute('title', 'Local time (Europe/Vilnius)');
  });


  it('shows a row per fill, newest first', async () => {
    renderFills();
    await listed();
    expect(rowsOf(table())).toEqual(FIRST_PAGE);
  });


  it('gives each fill\'s age on hover', async () => {
    renderFills();
    await listed();
    expect(within(rowElements(table())[0]).getByText('2026-10-26 13:58:25')).toHaveAttribute('title', '1 min ago');
    expect(within(rowElements(table())[4]).getByText('2026-10-26 12:00:00')).toHaveAttribute('title', '2 h ago');
  });


  it('links each signer to their wallet page and to Polygonscan, each transaction to Polygonscan', async () => {
    renderFills();
    await listed();
    const [first] = rowElements(table());
    expect(within(first).getByRole('link', { name: '0x6b6b…6b6b' })).toHaveAttribute('href', `/wallets/${f.WALLET_MAKER}`);
    const explorers = within(first).getAllByRole('link', { name: 'Open in Polygonscan' });
    expect(explorers.map((link) => link.getAttribute('href'))).toEqual([
      `https://polygonscan.com/address/${f.WALLET_MAKER}`,
      `https://polygonscan.com/tx/0x${'0001'.repeat(16)}`,
    ]);
    for (const link of explorers) {
      expect(link).toHaveAttribute('target', '_blank');
      expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    }
  });


  it('opens the signer\'s wallet page from the table', async () => {
    const { user } = renderFills();
    await listed();
    await user.click(within(rowElements(table())[1]).getByRole('link', { name: '0x5a5a…5a5a' }));
    expect(await screen.findByText(`Other page: /wallets/${f.WALLET_SHARP}`)).toBeInTheDocument();
  });


  it('says Up and Down for the up/down window, and "Outcome 1" / "Outcome 2" without outcome names', async () => {
    const { unmount } = renderFills(f.MARKET_UPDOWN);
    await listed();
    expect(columnOf(table(), 'Action').slice(0, 3)).toEqual(['Sold Up', 'Bought Up', 'Bought Down']);
    unmount();
    renderFills(f.MARKET_OPEN, { ...f.marketDetail(f.MARKET_OPEN), outcomes: undefined });
    await listed();
    expect(columnOf(table(), 'Action').slice(0, 3)).toEqual(['Sold Outcome 1', 'Bought Outcome 1', 'Bought Outcome 2']);
  });


  it('shows "—" for a fill of a market the catalog had not reached — it has no side', async () => {
    const body = f.marketTrades(f.MARKET_OPEN);
    body.trades[0].side = null;
    given.json('get', '/markets/:conditionId/trades', body);
    renderFills();
    await listed();
    expect(columnOf(table(), 'Action')[0]).toBe('Sold —');
  });


  it('says how many fills it shows and over which window the server settled on', async () => {
    renderFills();
    await listed();
    expect(line()).toHaveTextContent(new RegExp(`^${FIRST_LINE}$`));
  });
});







// -----------------------------------------------------------
// "Show more"
// -----------------------------------------------------------
//
// Keyset paging: the next page carries the first page's
// cursor and its window, so "now" never moves between pages.
// -----------------------------------------------------------

describe('MarketFills — "Show more"', () => {

  it('asks for the next page with the cursor and the first page\'s window, and adds its rows', async () => {
    const calls = given.capture('get', '/markets/:conditionId/trades', ({ params, query }) => f.marketTrades(params.conditionId, query.get('cursor')));
    const { user } = renderFills();
    await listed();
    await user.click(within(panel()).getByRole('button', { name: 'Show more' }));
    await waitFor(() => expect(rowsOf(table())).toHaveLength(8));
    expect(calls[1].query).toEqual({ limit: '100', since: f.at(-7 * 86400), until: f.at(0), cursor: f.SECOND_PAGE });
    expect(rowsOf(table()).slice(5).map((row) => row[0])).toEqual(['2026-10-26 11:00:00', '2026-10-26 10:00:00', '2026-10-26 09:00:00']);
  });


  it('says the window is complete after the last page, and offers no more', async () => {
    const { user } = renderFills();
    await listed();
    await user.click(within(panel()).getByRole('button', { name: 'Show more' }));
    await waitFor(() => expect(line()).toHaveTextContent('Showing 8 fills · 2026-10-19 15:00 – 2026-10-26 14:00 · all fills of this period'));
    expect(within(panel()).queryByRole('button', { name: 'Show more' })).toBeNull();
  });


  it('says "Loading…" on a disabled button while the next page is on its way', async () => {
    const { user } = renderFills();
    await listed();
    holdRequests('get', '/markets/:conditionId/trades');
    await user.click(within(panel()).getByRole('button', { name: 'Show more' }));
    expect(await within(panel()).findByRole('button', { name: 'Loading…' })).toBeDisabled();
    expect(rowsOf(table())).toHaveLength(5);
  });


  it('keeps the rows when a page fails, says why, and retries from the same button', async () => {
    const { user } = renderFills();
    await listed();
    given.error('get', '/markets/:conditionId/trades', 'internal server error', 500);
    await user.click(within(panel()).getByRole('button', { name: 'Show more' }));
    expect(await within(panel()).findByText('Server error')).toBeInTheDocument();
    expect(rowsOf(table())).toHaveLength(5);
    given.json('get', '/markets/:conditionId/trades', f.marketTrades(f.MARKET_OPEN, f.SECOND_PAGE));
    await user.click(within(panel()).getByRole('button', { name: 'Try again' }));
    await waitFor(() => expect(rowsOf(table())).toHaveLength(8));
    expect(within(panel()).queryByText('Server error')).toBeNull();
  });
});







// -----------------------------------------------------------
// The filters
// -----------------------------------------------------------
//
// The role filter and the window presets as query
// parameters; the old rows stay while the new ones load.
// -----------------------------------------------------------

describe('MarketFills — the role and the window', () => {

  it.each([
    ['Maker', 'maker'],
    ['Taker', 'taker'],
  ])('shows only the %s rows when asked', async (label, role) => {
    const calls = given.capture('get', '/markets/:conditionId/trades', ({ params }) => f.marketTrades(params.conditionId));
    const { user } = renderFills();
    await listed();
    await user.click(roleButton(label));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ role, limit: '100' }));
    expect(roleButton(label)).toHaveAttribute('aria-pressed', 'true');
  });


  it('sends no role for "All", the default', async () => {
    const calls = given.capture('get', '/markets/:conditionId/trades', ({ params }) => f.marketTrades(params.conditionId));
    const { user } = renderFills();
    await listed();
    await user.click(roleButton('Maker'));
    await user.click(roleButton('All'));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ limit: '100' }));
  });


  it.each([
    ['1 h', '2026-10-26T11:00:00Z'],
    ['7 d', '2026-10-19T12:05:00Z'],
  ])('starts the "%s" window back from the moment it is picked', async (label, since) => {
    const calls = given.capture('get', '/markets/:conditionId/trades', ({ params }) => f.marketTrades(params.conditionId));
    const { user } = renderFills();
    await listed();
    await user.click(windowButton(label));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ since, limit: '100' }));
    expect(windowButton(label)).toHaveAttribute('aria-pressed', 'true');
  });


  it('leaves the 24-hour window to the API — no start sent', async () => {
    const calls = given.capture('get', '/markets/:conditionId/trades', ({ params }) => f.marketTrades(params.conditionId));
    const { user } = renderFills();
    await listed();
    expect(windowButton('24 h')).toHaveAttribute('aria-pressed', 'true');
    await user.click(windowButton('1 h'));
    await user.click(windowButton('24 h'));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ limit: '100' }));
  });


  it('keeps the old rows on screen while the new filter\'s first page loads', async () => {
    const { user } = renderFills();
    await listed();
    holdRequests('get', '/markets/:conditionId/trades');
    await user.click(roleButton('Taker'));
    await settle(150);
    expect(rowsOf(table())).toHaveLength(5);
    expect(table()).toHaveClass('opacity-50');
  });
});







// -----------------------------------------------------------
// Empty, loading and failed
// -----------------------------------------------------------
//
// An empty window, the first page on its way, and a failed
// first page with its retry.
// -----------------------------------------------------------

describe('MarketFills — empty, loading and failed', () => {

  it('says no fills happened in the window', async () => {
    given.json('get', '/markets/:conditionId/trades', { ...f.marketTrades(f.MARKET_OPEN), trades: [], next_cursor: null });
    renderFills();
    expect(await within(panel()).findByText('No fills')).toBeInTheDocument();
    expect(within(panel()).getByText('This market had no fills in the chosen period.')).toBeInTheDocument();
    expect(within(panel()).queryByText(/^Showing/)).toBeNull();
  });


  it('shows a spinner in the table while the first page is on its way', async () => {
    given.hang('get', '/markets/:conditionId/trades');
    renderFills();
    await settle(100);
    expect(within(table()).getByRole('progressbar')).toBeInTheDocument();
    expect(within(panel()).queryByText('No fills')).toBeNull();
  });


  it('shows the red QueryError instead of the table, and "Try again" loads the page', async () => {
    given.sequence('get', '/markets/:conditionId/trades', [
      { status: 400, body: { error: 'since must be within the last 7 days' } },
      { body: f.marketTrades(f.MARKET_OPEN) },
    ]);
    const { user } = renderFills();
    await expectQueryError({ summary: SAYS.badRequest, detail: 'since must be within the last 7 days' });
    expect(within(panel()).queryByRole('table')).toBeNull();
    await user.click(within(panel()).getByRole('button', { name: 'Try again' }));
    expect(await listed()).toBeInTheDocument();
  });
});
