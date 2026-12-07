// -----------------------------------------------------------
//  [*] Tests — Calibration › StrategyVerdict ("Can it be
//  exploited?")
//
//  The study's answer to whether any of it can be traded,
//  from its strategy tables (strategy_cells from the page,
//  strategy_execution, strategy_test, strategy_equity_exec):
//  the strict scan's "n of m"; the out-of-sample portfolio
//  return at the registered price and at the ask really
//  traded, at the chosen fee; the takeaway setting one
//  against the other; the execution matrix — fill assumption
//  × fee, each cell the mean return with its CI and sample,
//  signed in text; the cumulative result chart with its fee
//  switch and its legend of the three fills; the rules table —
//  every rule of the family in words, its selection and test
//  periods and its test trades, the portfolio last. The family
//  switch moves all of it; a fee switch moves the boxes, the
//  takeaway and the chart. One spinner while any table loads,
//  one error for any that fails, whose retry asks for all of
//  them again. The takeaway calls the edge gone only when the
//  real fill's CI does not sit above zero. Then the backend
//  contract matrix of the strategy tables.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, tableWith } from '../../../support/e/research';
import useResultTable from '@/hooks/useResultTable';
import StrategyVerdict from '@/systemPages/AdminPages/Edges/Calibration/StrategyVerdict/StrategyVerdict';


// The panel's title
const TITLE = 'Can it be exploited?';

// The takeaway of the up/down rules at a 1 % fee
const UPDOWN_1 = 'At the recorded price the portfolio shows +2.1% per trade, but filled at the real ask (~2 s) it is left with −0.3% [−1.2%, +0.7%] after a 1% fee — the edge is gone.';

// The fill assumptions as the matrix and the legend name them
const FILLS = ['Recorded price (VWAP up to the window + half the spread)', 'Real ask before the signal', 'Real ask after the signal (~2 s)'];







// -----------------------------------------------------------
// WithCells
// -----------------------------------------------------------
//
// The section with the page's strategy_cells table, read by
// the same hook the page reads it with.
//
// Used by:
//   - renderSection (below)
// -----------------------------------------------------------

function WithCells() {
  const cells = useResultTable('calibration', 'strategy_cells');
  return <StrategyVerdict cells={cells} />;
}







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section, once its tables are in.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderSection() {
  return renderPage(<WithCells />);
}







// -----------------------------------------------------------
// box
// -----------------------------------------------------------
//
// One of the three summary boxes by its caption — its caption,
// figure and line under it as one text.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function box(caption) {
  return screen.getByText(caption).parentElement;
}







// -----------------------------------------------------------
// matrixRows
// -----------------------------------------------------------
//
// The execution matrix as a user reads it: each fill
// assumption (the row's header) with its three fee cells.
//
// Used by:
//   - the matrix tests (below)
// -----------------------------------------------------------

function matrixRows() {
  const matrix = within(card(TITLE)).getAllByRole('table')[0];
  return within(matrix).getAllByRole('row').slice(1).map((row) => [
    within(row).getByRole('rowheader').textContent,
    ...within(row).getAllByRole('cell').map((cell) => cell.textContent),
  ]);
}







// -----------------------------------------------------------
// rulesTable
// -----------------------------------------------------------
//
// The rules table under its heading.
//
// Used by:
//   - the rules tests (below)
// -----------------------------------------------------------

function rulesTable() {
  return within(screen.getByRole('heading', { level: 3, name: 'Rules: selection vs test' }).parentElement).getByRole('table');
}







// -----------------------------------------------------------
// The verdict
// -----------------------------------------------------------

