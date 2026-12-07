// -----------------------------------------------------------
//  [*] Tests — the system page's jobs panel ("Jobs")
//
//  The periodic jobs of the control overview as a table, in
//  the registry's order: each job's name and the app's own
//  description of it (the backend's description for a job
//  the app has no words for), its schedule in words with the
//  raw cron expression under it (every shape the panel
//  words, and the raw expression for every other — "Manual
//  only" for a manual-only job), the enable switch, the
//  state of its last run (status, age with the exact time as
//  tooltip, duration, "manual" for a manual one; "Running"
//  while it runs, "Not run yet" before the first run) and
//  "Run".
//
//  Then its two actions, each asserted to the exact request
//  and to nothing leaving before the confirm: switching a job
//  off and on (what a disabled job's cron runs become), and a
//  manual run — the plain dialog for a light job, the load
//  warning for the heavy ones, the note for a disabled one,
//  and the parameters form of the jobs that declare
//  parameters (refresh_candles' dates, since defaulting to a
//  week ago; load_research's study), whose values are read
//  when the dialog confirms, empty ones left out. A requested
//  run is followed in its row: queued, running, the outcome —
//  announced once, the button held until the run is final.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, within, fireEvent } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { advance, panel, pollingClock } from '../../support/d/screen';
import {
  captureReads, clearToasts, confirmAction, confirmation, expectToast, overviewWith, posted, queuedRun, renderSystem, systemLoaded, toastMessages, trail,
} from '../../support/d/system';


// The fixture's jobs in the registry's order, with the
// description and the schedule the panel shows for each
const JOBS = [
  ['attribute_pending', 'Assigns live fills to markets that discovery had not reached yet', 'Every 5 min', '*/5 * * * *'],
  ['categorize_markets', 'Assigns categories to newly traded markets', 'Every 10 min', '*/10 * * * *'],
  ['compress_backfilled', 'Compresses the fill chunks the V2 backfill has finished writing', 'Hourly at :20', '20 * * * *'],
  ['verify_ingestion', 'Reconciles random chain windows against the fills table', 'Daily at 04:15', '15 4 * * *'],
  ['rebuild_wallet_stats', 'Recomputes the wallets\' results, archetypes and scores', 'Daily at 05:30', '30 5 * * *'],
  ['refresh_signals', 'Recomputes the smart-money scanner: the skilled wallets\' positions and the 24 h flow in every live market', 'Hourly at :40', '40 * * * *'],
  ['identify_updown', 'Identifies the asset and window of newly created chain Up/Down markets from the creator account and the block time', 'Every 5 min', '*/5 * * * *'],
  ['refresh_candles', 'Materializes hourly candles for a chosen period', 'Manual only', null],
  ['load_research', 'Loads the research findings and result tables the edges pages show', 'Manual only', null],
];

// The run route and the id every queued run gets
const RUN = '/control/jobs/:name/run';
const RUN_ID = f.runQueued().job_run_id;

// The load warning of the heavy jobs
const HEAVY = 'This job may load the database for a while.';


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// jobRow
// -----------------------------------------------------------
//
// A job's row in the jobs table, found by the job's name in
// the first column.
//
// Used by:
//   - runButton (below)
//   - the table, run and tracking tests
// -----------------------------------------------------------

function jobRow(name) {
  return within(panel('Jobs')).getByText(name, { selector: 'div' }).closest('tr');
}







// -----------------------------------------------------------
// cellsOf
// -----------------------------------------------------------
//
// The texts of a row's cells, in column order.
//
// Used by:
//   - the last-run tests
// -----------------------------------------------------------

const cellsOf = (row) => [...row.cells].map((cell) => cell.textContent);







// -----------------------------------------------------------
// runButton
// -----------------------------------------------------------
//
// The "Run" button of a job's row.
//
// Used by:
//   - runDialog (below)
//   - the tests of a held button
// -----------------------------------------------------------

const runButton = (name) => within(jobRow(name)).getByRole('button', { name: 'Run' });







