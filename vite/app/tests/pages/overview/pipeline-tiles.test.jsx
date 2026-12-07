// -----------------------------------------------------------
//  [*] Tests — Overview: the six pipeline tiles
//  (PipelineTiles)
//
//  The first row of the dashboard, every tile read from one
//  /health document as the overview hands it over: the fills
//  and discovery live tails (the age of the last step, the
//  next block and the rows written, the exact time on hover,
//  the shared thresholds — Running under a minute, Lagging
//  under five, Stopped after that, Error whenever the tail
//  reports an error, Off for a stream switched off in the
//  configuration, None / Unknown without a tail or an age),
//  the freshness of the newest chain fill (Fresh under five
//  minutes, Lagging under half an hour, Stale, None new
//  without one), the newest reconciliation (its age, windows
//  and events, red with the missing / extra counts when it
//  found holes, "No reconciliation has run yet" before the
//  first),
//  the analytics aggregates (ready or still filling), the
//  database's latency and reachability — and the skeletons
//  while the first document is on its way, the four tiles
//  that link to /system, the degraded and the down documents
//  (the 503 "down" document has no streams: dashes, and no
//  claim about the aggregates it does not report).
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { given } from '../../support/backend/server';
import { settle } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { tileOf } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import Overview from '@/systemPages/AdminPages/Overview/Overview';
import PipelineTiles from '@/systemPages/AdminPages/Overview/PipelineTiles/PipelineTiles';


// The six tiles, in their order on the page
const TILES = ['Fills stream', 'Market discovery', 'Data freshness', 'Reconciliation', 'Analytics aggregates', 'Database'];







// -----------------------------------------------------------
// renderOverview
// -----------------------------------------------------------
//
// Mounts the page on "/" as the guard renders it, answering
// /health with the document given — the fixture's healthy
// one unless told otherwise — the clock frozen for the ages,
// and waits for the tiles to show it.
//
// Used by:
//   - every page-level test below
// -----------------------------------------------------------

async function renderOverview(health = f.health(), { status = 200 } = {}) {
  freezeClock();
  given.json('get', '/health', health, { status });
  const rendered = renderPage(<Overview authData={f.me()} />, { route: '/', path: '/' });
  await screen.findByText(/^System: (?!Checking)/);
  await settle();
  return rendered;
}







// -----------------------------------------------------------
// healthWith
// -----------------------------------------------------------
//
// A copy of the healthy document, edited by the test.
//
// Used by:
//   - the threshold and edge-case tests
// -----------------------------------------------------------

function healthWith(edit) {
  const body = f.health();
  edit(body);
  return body;
}







// -----------------------------------------------------------
// valueOf
// -----------------------------------------------------------
//
// A tile's big value — the line right under its label row.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

const valueOf = (label) => tileOf(label).children[1].textContent;







// -----------------------------------------------------------
// subOf
// -----------------------------------------------------------
//
// A tile's grey line under the value, or nothing when the
// tile shows none.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

const subOf = (label) => tileOf(label).children[2]?.textContent ?? null;







// -----------------------------------------------------------
// statusOf
// -----------------------------------------------------------
//
// A tile's status chip — the second box of its label row —
// or nothing when the tile shows none.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

const statusOf = (label) => tileOf(label).firstElementChild.children[1]?.textContent ?? null;







// -----------------------------------------------------------
// A healthy pipeline
// -----------------------------------------------------------
//
// The six tiles of the fixture's healthy document, and which
// of them lead to the system page.
// -----------------------------------------------------------

