// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown, the page (/edges/crypto-updown)
//
//  The crypto up/down research page as App's guard renders
//  it, against the backend double: the edges frame (the
//  breadcrumb, the heading, the publication chip and the
//  report button, the tab's title); the study's states —
//  loading, unpublished (the final layout waiting for data:
//  the notice, the "—" tiles, the pending charts, no table
//  requested), failed with a retry, published; the verdict;
//  the six headline tiles, each looked up in the study's
//  tables at the headline setting whatever the filters say,
//  their "—" and fallback lines when a row is missing, their
//  skeletons while a table loads; the section headings with
//  their anchors; the sticky filter row (horizon × period,
//  the period's hint, the jump links that scroll instead of
//  jumping) and how it reaches the sections; the methods
//  section, shown only once its study is published (and a
//  link to its anchor scrolling to it once it renders);
//  every result table and the report at the bottom; and the
//  backend contracts of the two study documents the page
//  reads. The six tables the page root reads for its tiles
//  have their contracts in page-tables/; the
//  sections' own behaviour is in their own files.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect, vi } from 'vitest';
import { configure, screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, hostileStrings, settle, SAYS } from '../../../support/backend/contract';
import { studyDoc } from '../../../support/backend/edges';
import { answerTable, card, catchStrayRoutes, findCard, optionsOf, pick, quietCharts, select, tableHeaders, tile } from '../../../support/f/edges';
import * as f from '../../../support/backend/fixtures';
import CryptoUpDown from '@/systemPages/AdminPages/Edges/CryptoUpDown/CryptoUpDown';


// A full page reads the session, its study and its tables
// and mounts every section before it first draws — seconds
// under jsdom, close to the suite's 5 s wait on a loaded
// machine — so this file waits up to 15 s, and gives a test
// a minute
configure({ asyncUtilTimeout: 15000 });
vi.setConfig({ testTimeout: 60000 });

// The page's heading and route
const TITLE = 'Crypto Up/Down';
const ROUTE = '/edges/crypto-updown';

// The verdict's lead — the sign the published page is up
const VERDICT = 'The market is well calibrated, but not fully efficient.';

// The six tables the root reads for its tiles
const ROOT_TABLES = ['q1_calibration', 'q1_scores', 'q2_event_response', 'q2_stale_fills', 'q5_test', 'fees_daily'];

// The section anchors and what each heading reads, in page
// order — the methods section only once its study is out
const HEADINGS = [
  ['live', 'Live', 'Active windows', 'The Binance fair value next to the market price in every open and upcoming window — refreshed every 3 s.'],
  ['monitoring', 'Monitoring · daily', 'Is the market becoming more efficient?', 'Every day: how much of a Binance jump the market absorbs within 2–30 s, what takers earn picking off stale quotes, and what share of trades fills better than the fair value.'],
  ['validation', 'Foundation', 'Does Binance reproduce the resolutions?', 'Everything else rests on Binance prices — so the first check is whether they reproduce how the markets resolved.'],
  ['fair-value', 'Q1', 'Market vs Binance fair value', 'Is the price a calibrated probability, and does a fair value computed from Binance know more?'],
  ['latency', 'Q2', 'How fast the price catches up with Binance', 'How many seconds does it take to price in a Binance jump, and who picks off the stale quotes?'],
  ['rule', 'Q5', 'The best out-of-sample rule', 'Taking stale quotes: picked from 80 variants on TRAIN and tested once.'],
  ['biases', 'Q3', 'Cheap biases', 'Is there an "Up" bias, a time-of-day effect or momentum between consecutive windows?'],
  ['wallets', 'Q4', 'Who earns and who pays', 'How the profit splits between maker bots and small takers.'],
  ['fees', 'Fees · V1 era', 'Fee regimes recovered from the fill tape', 'The V1 exchange takes the taker BUY fee in tokens, so the residual of fully exited wallets shows the exact rate and the day it started. Since V2 (2026-04-28) fees are measured straight from the chain.'],
  ['identification', 'Methods', 'How the markets are identified', 'Up/Down markets created on chain carry no text — their asset and window are identified from the creating account and the block time.'],
  ['coverage', 'Data', 'Data coverage and tables', 'How many markets and trades the study covers, and all of its result tables.'],
];







