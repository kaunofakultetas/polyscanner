// -----------------------------------------------------------
//  [*] Tests — TraderTaxonomy › ArchetypeSection ("Who wins
//  and who loses", "Archetype profiles")
//
//  Who wins and who loses, by trader archetype. The PnL card,
//  from seg_archetype_pnl_ci for the page's market group: the
//  subtitle naming the group; the takeaway on the best and the
//  worst archetype with their CIs and how many are reliably
//  positive or negative; the table view, best first — each
//  archetype as its chip (insider_like marked "ex post"), its
//  events, turnover, PnL with its CI and bp of turnover ("—"
//  when missing). The profiles panel, from the page's
//  seg_archetypes table with prod_agreement beside it: every
//  archetype in the taxonomy's order with its production
//  rule, wallets and their share, volume, maker and
//  profitable shares, total and median PnL signed, and how
//  well the production rules reproduce the research label
//  ("—" without a row). Each panel's empty, loading and
//  failed states on its own; and the backend contract matrix
//  of the section's tables.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, refuseTable, showTable, tableWith } from '../../../support/e/research';
import useResultTable from '@/hooks/useResultTable';
import { ARCHETYPES } from '@/utils/constants';
import ArchetypeSection from '@/systemPages/AdminPages/Edges/TraderTaxonomy/ArchetypeSection/ArchetypeSection';


// The two panels' titles
const PNL = 'Who wins and who loses';
const PROFILES = 'Archetype profiles';

// The takeaway outside crypto up/down
const OTHER = 'The biggest earner is "Professional trader" at +$188.8M [+$124.9M, +$277.2M], the biggest loser "Active retail" at −$141.9M [−$199.8M, −$89.2M]; 4 of 10 archetypes are reliably profitable, 5 reliably losing.';

// The profiles in the taxonomy's order, each but its rule
const PROFILE_ROWS = [
  ['Market maker', '6.3K · 0.24%', '10.7%', '87%', '45%', '+$32.8M', '−$13.93', '100% / 100%'],
  ['Up/Down bot', '9K · 0.34%', '6.8%', '44%', '35%', '+$25M', '−$232', '87% / 90%'],
  ['Arbitrageur', '8.2K · 0.31%', '4.1%', '32%', '27%', '+$16.7M', '−$11.45', '29% / 100%'],
  ['Insider-like· ex post', '285 · 0.01%', '0.1%', '31%', '92%', '+$9.9M', '+$20.7K', '100% / 100%'],
  ['Professional trader', '4.8K · 0.18%', '33.8%', '56%', '52%', '+$187.3M', '+$249', '100% / 85%'],
  ['Whale', '5.1K · 0.19%', '15.2%', '39%', '44%', '−$7.1M', '$0.00', '67% / 87%'],
  ['Up/Down retail', '294.9K · 11.12%', '3.0%', '30%', '25%', '−$12.4M', '−$10.00', '100% / 99%'],
  ['Category specialist', '136.1K · 5.13%', '5.1%', '27%', '41%', '−$27.4M', '−$5.34', '100% / 99%'],
  ['Active retail', '719K · 27.12%', '18.8%', '29%', '34%', '−$158.1M', '−$4.86', '100% / 100%'],
  ['Casual trader', '1.5M · 55.36%', '2.4%', '22%', '27%', '−$68M', '−$0.64', '100% / 100%'],
];







// -----------------------------------------------------------
// WithProfiles
// -----------------------------------------------------------
//
// The section with the page's seg_archetypes table, read by
// the same hook the page reads it with.
//
// Used by:
//   - renderSection (below)
// -----------------------------------------------------------

function WithProfiles({ grp }) {
  const profiles = useResultTable('traders', 'seg_archetypes');
  return <ArchetypeSection filters={{ grp }} profiles={profiles} />;
}







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section for a market group — outside crypto up/down
// unless the test names the other.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderSection(grp = 'other') {
  return renderPage(<WithProfiles grp={grp} />);
}







// -----------------------------------------------------------
// profileTable
// -----------------------------------------------------------
//
// The profiles table, once its rows are in.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function profileTable() {
  const table = await within(card(PROFILES)).findByRole('table', { name: 'Archetype profiles' });
  await within(table).findByText('Casual trader');
  return table;
}







// -----------------------------------------------------------
// The PnL card
// -----------------------------------------------------------

