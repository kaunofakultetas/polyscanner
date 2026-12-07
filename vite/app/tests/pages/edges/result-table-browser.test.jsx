// -----------------------------------------------------------
//  [*] Tests — ResultTableBrowser: every result table a study
//  published, one at a time
//
//  The study document's table list (GET /edges/{study}) in
//  the "Table" select — each table with its row count, the
//  first one open — and the chosen table read from GET
//  /edges/{study}/results/{name}: its CSV columns as headers,
//  numbers in en-US figures (whole above 100, up to four
//  decimals below), empty cells as "—", text as it is; the
//  first 200 rows with how many there are, the API's
//  truncation note and the source file. A switch asks for the
//  new table; a study without tables says so and asks for
//  nothing; a table on its way is a spinner, a failed one the
//  red error with a retry that recovers, a missing one the
//  API's 404 sentence. Then the backend contract matrix of the
//  table route.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { given } from '../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { studyDoc } from '../../support/backend/edges';
import { bodyRows, choose, headerTexts, tableRows, tableWith } from '../../support/e/research';
import ResultTableBrowser from '@/systemPages/AdminPages/Edges/ResultTableBrowser/ResultTableBrowser';


// The skill study's table list, as its document carries it
const RESULTS = studyDoc('skill').results;







// -----------------------------------------------------------
// shownAll
// -----------------------------------------------------------
//
// The line under a table whose every row is shown: how many
// and the file they come from.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function shownAll(n, file) {
  return `Showing ${n} of ${n} rows · file ${file}`;
}







// -----------------------------------------------------------
// renderBrowser
// -----------------------------------------------------------
//
// The browser of the skill study, with its own table list
// unless the test hands another.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderBrowser({ study = 'skill', results = RESULTS } = {}) {
  return renderPage(<ResultTableBrowser study={study} results={results} />);
}







// -----------------------------------------------------------
// panelTable
// -----------------------------------------------------------
//
// The table the browser shows, once its rows are in.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function panelTable() {
  await screen.findByText(/^Showing/);
  return screen.getByRole('table');
}







// -----------------------------------------------------------
// expectSummary
// -----------------------------------------------------------
//
// Waits for the line under the table to read `text` — the
// file name sits in its own element, so the whole line is
// compared.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function expectSummary(text) {
  await waitFor(() => expect(screen.getByText(/^Showing/)).toHaveTextContent(text));
}







// -----------------------------------------------------------
// The table list
// -----------------------------------------------------------

describe('ResultTableBrowser — the table list', () => {

  it('is the "Result tables" panel of raw results', async () => {
    renderBrowser();

    expect(screen.getByRole('heading', { level: 2, name: 'Result tables' })).toBeInTheDocument();
    expect(screen.getByText('The study\'s published results, raw')).toBeInTheDocument();
    await panelTable();
  });


  it('opens the first table of the list, named with its row count', async () => {
    renderBrowser();

    expect(screen.getByRole('combobox', { name: 'Table' })).toHaveTextContent('q1_concentration (4)');
    await panelTable();
  });


  it('offers every table of the study, each with its row count, in the list\'s order', async () => {
    const { user } = renderBrowser();
    await panelTable();

    await user.click(screen.getByRole('combobox', { name: 'Table' }));

    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(RESULTS.map((result) => `${result.name} (${result.rows})`));
  });


  it('writes a row count in thousands with separators', async () => {
    renderBrowser({ results: [{ ...RESULTS[0], rows: 20000 }] });

    expect(screen.getByRole('combobox', { name: 'Table' })).toHaveTextContent('q1_concentration (20,000)');
    await panelTable();
  });


  it('says a study without tables published none, and asks for no table', async () => {
    const calls = given.capture('get', '/edges/:study/results/:name', {});
    renderBrowser({ results: [] });

    expect(screen.getByText('No tables')).toBeInTheDocument();
    expect(screen.getByText('This study published no result tables.')).toBeInTheDocument();
    await settle(100);
    expect(calls).toHaveLength(0);
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.queryByText(/^Showing/)).toBeNull();
  });


  it('treats a document without a table list as a study without tables', async () => {
    const calls = given.capture('get', '/edges/:study/results/:name', {});
    renderBrowser({ results: null });

    expect(screen.getByText('No tables')).toBeInTheDocument();
    await settle(100);
    expect(calls).toHaveLength(0);
  });
});







