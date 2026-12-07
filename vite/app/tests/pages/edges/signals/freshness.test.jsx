// -----------------------------------------------------------
//  [*] Tests — Signals: FreshnessSection, where the wallet flow
//  helps the forecast
//
//  The key result of the signals study against the backend
//  double, fed the page root's freshness table through the
//  real result-table hook and reading by_month itself: the
//  flow's Δ log-loss by the age of the market's last fill
//  beside the price-shape + tape increment, read stalest
//  against freshest (helps, not significant, or even worse);
//  the flow increment month by month and the first month
//  from which it stays significant; every value in the table
//  views; the page's family and period (U has no freshness
//  split — the cards say so); the loading and failed cards;
//  and the backend contract of by_month (freshness's runs on
//  the whole page, page-tables/).
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import FreshnessSection from '@/systemPages/AdminPages/Edges/Signals/FreshnessSection/FreshnessSection';


// The cards' titles
const KEY = 'Where the flow helps: by the age of the last trade';
const MONTHLY = 'Flow contribution by month';

// The R TEST takeaways
const KEY_TAKEAWAY = 'In markets with no trade for > 24 h (28% of rows), the flow improves log-loss by −0.0074 [−0.0088, −0.0060]; when the last trade is ≤ 5 min old, it even makes the forecast worse (+0.0005 [+0.0001, +0.0009]): an active market\'s price already reflects the flow.';
const MONTHLY_TAKEAWAY = 'The flow improves the forecast every month from 2025-11 on (CI below 0); before that, not significantly.';

// What both cards say for the up/down family
const NO_U = 'Crypto Up/Down markets (U) trade without pause — there is no data for this breakdown; choose R or T.';







// -----------------------------------------------------------
// renderFreshness
// -----------------------------------------------------------
//
// The section as the page root mounts it — the root's
// freshness table fetched with the app's own hook and handed
// down — for the family and period the test gives.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderFreshness(fam = 'R', split = 'test') {
  return renderPage(
    <ResultTable study="signals" name="freshness">{(freshness) => <FreshnessSection filters={{ fam, split }} freshness={freshness} />}</ResultTable>,
    { route: '/edges/signals' },
  );
}







// -----------------------------------------------------------
// The key chart
// -----------------------------------------------------------
//
// The flow's gain by the age of the last fill.
// -----------------------------------------------------------

