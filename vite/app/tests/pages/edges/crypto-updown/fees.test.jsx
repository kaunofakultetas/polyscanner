// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: FeesSection, the V1-era fee
//  regimes recovered from the tape
//
//  The section against the backend double, fed the page
//  root's fees_daily through the real result-table hook and
//  reading fees_residual_by_price itself: the notice that
//  these are V1-exchange fees, not today's; the daily
//  measured fee over the regime-A curve per horizon (days
//  under 50 fills left out) with the regime dating in its
//  takeaway — B everywhere on one day, or each date with its
//  horizons, A grouped the same way — and the footer table of
//  start dates; the measured fee by price for the page's
//  horizon (15 min for 1 d, which has no series) and a chosen
//  month (the latest by default), read against the A and B
//  curves at p ≈ 0.5; every value in the table views; the
//  empty, loading and failed cards; and the backend contract
//  of the by-price table (fees_daily's runs on the whole
//  page, page-tables/).
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, optionsOf, pick, quietCharts, select, tableHeaders, tableRows } from '../../../support/f/edges';
import FeesSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/FeesSection/FeesSection';


// The cards' titles
const TIMELINE = 'Fee regimes from the fill tape';
const BY_PRICE = 'Measured fee by price';

// The takeaways of the default setting
const STARTS = 'Regime B (0.0722·(1−p)) on every horizon from 2026-03-31; regime A (0.25·(p(1−p))²) began on 2026-01-07 (15 min), 2026-02-12 (5 min), 2026-03-06 (1 h, 4 h).';
const APRIL_15M = '2026-04: the measured fee at 50¢ is 3.65% of volume — matches regime B (3.6%).';







// -----------------------------------------------------------
// Fees
// -----------------------------------------------------------
//
// The section as the page root mounts it: the root's
// fees_daily fetched with the app's own hook and handed
// down, for the horizon the test gives.
//
// Used by:
//   - renderFees (below), the re-render test
// -----------------------------------------------------------

function Fees({ horizon }) {
  return (
    <ResultTable study="crypto_updown" name="fees_daily">
      {(daily) => <FeesSection filters={{ horizon, period: 'test' }} daily={daily} />}
    </ResultTable>
  );
}