// -----------------------------------------------------------
// The table
// -----------------------------------------------------------

describe('ResultTableBrowser — the table', () => {

  it('asks the API for the chosen table of the study', async () => {
    const calls = given.capture('get', '/edges/:study/results/:name', tableWith('skill', 'q1_concentration'));
    renderBrowser();
    await panelTable();

    expect(calls.map((call) => call.params)).toEqual([{ study: 'skill', name: 'q1_concentration' }]);
  });


  it('heads the table with the CSV\'s own columns', async () => {
    renderBrowser();

    expect(headerTexts(await panelTable())).toEqual(['universe', 'what', 'n', 'total_m', 'gini', 'top0.1pct', 'top1pct', 'top10pct', 'top10', 'top100', 'top1000']);
  });


  it('writes numbers whole from 100 up, with up to four decimals below, and text as it is', async () => {
    renderBrowser();

    const rows = bodyRows(await panelTable());
    expect(rows[0]).toEqual(['rest', 'profits', '743,115', '940', '0.9748', '0.5591', '0.8106', '0.9696', '0.1071', '0.3089', '0.5956']);
    expect(rows[2].slice(0, 4)).toEqual(['rest', 'volume', '2,339,756', '45,677']);
  });


  it('shows every row with how many there are and the file they come from', async () => {
    renderBrowser();

    expect(bodyRows(await panelTable())).toHaveLength(4);
    expect(screen.getByText(/^Showing/)).toHaveTextContent(shownAll(4, 'skill/results/q1_concentration.csv'));
  });


  it('writes an empty cell as "—"', async () => {
    const { user } = renderBrowser();
    await panelTable();

    await choose(user, 'Table', 'q3_minsample_rest (14)');

    await expectSummary(shownAll(14, 'skill/results/q3_minsample_rest.csv'));
    expect(bodyRows(screen.getByRole('table'))[1]).toEqual(['rest', '2023Q3', '2', 'tstat_roi_g', '3-4', '25', '—', '—']);
  });


  it('switches to another table — its request, its columns, its rows', async () => {
    const calls = given.capture('get', '/edges/:study/results/:name', ({ params }) => tableWith('skill', params.name));
    const { user } = renderBrowser();
    await panelTable();

    await choose(user, 'Table', 'q1_tiers_volume_rest (7)');

    await expectSummary(shownAll(7, 'skill/results/q1_tiers_volume_rest.csv'));
    expect(calls.map((call) => call.params.name)).toEqual(['q1_concentration', 'q1_tiers_volume_rest']);
    const table = screen.getByRole('table');
    expect(headerTexts(table)).toEqual(['universe', 'dim', 'tier', 'wallets', 'share_profitable', 'usd_bn', 'pnl_m', 'pnl_lo_m', 'pnl_hi_m', 'roi', 'roi_lo', 'roi_hi', 'maker_share', 'median_pnl']);
    expect(bodyRows(table)[1].slice(0, 4)).toEqual(['rest', 'usd', '$100-1k', '753,363']);
  });


  it('writes a negative number with its sign', async () => {
    const { user } = renderBrowser();
    await panelTable();

    await choose(user, 'Table', 'q1_tiers_volume_rest (7)');

    await expectSummary(shownAll(7, 'skill/results/q1_tiers_volume_rest.csv'));
    const rows = bodyRows(screen.getByRole('table'));
    expect(rows[0].slice(6, 9)).toEqual(['-4.6114', '-5.2298', '-4.1167']);
  });


  it('writes a value that rounds to zero as "0", without the sign of a tiny negative (q1_summary\'s pooled ROI −0.000026)', async () => {
    const { user } = renderBrowser();
    await panelTable();

    await choose(user, 'Table', 'q1_summary (2)');

    await expectSummary(shownAll(2, 'skill/results/q1_summary.csv'));
    const table = screen.getByRole('table');
    const pooled = headerTexts(table).indexOf('pooled_roi');
    expect(bodyRows(table)[0][pooled]).toBe('0');
  });


  it('shows the first 200 rows of a longer table and says how many it holds', async () => {
    const rows = tableRows('skill', 'q1_concentration');
    given.json('get', '/edges/:study/results/:name', tableWith('skill', 'q1_concentration', () => Array.from({ length: 250 }, (_, i) => ({ ...rows[i % rows.length], n: i }))));
    renderBrowser();

    const table = await panelTable();
    // read once — every role query walks the whole table
    const shown = bodyRows(table);
    expect(shown).toHaveLength(200);
    expect(shown[199][2]).toBe('199');
    expect(screen.getByText(/^Showing/)).toHaveTextContent('Showing 200 of 250 rows · file skill/results/q1_concentration.csv');
    // a minute, not the suite's 20 s: 200 rows take up to ~18 s
    // to render and read back when every core is busy
  }, 60000);


  it('says when the API cut the table to its row cap', async () => {
    given.json('get', '/edges/:study/results/:name', { ...tableWith('skill', 'q1_concentration'), truncated: true });
    renderBrowser();

    await panelTable();
    expect(screen.getByText(/^Showing/)).toHaveTextContent('Showing 4 of 4 rows (the API cut the table) · file skill/results/q1_concentration.csv');
  });


  it('leaves the file out when the study names none', async () => {
    renderBrowser({ results: [{ ...RESULTS[0], file: null }] });

    await panelTable();
    expect(screen.getByText(/^Showing/)).toHaveTextContent(/^Showing 4 of 4 rows$/);
  });


  it('shows a table with no rows as its headers alone', async () => {
    given.json('get', '/edges/:study/results/:name', tableWith('skill', 'q1_concentration', () => []));
    renderBrowser();

    const table = await panelTable();
    expect(headerTexts(table)).toHaveLength(11);
    expect(bodyRows(table)).toHaveLength(0);
    expect(screen.getByText(/^Showing/)).toHaveTextContent('Showing 0 of 0 rows');
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------

describe('ResultTableBrowser — loading and failures', () => {

  it('spins while the table is on its way', async () => {
    given.hang('get', '/edges/:study/results/:name');
    renderBrowser();

    await settle(100);
    expect(within(screen.getByRole('heading', { level: 2, name: 'Result tables' }).closest('section')).getByRole('progressbar')).toBeInTheDocument();
    expect(screen.queryByRole('table')).toBeNull();
  });


  it('shows a failed table as the red error with the backend\'s sentence', async () => {
    given.error('get', '/edges/:study/results/:name', 'internal server error', 500);
    renderBrowser();

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.queryByText(/^Showing/)).toBeNull();
  });


  it('says the API has no such table when the list names one it lost', async () => {
    given.error('get', '/edges/:study/results/:name', 'no result table skill/q1_concentration', 404);
    renderBrowser();

    await expectQueryError({ summary: SAYS.notFound, detail: 'no result table skill/q1_concentration' });
  });


  it('asks again on "Try again" and shows the table once it answers', async () => {
    given.sequence('get', '/edges/:study/results/:name', [{ status: 500, body: { error: 'internal server error' } }, { body: tableWith('skill', 'q1_concentration') }]);
    const { user } = renderBrowser();

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    await user.click(screen.getByRole('button', { name: 'Try again' }));

    await expectSummary(shownAll(4, 'skill/results/q1_concentration.csv'));
    expect(screen.queryByText(SAYS.server)).toBeNull();
  });


  it('keeps the list to pick another table from while one has failed', async () => {
    given.error('get', '/edges/:study/results/q1_concentration', 'internal server error', 500);
    const { user } = renderBrowser();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });

    await choose(user, 'Table', 'q1_summary (2)');

    await expectSummary(shownAll(2, 'skill/results/q1_summary.csv'));
    expect(screen.queryByText(SAYS.server)).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The first table under every answer it can get: a failure
// is the red QueryError in the panel, the loading state its
// spinner, the data the table's figures.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/:study/results/:name',
  fixture: tableWith('skill', 'q1_concentration'),
  render: () => renderBrowser(),
  chrome: () => screen.getByRole('heading', { level: 2, name: 'Result tables' }),
  loaded: async () => { expect(await screen.findByText('0.9748')).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  loading: () => screen.getByRole('progressbar'),
});
