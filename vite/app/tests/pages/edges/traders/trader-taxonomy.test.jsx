// -----------------------------------------------------------
//  [*] Tests — TraderTaxonomy (/edges/traders, "Trader
//  taxonomy")
//
//  The trader taxonomy page as a whole against the backend
//  double: its placeholder layout while the traders study is
//  unpublished (two tiles as "—", the pending PnL card, no
//  table asked for); once published the verdict in plain
//  words; the four headline tiles — the share of profitable
//  wallets weighted by each archetype's wallets, the biggest
//  winner and loser archetype over all markets, the insider
//  test's ratio of fresh wallets' ≥ $10k longshots outside
//  crypto up/down with its verdict chip ("Significant",
//  "Not significant", "None") — "—" when a row is missing,
//  skeletons while loading, unmoved by the market group
//  filter; the sticky filter bar with its market-group
//  select and jump links; the sections under their headings,
//  switched to the chosen group; every result table to
//  browse; the report; the tab title; an insider row without
//  its ratio as "—". Then the backend contract matrices of
//  the study and of its result tables (all failing the same
//  way at once).
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectNoCrash, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { studyDoc } from '../../../support/backend/edges';
import { answerTable, card, choose, refuseTable, renderResearchPage, tableWith, tile } from '../../../support/e/research';
import TraderTaxonomy from '@/systemPages/AdminPages/Edges/TraderTaxonomy/TraderTaxonomy';


// The notice of an unpublished study
const PENDING = 'This page\'s study is still running. The layout is final — the charts and tables fill in once the study is published to the edges API.';

// The jump links of the filter bar, in page order
const JUMPS = [
  ['Archetypes', '#archetypes'], ['Markouts', '#markouts'], ['Insiders', '#insiders'],
  ['Tables', '#tables'], ['Report', '#report'],
];







// -----------------------------------------------------------
// renderTraders
// -----------------------------------------------------------
//
// The page on its route, as App's guard renders it.
//
// Used by:
//   - the tests and the contract matrices (below)
// -----------------------------------------------------------

function renderTraders() {
  return renderResearchPage(TraderTaxonomy, '/edges/traders');
}







// -----------------------------------------------------------
// published
// -----------------------------------------------------------
//
// Waits for the published study's verdict and its headline
// tiles' tables.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function published() {
  await screen.findByText('Verdict');
  await waitFor(() => expect(tile('Profitable wallets')).toHaveTextContent('29.8%'));
  await waitFor(() => expect(tile('Insider test')).toHaveTextContent('0.74'));
}







// -----------------------------------------------------------
// The study's states
// -----------------------------------------------------------

describe('TraderTaxonomy — the study\'s states', () => {

  it('heads the page "Trader taxonomy" and titles the tab after it', async () => {
    renderTraders();

    expect(screen.getByRole('heading', { level: 1, name: 'Trader taxonomy' })).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe('Trader taxonomy · Polyscanner'));
    await published();
  });


  it('asks the API for the traders study', async () => {
    const calls = given.capture('get', '/edges/:study', studyDoc('traders'));
    renderTraders();
    await published();

    expect(calls.map((call) => call.params.study)).toEqual(['traders']);
  });


  it('keeps its final layout while the study is unpublished: the notice, two tiles as "—", the pending PnL card', async () => {
    given.error('get', '/edges/:study', 'no study traders', 404);
    renderTraders();

    expect(await screen.findByText(PENDING)).toBeInTheDocument();
    expect(screen.getByText('Study in progress')).toBeInTheDocument();
    expect(tile('Archetypes')).toHaveTextContent(/^Archetypes—Trader types$/);
    expect(tile('Most profitable archetype')).toHaveTextContent(/^Most profitable archetype—By PnL in resolved markets$/);
    const pending = card('Who wins and who loses');
    expect(within(pending).getByText('PnL in resolved markets by archetype')).toBeInTheDocument();
    expect(within(pending).getByText('Waiting for the study\'s data')).toBeInTheDocument();
  });


  it('asks for none of its tables before the study is published', async () => {
    given.error('get', '/edges/:study', 'no study traders', 404);
    const tables = given.capture('get', '/edges/traders/results/:name', {});
    renderTraders();

    await screen.findByText(PENDING);
    await settle(300);
    expect(tables).toHaveLength(0);
  });


  it('spins while the study is on its way', async () => {
    given.hang('get', '/edges/:study');
    renderTraders();

    expect(await screen.findByText('Loading the study…')).toBeInTheDocument();
  });


  it('shows a failed study as the red error and recovers on retry', async () => {
    given.sequence('get', '/edges/:study', [{ html: '<html><body>502</body></html>' }, { body: studyDoc('traders') }]);
    const { user } = renderTraders();

    await expectQueryError({ summary: SAYS.unreachable, detail: null });
    await user.click(screen.getByRole('button', { name: 'Try again' }));

    await published();
  });
});







