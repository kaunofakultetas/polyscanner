// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: EfficiencyMonitor, the daily
//  efficiency monitor (GET /updown/efficiency)
//
//  The "Monitoring" section of the crypto up/down page against
//  the backend double: its own filter row (asset, horizon,
//  period — the request it sends, the scope it names), the
//  latest day's four tiles, the three charts' takeaways and
//  notes (how much of a fair-value jump the price absorbed in
//  2 / 4 / 30 s against the study's TEST values, what the
//  stale-quote pick-offs cost and earned over the period, the
//  taker flow executed better than the fair value) and every
//  value of their table views, newest day first; how a day of
//  several assets or horizons is pooled (counts and dollars
//  summed, absorption by events, the pick-off return by its
//  cost, the mispriced shares by taker cost — the tiles and
//  notes say so) and what an empty measure does; the panel
//  with every row as published and when it was computed;
//  the loading, empty (before the first nightly run, or for
//  a filter without days) and failed states; and the backend
//  contract of GET /updown/efficiency.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { card, findCard, openTable, optionsOf, pick, quietCharts, select, tableHeaders, tableRows, tile } from '../../../support/f/edges';
import * as f from '../../../support/backend/fixtures';
import EfficiencyMonitor from '@/systemPages/AdminPages/Edges/CryptoUpDown/EfficiencyMonitor/EfficiencyMonitor';


// The cards' titles
const ABSORBED = 'How much of a Binance jump the market absorbs';
const PICKOFFS = 'Stale-quote pick-offs';
const MISPRICED = 'Trades better than fair value';
const ALL_ROWS = 'All rows';

// The latest day's absorption takeaway — the sign the data
// has landed
const LATEST = '2026-10-25: 61% of the Binance jump absorbed within 2 s, 73% within 4 s, 94% within 30 s (study TEST: 15%, 62%, 95%).';