// -----------------------------------------------------------
// renderFees
// -----------------------------------------------------------
//
// Fees (above) on the page's route, 15 min unless told
// otherwise.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderFees(horizon = '15m') {
  return renderPage(<Fees horizon={horizon} />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// The notice
// -----------------------------------------------------------
//
// What the section says before its charts.
// -----------------------------------------------------------

describe('FeesSection — the V1-era notice', () => {

  beforeEach(() => quietCharts());


  it('says first that these are the V1 exchange\'s fees read from the tape, not today\'s', async () => {
    renderFees();
    const notice = (await screen.findByText('These are the V1 exchange-era fees')).closest('[role="alert"]');
    expect(notice).toHaveTextContent(
      'These are the V1 exchange-era fees, recovered from the fill tape (until 2026-04-28), not today\'s rate. Since the V2 exchange, fees are read straight from the chain fills and measured nightly: in the Up/Down markets in May — about 1.9% at the mid price, less later.',
    );
  });
});







// -----------------------------------------------------------
// The regime timeline
// -----------------------------------------------------------
//
// The daily median of the measured fee over the A curve per
// horizon, and the regime dates read from it.
// -----------------------------------------------------------

describe('FeesSection — the regimes dated from the tape', () => {

  beforeEach(() => quietCharts());


  it('dates regime B on one day for every horizon and groups the horizons that entered A together', async () => {
    renderFees();
    const timeline = await findCard(TIMELINE);
    expect(await within(timeline).findByText(STARTS)).toBeInTheDocument();
    expect(within(timeline).getByText('Daily median: measured fee / regime-A curve · 0 — no fees, 1 — regime A')).toBeInTheDocument();
    expect(within(timeline).getByText('Shown: days with at least 50 fills by fully exited wallets. The B / A ratio depends on the price: 2.3 at 50¢, more for longshots.')).toBeInTheDocument();
  });


  it('names the four measured horizons in the legend', async () => {
    renderFees();
    const timeline = await findCard(TIMELINE);
    await within(timeline).findByText(STARTS);
    expect(within(timeline).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['5 min', '15 min', '1 h', '4 h']);
  });


  it('tabulates each horizon\'s first day, the end of its fee-free period and the A and B start dates', async () => {
    renderFees();
    const timeline = await findCard(TIMELINE);
    await within(timeline).findByText(STARTS);
    const starts = within(timeline).getByRole('table', { name: 'Regime start dates' });
    expect(tableHeaders(starts)).toEqual(['Horizon', 'Data from', 'Fee-free', 'A from', 'B from']);
    expect(tableRows(starts)).toEqual([
      ['5 min', '2026-02-12', 'no', '2026-02-12', '2026-03-31'],
      ['15 min', '2025-09-15', 'until 2026-01-06', '2026-01-07', '2026-03-31'],
      ['1 h', '2025-05-29', 'until 2026-03-05', '2026-03-06', '2026-03-31'],
      ['4 h', '2026-02-01', 'until 2026-03-05', '2026-03-06', '2026-03-31'],
    ]);
  });


  it('lists every readable day with each horizon\'s ratio in the table view — days under 50 fills left out', async () => {
    const { user } = renderFees();
    const timeline = await findCard(TIMELINE);
    await within(timeline).findByText(STARTS);
    // the footer's start-date table stays under the table view — the view's own table is named after the card
    await user.click(within(timeline).getByRole('button', { name: 'Table' }));
    const table = within(timeline).getByRole('table', { name: TIMELINE });
    expect(tableHeaders(table)).toEqual(['Day', '5 min', '15 min', '1 h', '4 h']);
    expect(tableRows(table)).toEqual([
      ['2025-05-29', '—', '—', '0.03×', '—'],
      ['2025-09-15', '—', '0.03×', '—', '—'],
      ['2026-01-06', '—', '0.03×', '—', '—'],
      ['2026-01-07', '—', '1.01×', '—', '—'],
      ['2026-02-01', '—', '—', '—', '0.02×'],
      ['2026-02-12', '1.01×', '—', '—', '—'],
      ['2026-03-05', '—', '—', '0.03×', '0.03×'],
      ['2026-03-06', '—', '—', '1.01×', '1.01×'],
      ['2026-03-30', '1.40×', '1.44×', '—', '—'],
      ['2026-03-31', '2.61×', '2.72×', '3.20×', '4.18×'],
    ]);
  });


  it('lists each B date with its horizons when they switched on different days', async () => {
    answerTable('crypto_updown', 'fees_daily', (rows) => rows.map((row) => (row.horizon === '4h' && row.date === '2026-03-31' ? { ...row, date: '2026-03-29' } : row)));
    renderFees();
    expect(await screen.findByText('Regime B (0.0722·(1−p)) from 2026-03-29 (4 h), 2026-03-31 (5 min, 15 min, 1 h); regime A (0.25·(p(1−p))²) began on 2026-01-07 (15 min), 2026-02-12 (5 min), 2026-03-06 (1 h, 4 h).')).toBeInTheDocument();
  });


  it('leaves the A sentence out when no horizon went through regime A', async () => {
    answerTable('crypto_updown', 'fees_daily', (rows) => rows.filter((row) => !(row.med_over_a >= 0.5 && row.med_over_a < 1.7)));
    renderFees();
    expect(await screen.findByText('Regime B (0.0722·(1−p)) on every horizon from 2026-03-31.')).toBeInTheDocument();
  });


  it('writes a dash for regime B when no horizon reached it', async () => {
    answerTable('crypto_updown', 'fees_daily', (rows) => rows.filter((row) => row.med_over_a < 1.7));
    renderFees();
    const timeline = await findCard(TIMELINE);
    expect(await within(timeline).findByText(/^Regime B \(0\.0722·\(1−p\)\) from —; regime A/)).toBeInTheDocument();
    expect(tableRows(within(timeline).getByRole('table', { name: 'Regime start dates' })).map((row) => row[4])).toEqual(['—', '—', '—', '—']);
  });


  it('says "No data" without the footer when no day has enough fills', async () => {
    answerTable('crypto_updown', 'fees_daily', (rows) => rows.map((row) => ({ ...row, n: 20 })));
    renderFees();
    const timeline = await findCard(TIMELINE);
    expect(await within(timeline).findByText('No data')).toBeInTheDocument();
    expect(within(timeline).queryByRole('table', { name: 'Regime start dates' })).toBeNull();
  });
});







// -----------------------------------------------------------
// The fee by price
// -----------------------------------------------------------
//
// One month's measured median fee per 5 % price bucket
// against the A curve and the B formula.
// -----------------------------------------------------------

describe('FeesSection — the measured fee by price', () => {

  beforeEach(() => quietCharts());


  it('opens on the latest month and reads its mid-price fee as regime B', async () => {
    renderFees();
    const byPrice = await findCard(BY_PRICE);
    expect(await within(byPrice).findByText(APRIL_15M)).toBeInTheDocument();
    expect(within(byPrice).getByText('15 min · 2026-04 · median per 5% price bin')).toBeInTheDocument();
    expect(select('Month', byPrice)).toHaveTextContent('2026-04');
    expect(within(byPrice).getByText('Fee — the residual tokens as a share of volume; the SELL-side and 1 d market fees are only assumed in the study, and maker rebates are unknown.')).toBeInTheDocument();
  });


  it('offers the horizon\'s months, newest first', async () => {
    const { user } = renderFees();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(APRIL_15M);
    expect(await optionsOf(user, 'Month', byPrice)).toEqual(['2026-04', '2026-03', '2026-02', '2025-12']);
  });


  it('reads each month against the regimes: A, between regimes, almost no fees', async () => {
    const { user } = renderFees();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(APRIL_15M);
    await pick(user, 'Month', '2026-02', byPrice);
    expect(within(byPrice).getByText('2026-02: the measured fee at 50¢ is 1.56% of volume — matches regime A (1.56%).')).toBeInTheDocument();
    await pick(user, 'Month', '2026-03', byPrice);
    expect(within(byPrice).getByText('2026-03: the measured fee at 50¢ is 2.20% of volume — between regimes (the regime changed that month).')).toBeInTheDocument();
    await pick(user, 'Month', '2025-12', byPrice);
    expect(within(byPrice).getByText('2025-12: the measured fee at 50¢ is 0.02% of volume — almost no fees.')).toBeInTheDocument();
    expect(within(byPrice).getByText('15 min · 2025-12 · median per 5% price bin')).toBeInTheDocument();
  });


  it('lists every bucket by price with the measured fee, the A curve and the B formula in the table view', async () => {
    const { user } = renderFees();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(APRIL_15M);
    const table = await openTable(user, byPrice);
    expect(tableHeaders(table)).toEqual(['Mean price', 'n', 'Measured', 'A curve', 'B curve']);
    expect(tableRows(table)).toEqual([
      ['12.7¢', '2,639', '6.32%', '0.31%', '6.30%'],
      ['47.8¢', '13,519', '3.80%', '1.56%', '3.77%'],
      ['52.6¢', '11,065', '3.46%', '1.55%', '3.42%'],
      ['87.8¢', '6,728', '0.94%', '0.29%', '0.88%'],
    ]);
  });


  it('names the measured series and the two model curves in the legend', async () => {
    renderFees();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(APRIL_15M);
    expect(within(byPrice).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Measured', 'A: 0.25·(p(1−p))²', 'B: 0.0722·(1−p)']);
  });


  it('follows the page\'s horizon', async () => {
    renderFees('1h');
    const byPrice = await findCard(BY_PRICE);
    expect(await within(byPrice).findByText('2026-04: the measured fee at 50¢ is 3.61% of volume — matches regime B (3.6%).')).toBeInTheDocument();
    expect(within(byPrice).getByText('1 h · 2026-04 · median per 5% price bin')).toBeInTheDocument();
  });


  it('shows 15 min for daily windows, which have no fee series', async () => {
    renderFees('1d');
    const byPrice = await findCard(BY_PRICE);
    expect(await within(byPrice).findByText(APRIL_15M)).toBeInTheDocument();
    expect(within(byPrice).getByText('15 min · 2026-04 · median per 5% price bin')).toBeInTheDocument();
  });


  it('keeps a chosen month across a horizon change when the new horizon has it, else shows its latest', async () => {
    const { user, rerender } = renderFees();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(APRIL_15M);
    await pick(user, 'Month', '2026-02', byPrice);
    rerender(<Fees horizon="1h" />);
    expect(await screen.findByText('1 h · 2026-04 · median per 5% price bin')).toBeInTheDocument();
    rerender(<Fees horizon="15m" />);
    expect(await screen.findByText('15 min · 2026-02 · median per 5% price bin')).toBeInTheDocument();
  });


  it('says "No data", without a month select, for a horizon the table does not cover', async () => {
    renderFees('4h');
    const byPrice = await findCard(BY_PRICE);
    expect(await within(byPrice).findByText('No data')).toBeInTheDocument();
    expect(within(byPrice).getByText('4 h · — · median per 5% price bin')).toBeInTheDocument();
    expect(within(byPrice).queryByRole('combobox')).toBeNull();
  });


  it('reads no takeaway for a month without the two middle buckets', async () => {
    answerTable('crypto_updown', 'fees_residual_by_price', (rows) => rows.filter((row) => !(row.month === '2026-04' && row.p_bucket !== '(0.1, 0.15]')));
    const { user } = renderFees();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByRole('button', { name: 'Table' });
    expect(within(byPrice).queryByText(/^2026-04: the measured fee at 50¢/)).toBeNull();
    expect(tableRows(await openTable(user, byPrice))).toEqual([['12.7¢', '2,639', '6.32%', '0.31%', '6.30%']]);
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// Each card follows its own table.
// -----------------------------------------------------------

describe('FeesSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds the timeline\'s spinner while the root\'s table is on its way', async () => {
    given.hang('get', '/edges/crypto_updown/results/fees_daily');
    renderFees();
    await screen.findByText(APRIL_15M);
    expect(within(card(TIMELINE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed by-price read in its own card', async () => {
    given.error('get', '/edges/crypto_updown/results/fees_residual_by_price', 'internal server error', 500);
    renderFees();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(BY_PRICE)).getByRole('alert')).toBeInTheDocument();
    expect(await within(card(TIMELINE)).findByText(STARTS)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The by-price table fails into its own card's QueryError.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/crypto_updown/results/fees_residual_by_price',
  fixture: RESULT_TABLES['crypto_updown/fees_residual_by_price'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderFees(); },
  chrome: () => card(BY_PRICE),
  loaded: async () => { expect(await screen.findByText(APRIL_15M)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(BY_PRICE)).getByRole('progressbar'),
});