// -----------------------------------------------------------
// runDialog
// -----------------------------------------------------------
//
// Presses a job's "Run" and waits for the confirmation
// that asks to run it now.
//
// Used by:
//   - the run and tracking tests
// -----------------------------------------------------------

async function runDialog(user, name) {
  await user.click(runButton(name));
  return confirmation(`Run "${name}" now?`);
}







// -----------------------------------------------------------
// renderWithJob
// -----------------------------------------------------------
//
// Mounts the page with one job of the overview edited, and
// waits for it to land.
//
// Used by:
//   - the table and last-run tests
// -----------------------------------------------------------

async function renderWithJob(name, edit) {
  given.json('get', '/control/overview', overviewWith((body) => { edit(body.jobs.find((job) => job.name === name)); }));
  const rendered = renderSystem();
  await systemLoaded();
  return rendered;
}







// -----------------------------------------------------------
// The table
// -----------------------------------------------------------
//
// The jobs in the registry's order: names, descriptions,
// schedules in words and raw, the switches.
// -----------------------------------------------------------

describe('Jobs panel — the table', () => {

  it('lists the nine jobs in the registry\'s order, each with its own description', async () => {
    renderSystem();
    await systemLoaded();

    const box = panel('Jobs');
    expect(within(box).getByText('Periodic jobs (cron); the schedule is set in cron/crontab — here they are only enabled and run')).toBeInTheDocument();
    const rows = within(box).getAllByRole('row').slice(1);
    expect(rows.map((row) => row.cells[0].firstChild.firstChild.textContent)).toEqual(JOBS.map(([name]) => name));
    for (const [name, description] of JOBS) {
      expect(within(jobRow(name)).getByText(description)).toBeInTheDocument();
    }
  });


  it('heads its columns and explains in a tooltip where the schedule is set', async () => {
    renderSystem();
    await systemLoaded();

    const headers = within(panel('Jobs')).getAllByRole('columnheader');
    expect(headers.map((header) => header.textContent)).toEqual(['Job', 'Schedule', 'Enabled', 'Last run', '']);
    expect(headers[1]).toHaveAttribute('title', 'The cron expression from cron/crontab (server time); it can only be changed there');
  });


  it("shows the backend's own description for a job the app has no words for", async () => {
    await renderWithJob('attribute_pending', (job) => { Object.assign(job, { name: 'reindex_everything', description: 'Rebuild every index from scratch' }); });

    expect(within(jobRow('reindex_everything')).getByText('Rebuild every index from scratch')).toBeInTheDocument();
  });


  it('words every schedule and keeps the raw cron expression under it — none for a manual-only job', async () => {
    renderSystem();
    await systemLoaded();

    for (const [name, , words, raw] of JOBS) {
      const cell = jobRow(name).cells[1];
      expect(cell.firstChild.firstChild).toHaveTextContent(words);
      if (raw) expect(cell.firstChild.lastChild).toHaveTextContent(raw);
      else expect(cell.firstChild.children).toHaveLength(1);
    }
  });


  it.each([
    ['a weekly run', '0 3 * * 1'],
    ['a monthly run', '0 0 1 * *'],
    ['an hour range', '*/15 8-18 * * *'],
    ['six fields', '0 0 * * * *'],
  ])('shows %s raw, as the expression itself', async (_, expression) => {
    await renderWithJob('attribute_pending', (job) => { job.schedule = expression; });

    const cell = jobRow('attribute_pending').cells[1];
    expect(cell.firstChild.firstChild.textContent).toBe(expression);
    expect(cell.firstChild.lastChild.textContent).toBe(expression);
  });


  it('pads a daily time written with stray spaces and one-digit fields', async () => {
    await renderWithJob('attribute_pending', (job) => { job.schedule = ' 5 4 * * * '; });

    expect(jobRow('attribute_pending').cells[1].firstChild.firstChild.textContent).toBe('Daily at 04:05');
  });


  it('shows every job switched on, and a disabled one switched off', async () => {
    await renderWithJob('refresh_signals', (job) => { job.enabled = false; });

    for (const [name] of JOBS) {
      const toggle = within(jobRow(name)).getByRole('switch', { name: `${name} enabled` });
      if (name === 'refresh_signals') expect(toggle).not.toBeChecked();
      else expect(toggle).toBeChecked();
    }
  });
});







