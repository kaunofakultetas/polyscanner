// -----------------------------------------------------------
//  [*] Tests — Signals, the page (/edges/signals)
//
//  The signals research page as App's guard renders it,
//  against the backend double: the edges frame (breadcrumb,
//  heading, publication chip, report button, tab title); the
//  study's states — loading, unpublished (the notice, the
//  "—" tiles, and the live scanner already working beside
//  the pending key chart), failed with a retry, published;
//  the verdict; the six headline tiles, each read at the
//  headline setting (R daily scans, TEST) whatever the
//  filters say, with their "—" and fallback lines and their
//  status chip; the section headings with their anchors; the
//  sticky filter row (family × period with their hints, the
//  jump links) and how it reaches the sections; every result
//  table but the documented *_naive mistake; the report; and
//  the backend contract of the study document. The five
//  tables the root reads for its tiles have their contracts
//  in page-tables/; the sections' own behaviour is
//  in their own files.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect, vi } from 'vitest';
import { configure, screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { studyDoc } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, hostileStrings, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, card, catchStrayRoutes, findCard, optionsOf, pick, quietCharts, select, tile } from '../../../support/f/edges';
import * as f from '../../../support/backend/fixtures';
import Signals from '@/systemPages/AdminPages/Edges/Signals/Signals';


// A full page reads the session, its study and its tables
// and mounts every section before it first draws — seconds
// under jsdom, close to the suite's 5 s wait on a loaded
// machine — so this file waits up to 15 s, and gives a test
// a minute
configure({ asyncUtilTimeout: 15000 });
vi.setConfig({ testTimeout: 60000 });

// The page's heading and route
const TITLE = 'Signals';
const ROUTE = '/edges/signals';

// The verdict card's caption — the sign the published page is
// up (the scanner's banner leads with the verdict's words too)
const VERDICT = 'Verdict';

// The five tables the root reads for its tiles
const ROOT_TABLES = ['skill_persistence', 'robustness', 'freshness', 'backtest_summary', 'decay'];

// The section anchors and what each heading reads, in page
// order
const HEADINGS = [
  ['scanner', 'Live', 'Where the skilled wallets stand now', 'The skilled wallets\' positions and flows in live markets — recomputed every hour.'],
  ['freshness', 'Key chart', 'Where the flow helps', 'The flow\'s contribution to the forecast, by how long the market has gone without a trade.'],
  ['forecast', 'Forecast quality', 'What each layer adds', 'Price → recalibrated price → + the market\'s tape → + wallet flow, out of sample.'],
  ['flow', 'Features', 'What each flow means', 'Each flow feature on its own, at the same price, and without any model.'],
  ['skill', 'Skill', 'Does skill persist?', 'Whether the wallets that earned before keep earning later.'],
  ['decay', 'Latency', 'How fast the information is priced in', 'How much edge is left for someone who follows the skilled wallets a minute, five minutes or an hour later.'],
  ['test', 'Trading', 'Can it make money?', 'Every rule uses only information known before the decision and trades at a real price, fee included.'],
  ['robustness', 'Robustness', 'Is the result robust?', 'Other skilled sets, skill-only or generic-only flow, a walk-forward test.'],
  ['tables', 'Data', 'Result tables', 'Every table of the study, raw (the flawed first *_naive runs left out).'],
];







// -----------------------------------------------------------
// renderSignals
// -----------------------------------------------------------
//
// The page on its route, handed the session the way App's
// guard hands it.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderSignals() {
  return renderPage(<Signals authData={f.me()} />, { route: ROUTE, path: ROUTE });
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
// filterBar
// -----------------------------------------------------------
//
// The study's filter row: its selects sit beside the jump
// links' navigation (the scanner has selects of its own).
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

describe('Signals — the frame', () => {

  beforeEach(() => quietCharts());


  it('leads back to the edges home and names the page with its summary', async () => {
    renderSignals();
    await published();
    const trail = screen.getByRole('navigation', { name: 'Breadcrumb' });
    expect(within(trail).getByRole('link', { name: 'Edges' })).toHaveAttribute('href', '/edges');
    expect(trail).toHaveTextContent(/^Edges.*Signals$/);
    expect(screen.getByRole('heading', { level: 1, name: TITLE })).toBeInTheDocument();
    expect(screen.getByText(/^Whether skilled wallets' flow predicts outcomes better than the price/)).toBeInTheDocument();
  });


  it('titles the browser tab and dates the publication, with the report one click away', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user } = renderSignals();
    await published();
    await waitFor(() => expect(document.title).toBe('Signals · Polyscanner'));
    expect(screen.getByText('Published 2026-10-24')).toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Study report' }));
    expect(scroll.mock.contexts.at(-1)).toBe(document.getElementById('report'));
  });
});







