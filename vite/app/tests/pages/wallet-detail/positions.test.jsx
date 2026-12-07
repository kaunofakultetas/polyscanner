// -----------------------------------------------------------
//  [*] Tests — Wallet page: the positions (WalletPositions)
//
//  "Positions" against the backend double (GET
//  /wallets/{address}?sort&limit&offset), mounted for an
//  address as the page mounts it, its two callbacks watched:
//  the first request (by PnL, 50 from offset 0); one grid row
//  per market the wallet traded — the question linked to the
//  market (the up/down window by its condition id) with its
//  category, the position in its own outcome's words
//  ("Closed" when flat), the entry price in the held side's
//  token, the cash flow and the PnL signed (realized /
//  marked), the volume, open or resolved, the last trade's age
//  with its time on hover, and the button that filters the
//  fills to that market; a row click opening the market; the
//  sort toggle (by PnL / the newest) and the fall-back to the
//  newest when ranking by PnL times out (503, said in an info
//  line); the server paging and the page size; each page's
//  markets reported up for the fills table; the not-ready and
//  empty lists, the progress bar and the red QueryError with
//  its retry.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { HttpResponse } from 'msw';
import { given } from '../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { renderRouted } from '../../support/c/router';
import { headersOf, rowElements, rowsOf, section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import WalletPositions from '@/systemPages/AdminPages/WalletDetail/WalletPositions/WalletPositions';


// The grid's columns (the last one is the fills button)
const COLUMNS = ['Market', 'Position', 'Entry price', 'Cash flow', 'Volume', 'PnL', 'Status', 'Last', ''];

// The skilled trader's positions by PnL as their rows read
// (the clock frozen at FIXTURE_NOW)
const SHARP_BY_PNL = [
  [`${f.QUESTION_RESOLVED}Economics`, '10K Yes', '62¢', '−$6.2K', '$6.4K', '+$3.8Krealized', 'Resolved', '5 d ago', ''],
  [`${f.QUESTION_OPEN}Sports`, '25K Yes', '35¢', '−$8.8K', '$9.1K', '+$1.5Kmarked', 'Open', '3 h ago', ''],
];







// -----------------------------------------------------------
// renderPositions
// -----------------------------------------------------------
//
// Mounts the panel for an address on the wallet route (so a
// row can be followed) with its two callbacks as spies, the
// clock frozen for the ages; hands back the spies with
// renderPage's result.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderPositions(address = f.WALLET_SHARP) {
  freezeClock();
  const onMarkets = vi.fn();
  const onShowFills = vi.fn();
  const rendered = renderRouted(<WalletPositions address={address} onMarkets={onMarkets} onShowFills={onShowFills} />, { route: `/wallets/${address}`, path: '/wallets/:address' });
  return { ...rendered, onMarkets, onShowFills };
}







// -----------------------------------------------------------
// listed
// -----------------------------------------------------------
//
// Waits for a row's question link — the resolved market's
// unless the test names another.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

const listed = (question = f.QUESTION_RESOLVED) => screen.findByRole('link', { name: question });







// -----------------------------------------------------------
// grid
// -----------------------------------------------------------
//
// The positions DataGrid inside the panel.
//
// Used by:
//   - the row, sorting and loading tests
// -----------------------------------------------------------

const grid = () => within(section('Positions')).getByRole('grid');







// -----------------------------------------------------------
// sortButton
// -----------------------------------------------------------
//
// One toggle of the sort switch ("Sort"), by its label.
//
// Used by:
//   - the sorting and paging tests
// -----------------------------------------------------------

const sortButton = (name) => within(screen.getByRole('group', { name: 'Sort' })).getByRole('button', { name });







// -----------------------------------------------------------
// positionsWith
// -----------------------------------------------------------
//
// Answers the wallet route with an edited copy of the
// fixture's document for the rest of the test.
//
// Used by:
//   - the flat-position, not-ready and empty tests
// -----------------------------------------------------------

function positionsWith(edit, address = f.WALLET_SHARP) {
  const body = f.walletDetail(address);
  edit(body);
  given.json('get', '/wallets/:address', body);
}







// -----------------------------------------------------------
// footer
// -----------------------------------------------------------
//
// The grid footer's "from–to of …" line.
//
// Used by:
//   - the paging tests
// -----------------------------------------------------------

