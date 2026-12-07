// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: RuleSection (Q5), the best
//  out-of-sample rule
//
//  The section against the backend double, fed the page
//  root's q5_test table through the real result-table hook:
//  the warning that the rule is measured, not tradable — with
//  its headline TEST numbers (D = 4 s, W = 5 s) when the
//  table has them; the net return by fill delay (gone from
//  6 s on), by month (the 5 min edge decays) and by asset for
//  the card's own horizon toggle (largest turnover first),
//  each with its takeaway and every value in its table view;
//  the cards when the table lacks the rows a reading needs;
//  and the loading and failed states, all three cards
//  following the one table. Its backend contract runs on the
//  whole page (page-tables/), which reads it.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import RuleSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/RuleSection/RuleSection';


// The cards' titles
const DELAY = 'Return by delay';
const MONTH = 'Does the edge last?';
const ASSETS = 'By asset';

// The takeaways of the fixture table
const DELAY_TAKEAWAY = 'With a 4 s delay the rule nets +17.1% (15 min) and +6.4% (5 min) per $1; when the trade fills ≥ 6 s after the decision — +4.3% and −3.1%: the edge is gone.';
const MONTH_TAKEAWAY = 'In the 5 min markets the net return fell from +22.2% (2026-02) to −1.3% (2026-04) — the edge is fading.';
const ASSETS_15M = 'Reliably positive (CI above 0): BTC, DOGE; none is reliably negative.';







// -----------------------------------------------------------
// renderRule
// -----------------------------------------------------------
//
// The section as the page root mounts it — q5_test fetched
// with the app's own hook and handed down — on the page's
// route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderRule() {
  return renderPage(
    <ResultTable study="crypto_updown" name="q5_test">{(table) => <RuleSection table={table} />}</ResultTable>,
    { route: '/edges/crypto-updown' },
  );
}







// -----------------------------------------------------------
// The warning
// -----------------------------------------------------------
//
// Measured, not tradable: the latency race, and the headline
// numbers behind the tile.
// -----------------------------------------------------------

describe('RuleSection — measured, not tradable', () => {

  beforeEach(() => quietCharts());


  it('warns it is a latency race and quotes the headline TEST returns, turnover and concentration', async () => {
    renderRule();
    const warning = (await screen.findByText('Measured, but not tradable without sub-second infrastructure.')).closest('[role="alert"]');
    expect(warning).toHaveTextContent('It is a latency race: the edge depends on hitting a stale quote within a few seconds');
    expect(await within(warning).findByText(/^In TEST/)).toHaveTextContent(
      'In TEST (D = 4 s, W = 5 s): 15 min +17.1% per $1 ($8.3K a day, 10,554 trades); 5 min +6.4% ($29K a day). The largest 1% of trades carry 63% of the 15 min profit.',
    );
  });


  it('keeps the warning but leaves the numbers out when the table lacks a headline row', async () => {
    answerTable('crypto_updown', 'q5_test', (rows) => rows.filter((row) => !(row.horizon === '5m' && row.slice === 'ALL')));
    renderRule();
    const warning = (await screen.findByText('Measured, but not tradable without sub-second infrastructure.')).closest('[role="alert"]');
    await findCard(ASSETS);
    await within(card(ASSETS)).findByText(/^Reliably positive/);
    expect(within(warning).queryByText(/^In TEST/)).toBeNull();
  });
});







// -----------------------------------------------------------
// By delay
// -----------------------------------------------------------
//
// The net return when fills come D = 2 / 4 / 6 / 8 s after
// the decision, 5 and 15 min side by side.
// -----------------------------------------------------------