describe('StrategyVerdict — the verdict', () => {

  it('is the panel of the pre-registered rules tested out of sample with real costs', async () => {
    renderSection();

    expect(screen.getByRole('heading', { level: 2, name: TITLE })).toBeInTheDocument();
    expect(screen.getByText('Pre-registered rules tested out of sample, with realistic execution costs')).toBeInTheDocument();
    await screen.findByText(UPDOWN_1);
  });


  it('asks for the execution, test and equity tables', async () => {
    const calls = given.capture('get', '/edges/calibration/results/:name', ({ params }) => tableWith('calibration', params.name));
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(calls.map((call) => call.params.name).sort()).toEqual(['strategy_cells', 'strategy_equity_exec', 'strategy_execution', 'strategy_test']);
  });


  it('counts the strict scan\'s main-market cells that passed', async () => {
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(box('Strict test')).toHaveTextContent(/^Strict test0 of 5rule cells cleared the pre-set bar$/);
  });


  it('counts a kept main-market cell, leaving the exploratory families out', async () => {
    answerTable('calibration', 'strategy_cells', (rows) => rows.map((row) => (row.family === 'main' && row.qbin === 1 ? { ...row, keep: 'True' } : row)));
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(box('Strict test')).toHaveTextContent(/^Strict test1 of 5/);
  });


  it('sets the registered price\'s return against the real fill\'s at a 1 % fee', async () => {
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(box('Recorded price (fee 1%)')).toHaveTextContent(/^Recorded price \(fee 1%\)\+2\.1%mean return per trade out of sample$/);
    expect(box('Real fill (fee 1%)')).toHaveTextContent(/^Real fill \(fee 1%\)−0\.3%the ask actually traded within ~2 s of the signal$/);
  });


  it('says the edge is gone at the ask really traded', async () => {
    renderSection();

    expect(await screen.findByText(UPDOWN_1)).toBeInTheDocument();
  });


  it('shows "—" and no takeaway when the portfolio\'s rows are missing', async () => {
    answerTable('calibration', 'strategy_execution', (rows) => rows.filter((row) => row.rule !== 'portfolio'));
    renderSection();

    await screen.findByText('Strict test');
    expect(box('Recorded price (fee 1%)')).toHaveTextContent(/^Recorded price \(fee 1%\)—/);
    expect(box('Real fill (fee 1%)')).toHaveTextContent(/^Real fill \(fee 1%\)—/);
    expect(screen.queryByText(/^At the recorded price/)).toBeNull();
    expect(matrixRows().map((row) => row.slice(1))).toEqual([['—', '—', '—'], ['—', '—', '—'], ['—', '—', '—']]);
  });


  it('does not call the edge gone when the real fill\'s CI stays above zero', async () => {
    answerTable('calibration', 'strategy_execution', (rows) => rows.map((row) => (row.family === 'updown' && row.exec === 'next_ask' ? { ...row, mean_r: 0.02, lo: 0.011, hi: 0.029 } : row)));
    renderSection();

    const takeaway = await screen.findByText(/^At the recorded price the portfolio shows \+2\.1% per trade/);
    expect(takeaway).not.toHaveTextContent('the edge is gone');
    expect(takeaway).toHaveTextContent('At the recorded price the portfolio shows +2.1% per trade, but filled at the real ask (~2 s) it is left with +2.0% [+1.1%, +2.9%] after a 1% fee — the edge survives.');
  });
});







// -----------------------------------------------------------
// The execution matrix
// -----------------------------------------------------------

describe('StrategyVerdict — the execution matrix', () => {

  it('names the family over the matrix and says how its cells are tinted', async () => {
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(screen.getByRole('heading', { level: 3, name: 'Up/Down — "buy the late favorite": return per trade' })).toBeInTheDocument();
    expect(screen.getByText('Portfolio, test period, 95% CI; green — CI above 0, red — below 0.')).toBeInTheDocument();
  });


  it('heads the columns with the three fees', async () => {
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(headerTexts(within(card(TITLE)).getAllByRole('table')[0])).toEqual(['Execution', 'Fee 0%', 'Fee 1%', 'Fee 2%']);
  });


  it('fills each cell with the out-of-sample return, its CI and its trades, signed in text', async () => {
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(matrixRows()).toEqual([
      [FILLS[0], '+3.1%[+2.2%, +4.0%] · n 12,185', '+2.1%[+1.2%, +3.0%] · n 12,185', '+1.1%[+0.2%, +2.0%] · n 12,185'],
      [FILLS[1], '+0.6%[−0.3%, +1.6%] · n 12,124', '−0.4%[−1.3%, +0.6%] · n 12,124', '−1.4%[−2.3%, −0.4%] · n 12,124'],
      [FILLS[2], '+0.7%[−0.2%, +1.7%] · n 11,400', '−0.3%[−1.2%, +0.7%] · n 11,400', '−1.3%[−2.2%, −0.3%] · n 11,400'],
    ]);
  });


  it('reads only the portfolio\'s test sample — not the train sample or a single rule', async () => {
    answerTable('calibration', 'strategy_execution', (rows) => rows.filter((row) => row.sample === 'train' || row.rule !== 'portfolio'));
    renderSection();

    await screen.findByText('Strict test');
    expect(matrixRows().map((row) => row.slice(1))).toEqual([['—', '—', '—'], ['—', '—', '—'], ['—', '—', '—']]);
  });


  it('moves to the main-market rules on the family switch', async () => {
    const { user } = renderSection();
    await screen.findByText(UPDOWN_1);

    await user.click(screen.getByRole('button', { name: 'Main markets' }));

    expect(screen.getByRole('heading', { level: 3, name: 'Main markets — exploratory rules (t ≥ 2): return per trade' })).toBeInTheDocument();
    expect(matrixRows()).toEqual([
      [FILLS[0], '+4.8%[−0.7%, +10.2%] · n 1,678', '+3.8%[−1.7%, +9.2%] · n 1,678', '+2.8%[−2.7%, +8.2%] · n 1,678'],
      [FILLS[1], '+1.2%[−3.4%, +5.7%] · n 1,498', '+0.2%[−4.4%, +4.7%] · n 1,498', '−0.8%[−5.4%, +3.7%] · n 1,498'],
      [FILLS[2], '−0.1%[−5.4%, +5.2%] · n 794', '−1.1%[−6.4%, +4.2%] · n 794', '−2.1%[−7.4%, +3.2%] · n 794'],
    ]);
    expect(screen.getByText('At the recorded price the portfolio shows +3.8% per trade, but filled at the real ask (~2 s) it is left with −1.1% [−6.4%, +4.2%] after a 1% fee — the edge is gone.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Main markets' })).toHaveAttribute('aria-pressed', 'true');
  });
});







