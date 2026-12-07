// -----------------------------------------------------------
//  [*] Tests — SmartMoney (/edges/smart-money, "Smart
//  money")
//
//  The smart-money page as a whole against the backend
//  double: its placeholder layout while the skill study is
//  unpublished (two tiles as "—", the pending funding card,
//  no table asked for); once published the verdict in
//  plain words; the four headline tiles read from the study's
//  tables outside crypto up/down whatever universe is chosen
//  ("—" with their plain sub line when a row is missing,
//  skeletons while loading); the sticky filter bar — the
//  universe select and the jump links to every section and
//  the report; the sections under their headings, every one
//  switched to the chosen universe's tables; every result
//  table to browse; the report; a link's hash scrolled to once
//  the study is in; the tab title; a concentration row
//  without its Gini as "—". Then the backend contract
//  matrices of the study and of its result tables (all
//  failing the same way at once).
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectNoCrash, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { RESULT_TABLES, studyDoc } from '../../../support/backend/edges';
import { WALLET_MAKER } from '../../../support/backend/fixtures';
import { answerTable, card, choose, refuseTable, renderResearchPage, tableWith, tile } from '../../../support/e/research';
import SmartMoney from '@/systemPages/AdminPages/Edges/SmartMoney/SmartMoney';


// The notice of an unpublished study
const PENDING = 'This page\'s study is still running. The layout is final — the charts and tables fill in once the study is published to the edges API.';

// The jump links of the filter bar, in page order
const JUMPS = [
  ['Who funds whom', '#funding'], ['Skill or luck', '#luck'], ['Persistence', '#persistence'],
  ['Tables', '#tables'], ['Report', '#report'],
];







// -----------------------------------------------------------
// universeTables
// -----------------------------------------------------------
//
// The tables the sections read for a universe — the funding
// tiers by turnover, luck, the minimum sample, the top-N
// persistence and the top wallets.
//
// Used by:
//   - the filter bar tests (below)
// -----------------------------------------------------------

function universeTables(universe) {
  return [`q1_tiers_volume_${universe}`, `q2_luck_${universe}`, `q3_minsample_${universe}`, `q3_topn_${universe}`, `top_wallets_${universe}`];
}







// -----------------------------------------------------------
// renderSmartMoney
// -----------------------------------------------------------
//
// The page on its route (with a hash when the test gives
// one), as App's guard renders it.
//
// Used by:
//   - the tests and the contract matrices (below)
// -----------------------------------------------------------

function renderSmartMoney(route = '/edges/smart-money') {
  return renderResearchPage(SmartMoney, route);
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
  await waitFor(() => expect(tile('Profitable wallets')).toHaveTextContent('31.8%'));
}







// -----------------------------------------------------------
// The study's states
// -----------------------------------------------------------

describe('SmartMoney — the study\'s states', () => {

  it('heads the page "Smart money" and titles the tab after it', async () => {
    renderSmartMoney();

    expect(screen.getByRole('heading', { level: 1, name: 'Smart money' })).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe('Smart money · Polyscanner'));
    await published();
  });


  it('asks the API for the skill study', async () => {
    const calls = given.capture('get', '/edges/:study', studyDoc('skill'));
    renderSmartMoney();
    await published();

    expect(calls.map((call) => call.params.study)).toEqual(['skill']);
  });


  it('keeps its final layout while the study is unpublished: the notice, two tiles as "—", the pending funding card', async () => {
    given.error('get', '/edges/:study', 'no study skill', 404);
    renderSmartMoney();

    expect(await screen.findByText(PENDING)).toBeInTheDocument();
    expect(screen.getByText('Study in progress')).toBeInTheDocument();
    expect(tile('Skill persistence')).toHaveTextContent(/^Skill persistence—Rank correlation between periods$/);
    expect(tile('Top wallets\' ROI later')).toHaveTextContent(/^Top wallets' ROI later—Out-of-sample result$/);
    const pending = card('Who funds whom');
    expect(within(pending).getByText('PnL by wallet tier')).toBeInTheDocument();
    expect(within(pending).getByText('Waiting for the study\'s data')).toBeInTheDocument();
  });


  it('asks for none of its tables before the study is published', async () => {
    given.error('get', '/edges/:study', 'no study skill', 404);
    const tables = given.capture('get', '/edges/skill/results/:name', {});
    renderSmartMoney();

    await screen.findByText(PENDING);
    await settle(300);
    expect(tables).toHaveLength(0);
    expect(screen.queryByRole('navigation', { name: 'Study sections' })).toBeNull();
  });


  it('spins while the study is on its way', async () => {
    given.hang('get', '/edges/:study');
    renderSmartMoney();

    expect(await screen.findByText('Loading the study…')).toBeInTheDocument();
  });


  it('shows a failed study as the red error and recovers on retry', async () => {
    given.sequence('get', '/edges/:study', [{ status: 500, body: { error: 'internal server error' } }, { body: studyDoc('skill') }]);
    const { user } = renderSmartMoney();

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    await user.click(screen.getByRole('button', { name: 'Try again' }));

    await published();
  });
});







