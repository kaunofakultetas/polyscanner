// -----------------------------------------------------------
//  [*] Tests — Signals: SkillSection, does skill persist?
//
//  The section against the backend double, fed the page
//  root's skill_persistence through the real result-table
//  hook and reading skill_thresholds itself: the future ROI
//  of the top 5 %, all eligible and the bottom 5 % wallets
//  per training split date for the variant the study chose,
//  with the Spearman range over every variant and date in
//  the takeaway and every split in the table view (counts,
//  four tiers' ROI, the top tier's volume, Spearman); the
//  frozen tier cuts of both domains in the footer, only once
//  both are there; the empty, loading and failed card; and
//  the backend contract of skill_thresholds, which has no
//  failure of its own to show.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import SkillSection from '@/systemPages/AdminPages/Edges/Signals/SkillSection/SkillSection';


// The card's title and the footer table's caption
const SKILL = 'Does skill persist?';
const CUTS = 'Skill tier thresholds';

// The fixture tables' takeaway
const TAKEAWAY = 'Across all 2 variants × 3 dates, past skill and future ROI correlate positively but weakly (Spearman 0.05–0.14); 2025-01: top 5% +0.84%, all +0.41%, bottom 5% −0.49%.';







// -----------------------------------------------------------
// renderSkill
// -----------------------------------------------------------
//
// The section as the page root mounts it — the root's
// skill_persistence fetched with the app's own hook and
// handed down — on the signals page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderSkill() {
  return renderPage(
    <ResultTable study="signals" name="skill_persistence">{(skill) => <SkillSection skill={skill} />}</ResultTable>,
    { route: '/edges/signals' },
  );
}







// -----------------------------------------------------------
// openSkillTable
// -----------------------------------------------------------
//
// Switches the card to its table view and returns that
// table (named after the card) — the footer's table of tier
// cuts stays under it.
//
// Used by:
//   - the table-view tests (below)
// -----------------------------------------------------------

async function openSkillTable(user) {
  const skill = card(SKILL);
  await user.click(within(skill).getByRole('button', { name: 'Table' }));
  return within(skill).getByRole('table', { name: SKILL });
}







// -----------------------------------------------------------
// Persistence
// -----------------------------------------------------------
//
// The chosen variant's tiers at each split date, and the
// Spearman range over all of them.
// -----------------------------------------------------------

