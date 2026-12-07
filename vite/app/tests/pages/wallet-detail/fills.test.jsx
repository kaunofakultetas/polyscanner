// -----------------------------------------------------------
//  [*] Tests — Wallet page: the wallet's own fills
//  (WalletFills)
//
//  "Fills" against the backend double (GET
//  /wallets/{address}/trades, keyset paged), mounted for an
//  address as the page mounts it: the first window — the
//  API's last 30 days, or, for a wallet whose last trade is
//  older than that, the 30 days up to (a minute past) it,
//  shown as the custom start; one row per fill — the local
//  time, the market by its question when the positions named
//  it (else its short condition id, linked either way), maker
//  or taker, what was done to which outcome, price, sum,
//  amount, the data source, the transaction; "Show more"
//  with the cursor and the first page's window; the
//  presets (7 d, 30 d, 90 d an hour short of the limit) and
//  the custom start date opening a 30-day window; the market
//  filter — its chip, the condition_id parameter, the delete
//  that clears it, the empty text that names it; after a
//  statement timeout the "Show 7 d" shortcut beside the
//  retry (and not on the 7-day window already); the empty
//  window, the spinner and the other failures.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { HttpResponse } from 'msw';
import { given } from '../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { renderRouted } from '../../support/c/router';
import { headersOf, rowElements, rowsOf, section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import WalletFills from '@/systemPages/AdminPages/WalletDetail/WalletFills/WalletFills';


// The table's columns, in order
const COLUMNS = ['Time', 'Market', 'Role', 'Action', 'Price', 'Amount', 'Size', 'Source', 'Transaction'];

// The markets the positions grid reports up for the skilled
// trader — the open market's question and outcomes
const KNOWN_MARKETS = new Map([[f.MARKET_OPEN, { question: f.QUESTION_OPEN, outcomes: ['Yes', 'No'] }]]);

// What a statement timeout answers
const TIMEOUT = 'the query took too long — narrow the time window or the filters';







// -----------------------------------------------------------
// renderFills
// -----------------------------------------------------------
//
// Mounts the panel for an address on the wallet route (so a
// market link can be followed), the clock frozen at
// FIXTURE_NOW; the options pass the markets map, the market
// filter, its clear callback (a spy unless given) and the
// last activity, and the spy comes back with renderPage's
// result.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderFills({ address = f.WALLET_SHARP, markets = new Map(), marketFilter = null, onClearMarket = vi.fn(), lastActivity = f.at(-3 * 3600) } = {}) {
  freezeClock();
  const rendered = renderRouted(
    <WalletFills address={address} markets={markets} marketFilter={marketFilter} onClearMarket={onClearMarket} lastActivity={lastActivity} />,
    { route: `/wallets/${address}`, path: '/wallets/:address' },
  );
  return { ...rendered, onClearMarket };
}







// -----------------------------------------------------------
// panel
// -----------------------------------------------------------
//
// The "Fills" section.
//
// Used by:
//   - the helpers below and every test
// -----------------------------------------------------------

const panel = () => section('Fills');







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
// table
// -----------------------------------------------------------
//
// The fills table inside the panel.
//
// Used by:
//   - the row and loading tests
// -----------------------------------------------------------

const table = () => within(panel()).getByRole('table');







// -----------------------------------------------------------
// preset
// -----------------------------------------------------------
//
// One window toggle ("Period"), by its label.
//
// Used by:
//   - the window and timeout tests
// -----------------------------------------------------------

const preset = (name) => within(within(panel()).getByRole('group', { name: 'Period' })).getByRole('button', { name });







// -----------------------------------------------------------
// dateField
// -----------------------------------------------------------
//
// The custom start date ("From (30 d)").
//
// Used by:
//   - the window tests
// -----------------------------------------------------------

const dateField = () => within(panel()).getByLabelText('From (30 d)');







