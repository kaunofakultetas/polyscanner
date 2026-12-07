// -----------------------------------------------------------
//  [*] Tests — the system page's audit log ("Audit log")
//
//  GET /control/audit as the panel shows it, newest first:
//  when (local time to the second, the age as tooltip), who,
//  the action in words with its machine name beside it
//  (every action the log knows, and an unknown one as sent),
//  its parameters as compact key=value text (nested values as
//  JSON, a dash for none), and the result — "Succeeded", or
//  "Failed" with the backend's reason when it gave one; a
//  dash for an entry without a user; the empty log; the
//  spinner, a first load that fails (the alert, the retry)
//  and a failed poll that keeps the entries.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach } from 'vitest';
import { within } from '@testing-library/react';
import { given, apiError } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { advance, panel, pollingClock } from '../../support/d/screen';
import { clearToasts, renderSystem, systemLoaded } from '../../support/d/system';


// Every action the log names, with its label
const ACTIONS = {
  login: 'Sign-in',
  login_failed: 'Failed sign-in',
  logout: 'Sign-out',
  job_toggle: 'Job switched on / off',
  job_run: 'Job run',
  stream_pause: 'Stream paused / resumed',
  segments_retry: 'Failed segments retried',
  reconcile: 'Reconciliation run',
  compression: 'Compression policy',
  candles_refresh: 'Candle refresh',
};


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// audit
// -----------------------------------------------------------
//
// The audit log panel.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

const audit = () => panel('Audit log');







// -----------------------------------------------------------
// rowsOf
// -----------------------------------------------------------
//
// The log's body rows, each as the texts of its cells.
//
// Used by:
//   - the entry tests
// -----------------------------------------------------------

const rowsOf = () => within(audit()).getAllByRole('row').slice(1).map((row) => [...row.cells].map((cell) => cell.textContent));







// -----------------------------------------------------------
// entry
// -----------------------------------------------------------
//
// One log entry as the API writes it — a successful login of
// the administrator a minute ago unless `fields` says
// otherwise.
//
// Used by:
//   - the entry tests
// -----------------------------------------------------------

const entry = (fields = {}) => ({ at: f.at(-60), user: f.ADMIN_EMAIL, action: 'login', params: {}, ok: true, detail: null, ...fields });







// -----------------------------------------------------------
// renderWith
// -----------------------------------------------------------
//
// Mounts the page with the log answered by the given entries,
// and waits for them to be listed.
//
// Used by:
//   - the entry tests
// -----------------------------------------------------------

async function renderWith(entries) {
  given.json('get', '/control/audit', { entries });
  renderSystem();
  await systemLoaded();
  await within(audit()).findAllByRole('row');
}







// -----------------------------------------------------------
// The entries
// -----------------------------------------------------------
//
// Every column of an entry, every action the log names, the
// empty log; the clock frozen for the ages.
// -----------------------------------------------------------

