// -----------------------------------------------------------
//  [*] Tests — Signals: BacktestSection, can the flow be
//  traded?
//
//  The out-of-sample backtest against the backend double,
//  fed the page root's backtest_summary through the real
//  result-table hook and reading backtest_equity itself: the
//  notice of the documented *_naive mistake; the ROI with CI
//  per rule for the family (T falls back to R — it is not
//  tradable) and the card's own fee toggle, best first, read
//  as every rule losing, none reliably earning, or how many
//  do — with the best rule and the random benchmarks — and
//  every rule's bets, stake, PnL, ROI, edge per share and
//  drawdown in the table view; the cumulative PnL of the
//  skilled-flow rule, the recalibrated-price rule and a
//  random benchmark, each line's last value in the takeaway
//  and every day in the table view; the empty, loading and
//  failed cards; and the backend contract of backtest_equity
//  (backtest_summary's runs on the whole page).
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import BacktestSection from '@/systemPages/AdminPages/Edges/Signals/BacktestSection/BacktestSection';


// The cards' titles
const ROI = 'Return after costs by trading rule';
const EQUITY = 'Cumulative PnL';

// The R takeaways at the 1 % fee
const ROI_TAKEAWAY = 'All 5 rules reliably lose; the best, "Follow the skilled: 24 h flow ≥ $10k", returns −11.5% [−15.5%, −7.4%]; random entry returns −21.0% / −25.6%.';
const EQUITY_TAKEAWAY = 'By 2026-04-16: skilled-flow rule −$92.9K, recalibrated-price rule −$241.7K, random entry −$585.6K.';

// The equity lines' names, from the rules and their parameters
const LINES = ['Follow the skilled: 24 h flow ≥ $10k', 'Recalibrated price (baseline), θ = 2 pp', 'Random: always outcome 1'];







// -----------------------------------------------------------
// renderBacktest
// -----------------------------------------------------------
//
// The section as the page root mounts it — the root's
// backtest_summary fetched with the app's own hook and
// handed down — for the family the test gives (the backtest
// is TEST only, so the period never matters).
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderBacktest(fam = 'R') {
  return renderPage(
    <ResultTable study="signals" name="backtest_summary">{(summary) => <BacktestSection filters={{ fam, split: 'valid' }} summary={summary} />}</ResultTable>,
    { route: '/edges/signals' },
  );
}







// -----------------------------------------------------------
// The documented mistake
// -----------------------------------------------------------
//
// The notice above the backtest.
// -----------------------------------------------------------

describe('BacktestSection — the documented mistake', () => {

  beforeEach(() => quietCharts());


  it('says first why the *_naive runs are left out: they compared the forecast with the next hour\'s price', async () => {
    renderBacktest();
    const notice = (await screen.findByText('A documented mistake.')).closest('[role="alert"]');
    expect(notice).toHaveTextContent(
      'A documented mistake. The first runs (the backtest_*_naive tables) compared the forecast with the next hour\'s price — future information: they picked markets whose price later fell, and showed −60…−80% in both the VALID and the TEST period. Those results are discarded and not shown here; below is the corrected test.',
    );
  });
});







// -----------------------------------------------------------
// The rules' ROI
// -----------------------------------------------------------
//
// ROI after costs with its CI per rule, for the family and
// the card's own fee toggle.
// -----------------------------------------------------------

