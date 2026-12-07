// -----------------------------------------------------------
//  [*] Tests — Calibration › CalibrationTrend ("Is the bias
//  fading?")
//
//  Is the bias being arbitraged away? The slope b per quarter
//  from the study's trend table, every scope of the selected
//  scope's family (the pooled set and the categories, or the
//  up/down windows) at the page's moment and price, quarters
//  under 50 markets left out: the legend names each line in
//  its color — fixed by the scope's place in the family, so a
//  line keeps its color whatever else is shown; the table
//  view lists the quarters with every line's slope ("—" for a
//  quarter a scope lacks); the takeaway reads the summary_trend
//  fit of the selected scope (the first one shown when the
//  selected scope has no trend) — its change per year, z and
//  quarters, and whether that is a significant rise, fall or
//  no change; the note names the scope the band belongs to;
//  an empty selection, the spinner, the error and its retry;
//  a failed fit only drops the takeaway, and so does a fit
//  the study could not estimate (two quarters, empty cells).
//  Then the backend contract matrix of the trend table.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectNoCrash, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, refuseTable, showTable, tableWith } from '../../../support/e/research';
import { SERIES_COLORS } from '@/components/Charts/chartTheme';
import CalibrationTrend from '@/systemPages/AdminPages/Edges/Calibration/CalibrationTrend/CalibrationTrend';


// The page's headline selection
const HEADLINE = { scope: 'all_ex_updown', anchor: 'E24h', src: 'pit' };

// The card's title
const TITLE = 'Is the bias fading?';

// The takeaway of the pooled set at the headline selection
const POOLED = 'All markets (without Up/Down): the slope changes by +0.030 per year (z = 0.8, 8 quarters) — no significant change: the bias is neither fading nor growing.';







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
  return renderPage(<CalibrationTrend filters={filters} />);
}







// -----------------------------------------------------------
// legend
// -----------------------------------------------------------
//
// The chart's legend as a user reads it: each line's name and
// the color of its key (the swatch's inline background, in
// the rgb() form the browser reports).
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function legend() {
  return within(card(TITLE)).getAllByRole('listitem').map((item) => [item.textContent, item.querySelector('span').style.backgroundColor]);
}







// -----------------------------------------------------------
// rgb
// -----------------------------------------------------------
//
// A palette color written the way the browser reports a
// background.
//
// Used by:
//   - the legend tests (below)
// -----------------------------------------------------------

function rgb(hex) {
  const [r, g, b] = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16));
  return `rgb(${r}, ${g}, ${b})`;
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------