const footer = () => within(section('Positions')).getByText(/^\d+–\d+ of /);







// -----------------------------------------------------------
// The rows
// -----------------------------------------------------------
//
// The default request and what each row shows, its links,
// its fills button and the markets reported up.
// -----------------------------------------------------------

describe('WalletPositions — the rows', () => {

  it('titles the panel and says the PnL is net of the fees from the V2 era on', async () => {
    renderPositions();
    await listed();
    expect(within(section('Positions')).getByText('Every market the wallet traded, with realized or marked PnL (net of on-chain fees; before 2026-04-28 without them)')).toBeInTheDocument();
  });


  it('asks for the first 50 positions by PnL', async () => {
    const calls = given.capture('get', '/wallets/:address', ({ params }) => f.walletDetail(params.address));
    renderPositions();
    await listed();
    expect(calls).toHaveLength(1);
    expect(calls[0].params.address).toBe(f.WALLET_SHARP);
    expect(calls[0].query).toEqual({ sort: 'pnl', limit: '50', offset: '0' });
  });


  it('names its columns', async () => {
    renderPositions();
    await listed();
    expect(headersOf(grid())).toEqual(COLUMNS);
  });


  it('shows the skilled trader\'s markets, the biggest PnL first', async () => {
    renderPositions();
    await listed();
    expect(rowsOf(grid())).toEqual(SHARP_BY_PNL);
  });


  it('names a short position by the outcome it holds, and its entry price in that outcome\'s token', async () => {
    renderPositions(f.WALLET_CASUAL);
    await listed(f.QUESTION_OPEN);
    expect(rowsOf(grid())).toEqual([
      [`${f.QUESTION_OPEN}Sports`, '1,200 Yes', '45¢', '−$540', '$540', '−$48.00marked', 'Open', '6 d ago', ''],
      [`${f.MARKET_UPDOWN}Crypto Up/Down`, '300 Down', '61¢', '+$117', '$117', '−$72.00marked', 'Open', '1 min ago', ''],
      [`${f.QUESTION_RESOLVED}Economics`, '2,000 No', '35¢', '+$1.3K', '$1.3K', '−$700realized', 'Resolved', '20 d ago', ''],
    ]);
  });


  it('shows the up/down window, which has no question, by its condition id', async () => {
    renderPositions(f.WALLET_MAKER);
    const link = await screen.findByRole('link', { name: f.MARKET_UPDOWN });
    expect(link).toHaveAttribute('href', `/markets/${f.MARKET_UPDOWN}`);
    expect(rowsOf(grid())[1].slice(1, 6)).toEqual(['900 Up', '60¢', '−$540', '$1.8K', '+$27.00marked']);
  });


  it('says "Closed" for a flat position and still shows the long side\'s entry price', async () => {
    positionsWith((body) => { Object.assign(body.positions.items[1], { position1: 0 }); });
    renderPositions();
    await listed();
    expect(rowsOf(grid())[1].slice(1, 3)).toEqual(['Closed', '35¢']);
  });


  it('gives the last trade\'s time on hover', async () => {
    renderPositions();
    await listed();
    expect(within(rowElements(grid())[0]).getByText('5 d ago')).toHaveAttribute('title', '2026-10-21 15:00');
  });


  it('links each question to its market, and a row click opens it', async () => {
    const { user } = renderPositions();
    const link = await listed();
    expect(link).toHaveAttribute('href', `/markets/${f.MARKET_RESOLVED}`);
    await user.click(within(rowElements(grid())[1]).getByText('Open'));
    expect(await screen.findByText(`Other page: /markets/${f.MARKET_OPEN}`)).toBeInTheDocument();
  });


  it('filters the fills to a market with its row button, without opening the market', async () => {
    const { user, onShowFills } = renderPositions();
    await listed();
    const buttons = within(grid()).getAllByRole('button', { name: 'Show the fills in this market' });
    expect(buttons).toHaveLength(2);
    await user.click(buttons[1]);
    expect(onShowFills).toHaveBeenCalledWith(f.MARKET_OPEN, f.QUESTION_OPEN);
    expect(screen.queryByText(/^Other page/)).toBeNull();
  });


  it('reports every loaded page\'s markets up, for the fills table to name them', async () => {
    const { onMarkets } = renderPositions();
    await listed();
    await waitFor(() => expect(onMarkets).toHaveBeenCalled());
    const items = onMarkets.mock.calls.at(-1)[0];
    expect(items.map((item) => [item.condition_id, item.question, item.outcomes])).toEqual([
      [f.MARKET_RESOLVED, f.QUESTION_RESOLVED, ['Yes', 'No']],
      [f.MARKET_OPEN, f.QUESTION_OPEN, ['Yes', 'No']],
    ]);
  });
});