describe('RuleSection — the return by fill delay', () => {

  beforeEach(() => quietCharts());


  it('reads the 4 s return against the 6 s one — the edge is gone', async () => {
    renderRule();
    const delay = await findCard(DELAY);
    expect(await within(delay).findByText(DELAY_TAKEAWAY)).toBeInTheDocument();
    expect(within(delay).getByText('Net return per $1 after the actual fees, by how many seconds later the trade fills · TEST')).toBeInTheDocument();
    expect(within(delay).getByText('D — the seconds from the decision to the trades taken as evidence of liquidity; W = 5 s window. 95% CI.')).toBeInTheDocument();
  });


  it('lists every delay with both horizons\' net return and CI in the 5 s window only', async () => {
    const { user } = renderRule();
    const delay = await findCard(DELAY);
    await within(delay).findByText(DELAY_TAKEAWAY);
    const table = await openTable(user, delay);
    expect(tableHeaders(table)).toEqual(['Delay D', '15 min', '5 min']);
    expect(tableRows(table)).toEqual([
      ['2 s', '+29.3% [+20.4%, +39.5%]', '+34.6% [+29.9%, +39.2%]'],
      ['4 s', '+17.1% [+7.9%, +28.1%]', '+6.4% [+2.2%, +11.1%]'],
      ['6 s', '+4.3% [−2.0%, +11.5%]', '−3.1% [−6.2%, −0.2%]'],
      ['8 s', '−0.5% [−5.2%, +4.8%]', '−3.3% [−5.6%, −1.0%]'],
    ]);
  });


  it('names both horizons in the legend', async () => {
    renderRule();
    const delay = await findCard(DELAY);
    await within(delay).findByText(DELAY_TAKEAWAY);
    expect(within(delay).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['5 min', '15 min']);
  });


  it('writes a dash for a delay a horizon was not tested at, and reads no takeaway without the 6 s rows', async () => {
    answerTable('crypto_updown', 'q5_test', (rows) => rows.filter((row) => !(row.slice === 'ALL' && row.D === 6)));
    const { user } = renderRule();
    const delay = await findCard(DELAY);
    await within(delay).findByRole('button', { name: 'Table' });
    expect(within(delay).queryByText(/^With a 4 s delay/)).toBeNull();
    expect(tableRows(await openTable(user, delay))[2]).toEqual(['6 s', '—', '—']);
  });
});







// -----------------------------------------------------------
// By month
// -----------------------------------------------------------
//
// The same rule at D = 4 s by month: does the edge last?
// -----------------------------------------------------------

describe('RuleSection — the return by month', () => {

  beforeEach(() => quietCharts());


  it('reads the 5 min return\'s fall from the first month to the last', async () => {
    renderRule();
    const month = await findCard(MONTH);
    expect(await within(month).findByText(MONTH_TAKEAWAY)).toBeInTheDocument();
    expect(within(month).getByText('Net return per $1 by month · D = 4 s, W = 5 s · TEST')).toBeInTheDocument();
  });


  it('lists every month in order with both horizons in the table view', async () => {
    const { user } = renderRule();
    const month = await findCard(MONTH);
    await within(month).findByText(MONTH_TAKEAWAY);
    const table = await openTable(user, month);
    expect(tableHeaders(table)).toEqual(['Month', '15 min', '5 min']);
    expect(tableRows(table)).toEqual([
      ['2026-02', '+10.5% [−3.9%, +28.6%]', '+22.2% [+6.7%, +44.0%]'],
      ['2026-04', '+20.9% [+5.1%, +40.8%]', '−1.3% [−6.8%, +5.5%]'],
    ]);
  });


  it('reads no takeaway when a month has no 5 min row, and writes a dash for it', async () => {
    answerTable('crypto_updown', 'q5_test', (rows) => rows.filter((row) => !(row.horizon === '5m' && row.slice === 'month=2026-04')));
    const { user } = renderRule();
    const month = await findCard(MONTH);
    await within(month).findByRole('button', { name: 'Table' });
    expect(within(month).queryByText(/^In the 5 min markets/)).toBeNull();
    expect(tableRows(await openTable(user, month))[1]).toEqual(['2026-04', '+20.9% [+5.1%, +40.8%]', '—']);
  });
});







// -----------------------------------------------------------
// By asset
// -----------------------------------------------------------
//
// One horizon at a time (the card's own toggle), the assets
// ordered by turnover per day.
// -----------------------------------------------------------

