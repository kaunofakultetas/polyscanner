// -----------------------------------------------------------
//  [*] Tests — SmartMoney › LuckSection ("Skill or luck?",
//  "Sample size is everything")
//
//  Skill or luck, from the universe's q2_luck_<universe> and
//  q3_minsample_<universe> tables. The luck card: the strata
//  under the bootstrap null in their fixed order (the
//  entry-price null and the pooled row left out), each with
//  its wallets, the real and the luck-only share with t > 2,
//  the share with t < −2 and the skilled / unskilled shares;
//  the legend of the real data against luck alone; the
//  takeaway from the pooled row. The sample-size card: the
//  recommended score's rank IC averaged over the windows that
//  have one, per prior-sample bucket in order, with how many
//  windows; the takeaway setting the buckets under 10 events
//  against 300+, nothing without 300+. Both cards' empty,
//  loading and failed states, each on its own; and the
//  backend contract matrix of the two tables.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, refuseTable, showTable, tableWith } from '../../../support/e/research';
import LuckSection from '@/systemPages/AdminPages/Edges/SmartMoney/LuckSection/LuckSection';


// The two cards' titles
const LUCK = 'Skill or luck?';
const SAMPLE = 'Sample size is everything';

// The two takeaways outside crypto up/down
const LUCK_REST = 'Real skill is held by about 5.9% of wallets (false discovery rate 20.7%); 26.1% are reliably unskilled. 7.2% have t > 2, where luck alone would give 2.2%.';
const SAMPLE_REST = 'Below 10 events the score predicts nothing (IC 0.01, 0.06, 0.05), but with 300+ events its IC is 0.28: only wallets with a long history can be judged.';







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section for a universe — outside crypto up/down unless
// the test names the other.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderSection(universe = 'rest') {
  return renderPage(<LuckSection filters={{ universe }} />);
}







// -----------------------------------------------------------
// The luck card
// -----------------------------------------------------------

