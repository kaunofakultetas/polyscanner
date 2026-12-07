// -----------------------------------------------------------
//  [*] Tests — Calibration › YesBias (the "Yes" bias)
//
//  Is "Yes" overpriced? From the page's yes_bias table: the
//  pooled measure (price minus win, every price bin) of each
//  scope at the page's moment and price — the page's scope
//  filter does not narrow it, every group is compared — for a
//  market wording ("Market type") and binary or neg-risk
//  markets. The table view lists the groups in the scopes'
//  fixed order with their markets, the signed bias in pp and
//  its CI; the takeaway quotes the pooled set and the most
//  biased category, the pooled set alone when no category is
//  there, nothing without the pooled set; a last-trade moment
//  flips the sign; a selection without rows is the empty
//  state; the page's table loading or failing is the spinner
//  or the error with its retry.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, choose, headerTexts, showTable, tableWith } from '../../../support/e/research';
import useResultTable from '@/hooks/useResultTable';
import YesBias from '@/systemPages/AdminPages/Edges/Calibration/YesBias/YesBias';


// The page's headline selection
const HEADLINE = { scope: 'all_ex_updown', anchor: 'E24h', src: 'pit' };

// The card's title
const TITLE = '"Yes" bias';

// The takeaway of binary Yes / No markets at the headline
// selection
const YES_NO = 'Outcome 1 costs on average +2.1 pp [+1.1 pp, +3.0 pp] more than it wins; most of all in politics (+3.6 pp).';







// -----------------------------------------------------------
// WithYesBias
// -----------------------------------------------------------
//
// The section with the page's yes_bias table, read by the
// same hook the page reads it with.
//
// Used by:
//   - renderSection (below)
// -----------------------------------------------------------

function WithYesBias({ filters }) {
  const table = useResultTable('calibration', 'yes_bias');
  return <YesBias filters={filters} table={table} />;
}







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section for a selection — the headline one unless the
// test names another.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function renderSection(filters = HEADLINE) {
  return renderPage(<WithYesBias filters={filters} />);
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------

