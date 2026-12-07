// -----------------------------------------------------------
//  [*] Tests — Signals: DecaySection, how fast the skilled
//  wallets' information is priced
//
//  The event study on the skilled wallets' taker fills,
//  against the backend double and fed the page root's decay
//  table through the real result-table hook: the edge at the
//  trade's own price and what a follower keeps after 5 min
//  and 1 h, with the half-life — and, for all main-market
//  trades, the study's reading of the residual — for the
//  card's own domain toggle and slice selector (a slice the
//  domain does not have falls back to all trades); every
//  group × horizon in the table view (trade-weighted rows
//  only, the half-life for the skilled group alone); the
//  empty, loading and failed card. Its backend contract runs
//  on the whole page (page-tables/).
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, optionsOf, pick, quietCharts, select, tableHeaders, tableRows } from '../../../support/f/edges';
import DecaySection from '@/systemPages/AdminPages/Edges/Signals/DecaySection/DecaySection';


// The card's title
const DECAY = 'How much edge is left for a follower';

// The main markets' all-trades takeaway
const MAIN_ALL = 'Skilled taker trades beat their own price by +0.34 pp [+0.24, +0.44] per share; a follower keeps +0.17 pp after 5 min and +0.17 pp after 1 h; half-life ≈ 4.6 min. By the study\'s estimate, the residual is about 1/5 of the spread and fees.';







// -----------------------------------------------------------
// renderDecay
// -----------------------------------------------------------
//
// The section as the page root mounts it — the root's decay
// table fetched with the app's own hook and handed down —
// on the signals page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderDecay() {
  return renderPage(
    <ResultTable study="signals" name="decay">{(decay) => <DecaySection decay={decay} />}</ResultTable>,
    { route: '/edges/signals' },
  );
}







// -----------------------------------------------------------
// The main markets
// -----------------------------------------------------------
//
// The default view: every main-market trade, skilled
// against the control and the bottom tier.
// -----------------------------------------------------------