// -----------------------------------------------------------
// The published study
// -----------------------------------------------------------

describe('SmartMoney — the published study', () => {

  it('opens with the study\'s verdict in plain words', async () => {
    renderSmartMoney();
    await published();

    expect(screen.getByText('Skill is real but rare — and a weak signal about outcomes.')).toBeInTheDocument();
    expect(screen.getByText(/^The skill score on the wallet pages and the leaderboard is this study's t-statistic;/)).toBeInTheDocument();
  });


  it('heads each section with its kicker, title and question, under its anchor', async () => {
    renderSmartMoney();
    await published();

    for (const [id, kicker, title] of [['funding', 'Q1', 'A closed game'], ['luck', 'Q2', 'Is the skill real?'], ['persistence', 'Q3', 'Does skill persist?'], ['tables', 'Data', 'Result tables']]) {
      const heading = document.getElementById(id);
      expect(within(heading).getByText(kicker)).toBeInTheDocument();
      expect(within(heading).getByRole('heading', { level: 2, name: title })).toBeInTheDocument();
    }
  });


  it('lays the sections out under their headings, the report last', async () => {
    renderSmartMoney();
    await published();

    const headings = within(screen.getByRole('main')).getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent);
    expect(headings).toEqual([
      'A closed game', 'Who funds whom',
      'Is the skill real?', 'Skill or luck?', 'Sample size is everything',
      'Does skill persist?', 'Does skill persist into the next quarter?', 'Top wallets by score',
      'Result tables', 'Result tables', 'Study report',
    ]);
  });


  it('offers every table of the study to browse', async () => {
    renderSmartMoney();
    await published();

    expect(screen.getByRole('combobox', { name: 'Table' })).toHaveTextContent('q1_concentration (4)');
    expect(await within(card('Result tables')).findByText('0.9748')).toBeInTheDocument();
  });


  it('shows when the study was published and its report at the bottom', async () => {
    renderSmartMoney();
    await published();

    expect(screen.getByText('Published 2026-10-24')).toBeInTheDocument();
    expect(within(document.getElementById('report')).getByText(`${studyDoc('skill').title} · published 2026-10-24 15:00`)).toBeInTheDocument();
  });


  it('scrolls to the section a link\'s hash names once the study is in', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    renderSmartMoney('/edges/smart-money#persistence');
    await published();

    await waitFor(() => expect(scroll.mock.contexts).toContain(document.getElementById('persistence')));
  });
});







// -----------------------------------------------------------
// The headline tiles
// -----------------------------------------------------------

