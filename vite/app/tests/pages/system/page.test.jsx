// -----------------------------------------------------------
//  [*] Tests — the system page (/system): the frame, its
//  polls and the daemon strip
//
//  The control panel as a whole against the backend double:
//  its heading and tab title, the refresh stamp, the loading
//  filler while the first overview is on its way, a first
//  load that fails (the red alert in place of the page, the
//  retry, nothing else drawn — not even the up/down monitor
//  is asked), a failed poll later on (the panels stay, the
//  alert joins them above the strip, the next good poll
//  clears it), the three sources polled every 10 s with the
//  parameters they are asked with (and the up/down monitor on
//  its own 60 s beat), the order the panels are laid out in,
//  and the six tiles of the daemon strip — the live daemon's
//  heartbeat, the chain head, the backfill workers, the
//  database size, the compression state and the candles
//  watermark — in every state the overview can put them in.
//
//  The panels themselves, the actions, the run tracker and
//  the backend contract matrices have files of their own in
//  this folder.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { given, apiError } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { advance, pollingClock, tile } from '../../support/d/screen';
import { captureReads, clearToasts, overviewWith, renderSystem, systemLoaded } from '../../support/d/system';


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// The frame
// -----------------------------------------------------------
//
// Heading, subtitle, tab title and the refresh stamp; the
// loading filler before the first overview.
// -----------------------------------------------------------

describe('System — the frame', () => {

  it('titles the page "System" with its subtitle, and names the tab after it', async () => {
    renderSystem();

    expect(await screen.findByRole('heading', { level: 1, name: 'System' })).toBeInTheDocument();
    expect(screen.getByText('Controls for the data streams, jobs and maintenance')).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe('System · Polyscanner'));
  });


  it('stamps the time of the last answer, local, and the 10 s refresh pace', async () => {
    freezeClock();
    renderSystem();
    await systemLoaded();

    expect(await screen.findByText('Updated 14:00:00')).toBeInTheDocument();
    expect(screen.getByText('· every 10 s')).toBeInTheDocument();
  });


  it('says "Loading the system status…" and draws no panel while the first overview is on its way', async () => {
    given.hang('get', '/control/overview');
    renderSystem();

    expect(await screen.findByText('Loading the system status…')).toBeInTheDocument();
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 2 })).toBeNull();
  });


  it('lays the panels out in their order: streams, up/down monitor, jobs, history, maintenance, reconciliation, configuration, audit', async () => {
    renderSystem();
    await systemLoaded();

    expect(screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent)).toEqual([
      'Streams', 'Crypto Up/Down monitoring', 'Jobs', 'Run history',
      'Maintenance', 'Reconciliation history', 'Configuration', 'Audit log',
    ]);
  });
});







// -----------------------------------------------------------
// A failing overview
// -----------------------------------------------------------
//
// The first load failing replaces the page with the alert; a
// later poll failing keeps the panels and adds the alert.
// -----------------------------------------------------------