// -----------------------------------------------------------
// renderMonitor
// -----------------------------------------------------------
//
// The monitor on the crypto up/down page's route, as the page
// mounts it under its "Monitoring" heading.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderMonitor() {
  return renderPage(<EfficiencyMonitor />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// efficiencyRow
// -----------------------------------------------------------
//
// One published monitor row: the fixtures' newest BTC
// five-minute day with the changes a test makes.
//
// Used by:
//   - the pooling and empty-measure tests (below)
// -----------------------------------------------------------

function efficiencyRow(changes) {
  return { ...f.updownEfficiency().rows[1], ...changes };
}







// -----------------------------------------------------------
// The filter row
// -----------------------------------------------------------
//
// The asset, the horizon and the period the monitor asks
// for, and the scope sentence beside them.
// -----------------------------------------------------------

describe('EfficiencyMonitor — the filter row', () => {

  beforeEach(() => quietCharts());


  it('asks for the last 30 days of every asset and horizon first', async () => {
    const calls = given.capture('get', '/updown/efficiency', f.updownEfficiency());
    renderMonitor();
    await screen.findByText(LATEST);
    expect(calls).toHaveLength(1);
    expect(calls[0].query).toEqual({ days: '30' });
    expect(select('Period')).toHaveTextContent('30 d');
    expect(screen.getByText('Resolved windows by UTC day · all assets · all horizons')).toBeInTheDocument();
  });


  it('offers the covered assets, the chain-only horizons and four periods back', async () => {
    const { user } = renderMonitor();
    await screen.findByText(LATEST);
    expect(await optionsOf(user, 'Asset')).toEqual(['All', 'BTC', 'ETH', 'SOL', 'XRP', 'DOGE', 'BNB', 'ZEC', 'HYPE']);
    expect(await optionsOf(user, 'Horizon')).toEqual(['All', '5 min', '15 min', '4 h']);
    expect(await optionsOf(user, 'Period')).toEqual(['7 d', '30 d', '90 d', '180 d']);
  });


  it('sends the asset, horizon and period chosen, and names the scope it shows', async () => {
    const calls = given.capture('get', '/updown/efficiency', f.updownEfficiency());
    const { user } = renderMonitor();
    await screen.findByText(LATEST);
    await pick(user, 'Asset', 'BTC');
    await waitFor(() => expect(calls.at(-1).query).toEqual({ asset: 'btc', days: '30' }));
    await pick(user, 'Horizon', '15 min');
    await waitFor(() => expect(calls.at(-1).query).toEqual({ asset: 'btc', horizon: '15m', days: '30' }));
    await pick(user, 'Period', '180 d');
    await waitFor(() => expect(calls.at(-1).query).toEqual({ asset: 'btc', horizon: '15m', days: '180' }));
    expect(await screen.findByText('Resolved windows by UTC day · BTC · 15 min')).toBeInTheDocument();
  });


  it('drops the old rows for the spinner while a new filter\'s rows load', async () => {
    const { user } = renderMonitor();
    await screen.findByText(LATEST);
    given.hang('get', '/updown/efficiency');
    await pick(user, 'Period', '7 d');
    expect(await screen.findByText('Loading the monitor…')).toBeInTheDocument();
    expect(screen.queryByText(LATEST)).toBeNull();
    expect(select('Period')).toHaveTextContent('7 d');
  });
});







// -----------------------------------------------------------
// The latest day's tiles
// -----------------------------------------------------------
//
// Events, absorption after 4 s, the pick-off return and the
// mispriced share of the newest day in view.
// -----------------------------------------------------------

describe('EfficiencyMonitor — the latest day\'s tiles', () => {

  beforeEach(() => quietCharts());


  it('reads the newest day — the rows arrive in any order — with its events and resolved windows', async () => {
    renderMonitor();
    await screen.findByText(LATEST);
    expect(tile('Events')).toHaveTextContent(/^Events1,7202026-10-25 · fair-value jumps with a fresh price · 288 resolved windows$/);
  });


  it('shows the share absorbed in 4 s against the study\'s 62 %', async () => {
    renderMonitor();
    await screen.findByText(LATEST);
    expect(tile('Absorbed within 4 s')).toHaveTextContent(/^Absorbed within 4 s73%Share of the Binance jump · study TEST 62%$/);
  });


  it('shows the pick-off return per $ signed, with what was picked off', async () => {
    renderMonitor();
    await screen.findByText(LATEST);
    expect(tile('Pick-off return')).toHaveTextContent(/^Pick-off return\+7\.1%Per \$1 to resolution · picked off \$58\.2K$/);
  });


  it('shows the taker flow executed 0.05 better than the fair value, and 0.20 better beside it', async () => {
    renderMonitor();
    await screen.findByText(LATEST);
    expect(tile('Better than fair value')).toHaveTextContent(/^Better than fair value3\.1%Taker volume ≥ 0\.05 better · TEST 13–14% · ≥ 0\.20: 0\.4%$/);
  });
});







// -----------------------------------------------------------
// The charts
// -----------------------------------------------------------
//
// Each card's takeaway and note, and its table view — the
// accessible twin of the chart — newest day first.
// -----------------------------------------------------------

describe('EfficiencyMonitor — the absorption, pick-off and mispriced-flow charts', () => {

  beforeEach(() => quietCharts());


  it('reads the latest day\'s absorption against the study and explains what an event is', async () => {
    renderMonitor();
    const absorbed = await findCard(ABSORBED);
    expect(within(absorbed).getByText(LATEST)).toBeInTheDocument();
    expect(within(absorbed).getByText('Share of a fair-value jump absorbed after 2 / 4 / 6 / 30 s, by day · all assets · all horizons')).toBeInTheDocument();
    expect(within(absorbed).getByText('An event is a fair-value jump of ≥ 0.10 within 3 s while the market price is at most 10 s old. Study TEST: 2 s — 15%, 4 s — 62%, 6 s — 84%, 30 s — 95%.')).toBeInTheDocument();
  });


  it('lists every day\'s absorption after 2, 4, 6 and 30 s in its table view, newest first', async () => {
    const { user } = renderMonitor();
    const table = await openTable(user, await findCard(ABSORBED));
    expect(tableHeaders(table)).toEqual(['Day', 'Events', '2 s', '4 s', '6 s', '30 s']);
    expect(tableRows(table)).toEqual([
      ['2026-10-25', '1,720', '61%', '73%', '79%', '94%'],
      ['2026-10-24', '1,720', '58%', '70%', '76%', '94%'],
    ]);
  });


  it('totals the period\'s pick-offs and their return per $', async () => {
    renderMonitor();
    const pickoffs = await findCard(PICKOFFS);
    expect(within(pickoffs).getByText('Over 2 d, takers bought $116.4K in the direction of the jump within 1–10 s; their return to resolution: +7.1% per $1.')).toBeInTheDocument();
    expect(within(pickoffs).getByText('Picked off — the taker cost paid in the direction of the jump; return — its realized PnL at resolution divided by that cost.')).toBeInTheDocument();
  });


  it('lists every day\'s pick-offs, their return and all taker flow in its table view', async () => {
    const { user } = renderMonitor();
    const table = await openTable(user, await findCard(PICKOFFS));
    expect(tableHeaders(table)).toEqual(['Day', 'Picked off', 'Return per $1', 'All taker volume']);
    expect(tableRows(table)).toEqual([
      ['2026-10-25', '$58.2K', '+7.1%', '$2.2M'],
      ['2026-10-24', '$58.2K', '+7.1%', '$2.2M'],
    ]);
  });


  it('reads the latest day\'s mispriced flow against the study\'s TEST range', async () => {
    renderMonitor();
    const mispriced = await findCard(MISPRICED);
    expect(within(mispriced).getByText('2026-10-25: 3.1% of taker volume filled ≥ 0.05 better than the fair value (TEST 13–14%), ≥ 0.20 better — 0.4% (TEST 0.7–1.7%).')).toBeInTheDocument();
    expect(within(mispriced).getByText('Study TEST: ≥ 0.05 — 13–14%, ≥ 0.20 — 0.7–1.7% of taker volume. Pooled days are weighted by taker volume.')).toBeInTheDocument();
  });


  it('lists every day\'s taker flow and both mispriced shares in its table view', async () => {
    const { user } = renderMonitor();
    const table = await openTable(user, await findCard(MISPRICED));
    expect(tableHeaders(table)).toEqual(['Day', 'Taker volume', '≥ 0.05', '≥ 0.20']);
    expect(tableRows(table)).toEqual([
      ['2026-10-25', '$2.2M', '3.1%', '0.4%'],
      ['2026-10-24', '$2.2M', '3.1%', '0.4%'],
    ]);
  });


  it('switches a card back from its table to the chart', async () => {
    const { user } = renderMonitor();
    const absorbed = await findCard(ABSORBED);
    await openTable(user, absorbed);
    await user.click(within(absorbed).getByRole('button', { name: 'Chart' }));
    expect(within(absorbed).queryByRole('table')).toBeNull();
  });


  it('says the pick-off chart has no data when no day carries a pick-off return', async () => {
    given.json('get', '/updown/efficiency', { days: 30, rows: [efficiencyRow({ pickoff_usd: 0, pickoff_pnl_per_usd: null })] });
    renderMonitor();
    const pickoffs = await findCard(PICKOFFS);
    expect(within(pickoffs).getByText('No data')).toBeInTheDocument();
    expect(within(pickoffs).queryByRole('button', { name: 'Table' })).toBeNull();
    expect(within(pickoffs).getByText('Over 1 d, takers bought $0.00 in the direction of the jump within 1–10 s; their return to resolution: — per $1.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Pooling
// -----------------------------------------------------------
//
// With several assets or horizons in view, a day is one
// pooled row: each measure weighted by what it is a share
// of, and the page says so.
// -----------------------------------------------------------

describe('EfficiencyMonitor — a day pooled over assets and horizons', () => {

  beforeEach(() => quietCharts());

  // One day of BTC and ETH five-minute windows
  const pooledDay = () => ({
    days: 30,
    rows: [
      efficiencyRow({ windows: 288, events: 1000, absorbed_2: 0.2, absorbed_4: 0.7, absorbed_6: 0.8, absorbed_30: 0.9, pickoff_usd: 50000, pickoff_pnl_per_usd: 0.1, taker_usd: 2000000, mispriced_share_05: 0.03, mispriced_share_20: 0.002 }),
      efficiencyRow({ asset: 'ETH', windows: 288, events: 3000, absorbed_2: 0.1, absorbed_4: 0.5, absorbed_6: 0.6, absorbed_30: 0.9, pickoff_usd: 150000, pickoff_pnl_per_usd: 0.02, taker_usd: 6000000, mispriced_share_05: 0.05, mispriced_share_20: 0.006 }),
    ],
  });


  it('sums the counts and weights absorption by events — the tile says so', async () => {
    given.json('get', '/updown/efficiency', pooledDay());
    renderMonitor();
    await screen.findByText(/^2026-10-25: 13% of the Binance jump absorbed within 2 s/);
    expect(tile('Events')).toHaveTextContent(/^Events4,0002026-10-25 · .* · 576 resolved windows$/);
    expect(tile('Absorbed within 4 s')).toHaveTextContent(/^Absorbed within 4 s55%Share of the Binance jump · study TEST 62% · event-weighted$/);
  });


  it('weights the pick-off return by the pick-offs and the mispriced shares by taker flow', async () => {
    given.json('get', '/updown/efficiency', pooledDay());
    renderMonitor();
    await screen.findByText(/^2026-10-25: 13% of the Binance jump absorbed within 2 s/);
    expect(tile('Pick-off return')).toHaveTextContent(/^Pick-off return\+4\.0%Per \$1 to resolution · picked off \$200K$/);
    expect(tile('Better than fair value')).toHaveTextContent(/^Better than fair value4\.5%Taker volume ≥ 0\.05 better · TEST 13–14% · ≥ 0\.20: 0\.5%$/);
  });


  it('adds the pooling sentence to the absorption note and keeps one table row per day', async () => {
    given.json('get', '/updown/efficiency', pooledDay());
    const { user } = renderMonitor();
    const absorbed = await findCard(ABSORBED);
    expect(within(absorbed).getByText(/Days of several assets or horizons are pooled as an event-weighted mean\.$/)).toBeInTheDocument();
    expect(tableRows(await openTable(user, absorbed))).toEqual([['2026-10-25', '4,000', '13%', '55%', '65%', '90%']]);
  });


  it('lists both published rows, asset and horizon by name, in the all-rows panel', async () => {
    given.json('get', '/updown/efficiency', pooledDay());
    renderMonitor();
    const rows = tableRows(within(await findCard(ALL_ROWS)).getByRole('table', { name: 'Daily efficiency monitor rows' }));
    expect(rows.map((row) => row.slice(0, 5))).toEqual([['2026-10-25', 'BTC', '5 min', '288', '1,000'], ['2026-10-25', 'ETH', '5 min', '288', '3,000']]);
  });


  it('leaves a measure out of a day\'s mean when a row has no value or no weight for it', async () => {
    given.json('get', '/updown/efficiency', {
      days: 30,
      rows: [
        efficiencyRow({ events: 1000, absorbed_4: 0.7 }),
        efficiencyRow({ asset: 'ETH', events: 3000, absorbed_4: null }),
        efficiencyRow({ asset: 'SOL', events: 0, absorbed_4: 0.1 }),
      ],
    });
    renderMonitor();
    await findCard(ABSORBED);
    expect(tile('Absorbed within 4 s')).toHaveTextContent(/^Absorbed within 4 s70%/);
    expect(tile('Events')).toHaveTextContent(/^Events4,000/);
  });
});







// -----------------------------------------------------------
// Every row as published
// -----------------------------------------------------------
//
// The panel under the charts: one line per day × asset ×
// horizon, as the nightly job wrote it.
// -----------------------------------------------------------

describe('EfficiencyMonitor — every row as published', () => {

  beforeEach(() => quietCharts());


  it('lists each row with every measure, in the order the API sent them', async () => {
    renderMonitor();
    const panel = await findCard(ALL_ROWS);
    const table = within(panel).getByRole('table', { name: 'Daily efficiency monitor rows' });
    expect(tableHeaders(table)).toEqual([
      'Day', 'Asset', 'Horizon', 'Windows', 'Events', 'Absorbed 2 s', 'Absorbed 4 s', 'Absorbed 6 s', 'Absorbed 30 s',
      'Picked off', 'Return per $1', 'Taker volume', '≥ 0.05', '≥ 0.20',
    ]);
    expect(tableRows(table)).toEqual([
      ['2026-10-24', 'BTC', '5 min', '288', '1,720', '58%', '70%', '76%', '94%', '$58.2K', '+7.1%', '$2.2M', '3.1%', '0.4%'],
      ['2026-10-25', 'BTC', '5 min', '288', '1,720', '61%', '73%', '79%', '94%', '$58.2K', '+7.1%', '$2.2M', '3.1%', '0.4%'],
    ]);
    expect(within(panel).getByText('Day × asset × horizon, as published')).toBeInTheDocument();
  });


  it('says when the rows were computed, in local time, and that they are no trading signal', async () => {
    renderMonitor();
    const panel = await findCard(ALL_ROWS);
    expect(within(panel).getByText('Computed 2026-10-26 08:00 · a research monitor, not a trading signal.')).toBeInTheDocument();
  });


  it('prints an asset the API sends in lower case as its ticker', async () => {
    given.json('get', '/updown/efficiency', { days: 30, rows: [efficiencyRow({ asset: 'hype', horizon: '4h' })] });
    renderMonitor();
    const table = within(await findCard(ALL_ROWS)).getByRole('table');
    expect(tableRows(table)[0].slice(0, 3)).toEqual(['2026-10-25', 'HYPE', '4 h']);
  });
});







// -----------------------------------------------------------
// Loading, empty and failed
// -----------------------------------------------------------
//
// Before the first answer, before the first nightly run (or
// for a filter without days), and when the read fails.
// -----------------------------------------------------------

describe('EfficiencyMonitor — loading, empty and failed', () => {

  beforeEach(() => quietCharts());


  it('shows "Loading the monitor…" and nothing else while the rows are on their way', async () => {
    given.hang('get', '/updown/efficiency');
    renderMonitor();
    expect(await screen.findByText('Loading the monitor…')).toBeInTheDocument();
    expect(screen.queryByText('Events')).toBeNull();
    expect(select('Asset')).toBeInTheDocument();
  });


  it('says the monitor has no data before its first nightly run', async () => {
    given.json('get', '/updown/efficiency', { days: 30, rows: [] });
    renderMonitor();
    expect(await screen.findByText('No monitoring data yet')).toBeInTheDocument();
    expect(screen.getByText(/^The measures are computed every night \(05:40 local time\)/)).toHaveTextContent(
      /^The measures are computed every night \(05:40 local time\) for the days whose fills are fully loaded\. The first results appear after the first run\.$/,
    );
    expect(screen.queryByText(ABSORBED)).toBeNull();
  });


  it('adds that the filters may have no days yet when a filter is set', async () => {
    const { user } = renderMonitor();
    await screen.findByText(LATEST);
    given.json('get', '/updown/efficiency', { days: 30, rows: [] });
    await pick(user, 'Horizon', '4 h');
    expect(await screen.findByText(/after the first run — or there are no days for the chosen filters yet\.$/)).toBeInTheDocument();
  });


  it('shows the failure with the backend\'s sentence and recovers on "Try again"', async () => {
    given.error('get', '/updown/efficiency', 'days must be between 1 and 180');
    const { user } = renderMonitor();
    await expectQueryError({ summary: SAYS.badRequest, detail: 'days must be between 1 and 180' });
    given.json('get', '/updown/efficiency', f.updownEfficiency());
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText(LATEST)).toBeInTheDocument();
    expect(card(ABSORBED)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// Every response variant of GET /updown/efficiency: the
// filter row is the chrome that must stand, failures are
// the QueryError, loading the spinner.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/updown/efficiency',
  fixture: f.updownEfficiency(),
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderMonitor(); },
  chrome: () => select('Period'),
  loaded: async () => { expect(await screen.findByText(LATEST)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => screen.getByText('Loading the monitor…'),
});