describe('SmartMoney — the headline tiles', () => {

  it('shows the share of profitable wallets outside crypto up/down with the median wallet\'s PnL', async () => {
    renderSmartMoney();
    await published();

    expect(tile('Profitable wallets')).toHaveTextContent(/^Profitable wallets31\.8%of 2\.3M · median −\$1\.36$/);
  });


  it('shows how concentrated the profits are', async () => {
    renderSmartMoney();
    await published();

    await waitFor(() => expect(tile('Profit concentration')).toHaveTextContent(/^Profit concentrationGini 0\.975the top 1% of winners take 81% of the profit$/));
  });


  it('shows the share of genuinely skilled wallets with its FDR and the reliably unskilled share', async () => {
    renderSmartMoney();
    await published();

    await waitFor(() => expect(tile('Genuinely skilled')).toHaveTextContent(/^Genuinely skilled5\.9%of wallets \(FDR 21%\); reliably unskilled 26%$/));
  });


  it('shows the top 1,000\'s ROI in the 2026 hold-out, signed, with its CI', async () => {
    renderSmartMoney();
    await published();

    await waitFor(() => expect(tile('Top 1,000 next quarter')).toHaveTextContent(/^Top 1,000 next quarter\+2\.57%ROI in the 2026 hold-out \[\+2\.16%, \+2\.93%\] · before fees$/));
  });


  it('writes a positive median wallet without a minus', async () => {
    answerTable('skill', 'q1_summary', (rows) => rows.map((row) => ({ ...row, pnl_median: 0.56 })));
    renderSmartMoney();
    await screen.findByText('Verdict');

    await waitFor(() => expect(tile('Profitable wallets')).toHaveTextContent(/median \$0\.56$/));
  });


  it('keeps the tiles outside crypto up/down whatever universe is chosen', async () => {
    const { user } = renderSmartMoney();
    await published();

    await choose(user, 'Markets', 'Crypto Up/Down markets');

    expect(tile('Profitable wallets')).toHaveTextContent('31.8%');
    expect(tile('Genuinely skilled')).toHaveTextContent('5.9%');
    expect(tile('Top 1,000 next quarter')).toHaveTextContent('+2.57%');
  });


  it('shows "—" with the plain sub lines when the study lacks their rows', async () => {
    answerTable('skill', 'q1_summary', (rows) => rows.filter((row) => row.universe !== 'rest'));
    answerTable('skill', 'q1_concentration', (rows) => rows.filter((row) => row.what !== 'profits'));
    answerTable('skill', 'q2_luck_rest', (rows) => rows.filter((row) => row.stratum !== 'all' || row.null !== 'B_bootstrap'));
    refuseTable('skill', 'q3_topn_rest');
    renderSmartMoney();
    await screen.findByText('Verdict');

    await waitFor(() => expect(tile('Profitable wallets')).toHaveTextContent(/^Profitable wallets—Non-Up\/Down$/));
    await waitFor(() => expect(tile('Top 1,000 next quarter')).toHaveTextContent(/^Top 1,000 next quarter—Recommended score$/));
    expect(tile('Profit concentration')).toHaveTextContent(/^Profit concentration—Profit distribution$/);
    expect(tile('Genuinely skilled')).toHaveTextContent(/^Genuinely skilled—Barras–Scaillet–Wermers$/);
  });


  it('shows "—" for a concentration row without its Gini (an empty CSV cell)', async () => {
    answerTable('skill', 'q1_concentration', (rows) => rows.map((row) => ({ ...row, gini: null })));
    renderSmartMoney();

    // the tiles in, or the page crashed on them
    await waitFor(() => expect(screen.queryByTestId('render-crashed') ?? screen.queryByText('31.8%')).toBeTruthy());
    await settle();
    expectNoCrash();
    expect(tile('Profit concentration')).toHaveTextContent(/^Profit concentration—/);
  });


  it('writes "—" for the median PnL the summary leaves empty, and no sign for one that rounds to zero', async () => {
    answerTable('skill', 'q1_summary', (rows) => rows.map((row) => (row.universe === 'rest' ? { ...row, pnl_median: null } : row)));
    const empty = renderSmartMoney();
    await waitFor(() => expect(tile('Profitable wallets')).toHaveTextContent(/^Profitable wallets31\.8%of 2\.3M · median —$/));
    empty.unmount();

    answerTable('skill', 'q1_summary', (rows) => rows.map((row) => (row.universe === 'rest' ? { ...row, pnl_median: -0.004 } : row)));
    renderSmartMoney();
    await waitFor(() => expect(tile('Profitable wallets')).toHaveTextContent(/^Profitable wallets31\.8%of 2\.3M · median \$0\.00$/));
  });


  it('draws skeletons in the tiles while their tables load', async () => {
    given.hang('get', '/edges/skill/results/:name');
    renderSmartMoney();
    await screen.findByText('Verdict');

    await settle(100);
    // MUI's Skeleton has no role and no text — its class is the only handle
    for (const label of ['Profitable wallets', 'Profit concentration', 'Genuinely skilled', 'Top 1,000 next quarter']) {
      expect(tile(label).querySelector('.MuiSkeleton-root')).not.toBeNull();
    }
  });
});