// -----------------------------------------------------------
// fills
// -----------------------------------------------------------
//
// Answers the fills route the way the default handler does —
// the wallet's pages by cursor — and hands back the list of
// requests that arrived.
//
// Used by:
//   - the request and window tests
// -----------------------------------------------------------

const fills = () => given.capture('get', '/wallets/:address/trades', ({ params, query }) => f.walletTrades(params.address, query.get('cursor')));







// -----------------------------------------------------------
// The first page
// -----------------------------------------------------------
//
// The default request and what its rows show: the columns,
// the market names, the links, the source, the count line,
// and the next page.
// -----------------------------------------------------------

describe('WalletFills — the first page', () => {

  it('titles the panel and says how long a window can be', () => {
    renderFills();
    expect(within(panel()).getByText('Fills of the orders the wallet signed; one window spans at most 90 days')).toBeInTheDocument();
  });


  it('asks for 100 fills of the API\'s 30-day window for a wallet that traded lately', async () => {
    const calls = fills();
    renderFills();
    await listed();
    expect(calls).toHaveLength(1);
    expect(calls[0].query).toEqual({ limit: '100' });
    expect(preset('30 d')).toHaveAttribute('aria-pressed', 'true');
  });


  it('names its columns', async () => {
    renderFills();
    await listed();
    expect(headersOf(table())).toEqual(COLUMNS);
  });


  it('shows the wallet\'s fills, naming the market by its question once the positions told it', async () => {
    renderFills({ markets: KNOWN_MARKETS });
    await listed();
    expect(rowsOf(table())).toEqual([
      ['2026-10-26 13:58:25', f.QUESTION_OPEN, 'Taker', 'Bought Yes', '41¢', '$820', '2,000', 'Chain', '0x000200…0002'],
      ['2026-10-26 11:00:00', f.QUESTION_OPEN, 'Taker', 'Bought Yes', '38¢', '$950', '2,500', 'Chain', '0x000600…0006'],
    ]);
    expect(within(table()).getAllByRole('link', { name: f.QUESTION_OPEN })[0]).toHaveAttribute('href', `/markets/${f.MARKET_OPEN}`);
  });


  it('names a market the positions have not reported by its short condition id, and its outcomes by number', async () => {
    renderFills();
    await listed();
    const [first] = rowsOf(table());
    expect(first[1]).toBe('0xa1a1…a1a1');
    expect(first[3]).toBe('Bought Outcome 1');
    expect(within(rowElements(table())[0]).getByRole('link', { name: '0xa1a1…a1a1' })).toHaveAttribute('href', `/markets/${f.MARKET_OPEN}`);
  });


  it('opens the market from the table', async () => {
    const { user } = renderFills({ markets: KNOWN_MARKETS });
    await listed();
    await user.click(within(table()).getAllByRole('link', { name: f.QUESTION_OPEN })[0]);
    expect(await screen.findByText(`Other page: /markets/${f.MARKET_OPEN}`)).toBeInTheDocument();
  });


  it('says how many fills over which window, and that the window is complete', async () => {
    renderFills();
    await listed();
    expect(within(panel()).getByText(/^Showing/)).toHaveTextContent(/^Showing 2 fills · 2026-09-26 15:00 – 2026-10-26 14:00 · all fills of this period$/);
  });


  it('tells the historical tape from the chain in the source column', async () => {
    const body = f.walletTrades(f.WALLET_SHARP);
    body.trades[1].source = 'tape';
    given.json('get', '/wallets/:address/trades', body);
    renderFills();
    await listed();
    expect(within(table()).getByRole('columnheader', { name: 'Source' })).toHaveAttribute('title', 'Archive — the historical record (amounts rounded to cents); chain — decoded from Polygon (exact)');
    expect(rowsOf(table()).map((row) => row[7])).toEqual(['Chain', 'Archive']);
  });


  it('pages on with the cursor and the first page\'s window', async () => {
    const calls = fills();
    const { user } = renderFills({ address: f.WALLET_MAKER });
    await listed();
    expect(rowsOf(table())).toHaveLength(2);
    await user.click(within(panel()).getByRole('button', { name: 'Show more' }));
    await waitFor(() => expect(rowsOf(table())).toHaveLength(4));
    expect(calls[1].query).toEqual({ limit: '100', since: f.at(-30 * 86400), until: f.at(0), cursor: f.SECOND_PAGE });
  });
});