describe('PipelineTiles — a healthy pipeline', () => {

  it('shows the six tiles in order', async () => {
    await renderOverview();
    const labels = TILES.map((label) => tileOf(label));
    for (let i = 1; i < labels.length; i += 1) {
      expect(labels[i - 1].compareDocumentPosition(labels[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });


  it('Fills stream: the age of the fills tail\'s last step, its next block and the rows it wrote', async () => {
    await renderOverview();
    expect(valueOf('Fills stream')).toBe('just now');
    expect(statusOf('Fills stream')).toBe('Running');
    expect(subOf('Fills stream')).toBe('Block #96,412,881 · 52.8M rows since start');
    expect(tileOf('Fills stream').children[1]).toHaveAttribute('title', 'Last step 2026-10-26 13:59:56');
  });


  it('Market discovery: the discovery tail the same way', async () => {
    await renderOverview();
    expect(valueOf('Market discovery')).toBe('5 s ago');
    expect(statusOf('Market discovery')).toBe('Running');
    expect(subOf('Market discovery')).toBe('Block #96,412,881 · 2.8M rows since start');
    expect(tileOf('Market discovery').children[1]).toHaveAttribute('title', 'Last step 2026-10-26 13:59:55');
  });


  it('Data freshness: the age of the newest chain fill and its exact time', async () => {
    await renderOverview();
    expect(valueOf('Data freshness')).toBe('6 s ago');
    expect(statusOf('Data freshness')).toBe('Fresh');
    expect(subOf('Data freshness')).toBe('Latest chain fill 2026-10-26 13:59:54');
  });


  it('Reconciliation: when the newest reconciliation ran and how much it compared', async () => {
    await renderOverview();
    expect(valueOf('Reconciliation')).toBe('8 h ago');
    expect(statusOf('Reconciliation')).toBe('Matches');
    expect(subOf('Reconciliation')).toBe('20 windows · 41,230 events on chain');
    expect(tileOf('Reconciliation').children[1]).toHaveAttribute('title', '2026-10-26 06:00');
  });


  it('Analytics aggregates: ready and kept up to date live', async () => {
    await renderOverview();
    expect(valueOf('Analytics aggregates')).toBe('Ready');
    expect(statusOf('Analytics aggregates')).toBe('Live');
    expect(subOf('Analytics aggregates')).toBe('Positions and market stats are kept up to date live');
  });


  it('Database: reachable, with the round trip in whole milliseconds', async () => {
    await renderOverview();
    expect(valueOf('Database')).toBe('2 ms');
    expect(statusOf('Database')).toBe('Reachable');
    expect(subOf('Database')).toBe('Duration of the first query');
  });


  it('links the tiles whose control lives on the system page — the tails, the reconciliation, the aggregates', async () => {
    await renderOverview();
    for (const label of ['Fills stream', 'Market discovery', 'Reconciliation', 'Analytics aggregates']) {
      expect(tileOf(label).closest('a'), label).toHaveAttribute('href', '/system');
    }
    for (const label of ['Data freshness', 'Database']) {
      expect(tileOf(label).closest('a'), label).toBeNull();
    }
  });
});







// -----------------------------------------------------------
// The live tails
// -----------------------------------------------------------
//
// The shared thresholds (utils/health.js) — the same ones the
// navbar dot and the system page use.
// -----------------------------------------------------------

describe('PipelineTiles — the live tails', () => {

  it.each([
    [0, 'just now', 'Running'],
    [59, '59 s ago', 'Running'],
    [60, '1 min ago', 'Lagging'],
    [299, '4 min ago', 'Lagging'],
    [300, '5 min ago', 'Stopped'],
    [7200, '2 h ago', 'Stopped'],
  ])('a fills tail last stepping %i s ago reads "%s" and "%s"', async (age, shown, state) => {
    await renderOverview(healthWith((body) => { body.streams.fills.live.seconds_since_update = age; }));
    expect(valueOf('Fills stream')).toBe(shown);
    expect(statusOf('Fills stream')).toBe(state);
  });


  it('says "Error" whenever the tail reports an error, the error itself as the chip\'s tooltip', async () => {
    await renderOverview(f.healthDegraded());
    expect(statusOf('Fills stream')).toBe('Error');
    expect(within(tileOf('Fills stream').firstElementChild).getByText('Error').closest('[title]')).toHaveAttribute('title', 'eth_getLogs timed out');
    expect(valueOf('Fills stream')).toBe('6 min ago');
  });


  it('an error beats a fresh age: a tail that stepped a second ago with an error still reads "Error"', async () => {
    await renderOverview(healthWith((body) => { Object.assign(body.streams.discovery.live, { seconds_since_update: 1, last_error: 'rpc 429' }); }));
    expect(statusOf('Market discovery')).toBe('Error');
  });


  it('shows a stream switched off in the configuration as "Off" — no age, no block', async () => {
    await renderOverview(healthWith((body) => { body.streams.discovery.enabled = false; }));
    expect(valueOf('Market discovery')).toBe('—');
    expect(statusOf('Market discovery')).toBe('Off');
    expect(subOf('Market discovery')).toBe('Switched off in the configuration (DISCOVERY_ENABLED)');
  });


  it('says "No live tail" for a stream without a live tail', async () => {
    await renderOverview(healthWith((body) => { body.streams.discovery.live = null; }));
    expect(valueOf('Market discovery')).toBe('—');
    expect(statusOf('Market discovery')).toBe('None');
    expect(subOf('Market discovery')).toBe('No live tail');
  });


  it('says "Unknown" for a tail that has not reported its age', async () => {
    await renderOverview(healthWith((body) => { body.streams.fills.live.seconds_since_update = null; }));
    expect(valueOf('Fills stream')).toBe('—');
    expect(statusOf('Fills stream')).toBe('Unknown');
  });
});







// -----------------------------------------------------------
// Freshness, reconciliation, aggregates, database
// -----------------------------------------------------------
//
// The freshness thresholds, a reconciliation with holes or
// none yet, the bootstrapping aggregates, the latency.
// -----------------------------------------------------------

describe('PipelineTiles — freshness, reconciliation, aggregates and the database', () => {

  it.each([
    [299, '4 min ago', 'Fresh'],
    [300, '5 min ago', 'Lagging'],
    [1799, '29 min ago', 'Lagging'],
    [1800, '30 min ago', 'Stale'],
    [90000, '1 d ago', 'Stale'],
  ])('the newest chain fill %i s old reads "%s" and "%s"', async (age, shown, state) => {
    await renderOverview(healthWith((body) => { body.last_chain_trade = { time: f.at(-age), seconds_ago: age }; }));
    expect(valueOf('Data freshness')).toBe(shown);
    expect(statusOf('Data freshness')).toBe(state);
  });


  it('says no chain fill arrived within the last day', async () => {
    await renderOverview(healthWith((body) => { body.last_chain_trade = { time: null, seconds_ago: null }; }));
    expect(valueOf('Data freshness')).toBe('—');
    expect(statusOf('Data freshness')).toBe('None new');
    expect(subOf('Data freshness')).toBe('No chain fills in the last 24 h');
  });


  it('turns the reconciliation red with the missing and extra counts when it found holes', async () => {
    await renderOverview(healthWith((body) => { Object.assign(body.reconciliation, { ok: false, missing: 1204, extra: 3 }); }));
    expect(statusOf('Reconciliation')).toBe('1,204 missing · 3 extra');
    expect(within(tileOf('Reconciliation').firstElementChild).getByTestId('ErrorRoundedIcon')).toBeInTheDocument();
  });


  it('says the reconciliation has not run yet', async () => {
    await renderOverview(healthWith((body) => { body.reconciliation = null; }));
    expect(valueOf('Reconciliation')).toBe('—');
    expect(statusOf('Reconciliation')).toBe('None');
    expect(subOf('Reconciliation')).toBe('No reconciliation has run yet');
  });


  it('says the aggregates are still filling while they bootstrap', async () => {
    await renderOverview(healthWith((body) => { body.aggregates_ready = false; }));
    expect(valueOf('Analytics aggregates')).toBe('Preparing');
    expect(statusOf('Analytics aggregates')).toBe('Backfilling');
    expect(subOf('Analytics aggregates')).toBe('The initial backfill is running — the lists are incomplete for now');
  });


  it('rounds the latency to whole milliseconds', async () => {
    await renderOverview(healthWith((body) => { body.database.latency_ms = 12.6; }));
    expect(valueOf('Database')).toBe('13 ms');
  });
});







// -----------------------------------------------------------
// The degraded and the down documents
// -----------------------------------------------------------
//
// The backend's degraded verdict and the 503 document of an
// unreachable database, which carries no streams.
// -----------------------------------------------------------

describe('PipelineTiles — the degraded and the down documents', () => {

  it('shows the stuck fills tail of the degraded document as erroring and the data as late', async () => {
    await renderOverview(f.healthDegraded());
    expect(statusOf('Fills stream')).toBe('Error');
    expect(valueOf('Data freshness')).toBe('6 min ago');
    expect(statusOf('Data freshness')).toBe('Lagging');
    expect(statusOf('Market discovery')).toBe('Running');
  });


  it('shows dashes for everything the 503 "down" document does not carry, and the database as unreachable', async () => {
    await renderOverview(f.healthDown(), { status: 503 });
    expect(valueOf('Fills stream')).toBe('—');
    expect(statusOf('Fills stream')).toBe('None');
    expect(valueOf('Market discovery')).toBe('—');
    expect(valueOf('Data freshness')).toBe('—');
    expect(statusOf('Data freshness')).toBeNull();
    expect(valueOf('Reconciliation')).toBe('—');
    expect(valueOf('Analytics aggregates')).toBe('—');
    expect(statusOf('Analytics aggregates')).toBeNull();
    expect(valueOf('Database')).toBe('—');
    expect(statusOf('Database')).toBe('Unreachable');
  });


  it('claims nothing about the aggregates the down document does not report', async () => {
    await renderOverview(f.healthDown(), { status: 503 });
    expect(subOf('Analytics aggregates')).not.toBe('The initial backfill is running — the lists are incomplete for now');
  });
});







// -----------------------------------------------------------
// Loading
// -----------------------------------------------------------
//
// The tiles on their own: while the first document is on its
// way every tile keeps its shape with skeletons, and no chip
// or grey line claims anything yet.
// -----------------------------------------------------------

describe('PipelineTiles — loading', () => {

  it('shows a skeleton in every tile and no chip or grey line', () => {
    renderPage(<PipelineTiles health={null} loading />);
    for (const label of TILES) {
      const tile = tileOf(label);
      expect(tile.querySelectorAll('.MuiSkeleton-root').length, label).toBeGreaterThan(0);
      expect(tile.firstElementChild.children, label).toHaveLength(1);
    }
    expect(screen.queryByText('Running')).toBeNull();
  });


  it('holds the skeletons on the page while /health is on its way', async () => {
    given.hang('get', '/health');
    renderPage(<Overview authData={f.me()} />, { route: '/', path: '/' });
    await settle(100);
    expect(tileOf('Fills stream').querySelectorAll('.MuiSkeleton-root').length).toBeGreaterThan(0);
    expect(screen.getByText('System: Checking…')).toBeInTheDocument();
  });
});
