// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: LatencySection (Q2), how fast the
//  price catches up with Binance
//
//  The section against the backend double, fed the page
//  root's q2_event_response and q2_stale_fills through the
//  real result-table hook: the share of a fair-value jump the
//  15 min price has absorbed after 2 / 4 / 6 s and the time to
//  half absorption (with the 5 min one beside it when it
//  exists), every second at and after the jump in the table
//  view; the return of the takers who hit the stale side,
//  1–2 s after a jump against a slow bucket, every delay
//  bucket with its CI and turnover; the page's period
//  switching both; the empty, loading and failed cards. The
//  two tables' backend contracts run on the whole page
//  (page-tables/), which is what reads them.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import LatencySection from '@/systemPages/AdminPages/Edges/CryptoUpDown/LatencySection/LatencySection';


// The cards' titles
const ABSORPTION = 'How fast the price catches up with Binance';
const STALE = 'Who picks off the stale quotes';

// The TEST takeaways
const ABSORPTION_TEST = 'After a ≥ 10 pp fair-value jump the 15 min market prices in 13% within 2 s, 60% within 4 s, 84% within 6 s; half the jump within ~3.6 s (5 min: ~3.5 s).';
const STALE_TEST = 'Takers who hit a stale quote within 1–2 s earned +21.0% per $1 (15 min); after 11–20 s only +1.4%.';







// -----------------------------------------------------------
// Latency
// -----------------------------------------------------------
//
// The section as the page root mounts it: the root's two
// tables fetched with the app's own hook and handed down,
// for the period the test gives (the horizon does not
// apply — both charts compare 5 and 15 min).
//
// Used by:
//   - renderLatency (below)
// -----------------------------------------------------------

function Latency({ period }) {
  return (
    <ResultTable study="crypto_updown" name="q2_event_response">
      {(events) => (
        <ResultTable study="crypto_updown" name="q2_stale_fills">
          {(stale) => <LatencySection filters={{ horizon: '1d', period }} events={events} stale={stale} />}
        </ResultTable>
      )}
    </ResultTable>
  );
}







