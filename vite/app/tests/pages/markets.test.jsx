// -----------------------------------------------------------
//  [*] Tests — Markets page (route /markets)
//
//  The traded-market list against the backend double, mounted
//  on /markets as the guard renders it, the router's address
//  read from a probe beside it: the heading and the tab
//  title; the first request (by volume, 50 from offset 0, no
//  filter sent); one grid row per market — the question
//  linked to its page (the up/down window, which has no
//  question, by its condition id), the outcomes and a
//  neg-risk badge under it, the category, open / resolved
//  with the winner (or "split payout" when none won), the
//  last price in cents with the outcome it prices, the volume
//  compact with the exact sum on hover, the fill count, the
//  last trade's age with its time on hover — a row click
//  opening the market, column clicks sorting nothing (the
//  server sorts); the search — debounced, 3+ characters,
//  trimmed, a pasted condition id offered and opened with
//  Enter, the URL followed when it changes from outside, a
//  late search merged into a filter picked meanwhile; the
//  category, status and sort filters — written to the URL
//  (defaults left out), sent as query parameters, read back
//  from a pasted link, every change back on page one, junk
//  page, size, status and sort ignored; the server paging —
//  "of more than" while has_more, the next and previous
//  pages as offsets, the page size, the stop at the API's
//  10,000 offset cap, the previous page kept while the next
//  loads; the not-ready list (ready: false), the empty one,
//  the red QueryError with its retry; and the backend
//  contract of GET /markets, rows without a condition id
//  among its variants.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { Link } from 'react-router-dom';
import { given } from '../support/backend/server';
import { describeEndpointContract, expectQueryError, settle } from '../support/backend/contract';
import { freezeClock } from '../support/setup';
import { currentPath, currentQuery, renderRouted } from '../support/c/router';
import { holdRequests } from '../support/c/requests';
import { columnOf, headersOf, rowElements, rowsOf } from '../support/c/reading';
import * as f from '../support/backend/fixtures';
import Markets from '@/systemPages/AdminPages/Markets/Markets';


// The grid's columns, in order
const COLUMNS = ['Market', 'Category', 'Status', 'Price', 'Volume', 'Trades', 'Last trade'];

// The three fixture markets as their rows read (the clock
// frozen at FIXTURE_NOW)
const ROWS = [
  [`${f.QUESTION_OPEN}Yes / No`, 'Sports', 'Open', '41¢ Yes', '$1.3M', '18.3K', '1 min ago'],
  [`${f.QUESTION_RESOLVED}Yes / NoNeg-risk`, 'Economics', 'Resolved · Yes', '99.8¢ Yes', '$532.1K', '6.1K', '2 d ago'],
  [`${f.MARKET_UPDOWN}Up / Down`, 'Crypto Up/Down', 'Open', '63¢ Up', '$18.5K', '412', 'just now'],
];

// The categories of the filter, in the dropdown's order
const CATEGORY_OPTIONS = [
  'All categories', 'Politics', 'Sports', 'Crypto Up/Down', 'Other crypto', 'Economics', 'Culture', 'Weather', 'Other',
];







// -----------------------------------------------------------
// renderMarkets
// -----------------------------------------------------------
//
// Mounts the page on /markets as the guard renders it, at the
// route given (query and all), next to the location probe; a
// test may hand in its own element around the page (a link
// that moves the URL from outside).
//
// Used by:
//   - every test below and the contract matrix
// -----------------------------------------------------------

const renderMarkets = (route = '/markets', element = <Markets authData={f.me()} />) => renderRouted(element, { route, path: '/markets' });







// -----------------------------------------------------------
// listed
// -----------------------------------------------------------
//
// Waits for the fixture's first question to be on screen —
// the list has arrived.
//
// Used by:
//   - most tests below, the contract matrix
// -----------------------------------------------------------

const listed = () => screen.findByRole('link', { name: f.QUESTION_OPEN });







// -----------------------------------------------------------
// grid
// -----------------------------------------------------------
//
// The market list's DataGrid.
//
// Used by:
//   - the list, search, filter and paging tests
// -----------------------------------------------------------

const grid = () => screen.getByRole('grid');







// -----------------------------------------------------------
// searchField
// -----------------------------------------------------------
//
// The question search, by its accessible name.
//
// Used by:
//   - the search and filter tests, the contract matrix
// -----------------------------------------------------------

const searchField = () => screen.getByRole('textbox', { name: 'Search markets' });