// -----------------------------------------------------------
// renderCrypto
// -----------------------------------------------------------
//
// The page on its route, handed the session the way App's
// guard hands it (the route may carry a hash).
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderCrypto(route = ROUTE) {
  return renderPage(<CryptoUpDown authData={f.me()} />, { route, path: ROUTE });
}







// -----------------------------------------------------------
// published
// -----------------------------------------------------------
//
// Waits for the published page: the verdict is the first
// thing it draws once the study document is in.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

function published() {
  return screen.findByText(VERDICT);
}







// -----------------------------------------------------------
// sectionHeading
// -----------------------------------------------------------
//
// A section heading by its anchor id — the target of the
// filter row's jump links (the id is what they point at).
//
// Used by:
//   - the heading and jump-link tests (below)
// -----------------------------------------------------------

function sectionHeading(id) {
  return document.getElementById(id);
}







// -----------------------------------------------------------
// filterBar
// -----------------------------------------------------------
//
// The study's filter row: its selects sit beside the jump
// links' navigation — the page has other selects with the
// same labels (the live windows', the monitor's).
//
// Used by:
//   - the filter-row tests (below)
// -----------------------------------------------------------

function filterBar() {
  return screen.getByRole('navigation', { name: 'Study sections' }).parentElement;
}







// -----------------------------------------------------------
// The frame
// -----------------------------------------------------------
//
// What the edges frame draws around a published study.
// -----------------------------------------------------------

describe('CryptoUpDown — the frame', () => {

  beforeEach(() => quietCharts());


  it('leads back to the edges home and names the page with its one-sentence summary', async () => {
    renderCrypto();
    await published();
    const trail = screen.getByRole('navigation', { name: 'Breadcrumb' });
    expect(within(trail).getByRole('link', { name: 'Edges' })).toHaveAttribute('href', '/edges');
    expect(trail).toHaveTextContent(/^Edges.*Crypto Up\/Down$/);
    expect(screen.getByRole('heading', { level: 1, name: TITLE })).toBeInTheDocument();
    expect(screen.getByText(/^Short-horizon \(5 min – 1 d\) crypto markets: whether the price is a calibrated probability/)).toBeInTheDocument();
  });


  it('titles the browser tab after the page', async () => {
    renderCrypto();
    await published();
    await waitFor(() => expect(document.title).toBe('Crypto Up/Down · Polyscanner'));
  });


  it('dates the publication in the heading and offers the report, which it scrolls to instead of jumping', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user } = renderCrypto();
    await published();
    expect(screen.getByText('Published 2026-10-24')).toBeInTheDocument();
    const report = screen.getByRole('link', { name: 'Study report' });
    expect(report).toHaveAttribute('href', '#report');
    await user.click(report);
    expect(scroll).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
    expect(scroll.mock.contexts.at(-1)).toBe(document.getElementById('report'));
  });
});







// -----------------------------------------------------------
// The study's states
// -----------------------------------------------------------
//
// Before the study answers, while it is unpublished (404),
// and when its read fails.
// -----------------------------------------------------------

