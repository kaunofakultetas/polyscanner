// -----------------------------------------------------------
//  [*] Tests — Signals: RobustnessSection, is the flow
//  increment robust?
//
//  The study's refits with frozen settings against the
//  backend double, fed the page root's robustness table
//  through the real result-table hook: the variants in
//  reading order (the headline set, the stricter sets, the
//  skill-labelled and generic parts, the walk-forward
//  periods matched by their own period), only the refits
//  against price + tape; the takeaway — the headline
//  increment against the top 1 % set and the generic flow,
//  and the conclusion that the skill label carries it only
//  when this family × period shows it; every value in the
//  table view; the empty, loading and failed card. Its
//  backend contract runs on the whole page
//  (page-tables/).
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import RobustnessSection from '@/systemPages/AdminPages/Edges/Signals/RobustnessSection/RobustnessSection';


// The card's title and the R TEST takeaway
const ROBUSTNESS = 'Is the result robust?';
const TAKEAWAY = 'Main flow: −0.0024; the narrower top 1% set — only −0.0002; generic flow alone makes the forecast worse (+0.0009): it is the skill-labeled flow that carries the information, and a stricter selection does not add to it.';







// -----------------------------------------------------------
// renderRobustness
// -----------------------------------------------------------
//
// The section as the page root mounts it — the root's
// robustness table fetched with the app's own hook and
// handed down — for the family and period the test gives.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderRobustness(fam = 'R', split = 'test') {
  return renderPage(
    <ResultTable study="signals" name="robustness">{(robustness) => <RobustnessSection filters={{ fam, split }} robustness={robustness} />}</ResultTable>,
    { route: '/edges/signals' },
  );
}







// -----------------------------------------------------------
// The refits
// -----------------------------------------------------------
//
// The flow's gain beyond price + tape under every variant.
// -----------------------------------------------------------

describe('RobustnessSection — the refits', () => {

  beforeEach(() => quietCharts());


  it('reads the headline increment against the stricter set and the generic flow, and what carries it', async () => {
    renderRobustness();
    const robustness = await findCard(ROBUSTNESS);
    expect(await within(robustness).findByText(TAKEAWAY)).toBeInTheDocument();
    expect(within(robustness).getByText('Flow contribution beyond price and tape, Δ log-loss · R — daily scans · TEST (walk-forward test — its own periods) · 95% CI')).toBeInTheDocument();
    expect(within(robustness).getByText(/^Every variant was refit with frozen settings;/)).toBeInTheDocument();
  });


  it('lists the variants in reading order with their own period — walk-forward rows whatever the filter', async () => {
    const { user } = renderRobustness();
    const robustness = await findCard(ROBUSTNESS);
    await within(robustness).findByText(TAKEAWAY);
    const table = await openTable(user, robustness);
    expect(tableHeaders(table)).toEqual(['Variant', 'Period', 'Rows', 'Δ log-loss', 'Relative']);
    expect(tableRows(table)).toEqual([
      ['Main: top 5% flow', 'TEST', '967,398', '−0.0024 [−0.0029, −0.0019]', '−0.75%'],
      ['Narrower: top 1% only', 'TEST', '967,398', '−0.0002 [−0.0006, +0.0001]', '−0.08%'],
      ['Generic flow only (without skill)', 'TEST', '967,398', '+0.0009 [+0.0005, +0.0013]', '+0.27%'],
      ['Walk-forward test: 2025 H1', '2025H1', '291,588', '+0.0011 [0.0000, +0.0022]', '+0.41%'],
      ['Walk-forward test: 2026', '2026', '967,398', '−0.0019 [−0.0024, −0.0014]', '−0.60%'],
    ]);
  });


  it('reads VALID with the headline variant alone, the walk-forward rows still listed', async () => {
    const { user } = renderRobustness('R', 'valid');
    const robustness = await findCard(ROBUSTNESS);
    expect(await within(robustness).findByText('Main flow: −0.0010.')).toBeInTheDocument();
    expect(tableRows(await openTable(user, robustness)).map(([variant, period]) => [variant, period])).toEqual([
      ['Main: top 5% flow', 'VALID'], ['Walk-forward test: 2025 H1', '2025H1'], ['Walk-forward test: 2026', '2026'],
    ]);
  });


  it('follows the family', async () => {
    renderRobustness('T');
    expect(await screen.findByText('Main flow: −0.0027.')).toBeInTheDocument();
  });


  it('draws no conclusion when the generic flow alone does not hurt', async () => {
    answerTable('signals', 'robustness', (rows) => rows.map((row) => (row.variant === 'only=generic' ? { ...row, d_ll_lo: -0.0001 } : row)));
    renderRobustness();
    expect(await screen.findByText('Main flow: −0.0024; the narrower top 1% set — only −0.0002; generic flow alone — +0.0009.')).toBeInTheDocument();
  });


  it('draws no conclusion when the stricter set carries more than the headline one', async () => {
    answerTable('signals', 'robustness', (rows) => rows.map((row) => (row.variant === 'set=top1' ? { ...row, d_ll: -0.0031 } : row)));
    renderRobustness();
    expect(await screen.findByText('Main flow: −0.0024; the narrower top 1% set — only −0.0031; generic flow alone makes the forecast worse (+0.0009).')).toBeInTheDocument();
  });


  it('reads nothing without the headline variant, and leaves out the refits against other references', async () => {
    answerTable('signals', 'robustness', (rows) => rows.filter((row) => !(row.variant === 'main' && row.ref === 'gb_meta')));
    const { user } = renderRobustness();
    const robustness = await findCard(ROBUSTNESS);
    await within(robustness).findByRole('button', { name: 'Table' });
    expect(within(robustness).queryByText(/^Main flow/)).toBeNull();
    expect(tableRows(await openTable(user, robustness)).map(([variant]) => variant)).not.toContain('Main: top 5% flow');
  });
});







// -----------------------------------------------------------
// Empty, loading and failed
// -----------------------------------------------------------
//
// The families the refits cover, and the card without its
// table.
// -----------------------------------------------------------

describe('RobustnessSection — empty, loading and failed', () => {

  beforeEach(() => quietCharts());


  it('says the refits cover R and T for the up/down family', async () => {
    renderRobustness('U');
    const robustness = await findCard(ROBUSTNESS);
    expect(await within(robustness).findByText('No data for this selection')).toBeInTheDocument();
    expect(within(robustness).getByText('The robustness tests were run for the R and T families.')).toBeInTheDocument();
  });


  it('holds the spinner while the root\'s table is on its way and shows its failure', async () => {
    given.hang('get', '/edges/signals/results/robustness');
    const { unmount } = renderRobustness();
    expect(await within(await findCard(ROBUSTNESS)).findByRole('progressbar')).toBeInTheDocument();
    unmount();
    given.error('get', '/edges/signals/results/robustness', 'internal server error', 500);
    renderRobustness();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(ROBUSTNESS)).getByRole('alert')).toBeInTheDocument();
  });
});
