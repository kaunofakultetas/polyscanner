// -----------------------------------------------------------
//  [*] Tests — the system page's run history ("Run
//  history")
//
//  GET /control/jobs/runs as the panel shows it, newest
//  first: the run id, the job with how it started (the
//  schedule, or by hand and by whom), the status chip, the
//  start in local MM-DD HH:MM with the full time and its age
//  in the tooltip (the request time for a run not started
//  yet), the duration; the empty history; the loading
//  spinner, a first load that fails (the alert, the retry)
//  and a failed poll that keeps the list.
//
//  The job filter: every job of the overview offered next to
//  "All jobs", a pick asked of the API as ?name= with the
//  list reloading meanwhile, "All jobs" dropping the
//  parameter again.
//
//  The output: "Show" opens a run's row onto its output
//  tail, read on demand from GET /control/jobs/runs/{id} — its
//  arguments, the tail (or "(no output)"), the spinner, the
//  failure with its retry, the 404 of a run that is gone —
//  re-read every 5 s while the history says the run is open
//  and no longer once it says the run is final; "Hide"
//  closes it again; several rows open at once.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, within, waitFor } from '@testing-library/react';
import { given, apiError } from '../../support/backend/server';
import { settle } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { advance, panel, pollingClock } from '../../support/d/screen';
import { clearToasts, renderSystem, systemLoaded } from '../../support/d/system';


// The fixture's runs: a manual candles refresh still running,
// a clean signals rebuild and a failed reconciliation
const RUNNING = 12071;
const OK = 12070;
const FAILED = 12069;

// The tail of the failed run's output
const TRACEBACK = 'RpcError: eth_getLogs failed after 8 attempts';


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// history
// -----------------------------------------------------------
//
// The run history panel.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

const history = () => panel('Run history');







// -----------------------------------------------------------
// runRow
// -----------------------------------------------------------
//
// A run's row, found by the run id in its first column.
//
// Used by:
//   - outputOf, openOutput (below)
//   - the list and output tests
// -----------------------------------------------------------

const runRow = (id) => within(history()).getByText(String(id), { selector: 'span' }).closest('tr');







// -----------------------------------------------------------
// outputOf
// -----------------------------------------------------------
//
// The row that opens under a run's row with its output.
//
// Used by:
//   - the output tests
// -----------------------------------------------------------

const outputOf = (id) => runRow(id).nextElementSibling;







// -----------------------------------------------------------
// filterBox
// -----------------------------------------------------------
//
// The job filter — a MUI select, named by its label and its
// current choice.
//
// Used by:
//   - pickJob (below)
//   - the filter tests
// -----------------------------------------------------------

const filterBox = () => within(history()).getByRole('combobox', { name: /^Job/ });







// -----------------------------------------------------------
// loaded
// -----------------------------------------------------------
//
// Mounts the page and waits for the run history to be listed.
//
// Used by:
//   - the list and failure tests
// -----------------------------------------------------------

async function loaded() {
  renderSystem();
  await systemLoaded();
  await within(history()).findByText(String(RUNNING));
}







// -----------------------------------------------------------
// openOutput
// -----------------------------------------------------------
//
// Presses a run's "Show" and hands back the row that opens
// with its output.
//
// Used by:
//   - the output tests
// -----------------------------------------------------------

async function openOutput(user, id) {
  await user.click(within(runRow(id)).getByRole('button', { name: 'Show' }));
  return outputOf(id);
}







// -----------------------------------------------------------
// pickJob
// -----------------------------------------------------------
//
// Picks a job — or "All jobs" — in the job filter.
//
// Used by:
//   - the filter tests
// -----------------------------------------------------------

async function pickJob(user, name) {
  await user.click(filterBox());
  await user.click(await screen.findByRole('option', { name }));
}







// -----------------------------------------------------------
// The list
// -----------------------------------------------------------
//
// Every column of a run as the history lists it, and the
// empty history.
// -----------------------------------------------------------