describe('RuleSection — the return by asset', () => {

  beforeEach(() => quietCharts());


  it('reads which assets are reliably positive or negative for 15 min windows', async () => {
    renderRule();
    const assets = await findCard(ASSETS);
    expect(await within(assets).findByText(ASSETS_15M)).toBeInTheDocument();
    expect(within(assets).getByText('Net return per $1 · 15 min · D = 4 s, W = 5 s · TEST · sorted by daily volume')).toBeInTheDocument();
    expect(within(assets).getByText('The small DOGE and BNB books show large returns, but only a few hundred dollars of volume a day.')).toBeInTheDocument();
  });


  it('lists the assets largest turnover first with return, trades and daily cost', async () => {
    const { user } = renderRule();
    const assets = await findCard(ASSETS);
    await within(assets).findByText(ASSETS_15M);
    const table = await openTable(user, assets);
    expect(tableHeaders(table)).toEqual(['Asset', 'Net return', 'Trades', 'Cost per day']);
    expect(tableRows(table)).toEqual([
      ['BTC', '+23.5% [+10.8%, +38.0%]', '2,311', '$5.5K'],
      ['ETH', '+5.0% [−4.2%, +16.6%]', '2,403', '$1.6K'],
      ['SOL', '−2.7% [−12.3%, +6.4%]', '2,217', '$687'],
      ['DOGE', '+55.9% [+42.3%, +71.8%]', '869', '$142'],
    ]);
  });


  it('switches to 5 min windows on its own toggle', async () => {
    const { user } = renderRule();
    const assets = await findCard(ASSETS);
    await within(assets).findByText(ASSETS_15M);
    await user.click(within(assets).getByRole('button', { name: '5 min' }));
    expect(within(assets).getByRole('button', { name: '5 min' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(assets).getByText('Reliably positive (CI above 0): BTC; reliably negative: SOL.')).toBeInTheDocument();
    expect(within(assets).getByText('Net return per $1 · 5 min · D = 4 s, W = 5 s · TEST · sorted by daily volume')).toBeInTheDocument();
    expect(tableRows(await openTable(user, assets))).toEqual([
      ['BTC', '+8.9% [+3.3%, +14.9%]', '8,432', '$26.4K'],
      ['SOL', '−11.1% [−15.6%, −5.9%]', '7,835', '$2.2K'],
    ]);
  });


  it('says so when no asset is reliably positive either', async () => {
    answerTable('crypto_updown', 'q5_test', (rows) => rows.map((row) => (row.slice.startsWith('asset=') ? { ...row, net_sched_lo: -0.01, net_sched_hi: 0.02 } : row)));
    renderRule();
    expect(await screen.findByText('No asset is reliably positive; none is reliably negative.')).toBeInTheDocument();
  });


  it('leaves out the asset rows of other delays and windows', async () => {
    answerTable('crypto_updown', 'q5_test', (rows) => [...rows, { ...rows.find((row) => row.slice === 'asset=BTC'), slice: 'asset=XRP', D: 6 }]);
    const { user } = renderRule();
    const assets = await findCard(ASSETS);
    await within(assets).findByText(ASSETS_15M);
    expect(tableRows(await openTable(user, assets)).map(([asset]) => asset)).toEqual(['BTC', 'ETH', 'SOL', 'DOGE']);
  });


  it('says "No data" when the table has no asset rows for the horizon', async () => {
    answerTable('crypto_updown', 'q5_test', (rows) => rows.filter((row) => !(row.horizon === '5m' && row.slice.startsWith('asset='))));
    const { user } = renderRule();
    const assets = await findCard(ASSETS);
    await within(assets).findByText(ASSETS_15M);
    await user.click(within(assets).getByRole('button', { name: '5 min' }));
    expect(within(assets).getByText('No data')).toBeInTheDocument();
    expect(within(assets).queryByText(/^(Reliably positive|No asset is reliably positive)/)).toBeNull();
  });
});







// -----------------------------------------------------------
// Empty, loading and failed
// -----------------------------------------------------------
//
// All three cards follow the one table.
// -----------------------------------------------------------

describe('RuleSection — empty, loading and failed', () => {

  beforeEach(() => quietCharts());


  it('says "No data" in every card for an empty table', async () => {
    answerTable('crypto_updown', 'q5_test', () => []);
    renderRule();
    await findCard(DELAY);
    expect(await screen.findAllByText('No data')).toHaveLength(3);
  });


  it('holds all three spinners while the table is on its way', async () => {
    given.hang('get', '/edges/crypto_updown/results/q5_test');
    renderRule();
    await findCard(DELAY);
    for (const title of [DELAY, MONTH, ASSETS]) expect(within(card(title)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows the failure in all three cards, each with a retry that brings the data back', async () => {
    given.error('get', '/edges/crypto_updown/results/q5_test', 'internal server error', 500);
    const { user } = renderRule();
    expect(await screen.findAllByText(SAYS.server)).toHaveLength(3);
    given.json('get', '/edges/crypto_updown/results/q5_test', RESULT_TABLES['crypto_updown/q5_test']);
    await user.click(within(card(MONTH)).getByRole('button', { name: 'Try again' }));
    expect(await within(card(DELAY)).findByText(DELAY_TAKEAWAY)).toBeInTheDocument();
    expect(screen.queryByText(SAYS.server)).toBeNull();
  });
});