// -----------------------------------------------------------
// Sorting
// -----------------------------------------------------------
//
// By PnL or by the newest trade — and the fall-back to the
// newest when the PnL ranking times out.
// -----------------------------------------------------------

describe('WalletPositions — sorting', () => {

  it('lists the newest trades first with "Most recent"', async () => {
    const calls = given.capture('get', '/wallets/:address', ({ params, query }) => f.walletDetail(params.address, { sort: query.get('sort') }));
    const { user } = renderPositions();
    await listed();
    expect(sortButton('By PnL')).toHaveAttribute('aria-pressed', 'true');
    await user.click(sortButton('Most recent'));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ sort: 'recent', limit: '50', offset: '0' }));
    await waitFor(() => expect(rowsOf(grid())[0][0]).toBe(`${f.QUESTION_OPEN}Sports`));
    expect(sortButton('Most recent')).toHaveAttribute('aria-pressed', 'true');
  });


  it('falls back to the newest when ranking by PnL times out, and says why', async () => {
    const calls = given.capture('get', '/wallets/:address', ({ params, query }) => (query.get('sort') === 'pnl'
      ? HttpResponse.json({ error: 'the query took too long — try sort=recent' }, { status: 503 })
      : f.walletDetail(params.address, { sort: 'recent' })));
    renderPositions();
    expect(await screen.findByText('There are too many positions to sort by PnL in time — showing the most recent instead.')).toBeInTheDocument();
    await waitFor(() => expect(calls.at(-1).query).toEqual({ sort: 'recent', limit: '50', offset: '0' }));
    expect(sortButton('Most recent')).toHaveAttribute('aria-pressed', 'true');
    expect(await listed(f.QUESTION_OPEN)).toBeInTheDocument();
    expect(screen.queryByText(SAYS.timeout)).toBeNull();
  });


  it('tries the PnL ranking again when asked, and falls back again while it still times out', async () => {
    const calls = given.capture('get', '/wallets/:address', ({ params, query }) => (query.get('sort') === 'pnl'
      ? HttpResponse.json({ error: 'the query took too long — try sort=recent' }, { status: 503 })
      : f.walletDetail(params.address, { sort: 'recent' })));
    const { user } = renderPositions();
    await screen.findByText(/^There are too many positions/);
    await listed(f.QUESTION_OPEN);
    await user.click(sortButton('By PnL'));
    await waitFor(() => expect(calls.filter((call) => call.query.sort === 'pnl')).toHaveLength(2));
    await waitFor(() => expect(sortButton('Most recent')).toHaveAttribute('aria-pressed', 'true'));
    expect(screen.getByText(/^There are too many positions/)).toBeInTheDocument();
  });


  it('lets the PnL ranking stand once it answers in time', async () => {
    let slow = true;
    given.capture('get', '/wallets/:address', ({ params, query }) => (query.get('sort') === 'pnl' && slow
      ? HttpResponse.json({ error: 'the query took too long — try sort=recent' }, { status: 503 })
      : f.walletDetail(params.address, { sort: query.get('sort') })));
    const { user } = renderPositions();
    await screen.findByText(/^There are too many positions/);
    slow = false;
    await user.click(sortButton('By PnL'));
    await waitFor(() => expect(screen.queryByText(/^There are too many positions/)).toBeNull());
    expect(await listed()).toBeInTheDocument();
    expect(sortButton('By PnL')).toHaveAttribute('aria-pressed', 'true');
  });


  it('keeps the sort when the pressed toggle is clicked again', async () => {
    const calls = given.capture('get', '/wallets/:address', ({ params }) => f.walletDetail(params.address));
    const { user } = renderPositions();
    await listed();
    await user.click(sortButton('By PnL'));
    await settle(100);
    expect(calls).toHaveLength(1);
    expect(sortButton('By PnL')).toHaveAttribute('aria-pressed', 'true');
  });
});