describe('Run history — the list', () => {

  beforeEach(() => {
    freezeClock();
  });


  it('lists the newest runs first under its column headers, the start column explained as local time', async () => {
    await loaded();

    const headers = within(history()).getAllByRole('columnheader');
    expect(headers.map((header) => header.textContent)).toEqual(['#', 'Job', 'Status', 'Started', 'Duration', 'Output']);
    expect(headers[3]).toHaveAttribute('title', 'Local time (Europe/Vilnius)');
    expect(within(history()).getByText('The newest 50 runs')).toBeInTheDocument();
    const ids = within(history()).getAllByRole('row').slice(1).map((row) => row.cells[0].textContent);
    expect(ids).toEqual([String(RUNNING), String(OK), String(FAILED)]);
  });


  it('shows a manual run still running: by whom, "Running", its local start, no duration yet', async () => {
    await loaded();

    const row = runRow(RUNNING);
    expect(row.cells[1].textContent).toBe('refresh_candlesmanual · admin@polyscanner.test');
    expect(within(row.cells[1]).getByText('manual · admin@polyscanner.test')).toHaveAttribute('title', f.ADMIN_EMAIL);
    expect(row.cells[2].textContent).toBe('Running');
    expect(row.cells[3].textContent).toBe('10-26 13:56');
    expect(row.cells[3].firstChild).toHaveAttribute('title', '2026-10-26 13:56:00 · 4 min ago');
    expect(row.cells[4].textContent).toBe('—');
  });


  it('shows the finished cron runs: "scheduled", their outcome, start and duration', async () => {
    await loaded();

    expect([...runRow(OK).cells].slice(1, 5).map((cell) => cell.textContent)).toEqual(['refresh_signalsscheduled', 'Succeeded', '10-26 13:40', '1 min 35 s']);
    expect([...runRow(FAILED).cells].slice(1, 5).map((cell) => cell.textContent)).toEqual(['verify_ingestionscheduled', 'Failed', '10-26 06:00', '4 min 55 s']);
  });


  it('dates a run not started yet by its request, and names a status it does not know as sent', async () => {
    given.json('get', '/control/jobs/runs', {
      runs: [f.jobRun({ id: 12080, name: 'load_research', status: 'paused', trigger: 'manual', requested_by: null, requested_at: f.at(-30), started_at: null, finished_at: null, duration_s: null })],
    });
    renderSystem();
    await systemLoaded();
    await within(history()).findByText('12080');
    const row = runRow(12080);

    expect(row.cells[1].textContent).toBe('load_researchmanual');
    expect(row.cells[2].textContent).toBe('paused');
    expect(row.cells[3].textContent).toBe('10-26 13:59');
    expect(row.cells[3].firstChild).toHaveAttribute('title', '2026-10-26 13:59:30 · 30 s ago');
  });


  it('says "No runs yet" when no job has run yet', async () => {
    given.json('get', '/control/jobs/runs', { runs: [] });
    renderSystem();
    await systemLoaded();

    expect(await within(history()).findByText('No runs yet')).toBeInTheDocument();
    expect(within(history()).getByText('Once jobs have run, their history appears here.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures of the list
// -----------------------------------------------------------
//
// The spinner, a first load that fails and its retry, a later
// poll that fails.
// -----------------------------------------------------------

describe('Run history — loading and failures', () => {

  it('spins while the first list is on its way', async () => {
    given.hang('get', '/control/jobs/runs');
    renderSystem();
    await systemLoaded();

    expect(within(history()).getByRole('progressbar')).toBeInTheDocument();
    expect(within(history()).queryByRole('table')).toBeNull();
  });


  it("shows the red alert with the backend's sentence when the first list fails, and loads it on retry", async () => {
    pollingClock();
    given.sequence('get', '/control/jobs/runs', [
      { status: 400, body: apiError('limit must be between 1 and 200') },
      { body: f.jobRuns() },
    ]);
    const { user } = renderSystem();
    await systemLoaded();

    expect(await within(history()).findByText('Bad request')).toBeInTheDocument();
    expect(within(history()).getByText('limit must be between 1 and 200')).toBeInTheDocument();

    await user.click(within(history()).getByRole('button', { name: 'Try again' }));
    expect(await within(history()).findByText(String(RUNNING))).toBeInTheDocument();
    expect(within(history()).queryByText('Bad request')).toBeNull();
  });


  it('keeps the list and says nothing when a later poll fails', async () => {
    pollingClock();
    given.sequence('get', '/control/jobs/runs', [
      { body: f.jobRuns() },
      { status: 500, body: apiError('internal server error') },
    ]);
    await loaded();

    await advance(10000);

    expect(within(history()).getByText(String(FAILED))).toBeInTheDocument();
    expect(within(history()).queryByText('Server error')).toBeNull();
  });
});







// -----------------------------------------------------------
// The job filter
// -----------------------------------------------------------
//
// Every job of the overview to pick from, the ?name= it is
// asked with, the reload meanwhile.
// -----------------------------------------------------------

describe('Run history — the job filter', () => {

  it('offers every job of the overview next to "All jobs", which is chosen at first', async () => {
    const { user } = renderSystem();
    await systemLoaded();

    expect(filterBox()).toHaveTextContent('All jobs');
    await user.click(filterBox());

    const options = await screen.findAllByRole('option');
    expect(options.map((option) => option.textContent)).toEqual(['All jobs', ...f.controlOverview().jobs.map((job) => job.name)]);
  });


  it("asks the API for one job's runs as ?name=, and drops the parameter again for \"All jobs\"", async () => {
    const calls = given.capture('get', '/control/jobs/runs', ({ query }) => {
      const body = f.jobRuns();
      body.runs = body.runs.filter((run) => !query.get('name') || run.name === query.get('name'));
      return body;
    });
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(RUNNING));

    await pickJob(user, 'verify_ingestion');

    expect(await within(history()).findByText(String(FAILED))).toBeInTheDocument();
    await waitFor(() => expect(within(history()).queryByText(String(RUNNING))).toBeNull());
    expect(filterBox()).toHaveTextContent('verify_ingestion');
    expect(calls.at(-1).query).toEqual({ limit: '50', name: 'verify_ingestion' });

    await pickJob(user, 'All jobs');

    expect(await within(history()).findByText(String(RUNNING))).toBeInTheDocument();
    expect(calls.at(-1).query).toEqual({ limit: '50' });
  });


  it("shows the spinner, not the previous job's runs, while a picked job's list is on its way", async () => {
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(RUNNING));
    given.hang('get', '/control/jobs/runs');

    await pickJob(user, 'refresh_signals');

    await waitFor(() => expect(within(history()).getByRole('progressbar')).toBeInTheDocument());
    expect(within(history()).queryByText(String(RUNNING))).toBeNull();
  });


  it('says "No runs yet" for a job that never ran', async () => {
    const { user } = renderSystem();
    await systemLoaded();

    await pickJob(user, 'load_research');

    expect(await within(history()).findByText('No runs yet')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The output
// -----------------------------------------------------------
//
// A run's output tail, read when its row is opened — and re-
// read while the run is open.
// -----------------------------------------------------------

describe('Run history — the output', () => {

  it('opens a run onto its arguments and output tail, read only when asked for', async () => {
    const calls = given.capture('get', '/control/jobs/runs/:runId', f.jobRunDetail(RUNNING));
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(RUNNING));
    expect(calls).toHaveLength(0);

    const output = await openOutput(user, RUNNING);

    expect(await within(output).findByText('done')).toBeInTheDocument();
    expect(output).toHaveTextContent('Arguments: --since 2026-10-01');
    expect(calls.map((call) => call.params)).toEqual([{ runId: String(RUNNING) }]);
    expect(within(runRow(RUNNING)).getByRole('button', { name: 'Hide' })).toBeInTheDocument();
  });


  it("shows a failed run's traceback, and no arguments line for a run that had none", async () => {
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(FAILED));

    const output = await openOutput(user, FAILED);

    expect(await within(output).findByText(/RpcError: eth_getLogs failed after 8 attempts/)).toBeInTheDocument();
    expect(output.textContent).toContain('Traceback (most recent call last):');
    expect(output.textContent).toContain(TRACEBACK);
    expect(output.textContent).not.toContain('Arguments:');
  });


  it('says "(no output)" for a run that printed nothing', async () => {
    given.json('get', '/control/jobs/runs/:runId', { ...f.jobRunDetail(OK), output_tail: '' });
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(OK));

    const output = await openOutput(user, OK);

    expect(await within(output).findByText('(no output)')).toBeInTheDocument();
  });


  it('closes the output again with "Hide"', async () => {
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(OK));
    const output = await openOutput(user, OK);
    await within(output).findByText('done');

    await user.click(within(runRow(OK)).getByRole('button', { name: 'Hide' }));

    expect(within(runRow(OK)).getByRole('button', { name: 'Show' })).toBeInTheDocument();
    expect(within(history()).queryByText('done')).toBeNull();
  });


  it('keeps several runs open at once', async () => {
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(OK));

    const first = await openOutput(user, OK);
    const second = await openOutput(user, FAILED);

    expect(await within(first).findByText('done')).toBeInTheDocument();
    expect(await within(second).findByText(/RpcError/)).toBeInTheDocument();
  });


  it('spins in the open row while the output is on its way', async () => {
    given.hang('get', '/control/jobs/runs/:runId');
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(OK));

    const output = await openOutput(user, OK);

    expect(within(output).getByRole('progressbar')).toBeInTheDocument();
  });


  it("shows the alert in the open row when the output cannot be read, and reads it again on retry", async () => {
    given.sequence('get', '/control/jobs/runs/:runId', [
      { status: 500, body: apiError('internal server error') },
      { body: f.jobRunDetail(FAILED) },
    ]);
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(FAILED));

    const output = await openOutput(user, FAILED);
    expect(await within(output).findByText('Server error')).toBeInTheDocument();
    expect(within(output).getByText('internal server error')).toBeInTheDocument();

    await user.click(within(output).getByRole('button', { name: 'Try again' }));
    expect(await within(outputOf(FAILED)).findByText(/RpcError/)).toBeInTheDocument();
  });


  it('says "Not found" with the backend\'s sentence for a run that is gone', async () => {
    given.error('get', '/control/jobs/runs/:runId', `no job run ${OK}`, 404);
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(OK));

    const output = await openOutput(user, OK);

    expect(await within(output).findByText('Not found')).toBeInTheDocument();
    expect(within(output).getByText(`no job run ${OK}`)).toBeInTheDocument();
  });


  it('re-reads the output of a running run every 5 s', async () => {
    pollingClock();
    given.sequence('get', '/control/jobs/runs/:runId', [
      { body: { ...f.jobRunDetail(RUNNING), output_tail: 'hour 1 of 600' } },
      { body: { ...f.jobRunDetail(RUNNING), output_tail: 'hour 120 of 600' } },
    ]);
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(RUNNING));

    const output = await openOutput(user, RUNNING);
    expect(await within(output).findByText('hour 1 of 600')).toBeInTheDocument();

    await advance(5000);
    expect(await within(outputOf(RUNNING)).findByText('hour 120 of 600')).toBeInTheDocument();
  });


  it('reads the output of a finished run once', async () => {
    pollingClock();
    const calls = given.capture('get', '/control/jobs/runs/:runId', f.jobRunDetail(FAILED));
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(FAILED));

    await openOutput(user, FAILED);
    await vi.waitFor(() => expect(calls).toHaveLength(1));

    await advance(5000);
    await advance(5000);
    expect(calls).toHaveLength(1);
  });


  it('stops re-reading once the history says the run has finished', async () => {
    pollingClock();
    const finished = f.jobRuns();
    Object.assign(finished.runs[0], { status: 'ok', finished_at: f.at(5), duration_s: 245 });
    given.sequence('get', '/control/jobs/runs', [{ body: f.jobRuns() }, { body: finished }]);
    const calls = given.capture('get', '/control/jobs/runs/:runId', f.jobRunDetail(RUNNING));
    const { user } = renderSystem();
    await systemLoaded();
    await within(history()).findByText(String(RUNNING));
    await openOutput(user, RUNNING);
    await vi.waitFor(() => expect(calls).toHaveLength(1));

    await advance(10000);
    await waitFor(() => expect(runRow(RUNNING).cells[2]).toHaveTextContent('Succeeded'));
    await settle(100);
    const afterFinish = calls.length;

    await advance(5000);
    await advance(5000);
    expect(calls).toHaveLength(afterFinish);
  });
});
