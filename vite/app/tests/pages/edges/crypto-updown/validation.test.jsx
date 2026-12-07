// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: ValidationSection, does Binance
//  reproduce how the markets resolved?
//
//  The section every other one stands on, against the
//  backend double: the agreement with the resolution per
//  asset under the rule the study adopted for the page's
//  horizon (the family a horizon belongs to — the 5 / 15 min
//  and 4 h windows, the hourly and the daily markets — picks
//  the rule; both periods pooled), or per rule pooled over
//  the assets (the toggle), each with its takeaway and table
//  view; the agreement by how far the price moved in the
//  window (every miss below ~5 bp) with the feed-noise
//  estimate quoted in its note; the empty cards of a horizon
//  without rows; the loading and failed states of each card
//  (a failed noise read only drops the figure); and the
//  backend contracts of its three tables.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import ValidationSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/ValidationSection/ValidationSection';


// The cards' titles
const AGREEMENT = 'Does Binance reproduce the resolutions?';
const BY_MOVE = 'Misses — only when the price barely moves';

// The takeaways of the 15 min default
const ASSETS_15M = '15 min: 98.24%–98.93% by asset, 38,748 of 39,240 markets in all (1 s: mean of the last 3 s).';
const MOVES_15M = 'When the price moves ≥ 5 bp in the window, the agreement is ≥ 99.97%; the misses are concentrated in the smallest moves (< 0.5 bp — 62%).';

// The move card's note without a noise estimate
const NOTE_PLAIN = 'The resolution source is a multi-exchange aggregate, so a near-zero move at the end of the window becomes a coin flip.';







// -----------------------------------------------------------
// noiseNote
// -----------------------------------------------------------
//
// The move card's note quoting a noise estimate, as the
// section words it.
//
// Used by:
//   - the noise tests and the contracts (below)
// -----------------------------------------------------------

function noiseNote(noise) {
  return `The resolution source is a multi-exchange aggregate; its difference from Binance is modeled as noise s = ${noise} (TRAIN estimate), so a near-zero move at the end of the window becomes a coin flip.`;
}







