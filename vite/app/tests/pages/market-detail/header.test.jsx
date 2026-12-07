// -----------------------------------------------------------
//  [*] Tests — Market page: the identity card (MarketHeader)
//
//  "Market details" on its own, fed the market document the
//  page hands it: the outcomes numbered with their ERC-1155
//  token ids (shortened, copyable) and the trophy on the
//  winner — the bare outcome names when the catalog carries
//  no tokens; the resolution as one sentence (the winner or
//  the split payout vector, the time and block of a chain
//  resolution, the source — "chain" or "catalog"), "Not
//  resolved yet" before one; the condition id; the event with
//  its dates (left out when it only repeats the question, and
//  for the chain-discovered up/down window, which has none);
//  the catalog source by name with the neg-risk note; and the
//  description — "—" when empty, collapsed beyond 320
//  characters behind "Show all" / "Show less".
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import MarketHeader from '@/systemPages/AdminPages/MarketDetail/MarketHeader/MarketHeader';


// The open market's token ids as the card shortens them
const OPEN_TOKENS = ['20006732…817548', '71321045…992563'];

// A description long enough to start collapsed
const LONG_DESCRIPTION = `${'This market resolves to "Yes" if the team reaches the Final Four. '.repeat(6)}Otherwise "No".`;







// -----------------------------------------------------------
// renderHeader
// -----------------------------------------------------------
//
// Draws the card for one market document — an edited copy of
// the fixture's when the test hands in an edit.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderHeader(id = f.MARKET_OPEN, edit = () => {}) {
  const market = f.marketDetail(id);
  edit(market);
  return renderPage(<MarketHeader market={market} />);
}







// -----------------------------------------------------------
// detailOf
// -----------------------------------------------------------
//
// The value of one labelled row of the card — the label
// column first, the value after it.
//
// Used by:
//   - outcomeLines (below), every test below
// -----------------------------------------------------------

const detailOf = (label) => within(section('Market details')).getByText(label, { exact: true }).parentElement.lastElementChild;







// -----------------------------------------------------------
// outcomeLines
// -----------------------------------------------------------
//
// The outcome rows of "Outcomes" as text.
//
// Used by:
//   - the outcome tests
// -----------------------------------------------------------

const outcomeLines = () => [...detailOf('Outcomes').firstElementChild.children].map((line) => line.textContent);







// -----------------------------------------------------------
// The outcomes
// -----------------------------------------------------------
//
// Each outcome with its token id, the winner's trophy, and
// the bare names when the catalog has no tokens.
// -----------------------------------------------------------

describe('MarketHeader — the outcomes', () => {

  it('numbers the outcomes and shows each one\'s token id, shortened and copyable', () => {
    renderHeader();
    expect(outcomeLines()).toEqual([`1.Yes${OPEN_TOKENS[0]}`, `2.No${OPEN_TOKENS[1]}`]);
    expect(within(detailOf('Outcomes')).getAllByRole('button', { name: 'Copy' })).toHaveLength(2);
  });


  it('puts the trophy on the winner of a resolved market', () => {
    renderHeader(f.MARKET_RESOLVED);
    const [yes, no] = detailOf('Outcomes').firstElementChild.children;
    expect(within(yes).getByText('Winner')).toBeInTheDocument();
    expect(within(no).queryByText('Winner')).toBeNull();
  });


  it('names Up and Down for the up/down window', () => {
    renderHeader(f.MARKET_UPDOWN);
    const [up, down] = outcomeLines();
    expect(up).toMatch(/^1\.Up83955612…/);
    expect(down).toMatch(/^2\.Down33156410…/);
  });


  it('falls back to the bare outcome names when the catalog carries no tokens', () => {
    renderHeader(f.MARKET_OPEN, (market) => { market.tokens = []; });
    expect(outcomeLines()).toEqual(['1.Yes', '2.No']);
    expect(within(detailOf('Outcomes')).queryByRole('button', { name: 'Copy' })).toBeNull();
  });
});







// -----------------------------------------------------------
// The resolution
// -----------------------------------------------------------
//
// The resolution sentence: none yet, a chain one, a catalog
// one, a split payout.
// -----------------------------------------------------------