describe('BacktestSection — the rules\' return after costs', () => {

  beforeEach(() => quietCharts());


  it('reads every R rule as reliably losing, the best one and the benchmarks named', async () => {
    renderBacktest();
    const roi = await findCard(ROI);
    expect(await within(roi).findByText(ROI_TAKEAWAY)).toBeInTheDocument();
    expect(within(roi).getByText('ROI with 95% CI · R — daily scans · TEST · 1% fee')).toBeInTheDocument();
    expect(within(roi).getByText(/^Cheap contracts are overpriced \(the favorite–longshot bias\)/)).toBeInTheDocument();
  });


  it('lists the rules best first with bets, stake, PnL, ROI, edge per share and drawdown', async () => {
    const { user } = renderBacktest();
    const roi = await findCard(ROI);
    await within(roi).findByText(ROI_TAKEAWAY);
    const table = await openTable(user, roi);
    expect(tableHeaders(table)).toEqual(['Rule', 'Bets', 'Staked', 'PnL', 'ROI', 'Edge per share', 'Max drawdown']);
    expect(tableRows(table)).toEqual([
      ['Follow the skilled: 24 h flow ≥ $10k', '3,722', '$805.5K', '−$92.9K', '−11.5% [−15.5%, −7.4%]', '−0.7¢', '$94.3K'],
      ['Recalibrated price (baseline), θ = 2 pp', '7,851', '$1.8M', '−$241.7K', '−13.4% [−18.1%, −8.1%]', '−0.9¢', '$252.2K'],
      ['Random: always outcome 2', '17,615', '$2M', '−$415.9K', '−21.0% [−24.5%, −17.1%]', '−0.5¢', '$416K'],
      ['Random: always outcome 1', '20,046', '$2.3M', '−$585.6K', '−25.6% [−29.2%, −21.5%]', '−1.3¢', '$585.6K'],
      ['LightGBM: + flow, θ = 15 pp', '14', '$5.9K', '−$5.2K', '−87.5% [−99.8%, −37.5%]', '−1.9¢', '$5.3K'],
    ]);
  });


  it('offers the four fee levels, 1% chosen, and reads the rules at another one', async () => {
    const { user } = renderBacktest();
    const roi = await findCard(ROI);
    await within(roi).findByText(ROI_TAKEAWAY);
    expect(within(roi).getAllByRole('button').filter((button) => /%$/.test(button.textContent)).map((button) => [button.textContent, button.getAttribute('aria-pressed')])).toEqual([
      ['0%', 'false'], ['1%', 'true'], ['2%', 'false'], ['3%', 'false'],
    ]);
    await user.click(within(roi).getByRole('button', { name: '0%' }));
    expect(within(roi).getByText('All 2 rules reliably lose; the best, "Follow the skilled: 24 h flow ≥ $10k", returns −10.1% [−14.1%, −6.0%]; random entry returns −24.2%.')).toBeInTheDocument();
    expect(within(roi).getByText('ROI with 95% CI · R — daily scans · TEST · 0% fee')).toBeInTheDocument();
  });


  it('keeps the fee chosen when the selected level is clicked again', async () => {
    const { user } = renderBacktest();
    const roi = await findCard(ROI);
    await within(roi).findByText(ROI_TAKEAWAY);
    await user.click(within(roi).getByRole('button', { name: '1%' }));
    expect(within(roi).getByRole('button', { name: '1%' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(roi).getByText(ROI_TAKEAWAY)).toBeInTheDocument();
  });


  it('says "No data" at a fee level the table has no rules for', async () => {
    const { user } = renderBacktest();
    const roi = await findCard(ROI);
    await within(roi).findByText(ROI_TAKEAWAY);
    await user.click(within(roi).getByRole('button', { name: '2%' }));
    expect(within(roi).getByText('No data')).toBeInTheDocument();
    expect(within(roi).queryByText(/rules reliably/)).toBeNull();
  });


  it('reads the up/down family: none reliably earns, some lose, the rest are not significant', async () => {
    renderBacktest('U');
    const roi = await findCard(ROI);
    expect(await within(roi).findByText('No rule reliably makes money: 2 lose, 2 are not significant (the best, "Follow the top 1%: 24 h flow ≥ $10k", returns +16.9% [−14.9%, +48.6%]); random entry returns −7.1%.')).toBeInTheDocument();
    expect(within(roi).getByText('ROI with 95% CI · U — crypto Up/Down · TEST · 1% fee')).toBeInTheDocument();
  });


  it('counts the rules whose interval sits above 0 when some do', async () => {
    answerTable('signals', 'backtest_summary', (rows) => rows.map((row) => (row.fam === 'U' && row.strategy === 'flow:fl_top1_24h' ? { ...row, roi_lo: 0.021 } : row)));
    renderBacktest('U');
    expect(await screen.findByText('1 of 4 rules has its CI above 0; the best, "Follow the top 1%: 24 h flow ≥ $10k", returns +16.9% [+2.1%, +48.6%]; random entry returns −7.1%.')).toBeInTheDocument();
  });


  it('shows R for the descriptive T family, and says T is not tradable', async () => {
    renderBacktest('T');
    const roi = await findCard(ROI);
    expect(await within(roi).findByText(ROI_TAKEAWAY)).toBeInTheDocument();
    expect(within(roi).getByText('ROI with 95% CI · R — daily scans (T is not tradable) · TEST · 1% fee')).toBeInTheDocument();
    expect(within(card(EQUITY)).getByText('$100k bankroll, ¼ Kelly · R — daily scans (T is not tradable) · TEST · 1% fee')).toBeInTheDocument();
  });


  it('leaves the benchmarks out of the reading when the family has none', async () => {
    answerTable('signals', 'backtest_summary', (rows) => rows.filter((row) => !row.strategy.startsWith('flow:bench')));
    renderBacktest();
    expect(await screen.findByText('All 3 rules reliably lose; the best, "Follow the skilled: 24 h flow ≥ $10k", returns −11.5% [−15.5%, −7.4%].')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The equity curves
// -----------------------------------------------------------
//
// The cumulative PnL of three rules, $100k bank, ¼ Kelly.
// -----------------------------------------------------------

describe('BacktestSection — the cumulative PnL', () => {

  beforeEach(() => quietCharts());


  it('reads each line\'s last value up to the last day', async () => {
    renderBacktest();
    const equity = await findCard(EQUITY);
    expect(await within(equity).findByText(EQUITY_TAKEAWAY)).toBeInTheDocument();
    expect(within(equity).getByText('$100k bankroll, ¼ Kelly · R — daily scans · TEST · 1% fee')).toBeInTheDocument();
  });


  it('names the lines after the rules and their parameters', async () => {
    renderBacktest();
    const equity = await findCard(EQUITY);
    await within(equity).findByText(EQUITY_TAKEAWAY);
    expect(within(equity).getAllByRole('listitem').map((item) => item.textContent)).toEqual(LINES);
  });


  it('lists every day with each rule\'s cumulative PnL, a dash for a day a rule has none — other rules left out', async () => {
    const { user } = renderBacktest();
    const equity = await findCard(EQUITY);
    await within(equity).findByText(EQUITY_TAKEAWAY);
    const table = await openTable(user, equity);
    expect(tableHeaders(table)).toEqual(['Day', ...LINES]);
    expect(tableRows(table)).toEqual([
      ['2026-01-01', '−$2.1K', '+$198', '−$718'],
      ['2026-04-15', '—', '−$241.7K', '—'],
      ['2026-04-16', '−$92.9K', '—', '−$585.6K'],
    ]);
  });


  it('follows the family, a dash for a rule without a line', async () => {
    renderBacktest('U');
    expect(await screen.findByText('By 2026-04-15: skilled-flow rule −$64.2K, recalibrated-price rule —, random entry —.')).toBeInTheDocument();
  });


  it('says "No data" when the family has no equity rows', async () => {
    answerTable('signals', 'backtest_equity', (rows) => rows.filter((row) => row.fam !== 'R'));
    renderBacktest();
    expect(await within(await findCard(EQUITY)).findByText('No data')).toBeInTheDocument();
  });


  // A line takes its rule's parameter from the summary table
  it('names the equity lines with a dash for the parameter when the summary table failed — never "$NaN"', async () => {
    given.error('get', '/edges/signals/results/backtest_summary', 'internal server error', 500);
    renderBacktest();
    const equity = await findCard(EQUITY);
    await within(equity).findByText(/^By 2026-04-16:/);
    expect(equity).not.toHaveTextContent('NaN');
    expect(within(equity).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Follow the skilled: 24 h flow ≥ —', 'Recalibrated price (baseline), θ = —', 'Random: always outcome 1']);
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// Each card follows its own table.
// -----------------------------------------------------------

describe('BacktestSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds the ROI card\'s spinner while the root\'s table is on its way', async () => {
    given.hang('get', '/edges/signals/results/backtest_summary');
    renderBacktest();
    await screen.findByText(/^By 2026-04-16:/);
    expect(within(card(ROI)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed equity read in its own card', async () => {
    given.error('get', '/edges/signals/results/backtest_equity', 'internal server error', 500);
    renderBacktest();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(EQUITY)).getByRole('alert')).toBeInTheDocument();
    expect(await within(card(ROI)).findByText(ROI_TAKEAWAY)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// backtest_equity fails into the equity card's QueryError.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/signals/results/backtest_equity',
  fixture: RESULT_TABLES['signals/backtest_equity'],
  route: '/edges/signals',
  render: () => { quietCharts(); renderBacktest(); },
  chrome: () => card(EQUITY),
  loaded: async () => { expect(await screen.findByText(EQUITY_TAKEAWAY)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(EQUITY)).getByRole('progressbar'),
});
