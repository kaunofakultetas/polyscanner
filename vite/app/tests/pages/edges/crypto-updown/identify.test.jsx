// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: IdentifySection, how chain-only
//  markets are identified (study updown_identify)
//
//  The methods section against the backend double: the
//  census of market creators per creation slot — how the
//  April registry went stale (its takeaway dates the first
//  slot with unknown creators and what the registry still
//  recognises) — with every slot in its table view; the
//  methods table — when each method answers for the 5 / 15
//  min and 4 h horizons (before the window or after its
//  start, in s / min / h / d) and how exactly (the series,
//  the exact window), the strongest co-movement point only —
//  under the pooled registry accuracy and the creation lead;
//  the methods study's own report, folded; the empty,
//  loading and failed states; and the backend contracts of
//  its four tables. A census row without its slot column
//  (every row of the null, swapped, huge and hostile
//  variants) is left out of the timeline, the page standing.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES, studyDoc } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import IdentifySection from '@/systemPages/AdminPages/Edges/CryptoUpDown/IdentifySection/IdentifySection';


// The cards' titles and the methods table's caption
const CENSUS = 'The creator accounts rotate';
const METHODS = 'Methods: when and how exactly';
const METHODS_TABLE = 'Identification methods';
const REPORT = 'Methods report';

// The census takeaway and the pooled sentence of the fixtures
const CENSUS_TAKEAWAY = 'On 2026-05-04 all markets were created by 21 accounts of the April registry; new accounts appeared from 2026-08-06, and the registry now recognizes 0 of the 24 markets in the latest creation slot — a learning job relabels the new accounts.';
const POOLED = 'The creator account gives the asset and horizon in 100.00% of cases (37,288 of 37,288); the exact window in 99.81% [99.76%, 99.85%], and for unflagged markets 100.00%.';
const LEAD = ' A market is created ~23.9 h before its window starts, so the answer is known in advance and without any Binance data.';







