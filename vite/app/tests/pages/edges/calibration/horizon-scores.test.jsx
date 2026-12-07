// -----------------------------------------------------------
//  [*] Tests — Calibration › HorizonScores ("Scores by
//  moment")
//
//  How good the price is at each moment, from the page's
//  calib_scores table for the selected scope and price: the
//  card's subtitle; the table under the chart with every
//  anchor the study scored, far to near in the anchors' fixed
//  order whatever the table's — the moment with its markets,
//  Brier, the skill over the base rate, the bias-corrected
//  ECE, the slope b with its CI; the takeaway that follows
//  the sharpening along the first anchor family with two
//  moments (T, then W, E, L) and the ECE range over all of
//  them (left out when every ECE is missing), and says
//  nothing with fewer than two; the empty state, the spinner
//  and the error with the page's retry.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, tableWith } from '../../../support/e/research';
import useResultTable from '@/hooks/useResultTable';
import HorizonScores from '@/systemPages/AdminPages/Edges/Calibration/HorizonScores/HorizonScores';


// The page's headline selection
const HEADLINE = { scope: 'all_ex_updown', anchor: 'E24h', src: 'pit' };

// The card's title
const TITLE = 'Scores by moment';

// The pooled set's scores at every pit anchor of the fixture
const POOLED_PIT = [
  ['E−7 d13,439 markets', '0.173', '0.29', '0.4 pp', '1.020.98–1.06'],
  ['E−3 d8,191 markets', '0.111', '0.44', '1.2 pp', '1.000.95–1.05'],
  ['E−24 h24,193 markets', '0.126', '0.41', '0.9 pp', '1.041.01–1.07'],
  ['T−24 h38,864 markets', '0.138', '0.39', '0.5 pp', '1.051.02–1.07'],
  ['T−1 h93,384 markets', '0.057', '0.77', '2.7 pp', '1.391.36–1.42'],
];







// -----------------------------------------------------------
// Horizons
// -----------------------------------------------------------
//
// The section with the page's calib_scores table, read by the
// same hook the page reads it with.
//
// Used by:
//   - renderSection (below)
// -----------------------------------------------------------

function Horizons({ filters }) {
  const scores = useResultTable('calibration', 'calib_scores');
  return <HorizonScores filters={filters} scores={scores} />;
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
  return renderPage(<Horizons filters={filters} />);
}







// -----------------------------------------------------------
// scoreTable
// -----------------------------------------------------------
//
// The table under the chart, once the scores are in.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function scoreTable() {
  return within(card(TITLE)).findByRole('table');
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------

describe('HorizonScores — the card', () => {

  it('names the scope and price it scores, with the slope\'s CI', async () => {
    renderSection();

    expect(within(card(TITLE)).getByText('All markets (without Up/Down) · pit price · slope b with 95% CI')).toBeInTheDocument();
    await scoreTable();
  });


  it('says what the slope means and that T and L moments use future information', async () => {
    renderSection();
    await scoreTable();

    expect(within(card(TITLE)).getByText('b > 1: prices are too timid (favorites win more often than the price implies); b < 1: they are over-confident. T and L moments rely on future information — for descriptive analysis only.')).toBeInTheDocument();
  });


  it('offers no separate table view — its table is always under the chart', async () => {
    renderSection();
    await scoreTable();

    expect(within(card(TITLE)).queryByRole('button', { name: 'Table' })).toBeNull();
  });
});







// -----------------------------------------------------------
// The scores table
// -----------------------------------------------------------

describe('HorizonScores — the scores table', () => {

  it('lists every anchor the study scored, far to near, with its markets and scores', async () => {
    renderSection();

    const table = await scoreTable();
    expect(headerTexts(table)).toEqual(['Moment', 'Brier', 'Skill', 'ECE', 'Slope b']);
    expect(bodyRows(table)).toEqual(POOLED_PIT);
  });


  it('keeps the anchors\' fixed order whatever order the table sends them in', async () => {
    answerTable('calibration', 'calib_scores', (rows) => [...rows].reverse());
    renderSection();

    const table = await scoreTable();
    expect(bodyRows(table).map((row) => row[0].split(/\d/)[0])).toEqual(['E−', 'E−', 'E−', 'T−', 'T−']);
    expect(bodyRows(table)).toEqual(POOLED_PIT);
  });


  it('scores the chosen price construction', async () => {
    renderSection({ ...HEADLINE, src: 'any' });

    const table = await scoreTable();
    expect(bodyRows(table)).toEqual([
      ['E−24 h153,850 markets', '0.119', '0.40', '0.9 pp', '0.900.89–0.92'],
      ['T−1 h385,545 markets', '0.054', '0.76', '1.5 pp', '1.101.09–1.11'],
    ]);
  });


  it('scores an up/down window at its W anchors', async () => {
    renderSection({ scope: 'updown_15m', anchor: 'W10', src: 'pit' });

    const table = await scoreTable();
    expect(bodyRows(table)).toEqual([
      ['W5065,918 markets', '0.158', '0.37', '1.2 pp', '1.081.07–1.10'],
      ['W1059,491 markets', '0.071', '0.72', '1.2 pp', '1.111.09–1.13'],
    ]);
  });


  it('writes a missing score as "—"', async () => {
    answerTable('calibration', 'calib_scores', (rows) => rows.map((row) => (row.anchor === 'E3d' ? { ...row, brier: null, bss: null, ece_bc: null, slope_lo: null } : row)));
    renderSection();

    const table = await scoreTable();
    expect(bodyRows(table)[1]).toEqual(['E−3 d8,191 markets', '—', '—', '—', '1.00—–1.05']);
  });
});