// -----------------------------------------------------------
// The last run
// -----------------------------------------------------------
//
// The "Last run" cell; the clock frozen at the
// fixtures' moment for the ages.
// -----------------------------------------------------------

describe('Jobs panel — the last run', () => {

  beforeEach(() => {
    freezeClock();
  });


  it('shows a finished cron run: its status, how long ago, how long it ran, the exact local time on hover', async () => {
    renderSystem();
    await systemLoaded();

    const cell = jobRow('attribute_pending').cells[3];
    expect(within(cell).getByText('Succeeded')).toBeInTheDocument();
    const when = within(cell).getByText(/^59 min ago/);
    expect(when.textContent).toBe('59 min ago · 30 s');
    expect(when).toHaveAttribute('title', '2026-10-26 13:00:35');
    expect(cellsOf(jobRow('categorize_markets'))[3]).toBe('Succeeded1 h ago · 30 s');
  });


  it('says "Not run yet" for the manual-only jobs that never ran', async () => {
    renderSystem();
    await systemLoaded();

    expect(within(jobRow('refresh_candles')).getByText('Not run yet')).toBeInTheDocument();
    expect(within(jobRow('load_research')).getByText('Not run yet')).toBeInTheDocument();
  });


  it('says "Running" while the job runs, whatever its last run was, and holds its "Run"', async () => {
    await renderWithJob('verify_ingestion', (job) => { job.running = true; });

    const row = jobRow('verify_ingestion');
    expect(cellsOf(row)[3]).toBe('Running');
    expect(runButton('verify_ingestion')).toBeDisabled();
    expect(runButton('attribute_pending')).toBeEnabled();
  });


  it.each([
    ['failed', 'Failed'],
    ['skipped', 'Skipped'],
    ['requested', 'Queued'],
    ['exploded', 'exploded'],
  ])('labels a last run that %s as "%s"', async (status, label) => {
    await renderWithJob('attribute_pending', (job) => { job.last_run.status = status; });

    expect(within(jobRow('attribute_pending').cells[3]).getByText(label)).toBeInTheDocument();
  });


  it('marks a manual run "manual"', async () => {
    await renderWithJob('attribute_pending', (job) => { job.last_run.trigger = 'manual'; job.last_run.requested_by = f.ADMIN_EMAIL; });

    expect(cellsOf(jobRow('attribute_pending'))[3]).toBe('Succeeded59 min ago · 30 s · manual');
  });


  it('dates a run still without a finish by its start, and leaves the duration out', async () => {
    await renderWithJob('attribute_pending', (job) => { Object.assign(job.last_run, { status: 'running', finished_at: null, duration_s: null, started_at: f.at(-125) }); });

    const when = within(jobRow('attribute_pending').cells[3]).getByText('2 min ago');
    expect(when).toHaveAttribute('title', '2026-10-26 13:57:55');
  });


  it('dates a run that has not started by when it was requested', async () => {
    await renderWithJob('attribute_pending', (job) => { Object.assign(job.last_run, { status: 'requested', finished_at: null, started_at: null, duration_s: null, requested_at: f.at(-30) }); });

    expect(within(jobRow('attribute_pending').cells[3]).getByText('30 s ago')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Switching a job off and on
// -----------------------------------------------------------
//
// A plain confirm each way, saying what the switch does to
// the job's cron runs.
// -----------------------------------------------------------

describe('Jobs panel — switching a job off and on', () => {

  it('asks before switching a job off — its cron runs will be skipped, a manual run still works', async () => {
    const calls = given.capture('post', '/control/jobs/:name', f.jobToggled('categorize_markets', false));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(within(jobRow('categorize_markets')).getByRole('switch', { name: 'categorize_markets enabled' }));
    const dialog = await confirmation('Disable "categorize_markets"?');
    expect(within(dialog).getByText('Its scheduled runs will be skipped (status "Skipped"); a manual run still works.')).toBeInTheDocument();
    expect(within(dialog).queryByRole('textbox')).toBeNull();
    expect(calls).toHaveLength(0);
    await confirmAction(user, { title: 'Disable "categorize_markets"?', confirm: 'Disable' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/categorize_markets', { enabled: false }]]);
    await expectToast('"categorize_markets" disabled');
  });


  it('switches a disabled job back on — it runs on its schedule again', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.jobs[5].enabled = false; }));
    const calls = given.capture('post', '/control/jobs/:name', f.jobToggled('refresh_signals', true));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(within(jobRow('refresh_signals')).getByRole('switch', { name: 'refresh_signals enabled' }));
    const dialog = await confirmation('Enable "refresh_signals"?');
    expect(within(dialog).getByText('The job runs on its schedule again.')).toBeInTheDocument();
    await confirmAction(user, { title: 'Enable "refresh_signals"?', confirm: 'Enable' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/refresh_signals', { enabled: true }]]);
    await expectToast('"refresh_signals" enabled');
  });


  it('shows the job switched off once the refresh after the action brings it', async () => {
    pollingClock();
    given.sequence('get', '/control/overview', [
      { body: f.controlOverview() },
      { body: overviewWith((body) => { body.jobs[1].enabled = false; }) },
    ]);
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(screen.getByRole('switch', { name: 'categorize_markets enabled' }));
    await confirmAction(user, { title: 'Disable "categorize_markets"?', confirm: 'Disable' });

    await expectToast('"categorize_markets" disabled');
    expect(screen.getByRole('switch', { name: 'categorize_markets enabled' })).not.toBeChecked();
  });
});







// -----------------------------------------------------------
// Running a job now
// -----------------------------------------------------------
//
// The run confirmation of each kind of job — light, heavy,
// disabled, with parameters — and the exact body it sends.
// -----------------------------------------------------------

describe('Jobs panel — running a job now', () => {

  it('asks before queueing a light job, with nothing more to say — and sends an empty body on the confirm', async () => {
    const calls = given.capture('post', RUN, f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    const dialog = await runDialog(user, 'attribute_pending');
    expect(within(dialog).getByText('The job is queued — the cron dispatcher starts it within ~1 min.')).toBeInTheDocument();
    expect(within(dialog).queryByText(HEAVY)).toBeNull();
    expect(within(dialog).queryByRole('textbox')).toBeNull();
    expect(calls).toHaveLength(0);
    await confirmAction(user, { title: 'Run "attribute_pending" now?', confirm: 'Run' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/attribute_pending/run', {}]]);
    await expectToast(`"attribute_pending" queued (#${RUN_ID})`);
  });


  it.each(['rebuild_wallet_stats', 'verify_ingestion'])('warns that %s may load the database', async (name) => {
    const { user } = renderSystem();
    await systemLoaded();

    const dialog = await runDialog(user, name);

    expect(within(dialog).getByText(HEAVY)).toBeInTheDocument();
  });


  it('notes that a disabled job still runs when started by hand', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.jobs[1].enabled = false; }));
    const { user } = renderSystem();
    await systemLoaded();

    const dialog = await runDialog(user, 'categorize_markets');

    expect(within(dialog).getByText('The job is disabled, but a manual run still works.')).toBeInTheDocument();
    expect(within(dialog).queryByText(HEAVY)).toBeNull();
  });


  it('offers refresh_candles its dates — since a week ago, until left empty — and sends only since', async () => {
    freezeClock();
    const calls = given.capture('post', RUN, f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    const dialog = await runDialog(user, 'refresh_candles');
    expect(within(dialog).getByLabelText('Since (date)')).toHaveValue('2026-10-19');
    expect(within(dialog).getByLabelText('Until (date, optional)')).toHaveValue('');
    expect(within(dialog).getByText(HEAVY)).toBeInTheDocument();
    await confirmAction(user, { title: 'Run "refresh_candles" now?', confirm: 'Run' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/refresh_candles/run', { since: '2026-10-19' }]]);
    await expectToast(`"refresh_candles" queued (#${RUN_ID})`);
  });


  it('sends the dates picked in the dialog — read when it confirms', async () => {
    const calls = given.capture('post', RUN, f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    const dialog = await runDialog(user, 'refresh_candles');
    fireEvent.change(within(dialog).getByLabelText('Since (date)'), { target: { value: '2026-10-01' } });
    fireEvent.change(within(dialog).getByLabelText('Until (date, optional)'), { target: { value: '2026-10-15' } });
    await confirmAction(user, { title: 'Run "refresh_candles" now?', confirm: 'Run' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/refresh_candles/run', { since: '2026-10-01', until: '2026-10-15' }]]);
  });


  it('leaves a cleared date out of the body', async () => {
    const calls = given.capture('post', RUN, f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    const dialog = await runDialog(user, 'refresh_candles');
    fireEvent.change(within(dialog).getByLabelText('Since (date)'), { target: { value: '' } });
    await confirmAction(user, { title: 'Run "refresh_candles" now?', confirm: 'Run' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/refresh_candles/run', {}]]);
  });


  it('offers load_research an empty study field, and sends no study for an empty one — every study is loaded', async () => {
    const calls = given.capture('post', RUN, f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    const dialog = await runDialog(user, 'load_research');
    expect(within(dialog).getByRole('textbox', { name: 'Study (empty for all)' })).toHaveValue('');
    expect(within(dialog).queryByText(HEAVY)).toBeNull();
    await confirmAction(user, { title: 'Run "load_research" now?', confirm: 'Run' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/load_research/run', {}]]);
  });


  it('sends the study typed into the load_research dialog', async () => {
    const calls = given.capture('post', RUN, f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    const dialog = await runDialog(user, 'load_research');
    await user.type(within(dialog).getByRole('textbox', { name: 'Study (empty for all)' }), 'calibration');
    await confirmAction(user, { title: 'Run "load_research" now?', confirm: 'Run' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/load_research/run', { study: 'calibration' }]]);
  });


  it('starts every run dialog with fresh values — what was typed before a cancel is gone', async () => {
    freezeClock();
    const calls = given.capture('post', RUN, f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    let dialog = await runDialog(user, 'refresh_candles');
    fireEvent.change(within(dialog).getByLabelText('Since (date)'), { target: { value: '2026-01-01' } });
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));

    dialog = await runDialog(user, 'refresh_candles');
    expect(within(dialog).getByLabelText('Since (date)')).toHaveValue('2026-10-19');
    await confirmAction(user, { title: 'Run "refresh_candles" now?', confirm: 'Run' });

    expect(posted(calls)).toEqual([['/django/api/control/jobs/refresh_candles/run', { since: '2026-10-19' }]]);
  });


  it("toasts the backend's refusal of a parameter the job does not take", async () => {
    given.error('post', RUN, 'refresh_candles takes no such parameter', 400);
    const { user } = renderSystem();
    await systemLoaded();

    await runDialog(user, 'refresh_candles');
    await confirmAction(user, { title: 'Run "refresh_candles" now?', confirm: 'Run' });

    await expectToast('Bad request: refresh_candles takes no such parameter');
    expect(within(jobRow('refresh_candles')).queryByText('Queued')).toBeNull();
  });
});







// -----------------------------------------------------------
// Following a requested run
// -----------------------------------------------------------
//
// The run tracker's trail in the job's row, its polls on fake
// intervals (every 3 s).
// -----------------------------------------------------------

describe('Jobs panel — following a requested run', () => {

  it('shows the queued run in its row at once and holds "Run" until it is final', async () => {
    pollingClock();
    const { user } = renderSystem();
    await systemLoaded();

    await runDialog(user, 'attribute_pending');
    await confirmAction(user, { title: 'Run "attribute_pending" now?', confirm: 'Run' });

    expect(trail(jobRow('attribute_pending'))).toEqual({
      steps: [['Queued', 'current'], ['Running', 'future'], ['Result', 'future']], id: `#${RUN_ID}`,
    });
    expect(runButton('attribute_pending')).toBeDisabled();
    expect(runButton('categorize_markets')).toBeEnabled();
  });


  it('follows the run from queued through running to its outcome, announces it once and refreshes the panels', async () => {
    pollingClock();
    given.sequence('get', '/control/jobs/runs/:runId', [
      { body: queuedRun('attribute_pending', { status: 'running', started_at: f.at(2) }) },
      { body: queuedRun('attribute_pending', { status: 'ok', started_at: f.at(2), finished_at: f.at(10), duration_s: 7.5 }) },
    ]);
    const reads = captureReads();
    const { user } = renderSystem();
    await systemLoaded();
    await runDialog(user, 'attribute_pending');
    await confirmAction(user, { title: 'Run "attribute_pending" now?', confirm: 'Run' });
    await vi.waitFor(() => expect([reads.overview.length, reads.runs.length, reads.audit.length]).toEqual([2, 2, 2]));

    await advance(3000);
    expect(trail(jobRow('attribute_pending')).steps).toEqual([['Queued', 'done'], ['Running', 'current'], ['Result', 'future']]);
    expect(runButton('attribute_pending')).toBeDisabled();

    await advance(3000);
    expect(trail(jobRow('attribute_pending'))).toEqual({
      steps: [['Queued', 'done'], ['Running', 'done'], ['Succeeded', 'done']], id: `#${RUN_ID} · 7.5 s`,
    });
    await expectToast('attribute_pending: succeeded in 7.5 s');
    expect(runButton('attribute_pending')).toBeEnabled();
    await vi.waitFor(() => expect([reads.overview.length, reads.runs.length, reads.audit.length]).toEqual([3, 3, 3]));

    await advance(3000);
    expect(toastMessages().filter((text) => text.startsWith('attribute_pending:'))).toEqual(['attribute_pending: succeeded in 7.5 s']);
  });


  it('marks a failed run red in its row and points to the run history for the output', async () => {
    pollingClock();
    given.json('get', '/control/jobs/runs/:runId', queuedRun('verify_ingestion', { status: 'failed', started_at: f.at(2), finished_at: f.at(40), duration_s: 38 }));
    const { user } = renderSystem();
    await systemLoaded();
    await runDialog(user, 'verify_ingestion');
    await confirmAction(user, { title: 'Run "verify_ingestion" now?', confirm: 'Run' });

    await advance(3000);

    expect(trail(jobRow('verify_ingestion'))).toEqual({
      steps: [['Queued', 'done'], ['Running', 'done'], ['Failed', 'failed']], id: `#${RUN_ID} · 38 s`,
    });
    await expectToast('verify_ingestion: failed — see the run history for its output');
  });


  it('keeps the followed run\'s trail in the row when the refreshed overview reports the job running', async () => {
    pollingClock();
    given.sequence('get', '/control/overview', [
      { body: f.controlOverview() },
      { body: overviewWith((body) => { body.jobs[0].running = true; }) },
    ]);
    const { user } = renderSystem();
    await systemLoaded();

    await runDialog(user, 'attribute_pending');
    await confirmAction(user, { title: 'Run "attribute_pending" now?', confirm: 'Run' });

    await expectToast(`"attribute_pending" queued (#${RUN_ID})`);
    expect(trail(jobRow('attribute_pending')).id).toBe(`#${RUN_ID}`);
    expect(cellsOf(jobRow('attribute_pending'))[3]).not.toBe('Running');
    expect(runButton('attribute_pending')).toBeDisabled();
  });
});