// -----------------------------------------------------------
// renderIdentify
// -----------------------------------------------------------
//
// The section with the methods study's document, as the
// page mounts it once that study is published.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderIdentify(doc = studyDoc('updown_identify')) {
  return renderPage(<IdentifySection doc={doc} />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// methodsPanel
// -----------------------------------------------------------
//
// The methods panel's text once its pooled sentence or its
// table is in.
//
// Used by:
//   - the methods tests (below)
// -----------------------------------------------------------

async function methodsPanel() {
  await screen.findByRole('table', { name: METHODS_TABLE });
  return card(METHODS);
}







// -----------------------------------------------------------
// The census of creators
// -----------------------------------------------------------
//
// Markets per creation slot and how many of them the April
// registry still recognises.
// -----------------------------------------------------------

describe('IdentifySection — the census of creators', () => {

  beforeEach(() => quietCharts());


  it('dates when new accounts appeared and what the April registry still recognises', async () => {
    renderIdentify();
    const census = await findCard(CENSUS);
    expect(await within(census).findByText(CENSUS_TAKEAWAY)).toBeInTheDocument();
    expect(within(census).getByText('Markets per creation slot (00:00 and 12:00 UTC) and how many of them the April registry recognizes')).toBeInTheDocument();
    expect(within(census).getByText('The April registry — 21 accounts (7 assets × 3 horizons), learned from the catalog; since August new generations and an 8th asset, ZEC, have appeared.')).toBeInTheDocument();
  });


  it('names the two series in the legend', async () => {
    renderIdentify();
    const census = await findCard(CENSUS);
    await within(census).findByText(CENSUS_TAKEAWAY);
    expect(within(census).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Markets in the creation slot', 'Recognized by the April registry']);
  });


  it('lists every creation slot with its markets, accounts and recognised markets', async () => {
    const { user } = renderIdentify();
    const census = await findCard(CENSUS);
    await within(census).findByText(CENSUS_TAKEAWAY);
    const table = await openTable(user, census);
    expect(tableHeaders(table)).toEqual(['Creation slot (UTC)', 'Markets', 'Accounts', 'Recognized by the registry']);
    expect(tableRows(table)).toEqual([
      ['2026-05-04 00:00', '21', '21', '21'],
      ['2026-05-04 12:00', '21', '21', '21'],
      ['2026-08-06 12:00', '31', '27', '21'],
      ['2026-08-14 00:00', '105', '56', '21'],
      ['2026-09-27 12:00', '24', '24', '0'],
    ]);
  });


  it('sorts the slots whatever order the table sends them in', async () => {
    answerTable('updown_identify', 'census_daily', (rows) => [...rows].reverse());
    const { user } = renderIdentify();
    const census = await findCard(CENSUS);
    expect(await within(census).findByText(CENSUS_TAKEAWAY)).toBeInTheDocument();
    expect(tableRows(await openTable(user, census)).map(([slot]) => slot)).toEqual(['2026-05-04 00:00', '2026-05-04 12:00', '2026-08-06 12:00', '2026-08-14 00:00', '2026-09-27 12:00']);
  });


  it('says the registry still recognises every market while no slot has an unknown creator', async () => {
    answerTable('updown_identify', 'census_daily', (rows) => rows.slice(0, 2));
    renderIdentify();
    expect(await screen.findByText('On 2026-05-04 all markets were created by 21 accounts of the April registry; the registry still recognizes every market.')).toBeInTheDocument();
  });


  it('says "No data" for an empty census', async () => {
    answerTable('updown_identify', 'census_daily', () => []);
    renderIdentify();
    const census = await findCard(CENSUS);
    expect(await within(census).findByText('No data')).toBeInTheDocument();
    expect(within(census).queryByText(/accounts of the April registry/)).toBeNull();
  });
});







// -----------------------------------------------------------
// The methods
// -----------------------------------------------------------
//
// When each method answers and how exactly, under the
// pooled registry accuracy and the creation lead.
// -----------------------------------------------------------

describe('IdentifySection — the methods: when and how exactly', () => {

  beforeEach(() => quietCharts());


  it('quotes the registry\'s pooled accuracy and the creation lead above the table', async () => {
    renderIdentify();
    const panel = await methodsPanel();
    expect(await within(panel).findByText(/^The creator account gives the asset and horizon/)).toHaveTextContent(`${POOLED}${LEAD}`);
    expect(within(panel).getByText('When the answer is known after the market is created, and how accurate it is (TEST, out of sample)')).toBeInTheDocument();
  });


  it('lists each method with when it answers and how exactly, per chain-only horizon', async () => {
    renderIdentify();
    const table = await screen.findByRole('table', { name: METHODS_TABLE });
    expect(tableHeaders(table)).toEqual(['Method', '5 min', '15 min', '4 h']);
    expect(tableRows(table)).toEqual([
      ['Creator account (registry)', '23.9 h before the windowseries 100.0% · window 99.77%', '23.9 h before the windowseries 100.0% · window 99.92%', '23.9 h before the windowseries 100.0% · window 100.00%'],
      ['Slot elimination', '—', '23.9 h before the windowseries 100.0%', '—'],
      ['Outcome match (new account)', '—', '+5.0 h from the window startseries 100.0%', '+4.0 d from the window startseries 100.0%'],
      ['Price correlation with Binance', '—', '+15 min from the window startseries 73.0%', '—'],
    ]);
  });


  it('explains under the table why the asset is never guessed from prices', async () => {
    renderIdentify();
    const panel = await methodsPanel();
    expect(within(panel).getByText('Price correlation — the best of 90 variants tried on TRAIN, at the end of the window; it is too weak, so a market\'s asset is never guessed from prices.')).toBeInTheDocument();
  });


  it('writes seconds under 2 minutes and a dash for a method without a time', async () => {
    answerTable('updown_identify', 'time_to_identify', (rows) => [
      ...rows.filter((row) => row.method !== 'comovement'),
      { method: 'comovement', horizon: '5m', seconds_from_start_median: 60.0, accuracy_series: 0.4093, accuracy_exact: null, note: 'one market, TRAIN-chosen statistic', seconds_from_start_p90: null },
      { method: 'slot_elimination', horizon: '4h', seconds_from_start_median: null, accuracy_series: 1.0, accuracy_exact: null, note: '', seconds_from_start_p90: null },
    ]);
    renderIdentify();
    const table = await screen.findByRole('table', { name: METHODS_TABLE });
    const rows = tableRows(table);
    expect(rows[1]).toEqual(['Slot elimination', '—', '23.9 h before the windowseries 100.0%', '—series 100.0%']);
    expect(rows[3]).toEqual(['Price correlation with Binance', '+60 s from the window startseries 40.9%', '—', '—']);
  });


  it('leaves out a method with no row for any horizon, and one it does not know', async () => {
    answerTable('updown_identify', 'time_to_identify', (rows) => [...rows.filter((row) => row.method === 'registry'), { ...rows[0], method: 'oracle' }]);
    renderIdentify();
    const table = await screen.findByRole('table', { name: METHODS_TABLE });
    expect(tableRows(table).map(([method]) => method)).toEqual(['Creator account (registry)']);
  });


  it('drops the pooled sentence without a pooled registry row, and the lead without TEST lead rows', async () => {
    answerTable('updown_identify', 'creation_lead', (rows) => rows.filter((row) => row.period !== 'test'));
    const { unmount } = renderIdentify();
    const panel = await methodsPanel();
    expect(await within(panel).findByText(/^The creator account gives the asset and horizon/)).toHaveTextContent(new RegExp(`^${POOLED.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`));
    unmount();
    answerTable('updown_identify', 'identify_registry', (rows) => rows.filter((row) => row.horizon !== 'all'));
    renderIdentify();
    const again = await methodsPanel();
    expect(within(again).queryByText(/^The creator account gives/)).toBeNull();
  });


  it('shows one spinner while the registry or the timing table loads', async () => {
    given.hang('get', '/edges/updown_identify/results/time_to_identify');
    renderIdentify();
    const panel = await findCard(METHODS);
    expect(await within(panel).findByRole('progressbar')).toBeInTheDocument();
    expect(within(panel).queryByRole('table')).toBeNull();
  });


  it('shows a failed registry read in the panel, with a retry that asks for both tables again', async () => {
    given.error('get', '/edges/updown_identify/results/identify_registry', 'internal server error', 500);
    const timing = given.capture('get', '/edges/updown_identify/results/time_to_identify', RESULT_TABLES['updown_identify/time_to_identify']);
    const { user } = renderIdentify();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    const panel = card(METHODS);
    given.json('get', '/edges/updown_identify/results/identify_registry', RESULT_TABLES['updown_identify/identify_registry']);
    await user.click(within(panel).getByRole('button', { name: 'Try again' }));
    expect(await within(panel).findByText(/^The creator account gives/)).toBeInTheDocument();
    expect(timing).toHaveLength(2);
  });
});







// -----------------------------------------------------------
// The methods study's report
// -----------------------------------------------------------
//
// The study's own words under the section, folded.
// -----------------------------------------------------------

describe('IdentifySection — the methods report', () => {

  beforeEach(() => quietCharts());


  it('closes the section with the methods study\'s report under its own anchor, summary folded', async () => {
    const { user } = renderIdentify();
    const report = await findCard(REPORT);
    expect(report.closest('#methods-report')).not.toBeNull();
    expect(within(report).getByText('updown_identify — asset and window of chain-only crypto "Up or Down" markets · published 2026-10-24 15:00')).toBeInTheDocument();
    const summary = within(report).getByRole('button', { name: /^Summary/ });
    expect(summary).toHaveAttribute('aria-expanded', 'false');
    await user.click(summary);
    expect(within(report).getByText('no automated strategy survived costs out of sample.', { exact: false })).toBeInTheDocument();
  });


  it('draws no report without the study document', async () => {
    renderIdentify(null);
    await findCard(CENSUS);
    expect(screen.queryByRole('heading', { level: 2, name: REPORT })).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contracts
// -----------------------------------------------------------
//
// The census fails into its card, the registry and the
// timing into the methods panel; the creation lead only
// adds a clause, so its failure just leaves it out.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/updown_identify/results/census_daily',
  fixture: RESULT_TABLES['updown_identify/census_daily'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderIdentify(); },
  chrome: () => card(CENSUS),
  loaded: async () => { expect(await screen.findByText(CENSUS_TAKEAWAY)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(CENSUS)).getByRole('progressbar'),
});


for (const name of ['identify_registry', 'time_to_identify']) {
  describeEndpointContract({
    path: `/edges/updown_identify/results/${name}`,
    fixture: RESULT_TABLES[`updown_identify/${name}`],
    route: '/edges/crypto-updown',
    render: () => { quietCharts(); renderIdentify(); },
    chrome: () => card(METHODS),
    loaded: async () => { expect(await screen.findByText(/^The creator account gives/)).toHaveTextContent(`${POOLED}${LEAD}`); },
    failed: expectQueryError,
    loading: () => within(card(METHODS)).getByRole('progressbar'),
  });
}


describeEndpointContract({
  path: '/edges/updown_identify/results/creation_lead',
  fixture: RESULT_TABLES['updown_identify/creation_lead'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderIdentify(); },
  chrome: () => card(METHODS),
  loaded: async () => { expect(await screen.findByText(/A market is created ~23\.9 h before/)).toHaveTextContent(`${POOLED}${LEAD}`); },
  failed: async () => { expect(await screen.findByText(/^The creator account gives/)).toHaveTextContent(new RegExp(`${POOLED.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`)); },
  loading: () => !screen.queryByText(/A market is created/),
});