// -----------------------------------------------------------
// The window
// -----------------------------------------------------------
//
// The first window (the API's, or the month before an old
// wallet's last trade), the presets and the custom start.
// -----------------------------------------------------------

describe('WalletFills — the window', () => {

  it('opens an old wallet on the 30 days up to its last trade, shown as the custom start', async () => {
    const calls = fills();
    renderFills({ lastActivity: f.at(-60 * 86400) });
    await listed();
    // the last trade was on 27 August; a minute past it closes the window
    expect(calls[0].query).toEqual({ since: '2026-07-28T12:00:00Z', until: '2026-08-27T12:01:00Z', limit: '100' });
    expect(dateField()).toHaveValue('2026-07-28');
    for (const label of ['7 d', '30 d', '90 d']) expect(preset(label)).toHaveAttribute('aria-pressed', 'false');
  });


  it('stays on the API\'s window for a wallet without a last trade', async () => {
    const calls = fills();
    renderFills({ lastActivity: null });
    await listed();
    expect(calls[0].query).toEqual({ limit: '100' });
  });


  it.each([
    ['7 d', { since: '2026-10-19T12:00:00Z', limit: '100' }],
    ['90 d', { since: '2026-07-28T13:00:00Z', limit: '100' }],
  ])('starts the "%s" window back from the moment it is picked', async (label, query) => {
    const calls = fills();
    const { user } = renderFills();
    await listed();
    await user.click(preset(label));
    await waitFor(() => expect(calls.at(-1).query).toEqual(query));
    expect(preset(label)).toHaveAttribute('aria-pressed', 'true');
  });


  it('leaves the 30-day window to the API', async () => {
    const calls = fills();
    const { user } = renderFills({ lastActivity: f.at(-60 * 86400) });
    await listed();
    await user.click(preset('30 d'));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ limit: '100' }));
    expect(dateField()).toHaveValue('');
  });


  it('opens a 30-day window from a chosen day\'s local midnight', async () => {
    const calls = fills();
    renderFills();
    await listed();
    fireEvent.change(dateField(), { target: { value: '2026-09-01' } });
    await waitFor(() => expect(calls.at(-1).query).toEqual({ since: '2026-08-31T21:00:00Z', until: '2026-09-30T21:00:00Z', limit: '100' }));
    expect(preset('30 d')).toHaveAttribute('aria-pressed', 'false');
  });


  it('goes back to the 30-day preset when the date is cleared', async () => {
    const calls = fills();
    renderFills();
    await listed();
    fireEvent.change(dateField(), { target: { value: '2026-09-01' } });
    await waitFor(() => expect(calls).toHaveLength(2));
    fireEvent.change(dateField(), { target: { value: '' } });
    await waitFor(() => expect(calls).toHaveLength(3));
    expect(calls[2].query).toEqual({ limit: '100' });
    expect(preset('30 d')).toHaveAttribute('aria-pressed', 'true');
  });


  it('offers no start date after today', () => {
    renderFills();
    expect(dateField()).toHaveAttribute('max', '2026-10-26');
  });
});







// -----------------------------------------------------------
// The market filter
// -----------------------------------------------------------
//
// The chip a positions row sets, the parameter it sends, its
// delete, and what an empty filtered window says.
// -----------------------------------------------------------

