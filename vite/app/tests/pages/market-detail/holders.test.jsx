// -----------------------------------------------------------
//  [*] Tests — Market page: the top holders (MarketHolders)
//
//  "Top holders" fed the market document: one table per
//  side — long (net long the first outcome) and short (net
//  long the second), each headed by its outcome's name
//  ("Outcome 1" / "Outcome 2" without names) — with the
//  place, the wallet linked to its page, the position in
//  tokens, the entry price in the side's OWN token (a "No"
//  holder paid 1 − vwap_short1), and the PnL signed with the
//  exact sum on hover and its kind: "marked" (at the last
//  price) while the market is open, "realized" once
//  resolved; a row click opens the wallet, an empty side
//  says so, and before the aggregates are ready the panel
//  explains the wait instead of the tables.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { renderRouted } from '../../support/c/router';
import { headersOf, rowElements, rowsOf, section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import MarketHolders from '@/systemPages/AdminPages/MarketDetail/MarketHolders/MarketHolders';


// The columns of both tables
const COLUMNS = ['#', 'Wallet', 'Position', 'Entry price', 'PnL'];







// -----------------------------------------------------------
// renderHolders
// -----------------------------------------------------------
//
// Draws the panel for one market document (edited when the
// test says so), mounted on the market's route so a row
// click can be followed.
//
// Used by:
//   - every test below but the missing-section one
// -----------------------------------------------------------

function renderHolders(id = f.MARKET_OPEN, edit = () => {}) {
  const market = f.marketDetail(id);
  edit(market);
  return renderRouted(<MarketHolders market={market} />, { route: `/markets/${id}`, path: '/markets/:conditionId' });
}







// -----------------------------------------------------------
// side
// -----------------------------------------------------------
//
// One of the two tables, found by the heading above it.
//
// Used by:
//   - the side, wallet and empty-side tests
// -----------------------------------------------------------

const side = (heading) => screen.getByRole('heading', { level: 3, name: heading }).parentElement.querySelector('table');







// -----------------------------------------------------------
// The two sides
// -----------------------------------------------------------
//
// The long and the short table of the open, the resolved
// and the up/down market, as a user reads them.
// -----------------------------------------------------------

describe('MarketHolders — the two sides', () => {

  it('titles the panel and says the PnL is net of the on-chain fees', () => {
    renderHolders();
    expect(within(section('Top holders')).getByText('The 20 largest net positions on each side · PnL net of on-chain fees')).toBeInTheDocument();
  });


  it('heads each side with the outcome it holds', () => {
    renderHolders();
    expect(screen.getByRole('heading', { level: 3, name: 'Long positions — "Yes"' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'Short positions — "No"' })).toBeInTheDocument();
  });


  it('names the columns, and says the entry price is in the side\'s own token', () => {
    renderHolders();
    const long = side('Long positions — "Yes"');
    expect(headersOf(long)).toEqual(COLUMNS);
    expect(within(long).getByRole('columnheader', { name: 'Entry price' })).toHaveAttribute('title', 'Average purchase price, in this side\'s own token');
  });


  it('lists the long holders of an open market with their marked PnL', () => {
    renderHolders();
    expect(rowsOf(side('Long positions — "Yes"'))).toEqual([
      ['1', '0x5a5a…5a5a', '25K', '35¢', '+$1.5Kmarked'],
      ['2', '0x7c7c…7c7c', '1,200', '45¢', '−$48.00marked'],
    ]);
  });


  it('lists a short holder with the size of the position and the price paid per "No"', () => {
    renderHolders();
    // short 8,000 at vwap_short1 0.425 — a "No" cost 1 − 0.425
    expect(rowsOf(side('Short positions — "No"'))).toEqual([['1', '0x6b6b…6b6b', '8,000', '57.5¢', '+$120marked']]);
  });


  it('says the PnL of a resolved market is realized', () => {
    renderHolders(f.MARKET_RESOLVED);
    expect(rowsOf(side('Long positions — "Yes"'))).toEqual([['1', '0x5a5a…5a5a', '10K', '62¢', '+$3.8Krealized']]);
    expect(rowsOf(side('Short positions — "No"'))).toEqual([['1', '0x7c7c…7c7c', '2,000', '35¢', '−$700realized']]);
  });


  it('gives the exact PnL on hover', () => {
    renderHolders();
    const [first] = rowElements(side('Long positions — "Yes"'));
    expect(within(first).getByText('+$1.5K')).toHaveAttribute('title', '+$1,500');
  });


  it('names Up and Down for the up/down window', () => {
    renderHolders(f.MARKET_UPDOWN);
    expect(rowsOf(side('Long positions — "Up"'))).toEqual([['1', '0x6b6b…6b6b', '900', '60¢', '+$27.00marked']]);
    expect(rowsOf(side('Short positions — "Down"'))).toEqual([['1', '0x7c7c…7c7c', '300', '61¢', '−$72.00marked']]);
  });


  it('says "Outcome 1" and "Outcome 2" when the market names no outcomes', () => {
    renderHolders(f.MARKET_OPEN, (market) => { market.outcomes = []; });
    expect(screen.getByRole('heading', { level: 3, name: 'Long positions — "Outcome 1"' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'Short positions — "Outcome 2"' })).toBeInTheDocument();
  });


  it('shows "—" for an entry price the ledger does not have, and no kind when the API sends none', () => {
    renderHolders(f.MARKET_OPEN, (market) => {
      Object.assign(market.holders.short[0], { vwap_short1: null, pnl_kind: null });
      market.holders.long[0].pnl_kind = 'estimated';
    });
    expect(rowsOf(side('Short positions — "No"'))).toEqual([['1', '0x6b6b…6b6b', '8,000', '—', '+$120']]);
    expect(rowsOf(side('Long positions — "Yes"'))[0][4]).toBe('+$1.5Kestimated');
  });
});







// -----------------------------------------------------------
// Into the wallets
// -----------------------------------------------------------
//
// Every holder's link and row click into their wallet.
// -----------------------------------------------------------

describe('MarketHolders — into the wallets', () => {

  it('links every holder to their wallet page', () => {
    renderHolders();
    expect(within(side('Long positions — "Yes"')).getByRole('link', { name: '0x5a5a…5a5a' })).toHaveAttribute('href', `/wallets/${f.WALLET_SHARP}`);
    expect(within(side('Short positions — "No"')).getByRole('link', { name: '0x6b6b…6b6b' })).toHaveAttribute('href', `/wallets/${f.WALLET_MAKER}`);
  });


  it('opens the wallet with a click anywhere on its row', async () => {
    const { user } = renderHolders();
    await user.click(within(rowElements(side('Short positions — "No"'))[0]).getByText('8,000'));
    expect(await screen.findByText(`Other page: /wallets/${f.WALLET_MAKER}`)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Empty sides and the bootstrap
// -----------------------------------------------------------
//
// A side without positions, and the wait while the
// aggregates have no holders yet.
// -----------------------------------------------------------

describe('MarketHolders — empty sides and the bootstrap', () => {

  it('says a side without open positions has no holders', () => {
    renderHolders(f.MARKET_OPEN, (market) => { market.holders.short = []; });
    const short = side('Short positions — "No"');
    expect(within(short).getByText('No holders')).toBeInTheDocument();
    expect(within(short).getByText('There are no open positions on this side.')).toBeInTheDocument();
  });


  it('explains the wait instead of the tables while the aggregates bootstrap', () => {
    renderHolders(f.MARKET_OPEN, (market) => { market.holders = { ready: false, long: [], short: [] }; });
    expect(screen.getByText('The holders are still being computed')).toBeInTheDocument();
    expect(screen.getByText(/^Positions by wallet appear/)).toHaveTextContent(
      'Positions by wallet appear once the initial analytics aggregate backfill finishes — then the 20 largest holders on each side show up here, with their PnL.',
    );
    expect(screen.queryByRole('table')).toBeNull();
  });


  it('shows the same wait for a document without a holders section', () => {
    const market = { ...f.marketDetail(f.MARKET_OPEN), holders: undefined };
    renderPage(<MarketHolders market={market} />);
    expect(screen.getByText('The holders are still being computed')).toBeInTheDocument();
  });
});