// -----------------------------------------------------------
// statusButton
// -----------------------------------------------------------
//
// One toggle of the status switch ("Status"), by its label.
//
// Used by:
//   - the search and filter tests
// -----------------------------------------------------------

const statusButton = (name) => within(screen.getByRole('group', { name: 'Status' })).getByRole('button', { name });







// -----------------------------------------------------------
// choose
// -----------------------------------------------------------
//
// Opens a select by its label and picks an option, then waits
// for the menu to close — an open menu hides the rest of the
// page from role queries. The grid footer hides its page-size
// select below the sm breakpoint, which jsdom's media queries
// never reach, so hidden controls are found too.
//
// Used by:
//   - the category, sort and page-size tests
// -----------------------------------------------------------

async function choose(user, label, option) {
  await user.click(screen.getByRole('combobox', { name: new RegExp(`^${label}`), hidden: true }));
  await user.click(await screen.findByRole('option', { name: option }));
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
}







// -----------------------------------------------------------
// listWith
// -----------------------------------------------------------
//
// Answers /markets with an edited copy of the fixture's list
// for the rest of the test.
//
// Used by:
//   - the status and outcome tests of the list
// -----------------------------------------------------------

function listWith(edit) {
  const body = f.marketList();
  edit(body);
  given.json('get', '/markets', body);
}







// -----------------------------------------------------------
// footer
// -----------------------------------------------------------
//
// The grid footer's "from–to of …" line.
//
// Used by:
//   - the list and paging tests
// -----------------------------------------------------------

const footer = () => screen.getByText(/^\d+–\d+ of /);







// -----------------------------------------------------------
// The list
// -----------------------------------------------------------
//
// The rows of the default list: the columns, the values as a
// user reads them, the links and the row click into the
// markets, the status and outcome edge cases, the footer.
// -----------------------------------------------------------

describe('Markets — the list', () => {

  it('is titled "Markets" — on the page and in the tab', async () => {
    renderMarkets();
    expect(screen.getByRole('heading', { level: 1, name: 'Markets' })).toBeInTheDocument();
    expect(screen.getByText('All traded Polymarket markets with their trading statistics')).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe('Markets · Polyscanner'));
    await listed();
  });


  it('asks for the first 50 markets by volume, sending no filter at all', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    renderMarkets();
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query).toEqual({ sort: 'volume', limit: '50', offset: '0' });
  });


  it('names its columns', async () => {
    renderMarkets();
    await listed();
    expect(headersOf(grid())).toEqual(COLUMNS);
  });


  it('shows a row per market: question and outcomes, category, status, price, volume, fills, last trade', async () => {
    freezeClock();
    renderMarkets();
    await listed();
    expect(rowsOf(grid())).toEqual(ROWS);
  });


  it('gives the exact volume and the time of the last trade on hover', async () => {
    freezeClock();
    renderMarkets();
    await listed();
    const [first] = rowElements(grid());
    expect(within(first).getByText('$1.3M')).toHaveAttribute('title', '$1,284,530');
    expect(within(first).getByText('1 min ago')).toHaveAttribute('title', '2026-10-26 13:58');
  });


  it('links each question to its market page, the whole question as the tooltip', async () => {
    renderMarkets();
    const link = await listed();
    expect(link).toHaveAttribute('href', `/markets/${f.MARKET_OPEN}`);
    expect(link).toHaveAttribute('title', f.QUESTION_OPEN);
  });


  it('shows the up/down window, which has no question, by its condition id — linked the same way', async () => {
    renderMarkets();
    const link = await screen.findByRole('link', { name: f.MARKET_UPDOWN });
    expect(link).toHaveAttribute('href', `/markets/${f.MARKET_UPDOWN}`);
    expect(link).toHaveAttribute('title', f.MARKET_UPDOWN);
  });


  it('opens a market with a click anywhere on its row', async () => {
    const { user } = renderMarkets();
    await listed();
    await user.click(within(rowElements(grid())[1]).getByText('Economics'));
    expect(await screen.findByText(`Other page: /markets/${f.MARKET_RESOLVED}`)).toBeInTheDocument();
    expect(currentPath()).toBe(`/markets/${f.MARKET_RESOLVED}`);
  });


  it('opens a market through its question link', async () => {
    const { user } = renderMarkets();
    await user.click(await listed());
    expect(await screen.findByText(`Other page: /markets/${f.MARKET_OPEN}`)).toBeInTheDocument();
  });


  it('says "Resolved · split payout" for a split payout, and names an outcome past the list by its number', async () => {
    listWith((body) => {
      Object.assign(body.markets[1], { winning_index: null });
      Object.assign(body.markets[0], { status: 'resolved', winning_index: 2, resolved_at: f.at(-3600) });
    });
    renderMarkets();
    await listed();
    expect(columnOf(grid(), 'Status')).toEqual(['Resolved · Outcome 3', 'Resolved · split payout', 'Open']);
  });


  it('gives a resolved market\'s resolution time as the status tooltip', async () => {
    renderMarkets();
    await listed();
    // two days ago is still summer time in Vilnius (UTC+3)
    expect(within(rowElements(grid())[1]).getByText('Resolved · Yes')).toHaveAttribute('title', '2026-10-24 15:00');
  });


  it('shows a dash for a market without outcomes', async () => {
    listWith((body) => { body.markets[2].outcomes = []; });
    renderMarkets();
    await listed();
    expect(columnOf(grid(), 'Market')[2]).toBe(`${f.MARKET_UPDOWN}—`);
  });


  it('counts the rows of the last page in the footer', async () => {
    renderMarkets();
    await listed();
    expect(footer()).toHaveTextContent('1–3 of 3');
  });


  it('sorts nothing on a column click — sorting is the server\'s, by the sort select', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await user.click(screen.getByRole('columnheader', { name: 'Volume' }));
    await settle(100);
    expect(columnOf(grid(), 'Volume')).toEqual(['$1.3M', '$532.1K', '$18.5K']);
    expect(calls).toHaveLength(1);
  });
});







