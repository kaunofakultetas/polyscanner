// -----------------------------------------------------------
//  [*] Tests — Calibration (/edges/calibration, "Calibration
//  and biases")
//
//  The calibration page as a whole against the backend
//  double: the study's states through its frame — the
//  placeholder layout (tiles as "—", the pending reliability
//  card) while the API answers 404, asking for none of the
//  study's tables or the live deviations meanwhile; the
//  spinner; the red error and its retry. Once published: the
//  verdict in plain words, the sections in their order, every
//  table asked for once, the report. The six headline tiles,
//  each read from the study's tables at the headline setting
//  (pooled markets, E−24 h, the any price for the scores and
//  the "Yes" bias, the pit price for the slope, the strict
//  rule scan) whatever the filters say, "—" with their plain
//  sub line when a row is missing, skeletons while loading.
//  The sticky filter row: its defaults, the anchors offered
//  for the scope's family (the W anchors for up/down windows),
//  the anchor moved to the family's headline one on a scope
//  switch, the "Known in advance" hint, and the filters
//  scoping every chart below them. Then the backend contract
//  matrices of the study and of its result tables (every
//  table failing the same way at once).
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { RESULT_TABLES, studyDoc } from '../../../support/backend/edges';
import { answerTable, card, choose, refuseTable, renderResearchPage, tableWith, tile } from '../../../support/e/research';
import Calibration from '@/systemPages/AdminPages/Edges/Calibration/Calibration';


// The notice of an unpublished study
const PENDING = 'This page\'s study is still running. The layout is final — the charts and tables fill in once the study is published to the edges API.';

// Every result table the page reads, its own and its sections'
const TABLES = Object.values(RESULT_TABLES).filter((t) => t.study === 'calibration').map((t) => t.name);

// The anchors offered outside the up/down windows, as listed
const MAIN_ANCHORS = [
  'E−7 d · 7 d before the scheduled end', 'E−3 d · 3 d before the scheduled end', 'E−24 h · 24 h before the scheduled end',
  'T−7 d · 7 d before the last trade', 'T−3 d · 3 d before the last trade', 'T−24 h · 24 h before the last trade',
  'T−6 h · 6 h before the last trade', 'T−1 h · 1 h before the last trade',
  'L10 · 10% of the market\'s life', 'L25 · 25% of the market\'s life', 'L50 · Middle of the market\'s life', 'L75 · 75% of the market\'s life', 'L90 · 90% of the market\'s life',
];

// The anchors of the up/down windows
const WINDOW_ANCHORS = ['W100 · Start of the Up/Down window', 'W50 · 50% of the window elapsed', 'W20 · 80% of the window elapsed', 'W10 · 90% of the window elapsed'];







// -----------------------------------------------------------
// renderCalibration
// -----------------------------------------------------------
//
// The page on its route, as App's guard renders it.
//
// Used by:
//   - the tests and the contract matrices (below)
// -----------------------------------------------------------

function renderCalibration() {
  return renderResearchPage(Calibration, '/edges/calibration');
}







// -----------------------------------------------------------
// published
// -----------------------------------------------------------
//
// Waits for the published study's verdict and for the
// headline tiles to have their tables in.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function published() {
  await screen.findByText('Verdict');
  await waitFor(() => expect(tile('Brier score')).toHaveTextContent('0.119'));
}







// -----------------------------------------------------------
// optionsOf
// -----------------------------------------------------------
//
// The options a filter select offers: opened, read and
// closed again with Escape.
//
// Used by:
//   - the filter row tests (below)
// -----------------------------------------------------------

async function optionsOf(user, label) {
  await user.click(screen.getByRole('combobox', { name: label }));
  const options = (await screen.findAllByRole('option')).map((option) => option.textContent);
  await user.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
  return options;
}







// -----------------------------------------------------------
// The study's states
// -----------------------------------------------------------