describe('CryptoUpDown — loading, unpublished and failed', () => {

  beforeEach(() => quietCharts());


  it('shows "Loading the study…" while the study is on its way, and no chip yet', async () => {
    given.hang('get', '/edges/crypto_updown');
    renderCrypto();
    expect(await screen.findByText('Loading the study…')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: TITLE })).toBeInTheDocument();
    expect(screen.queryByText(/^Published/)).toBeNull();
    expect(screen.queryByText('Study in progress')).toBeNull();
  });


  it('keeps the final layout while the study is unpublished: the notice and the "Study in progress" chip', async () => {
    given.error('get', '/edges/crypto_updown', 'no study crypto_updown', 404);
    renderCrypto();
    expect(await screen.findByText('Study in progress')).toBeInTheDocument();
    expect(screen.getByText(/^This page's study is still running\./)).toHaveTextContent(
      'This page\'s study is still running. The layout is final — the charts and tables fill in once the study is published to the edges API.',
    );
    expect(screen.queryByRole('link', { name: 'Study report' })).toBeNull();
  });


  it('shows the four placeholder tiles as "—" with what each will measure', async () => {
    given.error('get', '/edges/crypto_updown', 'no study crypto_updown', 404);
    renderCrypto();
    await screen.findByText('Study in progress');
    expect(tile('Market calibration')).toHaveTextContent(/^Market calibration—Mean \|realized − price\|$/);
    expect(tile('Binance fair value')).toHaveTextContent(/^Binance fair value—Whether it forecasts better than the market$/);
    expect(tile('Jump half-life')).toHaveTextContent(/^Jump half-life—How many seconds the price takes to catch up with Binance$/);
    expect(tile('Best rule')).toHaveTextContent(/^Best rule—Return per \$1 out of sample$/);
  });


  it('shows the two charts it will draw as pending frames', async () => {
    given.error('get', '/edges/crypto_updown', 'no study crypto_updown', 404);
    renderCrypto();
    await screen.findByText('Study in progress');
    for (const title of ['Calibration: market vs fair value', 'How fast the price catches up with Binance']) {
      const pending = card(title);
      expect(within(pending).getByText('Waiting for the study\'s data')).toBeInTheDocument();
      expect(within(pending).getByText('The chart appears once the study publishes its results.')).toBeInTheDocument();
    }
  });


  it('asks for no result table, no live window and no monitor row while the study is unpublished', async () => {
    given.error('get', '/edges/crypto_updown', 'no study crypto_updown', 404);
    const tables = given.capture('get', '/edges/:study/results/:name', {});
    const live = given.capture('get', '/updown/live', f.updownLive());
    const monitor = given.capture('get', '/updown/efficiency', f.updownEfficiency());
    renderCrypto();
    await screen.findByText('Study in progress');
    await settle(200);
    expect(tables).toHaveLength(0);
    expect(live).toHaveLength(0);
    expect(monitor).toHaveLength(0);
    expect(screen.queryByText(VERDICT)).toBeNull();
  });


  it('shows a failed study read with the backend\'s sentence and recovers on "Try again"', async () => {
    given.error('get', '/edges/crypto_updown', 'internal server error', 500);
    const { user } = renderCrypto();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(screen.queryByText('Study in progress')).toBeNull();
    given.json('get', '/edges/crypto_updown', studyDoc('crypto_updown'));
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await published()).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The verdict
// -----------------------------------------------------------
//
// The study's conclusion in words, qualitative on purpose
// — the numbers live in the tiles and charts.
// -----------------------------------------------------------

describe('CryptoUpDown — the verdict', () => {

  beforeEach(() => quietCharts());


  it('concludes "measured, but not tradable without sub-second infrastructure"', async () => {
    renderCrypto();
    const lead = await published();
    const verdict = lead.closest('section');
    expect(within(verdict).getByText('Verdict')).toBeInTheDocument();
    expect(verdict).toHaveTextContent('Measured, but not tradable without sub-second infrastructure.');
    expect(verdict).toHaveTextContent('There is no "Up" bias and no time-of-day effect; the profit flows from a long tail of small takers to a few hundred maker bots');
    expect(verdict).toHaveTextContent('These are research results, not investment advice; every latency is an upper bound');
  });
});







// -----------------------------------------------------------
// The headline tiles
// -----------------------------------------------------------
//
// Six numbers, each looked up in the study's tables at the
// headline setting (15 min, TEST) — a "—" and a fallback
// line when the row is missing, a skeleton while its table
// loads.
// -----------------------------------------------------------

describe('CryptoUpDown — the headline tiles', () => {

  beforeEach(() => quietCharts());


  it('reads the market\'s 15 min TEST calibration error in probability points', async () => {
    renderCrypto();
    await screen.findByText('0.1 pp');
    expect(tile('Market calibration')).toHaveTextContent(/^Market calibration0\.1 ppMean \|realized "Up" frequency − price\| · 15 min · TEST$/);
  });


  it('counts the horizons the fair value beats out of sample, with the 15 min Δ log-loss', async () => {
    renderCrypto();
    await screen.findByText('4 of 5');
    expect(tile('Binance fair value')).toHaveTextContent(/^Binance fair value4 of 5horizons where it beats the market out of sample · 15 min Δ log-loss −0\.0050$/);
  });


  it('gives the half-life of a fair-value jump for 5 min and 15 min windows', async () => {
    renderCrypto();
    await screen.findByText('~3.5 / 3.6 s');
    expect(tile('Jump half-life')).toHaveTextContent(/^Jump half-life~3\.5 \/ 3\.6 s5 min \/ 15 min · TEST · after a ≥ 10 pp fair-value jump$/);
  });


  it('shows what the fastest takers earn 1–2 s after a jump, with its CI', async () => {
    renderCrypto();
    await screen.findByText('+21.0%');
    expect(tile('Fastest takers')).toHaveTextContent(/^Fastest takers\+21\.0%per \$1 within 1–2 s of a jump \[\+18\.5%, \+23\.5%\] · 15 min · TEST$/);
  });


  it('shows the rule\'s net TEST return for 15 and 5 min, its ≥ 6 s twin, and marks it a latency race', async () => {
    renderCrypto();
    await screen.findByText('+17.1% / +6.4%');
    const rule = tile('Best rule');
    expect(rule).toHaveTextContent(/^Best ruleLatency race\+17\.1% \/ \+6\.4%TEST · 15 \/ 5 min per \$1 after fees; with a ≥ 6 s delay — \+4\.3% \/ −3\.1%$/);
    expect(within(rule).getByTitle('Measured, but not tradable without sub-second infrastructure')).toHaveTextContent('Latency race');
  });


  it('dates regime B as a V1-era fee read from the tape, never today\'s fee', async () => {
    renderCrypto();
    const value = await screen.findByText('B from 2026-03-31');
    expect(value).toHaveAttribute('title', 'The V1 exchange-era rate, recovered from the fill tape — not today\'s fee');
    expect(tile('V1-era fees (tape)')).toHaveTextContent(/0\.0722·\(1−p\): 3\.6% at 50¢ · since V2 \(2026-04-28\) fees are measured from the chain nightly$/);
  });


  it('takes the earliest regime-B start when the horizons switched on different days', async () => {
    answerTable('crypto_updown', 'fees_daily', (rows) => rows.map((row) => (row.horizon === '4h' && row.date === '2026-03-31' ? { ...row, date: '2026-03-29' } : row)));
    renderCrypto();
    expect(await screen.findByText('B from 2026-03-29')).toBeInTheDocument();
  });


  it('keeps the headline setting whatever the filter row shows', async () => {
    const { user } = renderCrypto();
    await screen.findByText('4 of 5');
    await pick(user, 'Horizon', '1 h', filterBar());
    await pick(user, 'Period', 'TRAIN · before 2026-02-01', filterBar());
    expect(tile('Market calibration')).toHaveTextContent('0.1 pp');
    expect(tile('Binance fair value')).toHaveTextContent('4 of 5');
    expect(tile('Jump half-life')).toHaveTextContent('~3.5 / 3.6 s');
  });


  it('shows "—" and the fallback lines when the tables hold none of the headline rows', async () => {
    for (const name of ROOT_TABLES) answerTable('crypto_updown', name, () => []);
    renderCrypto();
    await published();
    await waitFor(() => expect(tile('Best rule')).toHaveTextContent(/^Best ruleLatency race—TEST · 15 \/ 5 min per \$1 after fees$/));
    expect(tile('Market calibration')).toHaveTextContent(/^Market calibration—/);
    expect(tile('Binance fair value')).toHaveTextContent(/^Binance fair value—Horizons where it beats the market$/);
    expect(tile('Jump half-life')).toHaveTextContent(/^Jump half-life—5 min/);
    expect(tile('Fastest takers')).toHaveTextContent(/^Fastest takers—Stale-quote return$/);
    expect(tile('V1-era fees (tape)')).toHaveTextContent(/^V1-era fees \(tape\)—/);
  });


  it('shows a dash for the one horizon whose curve never reaches half', async () => {
    answerTable('crypto_updown', 'q2_event_response', (rows) => rows.map((row) => (row.horizon === '5m' ? { ...row, absorbed: Math.min(row.absorbed ?? 0, 0.4) } : row)));
    renderCrypto();
    expect(await screen.findByText('~— / 3.6 s')).toBeInTheDocument();
  });


  it('needs both horizons\' rule rows — one missing leaves the tile on "—"', async () => {
    answerTable('crypto_updown', 'q5_test', (rows) => rows.filter((row) => !(row.horizon === '5m' && row.slice === 'ALL' && row.D === 4)));
    renderCrypto();
    await published();
    await waitFor(() => expect(tile('Best rule')).toHaveTextContent(/Latency race—TEST · 15 \/ 5 min per \$1 after fees; with a ≥ 6 s delay — \+4\.3% \/ −3\.1%$/));
  });


  it('holds a skeleton in a tile — and no status chip — while its table is on its way', async () => {
    given.hang('get', '/edges/crypto_updown/results/q5_test');
    renderCrypto();
    await screen.findByText('4 of 5');
    const rule = tile('Best rule');
    // MUI's Skeleton has no role and no text — its class is the only handle
    expect(rule.querySelector('.MuiSkeleton-root')).not.toBeNull();
    expect(within(rule).queryByText('Latency race')).toBeNull();
    expect(rule).not.toHaveTextContent('TEST');
  });
});







// -----------------------------------------------------------
// Sections and the filter row
// -----------------------------------------------------------
//
// The headings with their anchors, the horizon × period
// selects, the jump links, and how the filters reach the
// sections.
// -----------------------------------------------------------

describe('CryptoUpDown — the sections and the filter row', () => {

  beforeEach(() => quietCharts());


  it('heads every section with its anchor, kicker, title and question, in page order', async () => {
    renderCrypto();
    await screen.findByRole('heading', { level: 2, name: 'How the markets are identified' });
    for (const [id, kicker, title, question] of HEADINGS) {
      const heading = sectionHeading(id);
      expect(heading, id).toHaveTextContent(`${title}${kicker}${question}`);
      expect(within(heading).getByRole('heading', { level: 2 })).toHaveTextContent(title);
    }
    const order = [...document.querySelectorAll('header[id]')].map((header) => header.id);
    expect(order).toEqual(HEADINGS.map(([id]) => id));
  });


  it('links every section below the filter row and the report — not the live and monitor sections above it', async () => {
    renderCrypto();
    await screen.findByRole('heading', { level: 2, name: 'How the markets are identified' });
    const links = within(screen.getByRole('navigation', { name: 'Study sections' })).getAllByRole('link');
    expect(links.map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
      ['Validation', '#validation'], ['Fair value', '#fair-value'], ['Latency', '#latency'], ['Rule', '#rule'],
      ['Biases', '#biases'], ['Wallets', '#wallets'], ['Fees', '#fees'], ['Identification', '#identification'],
      ['Coverage', '#coverage'], ['Report', '#report'],
    ]);
  });


  it('scrolls a section into view on its jump link, smoothly, leaving the address as it is', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user } = renderCrypto();
    await published();
    await user.click(within(screen.getByRole('navigation', { name: 'Study sections' })).getByRole('link', { name: 'Latency' }));
    expect(scroll).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
    expect(scroll.mock.contexts.at(-1)).toBe(sectionHeading('latency'));
    expect(window.location.hash).toBe('');
  });


  it('starts on 15 min windows out of sample and offers every horizon and both periods', async () => {
    const { user } = renderCrypto();
    await published();
    expect(select('Horizon', filterBar())).toHaveTextContent('15 min');
    expect(select('Period', filterBar())).toHaveTextContent('TEST · from 2026-02-01');
    expect(await optionsOf(user, 'Horizon', filterBar())).toEqual(['5 min', '15 min', '1 h', '4 h', '1 d']);
    expect(await optionsOf(user, 'Period', filterBar())).toEqual(['TEST · from 2026-02-01', 'TRAIN · before 2026-02-01']);
  });


  it('explains the chosen period under its select', async () => {
    const { user } = renderCrypto();
    await published();
    expect(within(filterBar()).getByText('Out of sample (until 2026-04-28) — the models were fitted on TRAIN')).toBeInTheDocument();
    await pick(user, 'Period', 'TRAIN · before 2026-02-01', filterBar());
    expect(within(filterBar()).getByText('In sample — where the models and rules were fitted')).toBeInTheDocument();
  });


  it('hands the chosen horizon and period to the sections — and to them only', async () => {
    const { user } = renderCrypto();
    await published();
    const calibration = await findCard('Calibration: market vs fair value');
    expect(within(calibration).getByText('15 min · TEST · 5% price bins')).toBeInTheDocument();
    await pick(user, 'Horizon', '1 h', filterBar());
    expect(within(calibration).getByText('1 h · TEST · 5% price bins')).toBeInTheDocument();
    await pick(user, 'Period', 'TRAIN · before 2026-02-01', filterBar());
    expect(within(card('How fast the price catches up with Binance')).getByText('Share of a fair-value jump priced in · TRAIN · 95% CI')).toBeInTheDocument();
    expect(select('Horizon', card('Live windows: Binance fair value vs market'))).toHaveTextContent('All');
  });


  it('mounts the live windows and the efficiency monitor above the filter row', async () => {
    renderCrypto();
    expect(await findCard('Live windows: Binance fair value vs market')).toBeInTheDocument();
    expect(await findCard('How much of a Binance jump the market absorbs')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The methods study
// -----------------------------------------------------------
//
// updown_identify: its section, jump link and report only
// once it is published; a link to its anchor scrolls to it.
// -----------------------------------------------------------

describe('CryptoUpDown — the methods study (updown_identify)', () => {

  beforeEach(() => quietCharts());


  it('shows the methods section, its jump link and its own report once the study is published', async () => {
    renderCrypto();
    expect(await screen.findByRole('heading', { level: 2, name: 'How the markets are identified' })).toBeInTheDocument();
    expect(within(screen.getByRole('navigation', { name: 'Study sections' })).getByRole('link', { name: 'Identification' })).toBeInTheDocument();
    expect(await findCard('Methods report')).toBeInTheDocument();
  });


  it('leaves the methods section, its link and its tables out while the study is unpublished', async () => {
    given.error('get', '/edges/updown_identify', 'no study updown_identify', 404);
    const identify = given.capture('get', '/edges/updown_identify/results/:name', {});
    renderCrypto();
    await published();
    await findCard('Data coverage');
    expect(screen.queryByRole('heading', { level: 2, name: 'How the markets are identified' })).toBeNull();
    expect(within(screen.getByRole('navigation', { name: 'Study sections' })).queryByRole('link', { name: 'Identification' })).toBeNull();
    expect(screen.queryByRole('heading', { level: 2, name: 'Methods report' })).toBeNull();
    expect(identify).toHaveLength(0);
  });


  it('leaves the methods section out, the rest of the page standing, when its study read fails', async () => {
    given.error('get', '/edges/updown_identify', 'internal server error', 500);
    renderCrypto();
    await published();
    await findCard('Data coverage');
    expect(screen.queryByRole('heading', { level: 2, name: 'How the markets are identified' })).toBeNull();
    expect(screen.queryByText(SAYS.server)).toBeNull();
  });


  it('scrolls to the methods section when the address names its anchor, once it has rendered', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    renderCrypto(`${ROUTE}#identification`);
    await screen.findByRole('heading', { level: 2, name: 'How the markets are identified' });
    await waitFor(() => expect(scroll.mock.contexts).toContain(sectionHeading('identification')));
    expect(scroll).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
  });
});







// -----------------------------------------------------------
// The result tables and the report
// -----------------------------------------------------------
//
// The bottom of the page: every table the study published,
// one at a time, and the study's own words.
// -----------------------------------------------------------

describe('CryptoUpDown — the result tables and the report', () => {

  beforeEach(() => quietCharts());


  it('offers every table of the study with its row count, the first one open', async () => {
    const { user } = renderCrypto();
    const browser = await findCard('Result tables');
    expect(select('Table', browser)).toHaveTextContent('coverage_tape (6)');
    const options = await optionsOf(user, 'Table', browser);
    expect(options).toHaveLength(21);
    expect(options.slice(0, 3)).toEqual(['coverage_tape (6)', 'fees_daily (18)', 'fees_residual_by_price (12)']);
    expect(options).toContain('q5_test (19)');
    expect(await within(browser).findByText(/^Showing 6 of 6 rows/)).toHaveTextContent('Showing 6 of 6 rows · file crypto_updown/results/coverage_tape.csv');
  });


  it('opens another table when it is picked', async () => {
    const { user } = renderCrypto();
    const browser = await findCard('Result tables');
    await within(browser).findByText(/^Showing 6 of 6 rows/);
    await pick(user, 'Table', 'q4_rank_buckets (5)', browser);
    expect(await within(browser).findByText(/^Showing 5 of 5 rows/)).toBeInTheDocument();
    expect(tableHeaders(within(browser).getByRole('table')).slice(0, 3)).toEqual(['vol_rank', 'n_wallets', 'usd_vol']);
  });


  it('closes the page with the study report, its summary open and the full findings folded', async () => {
    const { user } = renderCrypto();
    const report = await findCard('Study report');
    expect(within(report).getByText('crypto_updown — are Polymarket\'s short "Up or Down" crypto markets efficient? · published 2026-10-24 15:00')).toBeInTheDocument();
    expect(within(report).getByRole('button', { name: /^Summary/ })).toHaveAttribute('aria-expanded', 'true');
    expect(within(report).getByText('no automated strategy survived costs out of sample.', { exact: false })).toBeInTheDocument();
    const full = within(report).getByRole('button', { name: /^Full report/ });
    expect(full).toHaveAttribute('aria-expanded', 'false');
    await user.click(full);
    expect(within(report).getByText('Out-of-sample tests with event-clustered confidence intervals.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// A study document with hostile names
// -----------------------------------------------------------
//
// The contract's hostile-strings variant of the study
// document, looked at once the page is published and its
// tables are in: the page renders the markup as text, and
// every name stays inside its own path segment — the table
// browser asks the API's table route (whose 404 answers a
// name it does not know), never a path the API has no route
// for.
// -----------------------------------------------------------

describe('CryptoUpDown — a study document with hostile strings', () => {

  beforeEach(() => quietCharts());


  it('renders every hostile string as text', async () => {
    catchStrayRoutes();
    given.json('get', '/edges/crypto_updown', hostileStrings(studyDoc('crypto_updown')));
    renderCrypto();
    await published();
    await settle(300);
    expect(document.querySelector('script')).toBeNull();
    expect(document.querySelector('img[src="x"]')).toBeNull();
  });


  it('keeps a study or table name with "/" in it inside its own path segment — no request for a route the API does not have', async () => {
    const stray = catchStrayRoutes();
    given.json('get', '/edges/crypto_updown', hostileStrings(studyDoc('crypto_updown')));
    renderCrypto();
    await published();
    await settle(300);
    expect(stray).toEqual([]);
  });
});







// -----------------------------------------------------------
// Backend contracts — the two study documents
// -----------------------------------------------------------
//
// GET /edges/crypto_updown: a 404 is the unpublished page
// (its notice), every other failure the QueryError with a
// retry, loading the spinner. GET /edges/updown_identify
// only decides whether the methods section shows: a failure
// hides it and leaves the page standing.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/crypto_updown',
  fixture: studyDoc('crypto_updown'),
  route: ROUTE,
  render: () => { quietCharts(); renderCrypto(); },
  chrome: () => screen.getByRole('heading', { level: 1, name: TITLE }),
  loaded: async () => { expect(await published()).toBeInTheDocument(); },
  failed: async (says) => {
    if (says.summary === SAYS.notFound) {
      expect(await screen.findByText(/^This page's study is still running\./)).toBeInTheDocument();
      return;
    }
    await expectQueryError(says);
  },
  loading: () => screen.getByText('Loading the study…'),
});


describeEndpointContract({
  path: '/edges/updown_identify',
  fixture: studyDoc('updown_identify'),
  route: ROUTE,
  render: () => { quietCharts(); renderCrypto(); },
  chrome: () => screen.getByRole('heading', { level: 1, name: TITLE }),
  loaded: async () => { expect(await screen.findByRole('heading', { level: 2, name: 'How the markets are identified' })).toBeInTheDocument(); },
  failed: async () => {
    await published();
    await findCard('Data coverage');
    expect(screen.queryByRole('heading', { level: 2, name: 'How the markets are identified' })).toBeNull();
  },
  loading: () => screen.queryByRole('heading', { level: 2, name: 'How the markets are identified' }) === null,
});
