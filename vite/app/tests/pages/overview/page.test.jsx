// -----------------------------------------------------------
//  [*] Tests — Overview page (route /)
//
//  The dashboard as a whole, mounted on "/" as the guard
//  renders it: the heading "Overview" with its subtitle, the
//  tab title, the overall badge — the backend's own verdict
//  in words ("System: Operational / Degraded / Down"),
//  "Unreachable" when no document came back at all,
//  "Checking…" before the first answer — with its sentence
//  as the tooltip; the refresh stamp (the time of the last
//  good answer in the viewer's zone, "every 15 s"); the
//  problems alert — none while ok, a warning listing the
//  backend's reasons when degraded, an error for the 503
//  "down" document and for an API that does not answer; the
//  key numbers (the trades estimate with the exact count on
//  hover, the database size, the chain head or "Unknown",
//  the rows written live and by the backfill, the
//  compression policy — paused on purpose during a backfill —
//  and how far the candles are materialized, with skeletons
//  while the control overview loads and dashes when it
//  fails); and the polling — /health every 15 s (a new
//  document replaces the old, a failed poll keeps the tiles
//  and says the API is unreachable until the next good one),
//  /control/overview every 30 s, the study list and the
//  scanner once.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { given } from '../../support/backend/server';
import { settle } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { section, tileOf } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import Overview from '@/systemPages/AdminPages/Overview/Overview';


// The timers the polling tests run on a fake clock — every
// one the page, the hooks and the library code schedule
// with, but not the microtask queue
const POLL_TIMERS = ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'];







// -----------------------------------------------------------
// renderOverview
// -----------------------------------------------------------
//
// Mounts the dashboard on "/" with the session as App passes
// it.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

const renderOverview = () => renderPage(<Overview authData={f.me()} />, { route: '/', path: '/' });







// -----------------------------------------------------------
// loaded
// -----------------------------------------------------------
//
// Waits for the badge to leave "Checking…" — the first
// /health answer, or its failure, has landed.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

const loaded = () => screen.findByText(/^System: (?!Checking)/);







// -----------------------------------------------------------
// badge
// -----------------------------------------------------------
//
// The overall status chip beside the heading.
//
// Used by:
//   - the heading, state and polling tests
// -----------------------------------------------------------

const badge = () => screen.getByText(/^System: /);







// -----------------------------------------------------------
// problems
// -----------------------------------------------------------
//
// The alert under the heading, or nothing while there is no
// problem to report.
//
// Used by:
//   - the state and polling tests
// -----------------------------------------------------------

const problems = () => within(screen.getByRole('main')).queryByRole('alert');







// -----------------------------------------------------------
// factOf
// -----------------------------------------------------------
//
// One line of "Key numbers": the whole row (label,
// hint, value) and its value box.
//
// Used by:
//   - the key-number tests
// -----------------------------------------------------------

function factOf(label) {
  const row = within(section('Key numbers')).getByText(label, { exact: true }).parentElement.parentElement;
  return { row, value: row.lastElementChild };
}







// -----------------------------------------------------------
// startPolling
// -----------------------------------------------------------
//
// Puts the page on a fake clock at FIXTURE_NOW that still
// moves with real time, so the double's answers and waitFor
// keep working while advance jumps the polls forward.
//
// Used by:
//   - the polling tests
// -----------------------------------------------------------

const startPolling = () => vi.useFakeTimers({ toFake: POLL_TIMERS, shouldAdvanceTime: true, now: f.FIXTURE_NOW });







// -----------------------------------------------------------
// advance
// -----------------------------------------------------------
//
// Moves the fake clock forward by `ms`, running every timer
// that falls due — the pages' polls among them — inside act.
//
// Used by:
//   - the polling tests
// -----------------------------------------------------------

const advance = (ms) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });







// -----------------------------------------------------------
// The heading
// -----------------------------------------------------------
//
// The title, the tab, the overall badge, and the refresh
// stamp before and after the first answer.
// -----------------------------------------------------------