describe('Calibration — the study\'s states', () => {

  it('heads the page "Calibration and biases" and titles the tab after it', async () => {
    renderCalibration();

    expect(screen.getByRole('heading', { level: 1, name: 'Calibration and biases' })).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe('Calibration and biases · Polyscanner'));
    await published();
  });


  it('asks the API for the calibration study', async () => {
    const calls = given.capture('get', '/edges/:study', studyDoc('calibration'));
    renderCalibration();
    await published();

    expect(calls.map((call) => call.params.study)).toEqual(['calibration']);
  });


  it('keeps its final layout while the study is unpublished: the notice, the tiles as "—", the pending curve', async () => {
    given.error('get', '/edges/:study', 'no study calibration', 404);
    renderCalibration();

    expect(await screen.findByText(PENDING)).toBeInTheDocument();
    expect(screen.getByText('Study in progress')).toBeInTheDocument();
    expect(tile('Brier score')).toHaveTextContent(/^Brier score—Forecast error$/);
    expect(tile('Calibration slope')).toHaveTextContent(/^Calibration slope—1 = perfect calibration$/);
    expect(tile('"Yes" bias')).toHaveTextContent(/^"Yes" bias—Price minus realized frequency$/);
    expect(tile('Sample size')).toHaveTextContent(/^Sample size—Number of resolved markets$/);
    const pending = card('Calibration curve');
    expect(within(pending).getByText('Market price and the realized frequency of outcomes, by price bin')).toBeInTheDocument();
    expect(within(pending).getByText('Waiting for the study\'s data')).toBeInTheDocument();
    expect(within(pending).getByText('The chart appears once the study publishes its results.')).toBeInTheDocument();
  });


  it('asks for none of its tables and no live deviations before the study is published', async () => {
    given.error('get', '/edges/:study', 'no study calibration', 404);
    const tables = given.capture('get', '/edges/calibration/results/:name', {});
    const live = given.capture('get', '/edges/calibration/live', {});
    renderCalibration();

    await screen.findByText(PENDING);
    await settle(300);
    expect(tables).toHaveLength(0);
    expect(live).toHaveLength(0);
    expect(screen.queryByText('Verdict')).toBeNull();
    expect(screen.queryByRole('combobox', { name: 'Markets' })).toBeNull();
  });


  it('spins while the study is on its way, asking for no table yet', async () => {
    given.hang('get', '/edges/:study');
    const tables = given.capture('get', '/edges/calibration/results/:name', {});
    renderCalibration();

    expect(await screen.findByText('Loading the study…')).toBeInTheDocument();
    await settle(200);
    expect(tables).toHaveLength(0);
    expect(screen.queryByText('Study in progress')).toBeNull();
  });


  it('shows a failed study as the red error and recovers on retry', async () => {
    given.sequence('get', '/edges/:study', [{ error: true }, { body: studyDoc('calibration') }]);
    const { user } = renderCalibration();

    await expectQueryError({ summary: SAYS.network, detail: null });
    await user.click(screen.getByRole('button', { name: 'Try again' }));

    await published();
    expect(screen.queryByText(SAYS.network)).toBeNull();
  });
});







// -----------------------------------------------------------
// The published study
// -----------------------------------------------------------

describe('Calibration — the published study', () => {

  it('opens with the study\'s verdict in plain words, and says it is no investment advice', async () => {
    renderCalibration();
    await published();

    expect(screen.getByText('Polymarket\'s price is, by and large, a well-calibrated probability.')).toBeInTheDocument();
    expect(screen.getByText(/^These are research results, not investment advice\. Prices are checked at a moment known in advance/)).toBeInTheDocument();
  });


  it('shows when the study was published and the way to its report at the bottom', async () => {
    renderCalibration();
    await published();

    expect(screen.getByText('Published 2026-10-24')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Study report' })).toHaveAttribute('href', '#report');
    const report = document.getElementById('report');
    expect(within(report).getByText(`${studyDoc('calibration').title} · published 2026-10-24 15:00`)).toBeInTheDocument();
  });


  it('lays the sections out in their order, the report last', async () => {
    renderCalibration();
    await published();

    const headings = within(screen.getByRole('main')).getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent);
    expect(headings).toEqual([
      'Live calibration deviations', 'Calibration curve', 'Scores by moment', 'Return by purchase price',
      '"Yes" bias', 'Is the bias fading?', 'Can it be exploited?', 'Cumulative return', 'Study report',
    ]);
  });


  it('asks for each of its tables once', async () => {
    const calls = given.capture('get', '/edges/calibration/results/:name', ({ params }) => tableWith('calibration', params.name));
    renderCalibration();
    await published();
    await settle(200);

    expect([...calls.map((call) => call.params.name)].sort()).toEqual([...TABLES].sort());
  });
});







