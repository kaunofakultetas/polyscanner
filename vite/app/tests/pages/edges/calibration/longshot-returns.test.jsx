// -----------------------------------------------------------
//  [*] Tests — Calibration › LongshotReturns ("Return by
//  purchase price")
//
//  The favorite–longshot bias in money, from the study's
//  flb_returns table (GET /edges/calibration/results/
//  flb_returns) for the page's selection and a market subset:
//  the card's subtitle; the takeaway quoting the 5–10¢ bin of
//  both outcomes and the best favorite bin (≥ 80¢), or
//  nothing without them; the "All" / "Binary" /
//  "Neg-risk" subset switch; the legend of the two outcomes;
//  the table view with one row per price bin in price order —
//  each outcome's return per $1 with its CI (whole percent,
//  signed, the CI unclipped where the chart clips it) and its
//  sample, a missing outcome as dashes; the empty state for a
//  moment the study did not compute; the spinner, the error
//  and its retry; and the backend contract matrix of the
//  table.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, showTable, tableWith } from '../../../support/e/research';
import LongshotReturns from '@/systemPages/AdminPages/Edges/Calibration/LongshotReturns/LongshotReturns';


// The page's headline selection
const HEADLINE = { scope: 'all_ex_updown', anchor: 'E24h', src: 'pit' };

// The card's title
const TITLE = 'Return by purchase price';

// The takeaway over all markets of the headline selection
const ALL_MARKETS = 'Longshots (5–10¢) return −21% (outcome 1) and −35% (outcome 2) on every $1, favorites (≥ 80¢) up to +4% — before fees and spread.';







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section for a selection — the headline one unless the
// test names another.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderSection(filters = HEADLINE) {
  return renderPage(<LongshotReturns filters={filters} />);
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------