describe('SkillSection — does skill persist', () => {

  beforeEach(() => quietCharts());


  it('reads the Spearman range over every variant and date and the latest split\'s tiers', async () => {
    renderSkill();
    const skill = await findCard(SKILL);
    expect(await within(skill).findByText(TAKEAWAY)).toBeInTheDocument();
    expect(within(skill).getByText('Future ROI over 6 months by skill tier before the split date · V0 = $100k, cap 1× volume, ≥ 10 markets')).toBeInTheDocument();
    expect(within(skill).getByText(/^The score is computed only from markets whose outcome was known before the week began;/)).toBeInTheDocument();
  });


  it('names the three tiers in the legend', async () => {
    renderSkill();
    const skill = await findCard(SKILL);
    await within(skill).findByText(TAKEAWAY);
    expect(within(skill).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Top 5%', 'All eligible', 'Bottom 5%']);
  });


  it('lists the chosen variant\'s splits in order with every tier\'s ROI, the top tier\'s volume and Spearman', async () => {
    const { user } = renderSkill();
    await screen.findByText(TAKEAWAY);
    const table = await openSkillTable(user);
    expect(tableHeaders(table)).toEqual(['Split', 'Eligible', 'Active after', 'Top 1%', 'Top 5%', 'All', 'Bottom 5%', 'Top 5% volume', 'Spearman']);
    expect(tableRows(table)).toEqual([
      ['2024-01', '927', '571', '+1.10%', '+0.89%', '+0.95%', '−1.15%', '$32.8M', '0.121'],
      ['2024-07', '3,429', '2,598', '+1.80%', '+3.14%', '+1.97%', '−1.54%', '$349.2M', '0.136'],
      ['2025-01', '135,928', '92,689', '+1.38%', '+0.84%', '+0.41%', '−0.49%', '$1.2B', '0.073'],
    ]);
  });


  it('sorts the splits whatever order the table sends them in', async () => {
    answerTable('signals', 'skill_persistence', (rows) => [...rows].reverse());
    const { user } = renderSkill();
    expect(await screen.findByText(TAKEAWAY)).toBeInTheDocument();
    expect(tableRows(await openSkillTable(user)).map(([split]) => split)).toEqual(['2024-01', '2024-07', '2025-01']);
  });


  it('says "No data" without the chosen variant\'s rows — and reads no takeaway', async () => {
    answerTable('signals', 'skill_persistence', (rows) => rows.filter((row) => row.v0 !== 100000));
    renderSkill();
    const skill = await findCard(SKILL);
    expect(await within(skill).findByText('No data')).toBeInTheDocument();
    expect(within(skill).queryByText(/^Across all/)).toBeNull();
  });


  // The root's tile and the takeaway skip an empty Spearman; the table writes a dash for it
  it('writes a dash for a split\'s empty Spearman cell in the table view', async () => {
    answerTable('signals', 'skill_persistence', (rows) => rows.map((row) => (row.v0 === 100000 && row.split === '2024-07-01' ? { ...row, spearman: null } : row)));
    const { user } = renderSkill();
    await screen.findByText(/^Across all 2 variants/);
    await user.click(within(card(SKILL)).getByRole('button', { name: 'Table' }));
    expect(screen.queryByTestId('render-crashed')).toBeNull();
    expect(tableRows(within(card(SKILL)).getByRole('table', { name: SKILL }))[1]).toEqual(['2024-07', '3,429', '2,598', '+1.80%', '+3.14%', '+1.97%', '−1.54%', '$349.2M', '—']);
  });
});







// -----------------------------------------------------------
// The tier cuts
// -----------------------------------------------------------
//
// The frozen cuts of both domains, in the card's footer.
// -----------------------------------------------------------

describe('SkillSection — the frozen tier cuts', () => {

  beforeEach(() => quietCharts());


  it('tabulates each tier\'s cut for the main markets and for crypto up/down, trailing zeros dropped', async () => {
    renderSkill();
    const cuts = await screen.findByRole('table', { name: CUTS });
    expect(within(card(SKILL)).getByText('Frozen tier thresholds (skill score)')).toBeInTheDocument();
    expect(tableHeaders(cuts)).toEqual(['Tier', 'Main markets', 'Crypto Up/Down']);
    expect(tableRows(cuts)).toEqual([
      ['Top 1%', '≥ 0.017704', '≥ 0.035332'],
      ['Top 5% (skilled)', '≥ 0.001257', '≥ 0.00674'],
      ['Top 10%', '≥ 0.000302', '≥ 0.002159'],
      ['Bottom 5%', '≤ −0.003972', '≤ −0.019475'],
    ]);
  });


  it('leaves the footer out until both domains\' cuts are there', async () => {
    answerTable('signals', 'skill_thresholds', (rows) => rows.filter((row) => row.dom === 'main'));
    renderSkill();
    await screen.findByText(TAKEAWAY);
    expect(screen.queryByRole('table', { name: CUTS })).toBeNull();
  });


  it('writes a dash for a tier cut the table leaves empty — never a 0 that would claim a fact', async () => {
    answerTable('signals', 'skill_thresholds', (rows) => rows.map((row) => (row.dom === 'ud' ? { ...row, skill_q99: null } : row)));
    renderSkill();
    const cuts = await screen.findByRole('table', { name: CUTS });
    expect(tableRows(cuts)[0]).toEqual(['Top 1%', '≥ 0.017704', '≥ —']);
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// The card follows the root's table; the cuts only add the
// footer.
// -----------------------------------------------------------

describe('SkillSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds the spinner while the root\'s table is on its way', async () => {
    given.hang('get', '/edges/signals/results/skill_persistence');
    renderSkill();
    expect(await within(await findCard(SKILL)).findByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed persistence read in the card', async () => {
    given.error('get', '/edges/signals/results/skill_persistence', 'internal server error', 500);
    renderSkill();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(SKILL)).getByRole('alert')).toBeInTheDocument();
  });


  it('only leaves the footer out when the cuts fail', async () => {
    given.error('get', '/edges/signals/results/skill_thresholds', 'internal server error', 500);
    renderSkill();
    expect(await screen.findByText(TAKEAWAY)).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: CUTS })).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// skill_thresholds has no failure of its own to show: the
// footer is simply left out.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/signals/results/skill_thresholds',
  fixture: RESULT_TABLES['signals/skill_thresholds'],
  route: '/edges/signals',
  render: () => { quietCharts(); renderSkill(); },
  chrome: () => card(SKILL),
  loaded: async () => { expect(await screen.findByRole('table', { name: CUTS })).toBeInTheDocument(); },
  failed: async () => {
    expect(await screen.findByText(TAKEAWAY)).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: CUTS })).toBeNull();
  },
  loading: () => !screen.queryByRole('table', { name: CUTS }),
});