describe('System — a failing overview', () => {

  it("shows the red alert with the backend's sentence in place of the page when the first overview fails", async () => {
    given.error('get', '/control/overview', 'internal server error', 500);
    renderSystem();

    expect(await screen.findByText('Server error')).toBeInTheDocument();
    expect(screen.getByText('internal server error')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'System' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 2 })).toBeNull();
    expect(screen.queryByText('Loading the system status…')).toBeNull();
  });


  it('does not even ask the up/down monitor while the overview has failed — its panel is not drawn', async () => {
    given.error('get', '/control/overview', 'internal server error', 500);
    const health = given.capture('get', '/updown/health', f.updownHealth());
    renderSystem();

    await screen.findByText('Server error');
    expect(health).toHaveLength(0);
  });


  it('draws the page once "Try again" brings the overview in', async () => {
    pollingClock();
    given.sequence('get', '/control/overview', [
      { status: 500, body: apiError('internal server error') },
      { body: f.controlOverview() },
    ]);
    const { user } = renderSystem();

    await user.click(await screen.findByRole('button', { name: 'Try again' }));

    await systemLoaded();
    expect(screen.queryByText('Server error')).toBeNull();
  });


  it('keeps every panel through a failed poll and shows the alert above the strip; the next good poll clears it', async () => {
    pollingClock();
    given.sequence('get', '/control/overview', [
      { body: f.controlOverview() },
      { status: 503, body: apiError('the query took too long — narrow the time window or the filters') },
      { body: f.controlOverview() },
    ]);
    renderSystem();
    await systemLoaded();

    await advance(10000);
    expect(await screen.findByText('The query took too long')).toBeInTheDocument();
    expect(screen.getByText('the query took too long — narrow the time window or the filters')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Streams' })).toBeInTheDocument();
    expect(tile('Chain head').value).toBe('#96,412,883');

    await advance(10000);
    await waitFor(() => expect(screen.queryByText('The query took too long')).toBeNull());
    expect(screen.getByRole('heading', { level: 2, name: 'Streams' })).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The polls
// -----------------------------------------------------------
//
// The overview, the run history and the audit log every
// 10 s; the up/down monitor every 60 s. Fake intervals.
// -----------------------------------------------------------

describe('System — the polls', () => {

  it('reads the overview, the newest 50 runs of every job and the newest 50 audit entries once on load', async () => {
    const reads = captureReads();
    renderSystem();
    await systemLoaded();

    await vi.waitFor(() => expect(reads.audit).toHaveLength(1));
    expect(reads.overview).toHaveLength(1);
    expect(reads.overview[0].query).toEqual({});
    expect(reads.runs).toHaveLength(1);
    expect(reads.runs[0].query).toEqual({ limit: '50' });
    expect(reads.audit[0].query).toEqual({ limit: '50' });
  });


  it('reads all three again every 10 s', async () => {
    pollingClock();
    const reads = captureReads();
    renderSystem();
    await systemLoaded();
    await vi.waitFor(() => expect(reads.audit).toHaveLength(1));

    await advance(10000);
    await vi.waitFor(() => expect([reads.overview.length, reads.runs.length, reads.audit.length]).toEqual([2, 2, 2]));

    await advance(10000);
    await vi.waitFor(() => expect([reads.overview.length, reads.runs.length, reads.audit.length]).toEqual([3, 3, 3]));
    expect(reads.runs.map((call) => call.query)).toEqual([{ limit: '50' }, { limit: '50' }, { limit: '50' }]);
  });


  it('asks the up/down monitor for the last 24 hours, and again only on its own 60 s beat', async () => {
    pollingClock();
    const health = given.capture('get', '/updown/health', f.updownHealth());
    renderSystem();
    await systemLoaded();
    await vi.waitFor(() => expect(health).toHaveLength(1));
    expect(health[0].query).toEqual({ hours: '24' });

    await advance(50000);
    expect(health).toHaveLength(1);

    await advance(10000);
    await vi.waitFor(() => expect(health).toHaveLength(2));
  });
});







// -----------------------------------------------------------
// The daemon strip
// -----------------------------------------------------------
//
// Six tiles read off the overview; the clock frozen at the
// fixtures' moment for the ages.
// -----------------------------------------------------------

describe('System — the daemon strip', () => {

  beforeEach(() => {
    freezeClock();
  });


  it('shows the live daemon alive, its last cycle "just now" and the exact time in the tooltip', async () => {
    renderSystem();
    await systemLoaded();

    expect(tile('Live daemon')).toMatchObject({ value: 'Running', status: 'Alive', sub: 'Last cycle just now', title: '2026-10-26 13:59:56' });
  });


  it('says "Not running" with the "Silent" chip for a silent daemon, and how long ago it last ticked', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.daemons.live = { alive: false, last_tick_at: f.at(-600) }; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Live daemon')).toMatchObject({ value: 'Not running', status: 'Silent', sub: 'Last cycle 10 min ago' });
  });


  it('says "No heartbeat yet" for a daemon that never reported', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.daemons = null; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Live daemon')).toMatchObject({ value: 'Not running', status: 'Silent', sub: 'No heartbeat yet', title: '—' });
  });


  it('shows the chain head the live daemon reported, with "#" and thousands separators', async () => {
    renderSystem();
    await systemLoaded();
    expect(tile('Chain head')).toMatchObject({ value: '#96,412,883', sub: 'As reported by the live daemon' });
  });


  it('reads "Unknown" for a head block the daemon has not reported', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.head_block = null; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Chain head').value).toBe('Unknown');
  });


  it('counts the backfill workers of both streams as "fills + discovery"', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.daemons.backfill = { fills: { workers: 3 }, discovery: { workers: 1 } }; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Backfill workers')).toMatchObject({ value: '3 + 1', sub: 'Fills + market discovery (last 5 min)' });
  });


  it('counts "0 + 0" when the overview names no backfill workers at all', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { delete body.daemons.backfill; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Backfill workers').value).toBe('0 + 0');
  });


  it('shows the database size in binary units and the trade count compact', async () => {
    renderSystem();
    await systemLoaded();

    expect(tile('Database')).toMatchObject({ value: '394.0 GB', sub: '~1.9B fills' });
  });


  it('shows dashes for a database the overview says nothing about', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.database = null; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Database')).toMatchObject({ value: '—', sub: '—' });
  });


  it('shows compression "Running" as the TimescaleDB policy while it is scheduled', async () => {
    renderSystem();
    await systemLoaded();

    expect(tile('Compression')).toMatchObject({ value: 'Running', sub: 'TimescaleDB policy' });
  });


  it('shows compression "Paused" and says it is paused on purpose while the backfill runs', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.compression.scheduled = false; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Compression')).toMatchObject({ value: 'Paused', sub: 'On purpose, while the backfill runs' });
  });


  it('shows a dash for compression when the database has no policy', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.compression = null; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Compression')).toMatchObject({ value: '—', sub: 'TimescaleDB policy' });
  });


  it('shows how far the candles are materialized — relative, and the local time under it', async () => {
    renderSystem();
    await systemLoaded();

    expect(tile('Candles')).toMatchObject({ value: '1 h ago', sub: 'Materialized up to 2026-10-26 13:00' });
  });


  it('says "Not materialized yet" before the first candles exist', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.candles = { materialized_until: null }; }));
    renderSystem();
    await systemLoaded();

    expect(tile('Candles')).toMatchObject({ value: '—', sub: 'Not materialized yet' });
  });
});