describe('MarketHeader — the resolution', () => {

  it('says an open market is not resolved yet', () => {
    renderHeader();
    expect(detailOf('Resolution')).toHaveTextContent(/^Not resolved yet$/);
  });


  it('says who won a chain resolution, when (the viewer\'s time) and in which block', () => {
    renderHeader(f.MARKET_RESOLVED);
    expect(detailOf('Resolution')).toHaveTextContent(/^Resolved: "Yes" won · 2026-10-24 15:00 · block #96,330,112 \(source: chain\)$/);
  });


  it('says a catalog resolution\'s winner without the time and block it does not know', () => {
    renderHeader(f.MARKET_RESOLVED, (market) => { Object.assign(market.resolution, { source: 'catalog', resolved_at: null, resolved_block: null }); });
    expect(detailOf('Resolution')).toHaveTextContent(/^Resolved: "Yes" won \(source: catalog\)$/);
  });


  it('shows a split payout\'s vector instead of a winner, and no trophy', () => {
    renderHeader(f.MARKET_RESOLVED, (market) => { Object.assign(market.resolution, { payout_numerators: [1, 1], winning_index: null, winning_outcome: null }); });
    expect(detailOf('Resolution')).toHaveTextContent(/^Resolved: split payout \(1 : 1\) · 2026-10-24 15:00 · block #96,330,112 \(source: chain\)$/);
    expect(within(detailOf('Outcomes')).queryByText('Winner')).toBeNull();
  });
});







// -----------------------------------------------------------
// The ids, the event and the source
// -----------------------------------------------------------
//
// The condition id, the event's title (and when it is left
// out), the catalog source.
// -----------------------------------------------------------

describe('MarketHeader — the ids, the event and the source', () => {

  it('shows the condition id shortened, copyable', () => {
    renderHeader();
    expect(detailOf('Condition id')).toHaveTextContent('0xa1a1a1a1a1…a1a1a1a1a1');
    expect(within(detailOf('Condition id')).getByRole('button', { name: 'Copy' })).toBeInTheDocument();
  });


  it('names the event by its title', () => {
    renderHeader();
    expect(detailOf('Event')).toHaveTextContent(/^EuroLeague 2026–27 Final Four$/);
  });


  it('leaves out an untitled event — a neg-risk group prepared before the scanned range', () => {
    renderHeader(f.MARKET_OPEN, (market) => { market.event = { id: null, slug: null, title: null }; });
    expect(screen.queryByText('Event')).toBeNull();
  });


  it('leaves the event out when its title only repeats the question', () => {
    renderHeader(f.MARKET_OPEN, (market) => { market.event.title = f.QUESTION_OPEN; });
    expect(screen.queryByText('Event')).toBeNull();
  });


  it('leaves the event out for the chain-discovered up/down window, which has none', () => {
    renderHeader(f.MARKET_UPDOWN);
    expect(screen.queryByText('Event')).toBeNull();
  });


  it('names the catalog source, with the neg-risk note', () => {
    const { unmount } = renderHeader();
    expect(detailOf('Source')).toHaveTextContent(/^Polymarket Gamma catalog$/);
    unmount();
    renderHeader(f.MARKET_RESOLVED);
    expect(detailOf('Source')).toHaveTextContent(/^Polymarket Gamma catalog · neg-risk market$/);
  });


  it('says the up/down window was discovered on chain', () => {
    renderHeader(f.MARKET_UPDOWN);
    expect(detailOf('Source')).toHaveTextContent(/^Discovered on chain$/);
  });


  it('says a tape stub is known only from the tape\'s trades', () => {
    renderHeader(f.MARKET_OPEN, (market) => { market.source = 'tape'; });
    expect(detailOf('Source')).toHaveTextContent(/^Known only from tape trades$/);
  });


  it('shows a source it has no name for as the API sent it, and a missing one as "—"', () => {
    const { unmount } = renderHeader(f.MARKET_OPEN, (market) => { market.source = 'subgraph'; });
    expect(detailOf('Source')).toHaveTextContent(/^subgraph$/);
    unmount();
    renderHeader(f.MARKET_OPEN, (market) => { market.source = null; });
    expect(detailOf('Source')).toHaveTextContent(/^—$/);
  });
});







// -----------------------------------------------------------
// The description
// -----------------------------------------------------------
//
// The resolution rules: in full, empty, or collapsed behind
// "Show all".
// -----------------------------------------------------------

describe('MarketHeader — the description', () => {

  it('shows the resolution rules in full when they are short', () => {
    renderHeader();
    expect(detailOf('Description')).toHaveTextContent('This market resolves to "Yes" if Žalgiris Kaunas reach the 2027 EuroLeague Final Four. Otherwise it resolves to "No".');
    expect(screen.queryByRole('button', { name: 'Show all' })).toBeNull();
  });


  it('shows "—" for the up/down window\'s empty description', () => {
    renderHeader(f.MARKET_UPDOWN);
    expect(detailOf('Description')).toHaveTextContent(/^—$/);
  });


  it('collapses a long description to its first 320 characters behind "Show all"', () => {
    renderHeader(f.MARKET_OPEN, (market) => { market.description = LONG_DESCRIPTION; });
    const text = detailOf('Description').querySelector('p').textContent;
    expect(text).toBe(`${LONG_DESCRIPTION.slice(0, 320).trimEnd()}…`);
    expect(within(detailOf('Description')).getByRole('button', { name: 'Show all' })).toBeInTheDocument();
  });


  it('opens the whole description and collapses it again', async () => {
    const { user } = renderHeader(f.MARKET_OPEN, (market) => { market.description = LONG_DESCRIPTION; });
    await user.click(screen.getByRole('button', { name: 'Show all' }));
    expect(detailOf('Description').querySelector('p').textContent).toBe(LONG_DESCRIPTION);
    await user.click(screen.getByRole('button', { name: 'Show less' }));
    expect(detailOf('Description').querySelector('p').textContent).toMatch(/…$/);
  });


  it('titles the card "Market details"', () => {
    renderHeader();
    expect(screen.getByRole('heading', { level: 2, name: 'Market details' })).toBeInTheDocument();
  });
});