// -----------------------------------------------------------
// The headline tiles
// -----------------------------------------------------------

describe('Calibration — the headline tiles', () => {

  it('shows the Brier score of the pooled markets at E−24 h with its CI, base rate and sample', async () => {
    renderCalibration();
    await published();

    expect(tile('Brier score')).toHaveTextContent(/^Brier score0\.119\[0\.118–0\.120\] · base rate 0\.200 · 153,850 markets$/);
  });


  it('shows the forecast skill over the base rate', async () => {
    renderCalibration();
    await published();

    expect(tile('Forecast skill')).toHaveTextContent(/^Forecast skill0\.40Brier improvement over the base rate \(1 — perfect\)$/);
  });


  it('shows the bias-corrected calibration error with its CI', async () => {
    renderCalibration();
    await published();

    expect(tile('Calibration error')).toHaveTextContent(/^Calibration error0\.9 ppECE \[0\.7 pp–1\.0 pp\]$/);
  });


  it('shows the recalibration slope of the pit price, above 1 — the mild favorite bias', async () => {
    renderCalibration();
    await published();

    expect(tile('Slope (pit price)')).toHaveTextContent(/^Slope \(pit price\)1\.04\[1\.01–1\.07\] · > 1 — a mild favorite bias$/);
  });


  it('shows the "Yes" premium of binary Yes / No markets, signed, with its CI', async () => {
    renderCalibration();
    await published();

    expect(tile('"Yes" bias')).toHaveTextContent(/^"Yes" bias\+1\.8 pp\[\+1\.4 pp, \+2\.2 pp\] · Yes \/ No markets$/);
  });


  it('shows how many strict main-market cells passed — none, "None"', async () => {
    renderCalibration();
    await published();

    await waitFor(() => expect(tile('Rules after costs')).toHaveTextContent(/^Rules after costsNone0 of 5Passed the strict out-of-sample test$/));
  });


  it('flags a strict cell that passed with "Some"', async () => {
    answerTable('calibration', 'strategy_cells', (rows) => rows.map((row, i) => (i === 0 ? { ...row, keep: 'True' } : row)));
    renderCalibration();
    await published();

    await waitFor(() => expect(tile('Rules after costs')).toHaveTextContent(/^Rules after costsSome1 of 5/));
  });


  it('keeps the tiles on the headline setting whatever the filters say', async () => {
    const { user } = renderCalibration();
    await published();

    await choose(user, 'Markets', 'Sports');
    await choose(user, 'Price construction', 'any — the window VWAP or the last trade');

    expect(tile('Brier score')).toHaveTextContent('0.119');
    expect(tile('Slope (pit price)')).toHaveTextContent('1.04');
    expect(tile('"Yes" bias')).toHaveTextContent('+1.8 pp');
  });


  it('shows "—" with the plain sub lines when the study lacks their rows', async () => {
    answerTable('calibration', 'calib_scores', (rows) => rows.filter((row) => row.anchor !== 'E24h'));
    answerTable('calibration', 'yes_bias', (rows) => rows.filter((row) => row.src !== 'any'));
    answerTable('calibration', 'strategy_cells', (rows) => rows.filter((row) => row.family !== 'main'));
    renderCalibration();
    await screen.findByText('Verdict');

    await waitFor(() => expect(tile('Brier score')).toHaveTextContent(/^Brier score—E−24 h$/));
    expect(tile('Forecast skill')).toHaveTextContent(/^Forecast skill—Brier improvement/);
    expect(tile('Calibration error')).toHaveTextContent(/^Calibration error—ECE$/);
    expect(tile('Slope (pit price)')).toHaveTextContent(/^Slope \(pit price\)—1 = perfect calibration$/);
    expect(tile('"Yes" bias')).toHaveTextContent(/^"Yes" bias—Yes \/ No markets$/);
    expect(tile('Rules after costs')).toHaveTextContent(/^Rules after costs—Passed the strict out-of-sample test$/);
  });


  it('shows "—" when a table is not published at all', async () => {
    refuseTable('calibration', 'calib_scores');
    renderCalibration();
    await screen.findByText('Verdict');

    await waitFor(() => expect(tile('Brier score')).toHaveTextContent(/^Brier score—E−24 h$/));
    await waitFor(() => expect(tile('"Yes" bias')).toHaveTextContent('+1.8 pp'));
  });


  it('draws skeletons in the tiles while their tables load', async () => {
    given.hang('get', '/edges/calibration/results/:name');
    renderCalibration();
    await screen.findByText('Verdict');

    await settle(100);
    // MUI's Skeleton has no role and no text — its class is the only handle
    for (const label of ['Brier score', 'Forecast skill', 'Calibration error', 'Slope (pit price)', '"Yes" bias', 'Rules after costs']) {
      expect(tile(label).querySelector('.MuiSkeleton-root')).not.toBeNull();
      expect(tile(label)).toHaveTextContent(new RegExp(`^${label.replace(/[()]/g, '\\$&')}$`));
    }
  });
});