// -----------------------------------------------------------
// The cumulative result
// -----------------------------------------------------------

describe('StrategyVerdict — the cumulative result', () => {

  it('charts $1 per trade at the chosen fee, one line per fill assumption', async () => {
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(within(card('Cumulative return')).getByText('$1 per trade, fee 1% · test period')).toBeInTheDocument();
    expect(within(card('Cumulative return')).getAllByRole('listitem').map((item) => item.textContent)).toEqual(FILLS);
    expect(within(card('Cumulative return')).getByRole('button', { name: '1%' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('moves the boxes, the takeaway and the chart to another fee', async () => {
    const { user } = renderSection();
    await screen.findByText(UPDOWN_1);

    await user.click(within(card('Cumulative return')).getByRole('button', { name: '2%' }));

    expect(box('Recorded price (fee 2%)')).toHaveTextContent('+1.1%');
    expect(box('Real fill (fee 2%)')).toHaveTextContent('−1.3%');
    expect(screen.getByText('At the recorded price the portfolio shows +1.1% per trade, but filled at the real ask (~2 s) it is left with −1.3% [−2.2%, −0.3%] after a 2% fee — the edge is gone.')).toBeInTheDocument();
    expect(within(card('Cumulative return')).getByText('$1 per trade, fee 2% · test period')).toBeInTheDocument();
  });


  it('says there is no curve at a fee the study did not chart, keeping the fee switch', async () => {
    const { user } = renderSection();
    await screen.findByText(UPDOWN_1);

    await user.click(within(card('Cumulative return')).getByRole('button', { name: '2%' }));

    expect(within(card('Cumulative return')).getByText('No data')).toBeInTheDocument();
    await user.click(within(card('Cumulative return')).getByRole('button', { name: '0%' }));
    expect(within(card('Cumulative return')).queryByText('No data')).toBeNull();
    expect(within(card('Cumulative return')).getAllByRole('listitem')).toHaveLength(3);
  });


  it('says there is no curve for a family the study did not chart at this fee', async () => {
    answerTable('calibration', 'strategy_equity_exec', (rows) => rows.filter((row) => row.family === 'updown'));
    const { user } = renderSection();
    await screen.findByText(UPDOWN_1);

    await user.click(screen.getByRole('button', { name: 'Main markets' }));

    expect(within(card('Cumulative return')).getByText('No data')).toBeInTheDocument();
  });


  it('keeps the chosen fee when it is pressed again', async () => {
    const { user } = renderSection();
    await screen.findByText(UPDOWN_1);

    await user.click(within(card('Cumulative return')).getByRole('button', { name: '1%' }));

    expect(within(card('Cumulative return')).getByRole('button', { name: '1%' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText(UPDOWN_1)).toBeInTheDocument();
  });


  it('spins in its own card while only the equity is on its way', async () => {
    given.hang('get', '/edges/calibration/results/strategy_equity_exec');
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(within(card('Cumulative return')).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed equity table as an error in its own card, the rest of the verdict standing', async () => {
    given.error('get', '/edges/calibration/results/strategy_equity_exec', 'internal server error', 500);
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(await within(card('Cumulative return')).findByText(SAYS.server)).toBeInTheDocument();
    expect(box('Strict test')).toHaveTextContent('0 of 5');
  });
});







// -----------------------------------------------------------
// The rules
// -----------------------------------------------------------

describe('StrategyVerdict — the rules', () => {

  it('lists every rule in words with its selection and test periods, the portfolio last', async () => {
    renderSection();
    await screen.findByText(UPDOWN_1);

    const table = rulesTable();
    expect(headerTexts(table)).toEqual(['Rule', 'Selection period', 'Test (out of sample)', 'Test trades']);
    expect(bodyRows(table)).toEqual([
      ['Up/Down · 15 min · W10 · buy outcome 2 at 60–90¢', '+6.2% [+4.9%, +7.4%]', '+1.6% [+0.2%, +3.1%]', '4,941'],
      ['Up/Down · 1 h · W10 · buy outcome 1 at 70–95¢', '+5.2% [+4.0%, +6.4%]', '+3.2% [+1.2%, +5.2%]', '1,264'],
      ['All together (portfolio)', '+5.2% [+4.5%, +5.9%]', '+2.1% [+1.2%, +3.0%]', '12,185'],
    ]);
  });


  it('keeps the study\'s own wording of a rule in its tooltip', async () => {
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(within(rulesTable()).getByText('Up/Down · 15 min · W10 · buy outcome 2 at 60–90¢')).toHaveAttribute('title', 'updown_15m W10 buy token2 q∈[0.60,0.90)');
  });


  it('words the main-market rules after the family switch', async () => {
    const { user } = renderSection();
    await screen.findByText(UPDOWN_1);

    await user.click(screen.getByRole('button', { name: 'Main markets' }));

    expect(bodyRows(rulesTable())).toEqual([
      ['Politics · E−24 h · buy outcome 2 at 20–30¢', '+37.6% [+8.5%, +66.7%]', '+50.2% [+2.4%, +97.9%]', '154'],
      ['Sports · E−7 d · buy outcome 2 at 70–80¢', '+5.5% [+0.6%, +10.3%]', '−0.9% [−3.9%, +2.0%]', '1,524'],
      ['All together (portfolio)', '+15.0% [+5.7%, +24.3%]', '+3.8% [−1.7%, +9.2%]', '1,678'],
    ]);
  });


  it('shows a rule in another shape as the study wrote it', async () => {
    answerTable('calibration', 'strategy_test', (rows) => rows.map((row) => (row.rule === 2 ? { ...row, desc: 'updown_1h late favorite, any token' } : row)));
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(bodyRows(rulesTable())[1][0]).toBe('updown_1h late favorite, any token');
  });


  it('writes a period a rule lacks as "—"', async () => {
    answerTable('calibration', 'strategy_test', (rows) => rows.filter((row) => !(row.rule === 2 && row.sample === 'test')));
    renderSection();
    await screen.findByText(UPDOWN_1);

    expect(bodyRows(rulesTable())[1]).toEqual(['Up/Down · 1 h · W10 · buy outcome 1 at 70–95¢', '+5.2% [+4.0%, +6.4%]', '—', '—']);
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------

describe('StrategyVerdict — loading and failures', () => {

  it('spins while any of its tables is on its way', async () => {
    given.hang('get', '/edges/calibration/results/strategy_test');
    renderSection();

    await settle(200);
    expect(within(card(TITLE)).getAllByRole('progressbar').length).toBeGreaterThan(0);
    expect(screen.queryByText('Strict test')).toBeNull();
  });


  it('shows one red error for a failed table and asks for every table again on retry', async () => {
    // the capture first: the handler added last answers first,
    // so the failing sequence still answers the execution table
    const calls = given.capture('get', '/edges/calibration/results/:name', ({ params }) => tableWith('calibration', params.name));
    given.sequence('get', '/edges/calibration/results/strategy_execution', [{ status: 500, body: { error: 'internal server error' } }, { body: tableWith('calibration', 'strategy_execution') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(screen.getAllByText(SAYS.server)).toHaveLength(1);
    const before = calls.length;
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(UPDOWN_1)).toBeInTheDocument();
    await waitFor(() => expect(calls.map((call) => call.params.name).slice(before).sort()).toEqual(['strategy_cells', 'strategy_test']));
  });


  it('shows the page\'s failed cells table as the panel\'s error', async () => {
    given.error('get', '/edges/calibration/results/strategy_cells', 'no result table calibration/strategy_cells', 404);
    renderSection();

    await expectQueryError({ summary: SAYS.notFound, detail: 'no result table calibration/strategy_cells' });
    expect(screen.queryByText('Strict test')).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The strategy tables, all failing the same way at once (the
// execution table's body for every answer): a failure is the
// panel's one red QueryError, the loading state its spinner,
// the data the takeaway.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/calibration/results/:name',
  fixture: tableWith('calibration', 'strategy_execution'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: TITLE }),
  loaded: async () => { expect(await screen.findByText(UPDOWN_1)).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  loading: () => within(card(TITLE)).getAllByRole('progressbar').length > 0,
});
