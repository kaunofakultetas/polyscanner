// -----------------------------------------------------------
//  [*] Tests — Calibration › ReliabilitySection ("Calibration
//  curve")
//
//  The reliability diagram of the page's selection, from the
//  study's calib_curve table (GET /edges/calibration/results/
//  calib_curve): the card titled by the scope, moment and
//  price it shows; the takeaway read from the matching
//  calib_scores row — the ECE, the slope b with its CI and
//  what it means (calibrated when the CI holds 1, too timid
//  above, over-confident below) — only when the curve has
//  points; the "Curve" / "Gap" switch between the
//  diagram and the gap per bin; the table view with every bin
//  in price order (cents, markets, mean price, realized
//  frequency with its CI, the signed gap in pp); the empty
//  state for a selection the study did not compute; the
//  spinner, the error and its retry; and the backend contract
//  matrix of the curve's table. A scores row without its
//  slope gives no takeaway. The card's two switches carry
//  names of their own.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectNoCrash, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, showTable, tableWith } from '../../../support/e/research';
import useResultTable from '@/hooks/useResultTable';
import ReliabilitySection from '@/systemPages/AdminPages/Edges/Calibration/ReliabilitySection/ReliabilitySection';


// The selection the study's four fixture bins belong to
const T1H_ANY = { scope: 'all_ex_updown', anchor: 'T1h', src: 'any' };

// The page's headline selection — no bins in the fixture
const HEADLINE = { scope: 'all_ex_updown', anchor: 'E24h', src: 'pit' };

// The card's title
const TITLE = 'Calibration curve';

// What the takeaway says of the pooled set at T−1 h, any price
const TIMID = 'ECE 1.5 pp, slope b = 1.10 [1.09–1.11], 385,545 markets: prices are too timid — favorites win more often than the price implies (the favorite–longshot bias).';







// -----------------------------------------------------------
// Reliability
// -----------------------------------------------------------
//
// The section with the page's calib_scores table, read by the
// same hook the page reads it with.
//
// Used by:
//   - renderSection (below)
// -----------------------------------------------------------

function Reliability({ filters }) {
  const scores = useResultTable('calibration', 'calib_scores');
  return <ReliabilitySection filters={filters} scores={scores} />;
}







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section for a selection — the one the fixture's bins
// belong to unless the test names another.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderSection(filters = T1H_ANY) {
  return renderPage(<Reliability filters={filters} />);
}







// -----------------------------------------------------------
// curveAt
// -----------------------------------------------------------
//
// Makes the double's four bins belong to another selection —
// the study's curve for that scope, moment and price.
//
// Used by:
//   - the takeaway tests (below)
// -----------------------------------------------------------