describe('Overview — the heading', () => {

  it('is titled "Overview" with what the page is about', async () => {
    renderOverview();
    expect(screen.getByRole('heading', { level: 1, name: 'Overview' })).toBeInTheDocument();
    expect(screen.getByText('Data pipeline health, the history backfill and the platform\'s key figures')).toBeInTheDocument();
    await loaded();
  });


  it('titles the tab "Overview · Polyscanner"', async () => {
    renderOverview();
    await waitFor(() => expect(document.title).toBe('Overview · Polyscanner'));
    await loaded();
  });


  it('says "System: Operational" for a healthy pipeline, its sentence as the tooltip', async () => {
    renderOverview();
    await loaded();
    expect(badge()).toHaveTextContent('System: Operational');
    expect(badge()).toHaveAttribute('title', 'Data is flowing normally.');
  });


  it('says "System: Checking…" until the first document arrives', async () => {
    given.hang('get', '/health');
    renderOverview();
    await settle(100);
    expect(badge()).toHaveTextContent('System: Checking…');
    expect(badge()).toHaveAttribute('title', 'Waiting for the system status.');
    expect(problems()).toBeNull();
  });


  it('stamps the time of the last good answer in the viewer\'s zone, and the poll interval', async () => {
    freezeClock();
    renderOverview();
    await loaded();
    // FIXTURE_NOW is 12:00:00 UTC — 14:00:00 in Vilnius on 26 October
    expect(screen.getByText('Updated 14:00:00')).toHaveTextContent(/^Updated 14:00:00· every 15 s$/);
  });


  it('says "Loading…" in the stamp before the first answer', async () => {
    given.hang('get', '/health');
    renderOverview();
    await settle(100);
    expect(screen.getByText('Loading…')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The pipeline's state
// -----------------------------------------------------------
//
// The badge and the problems alert, from the backend's own
// verdict — or from its silence.
// -----------------------------------------------------------

describe('Overview — the pipeline\'s state', () => {

  it('shows no problems alert while everything works', async () => {
    renderOverview();
    await loaded();
    expect(problems()).toBeNull();
  });


  it('warns "Problems detected" for a degraded pipeline and lists the backend\'s reasons in its own words', async () => {
    given.json('get', '/health', f.healthDegraded());
    renderOverview();
    await loaded();
    expect(badge()).toHaveTextContent('System: Degraded');
    expect(badge()).toHaveAttribute('title', 'Problems detected — see the list.');
    const alert = problems();
    expect(alert).toHaveClass('MuiAlert-standardWarning');
    expect(within(alert).getByText('Problems detected')).toBeInTheDocument();
    expect(within(alert).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'fills live tail idle for 412 s',
      'fills live tail error: eth_getLogs timed out',
    ]);
  });


  it('reads the 503 "down" document: "System: Down" and the red "Database unreachable"', async () => {
    given.json('get', '/health', f.healthDown(), { status: 503 });
    renderOverview();
    await loaded();
    expect(badge()).toHaveTextContent('System: Down');
    expect(badge()).toHaveAttribute('title', 'The database is unreachable or does not answer in time.');
    const alert = problems();
    expect(alert).toHaveClass('MuiAlert-standardError');
    expect(within(alert).getByText('Database unreachable')).toBeInTheDocument();
    expect(within(alert).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['database unreachable']);
  });


  it.each([
    ['a dropped connection', () => given.networkError('get', '/health')],
    ["the proxy's HTML page while the API restarts", () => given.html('get', '/health')],
    ['a 500 that carries no health document', () => given.error('get', '/health', 'internal server error', 500)],
  ])('says the API is unreachable after %s, and that it will try again in 15 s', async (_, answer) => {
    answer();
    renderOverview();
    await loaded();
    expect(badge()).toHaveTextContent('System: Unreachable');
    expect(badge()).toHaveAttribute('title', 'The API does not answer — the system may be restarting.');
    const alert = problems();
    expect(alert).toHaveClass('MuiAlert-standardError');
    expect(within(alert).getByText('API unreachable')).toBeInTheDocument();
    expect(alert).toHaveTextContent('Could not get the system status — the server may be restarting. The page tries again every 15 s.');
  });


  it('keeps the frame and the other panels standing while the API is unreachable', async () => {
    given.networkError('get', '/health');
    renderOverview();
    await loaded();
    expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument();
    expect(section('History backfill')).toBeInTheDocument();
    expect(await within(section('Key numbers')).findByText('~1.9B')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The key numbers
// -----------------------------------------------------------
//
// "Key numbers" — from the control overview and
// from /health — loaded, loading, failed and paused.
// -----------------------------------------------------------

describe('Overview — the key numbers', () => {

  it('shows the trades stored as an estimate, the exact count as the tooltip', async () => {
    renderOverview();
    await within(section('Key numbers')).findByText('~1.9B');
    const trades = factOf('Trades in the database');
    expect(trades.value).toHaveTextContent('~1.9B');
    expect(trades.value).toHaveAttribute('title', '1,903,000,000');
    expect(trades.row).toHaveTextContent('Approximate count');
  });


  it('shows the database size in binary units, the chain head and how far the candles are materialized', async () => {
    renderOverview();
    await within(section('Key numbers')).findByText('~1.9B');
    expect(factOf('Database size').value).toHaveTextContent('394.0 GB');
    expect(factOf('Chain head').value).toHaveTextContent('#96,412,883');
    expect(factOf('Chain head').row).toHaveTextContent('As reported by the live-tail daemon');
    expect(factOf('Candles materialized up to').value).toHaveTextContent('2026-10-26 13:00');
  });


  it('shows the rows the live tails and the backfills wrote, per stream', async () => {
    renderOverview();
    await loaded();
    expect(factOf('Written live').value).toHaveTextContent('52.8M fills · 2.8M market events');
    expect(factOf('Written live').row).toHaveTextContent('Since the live tails started');
    expect(factOf('Written by the backfill').value).toHaveTextContent('798.8M fills · 14.9M market events');
  });


  it('says the compression policy runs', async () => {
    renderOverview();
    await loaded();
    expect(factOf('Compression policy').value).toHaveTextContent(/^Active$/);
    expect(factOf('Compression policy').row).not.toHaveTextContent('Paused on purpose');
  });


  it('says the compression is paused on purpose while the backfill writes', async () => {
    given.json('get', '/health', { ...f.health(), compression_policy: { job_id: 1000, scheduled: false } });
    renderOverview();
    await loaded();
    expect(factOf('Compression policy').value).toHaveTextContent(/^Paused$/);
    expect(factOf('Compression policy').row).toHaveTextContent('Paused on purpose while the backfill runs');
  });


  it('says "Unknown" while the live daemon has not reported a chain head', async () => {
    given.json('get', '/control/overview', { ...f.controlOverview(), head_block: null });
    renderOverview();
    await within(section('Key numbers')).findByText('~1.9B');
    expect(factOf('Chain head').value).toHaveTextContent('Unknown');
  });


  it('holds skeletons in the control overview\'s lines while it loads, the health lines already filled', async () => {
    given.hang('get', '/control/overview');
    renderOverview();
    await loaded();
    for (const label of ['Trades in the database', 'Database size', 'Chain head', 'Candles materialized up to']) {
      expect(factOf(label).value.querySelector('.MuiSkeleton-root'), label).not.toBeNull();
    }
    expect(factOf('Written live').value).toHaveTextContent('52.8M fills · 2.8M market events');
  });


  it('leaves dashes and "Unknown" when the control overview fails', async () => {
    given.error('get', '/control/overview', 'internal server error', 500);
    renderOverview();
    await loaded();
    await waitFor(() => expect(factOf('Chain head').value).toHaveTextContent('Unknown'));
    expect(factOf('Trades in the database').value).toHaveTextContent(/^—$/);
    expect(factOf('Database size').value).toHaveTextContent(/^—$/);
    expect(factOf('Candles materialized up to').value).toHaveTextContent(/^—$/);
  });


  it('leaves the health lines empty for the down document, which carries no streams', async () => {
    given.json('get', '/health', f.healthDown(), { status: 503 });
    renderOverview();
    await loaded();
    expect(factOf('Written live').value).toHaveTextContent('— fills · — market events');
    expect(factOf('Compression policy').value).toHaveTextContent(/^—$/);
  });
});







// -----------------------------------------------------------
// Polling
// -----------------------------------------------------------
//
// /health every 15 s, /control/overview every 30 s, the rest
// once. The navbar's health dot reads /health too (every
// 30 s), so the counts below include its reads.
// -----------------------------------------------------------

describe('Overview — polling', () => {

  it('asks /health again every 15 s', async () => {
    startPolling();
    const calls = given.capture('get', '/health', f.health());
    renderOverview();
    await loaded();
    // the page's first read and the navbar's
    await waitFor(() => expect(calls).toHaveLength(2));
    await advance(15000);
    // the page's own 15 s poll — the navbar polls every 30 s
    await waitFor(() => expect(calls).toHaveLength(3));
    await advance(15000);
    await waitFor(() => expect(calls).toHaveLength(5));
  });


  it('shows a new document from a poll in place of the old one', async () => {
    startPolling();
    renderOverview();
    await loaded();
    expect(badge()).toHaveTextContent('System: Operational');
    given.json('get', '/health', f.healthDegraded());
    await advance(15000);
    await waitFor(() => expect(badge()).toHaveTextContent('System: Degraded'));
    expect(within(problems()).getByText('Problems detected')).toBeInTheDocument();
    expect(within(tileOf('Fills stream').firstElementChild).getByText('Error')).toBeInTheDocument();
  });


  it('keeps the last document on screen when a poll fails, warns that the API is unreachable, and recovers on the next good poll', async () => {
    startPolling();
    renderOverview();
    await loaded();
    given.networkError('get', '/health');
    await advance(15000);
    await waitFor(() => expect(problems()).not.toBeNull());
    expect(within(problems()).getByText('API unreachable')).toBeInTheDocument();
    // the badge and the tiles still show the last document's verdict
    expect(badge()).toHaveTextContent('System: Operational');
    expect(within(tileOf('Fills stream').firstElementChild).getByText('Running')).toBeInTheDocument();
    given.json('get', '/health', f.health());
    await advance(15000);
    await waitFor(() => expect(problems()).toBeNull());
    expect(badge()).toHaveTextContent('System: Operational');
  });


  it('asks /control/overview every 30 s — sizing the database is not cheap', async () => {
    startPolling();
    const calls = given.capture('get', '/control/overview', f.controlOverview());
    renderOverview();
    await loaded();
    await waitFor(() => expect(calls).toHaveLength(1));
    await advance(15000);
    await settle();
    expect(calls).toHaveLength(1);
    await advance(15000);
    await waitFor(() => expect(calls).toHaveLength(2));
  });


  it('reads the study list and the scanner once', async () => {
    startPolling();
    const studies = given.capture('get', '/edges', { studies: [] });
    const scanner = given.capture('get', '/signals', f.signals());
    renderOverview();
    await loaded();
    await waitFor(() => expect(studies).toHaveLength(1));
    await advance(60000);
    await settle();
    expect(studies).toHaveLength(1);
    expect(scanner).toHaveLength(1);
  });
});
