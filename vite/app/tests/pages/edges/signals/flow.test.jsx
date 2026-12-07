// -----------------------------------------------------------
//  [*] Tests — Signals: FlowSection, what each kind of flow
//  says
//
//  The section against the backend double: the one-feature
//  effects — how far 1 SD of each flow feature moves the
//  log-odds at the same price — for the page's family ×
//  period, in the features' reading order, the strongest one
//  by |z| and the informed-flow proxies that carry nothing;
//  the model-free view — realized − priced per price bin
//  split by the flow's side, for the card's own flow
//  selector — read at 85–95¢ where markets without the flow
//  carry the overpricing; every value in the table views;
//  the empty, loading and failed cards; and the backend
//  contracts of its two tables.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { answerTable, card, findCard, openTable, optionsOf, pick, quietCharts, select, tableHeaders, tableRows } from '../../../support/f/edges';
import FlowSection from '@/systemPages/AdminPages/Edges/Signals/FlowSection/FlowSection';


// The cards' titles
const EFFECTS = 'One feature at a time';
const BY_PRICE = 'Without a model: price and flow direction';

// The R TEST takeaways
const EFFECTS_TAKEAWAY = 'The strongest is the skilled 24 h imbalance: +0.068 log-odds per SD (z = 8.1); the whale (≥ $5k) 24 h flow and the new-wallet 24 h flow are not significant.';
const BY_PRICE_TAKEAWAY = 'When the price is 85–95¢ and this flow is absent, realized frequency − price = −13.9 pp, against −0.3 pp with net buying: the overpricing sits in the markets without flow — stale last trades.';







// -----------------------------------------------------------
// renderFlow
// -----------------------------------------------------------
//
// The section with the page's family and period, on the
// signals page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderFlow(fam = 'R', split = 'test') {
  return renderPage(<FlowSection filters={{ fam, split }} />, { route: '/edges/signals' });
}







// -----------------------------------------------------------
// The one-feature effects
// -----------------------------------------------------------
//
// Holding the recalibrated price fixed, how far 1 SD of a
// flow feature moves the log-odds of outcome 1.
// -----------------------------------------------------------

