// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: CoverageSection, what the study
//  stands on
//
//  The coverage card against the backend double: the up/down
//  markets found on the tape summed per month and horizon
//  over assets and slug families, as maker $ volume or as
//  the markets that traded (its toggle), the takeaway that
//  totals the table — markets, traded markets, fills, maker
//  $ — and dates the 5 min launch (listed months before it
//  first traded), every value of both measures in the table
//  view; the empty, loading and failed card; and the
//  backend contract of coverage_tape.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import CoverageSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/CoverageSection/CoverageSection';


// The card's title and the fixture table's takeaway
const COVERAGE = 'Data coverage';
const TAKEAWAY = '18,146 markets, 14,172 of them traded; 158.7M fills and $974M of maker volume. 5 min markets have been listed since 2025-12, but trading in them began only in 2026-02.';







// -----------------------------------------------------------
// renderCoverage
// -----------------------------------------------------------
//
// The section on the page's route — no filter applies to it.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderCoverage() {
  return renderPage(<CoverageSection />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// The coverage card
// -----------------------------------------------------------
//
// The tape per month and horizon, in maker dollars or in
// traded markets.
// -----------------------------------------------------------

describe('CoverageSection — the up/down markets on the tape', () => {

  beforeEach(() => quietCharts());


  it('totals the table and dates the 5 min launch: listed in 2025-12, first traded in 2026-02', async () => {
    renderCoverage();
    const coverage = await findCard(COVERAGE);
    expect(await within(coverage).findByText(TAKEAWAY)).toBeInTheDocument();
    expect(within(coverage).getByText('Maker volume per month by horizon · all assets')).toBeInTheDocument();
    expect(within(coverage).getByText('Markets are assigned an asset, horizon and window from the slug and the question text; fills come from the historical fill tape.')).toBeInTheDocument();
  });


  it('names every horizon in the legend, fastest first', async () => {
    renderCoverage();
    const coverage = await findCard(COVERAGE);
    await within(coverage).findByText(TAKEAWAY);
    expect(within(coverage).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['5 min', '15 min', '1 h', '4 h', '1 d']);
  });


  it('lists each month\'s maker volume per horizon, summed over assets and families, with its total', async () => {
    const { user } = renderCoverage();
    const coverage = await findCard(COVERAGE);
    await within(coverage).findByText(TAKEAWAY);
    const table = await openTable(user, coverage);
    expect(tableHeaders(table)).toEqual(['Month', '5 min', '15 min', '1 h', '4 h', '1 d', 'Total']);
    expect(tableRows(table)).toEqual([
      ['2025-12', '—', '$285.4M', '—', '—', '—', '$285.4M'],
      ['2026-02', '$286.1M', '$304.7M', '$97.7M', '—', '—', '$688.6M'],
    ]);
  });


  it('switches to the markets that traded', async () => {
    const { user } = renderCoverage();
    const coverage = await findCard(COVERAGE);
    await within(coverage).findByText(TAKEAWAY);
    await user.click(within(coverage).getByRole('button', { name: 'Traded markets' }));
    expect(within(coverage).getByRole('button', { name: 'Traded markets' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(coverage).getByText('Traded markets per month by horizon · all assets')).toBeInTheDocument();
    expect(tableRows(await openTable(user, coverage))).toEqual([
      ['2025-12', '—', '5.9K', '—', '—', '—', '5.9K'],
      ['2026-02', '4.9K', '2.7K', '672', '—', '—', '8.2K'],
    ]);
    expect(within(coverage).getByText(TAKEAWAY)).toBeInTheDocument();
  });


  it('sorts the months whatever order the table sends them in', async () => {
    answerTable('crypto_updown', 'coverage_tape', (rows) => [...rows].reverse());
    const { user } = renderCoverage();
    const coverage = await findCard(COVERAGE);
    await within(coverage).findByText(TAKEAWAY);
    expect(tableRows(await openTable(user, coverage)).map(([month]) => month)).toEqual(['2025-12', '2026-02']);
  });


  it('leaves the 5 min sentence out when 5 min windows traded from the month they were listed', async () => {
    answerTable('crypto_updown', 'coverage_tape', (rows) => rows.filter((row) => !(row.horizon === '5m' && row.month === '2025-12')));
    renderCoverage();
    expect(await screen.findByText('14,177 markets, 14,172 of them traded; 158.7M fills and $974M of maker volume.')).toBeInTheDocument();
  });


  it('says "No data" for an empty table', async () => {
    answerTable('crypto_updown', 'coverage_tape', () => []);
    renderCoverage();
    const coverage = await findCard(COVERAGE);
    expect(await within(coverage).findByText('No data')).toBeInTheDocument();
    expect(within(coverage).queryByText(/markets, [\d,]+ of them traded/)).toBeNull();
  });


  it('holds the spinner while the table is on its way and shows its failure with a retry', async () => {
    given.hang('get', '/edges/crypto_updown/results/coverage_tape');
    const { unmount } = renderCoverage();
    expect(await within(await findCard(COVERAGE)).findByRole('progressbar')).toBeInTheDocument();
    unmount();
    given.error('get', '/edges/crypto_updown/results/coverage_tape', 'internal server error', 500);
    const { user } = renderCoverage();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    given.json('get', '/edges/crypto_updown/results/coverage_tape', RESULT_TABLES['crypto_updown/coverage_tape']);
    await user.click(within(card(COVERAGE)).getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText(TAKEAWAY)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// coverage_tape fails into the card's QueryError.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/crypto_updown/results/coverage_tape',
  fixture: RESULT_TABLES['crypto_updown/coverage_tape'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderCoverage(); },
  chrome: () => card(COVERAGE),
  loaded: async () => { expect(await screen.findByText(TAKEAWAY)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(COVERAGE)).getByRole('progressbar'),
});
