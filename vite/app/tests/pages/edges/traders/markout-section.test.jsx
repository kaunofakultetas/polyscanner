// -----------------------------------------------------------
//  [*] Tests — TraderTaxonomy › MarkoutSection ("Whose trades
//  are informed")
//
//  How a fill's value moves after it, per archetype, from
//  mo_by_archetype for the page's market group and the
//  card's role switch (taker / maker fills): the subtitle
//  naming the role and the group; the takeaway on the best
//  and the worst archetype at resolution and after an hour —
//  insider_like left out of it, since it is chosen from bets
//  that already won; the note saying so with its markout;
//  the table view, best first and insider_like kept — fills,
//  turnover and the markout at +5 min, +1 h, +1 d and at
//  resolution in signed basis points; the empty, loading and
//  failed states; and the backend contract matrix of the
//  table.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, showTable, tableWith } from '../../../support/e/research';
import MarkoutSection from '@/systemPages/AdminPages/Edges/TraderTaxonomy/MarkoutSection/MarkoutSection';


// The card's title
const TITLE = 'Whose trades are informed';

// The takeaway of taker fills outside crypto up/down
const TAKERS = 'By resolution, "Professional trader" taker fills earn +103 bp (+36 bp after 1 h), "Up/Down retail" fills −791 bp (already −437 bp after 1 h): the groups separate well before the outcome.';

// The note under the chart, before its ex-post sentence
const NOTE = 'The markout is the price h later (or the outcome) minus the fill price, in the fill\'s direction, in bp of volume, before fees.';







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section for a market group — outside crypto up/down
// unless the test names the other.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderSection(grp = 'other') {
  return renderPage(<MarkoutSection filters={{ grp }} />);
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------