// -----------------------------------------------------------
// The published study
// -----------------------------------------------------------

describe('TraderTaxonomy — the published study', () => {

  it('opens with the study\'s verdict in plain words, and says the insider label is decided ex post', async () => {
    renderTraders();
    await published();

    expect(screen.getByText('A closed game that few win.')).toBeInTheDocument();
    expect(screen.getByText(/"Insider-like" is decided ex post — it is\s+not a signal\. These are research results, not investment advice\.$/)).toBeInTheDocument();
  });


  it('lays the sections out under their headings, the report last', async () => {
    renderTraders();
    await published();

    const headings = within(screen.getByRole('main')).getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent);
    expect(headings).toEqual([
      'PnL by archetype', 'Who wins and who loses', 'Archetype profiles',
      'Whose trades are informed', 'Whose trades are informed',
      'Do fresh wallets know more?', 'Do fresh wallets\' bets know more?',
      'Result tables', 'Result tables', 'Study report',
    ]);
  });


  it('heads each section with its kicker and question, under its anchor', async () => {
    renderTraders();
    await published();

    expect(within(document.getElementById('archetypes')).getByText('Who wins')).toBeInTheDocument();
    expect(within(document.getElementById('markouts')).getByText('How a trade\'s value moves after it — well before resolution.')).toBeInTheDocument();
    expect(within(document.getElementById('insiders')).getByText('Insider test')).toBeInTheDocument();
    expect(within(document.getElementById('tables')).getByText('Every table of the study, raw.')).toBeInTheDocument();
  });


  it('offers every table of the study to browse', async () => {
    renderTraders();
    await published();

    expect(screen.getByRole('combobox', { name: 'Table' })).toHaveTextContent('ins_longshot_fresh_stake (16)');
    expect(await within(card('Result tables')).findByText(/^Showing 16 of 16 rows/)).toBeInTheDocument();
  });


  it('shows when the study was published and its report at the bottom', async () => {
    renderTraders();
    await published();

    expect(screen.getByText('Published 2026-10-24')).toBeInTheDocument();
    expect(within(document.getElementById('report')).getByText(`${studyDoc('traders').title} · published 2026-10-24 15:00`)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The headline tiles
// -----------------------------------------------------------

describe('TraderTaxonomy — the headline tiles', () => {

  it('shows the share of profitable wallets, weighted by each archetype\'s wallets', async () => {
    renderTraders();
    await published();

    expect(tile('Profitable wallets')).toHaveTextContent(/^Profitable wallets29\.8%of 2\.7M wallets in resolved markets$/);
  });


  it('names the biggest winner archetype over all markets, its wallet and volume shares', async () => {
    renderTraders();
    await published();

    expect(tile('Biggest earner')).toHaveTextContent(/^Biggest earner\+\$187\.3MProfessional trader · 0\.18% of wallets, 33\.8% of volume · all markets$/);
  });


  it('names the biggest loser archetype over all markets with its wallet share', async () => {
    renderTraders();
    await published();

    expect(tile('Biggest loser')).toHaveTextContent(/^Biggest loser−\$158\.1MActive retail · 27\.1% of wallets · all markets$/);
  });


  it('shows the insider test\'s ratio for fresh wallets\' big longshots — not significant', async () => {
    renderTraders();
    await published();

    expect(tile('Insider test')).toHaveTextContent(/^Insider testNot significant0\.74wins \/ price of fresh wallets' ≥ \$10k longshot bets \(1 — fair\)$/);
  });


  it.each([
    ['the whole CI of the win rate above the price', { win_lo: 0.12, win_hi: 0.15 }, 'Significant'],
    ['the whole CI below the price', { win_lo: 0.04, win_hi: 0.1 }, 'None'],
  ])('flags the insider test with %s', async (_, change, chip) => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.map((row) => (row.grp === 'other' && row.fresh === 'True' && row.stake_b === '10k+' ? { ...row, ...change } : row)));
    renderTraders();
    await screen.findByText('Verdict');

    await waitFor(() => expect(tile('Insider test')).toHaveTextContent(new RegExp(`^Insider test${chip}0\\.74`)));
  });


  it('flags nothing when the big-bet bucket\'s CI has an empty bound — no "None" made up from it', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.map((row) => (row.grp === 'other' && row.fresh === 'True' && row.stake_b === '10k+' ? { ...row, win_lo: null } : row)));
    renderTraders();
    await screen.findByText('Verdict');

    await waitFor(() => expect(tile('Insider test')).toHaveTextContent(/^Insider test0\.74wins \/ price of fresh wallets'/));
  });


  it('keeps the tiles on all markets and outside crypto up/down whatever group is chosen', async () => {
    const { user } = renderTraders();
    await published();

    await choose(user, 'Markets', 'Crypto Up/Down markets');

    expect(tile('Biggest earner')).toHaveTextContent('+$187.3M');
    expect(tile('Insider test')).toHaveTextContent('0.74');
  });


  it('shows "—" when the study lacks their rows', async () => {
    refuseTable('traders', 'seg_archetypes');
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.filter((row) => row.stake_b !== '10k+'));
    renderTraders();
    await screen.findByText('Verdict');

    await waitFor(() => expect(tile('Profitable wallets')).toHaveTextContent(/^Profitable wallets—In resolved markets$/));
    expect(tile('Biggest earner')).toHaveTextContent(/^Biggest earner——$/);
    expect(tile('Biggest loser')).toHaveTextContent(/^Biggest loser——$/);
    await waitFor(() => expect(tile('Insider test')).toHaveTextContent(/^Insider test—Wins \/ price$/));
  });


  it('shows "—" for an insider row without its ratio (an empty CSV cell)', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.map((row) => ({ ...row, win_over_q: null })));
    renderTraders();

    // the tiles in, or the page crashed on them
    await waitFor(() => expect(screen.queryByTestId('render-crashed') ?? screen.queryByText('29.8%')).toBeTruthy());
    await settle(100);
    expectNoCrash();
    expect(tile('Insider test')).toHaveTextContent(/^Insider test.*—/);
  });


  it('draws skeletons in the tiles while their tables load', async () => {
    given.hang('get', '/edges/traders/results/:name');
    renderTraders();
    await screen.findByText('Verdict');

    await settle(100);
    // MUI's Skeleton has no role and no text — its class is the only handle
    for (const label of ['Profitable wallets', 'Biggest earner', 'Biggest loser', 'Insider test']) {
      expect(tile(label).querySelector('.MuiSkeleton-root')).not.toBeNull();
    }
  });
});