// -----------------------------------------------------------
// Searching
// -----------------------------------------------------------
//
// The question search: 400 ms after the last keystroke, 3 to
// 200 characters, trimmed, merged into whatever was picked
// meanwhile; a pasted condition id is a shortcut to its
// market instead.
// -----------------------------------------------------------

describe('Markets — searching', () => {

  it('searches by question 400 ms after the last keystroke and writes the search to the URL', async () => {
    const calls = given.capture('get', '/markets', ({ query }) => {
      const body = f.marketList();
      body.markets = body.markets.filter((m) => !query.get('q') || (m.question ?? '').includes(query.get('q')));
      return body;
    });
    const { user } = renderMarkets();
    await listed();
    await user.type(searchField(), 'ECB');
    await waitFor(() => expect(calls.at(-1).query.q).toBe('ECB'));
    expect(calls.at(-1).query).toEqual({ q: 'ECB', sort: 'volume', limit: '50', offset: '0' });
    await waitFor(() => expect(rowsOf(grid())).toHaveLength(1));
    expect(screen.getByRole('link', { name: f.QUESTION_RESOLVED })).toBeInTheDocument();
    expect(currentQuery()).toEqual({ q: 'ECB' });
  });


  it('sends one search for fast typing — the last text, not every keystroke', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await user.type(searchField(), 'Žalgiris');
    await waitFor(() => expect(currentQuery()).toEqual({ q: 'Žalgiris' }));
    await settle(500);
    expect(calls.filter((call) => call.query.q).map((call) => call.query.q)).toEqual(['Žalgiris']);
  });


  it('asks for at least 3 characters and sends nothing shorter', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await user.type(searchField(), 'EC');
    expect(screen.getByText('Type at least 3 characters')).toBeInTheDocument();
    await settle(600);
    expect(calls).toHaveLength(1);
    expect(currentQuery()).toEqual({});
  });


  it('clears the search when the text drops under 3 characters', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets('/markets?q=ECB');
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query.q).toBe('ECB');
    await user.type(searchField(), '{Backspace}');
    await waitFor(() => expect(currentQuery()).toEqual({}));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1].query.q).toBeUndefined();
  });


  it('trims the search before it goes out', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await user.type(searchField(), '  ECB  ');
    await waitFor(() => expect(calls.at(-1).query.q).toBe('ECB'));
    expect(currentQuery()).toEqual({ q: 'ECB' });
  });


  it('shows the search of a pasted link in the field and asks for it', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    renderMarkets(`/markets?q=${encodeURIComponent('Žalg')}`);
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query.q).toBe('Žalg');
    expect(searchField()).toHaveValue('Žalg');
  });


  it('offers to open a pasted condition id — whatever its case and spaces — and Enter opens that market', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await user.click(searchField());
    await user.paste(`  ${f.MARKET_UPDOWN.toUpperCase().replace('0X', '0x')} `);
    expect(screen.getByText('Press Enter to open this market')).toBeInTheDocument();
    await user.keyboard('{Enter}');
    expect(await screen.findByText(`Other page: /markets/${f.MARKET_UPDOWN}`)).toBeInTheDocument();
    expect(calls.filter((call) => call.query.q)).toEqual([]);
  });


  it('never searches by a pasted condition id', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await user.click(searchField());
    await user.paste(f.MARKET_OPEN);
    await settle(600);
    expect(calls).toHaveLength(1);
    expect(currentPath()).toBe('/markets');
  });


  it('does nothing on Enter in an ordinary search', async () => {
    const { user } = renderMarkets();
    await listed();
    await user.type(searchField(), 'ECB{Enter}');
    await waitFor(() => expect(currentQuery()).toEqual({ q: 'ECB' }));
    expect(currentPath()).toBe('/markets?q=ECB');
  });


  it('never lets a late search undo a filter picked meanwhile', async () => {
    const { user } = renderMarkets();
    await listed();
    await user.type(searchField(), 'ECB');
    await user.click(statusButton('Resolved'));
    await waitFor(() => expect(currentQuery()).toEqual({ q: 'ECB', status: 'resolved' }), { timeout: 1500 });
  });


  it('follows the URL when it changes from outside the field', async () => {
    const { user } = renderMarkets('/markets', (
      <>
        <Link to="/markets?q=Final">Another search</Link>
        <Markets authData={f.me()} />
      </>
    ));
    await listed();
    await user.click(screen.getByRole('link', { name: 'Another search' }));
    await waitFor(() => expect(searchField()).toHaveValue('Final'));
  });
});