describe('FlowSection — one feature at a time', () => {

  beforeEach(() => quietCharts());


  it('names the strongest feature by |z| and the proxies that carry nothing', async () => {
    renderFlow();
    const effects = await findCard(EFFECTS);
    expect(await within(effects).findByText(EFFECTS_TAKEAWAY)).toBeInTheDocument();
    expect(within(effects).getByText('Log-odds shift per 1 SD, at the same price · R — daily scans · TEST · 95% CI')).toBeInTheDocument();
    expect(within(effects).getByText(/^A positive β — more of this flow toward outcome 1 means outcome 1 happens more often than the price implies\./)).toBeInTheDocument();
  });


  it('lists the features in their reading order — skilled first — with β, its CI, z and how often it is non-zero', async () => {
    const { user } = renderFlow();
    const effects = await findCard(EFFECTS);
    await within(effects).findByText(EFFECTS_TAKEAWAY);
    const table = await openTable(user, effects);
    expect(tableHeaders(table)).toEqual(['Feature', 'β per SD', 'z', 'Non-zero']);
    expect(within(table).getByRole('columnheader', { name: 'Non-zero' })).toHaveAttribute('title', 'The share of rows where the feature is not zero');
    const rows = tableRows(table);
    expect(rows.map(([feature]) => feature)).toEqual(['Skilled 24 h imbalance', 'Skilled 24 h flow', 'Bottom 5% 24 h flow', 'Whale (≥ $5k) 24 h flow', 'New-wallet 24 h flow']);
    expect(rows[0]).toEqual(['Skilled 24 h imbalance', '0.068 [0.052, 0.085]', '8.1', '61%']);
    expect(rows[2]).toEqual(['Bottom 5% 24 h flow', '0.016 [0.007, 0.024]', '3.5', '56%']);
    expect(rows[3][1]).toBe('0.004 [−0.006, 0.014]');
    expect(rows[3].slice(2)).toEqual(['0.9', '2%']);
  });


  it('writes a negative β bound with the true minus, like the page\'s other signed figures', async () => {
    const { user } = renderFlow();
    const effects = await findCard(EFFECTS);
    await within(effects).findByText(EFFECTS_TAKEAWAY);
    expect(tableRows(await openTable(user, effects))[3][1]).toBe('0.004 [−0.006, 0.014]');
  });


  it('writes the strongest effect\'s sign with the true minus when it is negative', async () => {
    answerTable('signals', 'flow_effects', (rows) => rows.map((row) => (row.feature === 'imb_top_24h' && row.fam === 'R' && row.split === 'test' ? { ...row, beta: -0.0712, lo: -0.09, hi: -0.05, z: 9.4 } : row)));
    renderFlow();
    expect(await screen.findByText(/^The strongest is the skilled 24 h imbalance: −0\.071 log-odds per SD \(z = 9\.4\);/)).toBeInTheDocument();
  });


  it('reads the strongest feature alone when no proxy straddles 0', async () => {
    renderFlow('T');
    expect(await screen.findByText('The strongest is the skilled 24 h flow: +0.073 log-odds per SD (z = 6.5).')).toBeInTheDocument();
  });


  // The loader writes a fit that failed as an empty cell
  it('writes a dash for the strongest effect\'s β the table leaves empty — no sign, no made-up 0', async () => {
    answerTable('signals', 'flow_effects', (rows) => rows.map((row) => (row.feature === 'imb_top_24h' && row.fam === 'R' && row.split === 'test' ? { ...row, beta: null } : row)));
    renderFlow();
    expect(await screen.findByText(/^The strongest is the skilled 24 h imbalance: — log-odds per SD \(z = 8\.1\);/)).toBeInTheDocument();
  });


  it('follows the period', async () => {
    renderFlow('R', 'valid');
    expect(await screen.findByText('The strongest is the skilled 24 h imbalance: +0.051 log-odds per SD (z = 4.8).')).toBeInTheDocument();
    expect(screen.getByText('Log-odds shift per 1 SD, at the same price · R — daily scans · VALID · 95% CI')).toBeInTheDocument();
  });


  it('leaves out a feature the page does not know', async () => {
    answerTable('signals', 'flow_effects', (rows) => [...rows, { ...rows[0], feature: 'astro_24h', z: 99 }]);
    renderFlow();
    expect(await screen.findByText(EFFECTS_TAKEAWAY)).toBeInTheDocument();
  });


  it('says "No data" for a family × period without effects', async () => {
    renderFlow('U');
    const effects = await findCard(EFFECTS);
    expect(await within(effects).findByText('No data')).toBeInTheDocument();
    expect(within(effects).queryByText(/^The strongest/)).toBeNull();
  });
});







// -----------------------------------------------------------
// The model-free view
// -----------------------------------------------------------
//
// Realized − priced per price bin, split by the side of the
// chosen flow over the last 24 h.
// -----------------------------------------------------------