describe('CalibrationTrend — the card', () => {

  it('names the slope per quarter at the moment and price', async () => {
    renderSection();

    expect(within(card(TITLE)).getByText('Slope b by quarter · E−24 h · pit price')).toBeInTheDocument();
    await screen.findByText(POOLED);
  });


  it('asks for the trend and its fitted summary', async () => {
    const calls = given.capture('get', '/edges/calibration/results/:name', ({ params }) => tableWith('calibration', params.name));
    renderSection();
    await screen.findByText(POOLED);

    expect(calls.map((call) => call.params.name).sort()).toEqual(['summary_trend', 'trend']);
  });


  it('names the band\'s scope and the 50-market floor in the note', async () => {
    renderSection();
    await screen.findByText(POOLED);

    expect(within(card(TITLE)).getByText('The band is the 95% confidence interval of the selected group (All markets (without Up/Down)); b = 1 is perfect calibration. Quarters with fewer than 50 markets are left out.')).toBeInTheDocument();
  });


  it('says the study computed no trend for a moment without one, and offers no table', async () => {
    renderSection({ ...HEADLINE, anchor: 'T1h' });

    expect(await within(card(TITLE)).findByText('No trend for this selection')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('The trend was computed for the moments E−24 h, T−24 h, T−7 d, L50 and the Up/Down W20, W50.')).toBeInTheDocument();
    expect(within(card(TITLE)).queryByRole('button', { name: 'Table' })).toBeNull();
  });


  it('spins while the trend is on its way', async () => {
    given.hang('get', '/edges/calibration/results/trend');
    renderSection();

    await settle(100);
    expect(within(card(TITLE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed trend as the red error, and recovers on retry', async () => {
    given.sequence('get', '/edges/calibration/results/trend', [{ status: 500, body: { error: 'internal server error' } }, { body: tableWith('calibration', 'trend') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(POOLED)).toBeInTheDocument();
  });


  it('only drops the takeaway when the fitted summary fails', async () => {
    refuseTable('calibration', 'summary_trend');
    renderSection();

    await within(card(TITLE)).findByRole('button', { name: 'Table' });
    await settle(100);
    expect(screen.queryByText(POOLED)).toBeNull();
    expect(within(card(TITLE)).queryByText(SAYS.notFound)).toBeNull();
  });
});







// -----------------------------------------------------------
// The lines
// -----------------------------------------------------------

describe('CalibrationTrend — the lines', () => {

  it('draws every scope of the family the study has quarters for, each in its own color', async () => {
    renderSection();
    await screen.findByText(POOLED);

    expect(legend()).toEqual([
      ['All markets (without Up/Down)', rgb(SERIES_COLORS[0])],
      ['Politics', rgb(SERIES_COLORS[1])],
      ['Sports', rgb(SERIES_COLORS[2])],
    ]);
  });


  it('keeps a scope\'s color when another line drops out', async () => {
    answerTable('calibration', 'trend', (rows) => rows.filter((row) => row.scope !== 'politics'));
    renderSection();
    await screen.findByText(POOLED);

    expect(legend()).toEqual([
      ['All markets (without Up/Down)', rgb(SERIES_COLORS[0])],
      ['Sports', rgb(SERIES_COLORS[2])],
    ]);
  });


  it('draws the up/down windows for an up/down scope', async () => {
    renderSection({ scope: 'updown_15m', anchor: 'W20', src: 'pit' });
    await screen.findByText(/^Up\/Down · 15 min: the slope changes by/);

    expect(legend()).toEqual([
      ['Up/Down · 5 min', rgb(SERIES_COLORS[0])],
      ['Up/Down · 15 min', rgb(SERIES_COLORS[1])],
    ]);
  });


  it('lists the quarters with every line\'s slope, "—" where a scope lacks one or had under 50 markets', async () => {
    const { user } = renderSection();
    await screen.findByText(POOLED);

    const table = await showTable(user, TITLE);

    expect(headerTexts(table)).toEqual(['Quarter', 'All markets (without Up/Down)', 'Politics', 'Sports']);
    expect(bodyRows(table)).toEqual([
      ['2025Q2', '1.01', '0.89', '—'],
      ['2025Q3', '1.10', '—', '—'],
      ['2025Q4', '1.03', '—', '0.91'],
      ['2026Q1', '1.04', '0.93', '1.07'],
      ['2026Q2', '—', '—', '1.05'],
    ]);
  });


  it('leaves out a quarter no scope has 50 markets in', async () => {
    answerTable('calibration', 'trend', (rows) => rows.map((row) => (row.quarter === '2026Q2' ? { ...row, n: 49 } : row)));
    const { user } = renderSection();
    await screen.findByText(POOLED);

    const table = await showTable(user, TITLE);

    expect(bodyRows(table).map((row) => row[0])).toEqual(['2025Q2', '2025Q3', '2025Q4', '2026Q1']);
  });
});







// -----------------------------------------------------------
// The takeaway
// -----------------------------------------------------------

describe('CalibrationTrend — the takeaway', () => {

  it('reads the selected scope\'s fit as no significant change when |z| is under 2', async () => {
    renderSection();

    expect(await screen.findByText(POOLED)).toBeInTheDocument();
  });


  it('reads the fit of the selected category', async () => {
    renderSection({ ...HEADLINE, scope: 'sports' });

    expect(await screen.findByText('Sports: the slope changes by +0.138 per year (z = 1.2, 5 quarters) — no significant change: the bias is neither fading nor growing.')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText(/^The band is the 95% confidence interval of the selected group \(Sports\);/)).toBeInTheDocument();
  });


  it('reads a significant fall', async () => {
    renderSection({ scope: 'updown_15m', anchor: 'W20', src: 'pit' });

    expect(await screen.findByText('Up/Down · 15 min: the slope changes by −0.345 per year (z = -6.3, 4 quarters) — the slope is falling significantly.')).toBeInTheDocument();
  });


  it('reads a significant rise — prices getting more timid', async () => {
    answerTable('calibration', 'summary_trend', (rows) => rows.map((row) => (row.scope === 'all_ex_updown' && row.stat === 'slope' ? { ...row, trend_per_year: 0.081, z: 2.4 } : row)));
    renderSection();

    expect(await screen.findByText('All markets (without Up/Down): the slope changes by +0.081 per year (z = 2.4, 8 quarters) — the slope is rising significantly: prices are getting more timid.')).toBeInTheDocument();
  });


  it('falls back to the first scope shown when the selected one has no trend', async () => {
    renderSection({ ...HEADLINE, scope: 'economics' });

    expect(await screen.findByText(POOLED)).toBeInTheDocument();
    expect(within(card(TITLE)).getByText(/^The band is the 95% confidence interval of the selected group \(All markets \(without Up\/Down\)\);/)).toBeInTheDocument();
  });


  it('reads only the slope\'s fit — not the longshot one beside it', async () => {
    answerTable('calibration', 'summary_trend', (rows) => rows.filter((row) => !(row.scope === 'all_ex_updown' && row.stat === 'slope')));
    renderSection();

    await within(card(TITLE)).findByRole('button', { name: 'Table' });
    await settle(100);
    expect(screen.queryByText(/the slope changes by/)).toBeNull();
  });


  it('reads a fit the study could not estimate (two quarters, a null z — real summary_trend rows, e.g. updown_5m W20) as no trend', async () => {
    renderSection({ scope: 'updown_5m', anchor: 'W20', src: 'pit' });

    // the trend in, or the page crashed on it
    await waitFor(() => expect(screen.queryByTestId('render-crashed') ?? screen.queryByRole('button', { name: 'Table' })).toBeTruthy());
    await settle();
    expectNoCrash();
    expect(screen.queryByText(/the slope changes by/)).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The trend table under every answer it can get: a failure
// is the red QueryError in the card, the loading state its
// spinner, the data the takeaway.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/calibration/results/trend',
  fixture: tableWith('calibration', 'trend'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: TITLE }),
  loaded: async () => { expect(await screen.findByText(POOLED)).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  loading: () => within(card(TITLE)).getByRole('progressbar'),
});