describe('FreshnessSection — where the flow helps: by the age of the last fill', () => {

  beforeEach(() => quietCharts());


  it('reads the gain in stale markets against a slightly worse forecast in active ones', async () => {
    renderFreshness();
    const key = await findCard(KEY);
    expect(await within(key).findByText(KEY_TAKEAWAY)).toBeInTheDocument();
    expect(within(key).getByText('Δ log-loss from adding the wallet flow · R — daily scans · TEST · lower is better · 95% CI')).toBeInTheDocument();
    expect(within(key).getByText(/^Flow — LightGBM with the wallet flow vs the same model without it/)).toBeInTheDocument();
  });


  it('names both increments in the legend', async () => {
    renderFreshness();
    const key = await findCard(KEY);
    await within(key).findByText(KEY_TAKEAWAY);
    expect(within(key).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Flow beyond price and tape', 'Price shape + tape']);
  });


  it('lists every age bucket, freshest first, with its share, rows and three increments', async () => {
    const { user } = renderFreshness();
    const key = await findCard(KEY);
    await within(key).findByText(KEY_TAKEAWAY);
    const table = await openTable(user, key);
    expect(tableHeaders(table)).toEqual(['Age · share of rows', 'Rows', 'Flow', 'Price shape + tape', 'Total vs baseline']);
    expect(tableRows(table)).toEqual([
      ['≤ 5 min · 7%', '63,394', '+0.0005 [+0.0001, +0.0009]', '−0.0014', '−0.0010'],
      ['5 min – 1 h · 18%', '176,702', '+0.0002 [−0.0001, +0.0005]', '−0.0017', '−0.0015'],
      ['1–24 h · 48%', '459,523', '−0.0008 [−0.0010, −0.0005]', '−0.0042', '−0.0049'],
      ['> 24 h · 28%', '267,779', '−0.0074 [−0.0088, −0.0060]', '−0.0188', '−0.0262'],
    ]);
  });


  it('reads an active market\'s flow as not significant in VALID, dashes where only the flow was published', async () => {
    const { user } = renderFreshness('R', 'valid');
    const key = await findCard(KEY);
    expect(await within(key).findByText('In markets with no trade for > 24 h (35% of rows), the flow improves log-loss by −0.0024 [−0.0046, −0.0005]; when the last trade is ≤ 5 min old, it is not significant (+0.0007): an active market\'s price already reflects the flow.')).toBeInTheDocument();
    expect(tableRows(await openTable(user, key))).toEqual([
      ['≤ 5 min · 5%', '34,634', '+0.0007 [−0.0003, +0.0016]', '—', '—'],
      ['> 24 h · 35%', '254,653', '−0.0024 [−0.0046, −0.0005]', '—', '—'],
    ]);
  });


  it('says the flow helps in active markets too when their interval sits below 0', async () => {
    answerTable('signals', 'freshness', (rows) => rows.map((row) => (row.stale === '<=5m' && row.increment === 'flow' && row.split === 'test' && row.fam === 'R' ? { ...row, d_ll: -0.0003, d_ll_lo: -0.0006, d_ll_hi: -0.0001 } : row)));
    renderFreshness();
    expect(await screen.findByText(/ old, it helps \(−0\.0003 \[−0\.0006, −0\.0001\]\): an active market's price already reflects the flow\.$/)).toBeInTheDocument();
  });


  it('reads no takeaway without both the stalest and the freshest bucket', async () => {
    answerTable('signals', 'freshness', (rows) => rows.filter((row) => row.stale !== '<=5m'));
    const { user } = renderFreshness();
    const key = await findCard(KEY);
    await within(key).findByRole('button', { name: 'Table' });
    expect(within(key).queryByText(/^In markets with no trade/)).toBeNull();
    expect(tableRows(await openTable(user, key))).toHaveLength(3);
  });


  it('follows the T family', async () => {
    renderFreshness('T');
    expect(await screen.findByText('In markets with no trade for > 24 h (24% of rows), the flow improves log-loss by −0.0055 [−0.0067, −0.0043]; when the last trade is ≤ 5 min old, it is not significant (+0.0003): an active market\'s price already reflects the flow.')).toBeInTheDocument();
  });


  it('says the up/down family has no freshness split, in both cards', async () => {
    renderFreshness('U');
    const key = await findCard(KEY);
    expect(await within(key).findByText('No data for this selection')).toBeInTheDocument();
    expect(within(key).getByText(NO_U)).toBeInTheDocument();
    expect(within(card(MONTHLY)).getByText(NO_U)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The monthly view
// -----------------------------------------------------------
//
// The flow increment month by month (walk-forward).
// -----------------------------------------------------------

describe('FreshnessSection — the flow increment month by month', () => {

  beforeEach(() => quietCharts());


  it('dates the first month from which every month\'s interval stays below 0', async () => {
    renderFreshness();
    const monthly = await findCard(MONTHLY);
    expect(await within(monthly).findByText(MONTHLY_TAKEAWAY)).toBeInTheDocument();
    expect(within(monthly).getByText('Δ log-loss from adding the flow · R — daily scans · walk-forward view · 95% CI')).toBeInTheDocument();
  });


  it('lists every month in order with its rows, Δ log-loss and relative change', async () => {
    const { user } = renderFreshness();
    const monthly = await findCard(MONTHLY);
    await within(monthly).findByText(MONTHLY_TAKEAWAY);
    const table = await openTable(user, monthly);
    expect(tableHeaders(table)).toEqual(['Month', 'Rows', 'Δ log-loss', 'Relative']);
    expect(tableRows(table)).toEqual([
      ['2025-07', '79,496', '−0.0011 [−0.0040, +0.0023]', '−0.45%'],
      ['2025-10', '137,807', '0.0000 [−0.0013, +0.0014]', '0.00%'],
      ['2025-11', '171,656', '−0.0013 [−0.0023, −0.0001]', '−0.43%'],
      ['2026-01', '284,041', '−0.0025 [−0.0033, −0.0017]', '−0.81%'],
      ['2026-04', '104,600', '−0.0021 [−0.0029, −0.0014]', '−0.60%'],
    ]);
  });


  it('sorts the months whatever order the table sends them in', async () => {
    answerTable('signals', 'by_month', (rows) => [...rows].reverse());
    const { user } = renderFreshness();
    const monthly = await findCard(MONTHLY);
    expect(await within(monthly).findByText(MONTHLY_TAKEAWAY)).toBeInTheDocument();
    expect(tableRows(await openTable(user, monthly)).map(([month]) => month)).toEqual(['2025-07', '2025-10', '2025-11', '2026-01', '2026-04']);
  });


  it('says the last month is not significant when its interval reaches 0', async () => {
    answerTable('signals', 'by_month', (rows) => rows.map((row) => (row.fam === 'R' && row.month === '2026-04' ? { ...row, d_ll_hi: 0.0004 } : row)));
    renderFreshness();
    expect(await screen.findByText('In the last month the flow\'s contribution is not significant.')).toBeInTheDocument();
  });


  it('follows the family — the period does not apply to the walk-forward view', async () => {
    renderFreshness('T', 'valid');
    const monthly = await findCard(MONTHLY);
    expect(await within(monthly).findByText(MONTHLY_TAKEAWAY)).toBeInTheDocument();
    expect(within(monthly).getByText(/^Δ log-loss from adding the flow · T — before the last trade · /)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// Each card follows its own table.
// -----------------------------------------------------------

describe('FreshnessSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds the key chart\'s spinner while the root\'s table is on its way', async () => {
    given.hang('get', '/edges/signals/results/freshness');
    renderFreshness();
    await screen.findByText(MONTHLY_TAKEAWAY);
    expect(within(card(KEY)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed monthly read in its own card', async () => {
    given.error('get', '/edges/signals/results/by_month', 'internal server error', 500);
    renderFreshness();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(MONTHLY)).getByRole('alert')).toBeInTheDocument();
    expect(await within(card(KEY)).findByText(KEY_TAKEAWAY)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// by_month fails into its own card's QueryError.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/signals/results/by_month',
  fixture: RESULT_TABLES['signals/by_month'],
  route: '/edges/signals',
  render: () => { quietCharts(); renderFreshness(); },
  chrome: () => card(MONTHLY),
  loaded: async () => { expect(await screen.findByText(MONTHLY_TAKEAWAY)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(MONTHLY)).getByRole('progressbar'),
});
