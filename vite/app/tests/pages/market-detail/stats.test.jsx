// -----------------------------------------------------------
//  [*] Tests — Market page: the trading stats (MarketStats)
//
//  The six tiles beside the identity card, fed the market
//  document: the maker volume (compact, the exact sum on
//  hover), the maker fills and all fill rows (compact, exact
//  on hover), the last price in cents with the probability it
//  implies for the first outcome (named, or "Outcome 1"), the
//  first trade's day with its time, the last trade's age with
//  its time — for the open, the resolved and the up/down
//  market, a sub-cent price and missing values — and the
//  pending placeholder while the aggregates have not seen the
//  market (stats: null).
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { freezeClock } from '../../support/setup';
import { tileOf } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import MarketStats from '@/systemPages/AdminPages/MarketDetail/MarketStats/MarketStats';


// The tiles, in their order
const TILES = ['Volume', 'Trades', 'All rows', 'Last price', 'First trade', 'Last trade'];







// -----------------------------------------------------------
// renderStats
// -----------------------------------------------------------
//
// Draws the tiles of one market document (edited when the
// test says so), the clock frozen at FIXTURE_NOW for the
// ages.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderStats(id = f.MARKET_OPEN, edit = () => {}) {
  freezeClock();
  const market = f.marketDetail(id);
  edit(market);
  return renderPage(<MarketStats market={market} />);
}







// -----------------------------------------------------------
// read
// -----------------------------------------------------------
//
// One tile as a user reads it: its value, the value's
// tooltip and the grey line under it.
//
// Used by:
//   - the tile tests
// -----------------------------------------------------------

function read(label) {
  const tile = tileOf(label);
  return { value: tile.children[1].textContent, title: tile.children[1].getAttribute('title'), sub: tile.children[2]?.textContent ?? null };
}







// -----------------------------------------------------------
// The tiles
// -----------------------------------------------------------
//
// The six tiles of the open, the resolved and the up/down
// market, a sub-cent price and missing values.
// -----------------------------------------------------------

describe('MarketStats — the tiles', () => {

  it('shows six tiles in order', () => {
    renderStats();
    const tiles = TILES.map((label) => tileOf(label));
    for (let i = 1; i < tiles.length; i += 1) {
      expect(tiles[i - 1].compareDocumentPosition(tiles[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });


  it('shows the maker volume compact, the exact sum on hover', () => {
    renderStats();
    expect(read('Volume')).toEqual({ value: '$1.3M', title: '$1,284,530', sub: 'Sum of the maker trades, USD' });
  });


  it('counts the maker fills and all the fill rows, the exact counts on hover', () => {
    renderStats();
    expect(read('Trades')).toEqual({ value: '18.3K', title: '18,342', sub: 'Number of maker trades' });
    expect(read('All rows')).toEqual({ value: '29.3K', title: '29,347', sub: 'Maker + taker records' });
  });


  it('shows the last price in cents and the probability it implies for the first outcome', () => {
    renderStats();
    expect(read('Last price')).toEqual({ value: '41¢', title: null, sub: 'Probability of "Yes": 41.0%' });
  });


  it('dates the first trade by its day, the time under it', () => {
    renderStats();
    expect(read('First trade')).toEqual({ value: '2026-09-16', title: null, sub: '2026-09-16 15:00' });
  });


  it('gives the last trade\'s age, its time under it', () => {
    renderStats();
    expect(read('Last trade')).toEqual({ value: '1 min ago', title: null, sub: '2026-10-26 13:58' });
  });


  it('reads the resolved market: its volume and a price at the payout', () => {
    renderStats(f.MARKET_RESOLVED);
    expect(read('Volume').value).toBe('$532.1K');
    expect(read('Last price')).toMatchObject({ value: '99.8¢', sub: 'Probability of "Yes": 99.8%' });
    expect(read('Last trade').value).toBe('2 d ago');
  });


  it('names "Up" for the up/down window and counts its few fills in full', () => {
    renderStats(f.MARKET_UPDOWN);
    expect(read('Last price')).toMatchObject({ value: '63¢', sub: 'Probability of "Up": 63.0%' });
    expect(read('Trades')).toMatchObject({ value: '412', title: '412' });
    expect(read('Last trade').value).toBe('just now');
  });


  it('keeps two decimals for a sub-cent price', () => {
    renderStats(f.MARKET_OPEN, (market) => { market.stats.last_price1 = 0.0035; });
    expect(read('Last price')).toMatchObject({ value: '0.35¢', sub: 'Probability of "Yes": 0.4%' });
  });


  it('says "Outcome 1" when the market names no outcomes', () => {
    renderStats(f.MARKET_OPEN, (market) => { market.outcomes = []; });
    expect(read('Last price').sub).toBe('Probability of "Outcome 1": 41.0%');
  });


  it('shows "—" for every value the stats do not carry', () => {
    renderStats(f.MARKET_OPEN, (market) => {
      market.stats = { ...market.stats, volume_usd: null, n_fills: null, n_rows: null, last_price1: null, first_trade_at: null, last_trade_at: null };
    });
    for (const label of TILES) expect(read(label).value, label).toBe('—');
    expect(read('Last price').sub).toBe('Probability of "Yes": —');
  });
});







// -----------------------------------------------------------
// Before the aggregates have seen the market
// -----------------------------------------------------------
//
// A document without stats: the pending card in place of
// the tiles.
// -----------------------------------------------------------

describe('MarketStats — before the aggregates have seen the market', () => {

  it('explains that the stats are still being computed, and that the candles and fills work already', () => {
    renderStats(f.MARKET_OPEN, (market) => { market.stats = null; });
    expect(screen.getByText('The market statistics are still being computed')).toBeInTheDocument();
    expect(screen.getByText(/^The volume, the number of trades and the last price appear/)).toHaveTextContent(
      'The volume, the number of trades and the last price appear once the analytics aggregates are ready. The candles and the latest fills below work already.',
    );
    expect(screen.queryByText('Last price')).toBeNull();
  });
});