describe('WalletFills — the market filter', () => {

  it('narrows the fills to the market of the chip, named by its question', async () => {
    const calls = fills();
    renderFills({ marketFilter: { conditionId: f.MARKET_OPEN, question: f.QUESTION_OPEN }, markets: KNOWN_MARKETS });
    await listed();
    expect(within(panel()).getByText(`Market: ${f.QUESTION_OPEN}`)).toBeInTheDocument();
    expect(calls[0].query).toEqual({ condition_id: f.MARKET_OPEN, limit: '100' });
  });


  it('names the chip\'s market by its condition id when it has no question', () => {
    renderFills({ marketFilter: { conditionId: f.MARKET_UPDOWN, question: null } });
    expect(within(panel()).getByText(`Market: ${f.MARKET_UPDOWN}`)).toBeInTheDocument();
  });


  it('clears the filter with the chip\'s delete', async () => {
    const { user, onClearMarket } = renderFills({ marketFilter: { conditionId: f.MARKET_OPEN, question: f.QUESTION_OPEN } });
    await listed();
    await user.click(within(within(panel()).getByText(`Market: ${f.QUESTION_OPEN}`).parentElement).getByTestId('CancelIcon'));
    expect(onClearMarket).toHaveBeenCalledTimes(1);
  });


  it('says the wallet did not trade that market in the window', async () => {
    given.json('get', '/wallets/:address/trades', { ...f.walletTrades(f.WALLET_SHARP), trades: [], next_cursor: null });
    renderFills({ marketFilter: { conditionId: f.MARKET_RESOLVED, question: f.QUESTION_RESOLVED } });
    expect(await within(panel()).findByText('No fills')).toBeInTheDocument();
    expect(within(panel()).getByText('The wallet did not trade in this market in the chosen period.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// A slow wallet, empty windows and failures
// -----------------------------------------------------------
//
// The statement timeout's shortcut to the 7-day window, the
// empty window, the first page on its way, other failures.
// -----------------------------------------------------------

describe('WalletFills — timeouts, empty windows and failures', () => {

  it('offers "Show 7 d" beside the retry after a statement timeout, and it loads the lighter window', async () => {
    const calls = given.capture('get', '/wallets/:address/trades', ({ params, query }) => (query.get('since')
      ? f.walletTrades(params.address)
      : HttpResponse.json({ error: TIMEOUT }, { status: 503 })));
    const { user } = renderFills();
    await expectQueryError({ summary: SAYS.timeout, detail: TIMEOUT });
    expect(within(panel()).getByRole('button', { name: 'Try again' })).toBeInTheDocument();
    await user.click(within(panel()).getByRole('button', { name: 'Show 7 d' }));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ since: '2026-10-19T12:00:00Z', limit: '100' }));
    expect(await listed()).toBeInTheDocument();
    expect(preset('7 d')).toHaveAttribute('aria-pressed', 'true');
  });


  it('offers no shortcut when the 7-day window itself timed out', async () => {
    given.error('get', '/wallets/:address/trades', TIMEOUT, 503);
    const { user } = renderFills();
    await expectQueryError({ summary: SAYS.timeout, detail: TIMEOUT });
    await user.click(preset('7 d'));
    await settle(150);
    expect(within(panel()).getByText(SAYS.timeout)).toBeInTheDocument();
    expect(within(panel()).queryByRole('button', { name: 'Show 7 d' })).toBeNull();
  });


  it('offers no shortcut for another failure', async () => {
    given.error('get', '/wallets/:address/trades', 'internal server error', 500);
    renderFills();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(panel()).queryByRole('button', { name: 'Show 7 d' })).toBeNull();
  });


  it('says the wallet did not trade in the window, and to pick another', async () => {
    given.json('get', '/wallets/:address/trades', { ...f.walletTrades(f.WALLET_SHARP), trades: [], next_cursor: null });
    renderFills();
    expect(await within(panel()).findByText('No fills')).toBeInTheDocument();
    expect(within(panel()).getByText('The wallet did not trade in the chosen period — pick another period.')).toBeInTheDocument();
  });


  it('shows a spinner in the table while the first page is on its way', async () => {
    given.hang('get', '/wallets/:address/trades');
    renderFills();
    await settle(100);
    expect(within(table()).getByRole('progressbar')).toBeInTheDocument();
  });
});