describe('FlowSection — the price and the flow\'s side, without a model', () => {

  beforeEach(() => quietCharts());


  it('reads the 85–95¢ bin: markets without the flow carry the overpricing', async () => {
    renderFlow();
    const byPrice = await findCard(BY_PRICE);
    expect(await within(byPrice).findByText(BY_PRICE_TAKEAWAY)).toBeInTheDocument();
    expect(within(byPrice).getByText('Realized frequency − price, pp, by price bin · Skilled 24 h flow · R — daily scans · TEST')).toBeInTheDocument();
    expect(within(byPrice).getByText('Negative — the outcome happens less often than the price implies (the price is too high). Bands — 95% CI.')).toBeInTheDocument();
  });


  it('names the three sides in the legend', async () => {
    renderFlow();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(BY_PRICE_TAKEAWAY);
    expect(within(byPrice).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Net buying', 'Net selling', 'No flow']);
  });


  it('lists every bin by price in cents with each side\'s gap and sample, dashes for a missing side', async () => {
    const { user } = renderFlow();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(BY_PRICE_TAKEAWAY);
    const table = await openTable(user, byPrice);
    expect(tableHeaders(table)).toEqual(['Price', 'Net buying', 'Net selling', 'No flow']);
    expect(tableRows(table)).toEqual([
      ['0–5¢', '—', '—', '+0.3 pp · n 330.9K'],
      ['35–65¢', '+0.3 pp · n 11K', '—', '−2.7 pp · n 115.4K'],
      ['85–95¢', '−0.3 pp · n 5.9K', '−9.1 pp · n 1.2K', '−13.9 pp · n 27K'],
    ]);
  });


  it('offers the six flows the table splits by, skilled 24 h flow first', async () => {
    const { user } = renderFlow();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(BY_PRICE_TAKEAWAY);
    expect(select('Flow', byPrice)).toHaveTextContent('Skilled 24 h flow');
    expect(await optionsOf(user, 'Flow', byPrice)).toEqual([
      'Skilled 24 h flow', 'Skilled 24 h taker flow', 'Bottom 5% 24 h flow', 'Whale (≥ $5k) 24 h flow', 'New-wallet 24 h flow', '24 h taker imbalance',
    ]);
  });


  it('switches to another flow and reads nothing without its 85–95¢ bin', async () => {
    const { user } = renderFlow();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(BY_PRICE_TAKEAWAY);
    await pick(user, 'Flow', 'Whale (≥ $5k) 24 h flow', byPrice);
    expect(within(byPrice).getByText('Realized frequency − price, pp, by price bin · Whale (≥ $5k) 24 h flow · R — daily scans · TEST')).toBeInTheDocument();
    expect(within(byPrice).queryByText(/^When the price is 85–95¢/)).toBeNull();
    expect(tableRows(await openTable(user, byPrice))).toEqual([['35–65¢', '−1.0 pp · n 900', '—', '−2.5 pp · n 140K']]);
  });


  it('says "No data for this selection" for a flow without bins', async () => {
    const { user } = renderFlow();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByText(BY_PRICE_TAKEAWAY);
    await pick(user, 'Flow', 'Skilled 24 h taker flow', byPrice);
    expect(within(byPrice).getByText('No data for this selection')).toBeInTheDocument();
  });


  it('leaves the buying clause out when the bin has no buying side', async () => {
    renderFlow('T');
    expect(await screen.findByText('When the price is 85–95¢ and this flow is absent, realized frequency − price = −11.3 pp: the overpricing sits in the markets without flow — stale last trades.')).toBeInTheDocument();
  });


  it('reads nothing when the 85–95¢ bin has no side without the flow', async () => {
    answerTable('signals', 'flow_by_price', (rows) => rows.filter((row) => !(row.pbin === '[0.85, 0.95)' && row.side === 'none')));
    const { user } = renderFlow();
    const byPrice = await findCard(BY_PRICE);
    await within(byPrice).findByRole('button', { name: 'Table' });
    expect(within(byPrice).queryByText(/^When the price is 85–95¢/)).toBeNull();
    expect(tableRows(await openTable(user, byPrice)).at(-1)).toEqual(['85–95¢', '−0.3 pp · n 5.9K', '−9.1 pp · n 1.2K', '—']);
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// Each card follows its own table.
// -----------------------------------------------------------

describe('FlowSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds a spinner in the card whose table is on its way', async () => {
    given.hang('get', '/edges/signals/results/flow_by_price');
    renderFlow();
    await screen.findByText(EFFECTS_TAKEAWAY);
    expect(within(card(BY_PRICE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed read in its own card', async () => {
    given.error('get', '/edges/signals/results/flow_effects', 'internal server error', 500);
    renderFlow();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(EFFECTS)).getByRole('alert')).toBeInTheDocument();
    expect(await within(card(BY_PRICE)).findByText(BY_PRICE_TAKEAWAY)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// flowContract
// -----------------------------------------------------------
//
// The backend contract of one of the section's tables: its
// failure is the QueryError of the card it feeds, its
// loading that card's spinner, its data the card's
// takeaway.
//
// Used by:
//   - the backend contracts (below)
// -----------------------------------------------------------

function flowContract(name, title, landed) {
  describeEndpointContract({
    path: `/edges/signals/results/${name}`,
    fixture: RESULT_TABLES[`signals/${name}`],
    route: '/edges/signals',
    render: () => { quietCharts(); renderFlow(); },
    chrome: () => card(title),
    loaded: async () => { expect(await screen.findByText(landed)).toBeInTheDocument(); },
    failed: expectQueryError,
    loading: () => within(card(title)).getByRole('progressbar'),
  });
}







// -----------------------------------------------------------
// Backend contracts
// -----------------------------------------------------------
//
// The two tables, each failing into its own card.
// -----------------------------------------------------------

flowContract('flow_effects', EFFECTS, EFFECTS_TAKEAWAY);


flowContract('flow_by_price', BY_PRICE, BY_PRICE_TAKEAWAY);