// -----------------------------------------------------------
// The study's states
// -----------------------------------------------------------
//
// Before the study answers, while it is unpublished (404) —
// when the live scanner already works — and when its read
// fails.
// -----------------------------------------------------------

describe('Signals — loading, unpublished and failed', () => {

  beforeEach(() => quietCharts());


  it('shows "Loading the study…" while the study is on its way', async () => {
    given.hang('get', '/edges/signals');
    renderSignals();
    expect(await screen.findByText('Loading the study…')).toBeInTheDocument();
    expect(screen.queryByText(/^Published/)).toBeNull();
  });


  it('keeps the final layout while unpublished: the notice, the chip and the four "—" tiles', async () => {
    given.error('get', '/edges/signals', 'no study signals', 404);
    renderSignals();
    expect(await screen.findByText('Study in progress')).toBeInTheDocument();
    expect(screen.getByText(/^This page's study is still running\./)).toBeInTheDocument();
    expect(tile('Skill persistence')).toHaveTextContent(/^Skill persistence—Whether past results repeat$/);
    expect(tile('Flow contribution')).toHaveTextContent(/^Flow contribution—How much the forecast improves beyond the price$/);
    expect(tile('Trading test')).toHaveTextContent(/^Trading test—Return after costs, out of sample$/);
    expect(tile('Information half-life')).toHaveTextContent(/^Information half-life—How fast the price absorbs it$/);
  });


  it('runs the live scanner while unpublished, beside the pending key chart — and reads no result table', async () => {
    given.error('get', '/edges/signals', 'no study signals', 404);
    const tables = given.capture('get', '/edges/:study/results/:name', {});
    renderSignals();
    expect(await screen.findByRole('table', { name: 'Smart-money scanner' })).toBeInTheDocument();
    const pending = card('Where the flow helps: by the age of the last trade');
    expect(within(pending).getByText('Waiting for the study\'s data')).toBeInTheDocument();
    await settle(200);
    expect(tables).toHaveLength(0);
    expect(screen.queryByText(VERDICT)).toBeNull();
  });


  it('shows a failed study read with the backend\'s sentence and recovers on "Try again"', async () => {
    given.error('get', '/edges/signals', 'internal server error', 500);
    const { user } = renderSignals();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    given.json('get', '/edges/signals', studyDoc('signals'));
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await published()).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The verdict
// -----------------------------------------------------------
//
// The study's conclusion in plain words — analytics, not a
// strategy.
// -----------------------------------------------------------

describe('Signals — the verdict', () => {

  beforeEach(() => quietCharts());


  it('concludes the flow is analytics, not a strategy, and says what to use it for', async () => {
    renderSignals();
    const verdict = (await published()).closest('section');
    expect(verdict).toHaveTextContent(/^VerdictAnalytics, not a strategy\. /);
    expect(verdict).toHaveTextContent('No trading rule — neither the model\'s nor "follow the skilled" — makes money out of sample after costs');
    expect(verdict).toHaveTextContent('Recommendation: the skill score and the market flow panel — as analytics');
    expect(verdict).toHaveTextContent('These are research results, not investment advice.');
  });
});







// -----------------------------------------------------------
// The headline tiles
// -----------------------------------------------------------
//
// Six numbers at the headline setting (R daily scans, TEST),
// with "—" and a fallback line when the row is missing.
// -----------------------------------------------------------

describe('Signals — the headline tiles', () => {

  beforeEach(() => quietCharts());


  it('reads the Spearman range of skill persistence over every variant and date', async () => {
    renderSignals();
    await screen.findByText('0.05–0.14');
    expect(tile('Skill persistence')).toHaveTextContent(/^Skill persistence0\.05–0\.14Spearman: past skill vs future ROI · 27 variants × 3 dates$/);
  });


  it('reads the chosen variant\'s latest split for the top 5% future ROI', async () => {
    renderSignals();
    await screen.findByText('+0.84%');
    expect(tile('Top 5% future ROI')).toHaveTextContent(/^Top 5% future ROI\+0\.84%all eligible \+0\.41%, bottom 5% −0\.49% · 2025-01$/);
  });


  it('reads the flow\'s increment beyond price and tape', async () => {
    renderSignals();
    await screen.findByText('−0.75%');
    expect(tile('Flow beyond price')).toHaveTextContent(/^Flow beyond price−0\.75%log-loss −0\.0024 \[−0\.0029, −0\.0019\] · R · TEST$/);
  });


  it('reads the flow\'s gain in stale markets against fresh ones', async () => {
    renderSignals();
    await screen.findByText('−0.0074');
    expect(tile('In stale markets')).toHaveTextContent(/^In stale markets−0\.0074log-loss with no trade for > 24 h \(28% of rows\); ≤ 5 min — \+0\.0005$/);
  });


  it('marks the skilled-flow rule as losing, against the random benchmarks\' range', async () => {
    renderSignals();
    await screen.findByText('−11.5%');
    expect(tile('Follow the skilled')).toHaveTextContent(/^Follow the skilledLosing−11\.5%ROI after costs \[−15\.5%, −7\.4%\] · TEST · random −26%…−21%$/);
  });


  it('calls the rule "Not significant" when its interval reaches 0', async () => {
    answerTable('signals', 'backtest_summary', (rows) => rows.map((row) => (row.fam === 'R' && row.strategy === 'flow:fl_top_24h' && row.fee === 0.01 ? { ...row, roi_hi: 0.012 } : row)));
    renderSignals();
    await screen.findByText('−11.5%');
    expect(tile('Follow the skilled')).toHaveTextContent(/^Follow the skilledNot significant−11\.5%ROI after costs \[−15\.5%, \+1\.2%\]/);
  });


  it('reads the half-life of the skilled wallets\' information, with sports and crypto up/down beside it', async () => {
    renderSignals();
    await screen.findByText('≈ 4.6 min');
    expect(tile('Information half-life')).toHaveTextContent(/^Information half-life≈ 4\.6 minskilled trades · sports ≈ 9 s, crypto Up\/Down ≈ 10 s$/);
  });


  it('shows "—" and the fallback lines when the tables hold none of the headline rows', async () => {
    for (const name of ROOT_TABLES) answerTable('signals', name, () => []);
    renderSignals();
    await published();
    await waitFor(() => expect(tile('Follow the skilled')).toHaveTextContent(/^Follow the skilled—ROI after costs$/));
    expect(tile('Skill persistence')).toHaveTextContent(/^Skill persistence—Spearman/);
    expect(tile('Top 5% future ROI')).toHaveTextContent(/^Top 5% future ROI—New positions over the next 6 months$/);
    expect(tile('Flow beyond price')).toHaveTextContent(/^Flow beyond price—Change in log-loss$/);
    expect(tile('In stale markets')).toHaveTextContent(/^In stale markets—Flow contribution by the price's age$/);
    expect(tile('Information half-life')).toHaveTextContent(/^Information half-life—skilled trades · sports —, crypto Up\/Down —$/);
  });


  it('leaves the benchmarks out of the rule\'s line when the table has none', async () => {
    answerTable('signals', 'backtest_summary', (rows) => rows.filter((row) => !row.strategy.startsWith('flow:bench')));
    renderSignals();
    await screen.findByText('−11.5%');
    expect(tile('Follow the skilled')).toHaveTextContent(/ROI after costs \[−15\.5%, −7\.4%\] · TEST$/);
  });


  it('keeps the headline setting whatever the filter row shows', async () => {
    const { user } = renderSignals();
    await screen.findByText('−0.75%');
    await pick(user, 'Decision family', 'T — before the last trade', filterBar());
    await pick(user, 'Period', 'VALID · second half of 2025', filterBar());
    expect(tile('Flow beyond price')).toHaveTextContent('−0.75%');
    expect(tile('In stale markets')).toHaveTextContent('−0.0074');
  });


  it('holds skeletons in the tiles whose table is on its way', async () => {
    given.hang('get', '/edges/signals/results/decay');
    renderSignals();
    await screen.findByText('−0.75%');
    // MUI's Skeleton has no role and no text — its class is the only handle
    expect(tile('Information half-life').querySelector('.MuiSkeleton-root')).not.toBeNull();
  });
});







// -----------------------------------------------------------
// Sections and the filter row
// -----------------------------------------------------------
//
// The headings with their anchors, the family × period
// selects and the jump links.
// -----------------------------------------------------------

describe('Signals — the sections and the filter row', () => {

  beforeEach(() => quietCharts());


  it('heads every section with its anchor, kicker, title and question, in page order', async () => {
    renderSignals();
    await published();
    for (const [id, kicker, title, question] of HEADINGS) {
      expect(document.getElementById(id), id).toHaveTextContent(`${title}${kicker}${question}`);
    }
    expect([...document.querySelectorAll('header[id]')].map((header) => header.id)).toEqual(HEADINGS.map(([id]) => id));
  });


  it('links every section below the filter row and the report — not the scanner above it', async () => {
    renderSignals();
    await published();
    const links = within(screen.getByRole('navigation', { name: 'Study sections' })).getAllByRole('link');
    expect(links.map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
      ['Freshness', '#freshness'], ['Forecast', '#forecast'], ['Flow', '#flow'], ['Skill', '#skill'], ['Decay', '#decay'],
      ['Trading test', '#test'], ['Robustness', '#robustness'], ['Tables', '#tables'], ['Report', '#report'],
    ]);
  });


  it('starts on R daily scans, TEST, and offers the three families and both periods with their hints', async () => {
    const { user } = renderSignals();
    await published();
    expect(select('Decision family', filterBar())).toHaveTextContent('R — daily scans');
    expect(select('Period', filterBar())).toHaveTextContent('TEST · January–April 2026');
    expect(within(filterBar()).getByText('A random second every day — the sample a real scanner sees (tradable)')).toBeInTheDocument();
    expect(within(filterBar()).getByText('No modeling decision was made in this period')).toBeInTheDocument();
    expect(await optionsOf(user, 'Decision family', filterBar())).toEqual(['R — daily scans', 'T — before the last trade', 'U — crypto Up/Down']);
    expect(await optionsOf(user, 'Period', filterBar())).toEqual(['TEST · January–April 2026', 'VALID · second half of 2025']);
  });


  it('hands the family and the period to the sections and updates the hints', async () => {
    const { user } = renderSignals();
    await published();
    await pick(user, 'Decision family', 'T — before the last trade', filterBar());
    expect(within(filterBar()).getByText('Descriptive: 1 / 6 / 24 h before the last trade (future information)')).toBeInTheDocument();
    expect(within(card('Where the flow helps: by the age of the last trade')).getByText(/^Δ log-loss from adding the wallet flow · T — before the last trade · TEST/)).toBeInTheDocument();
    await pick(user, 'Period', 'VALID · second half of 2025', filterBar());
    expect(within(filterBar()).getByText('The model settings and rule thresholds were chosen here')).toBeInTheDocument();
    expect(within(card('Model ladder')).getByText(/· T — before the last trade · VALID ·/)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The result tables and the report
// -----------------------------------------------------------
//
// Every table but the *_naive first runs, and the study's
// own words.
// -----------------------------------------------------------

describe('Signals — the result tables and the report', () => {

  beforeEach(() => quietCharts());


  it('offers every result table but the documented *_naive mistake', async () => {
    const { user } = renderSignals();
    const browser = await findCard('Result tables');
    expect(select('Table', browser)).toHaveTextContent('backtest_equity (8)');
    const options = await optionsOf(user, 'Table', browser);
    expect(options).toHaveLength(12);
    expect(options.filter((option) => option.includes('naive'))).toEqual([]);
    expect(options).toContain('backtest_summary (11)');
  });


  it('closes the page with the study report', async () => {
    renderSignals();
    const report = await findCard('Study report');
    expect(within(report).getByText('Signals — does skilled / informed wallet flow predict outcomes beyond the price? · published 2026-10-24 15:00')).toBeInTheDocument();
    expect(within(report).getByRole('button', { name: /^Summary/ })).toHaveAttribute('aria-expanded', 'true');
  });
});







// -----------------------------------------------------------
// A study document with hostile names
// -----------------------------------------------------------
//
// The contract's hostile-strings variant of the study
// document, looked at once the page is published (see the
// crypto up/down page's twin): the markup renders as text,
// and every name stays inside its own path segment — never
// a request for a path the API has no route for.
// -----------------------------------------------------------

describe('Signals — a study document with hostile strings', () => {

  beforeEach(() => quietCharts());


  it('renders every hostile string as text', async () => {
    catchStrayRoutes();
    given.json('get', '/edges/signals', hostileStrings(studyDoc('signals')));
    renderSignals();
    await published();
    await settle(300);
    expect(document.querySelector('script')).toBeNull();
    expect(document.querySelector('img[src="x"]')).toBeNull();
  });


  it('keeps a study or table name with "/" in it inside its own path segment — no request for a route the API does not have', async () => {
    const stray = catchStrayRoutes();
    given.json('get', '/edges/signals', hostileStrings(studyDoc('signals')));
    renderSignals();
    await published();
    await settle(300);
    expect(stray).toEqual([]);
  });
});







// -----------------------------------------------------------
// Backend contract — the study document
// -----------------------------------------------------------
//
// GET /edges/signals: a 404 is the unpublished page (its
// notice, the live scanner), every other failure the
// QueryError with a retry, loading the spinner.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/signals',
  fixture: studyDoc('signals'),
  route: ROUTE,
  render: () => { quietCharts(); renderSignals(); },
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