// -----------------------------------------------------------
// The filter bar
// -----------------------------------------------------------

describe('SmartMoney — the filter bar', () => {

  it('starts outside crypto up/down and offers the two universes', async () => {
    const { user } = renderSmartMoney();
    await published();

    expect(screen.getByRole('combobox', { name: 'Markets' })).toHaveTextContent('Non-Up/Down markets');
    await user.click(screen.getByRole('combobox', { name: 'Markets' }));
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['Non-Up/Down markets', 'Crypto Up/Down markets']);
  });


  it('links every section and the report', async () => {
    renderSmartMoney();
    await published();

    const links = within(screen.getByRole('navigation', { name: 'Study sections' })).getAllByRole('link');
    expect(links.map((link) => [link.textContent, link.getAttribute('href')])).toEqual(JUMPS);
  });


  it('reads the sections from the universe\'s own tables', async () => {
    const calls = given.capture('get', '/edges/skill/results/:name', ({ params }) => tableWith('skill', params.name));
    const { user } = renderSmartMoney();
    await published();
    const before = calls.length;

    await choose(user, 'Markets', 'Crypto Up/Down markets');

    await waitFor(() => expect(calls.length - before).toBe(5));
    expect(calls.slice(before).map((call) => call.params.name).sort()).toEqual(universeTables('updown').sort());
    expect(calls.slice(0, before).map((call) => call.params.name)).toEqual(expect.arrayContaining(universeTables('rest')));
    expect(within(card('Who funds whom')).getByText('PnL in resolved markets by wallet tier · crypto Up/Down markets · 95% CI')).toBeInTheDocument();
  });


  it('asks for the tiles\' and the sections\' tables outside crypto up/down, and the browser\'s first one', async () => {
    const calls = given.capture('get', '/edges/skill/results/:name', ({ params }) => tableWith('skill', params.name));
    renderSmartMoney();
    await published();
    await settle(200);

    const names = calls.map((call) => call.params.name);
    expect(names).toEqual(expect.arrayContaining(['q1_summary', 'q1_concentration', 'q2_luck_rest', 'q3_topn_rest', ...universeTables('rest')]));
    expect(names.every((name) => `skill/${name}` in RESULT_TABLES && !name.endsWith('_updown'))).toBe(true);
  });


  it('links the top wallets to their pages', async () => {
    renderSmartMoney();
    await published();

    expect(await screen.findByRole('link', { name: '0x6b6b…6b6b' })).toHaveAttribute('href', `/wallets/${WALLET_MAKER}`);
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The study document: a 404 is the unpublished layout, every
// other failure the red QueryError, the loading state the
// frame's spinner. The result tables, all failing at once
// (the top wallets' body for every answer): the sections and
// the browser show the failure, the tiles fall back to "—".
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/skill',
  fixture: studyDoc('skill'),
  route: '/edges/smart-money',
  render: () => renderSmartMoney(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Smart money' }),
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
  path: '/edges/skill/results/:name',
  fixture: tableWith('skill', 'top_wallets_rest'),
  route: '/edges/smart-money',
  render: () => renderSmartMoney(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Smart money' }),
  loaded: async () => { expect(await screen.findByRole('link', { name: '0x6b6b…6b6b' })).toBeInTheDocument(); },
  failed: async (says) => {
    await waitFor(() => expect(screen.getAllByText(says.summary).length).toBeGreaterThan(1));
    if (says.detail) expect(screen.getAllByText(says.detail).length).toBeGreaterThan(1);
    expect(tile('Profitable wallets')).toHaveTextContent(/^Profitable wallets—Non-Up\/Down$/);
  },
  loading: () => screen.getAllByRole('progressbar').length > 0,
});