// -----------------------------------------------------------
// renderLatency
// -----------------------------------------------------------
//
// Latency (above) on the page's route, TEST unless told
// otherwise.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderLatency(period = 'test') {
  return renderPage(<Latency period={period} />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// The absorption card
// -----------------------------------------------------------
//
// After a fair-value jump of ≥ 10 pp: how much of it the
// market price has absorbed, second by second.
// -----------------------------------------------------------

describe('LatencySection — how fast the price absorbs a jump', () => {

  beforeEach(() => quietCharts());


  it('reads the 15 min absorption after 2, 4 and 6 s and both half-lives', async () => {
    renderLatency();
    const absorption = await findCard(ABSORPTION);
    expect(await within(absorption).findByText(ABSORPTION_TEST)).toBeInTheDocument();
    expect(within(absorption).getByText('Share of a fair-value jump priced in · TEST · 95% CI')).toBeInTheDocument();
    expect(within(absorption).getByText('Time is the chain\'s block time, which lags the off-chain match of the trade, so every latency is an upper bound.')).toBeInTheDocument();
  });


  it('names both horizons in the legend', async () => {
    renderLatency();
    const absorption = await findCard(ABSORPTION);
    await within(absorption).findByText(ABSORPTION_TEST);
    expect(within(absorption).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['5 min', '15 min']);
  });


  it('lists every second from the jump on in the table view, a dash where a horizon has no point', async () => {
    const { user } = renderLatency();
    const absorption = await findCard(ABSORPTION);
    await within(absorption).findByText(ABSORPTION_TEST);
    const table = await openTable(user, absorption);
    expect(tableHeaders(table)).toEqual(['After the jump', '15 min', '5 min']);
    expect(tableRows(table)).toEqual([
      ['0 s', '3%', '3%'],
      ['1 s', '5%', '—'],
      ['2 s', '13%', '15%'],
      ['3 s', '34%', '37%'],
      ['4 s', '60%', '64%'],
      ['6 s', '84%', '84%'],
      ['30 s', '93%', '96%'],
    ]);
  });


  it('reads TRAIN without a 5 min half-life — 5 min windows had no market prices then', async () => {
    const { user } = renderLatency('train');
    const absorption = await findCard(ABSORPTION);
    expect(await within(absorption).findByText('After a ≥ 10 pp fair-value jump the 15 min market prices in 10% within 2 s, 42% within 4 s, 70% within 6 s; half the jump within ~4.4 s.')).toBeInTheDocument();
    expect(within(absorption).getByText('Share of a fair-value jump priced in · TRAIN · 95% CI')).toBeInTheDocument();
    expect(tableRows(await openTable(user, absorption))).toEqual([
      ['2 s', '10%', '—'], ['3 s', '22%', '—'], ['4 s', '42%', '—'], ['5 s', '62%', '—'], ['6 s', '70%', '—'],
    ]);
  });


  it('leaves the half-life out when the 15 min curve never reaches half', async () => {
    answerTable('crypto_updown', 'q2_event_response', (rows) => rows.map((row) => (row.horizon === '15m' ? { ...row, absorbed: Math.min(row.absorbed, 0.45) } : row)));
    renderLatency();
    expect(await screen.findByText('After a ≥ 10 pp fair-value jump the 15 min market prices in 13% within 2 s, 45% within 4 s, 45% within 6 s.')).toBeInTheDocument();
  });


  it('writes a dash for a second the 15 min curve has no point at', async () => {
    answerTable('crypto_updown', 'q2_event_response', (rows) => rows.filter((row) => !(row.horizon === '15m' && row.lag_s === 6)));
    renderLatency();
    expect(await screen.findByText(/^After a ≥ 10 pp fair-value jump the 15 min market prices in 13% within 2 s, 60% within 4 s, — within 6 s; /)).toBeInTheDocument();
  });


  it('reads only the 5 min curve as no takeaway at all — it leads with 15 min', async () => {
    answerTable('crypto_updown', 'q2_event_response', (rows) => rows.filter((row) => row.horizon === '5m'));
    const { user } = renderLatency();
    const absorption = await findCard(ABSORPTION);
    await within(absorption).findByRole('button', { name: 'Table' });
    expect(within(absorption).queryByText(/^After a ≥ 10 pp/)).toBeNull();
    expect(tableRows(await openTable(user, absorption))[0]).toEqual(['0 s', '—', '3%']);
  });
});







// -----------------------------------------------------------
// The stale-fills card
// -----------------------------------------------------------
//
// The return per $ of the takers who hit the stale side, by
// how long after the jump they traded.
// -----------------------------------------------------------

describe('LatencySection — who collects the stale quotes', () => {

  beforeEach(() => quietCharts());


  it('reads the fastest takers\' return against the 11–20 s bucket', async () => {
    renderLatency();
    const stale = await findCard(STALE);
    expect(await within(stale).findByText(STALE_TEST)).toBeInTheDocument();
    expect(within(stale).getByText('Takers\' return per $1 by delay after the jump · TEST · before fees')).toBeInTheDocument();
    expect(within(stale).getByText('Return per $1 of taker cost, valued when the market resolves; 95% CI. After 10 s the edge all but disappears.')).toBeInTheDocument();
  });


  it('lists the delay buckets in order with each horizon\'s return, its CI and the 15 min turnover', async () => {
    const { user } = renderLatency();
    const stale = await findCard(STALE);
    await within(stale).findByText(STALE_TEST);
    const table = await openTable(user, stale);
    expect(tableHeaders(table)).toEqual(['Delay', '15 min', 'Volume', '5 min']);
    expect(tableRows(table)).toEqual([
      ['1–2 s', '+21% [+18%, +23%]', '$2.8M', '+22% [+21%, +23%]'],
      ['3–4 s', '+13% [+11%, +15%]', '$7.6M', '—'],
      ['11–20 s', '+1% [0%, +3%]', '$20.9M', '0% [0%, +1%]'],
    ]);
  });


  it('reads TRAIN\'s fastest bucket alone when it has no slow one', async () => {
    renderLatency('train');
    const stale = await findCard(STALE);
    expect(await within(stale).findByText('Takers who hit a stale quote within 1–2 s earned +24.1% per $1 (15 min).')).toBeInTheDocument();
    expect(within(stale).getByText('Takers\' return per $1 by delay after the jump · TRAIN · before fees')).toBeInTheDocument();
  });


  it('reads no takeaway without a 15 min fastest bucket', async () => {
    answerTable('crypto_updown', 'q2_stale_fills', (rows) => rows.filter((row) => row.horizon === '5m'));
    const { user } = renderLatency();
    const stale = await findCard(STALE);
    await within(stale).findByRole('button', { name: 'Table' });
    expect(within(stale).queryByText(/^Takers who hit a stale quote within 1–2 s/)).toBeNull();
    expect(tableRows(await openTable(user, stale))).toEqual([
      ['1–2 s', '—', '—', '+22% [+21%, +23%]'],
      ['11–20 s', '—', '—', '0% [0%, +1%]'],
    ]);
  });
});







// -----------------------------------------------------------
// Empty, loading and failed
// -----------------------------------------------------------
//
// Each card follows its own table.
// -----------------------------------------------------------

describe('LatencySection — empty, loading and failed', () => {

  beforeEach(() => quietCharts());


  it('says "No data" in both cards when the tables hold nothing for the period', async () => {
    answerTable('crypto_updown', 'q2_event_response', () => []);
    answerTable('crypto_updown', 'q2_stale_fills', () => []);
    renderLatency();
    const absorption = await findCard(ABSORPTION);
    expect(await within(absorption).findByText('No data')).toBeInTheDocument();
    expect(within(card(STALE)).getByText('No data')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Table' })).toBeNull();
  });


  it('holds a spinner in the card whose table is on its way', async () => {
    given.hang('get', '/edges/crypto_updown/results/q2_stale_fills');
    renderLatency();
    await screen.findByText(ABSORPTION_TEST);
    expect(within(card(STALE)).getByRole('progressbar')).toBeInTheDocument();
    expect(within(card(ABSORPTION)).queryByRole('progressbar')).toBeNull();
  });


  it('shows a failed read in its own card', async () => {
    given.error('get', '/edges/crypto_updown/results/q2_event_response', 'internal server error', 500);
    renderLatency();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(ABSORPTION)).getByRole('alert')).toBeInTheDocument();
    expect(await within(card(STALE)).findByText(STALE_TEST)).toBeInTheDocument();
  });
});