describe('ArchetypeSection — who wins, who loses', () => {

  it('names the PnL by archetype of the market group, with CIs', async () => {
    renderSection();

    expect(within(card(PNL)).getByText('PnL in resolved markets by archetype · non-Up/Down markets · 95% CI')).toBeInTheDocument();
    await screen.findByText(OTHER);
  });


  it('asks for the archetype PnL, the production agreement and the page\'s profiles', async () => {
    const calls = given.capture('get', '/edges/traders/results/:name', ({ params }) => tableWith('traders', params.name));
    renderSection();
    await screen.findByText(OTHER);

    expect(calls.map((call) => call.params.name).sort()).toEqual(['prod_agreement', 'seg_archetype_pnl_ci', 'seg_archetypes']);
  });


  it('quotes the best and the worst archetype and how many are reliably either', async () => {
    renderSection();

    expect(await screen.findByText(OTHER)).toBeInTheDocument();
  });


  it('lists the archetypes best first with events, turnover, PnL with CI and bp, insider_like marked ex post', async () => {
    const { user } = renderSection();
    await screen.findByText(OTHER);

    const table = await showTable(user, PNL);

    expect(headerTexts(table)).toEqual(['Archetype', 'Events', 'Volume', 'PnL', 'bp of volume']);
    expect(bodyRows(table)).toEqual([
      ['Professional trader', '89,120', '$18.1B', '+$188.8M [+$124.9M, +$277.2M]', '+104'],
      ['Market maker', '79,137', '$4.6B', '+$26.9M [+$20.4M, +$33.1M]', '+58'],
      ['Arbitrageur', '57,808', '$2.1B', '+$15.3M [+$12.5M, +$17.9M]', '+73'],
      ['Insider-like· ex post', '362', '$36.2M', '+$9.9M [+$4.5M, +$16.4M]', '+2729'],
      ['Up/Down bot', '52,019', '$48.7M', '−$1.2M [−$1.6M, −$693.9K]', '−239'],
      ['Up/Down retail', '57,177', '$43M', '−$2M [−$2.6M, −$1.4M]', '−474'],
      ['Whale', '60,921', '$8.2B', '−$5.3M [−$54.3M, +$41.1M]', '−6'],
      ['Category specialist', '81,974', '$2.7B', '−$26.2M [−$34.2M, −$20.3M]', '−97'],
      ['Casual trader', '61,536', '$1.3B', '−$65.4M [−$83M, −$51.9M]', '−499'],
      ['Active retail', '87,926', '$8.6B', '−$141.9M [−$199.8M, −$89.2M]', '−166'],
    ]);
  });


  it('reads the crypto up/down group\'s own PnL', async () => {
    renderSection('updown');

    expect(await screen.findByText('The biggest earner is "Up/Down bot" at +$26.2M [+$24.7M, +$27.7M], the biggest loser "Active retail" at −$16.1M [−$17.7M, −$14.8M]; 3 of 10 archetypes are reliably profitable, 6 reliably losing.')).toBeInTheDocument();
    expect(within(card(PNL)).getByText('PnL in resolved markets by archetype · crypto Up/Down markets · 95% CI')).toBeInTheDocument();
  });


  it('writes a missing bp of turnover as "—", not "0"', async () => {
    answerTable('traders', 'seg_archetype_pnl_ci', (rows) => rows.map((row) => (row.archetype === 'whale' ? { ...row, bp: null } : row)));
    const { user } = renderSection();
    await screen.findByText(OTHER);

    const table = await showTable(user, PNL);

    expect(bodyRows(table)[6][4]).toBe('—');
  });


  it('writes a bp of turnover that rounds to zero without a sign — never "−0"', async () => {
    answerTable('traders', 'seg_archetype_pnl_ci', (rows) => rows.map((row) => (row.archetype === 'whale' ? { ...row, bp: -0.3 } : row)));
    const { user } = renderSection();
    await screen.findByText(OTHER);

    const table = await showTable(user, PNL);

    expect(bodyRows(table)[6][4]).toBe('0');
  });


  it('names an archetype the taxonomy does not know by its key in words', async () => {
    answerTable('traders', 'seg_archetype_pnl_ci', (rows) => rows.map((row) => (row.archetype === 'whale' ? { ...row, archetype: 'fund_desk' } : row)));
    const { user } = renderSection();
    await screen.findByText(OTHER);

    const table = await showTable(user, PNL);

    expect(bodyRows(table)[6][0]).toBe('fund desk');
  });


  it('says there is no data for a group without rows, and no takeaway', async () => {
    answerTable('traders', 'seg_archetype_pnl_ci', (rows) => rows.filter((row) => row.grp !== 'other'));
    renderSection();

    expect(await within(card(PNL)).findByText('No data')).toBeInTheDocument();
    expect(screen.queryByText(/^The biggest earner/)).toBeNull();
  });


  it('says the CIs are event-clustered and insider_like is decided ex post', async () => {
    renderSection();
    await screen.findByText(OTHER);

    expect(within(card(PNL)).getByText('CIs are clustered by event. The archetype comes from the production rules; "Insider-like" is decided ex post, from a bet that already won.')).toBeInTheDocument();
  });


  it('spins while the PnL is on its way', async () => {
    given.hang('get', '/edges/traders/results/seg_archetype_pnl_ci');
    renderSection();

    await settle(100);
    expect(within(card(PNL)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed PnL table in its own card, and recovers on retry', async () => {
    given.sequence('get', '/edges/traders/results/seg_archetype_pnl_ci', [{ status: 500, body: { error: 'internal server error' } }, { body: tableWith('traders', 'seg_archetype_pnl_ci') }]);
    const { user } = renderSection();

    expect(await within(card(PNL)).findByText(SAYS.server)).toBeInTheDocument();
    await profileTable();
    await user.click(within(card(PNL)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(OTHER)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The profiles
// -----------------------------------------------------------

describe('ArchetypeSection — the archetype profiles', () => {

  it('says the profiles cover the whole period and every market, the rule being production\'s', async () => {
    renderSection();
    await profileTable();

    expect(within(card(PROFILES)).getByText('Whole period, all markets · the rule is the production definition')).toBeInTheDocument();
  });


  it('lists every archetype in the taxonomy\'s order with its shares, PnL and production agreement', async () => {
    renderSection();

    const table = await profileTable();
    expect(headerTexts(table)).toEqual(['Archetype and rule', 'Wallets', 'Volume share', 'Maker share', 'Profitable', 'Total PnL', 'Median wallet', 'Production agreement']);
    const rows = bodyRows(table);
    expect(rows.map((row) => row.slice(1))).toEqual(PROFILE_ROWS.map((row) => row.slice(1)));
    expect(rows.map((row) => row[0])).toEqual(PROFILE_ROWS.map((row, i) => `${row[0]}${ARCHETYPES[i].hint}`));
  });


  it('shows each archetype\'s production rule under its chip and in the chip\'s tooltip', async () => {
    renderSection();
    const table = await profileTable();

    const maker = ARCHETYPES.find((archetype) => archetype.value === 'market_maker');
    expect(within(table).getByText(maker.hint)).toBeInTheDocument();
    expect(within(table).getByText('Market maker')).toHaveAttribute('title', maker.hint);
  });


  it('explains the agreement column as recall / precision', async () => {
    renderSection();
    const table = await profileTable();

    expect(within(table).getByRole('columnheader', { name: 'Production agreement' })).toHaveAttribute('title', 'How well the production rules match the study\'s labels: recall / precision');
  });


  it('writes "—" for an archetype the agreement table lacks', async () => {
    answerTable('traders', 'prod_agreement', (rows) => rows.filter((row) => row.archetype !== 'whale'));
    renderSection();

    const rows = bodyRows(await profileTable());
    expect(rows.find((row) => row[0].startsWith('Whale'))[7]).toBe('—');
  });


  it('lists an archetype the taxonomy does not know first, in words, with "—" for its rule and agreement', async () => {
    answerTable('traders', 'seg_archetypes', (rows) => [...rows, { ...rows[2], archetype: 'fund_desk', wallets: 12 }]);
    renderSection();

    const rows = bodyRows(await profileTable());
    expect(rows).toHaveLength(11);
    expect(rows[0][0]).toBe('fund desk—');
    expect(rows[0][1]).toBe('12 · 0.19%');
    expect(rows[0][7]).toBe('—');
  });


  it('spins in its own panel while the page\'s profiles are on their way', async () => {
    given.hang('get', '/edges/traders/results/seg_archetypes');
    renderSection();
    await screen.findByText(OTHER);

    expect(within(card(PROFILES)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows failed profiles in their own panel, the PnL card standing', async () => {
    refuseTable('traders', 'seg_archetypes');
    renderSection();

    expect(await within(card(PROFILES)).findByText(SAYS.notFound)).toBeInTheDocument();
    expect(within(card(PROFILES)).getByText('no result table traders/seg_archetypes')).toBeInTheDocument();
    expect(await screen.findByText(OTHER)).toBeInTheDocument();
  });


  it('asks for the page\'s profiles again from its own retry', async () => {
    given.sequence('get', '/edges/traders/results/seg_archetypes', [{ error: true }, { body: tableWith('traders', 'seg_archetypes') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.network, detail: null });
    await user.click(within(card(PROFILES)).getByRole('button', { name: 'Try again' }));

    expect(bodyRows(await profileTable())).toHaveLength(10);
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The section's tables under every answer they can get, all
// at once (the profiles' body for each): a failure is the red
// QueryError in both panels, the loading state their
// spinners, the data the profiles.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/traders/results/:name',
  fixture: tableWith('traders', 'seg_archetypes'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: PNL }),
  loaded: async () => { expect(bodyRows(await profileTable())).toHaveLength(10); },
  failed: async (says) => {
    expect(await within(card(PNL)).findByText(says.summary)).toBeInTheDocument();
    expect(await within(card(PROFILES)).findByText(says.summary)).toBeInTheDocument();
  },
  loading: () => within(card(PROFILES)).getByRole('progressbar'),
});