describe('LuckSection — skill or luck', () => {

  it('names what it compares, by sample size, in the universe', async () => {
    renderSection();

    expect(within(card(LUCK)).getByText('Share of wallets with t > 2: real data vs luck alone · by number of trades · non-Up/Down markets')).toBeInTheDocument();
    await screen.findByText(LUCK_REST);
  });


  it('asks for the universe\'s luck and sample-size tables', async () => {
    const calls = given.capture('get', '/edges/skill/results/:name', ({ params }) => tableWith('skill', params.name));
    renderSection('updown');
    await screen.findByText(/^Real skill is held by about/);

    expect(calls.map((call) => call.params.name).sort()).toEqual(['q2_luck_updown', 'q3_minsample_updown']);
  });


  it('quotes the genuinely skilled share with its FDR, the unskilled one and t > 2 against luck alone', async () => {
    renderSection();

    expect(await screen.findByText(LUCK_REST)).toBeInTheDocument();
  });


  it('sets the real data against luck alone in the legend', async () => {
    renderSection();
    await screen.findByText(LUCK_REST);

    expect(within(card(LUCK)).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Real data', 'Luck alone']);
  });


  it('lists the strata of the bootstrap null in order with their shares', async () => {
    const { user } = renderSection();
    await screen.findByText(LUCK_REST);

    const table = await showTable(user, LUCK);

    expect(headerTexts(table)).toEqual(['Events', 'Wallets', 't > 2 (real)', 't > 2 (luck)', 't < −2', 'Skilled', 'Unskilled']);
    expect(bodyRows(table)).toEqual([
      ['10–19', '387,974', '6.0%', '2.1%', '14.8%', '4.8%', '23.6%'],
      ['20–49', '336,165', '9.3%', '2.2%', '16.7%', '8.1%', '24.1%'],
      ['100–299', '41,790', '3.4%', '2.3%', '37.2%', '2.3%', '46.1%'],
      ['1000+', '2,841', '7.5%', '2.4%', '42.5%', '6.8%', '47.1%'],
    ]);
  });


  it('keeps the strata in their order whatever order the table sends them in', async () => {
    answerTable('skill', 'q2_luck_rest', (rows) => [...rows].reverse());
    const { user } = renderSection();
    await screen.findByText(LUCK_REST);

    const table = await showTable(user, LUCK);

    expect(bodyRows(table).map((row) => row[0])).toEqual(['10–19', '20–49', '100–299', '1000+']);
  });


  it('reads the crypto up/down universe\'s own strata', async () => {
    const { user } = renderSection('updown');

    expect(await screen.findByText('Real skill is held by about 1.5% of wallets (false discovery rate 47.0%); 44.0% are reliably unskilled. 2.7% have t > 2, where luck alone would give 2.3%.')).toBeInTheDocument();
    expect(within(card(LUCK)).getByText(/· crypto Up\/Down markets$/)).toBeInTheDocument();
    const table = await showTable(user, LUCK);
    expect(bodyRows(table)).toEqual([
      ['10–19', '77,760', '2.6%', '2.4%', '24.7%', '1.2%', '35.8%'],
      ['1000+', '13,498', '14.5%', '2.3%', '38.0%', '13.7%', '43.2%'],
    ]);
  });


  it('says nothing without the pooled row, the strata still shown', async () => {
    answerTable('skill', 'q2_luck_rest', (rows) => rows.filter((row) => row.stratum !== 'all'));
    renderSection();

    await within(card(LUCK)).findByRole('button', { name: 'Table' });
    expect(screen.queryByText(/^Real skill is held by about/)).toBeNull();
  });


  it('says there is no data without a stratum under the bootstrap null', async () => {
    answerTable('skill', 'q2_luck_rest', (rows) => rows.filter((row) => row.null !== 'B_bootstrap'));
    renderSection();

    expect(await within(card(LUCK)).findByText('No data')).toBeInTheDocument();
  });


  it('explains the null hypothesis and the γ of the two shares', async () => {
    renderSection();
    await screen.findByText(LUCK_REST);

    expect(within(card(LUCK)).getByText('The null hypothesis: every wallet\'s true skill is zero (bootstrap); the skilled and unskilled shares by the Barras–Scaillet–Wermers method (γ = 0.05 and γ = 0.2, as in the study\'s table).')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The sample-size card
// -----------------------------------------------------------

describe('LuckSection — the sample decides', () => {

  it('names what it measures', async () => {
    renderSection();

    expect(within(card(SAMPLE)).getByText('How well the recommended score ranks the next quarter\'s edge (rank IC), by the number of earlier events')).toBeInTheDocument();
    await screen.findByText(SAMPLE_REST);
  });


  it('sets the buckets under 10 events against 300+', async () => {
    renderSection();

    expect(await screen.findByText(SAMPLE_REST)).toBeInTheDocument();
  });


  it('averages the recommended score\'s IC over the windows that have one, per bucket in order', async () => {
    const { user } = renderSection();
    await screen.findByText(SAMPLE_REST);

    const table = await showTable(user, SAMPLE);

    expect(headerTexts(table)).toEqual(['Earlier events', 'Windows', 'Mean IC']);
    expect(bodyRows(table)).toEqual([
      ['1–2', '2', '0.009'],
      ['3–4', '1', '0.059'],
      ['5–9', '2', '0.053'],
      ['10–19', '1', '0.074'],
      ['100–299', '2', '0.137'],
      ['300+', '2', '0.283'],
    ]);
  });


  it('reads the crypto up/down universe\'s own windows', async () => {
    renderSection('updown');

    expect(await screen.findByText('Below 10 events the score predicts nothing (IC -0.13), but with 300+ events its IC is 0.25: only wallets with a long history can be judged.')).toBeInTheDocument();
  });


  it('says nothing without the 300+ bucket, the buckets still shown', async () => {
    answerTable('skill', 'q3_minsample_rest', (rows) => rows.filter((row) => row.prior_units !== '300+'));
    renderSection();

    await within(card(SAMPLE)).findByRole('button', { name: 'Table' });
    expect(screen.queryByText(/^Below 10 events/)).toBeNull();
  });


  it('says there is no data when no window has an IC', async () => {
    answerTable('skill', 'q3_minsample_rest', (rows) => rows.map((row) => ({ ...row, ic_edge: null })));
    renderSection();

    expect(await within(card(SAMPLE)).findByText('No data')).toBeInTheDocument();
    expect(screen.getByText(LUCK_REST)).toBeInTheDocument();
  });


  it('explains the IC under the chart', async () => {
    renderSection();
    await screen.findByText(SAMPLE_REST);

    expect(within(card(SAMPLE)).getByText('IC is the rank correlation between the score and the next quarter\'s edge, averaged over the quarterly windows.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------

describe('LuckSection — loading and failures, card by card', () => {

  it('spins in each card while its table is on its way', async () => {
    given.hang('get', '/edges/skill/results/:name');
    renderSection();

    await settle(100);
    expect(within(card(LUCK)).getByRole('progressbar')).toBeInTheDocument();
    expect(within(card(SAMPLE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed luck table in its own card, the sample card standing', async () => {
    refuseTable('skill', 'q2_luck_rest');
    renderSection();

    expect(await within(card(LUCK)).findByText(SAYS.notFound)).toBeInTheDocument();
    expect(within(card(LUCK)).getByText('no result table skill/q2_luck_rest')).toBeInTheDocument();
    expect(await screen.findByText(SAMPLE_REST)).toBeInTheDocument();
  });


  it('shows a failed sample table in its own card, and recovers it on retry', async () => {
    given.sequence('get', '/edges/skill/results/q3_minsample_rest', [{ status: 500, body: { error: 'internal server error' } }, { body: tableWith('skill', 'q3_minsample_rest') }]);
    const { user } = renderSection();

    expect(await within(card(SAMPLE)).findByText(SAYS.server)).toBeInTheDocument();
    expect(await screen.findByText(LUCK_REST)).toBeInTheDocument();
    await user.click(within(card(SAMPLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(SAMPLE_REST)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The two tables under every answer they can get, both at
// once (the luck table's body for both): a failure is the
// red QueryError in each card, the loading state their
// spinners, the data the luck takeaway.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/skill/results/:name',
  fixture: tableWith('skill', 'q2_luck_rest'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: LUCK }),
  loaded: async () => { expect(await screen.findByText(LUCK_REST)).toBeInTheDocument(); },
  failed: async (says) => {
    expect(await within(card(LUCK)).findByText(says.summary)).toBeInTheDocument();
    expect(await within(card(SAMPLE)).findByText(says.summary)).toBeInTheDocument();
    if (says.detail) expect(within(card(LUCK)).getByText(says.detail)).toBeInTheDocument();
  },
  loading: () => within(card(LUCK)).getByRole('progressbar'),
});