describe('LongshotReturns — the card', () => {

  it('names the bias and the selection it measures', async () => {
    renderSection();

    expect(within(card(TITLE)).getByText('Favorite–longshot bias · All markets (without Up/Down) · E−24 h · pit price')).toBeInTheDocument();
    await screen.findByText(ALL_MARKETS);
  });


  it('asks for the study\'s returns table', async () => {
    const calls = given.capture('get', '/edges/:study/results/flb_returns', tableWith('calibration', 'flb_returns'));
    renderSection();
    await screen.findByText(ALL_MARKETS);

    expect(calls.map((call) => call.params.study)).toEqual(['calibration']);
  });


  it('quotes the 5–10¢ longshots of both outcomes and the best favorite bin', async () => {
    renderSection();

    expect(await screen.findByText(ALL_MARKETS)).toBeInTheDocument();
  });


  it('names the two outcomes in the legend', async () => {
    renderSection();
    await screen.findByText(ALL_MARKETS);

    const legend = within(card(TITLE)).getAllByRole('listitem').map((item) => item.textContent);
    expect(legend).toEqual(['Outcome 1 (answer1)', 'Outcome 2 (answer2)']);
  });


  it('says the returns are before fees and spread, the whiskers clipped at −100 % and +75 %', async () => {
    renderSection();
    await screen.findByText(ALL_MARKETS);

    expect(within(card(TITLE)).getByText(/^Return = win \/ price − 1 per \$1, before fees and spread; the whiskers are 95% confidence intervals \(clipped at −100% and \+75%/)).toBeInTheDocument();
  });


  it('says nothing without the 5–10¢ bin', async () => {
    answerTable('calibration', 'flb_returns', (rows) => rows.filter((row) => row.qbin_label !== '0.05-0.10'));
    renderSection();

    await within(card(TITLE)).findByRole('button', { name: 'Table' });
    expect(screen.queryByText(/^Longshots/)).toBeNull();
  });


  it('says nothing without a favorite bin', async () => {
    answerTable('calibration', 'flb_returns', (rows) => rows.filter((row) => Number(row.qbin_label.split('-')[0]) < 0.8));
    renderSection();

    await within(card(TITLE)).findByRole('button', { name: 'Table' });
    expect(screen.queryByText(/^Longshots/)).toBeNull();
  });


  it('says the study did not compute a moment it has no returns for, and offers no table', async () => {
    renderSection({ ...HEADLINE, anchor: 'T1h' });

    expect(await within(card(TITLE)).findByText('No returns for this selection')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('Returns were computed for the moments E−24 h, T−24 h, T−7 d, L50 and the Up/Down W20, W50 — choose one of them.')).toBeInTheDocument();
    expect(within(card(TITLE)).queryByRole('button', { name: 'Table' })).toBeNull();
  });


  it('spins while the returns are on their way', async () => {
    given.hang('get', '/edges/:study/results/flb_returns');
    renderSection();

    await settle(100);
    expect(within(card(TITLE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows failed returns as the red error, and recovers on retry', async () => {
    given.sequence('get', '/edges/:study/results/flb_returns', [{ html: '<html><body>502</body></html>' }, { body: tableWith('calibration', 'flb_returns') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.unreachable, detail: null });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(ALL_MARKETS)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The market subset
// -----------------------------------------------------------

describe('LongshotReturns — the market subset', () => {

  it('starts on all markets', async () => {
    renderSection();
    await screen.findByText(ALL_MARKETS);

    expect(within(card(TITLE)).getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('narrows to binary markets — their own bins and takeaway', async () => {
    const { user } = renderSection();
    await screen.findByText(ALL_MARKETS);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Binary' }));

    expect(await screen.findByText('Longshots (5–10¢) return −23% (outcome 1) and −48% (outcome 2) on every $1, favorites (≥ 80¢) up to +6% — before fees and spread.')).toBeInTheDocument();
    const table = await showTable(user, TITLE);
    expect(bodyRows(table)).toEqual([
      ['5–10¢', '−23% [−52%, +6%]', '454', '−48% [−75%, −21%]', '362'],
      ['80–85¢', '−1% [−7%, +4%]', '301', '+6% [+2%, +10%]', '366'],
    ]);
  });


  it('says neg-risk markets have no returns in this selection', async () => {
    const { user } = renderSection();
    await screen.findByText(ALL_MARKETS);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Neg-risk' }));

    expect(await within(card(TITLE)).findByText('No returns for this selection')).toBeInTheDocument();
    expect(screen.queryByText(/^Longshots/)).toBeNull();
  });


  it('stays on the chosen subset when it is pressed again', async () => {
    const { user } = renderSection();
    await screen.findByText(ALL_MARKETS);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'All' }));

    expect(within(card(TITLE)).getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText(ALL_MARKETS)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The table view
// -----------------------------------------------------------

describe('LongshotReturns — the table view', () => {

  it('lists each price bin in price order with both outcomes\' returns, CIs and samples', async () => {
    const { user } = renderSection();
    await screen.findByText(ALL_MARKETS);

    const table = await showTable(user, TITLE);

    expect(headerTexts(table)).toEqual(['Price', 'Outcome 1', 'n', 'Outcome 2', 'n']);
    expect(bodyRows(table)).toEqual([
      ['1–2¢', '−24% [−63%, +14%]', '1,294', '−75% [−124%, −27%]', '263'],
      ['5–10¢', '−21% [−36%, −7%]', '1,873', '−35% [−61%, −8%]', '475'],
      ['50–55¢', '−5% [−11%, +1%]', '925', '−1% [−7%, +5%]', '1,055'],
      ['80–85¢', '−2% [−6%, +3%]', '428', '+4% [+1%, +6%]', '1,331'],
      ['90–95¢', '+3% [+1%, +5%]', '475', '+2% [0%, +3%]', '1,873'],
    ]);
  });


  it('writes an outcome the bin lacks as dashes', async () => {
    answerTable('calibration', 'flb_returns', (rows) => rows.filter((row) => !(row.token === 2 && row.qbin_label === '0.50-0.55')));
    const { user } = renderSection();
    await screen.findByText(ALL_MARKETS);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)[2]).toEqual(['50–55¢', '−5% [−11%, +1%]', '925', '— [—, —]', '—']);
  });


  it('keeps only the selection\'s rows — another price construction is not mixed in', async () => {
    answerTable('calibration', 'flb_returns', (rows) => [...rows, { ...rows[1], src: 'any', ret: 0.5, n: 9 }]);
    const { user } = renderSection();
    await screen.findByText(ALL_MARKETS);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)[1]).toEqual(['5–10¢', '−21% [−36%, −7%]', '1,873', '−35% [−61%, −8%]', '475']);
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The returns table under every answer it can get: a failure
// is the red QueryError in the card, the loading state its
// spinner, the data the takeaway.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/calibration/results/flb_returns',
  fixture: tableWith('calibration', 'flb_returns'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: TITLE }),
  loaded: async () => { expect(await screen.findByText(ALL_MARKETS)).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  loading: () => within(card(TITLE)).getByRole('progressbar'),
});