// -----------------------------------------------------------
// Filters
// -----------------------------------------------------------
//
// Category, status and sort — each one in the URL (defaults
// left out) and in the request, every change back on the
// first page.
// -----------------------------------------------------------

describe('Markets — filters', () => {

  it('offers every category, "All categories" first', async () => {
    const { user } = renderMarkets();
    await listed();
    await user.click(screen.getByRole('combobox', { name: /^Category/ }));
    const options = await screen.findAllByRole('option');
    expect(options.map((option) => option.textContent)).toEqual(CATEGORY_OPTIONS);
    await user.keyboard('{Escape}');
  });


  it('filters by category — in the URL and in the request', async () => {
    const calls = given.capture('get', '/markets', ({ query }) => {
      const body = f.marketList();
      body.markets = body.markets.filter((m) => !query.get('category') || m.category === query.get('category'));
      return body;
    });
    const { user } = renderMarkets();
    await listed();
    await choose(user, 'Category', 'Economics');
    await waitFor(() => expect(calls.at(-1).query.category).toBe('economics'));
    expect(currentQuery()).toEqual({ category: 'economics' });
    await waitFor(() => expect(rowsOf(grid())).toHaveLength(1));
    expect(screen.getByRole('link', { name: f.QUESTION_RESOLVED })).toBeInTheDocument();
  });


  it('filters by status — the pressed toggle, the URL and the request', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    expect(statusButton('All')).toHaveAttribute('aria-pressed', 'true');
    await user.click(statusButton('Resolved'));
    expect(statusButton('Resolved')).toHaveAttribute('aria-pressed', 'true');
    expect(statusButton('All')).toHaveAttribute('aria-pressed', 'false');
    await waitFor(() => expect(calls.at(-1).query.status).toBe('resolved'));
    expect(currentQuery()).toEqual({ status: 'resolved' });
  });


  it('leaves the default status "All" out of the URL and the request', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await user.click(statusButton('Open'));
    await waitFor(() => expect(calls.at(-1).query.status).toBe('open'));
    await user.click(statusButton('All'));
    await waitFor(() => expect(calls.at(-1).query.status).toBeUndefined());
    expect(currentQuery()).toEqual({});
  });


  it('keeps the status when the pressed toggle is clicked again', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await user.click(statusButton('All'));
    await settle(100);
    expect(statusButton('All')).toHaveAttribute('aria-pressed', 'true');
    expect(calls).toHaveLength(1);
  });


  it('sorts by the latest trade instead of volume', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { user } = renderMarkets();
    await listed();
    await choose(user, 'Sort', 'By latest trade');
    await waitFor(() => expect(calls.at(-1).query.sort).toBe('recent'));
    expect(currentQuery()).toEqual({ sort: 'recent' });
  });


  it('reads every filter and the page from a pasted link, and shows them in the controls', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    renderMarkets('/markets?q=ECB&category=economics&status=resolved&sort=recent&page=1&size=25');
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query).toEqual({ q: 'ECB', category: 'economics', status: 'resolved', sort: 'recent', limit: '25', offset: '25' });
    expect(searchField()).toHaveValue('ECB');
    expect(screen.getByRole('combobox', { name: /^Category/ })).toHaveTextContent('Economics');
    expect(statusButton('Resolved')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('combobox', { name: /^Sort/ })).toHaveTextContent('By latest trade');
  });


  it('goes back to the first page when a filter changes', async () => {
    const calls = given.capture('get', '/markets', { ...f.marketList(), has_more: true });
    const { user } = renderMarkets('/markets?page=2');
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query.offset).toBe('100');
    await user.click(statusButton('Open'));
    await waitFor(() => expect(calls.at(-1).query.status).toBe('open'));
    expect(calls.at(-1).query.offset).toBe('0');
    expect(currentQuery()).toEqual({ status: 'open' });
  });


  it.each([
    ['a negative page and a size the grid does not offer', '/markets?page=-3&size=33'],
    ['a page that is no number', '/markets?page=abc'],
  ])('ignores %s in the URL', async (_, route) => {
    const calls = given.capture('get', '/markets', f.marketList());
    renderMarkets(route);
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query).toEqual({ sort: 'volume', limit: '50', offset: '0' });
  });


  it('ignores a junk status or sort from a pasted link', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    renderMarkets('/markets?status=junk&sort=newest');
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query).toEqual({ sort: 'volume', limit: '50', offset: '0' });
  });


  it.each([
    ['a category the API does not know', '/markets?category=astrology'],
    ['a search shorter than 3 characters', '/markets?q=ab'],
    ['a search of blanks', '/markets?q=%20%20%20%20'],
    ['a page beyond the offset cap', '/markets?page=201'],
    ['a page that is no whole number', '/markets?page=1.5'],
  ])('ignores %s from a pasted link — the API would refuse it', async (_, route) => {
    const calls = given.capture('get', '/markets', f.marketList());
    renderMarkets(route);
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query).toEqual({ sort: 'volume', limit: '50', offset: '0' });
  });


  it('reads a pasted category in capitals the way the API does', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    renderMarkets('/markets?category=Sports');
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query.category).toBe('sports');
  });
});