describe('MarkoutSection — the card', () => {

  it('names the markout of the archetypes\' taker fills in the market group', async () => {
    renderSection();

    expect(within(card(TITLE)).getByText('Change in a fill\'s value up to resolution, bp of volume · the archetype\'s taker fills · non-Up/Down markets')).toBeInTheDocument();
    await screen.findByText(TAKERS);
  });


  it('asks for the markouts by archetype', async () => {
    const calls = given.capture('get', '/edges/:study/results/:name', ({ params }) => tableWith('traders', params.name));
    renderSection();
    await screen.findByText(TAKERS);

    expect(calls.map((call) => call.params)).toEqual([{ study: 'traders', name: 'mo_by_archetype' }]);
  });


  it('sets the best archetype against the worst — at resolution and an hour after the fill', async () => {
    renderSection();

    expect(await screen.findByText(TAKERS)).toBeInTheDocument();
  });


  it('keeps insider_like out of the takeaway and says why, with its markout', async () => {
    renderSection();
    await screen.findByText(TAKERS);

    expect(within(card(TITLE)).getByText(`${NOTE} "Insider-like" (+2984 bp) is in the table only: it is selected ex post, from bets that already won.`)).toBeInTheDocument();
  });


  it('says nothing of insider_like when the group has no such row', async () => {
    answerTable('traders', 'mo_by_archetype', (rows) => rows.filter((row) => row.archetype !== 'insider_like'));
    renderSection();
    await screen.findByText(TAKERS);

    expect(within(card(TITLE)).getByText(NOTE)).toBeInTheDocument();
  });


  it('reads the crypto up/down group\'s own markouts', async () => {
    renderSection('updown');

    expect(await screen.findByText('By resolution, "Up/Down bot" taker fills earn +90 bp (+91 bp after 1 h), "Casual trader" fills −1510 bp (already −863 bp after 1 h): the groups separate well before the outcome.')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText(/· crypto Up\/Down markets$/)).toBeInTheDocument();
    expect(within(card(TITLE)).getByText(`${NOTE} "Insider-like" (−4264 bp) is in the table only: it is selected ex post, from bets that already won.`)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The role switch
// -----------------------------------------------------------

describe('MarkoutSection — taker and maker fills', () => {

  it('starts on taker fills', async () => {
    renderSection();
    await screen.findByText(TAKERS);

    expect(within(card(TITLE)).getByRole('button', { name: 'Taker fills' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(card(TITLE)).getByRole('button', { name: 'Maker fills' })).toHaveAttribute('aria-pressed', 'false');
  });


  it('switches to maker fills — their subtitle, takeaway and note', async () => {
    const { user } = renderSection();
    await screen.findByText(TAKERS);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Maker fills' }));

    expect(await screen.findByText('By resolution, "Professional trader" maker fills earn +105 bp (+29 bp after 1 h), "Casual trader" fills −1112 bp (already +1 bp after 1 h): the groups separate well before the outcome.')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('Change in a fill\'s value up to resolution, bp of volume · the archetype\'s maker fills · non-Up/Down markets')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText(`${NOTE} "Insider-like" (+2161 bp) is in the table only: it is selected ex post, from bets that already won.`)).toBeInTheDocument();
  });


  it('stays on the chosen role when it is pressed again', async () => {
    const { user } = renderSection();
    await screen.findByText(TAKERS);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Taker fills' }));

    expect(within(card(TITLE)).getByRole('button', { name: 'Taker fills' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText(TAKERS)).toBeInTheDocument();
  });


  it('says there is no data for a role the group has no fills of', async () => {
    const { user } = renderSection('updown');
    await screen.findByText(/^By resolution, "Up\/Down bot"/);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Maker fills' }));

    expect(await within(card(TITLE)).findByText('No data')).toBeInTheDocument();
    expect(screen.queryByText(/^By resolution/)).toBeNull();
  });
});







// -----------------------------------------------------------
// The table view
// -----------------------------------------------------------

describe('MarkoutSection — the table view', () => {

  it('lists every archetype best first, insider_like included, with fills, turnover and markouts', async () => {
    const { user } = renderSection();
    await screen.findByText(TAKERS);

    const table = await showTable(user, TITLE);

    expect(headerTexts(table)).toEqual(['Archetype', 'Fills', 'Volume', '+5 min', '+1 h', '+1 d', 'Resolution']);
    expect(bodyRows(table)).toEqual([
      ['Insider-like· ex post', '4.6K', '$25.3M', '−54 bp', '+74 bp', '+1205 bp', '+2984 bp'],
      ['Professional trader', '35.4M', '$8.6B', '+26 bp', '+36 bp', '+63 bp', '+103 bp'],
      ['Market maker', '5.6M', '$665.4M', '+67 bp', '+74 bp', '+94 bp', '+94 bp'],
      ['Arbitrageur', '30M', '$1.6B', '+35 bp', '+40 bp', '+42 bp', '+60 bp'],
      ['Whale', '2.2M', '$5.5B', '−38 bp', '−20 bp', '−27 bp', '−18 bp'],
      ['Category specialist', '22M', '$2.3B', '−54 bp', '−63 bp', '−89 bp', '−95 bp'],
      ['Active retail', '74.6M', '$7.8B', '−51 bp', '−75 bp', '−107 bp', '−198 bp'],
      ['Up/Down bot', '1.1M', '$29.8M', '−65 bp', '−91 bp', '−241 bp', '−308 bp'],
      ['Casual trader', '18.7M', '$1.2B', '−59 bp', '−113 bp', '−285 bp', '−338 bp'],
      ['Up/Down retail', '2.2M', '$38.3M', '−309 bp', '−437 bp', '−544 bp', '−791 bp'],
    ]);
  });


  it('writes a missing markout as "—" and a zero without a sign', async () => {
    answerTable('traders', 'mo_by_archetype', (rows) => rows.map((row) => (row.archetype === 'whale' && row.role === 'taker' ? { ...row, bp_5m: null, bp_1d: 0 } : row)));
    const { user } = renderSection();
    await screen.findByText(TAKERS);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)[4]).toEqual(['Whale', '2.2M', '$5.5B', '—', '−20 bp', '0 bp', '−18 bp']);
  });


  it('writes a markout that rounds to zero without a sign — never "−0 bp" or "+0 bp"', async () => {
    answerTable('traders', 'mo_by_archetype', (rows) => rows.map((row) => (row.archetype === 'whale' && row.role === 'taker' ? { ...row, bp_5m: -0.4, bp_1d: 0.3 } : row)));
    const { user } = renderSection();
    await screen.findByText(TAKERS);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)[4]).toEqual(['Whale', '2.2M', '$5.5B', '0 bp', '−20 bp', '0 bp', '−18 bp']);
  });
});







// -----------------------------------------------------------
// The states
// -----------------------------------------------------------

describe('MarkoutSection — loading and failed', () => {

  it('spins while the markouts are on their way', async () => {
    given.hang('get', '/edges/:study/results/mo_by_archetype');
    renderSection();

    await settle(100);
    expect(within(card(TITLE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed table as the red error, and recovers on retry', async () => {
    given.sequence('get', '/edges/:study/results/mo_by_archetype', [{ status: 503, body: { error: 'the query took too long — narrow the time window or the filters' } }, { body: tableWith('traders', 'mo_by_archetype') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.timeout, detail: 'the query took too long — narrow the time window or the filters' });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(TAKERS)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The markout table under every answer it can get: a failure
// is the red QueryError in the card, the loading state its
// spinner, the data the takeaway.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/traders/results/mo_by_archetype',
  fixture: tableWith('traders', 'mo_by_archetype'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: TITLE }),
  loaded: async () => { expect(await screen.findByText(TAKERS)).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  loading: () => within(card(TITLE)).getByRole('progressbar'),
});