// -----------------------------------------------------------
// The filter row
// -----------------------------------------------------------

describe('Calibration — the filter row', () => {

  it('starts at the study\'s headline setting: pooled markets, E−24 h, the pit price', async () => {
    renderCalibration();
    await published();

    expect(screen.getByRole('combobox', { name: 'Markets' })).toHaveTextContent('All markets (without Up/Down)');
    expect(screen.getByRole('combobox', { name: 'Moment' })).toHaveTextContent('E−24 h · 24 h before the scheduled end');
    expect(screen.getByRole('combobox', { name: 'Price construction' })).toHaveTextContent('pit — the instantaneous two-sided mid price');
    expect(screen.getByText('Known in advance')).toBeInTheDocument();
  });


  it('offers every scope: the pooled set, the categories, the up/down windows', async () => {
    const { user } = renderCalibration();
    await published();

    expect(await optionsOf(user, 'Markets')).toEqual([
      'All markets (without Up/Down)', 'Politics', 'Sports', 'Other crypto', 'Economics', 'Culture', 'Weather', 'Other',
      'Up/Down · 5 min', 'Up/Down · 15 min', 'Up/Down · 1 h', 'Up/Down · 4 h', 'Up/Down · 1 d',
    ]);
  });


  it('offers the E, T and L anchors for the markets outside the up/down windows', async () => {
    const { user } = renderCalibration();
    await published();

    expect(await optionsOf(user, 'Moment')).toEqual(MAIN_ANCHORS);
  });


  it('offers the four price constructions, the honest one first', async () => {
    const { user } = renderCalibration();
    await published();

    expect(await optionsOf(user, 'Price construction')).toEqual([
      'pit — the instantaneous two-sided mid price', 'any — the window VWAP or the last trade', 'vwap — the window VWAP', 'mid — the midpoint of the window\'s buys and sells',
    ]);
  });


  it('moves to the W10 anchor on an up/down window and offers only the window anchors there', async () => {
    const { user } = renderCalibration();
    await published();

    await choose(user, 'Markets', 'Up/Down · 15 min');

    expect(screen.getByRole('combobox', { name: 'Moment' })).toHaveTextContent('W10 · 90% of the window elapsed');
    expect(screen.getByText('Known in advance')).toBeInTheDocument();
    expect(await optionsOf(user, 'Moment')).toEqual(WINDOW_ANCHORS);
  });


  it('keeps a window anchor between up/down windows', async () => {
    const { user } = renderCalibration();
    await published();

    await choose(user, 'Markets', 'Up/Down · 15 min');
    await choose(user, 'Moment', 'W50 · 50% of the window elapsed');
    await choose(user, 'Markets', 'Up/Down · 1 h');

    expect(screen.getByRole('combobox', { name: 'Moment' })).toHaveTextContent('W50 · 50% of the window elapsed');
  });


  it('returns to E−24 h when leaving the up/down windows', async () => {
    const { user } = renderCalibration();
    await published();

    await choose(user, 'Markets', 'Up/Down · 5 min');
    await choose(user, 'Markets', 'Politics');

    expect(screen.getByRole('combobox', { name: 'Moment' })).toHaveTextContent('E−24 h · 24 h before the scheduled end');
  });


  it('keeps a chosen E, T or L anchor between the markets outside the windows', async () => {
    const { user } = renderCalibration();
    await published();

    await choose(user, 'Moment', 'T−6 h · 6 h before the last trade');
    await choose(user, 'Markets', 'Sports');

    expect(screen.getByRole('combobox', { name: 'Moment' })).toHaveTextContent('T−6 h · 6 h before the last trade');
  });


  it.each([
    ['T−1 h · 1 h before the last trade'],
    ['L50 · Middle of the market\'s life'],
  ])('warns that %s uses future information — description only', async (anchor) => {
    const { user } = renderCalibration();
    await published();

    await choose(user, 'Moment', anchor);

    expect(screen.getByText('Uses future information — descriptive only')).toBeInTheDocument();
    expect(screen.queryByText('Known in advance')).toBeNull();
  });


  it('scopes every chart below it to the chosen markets, moment and price', async () => {
    const { user } = renderCalibration();
    await published();

    await choose(user, 'Moment', 'T−1 h · 1 h before the last trade');
    await choose(user, 'Price construction', 'any — the window VWAP or the last trade');

    expect(within(card('Calibration curve')).getByText('All markets (without Up/Down) · T−1 h · any price')).toBeInTheDocument();
    expect(within(card('Scores by moment')).getByText('All markets (without Up/Down) · any price · slope b with 95% CI')).toBeInTheDocument();
    expect(within(card('Return by purchase price')).getByText('Favorite–longshot bias · All markets (without Up/Down) · T−1 h · any price')).toBeInTheDocument();
    expect(within(card('"Yes" bias')).getByText('Mean (price − win) of outcome 1, pp · T−1 h · any price')).toBeInTheDocument();
    expect(within(card('Is the bias fading?')).getByText('Slope b by quarter · T−1 h · any price')).toBeInTheDocument();
    // the bins of the pooled set at T−1 h, any price, are in the study
    expect(await within(card('Calibration curve')).findByText(/^ECE 1\.5 pp, slope b = 1\.10/)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The study document: a 404 is the unpublished layout (not
// an error), every other failure the red QueryError, the
// loading state the frame's spinner. The result tables, all
// failing at once: every section shows the failure, the tiles
// fall back to "—", nothing crashes.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/calibration',
  fixture: studyDoc('calibration'),
  route: '/edges/calibration',
  render: () => renderCalibration(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Calibration and biases' }),
  loaded: async () => { expect(await screen.findByText('Verdict')).toBeInTheDocument(); },
  failed: async (says) => {
    if (says.summary === SAYS.notFound) {
      expect(await screen.findByText(PENDING)).toBeInTheDocument();
      return;
    }
    await expectQueryError(says);
  },
  loading: () => screen.getByText('Loading the study…'),
});


describeEndpointContract({
  path: '/edges/calibration/results/:name',
  fixture: tableWith('calibration', 'calib_scores'),
  route: '/edges/calibration',
  render: () => renderCalibration(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Calibration and biases' }),
  loaded: async () => { await waitFor(() => expect(tile('Brier score')).toHaveTextContent('0.119')); },
  failed: async (says) => {
    await waitFor(() => expect(screen.getAllByText(says.summary).length).toBeGreaterThan(1));
    if (says.detail) expect(screen.getAllByText(says.detail).length).toBeGreaterThan(1);
    expect(tile('Brier score')).toHaveTextContent(/^Brier score—E−24 h$/);
  },
  loading: () => screen.getAllByRole('progressbar').length > 0,
});
