// -----------------------------------------------------------
//  [*] Tests — Market page (route /markets/:conditionId):
//  the page as a whole
//
//  The page around its sections, mounted on its route pattern
//  as the guard renders it: the condition id checked before
//  any request (0x + 64 hex, any case, trimmed — lowercased
//  for the API; anything else is "Invalid market id" with
//  the way back to the list), the spinner and the short id
//  in the breadcrumb while the document loads, the API's 404
//  as "Market not found" (both refusals naming the tab after
//  their message), any other failure as the red QueryError
//  under the breadcrumb with a retry; once loaded the
//  breadcrumb back to "Markets", the question as the heading
//  and the tab title (the short id
//  for the chain-discovered up/down window, which has none),
//  the chips — category (none while the stats are
//  missing), open / resolved with the winner / split payout /
//  closed but unresolved, neg-risk — and the sections in
//  order, each reading what it needs: the document, then its
//  candles, smart money and fills. Another market opened from
//  the navbar search replaces the page's data.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { currentPath, renderRouted } from '../../support/c/router';
import { watchRequests } from '../../support/c/requests';
import { resetCharts } from '../../support/c/lightweight-charts';
import * as f from '../../support/backend/fixtures';
import { shortHex } from '@/utils/format';
import MarketDetail from '@/systemPages/AdminPages/MarketDetail/MarketDetail';

vi.mock('lightweight-charts', () => import('../../support/c/lightweight-charts'));

beforeEach(() => {
  resetCharts();
});


// The up/down window's short id — its heading and tab title
const UPDOWN_TITLE = '0xc3c3c3c3…c3c3c3c3';

// The panel headings of a loaded market, in page order
const SECTIONS = ['Market details', 'Hourly candles', 'Top holders', 'Smart money', 'Latest fills'];







// -----------------------------------------------------------
// renderMarket
// -----------------------------------------------------------
//
// Mounts the page on /markets/:conditionId at the id given
// (or any route text), next to the location probe, as the
// guard renders it.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

const renderMarket = (id = f.MARKET_OPEN) => renderRouted(<MarketDetail authData={f.me()} />, { route: `/markets/${id}`, path: '/markets/:conditionId' });







// -----------------------------------------------------------
// shown
// -----------------------------------------------------------
//
// Waits for the market's heading — its question unless the
// test names another.
//
// Used by:
//   - the loaded-market, chip and bootstrap tests
// -----------------------------------------------------------

const shown = (name = f.QUESTION_OPEN) => screen.findByRole('heading', { level: 1, name });







// -----------------------------------------------------------
// marketWith
// -----------------------------------------------------------
//
// Answers one market's document with an edited copy of the
// fixture's for the rest of the test.
//
// Used by:
//   - the chip and bootstrap tests
// -----------------------------------------------------------

function marketWith(id, edit) {
  const body = f.marketDetail(id);
  edit(body);
  given.json('get', `/markets/${id}`, body);
}







// -----------------------------------------------------------
// breadcrumb
// -----------------------------------------------------------
//
// The "Breadcrumb" navigation above the heading.
//
// Used by:
//   - the id, loading and loaded-market tests
// -----------------------------------------------------------

const breadcrumb = () => screen.getByRole('navigation', { name: 'Breadcrumb' });







// -----------------------------------------------------------
// chips
// -----------------------------------------------------------
//
// The chips beside the question as text: the heading sits two
// levels inside the PageTitle row, the chips are the row's
// last box.
//
// Used by:
//   - the chip tests
// -----------------------------------------------------------

const chips = () => [...screen.getByRole('heading', { level: 1 }).parentElement.parentElement.parentElement.lastElementChild.children].map((chip) => chip.textContent);







// -----------------------------------------------------------
// The condition id
// -----------------------------------------------------------
//
// The route's id checked before any request, its case and
// spaces forgiven, and the API's 404 for one it does not
// know.
// -----------------------------------------------------------