function curveAt(filters) {
  answerTable('calibration', 'calib_curve', (rows) => rows.map((row) => ({ ...row, ...filters })));
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------

describe('ReliabilitySection — the card', () => {

  it('names the scope, the moment and the price it shows', async () => {
    renderSection();

    expect(within(card(TITLE)).getByText('All markets (without Up/Down) · T−1 h · any price')).toBeInTheDocument();
    await screen.findByText(TIMID);
  });


  it('asks for the study\'s calibration curve', async () => {
    const calls = given.capture('get', '/edges/:study/results/calib_curve', tableWith('calibration', 'calib_curve'));
    renderSection();
    await screen.findByText(TIMID);

    expect(calls.map((call) => call.params.study)).toEqual(['calibration']);
  });


  it('explains the points and whiskers under the chart', async () => {
    renderSection();
    await screen.findByText(TIMID);

    expect(within(card(TITLE)).getByText(/^Each point is a price bin: its mean price and how often outcome 1 actually won; the whiskers are 95% confidence intervals, clustered by event\. The diagonal is perfect calibration\.$/)).toBeInTheDocument();
  });


  it('says the study did not compute a selection without bins, and offers no table', async () => {
    renderSection(HEADLINE);

    expect(await within(card(TITLE)).findByText('No data for this selection')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('The study did not compute this moment and price construction for this market group — choose another (e.g. E−24 h and pit).')).toBeInTheDocument();
    expect(within(card(TITLE)).queryByRole('button', { name: 'Table' })).toBeNull();
    expect(screen.queryByText(/^ECE /)).toBeNull();
  });


  it('spins while the curve is on its way', async () => {
    given.hang('get', '/edges/:study/results/calib_curve');
    renderSection();

    await settle(100);
    expect(within(card(TITLE)).getByRole('progressbar')).toBeInTheDocument();
    expect(screen.queryByText(/^ECE /)).toBeNull();
  });


  it('shows a failed curve as the red error, and recovers on retry', async () => {
    given.sequence('get', '/edges/:study/results/calib_curve', [{ status: 503, body: { error: 'the query took too long — narrow the time window or the filters' } }, { body: tableWith('calibration', 'calib_curve') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.timeout, detail: 'the query took too long — narrow the time window or the filters' });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(TIMID)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The takeaway
// -----------------------------------------------------------

describe('ReliabilitySection — the takeaway', () => {

  it('reads a slope whose CI sits above 1 as prices too timid — the favorite–longshot bias', async () => {
    renderSection();

    expect(await screen.findByText(TIMID)).toBeInTheDocument();
  });


  it('reads a slope whose CI holds 1 as calibrated', async () => {
    curveAt({ anchor: 'E3d', src: 'pit' });
    renderSection({ scope: 'all_ex_updown', anchor: 'E3d', src: 'pit' });

    expect(await screen.findByText('ECE 1.2 pp, slope b = 1.00 [0.95–1.05], 8,191 markets: prices are calibrated — the slope\'s interval includes 1.')).toBeInTheDocument();
  });


  it('reads a slope whose CI sits below 1 as over-confident prices', async () => {
    curveAt({ anchor: 'E24h', src: 'any' });
    renderSection({ scope: 'all_ex_updown', anchor: 'E24h', src: 'any' });

    expect(await screen.findByText('ECE 0.9 pp, slope b = 0.90 [0.89–0.92], 153,850 markets: prices are over-confident — typical of stale or one-sided prices.')).toBeInTheDocument();
  });


  it('says nothing when the study has no scores for the selection', async () => {
    curveAt({ scope: 'culture' });
    renderSection({ scope: 'culture', anchor: 'T1h', src: 'any' });

    await within(card(TITLE)).findByRole('button', { name: 'Table' });
    expect(screen.queryByText(/^ECE /)).toBeNull();
  });


  it('waits for the curve before reading the scores', async () => {
    given.hang('get', '/edges/:study/results/calib_curve');
    renderSection();

    await settle(300);
    expect(screen.queryByText(TIMID)).toBeNull();
  });


  it('reads a scores row without its slope (empty CSV cells) as no reading', async () => {
    answerTable('calibration', 'calib_scores', (rows) => rows.map((row) => ({ ...row, slope: null, slope_lo: null, slope_hi: null })));
    renderSection();

    // the curve in, or the page crashed on it
    await waitFor(() => expect(screen.queryByTestId('render-crashed') ?? screen.queryByRole('button', { name: 'Table' })).toBeTruthy());
    await settle();
    expectNoCrash();
    expect(screen.queryByText(/^ECE /)).toBeNull();
  });
});







// -----------------------------------------------------------
// The two views
// -----------------------------------------------------------

describe('ReliabilitySection — the curve and the gap', () => {

  it('starts on the reliability curve', async () => {
    renderSection();
    await screen.findByText(TIMID);

    expect(within(card(TITLE)).getByRole('button', { name: 'Curve' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(card(TITLE)).getByRole('button', { name: 'Gap' })).toHaveAttribute('aria-pressed', 'false');
  });


  it('switches to the gap per bin and back', async () => {
    const { user } = renderSection();
    await screen.findByText(TIMID);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Gap' }));
    expect(within(card(TITLE)).getByRole('button', { name: 'Gap' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText(TIMID)).toBeInTheDocument();

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Curve' }));
    expect(within(card(TITLE)).getByRole('button', { name: 'Curve' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('names its curve / gap switch apart from the card\'s chart / table switch', async () => {
    renderSection();
    await screen.findByText(TIMID);

    expect(within(card(TITLE)).getAllByRole('group', { name: 'View' })).toHaveLength(1);
    expect(within(card(TITLE)).getAllByRole('group', { name: 'Chart or table' })).toHaveLength(1);
  });


  it('stays on the chosen view when it is pressed again', async () => {
    const { user } = renderSection();
    await screen.findByText(TIMID);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Curve' }));

    expect(within(card(TITLE)).getByRole('button', { name: 'Curve' })).toHaveAttribute('aria-pressed', 'true');
  });
});







// -----------------------------------------------------------
// The table view
// -----------------------------------------------------------

describe('ReliabilitySection — the table view', () => {

  it('lists every bin with its markets, mean price, realized frequency with CI and gap', async () => {
    const { user } = renderSection();
    await screen.findByText(TIMID);

    const table = await showTable(user, TITLE);

    expect(headerTexts(table)).toEqual(['Price bin', 'Markets', 'Mean price', 'Realized frequency', '95% CI', 'Gap']);
    expect(bodyRows(table)).toEqual([
      ['0–1¢', '149,126', '0.3%', '0.1%', '0.1% – 0.2%', '−0.1 pp'],
      ['1–2¢', '19,619', '1.5%', '1.1%', '0.9% – 1.2%', '−0.4 pp'],
      ['50–51¢', '2,210', '50.4%', '49.7%', '47.1% – 52.3%', '−0.7 pp'],
      ['99–100¢', '151,002', '99.7%', '99.8%', '99.8% – 99.9%', '+0.1 pp'],
    ]);
  });


  it('orders the bins by price whatever order the table sends them in', async () => {
    answerTable('calibration', 'calib_curve', (rows) => [...rows].reverse());
    const { user } = renderSection();
    await screen.findByText(TIMID);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table).map((row) => row[0])).toEqual(['0–1¢', '1–2¢', '50–51¢', '99–100¢']);
  });


  it('keeps only the selection\'s bins', async () => {
    answerTable('calibration', 'calib_curve', (rows) => [...rows, { ...rows[0], src: 'pit', n: 1 }, { ...rows[1], scope: 'sports', n: 2 }]);
    const { user } = renderSection();
    await screen.findByText(TIMID);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)).toHaveLength(4);
    expect(bodyRows(table).map((row) => row[1])).not.toContain('1');
  });


  it('writes a bin without its CI as dashes', async () => {
    answerTable('calibration', 'calib_curve', (rows) => rows.map((row, i) => (i === 2 ? { ...row, y_lo: null, y_hi: null } : row)));
    const { user } = renderSection();
    await screen.findByText(TIMID);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)[2][4]).toBe('— – —');
  });


  it('goes back to the chart on "Chart"', async () => {
    const { user } = renderSection();
    await screen.findByText(TIMID);
    await showTable(user, TITLE);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'Chart' }));

    await waitFor(() => expect(within(card(TITLE)).queryByRole('table')).toBeNull());
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The curve's table under every answer it can get: a failure
// is the red QueryError in the card, the loading state its
// spinner, the data the takeaway above the chart.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/calibration/results/calib_curve',
  fixture: tableWith('calibration', 'calib_curve'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: TITLE }),
  loaded: async () => { expect(await screen.findByText(TIMID)).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  loading: () => within(card(TITLE)).getByRole('progressbar'),
});