// -----------------------------------------------------------
// Paging
// -----------------------------------------------------------
//
// The API pages by limit / offset and has_more, with no
// total: the footer says "of more than" while more exist,
// and paging stops at the API's 10,000 offset cap.
// -----------------------------------------------------------

describe('Markets — paging', () => {

  it('says there are more than the page shows while the API has more, and offers the next page', async () => {
    given.json('get', '/markets', { ...f.marketList(), has_more: true });
    renderMarkets();
    await listed();
    expect(footer()).toHaveTextContent('1–50 of more than 50');
    expect(screen.getByRole('button', { name: 'Go to next page' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Go to previous page' })).toBeDisabled();
  });


  it('asks for offset 50 on the next page and writes the page to the URL', async () => {
    const calls = given.capture('get', '/markets', ({ query }) => ({ ...f.marketList(), has_more: query.get('offset') === '0' }));
    const { user } = renderMarkets();
    await listed();
    await user.click(screen.getByRole('button', { name: 'Go to next page' }));
    await waitFor(() => expect(calls.at(-1).query.offset).toBe('50'));
    expect(currentQuery()).toEqual({ page: '1' });
    await waitFor(() => expect(footer()).toHaveTextContent('51–53 of 53'));
  });


  it('goes back a page with "Go to previous page"', async () => {
    const calls = given.capture('get', '/markets', { ...f.marketList(), has_more: true });
    const { user } = renderMarkets('/markets?page=1');
    await listed();
    await user.click(screen.getByRole('button', { name: 'Go to previous page' }));
    await waitFor(() => expect(calls.at(-1).query.offset).toBe('0'));
    expect(currentQuery()).toEqual({});
  });


  it('disables "Go to next page" on the real last page', async () => {
    renderMarkets();
    await listed();
    expect(screen.getByRole('button', { name: 'Go to next page' })).toBeDisabled();
  });


  it('asks for the chosen page size from the first page, and writes it to the URL', async () => {
    const calls = given.capture('get', '/markets', { ...f.marketList(), has_more: true });
    const { user } = renderMarkets('/markets?page=2');
    await listed();
    await choose(user, 'Rows per page:', '25');
    await waitFor(() => expect(calls.at(-1).query.limit).toBe('25'));
    expect(calls.at(-1).query.offset).toBe('0');
    expect(currentQuery()).toEqual({ size: '25' });
  });


  it('pages up to the API\'s 10,000 offset cap and stops there, although more markets exist', async () => {
    const calls = given.capture('get', '/markets', { ...f.marketList(), has_more: true });
    const below = renderMarkets('/markets?page=199');
    await listed();
    expect(calls[0].query.offset).toBe('9950');
    expect(screen.getByRole('button', { name: 'Go to next page' })).toBeEnabled();
    below.unmount();

    renderMarkets('/markets?page=200');
    await listed();
    expect(calls[1].query.offset).toBe('10000');
    expect(screen.getByRole('button', { name: 'Go to next page' })).toBeDisabled();
    // the total stays unknown — more exist, they just cannot be paged to
    expect(footer()).toHaveTextContent(/of more than/);
  });


  it('keeps the previous page on screen while the next one loads', async () => {
    given.json('get', '/markets', { ...f.marketList(), has_more: true });
    const { user } = renderMarkets();
    await listed();
    holdRequests('get', '/markets');
    await user.click(screen.getByRole('button', { name: 'Go to next page' }));
    await settle(150);
    expect(rowsOf(grid())).toHaveLength(3);
    expect(screen.getByRole('link', { name: f.QUESTION_OPEN })).toBeInTheDocument();
    expect(within(grid()).getByRole('progressbar')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Not ready, empty and failed lists
// -----------------------------------------------------------
//
// While the aggregates bootstrap (ready: false), when the
// filters match nothing, when the request fails, and while
// it is still on its way.
// -----------------------------------------------------------

describe('Markets — not ready, empty and failed', () => {

  it('says the list is still being prepared while the aggregates bootstrap — and how to open a market meanwhile', async () => {
    given.json('get', '/markets', { ...f.marketList(), ready: false, markets: [] });
    renderMarkets();
    expect(await screen.findByText('The market list is still being prepared')).toBeInTheDocument();
    expect(screen.getByText(/^The list is built from the market statistics/)).toHaveTextContent(
      'The list is built from the market statistics, which are complete once the initial analytics aggregate backfill finishes. You can open a market right now, though — paste its condition id into the search field.',
    );
    expect(screen.getByRole('alert')).toHaveTextContent('The analytics aggregates are still being prepared — the market list may be incomplete until the initial backfill finishes.');
  });


  it('shows the partial list under the same notice', async () => {
    given.json('get', '/markets', { ...f.marketList(), ready: false, markets: f.marketSummaries().slice(0, 1) });
    renderMarkets();
    await listed();
    expect(rowsOf(grid())).toHaveLength(1);
    expect(screen.getByRole('alert')).toHaveTextContent(/^The analytics aggregates are still being prepared/);
  });


  it('says no market matches when the filters leave nothing', async () => {
    given.json('get', '/markets', { ...f.marketList(), markets: [] });
    renderMarkets('/markets?q=nothing');
    expect(await screen.findByText('No markets found')).toBeInTheDocument();
    expect(screen.getByText('No market matches the chosen filters — change the search phrase or the filters.')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
  });


  it('shows the red QueryError with the backend\'s sentence, and "Try again" loads the list', async () => {
    given.sequence('get', '/markets', [
      { status: 400, body: { error: 'q must be 3 to 200 characters long' } },
      { body: f.marketList() },
    ]);
    const { user } = renderMarkets();
    await expectQueryError({ summary: 'Bad request', detail: 'q must be 3 to 200 characters long' });
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await listed()).toBeInTheDocument();
    expect(screen.queryByText('Bad request')).toBeNull();
  });


  it('shows the grid\'s progress bar while the first page is on its way', async () => {
    given.hang('get', '/markets');
    renderMarkets();
    await settle(100);
    expect(within(grid()).getByRole('progressbar')).toBeInTheDocument();
    expect(screen.queryByText('No markets found')).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// Every response variant against GET /markets: its failure
// is the red QueryError above the grid, its loading the
// grid's progress bar, the filters and the heading standing
// throughout.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/markets',
  fixture: f.marketList(),
  route: '/markets',
  render: () => renderMarkets(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Markets' }) && searchField(),
  loaded: async () => {
    expect(await listed()).toBeInTheDocument();
  },
  failed: expectQueryError,
  loading: () => within(grid()).queryByRole('progressbar'),
});