describe('Market page — the condition id', () => {

  it.each([
    ['too short', '0x123'],
    ['without its 0x', 'a1'.repeat(32)],
    ['with a character that is no hex digit', `0x${'a1'.repeat(31)}zz`],
    ['a wallet address', f.WALLET_SHARP],
  ])('refuses an id that is %s before any request, with the way back to the list', async (_, id) => {
    const seen = watchRequests();
    renderMarket(id);
    expect(screen.getByText('Invalid market id')).toBeInTheDocument();
    expect(screen.getByText('A market condition id must be "0x" followed by 64 hexadecimal characters.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the market list' })).toHaveAttribute('href', '/markets');
    expect(within(breadcrumb()).getByText('Market')).toBeInTheDocument();
    await settle(100);
    expect(seen.filter((request) => request.startsWith('GET /markets'))).toEqual([]);
  });


  it('lowercases and trims an id in capitals before asking for it', async () => {
    const calls = given.capture('get', '/markets/:conditionId', f.marketDetail(f.MARKET_OPEN));
    renderMarket(encodeURIComponent(` ${f.MARKET_OPEN.toUpperCase().replace('0X', '0x')} `));
    await shown();
    expect(calls[0].params.conditionId).toBe(f.MARKET_OPEN);
  });


  it('says "Market not found" for a well-formed id the API does not know', async () => {
    renderMarket(f.MARKET_UNKNOWN);
    expect(await screen.findByText('Market not found')).toBeInTheDocument();
    expect(screen.getByText('There is no such market in the catalog. New markets appear once they are discovered on chain.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the market list' })).toHaveAttribute('href', '/markets');
    expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
  });


  it('leads back to the list from the refusal', async () => {
    const { user } = renderMarket('0x123');
    await user.click(screen.getByRole('link', { name: 'Go to the market list' }));
    expect(await screen.findByText('Other page: /markets')).toBeInTheDocument();
  });


  it('titles the tab for a market it cannot show', async () => {
    document.title = 'Markets · Polyscanner';
    renderMarket(f.MARKET_UNKNOWN);
    await screen.findByText('Market not found');
    await settle(100);
    expect(document.title).toBe('Market not found · Polyscanner');
  });


  it('titles the tab for an id it refuses', async () => {
    document.title = 'Markets · Polyscanner';
    renderMarket('0x123');
    await waitFor(() => expect(document.title).toBe('Invalid market id · Polyscanner'));
  });


  it('titles the tab with the market\'s short id when its read fails', async () => {
    document.title = 'Markets · Polyscanner';
    given.error('get', '/markets/:conditionId', 'internal server error', 500);
    renderMarket(f.MARKET_OPEN);
    await screen.findByText('Server error');
    await waitFor(() => expect(document.title).toBe(`${shortHex(f.MARKET_OPEN, 10, 8)} · Polyscanner`));
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// The page while the document is on its way, and when it
// fails.
// -----------------------------------------------------------

describe('Market page — loading and failures', () => {

  it('shows the spinner and the short id in the breadcrumb while the document loads', async () => {
    given.hang('get', '/markets/:conditionId');
    renderMarket();
    await settle(100);
    expect(screen.getByText('Loading the market…')).toBeInTheDocument();
    expect(within(breadcrumb()).getByText('0xa1a1a1a1…a1a1a1a1')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
  });


  it('asks nothing else while the document loads — every section waits for it', async () => {
    given.hang('get', '/markets/:conditionId');
    const seen = watchRequests();
    renderMarket();
    await settle(150);
    expect(seen.filter((request) => request.startsWith('GET /markets'))).toEqual([`GET /markets/${f.MARKET_OPEN}`]);
  });


  it('shows any other failure as the red QueryError under the breadcrumb, and the retry loads the market', async () => {
    given.sequence('get', '/markets/:conditionId', [
      { status: 500, body: { error: 'internal server error' } },
      { body: f.marketDetail(f.MARKET_OPEN) },
    ]);
    const { user } = renderMarket();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(breadcrumb()).getByText('0xa1a1a1a1…a1a1a1a1')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await shown()).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// A loaded market
// -----------------------------------------------------------
//
// The heading and the tab title, the breadcrumb, the
// sections in order and what they read, and another market
// opened from the navbar.
// -----------------------------------------------------------

describe('Market page — a loaded market', () => {

  it('heads the page with the question and titles the tab with it', async () => {
    renderMarket();
    expect(await shown()).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe(`${f.QUESTION_OPEN} · Polyscanner`));
  });


  it('leads back to the list from the breadcrumb, which repeats the question', async () => {
    const { user } = renderMarket();
    await shown();
    expect(breadcrumb()).toHaveTextContent(`Markets${f.QUESTION_OPEN}`);
    await user.click(within(breadcrumb()).getByRole('link', { name: 'Markets' }));
    expect(await screen.findByText('Other page: /markets')).toBeInTheDocument();
  });


  it('names the chain-discovered up/down window, which has no question, by its short id', async () => {
    renderMarket(f.MARKET_UPDOWN);
    expect(await shown(UPDOWN_TITLE)).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe(`${UPDOWN_TITLE} · Polyscanner`));
  });


  it('lays the sections out in order', async () => {
    renderMarket();
    await shown();
    const headings = SECTIONS.map((name) => screen.getByRole('heading', { level: 2, name }));
    for (let i = 1; i < headings.length; i += 1) {
      expect(headings[i - 1].compareDocumentPosition(headings[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });


  it('reads the document, then the candles, the smart money and the fills of that market', async () => {
    const seen = watchRequests();
    renderMarket();
    await shown();
    await waitFor(() => expect(seen).toContain(`GET /markets/${f.MARKET_OPEN}/trades?limit=100`));
    expect(seen.filter((request) => request.startsWith('GET /markets')).sort()).toEqual([
      `GET /markets/${f.MARKET_OPEN}`,
      `GET /markets/${f.MARKET_OPEN}/candles`,
      `GET /markets/${f.MARKET_OPEN}/smart-money`,
      `GET /markets/${f.MARKET_OPEN}/trades?limit=100`,
    ]);
  });


  it('opens another market from the navbar search and shows that one instead', async () => {
    const { user } = renderMarket();
    await shown();
    await user.click(screen.getByRole('textbox', { name: 'Wallet address or market condition id' }));
    await user.paste(f.MARKET_RESOLVED);
    await user.keyboard('{Enter}');
    expect(await shown(f.QUESTION_RESOLVED)).toBeInTheDocument();
    expect(currentPath()).toBe(`/markets/${f.MARKET_RESOLVED}`);
    expect(screen.queryByRole('heading', { level: 1, name: f.QUESTION_OPEN })).toBeNull();
  });
});







// -----------------------------------------------------------
// The chips beside the question
// -----------------------------------------------------------
//
// Category, open / resolved / closed, neg-risk — and no
// category while the stats are missing.
// -----------------------------------------------------------

describe('Market page — the chips', () => {

  it('marks an open market with its category and "Open"', async () => {
    renderMarket();
    await shown();
    expect(chips()).toEqual(['Sports', 'Open']);
  });


  it('marks a resolved market with its winner, and a neg-risk one as such', async () => {
    renderMarket(f.MARKET_RESOLVED);
    await shown(f.QUESTION_RESOLVED);
    expect(chips()).toEqual(['Economics', 'Resolved · Yes', 'Neg-risk']);
  });


  it('says "split payout" for a split payout', async () => {
    marketWith(f.MARKET_RESOLVED, (body) => { Object.assign(body.resolution, { payout_numerators: [1, 1], winning_index: null, winning_outcome: null }); });
    renderMarket(f.MARKET_RESOLVED);
    await shown(f.QUESTION_RESOLVED);
    expect(chips()).toContain('Resolved · split payout');
  });


  it('says a closed market without a resolution waits for one', async () => {
    marketWith(f.MARKET_OPEN, (body) => { body.closed = true; });
    renderMarket();
    await shown();
    expect(chips()).toEqual(['Sports', 'Closed, awaiting resolution']);
  });


  it('shows no category chip while the market has no stats yet, even when it has an event', async () => {
    marketWith(f.MARKET_RESOLVED, (body) => { body.stats = null; });
    renderMarket(f.MARKET_RESOLVED);
    await shown(f.QUESTION_RESOLVED);
    expect(chips()).toEqual(['Resolved · Yes', 'Neg-risk']);
  });


  it('shows no category chip for a market with neither stats nor an event', async () => {
    marketWith(f.MARKET_UPDOWN, (body) => { body.stats = null; });
    renderMarket(f.MARKET_UPDOWN);
    await shown(UPDOWN_TITLE);
    expect(chips()).toEqual(['Open']);
  });
});







// -----------------------------------------------------------
// While the aggregates bootstrap
// -----------------------------------------------------------
//
// A document without stats and holders: the sections that
// need them wait, the others work.
// -----------------------------------------------------------

describe('Market page — while the aggregates bootstrap', () => {

  it('renders the document without stats and holders, the other sections working', async () => {
    marketWith(f.MARKET_OPEN, (body) => { Object.assign(body, { ready: false, stats: null, holders: { ready: false, long: [], short: [] } }); });
    renderMarket();
    await shown();
    expect(screen.getByText('The market statistics are still being computed')).toBeInTheDocument();
    expect(screen.getByText('The holders are still being computed')).toBeInTheDocument();
    expect(await screen.findByText('Showing 5 fills · 2026-10-19 15:00 – 2026-10-26 14:00')).toBeInTheDocument();
  });
});