describe('YesBias — the card', () => {

  it('names the measure, the moment and the price', async () => {
    renderSection();

    expect(within(card(TITLE)).getByText('Mean (price − win) of outcome 1, pp · E−24 h · pit price')).toBeInTheDocument();
    await screen.findByText(YES_NO);
  });


  it('starts on binary Yes / No markets', async () => {
    renderSection();
    await screen.findByText(YES_NO);

    expect(screen.getByRole('combobox', { name: 'Market type' })).toHaveTextContent('Yes / No');
    expect(within(card(TITLE)).getByRole('button', { name: 'Binary' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('offers the four market wordings', async () => {
    const { user } = renderSection();
    await screen.findByText(YES_NO);

    await user.click(screen.getByRole('combobox', { name: 'Market type' }));

    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['Yes / No', 'Over / Under', 'Other (e.g. team names)', 'Up / Down']);
  });


  it('says a positive bias means outcome 1 is overpriced, and that last-trade moments flip it', async () => {
    renderSection();
    await screen.findByText(YES_NO);

    expect(within(card(TITLE)).getByText('A positive value means outcome 1 (usually "Yes") is overpriced. Last-trade moments (T) use future information and flip the bias.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The groups and the takeaway
// -----------------------------------------------------------

describe('YesBias — the groups and the takeaway', () => {

  it('quotes the pooled set and the most biased category', async () => {
    renderSection();

    expect(await screen.findByText(YES_NO)).toBeInTheDocument();
  });


  it('lists every group in the scopes\' order with its markets, bias and CI', async () => {
    const { user } = renderSection();
    await screen.findByText(YES_NO);

    const table = await showTable(user, TITLE);

    expect(headerTexts(table)).toEqual(['Group', 'Markets', 'Bias', '95% CI']);
    expect(bodyRows(table)).toEqual([
      ['All markets (without Up/Down)', '5,614', '+2.1 pp', '+1.1 pp – +3.0 pp'],
      ['Politics', '698', '+3.6 pp', '+0.6 pp – +6.7 pp'],
      ['Other crypto', '3,530', '+1.9 pp', '+0.8 pp – +3.0 pp'],
      ['Economics', '265', '+0.4 pp', '−3.8 pp – +4.5 pp'],
      ['Other', '937', '+2.2 pp', '+0.1 pp – +4.3 pp'],
    ]);
  });


  it('compares every group whatever scope the page has chosen', async () => {
    const { user } = renderSection({ ...HEADLINE, scope: 'sports' });
    await screen.findByText(YES_NO);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)).toHaveLength(5);
  });


  it('follows the page\'s price construction', async () => {
    renderSection({ ...HEADLINE, src: 'any' });

    expect(await screen.findByText('Outcome 1 costs on average +1.8 pp [+1.4 pp, +2.2 pp] more than it wins; most of all in politics (+3.8 pp).')).toBeInTheDocument();
  });


  it('shows the sign flip of a last-trade moment', async () => {
    renderSection({ ...HEADLINE, anchor: 'T24h' });

    expect(await screen.findByText('Outcome 1 costs on average −1.9 pp [−2.8 pp, −0.9 pp] more than it wins.')).toBeInTheDocument();
  });


  it('switches to another wording — the pooled set alone, its bias unsigned at zero', async () => {
    const { user } = renderSection();
    await screen.findByText(YES_NO);

    await choose(user, 'Market type', 'Over / Under');

    expect(await screen.findByText('Outcome 1 costs on average 0.0 pp [−4.7 pp, +4.7 pp] more than it wins.')).toBeInTheDocument();
  });


  it('switches to neg-risk markets', async () => {
    const { user } = renderSection();
    await screen.findByText(YES_NO);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Neg-risk' }));

    expect(await screen.findByText('Outcome 1 costs on average +0.2 pp [−0.1 pp, +0.6 pp] more than it wins.')).toBeInTheDocument();
    expect(within(card(TITLE)).getByRole('button', { name: 'Neg-risk' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('counts only the pooled measure over every price bin', async () => {
    answerTable('calibration', 'yes_bias', (rows) => [...rows, { ...rows[1], qbin_label: '0.05-0.10', diff: 0.5 }, { ...rows[1], measure: 'gap(answer1) - gap(answer2) at same price', diff: 0.5 }]);
    const { user } = renderSection();
    await screen.findByText(YES_NO);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)).toHaveLength(5);
    expect(bodyRows(table)[0][2]).toBe('+2.1 pp');
  });


  it('says nothing without the pooled set, the groups still listed', async () => {
    answerTable('calibration', 'yes_bias', (rows) => rows.filter((row) => row.scope !== 'all_ex_updown'));
    const { user } = renderSection();

    await within(card(TITLE)).findByRole('button', { name: 'Table' });
    expect(screen.queryByText(/^Outcome 1 costs/)).toBeNull();
    const table = await showTable(user, TITLE);
    expect(bodyRows(table).map((row) => row[0])).toEqual(['Politics', 'Other crypto', 'Economics', 'Other']);
  });
});







// -----------------------------------------------------------
// The states
// -----------------------------------------------------------

describe('YesBias — loading, empty and failed', () => {

  it('says a selection without the measure has no data', async () => {
    const { user } = renderSection();
    await screen.findByText(YES_NO);

    await choose(user, 'Market type', 'Up / Down');

    expect(await within(card(TITLE)).findByText('No data for this selection')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('The bias was computed for the moments E−24 h, T−24 h, T−7 d, L50 (and the Up/Down W20, W50) — choose one of them or another price construction.')).toBeInTheDocument();
    expect(within(card(TITLE)).queryByRole('button', { name: 'Table' })).toBeNull();
  });


  it('keeps its filters on the empty state, to switch back', async () => {
    const { user } = renderSection({ ...HEADLINE, anchor: 'L90' });

    await within(card(TITLE)).findByText('No data for this selection');
    expect(screen.getByRole('combobox', { name: 'Market type' })).toBeInTheDocument();
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Neg-risk' }));
    expect(within(card(TITLE)).getByText('No data for this selection')).toBeInTheDocument();
  });


  it('spins while the page\'s table is on its way', async () => {
    given.hang('get', '/edges/:study/results/yes_bias');
    renderSection();

    await settle(100);
    expect(within(card(TITLE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows the failed table as the red error, and asks again through the page\'s table', async () => {
    given.sequence('get', '/edges/:study/results/yes_bias', [{ status: 404, body: { error: 'no result table calibration/yes_bias' } }, { body: tableWith('calibration', 'yes_bias') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.notFound, detail: 'no result table calibration/yes_bias' });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(YES_NO)).toBeInTheDocument();
  });
});