describe('DecaySection — the main markets', () => {

  beforeEach(() => quietCharts());


  it('reads the skilled edge, what a follower keeps after 5 min and 1 h, and the half-life', async () => {
    renderDecay();
    const decay = await findCard(DECAY);
    expect(await within(decay).findByText(MAIN_ALL)).toBeInTheDocument();
    expect(within(decay).getByText('Edge per share, pp, before costs · Main markets · All trades · 95% CI bands')).toBeInTheDocument();
    expect(within(decay).getByText(/^Edge = long1 · \(outcome − price after h\): positive means the trade's direction was right\./)).toBeInTheDocument();
  });


  it('names the three groups in the legend', async () => {
    renderDecay();
    const decay = await findCard(DECAY);
    await within(decay).findByText(MAIN_ALL);
    expect(within(decay).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Skilled (top 5%)', 'Control (all takers)', 'Bottom 5%']);
  });


  it('lists each group\'s edge at every horizon, trade-weighted, the half-life for the skilled only', async () => {
    const { user } = renderDecay();
    const decay = await findCard(DECAY);
    await within(decay).findByText(MAIN_ALL);
    const table = await openTable(user, decay);
    expect(tableHeaders(table)).toEqual(['Group', 'Trades', 'Own price', '+1 min', '+5 min', '+15 min', '+1 h', '+6 h', '+24 h', 'Half-life']);
    expect(tableRows(table)).toEqual([
      ['Skilled (top 5%)', '2,127,542', '+0.34 pp', '+0.21 pp', '+0.17 pp', '+0.17 pp', '+0.17 pp', '+0.12 pp', '+0.10 pp', '≈ 4.6 min'],
      ['Control (all takers)', '1,009,265', '−0.46 pp', '−0.08 pp', '−0.08 pp', '−0.08 pp', '−0.08 pp', '−0.08 pp', '−0.08 pp', '—'],
      ['Bottom 5%', '2,201,800', '−0.45 pp', '−0.09 pp', '−0.09 pp', '−0.09 pp', '−0.09 pp', '−0.09 pp', '−0.09 pp', '—'],
    ]);
  });


  it('offers the slices the domain has, in display order, all trades first', async () => {
    const { user } = renderDecay();
    const decay = await findCard(DECAY);
    await within(decay).findByText(MAIN_ALL);
    expect(select('Slice', decay)).toHaveTextContent('All trades');
    expect(await optionsOf(user, 'Slice', decay)).toEqual(['All trades', 'Sports', 'Trade ≥ $10k']);
  });


  it('reads a slice without the study\'s note on the residual', async () => {
    const { user } = renderDecay();
    const decay = await findCard(DECAY);
    await within(decay).findByText(MAIN_ALL);
    await pick(user, 'Slice', 'Sports', decay);
    expect(within(decay).getByText('Skilled taker trades beat their own price by +0.23 pp [+0.08, +0.39] per share; a follower keeps +0.02 pp after 5 min and +0.02 pp after 1 h; half-life ≈ 9 s.')).toBeInTheDocument();
    expect(within(decay).getByText('Edge per share, pp, before costs · Main markets · Sports · 95% CI bands')).toBeInTheDocument();
    expect(tableRows(await openTable(user, decay)).map(([group]) => group)).toEqual(['Skilled (top 5%)']);
  });


  it('writes a half-life of half an hour in minutes', async () => {
    const { user } = renderDecay();
    const decay = await findCard(DECAY);
    await within(decay).findByText(MAIN_ALL);
    await pick(user, 'Slice', 'Trade ≥ $10k', decay);
    expect(within(decay).getByText(/; half-life ≈ 30\.0 min\.$/)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Crypto up/down
// -----------------------------------------------------------
//
// The other domain on the card's toggle.
// -----------------------------------------------------------

describe('DecaySection — crypto up/down', () => {

  beforeEach(() => quietCharts());


  it('switches to the up/down event study, its half-life in seconds', async () => {
    const { user } = renderDecay();
    const decay = await findCard(DECAY);
    await within(decay).findByText(MAIN_ALL);
    await user.click(within(decay).getByRole('button', { name: 'Crypto Up/Down' }));
    expect(within(decay).getByRole('button', { name: 'Crypto Up/Down' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(decay).getByText('Skilled taker trades beat their own price by +0.95 pp [+0.73, +1.19] per share; a follower keeps +0.04 pp after 5 min and +0.04 pp after 1 h; half-life ≈ 10 s.')).toBeInTheDocument();
    expect(within(decay).getByText('Edge per share, pp, before costs · Crypto Up/Down · All trades · 95% CI bands')).toBeInTheDocument();
    expect(tableRows(await openTable(user, decay))).toEqual([
      ['Skilled (top 5%)', '664,771', '+0.95 pp', '+0.04 pp', '+0.04 pp', '+0.04 pp', '+0.04 pp', '+0.04 pp', '+0.04 pp', '≈ 10 s'],
      ['Control (all takers)', '278,231', '+0.04 pp', '+0.02 pp', '+0.02 pp', '+0.02 pp', '+0.02 pp', '+0.02 pp', '+0.02 pp', '—'],
    ]);
  });


  it('falls back to all trades when the chosen slice is not in the domain', async () => {
    const { user } = renderDecay();
    const decay = await findCard(DECAY);
    await within(decay).findByText(MAIN_ALL);
    await pick(user, 'Slice', 'Sports', decay);
    await user.click(within(decay).getByRole('button', { name: 'Crypto Up/Down' }));
    expect(select('Slice', decay)).toHaveTextContent('All trades');
    expect(within(decay).getByText(/^Skilled taker trades beat their own price by \+0\.95 pp/)).toBeInTheDocument();
    await user.click(within(decay).getByRole('button', { name: 'Main markets' }));
    expect(select('Slice', decay)).toHaveTextContent('Sports');
  });
});







// -----------------------------------------------------------
// Missing values, empty, loading and failed
// -----------------------------------------------------------
//
// What the card does without the skilled row, a half-life or
// a CI — and without its table.
// -----------------------------------------------------------

describe('DecaySection — missing values, empty, loading and failed', () => {

  beforeEach(() => quietCharts());


  it('leaves the half-life out when the edge never halves, and writes a dash for an unknown bound', async () => {
    answerTable('signals', 'decay', (rows) => rows.map((row) => (row.domain === 'main' && row.group === 'top' && row.slice === 'all' && row.weight === 'trade' ? { ...row, half_life_s: null, own_lo: null } : row)));
    renderDecay();
    expect(await screen.findByText('Skilled taker trades beat their own price by +0.34 pp [—, +0.44] per share; a follower keeps +0.17 pp after 5 min and +0.17 pp after 1 h. By the study\'s estimate, the residual is about 1/5 of the spread and fees.')).toBeInTheDocument();
  });


  it('reads nothing for a slice without the skilled group', async () => {
    answerTable('signals', 'decay', (rows) => rows.filter((row) => !(row.domain === 'main' && row.group === 'top')));
    const { user } = renderDecay();
    const decay = await findCard(DECAY);
    await within(decay).findByRole('button', { name: 'Table' });
    expect(within(decay).queryByText(/^Skilled taker trades/)).toBeNull();
    expect(tableRows(await openTable(user, decay)).map(([group]) => group)).toEqual(['Control (all takers)', 'Bottom 5%']);
  });


  it('says "No data" for an empty table', async () => {
    answerTable('signals', 'decay', () => []);
    renderDecay();
    expect(await within(await findCard(DECAY)).findByText('No data')).toBeInTheDocument();
  });


  it('holds the spinner while the root\'s table is on its way and shows its failure', async () => {
    given.hang('get', '/edges/signals/results/decay');
    const { unmount } = renderDecay();
    expect(await within(await findCard(DECAY)).findByRole('progressbar')).toBeInTheDocument();
    unmount();
    given.error('get', '/edges/signals/results/decay', 'internal server error', 500);
    renderDecay();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(DECAY)).getByRole('alert')).toBeInTheDocument();
  });
});