// -----------------------------------------------------------
// The filter bar
// -----------------------------------------------------------

describe('TraderTaxonomy — the filter bar', () => {

  it('starts outside crypto up/down and offers the two market groups', async () => {
    const { user } = renderTraders();
    await published();

    expect(screen.getByRole('combobox', { name: 'Markets' })).toHaveTextContent('Non-Up/Down markets');
    await user.click(screen.getByRole('combobox', { name: 'Markets' }));
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['Non-Up/Down markets', 'Crypto Up/Down markets']);
  });


  it('links every section and the report', async () => {
    renderTraders();
    await published();

    const links = within(screen.getByRole('navigation', { name: 'Study sections' })).getAllByRole('link');
    expect(links.map((link) => [link.textContent, link.getAttribute('href')])).toEqual(JUMPS);
  });


  it('switches every section to the chosen market group, asking for no table again', async () => {
    const calls = given.capture('get', '/edges/traders/results/:name', ({ params }) => tableWith('traders', params.name));
    const { user } = renderTraders();
    await published();
    await settle(100);
    const before = calls.length;

    await choose(user, 'Markets', 'Crypto Up/Down markets');

    expect(within(card('Who wins and who loses')).getByText('PnL in resolved markets by archetype · crypto Up/Down markets · 95% CI')).toBeInTheDocument();
    expect(within(card('Whose trades are informed')).getByText(/· crypto Up\/Down markets$/)).toBeInTheDocument();
    expect(within(card('Do fresh wallets\' bets know more?')).getByText(/· crypto Up\/Down markets · 95% CI$/)).toBeInTheDocument();
    expect(screen.getByText(/^The biggest earner is "Up\/Down bot"/)).toBeInTheDocument();
    await settle(100);
    expect(calls).toHaveLength(before);
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The study document: a 404 is the unpublished layout, every
// other failure the red QueryError, the loading state the
// frame's spinner. The result tables, all failing at once
// (the profiles' body for every answer): the sections and the
// browser show the failure, the tiles fall back to "—".
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/traders',
  fixture: studyDoc('traders'),
  route: '/edges/traders',
  render: () => renderTraders(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Trader taxonomy' }),
  loaded: async () => { expect(await screen.findByText('Verdict')).toBeInTheDocument(); },
  failed: async (says) => {
    if (says.summary === SAYS.notFound) {
      expect(await screen.findByText(PENDING)).toBeInTheDocument();
      return;
    }
    await expectQueryError(says);
  },
  loading: () => screen.getByText('Loading the study…'),
});


describeEndpointContract({
  path: '/edges/traders/results/:name',
  fixture: tableWith('traders', 'seg_archetypes'),
  route: '/edges/traders',
  render: () => renderTraders(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Trader taxonomy' }),
  loaded: async () => { await waitFor(() => expect(tile('Biggest earner')).toHaveTextContent('+$187.3M')); },
  failed: async (says) => {
    await waitFor(() => expect(screen.getAllByText(says.summary).length).toBeGreaterThan(1));
    if (says.detail) expect(screen.getAllByText(says.detail).length).toBeGreaterThan(1);
    expect(tile('Profitable wallets')).toHaveTextContent(/^Profitable wallets—In resolved markets$/);
  },
  loading: () => screen.getAllByRole('progressbar').length > 0,
});
