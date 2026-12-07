// -----------------------------------------------------------
//  [*] Tests — Wallet page (route /wallets/:address): the
//  page as a whole
//
//  The page around its sections, mounted on its route pattern
//  as the guard renders it: the address checked before any
//  request (0x + 40 hex, any case, trimmed — lowercased for
//  the API; anything else is "Invalid wallet address" under
//  the plain "Wallet" heading, with the way to the
//  leaderboard), the API's 404 as "Wallet not found", the
//  spinner while the profile loads, any other failure as the
//  red QueryError with a retry; the profile read lightly
//  (sort=recent, limit=1) while the positions grid asks for
//  its own page; the heading and the tab title with the short
//  address, for each of the three wallets; the not-ready
//  notice (ready: false) with the fills working regardless;
//  a wallet without stats; and how the sections work
//  together — the fills start where the profile says the
//  wallet last traded, they name the markets the positions
//  reported, a positions row button filters them to that
//  market and scrolls down to them, its chip clears the
//  filter, and another wallet opened from the navbar starts
//  afresh.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { currentPath, renderRouted } from '../../support/c/router';
import { watchRequests } from '../../support/c/requests';
import { rowElements, section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import WalletDetail from '@/systemPages/AdminPages/WalletDetail/WalletDetail';


// The three wallets' headings
const TITLES = {
  [f.WALLET_SHARP]: 'Wallet 0x5a5a…5a5a',
  [f.WALLET_MAKER]: 'Wallet 0x6b6b…6b6b',
  [f.WALLET_CASUAL]: 'Wallet 0x7c7c…7c7c',
};







// -----------------------------------------------------------
// renderWallet
// -----------------------------------------------------------
//
// Mounts the page on /wallets/:address at the address given
// (or any route text) next to the location probe, as the
// guard renders it.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

const renderWallet = (address = f.WALLET_SHARP) => renderRouted(<WalletDetail authData={f.me()} />, { route: `/wallets/${address}`, path: '/wallets/:address' });







// -----------------------------------------------------------
// shown
// -----------------------------------------------------------
//
// Waits for the positions panel — the profile is in and the
// sections are drawn.
//
// Used by:
//   - the loading, loaded-wallet and failure tests
// -----------------------------------------------------------

const shown = () => screen.findByRole('heading', { level: 2, name: 'Positions' });







// -----------------------------------------------------------
// walletWith
// -----------------------------------------------------------
//
// Answers the wallet route with an edited copy of the
// fixture's document for the rest of the test — the profile
// and the positions grid both read it.
//
// Used by:
//   - the bootstrap and smart-default tests
// -----------------------------------------------------------

function walletWith(address, edit) {
  const body = f.walletDetail(address);
  edit(body);
  given.json('get', '/wallets/:address', body);
}







// -----------------------------------------------------------
// fillsPanel
// -----------------------------------------------------------
//
// The fills section ("Fills").
//
// Used by:
//   - fillsLine (below), the tests of the sections together
// -----------------------------------------------------------

const fillsPanel = () => section('Fills');







// -----------------------------------------------------------
// fillsLine
// -----------------------------------------------------------
//
// Waits for the fills section to be drawn and for its count
// line — its first page is in.
//
// Used by:
//   - the bootstrap test, the tests of the sections together
// -----------------------------------------------------------

async function fillsLine() {
  await screen.findByRole('heading', { level: 2, name: 'Fills' });
  return within(fillsPanel()).findByText(/^Showing \d+ fills/);
}







// -----------------------------------------------------------
// The address
// -----------------------------------------------------------
//
// The route's address checked before any request, its case
// and spaces forgiven, and the API's 404 for one it does not
// know.
// -----------------------------------------------------------

describe('Wallet page — the address', () => {

  it.each([
    ['too short', '0x123'],
    ['without its 0x', '5a'.repeat(20)],
    ['with a character that is no hex digit', `0x${'5a'.repeat(19)}zz`],
    ['a market condition id', f.MARKET_OPEN],
  ])('refuses an address that is %s before any request, with the way to the leaderboard', async (_, address) => {
    const seen = watchRequests();
    renderWallet(address);
    expect(screen.getByRole('heading', { level: 1, name: 'Wallet' })).toBeInTheDocument();
    expect(screen.getByText('Invalid wallet address')).toBeInTheDocument();
    expect(screen.getByText('A wallet address must be "0x" followed by 40 hexadecimal characters.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the leaderboard' })).toHaveAttribute('href', '/leaderboard');
    await waitFor(() => expect(document.title).toBe('Wallet · Polyscanner'));
    await settle(100);
    expect(seen.filter((request) => request.startsWith('GET /wallets'))).toEqual([]);
  });


  it('lowercases and trims an address in capitals before asking for it', async () => {
    const calls = given.capture('get', '/wallets/:address', ({ params }) => f.walletDetail(params.address));
    renderWallet(encodeURIComponent(` ${f.WALLET_SHARP.toUpperCase().replace('0X', '0x')} `));
    await shown();
    expect(calls.map((call) => call.params.address)).toEqual([f.WALLET_SHARP, f.WALLET_SHARP]);
    expect(screen.getByRole('heading', { level: 1, name: TITLES[f.WALLET_SHARP] })).toBeInTheDocument();
  });


  it('says "Wallet not found" for a well-formed address the API does not know', async () => {
    renderWallet(f.WALLET_UNKNOWN);
    expect(await screen.findByText('Wallet not found')).toBeInTheDocument();
    expect(screen.getByText('This wallet has neither stats nor positions — it has not signed any orders in Polymarket markets.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the leaderboard' })).toHaveAttribute('href', '/leaderboard');
  });


  it('leads to the leaderboard from the refusal', async () => {
    const { user } = renderWallet('0x123');
    await user.click(screen.getByRole('link', { name: 'Go to the leaderboard' }));
    expect(await screen.findByText('Other page: /leaderboard')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// The page while the profile is on its way, and when it
// fails.
// -----------------------------------------------------------

describe('Wallet page — loading and failures', () => {

  it('shows the heading and a spinner while the profile loads — no section yet', async () => {
    given.hang('get', '/wallets/:address');
    renderWallet();
    await settle(100);
    expect(screen.getByRole('heading', { level: 1, name: TITLES[f.WALLET_SHARP] })).toBeInTheDocument();
    expect(screen.getByText('Loading the wallet…')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 2 })).toBeNull();
  });


  it('shows any other failure as the red QueryError, and the retry loads the wallet', async () => {
    given.sequence('get', '/wallets/:address', [
      { status: 500, body: { error: 'internal server error' } },
      { body: f.walletDetail(f.WALLET_SHARP) },
    ]);
    const { user } = renderWallet();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await shown()).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// A loaded wallet
// -----------------------------------------------------------
//
// The heading and the tab title of each wallet, the two reads
// of the wallet route, the sections' order, the bootstrap and
// a wallet without stats.
// -----------------------------------------------------------

describe('Wallet page — a loaded wallet', () => {

  it.each(Object.entries(TITLES))('heads the page of %s with its short address and titles the tab with it', async (address, title) => {
    renderWallet(address);
    await shown();
    expect(screen.getByRole('heading', { level: 1, name: title })).toBeInTheDocument();
    expect(screen.getByText('The order signer\'s results, positions and fills')).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe(`${title} · Polyscanner`));
  });


  it('reads the profile lightly — the newest single position — while the grid asks for its own page', async () => {
    const calls = given.capture('get', '/wallets/:address', ({ params, query }) => f.walletDetail(params.address, { sort: query.get('sort'), limit: Number(query.get('limit')) }));
    renderWallet();
    await shown();
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls.map((call) => call.query)).toEqual([
      { sort: 'recent', limit: '1' },
      { sort: 'pnl', limit: '50', offset: '0' },
    ]);
  });


  it('lays the sections out in order: who, the results, the scores, the positions, the fills', async () => {
    renderWallet();
    await shown();
    const order = [
      screen.getByText(f.WALLET_SHARP),
      screen.getByText('PnL', { selector: 'span' }),
      screen.getByRole('heading', { level: 2, name: 'Research scores' }),
      screen.getByRole('heading', { level: 2, name: 'Positions' }),
      screen.getByRole('heading', { level: 2, name: 'Fills' }),
    ];
    for (let i = 1; i < order.length; i += 1) {
      expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });


  it('says the aggregates are still being prepared, and that the fills work already', async () => {
    walletWith(f.WALLET_SHARP, (body) => { Object.assign(body, { ready: false, stats: null, stats_note: 'no stats yet — wallet stats are rebuilt nightly', positions: { ...body.positions, items: [], has_more: false } }); });
    renderWallet();
    expect(await screen.findByText(/^The analytics aggregates are still being prepared/)).toHaveTextContent(
      'The analytics aggregates are still being prepared — positions and stats appear once the initial backfill finishes. The fills are shown already.',
    );
    expect(await fillsLine()).toBeInTheDocument();
    expect(screen.getByText('The positions are still being computed')).toBeInTheDocument();
  });


  it('shows a wallet the nightly rebuild has not reached: no stats, its positions all the same', async () => {
    given.json('get', '/wallets/:address', f.walletWithoutStats(f.WALLET_CASUAL));
    renderWallet(f.WALLET_CASUAL);
    expect(await screen.findByText('The wallet\'s stats are not computed yet')).toBeInTheDocument();
    await shown();
    expect(await within(section('Positions')).findByRole('link', { name: f.QUESTION_OPEN })).toBeInTheDocument();
    expect(screen.queryByText(/^The analytics aggregates are still being prepared/)).toBeNull();
  });
});







// -----------------------------------------------------------
// The sections together
// -----------------------------------------------------------
//
// The profile, the positions and the fills working together
// — the fills' first window, their market names, the market
// filter and another wallet.
// -----------------------------------------------------------

describe('Wallet page — the sections together', () => {

  it('starts the fills on the month before the last trade the profile reports', async () => {
    walletWith(f.WALLET_SHARP, (body) => { body.stats.last_at = f.at(-60 * 86400); });
    const trades = given.capture('get', '/wallets/:address/trades', ({ params }) => f.walletTrades(params.address));
    freezeClock();
    renderWallet();
    await fillsLine();
    expect(trades[0].query).toEqual({ since: '2026-07-28T12:00:00Z', until: '2026-08-27T12:01:00Z', limit: '100' });
  });


  it('names the fills\' markets by the questions the positions reported', async () => {
    renderWallet();
    await fillsLine();
    await waitFor(() => expect(within(fillsPanel()).getAllByRole('link', { name: f.QUESTION_OPEN }).length).toBe(2));
  });


  it('filters the fills to a market from its positions row, scrolling down to them', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const trades = given.capture('get', '/wallets/:address/trades', ({ params }) => f.walletTrades(params.address));
    const { user } = renderWallet();
    await screen.findByRole('link', { name: f.QUESTION_RESOLVED });
    const grid = within(section('Positions')).getByRole('grid');
    await user.click(within(rowElements(grid)[0]).getByRole('button', { name: 'Show the fills in this market' }));
    expect(await within(fillsPanel()).findByText(`Market: ${f.QUESTION_RESOLVED}`)).toBeInTheDocument();
    await waitFor(() => expect(trades.at(-1).query).toEqual({ condition_id: f.MARKET_RESOLVED, limit: '100' }));
    expect(scroll).toHaveBeenCalled();
    expect(scroll.mock.contexts.at(-1)).toContainElement(fillsPanel());
    expect(currentPath()).toBe(`/wallets/${f.WALLET_SHARP}`);
  });


  it('clears the market filter with the chip — all the wallet\'s fills again', async () => {
    const trades = given.capture('get', '/wallets/:address/trades', ({ params }) => f.walletTrades(params.address));
    const { user } = renderWallet();
    await screen.findByRole('link', { name: f.QUESTION_RESOLVED });
    const grid = within(section('Positions')).getByRole('grid');
    await user.click(within(rowElements(grid)[1]).getByRole('button', { name: 'Show the fills in this market' }));
    const chip = await within(fillsPanel()).findByText(`Market: ${f.QUESTION_OPEN}`);
    await user.click(within(chip.parentElement).getByTestId('CancelIcon'));
    await waitFor(() => expect(within(fillsPanel()).queryByText(/^Market:/)).toBeNull());
    await waitFor(() => expect(trades.at(-1).query).toEqual({ limit: '100' }));
  });


  it('starts afresh for another wallet opened from the navbar — its own profile, no filter carried over', async () => {
    const { user } = renderWallet();
    await screen.findByRole('link', { name: f.QUESTION_RESOLVED });
    const grid = within(section('Positions')).getByRole('grid');
    await user.click(within(rowElements(grid)[0]).getByRole('button', { name: 'Show the fills in this market' }));
    await within(fillsPanel()).findByText(/^Market:/);
    await user.click(screen.getByRole('textbox', { name: 'Wallet address or market condition id' }));
    await user.paste(f.WALLET_MAKER);
    await user.keyboard('{Enter}');
    expect(await screen.findByRole('heading', { level: 1, name: TITLES[f.WALLET_MAKER] })).toBeInTheDocument();
    expect(await screen.findByText('Market maker')).toBeInTheDocument();
    await fillsLine();
    expect(within(fillsPanel()).queryByText(/^Market:/)).toBeNull();
  });
});