describe('Audit log — the entries', () => {

  beforeEach(() => {
    freezeClock();
  });


  it('heads its columns, the time explained as local', async () => {
    renderSystem();
    await systemLoaded();

    expect(within(audit()).getByText('Every control action and sign-in')).toBeInTheDocument();
    const headers = within(audit()).getAllByRole('columnheader');
    expect(headers.map((header) => header.textContent)).toEqual(['Time', 'User', 'Action', 'Parameters', 'Result']);
    expect(headers[0]).toHaveAttribute('title', 'Local time (Europe/Vilnius)');
  });


  it('lists the newest entries first: time, who, the action and its machine name, the parameters, the result', async () => {
    renderSystem();
    await systemLoaded();
    await within(audit()).findByText('Job run');

    expect(rowsOf()).toEqual([
      ['2026-10-26 13:55:00', f.ADMIN_EMAIL, 'Job runjob_run', 'name=refresh_candles, since=2026-10-01', 'Succeeded'],
      ['2026-10-26 13:45:00', f.ADMIN_EMAIL, 'Stream paused / resumedstream_pause', 'stream=fills, target=sideways, paused=true', 'Failed — body must be {"target": "live"|"backfill", "paused": bool}'],
      ['2026-10-26 13:00:00', f.ADMIN_EMAIL, 'Sign-inlogin', '—', 'Succeeded'],
      ['2026-10-26 12:58:20', 'someone@example.test', 'Failed sign-inlogin_failed', '—', 'Failed — unknown account'],
    ]);
  });


  it('puts the age of each entry in the tooltip of its time', async () => {
    renderSystem();
    await systemLoaded();

    expect(await within(audit()).findByText('2026-10-26 13:55:00')).toHaveAttribute('title', '5 min ago');
    expect(within(audit()).getByText('2026-10-26 12:58:20')).toHaveAttribute('title', '1 h ago');
  });


  it('names every action the log knows in words', async () => {
    await renderWith(Object.keys(ACTIONS).map((action, i) => entry({ action, at: f.at(-60 - i) })));

    expect(rowsOf().map((cells) => cells[2])).toEqual(Object.entries(ACTIONS).map(([action, label]) => `${label}${action}`));
  });


  it('shows an action it has no words for as sent', async () => {
    await renderWith([entry({ action: 'cache_flush' })]);

    expect(rowsOf()[0][2]).toBe('cache_flushcache_flush');
  });


  it('writes nested parameter values as JSON and lists every key in order', async () => {
    await renderWith([entry({ action: 'candles_refresh', params: { since: '2026-10-01', until: null, window: { from: 1, to: 2 }, dry: false } })]);

    expect(rowsOf()[0][3]).toBe('since=2026-10-01, until=null, window={"from":1,"to":2}, dry=false');
  });


  it('shows a dash for an entry without parameters or without a user', async () => {
    await renderWith([entry({ params: null, user: '' })]);

    expect(rowsOf()[0][1]).toBe('—');
    expect(rowsOf()[0][3]).toBe('—');
  });


  it('says only "Failed" for a failure the backend gave no reason for', async () => {
    await renderWith([entry({ action: 'logout', ok: false, detail: null })]);

    expect(rowsOf()[0][4]).toBe('Failed');
  });


  it('says "No records" for an empty log', async () => {
    given.json('get', '/control/audit', { entries: [] });
    renderSystem();
    await systemLoaded();

    expect(await within(audit()).findByText('No records')).toBeInTheDocument();
    expect(within(audit()).getByText('No actions yet.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// The spinner, a first load that fails and its retry, a later
// poll that fails.
// -----------------------------------------------------------

describe('Audit log — loading and failures', () => {

  it('spins while the first log is on its way', async () => {
    given.hang('get', '/control/audit');
    renderSystem();
    await systemLoaded();

    expect(within(audit()).getByRole('progressbar')).toBeInTheDocument();
    expect(within(audit()).queryByRole('table')).toBeNull();
  });


  it("shows the red alert with the backend's sentence when the first log fails, and loads it on retry", async () => {
    pollingClock();
    given.sequence('get', '/control/audit', [
      { status: 503, body: apiError('the query took too long — narrow the time window or the filters') },
      { body: f.auditLog() },
    ]);
    const { user } = renderSystem();
    await systemLoaded();

    expect(await within(audit()).findByText('The query took too long')).toBeInTheDocument();
    await user.click(within(audit()).getByRole('button', { name: 'Try again' }));

    expect(await within(audit()).findByText('Job run')).toBeInTheDocument();
    expect(within(audit()).queryByText('The query took too long')).toBeNull();
  });


  it('keeps the entries and says nothing when a later poll fails', async () => {
    pollingClock();
    given.sequence('get', '/control/audit', [
      { body: f.auditLog() },
      { error: true },
    ]);
    renderSystem();
    await systemLoaded();
    await within(audit()).findByText('Job run');

    await advance(10000);

    expect(within(audit()).getByText('Job run')).toBeInTheDocument();
    expect(within(audit()).queryByText('Could not reach the server. Check your connection and try again.')).toBeNull();
  });
});