// -----------------------------------------------------------
// renderValidation
// -----------------------------------------------------------
//
// The section with the page's filters for one horizon (the
// period never matters here), on the page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderValidation(horizon = '15m', period = 'test') {
  return renderPage(<ValidationSection filters={{ horizon, period }} />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// The agreement per asset
// -----------------------------------------------------------
//
// The first card's default view: each asset's agreement
// under the study's rule for the horizon's family.
// -----------------------------------------------------------

describe('ValidationSection — the agreement per asset', () => {

  beforeEach(() => quietCharts());


  it('reads the 15 min range over the assets and the pooled count under the adopted rule', async () => {
    renderValidation();
    const agreement = await findCard(AGREEMENT);
    expect(await within(agreement).findByText(ASSETS_15M)).toBeInTheDocument();
    expect(within(agreement).getByText('Agreement with the market\'s resolution · 15 min · 1 s: mean of the last 3 s · 95% CI')).toBeInTheDocument();
    expect(within(agreement).getByText('Up — when the close is ≥ the open (a tie counts as Up); in the daily markets — when today\'s 12:00 ET close is above yesterday\'s.')).toBeInTheDocument();
  });


  it('lists the assets largest first with their agreement and its interval — other rules and the old family left out', async () => {
    const { user } = renderValidation();
    const agreement = await findCard(AGREEMENT);
    await within(agreement).findByText(ASSETS_15M);
    const table = await openTable(user, agreement);
    expect(tableHeaders(table)).toEqual(['Asset', 'Markets', 'Agreed', 'Agreement']);
    expect(tableRows(table)).toEqual([
      ['BTC', '18,028', '17,785', '98.65% [98.47%, 98.81%]'],
      ['ETH', '18,024', '17,831', '98.93% [98.77%, 99.07%]'],
      ['DOGE', '3,188', '3,132', '98.24% [97.73%, 98.64%]'],
    ]);
  });


  it('reads hourly markets on the 1 min candles', async () => {
    renderValidation('1h');
    const agreement = await findCard(AGREEMENT);
    expect(await within(agreement).findByText('1 h: 99.90%–99.93% by asset, 11,555 of 11,565 markets in all (1 min candles).')).toBeInTheDocument();
    expect(within(agreement).getByText('Agreement with the market\'s resolution · 1 h · 1 min candles · 95% CI')).toBeInTheDocument();
  });


  it('reads daily markets on the noon-ET close', async () => {
    renderValidation('1d');
    const agreement = await findCard(AGREEMENT);
    expect(await within(agreement).findByText('1 d: 100.00%–100.00% by asset, 397 of 397 markets in all (12:00 ET close, D vs D−1).')).toBeInTheDocument();
  });


  it('pools both periods — TRAIN reads the same as TEST', async () => {
    renderValidation('15m', 'train');
    expect(await screen.findByText(ASSETS_15M)).toBeInTheDocument();
  });


  it('follows a new horizon from the filter row', async () => {
    const { rerender } = renderValidation();
    await screen.findByText(ASSETS_15M);
    rerender(<ValidationSection filters={{ horizon: '1h', period: 'test' }} />);
    expect(await screen.findByText(/^1 h: 99\.90%–99\.93%/)).toBeInTheDocument();
    expect(screen.queryByText(ASSETS_15M)).toBeNull();
  });


  it('says "No data" in both cards for a horizon the tables do not cover', async () => {
    renderValidation('4h');
    const agreement = await findCard(AGREEMENT);
    expect(await within(agreement).findByText('No data')).toBeInTheDocument();
    expect(within(card(BY_MOVE)).getByText('No data')).toBeInTheDocument();
    expect(within(agreement).queryByRole('button', { name: 'Table' })).toBeNull();
    expect(within(agreement).queryByText(/by asset/)).toBeNull();
  });
});







// -----------------------------------------------------------
// The agreement per rule
// -----------------------------------------------------------
//
// The second view: every rule tested for the horizon,
// pooled over the assets, best first.
// -----------------------------------------------------------

describe('ValidationSection — the agreement per rule', () => {

  beforeEach(() => quietCharts());


  it('switches to the rules, best first, and names the best one', async () => {
    const { user } = renderValidation();
    const agreement = await findCard(AGREEMENT);
    await within(agreement).findByText(ASSETS_15M);
    await user.click(within(agreement).getByRole('button', { name: 'By rule' }));
    expect(within(agreement).getByRole('button', { name: 'By rule' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(agreement).getByText('The best match is "1 s: mean of the last 3 s" — 98.75%; every other rule and shift does worse.')).toBeInTheDocument();
    expect(within(agreement).getByText('Agreement with the market\'s resolution by rule · 15 min · all assets')).toBeInTheDocument();
  });


  it('lists each rule with its code, its markets and its pooled agreement, shifted variants spelled out', async () => {
    const { user } = renderValidation();
    const agreement = await findCard(AGREEMENT);
    await within(agreement).findByText(ASSETS_15M);
    await user.click(within(agreement).getByRole('button', { name: 'By rule' }));
    const table = await openTable(user, agreement);
    expect(tableHeaders(table)).toEqual(['Rule', 'Code', 'Markets', 'Agreement']);
    expect(tableRows(table)).toEqual([
      ['1 s: mean of the last 3 s', '1s_mean3', '39,240', '98.75%'],
      ['1 s: −1 s shift', '1s_lag-1', '18,028', '98.60%'],
      ['1 s: last second', '1s_last', '36,052', '98.58%'],
      ['1 s: +2 s shift', '1s_lag+2', '18,028', '96.71%'],
    ]);
  });


  it('names the daily rules and shows a rule code it has no label for as it is', async () => {
    answerTable('crypto_updown', 'validation_agreement', (rows) => [
      ...rows,
      { family: 'daily', horizon: '1d', asset: 'BTC', rule: 'noon_vwap', n: 397, n_agree: 350, n_resolved: 397, rate: 0.8816, lo: 0.8461, hi: 0.9098, coverage: 1.0 },
    ]);
    const { user } = renderValidation('1d');
    const agreement = await findCard(AGREEMENT);
    await within(agreement).findByText(/^1 d: /);
    await user.click(within(agreement).getByRole('button', { name: 'By rule' }));
    expect(tableRows(await openTable(user, agreement))).toEqual([
      ['12:00 ET close, D vs D−1', 'noonET', '397', '100.00%'],
      ['12:00 ET vs the previous close', 'noonET_prevclose', '397', '97.98%'],
      ['noon_vwap', 'noon_vwap', '397', '88.16%'],
    ]);
  });


  it('goes back to the assets', async () => {
    const { user } = renderValidation();
    const agreement = await findCard(AGREEMENT);
    await within(agreement).findByText(ASSETS_15M);
    await user.click(within(agreement).getByRole('button', { name: 'By rule' }));
    await user.click(within(agreement).getByRole('button', { name: 'By asset' }));
    expect(within(agreement).getByText(ASSETS_15M)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The agreement by move
// -----------------------------------------------------------
//
// The second card: agreement by how far the price moved in
// the window, and the feed-noise estimate in its note.
// -----------------------------------------------------------

describe('ValidationSection — the agreement by move', () => {

  beforeEach(() => quietCharts());


  it('reads the large moves\' worst agreement against the smallest moves\' coin flip', async () => {
    renderValidation();
    const moves = await findCard(BY_MOVE);
    expect(await within(moves).findByText(MOVES_15M)).toBeInTheDocument();
    expect(within(moves).getByText('Agreement by the price move in the window, bp · 15 min · 95% CI')).toBeInTheDocument();
  });


  it('lists every move bucket with its markets, matches and interval in its table view', async () => {
    const { user } = renderValidation();
    const moves = await findCard(BY_MOVE);
    await within(moves).findByText(MOVES_15M);
    const table = await openTable(user, moves);
    expect(tableHeaders(table)).toEqual(['Move, bp', 'Markets', 'Agreed', 'Agreement']);
    expect(tableRows(table)).toEqual([
      ['0–0.5', '1,444', '902', '62.47% [59.9%, 64.9%]'],
      ['0.5–1', '1,426', '1,200', '84.15% [82.2%, 86.0%]'],
      ['2–5', '8,993', '8,965', '99.69% [99.6%, 99.8%]'],
      ['5–10', '13,509', '13,505', '99.97% [99.9%, 100.0%]'],
      ['≥ 50', '8,355', '8,355', '100.00% [100.0%, 100.0%]'],
    ]);
  });


  it('quotes the TRAIN noise estimate of the assets that had TRAIN windows', async () => {
    renderValidation();
    const moves = await findCard(BY_MOVE);
    expect(await within(moves).findByText(noiseNote('0.70–1.05 bp'))).toBeInTheDocument();
  });


  it('quotes one value when every asset\'s estimate agrees', async () => {
    renderValidation('1h');
    const moves = await findCard(BY_MOVE);
    expect(await within(moves).findByText(noiseNote('0.05 bp'))).toBeInTheDocument();
  });


  // The loader writes a fit that failed as an empty cell
  it('leaves an asset whose fit the table leaves empty out of the range rather than reading it as 0', async () => {
    answerTable('crypto_updown', 'validation_noise', (rows) => rows.map((row) => (row.horizon === '15m' && row.asset === 'BTC' ? { ...row, noise_bp: null } : row)));
    renderValidation();
    const moves = await findCard(BY_MOVE);
    expect(await within(moves).findByText(noiseNote('0.80–1.05 bp'))).toBeInTheDocument();
  });


  it('drops the figure for a horizon without a noise estimate', async () => {
    renderValidation('1d');
    const moves = await findCard(BY_MOVE);
    expect(await within(moves).findByText(NOTE_PLAIN)).toBeInTheDocument();
  });


  it('reads no takeaway when no bucket starts at 5 bp or more', async () => {
    answerTable('crypto_updown', 'validation_by_move', (rows) => rows.filter((row) => !/^\[(5|50)\./.test(row.move_bp)));
    const { user } = renderValidation();
    const moves = await findCard(BY_MOVE);
    await within(moves).findByRole('button', { name: 'Table' });
    expect(tableRows(await openTable(user, moves))).toHaveLength(3);
    expect(within(moves).queryByText(/^When the price moves/)).toBeNull();
  });


  it('shows a move bucket it cannot read as it is', async () => {
    answerTable('crypto_updown', 'validation_by_move', (rows) => [...rows, { family: 'updown', horizon: '15m', move_bp: 'unknown', size: 3, sum: 2, rate: 0.6667, lo: 0.2077, hi: 0.9384 }]);
    const { user } = renderValidation();
    const moves = await findCard(BY_MOVE);
    await within(moves).findByText(MOVES_15M);
    expect(tableRows(await openTable(user, moves)).at(-1)).toEqual(['unknown', '3', '2', '66.67% [20.8%, 93.8%]']);
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// Each card follows its own table; the noise estimate is
// only a figure in a note.
// -----------------------------------------------------------

describe('ValidationSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds each card\'s spinner while its own table is on its way', async () => {
    given.hang('get', '/edges/crypto_updown/results/validation_agreement');
    renderValidation();
    const moves = await findCard(BY_MOVE);
    await within(moves).findByText(MOVES_15M);
    expect(within(card(AGREEMENT)).getByRole('progressbar')).toBeInTheDocument();
    expect(within(moves).queryByRole('progressbar')).toBeNull();
  });


  it('shows a failed agreement read in its card, with a retry that recovers', async () => {
    given.error('get', '/edges/crypto_updown/results/validation_agreement', 'internal server error', 500);
    const { user } = renderValidation();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    const agreement = card(AGREEMENT);
    expect(within(agreement).getByRole('alert')).toHaveTextContent(SAYS.server);
    expect(within(card(BY_MOVE)).queryByRole('alert')).toBeNull();
    given.json('get', '/edges/crypto_updown/results/validation_agreement', RESULT_TABLES['crypto_updown/validation_agreement']);
    await user.click(within(agreement).getByRole('button', { name: 'Try again' }));
    expect(await within(agreement).findByText(ASSETS_15M)).toBeInTheDocument();
  });


  it('only drops the noise figure from the note when the noise read fails', async () => {
    given.error('get', '/edges/crypto_updown/results/validation_noise', 'internal server error', 500);
    renderValidation();
    const moves = await findCard(BY_MOVE);
    expect(await within(moves).findByText(MOVES_15M)).toBeInTheDocument();
    expect(within(moves).getByText(NOTE_PLAIN)).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contracts
// -----------------------------------------------------------
//
// The agreement and the move table fail into their own
// card's QueryError; the noise table has no failure of its
// own to show — the note simply leaves its figure out.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/crypto_updown/results/validation_agreement',
  fixture: RESULT_TABLES['crypto_updown/validation_agreement'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderValidation(); },
  chrome: () => card(AGREEMENT),
  loaded: async () => { expect(await screen.findByText(ASSETS_15M)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(AGREEMENT)).getByRole('progressbar'),
});


describeEndpointContract({
  path: '/edges/crypto_updown/results/validation_by_move',
  fixture: RESULT_TABLES['crypto_updown/validation_by_move'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderValidation(); },
  chrome: () => card(BY_MOVE),
  loaded: async () => { expect(await screen.findByText(MOVES_15M)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(BY_MOVE)).getByRole('progressbar'),
});


describeEndpointContract({
  path: '/edges/crypto_updown/results/validation_noise',
  fixture: RESULT_TABLES['crypto_updown/validation_noise'],
  route: '/edges/crypto-updown',
  render: () => { quietCharts(); renderValidation(); },
  chrome: () => card(BY_MOVE),
  loaded: async () => { expect(await screen.findByText(noiseNote('0.70–1.05 bp'))).toBeInTheDocument(); },
  failed: async () => {
    expect(await screen.findByText(MOVES_15M)).toBeInTheDocument();
    expect(screen.getByText(NOTE_PLAIN)).toBeInTheDocument();
  },
  loading: () => screen.getByText(NOTE_PLAIN),
});