// -----------------------------------------------------------
// The takeaway
// -----------------------------------------------------------

describe('HorizonScores — the takeaway', () => {

  it('follows the sharpening along the last-trade anchors, with the ECE range over every moment', async () => {
    renderSection();
    await scoreTable();

    expect(screen.getByText('Forecasts sharpen closer to the end: Brier 0.138 (T−24 h) → 0.057 (T−1 h), while the calibration error (ECE) stays within 0.4–2.7 pp.')).toBeInTheDocument();
  });


  it('follows the window anchors of an up/down window', async () => {
    renderSection({ scope: 'updown_15m', anchor: 'W10', src: 'pit' });
    await scoreTable();

    expect(screen.getByText('Forecasts sharpen closer to the end: Brier 0.158 (W50) → 0.071 (W10), while the calibration error (ECE) stays within 1.2–1.2 pp.')).toBeInTheDocument();
  });


  it('follows the scheduled-end anchors when no other family has two moments', async () => {
    answerTable('calibration', 'calib_scores', (rows) => rows.filter((row) => !row.anchor.startsWith('T')));
    renderSection();
    await scoreTable();

    expect(screen.getByText('Forecasts sharpen closer to the end: Brier 0.173 (E−7 d) → 0.126 (E−24 h), while the calibration error (ECE) stays within 0.4–1.2 pp.')).toBeInTheDocument();
  });


  it('says nothing about a single moment', async () => {
    renderSection({ scope: 'sports', anchor: 'E24h', src: 'pit' });

    const table = await scoreTable();
    expect(bodyRows(table)).toHaveLength(1);
    expect(screen.queryByText(/^Forecasts sharpen closer to the end/)).toBeNull();
  });


  it('says nothing when no family has two moments', async () => {
    answerTable('calibration', 'calib_scores', (rows) => rows.filter((row) => ['E24h', 'T1h'].includes(row.anchor)));
    renderSection();

    const table = await scoreTable();
    expect(bodyRows(table)).toHaveLength(2);
    expect(screen.queryByText(/^Forecasts sharpen closer to the end/)).toBeNull();
  });


  it('leaves the ECE range out when every ECE is missing', async () => {
    answerTable('calibration', 'calib_scores', (rows) => rows.map((row) => ({ ...row, ece_bc: null })));
    renderSection();
    await scoreTable();

    expect(screen.getByText(/^Forecasts sharpen closer to the end/)).not.toHaveTextContent('Infinity');
    expect(screen.getByText('Forecasts sharpen closer to the end: Brier 0.138 (T−24 h) → 0.057 (T−1 h).')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The states
// -----------------------------------------------------------

describe('HorizonScores — loading, empty and failed', () => {

  it('says a scope the study did not score has no scores', async () => {
    renderSection({ scope: 'culture', anchor: 'E24h', src: 'pit' });

    expect(await within(card(TITLE)).findByText('No scores for this group')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('Choose another market group or price construction.')).toBeInTheDocument();
    expect(within(card(TITLE)).queryByRole('table')).toBeNull();
  });


  it('spins while the page\'s scores are on their way', async () => {
    given.hang('get', '/edges/:study/results/calib_scores');
    renderSection();

    await settle(100);
    expect(within(card(TITLE)).getByRole('progressbar')).toBeInTheDocument();
    expect(within(card(TITLE)).queryByRole('table')).toBeNull();
  });


  it('shows failed scores as the red error, and asks again through the page\'s table', async () => {
    given.sequence('get', '/edges/:study/results/calib_scores', [{ status: 500, body: { error: 'internal server error' } }, { body: tableWith('calibration', 'calib_scores') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(bodyRows(await scoreTable())).toEqual(POOLED_PIT);
  });
});