// -----------------------------------------------------------
// Paging
// -----------------------------------------------------------
//
// The server's pages by offset, the page size, and the first
// page again after a sort change.
// -----------------------------------------------------------

describe('WalletPositions — paging', () => {

  // A wallet with more positions than one page holds: page
  // one has the resolved market, page two the open one
  const twoPages = ({ params, query }) => {
    const body = f.walletDetail(params.address);
    const second = query.get('offset') !== '0';
    body.positions = { ...body.positions, offset: Number(query.get('offset')), has_more: !second, items: [body.positions.items[second ? 1 : 0]] };
    return body;
  };


  it('says there are more than the page shows while the API has more, and asks for the next page by offset', async () => {
    const calls = given.capture('get', '/wallets/:address', twoPages);
    const { user } = renderPositions();
    await listed();
    expect(footer()).toHaveTextContent('1–50 of more than 50');
    await user.click(within(section('Positions')).getByRole('button', { name: 'Go to next page' }));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ sort: 'pnl', limit: '50', offset: '50' }));
    expect(await listed(f.QUESTION_OPEN)).toBeInTheDocument();
    expect(footer()).toHaveTextContent('51–51 of 51');
  });


  it('asks for the chosen page size from the first page', async () => {
    const calls = given.capture('get', '/wallets/:address', twoPages);
    const { user } = renderPositions();
    await listed();
    // (the footer hides its page-size select below the sm
    // breakpoint, which jsdom's media queries never reach)
    await user.click(within(section('Positions')).getByRole('combobox', { name: /^Rows per page:/, hidden: true }));
    await user.click(await screen.findByRole('option', { name: '25' }));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ sort: 'pnl', limit: '25', offset: '0' }));
  });


  it('starts again from the first page when the sort changes', async () => {
    const calls = given.capture('get', '/wallets/:address', twoPages);
    const { user } = renderPositions();
    await listed();
    await user.click(within(section('Positions')).getByRole('button', { name: 'Go to next page' }));
    await waitFor(() => expect(calls.at(-1).query.offset).toBe('50'));
    await user.click(sortButton('Most recent'));
    await waitFor(() => expect(calls.at(-1).query).toEqual({ sort: 'recent', limit: '50', offset: '0' }));
  });
});







// -----------------------------------------------------------
// Not ready, empty and failed
// -----------------------------------------------------------
//
// While the aggregates bootstrap, without positions, while
// the first page loads, and when it fails.
// -----------------------------------------------------------

describe('WalletPositions — not ready, empty and failed', () => {

  it('says the positions are still being computed while the aggregates bootstrap', async () => {
    positionsWith((body) => { Object.assign(body, { ready: false, positions: { ...body.positions, items: [], has_more: false } }); });
    renderPositions();
    expect(await screen.findByText('The positions are still being computed')).toBeInTheDocument();
    expect(screen.getByText('The position list appears once the initial analytics aggregate backfill finishes. The fills below are shown already.')).toBeInTheDocument();
  });


  it('says the wallet has no positions yet', async () => {
    positionsWith((body) => { body.positions.items = []; });
    renderPositions();
    expect(await screen.findByText('No positions')).toBeInTheDocument();
    expect(screen.getByText('This wallet has no positions in any market yet.')).toBeInTheDocument();
  });


  it('shows the grid\'s progress bar while the first page is on its way', async () => {
    given.hang('get', '/wallets/:address');
    renderPositions();
    await settle(100);
    expect(within(grid()).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows the red QueryError above the grid for any other failure, and "Try again" loads the page', async () => {
    given.sequence('get', '/wallets/:address', [
      { status: 500, body: { error: 'internal server error' } },
      { body: f.walletDetail(f.WALLET_SHARP) },
    ]);
    const { user } = renderPositions();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    await user.click(within(section('Positions')).getByRole('button', { name: 'Try again' }));
    expect(await listed()).toBeInTheDocument();
  });
});
