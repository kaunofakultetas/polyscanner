// -----------------------------------------------------------
//  [*] Tests — the system page's maintenance panel
//  ("Maintenance")
//
//  Its four blocks against the control overview and their
//  actions, each asserted to the exact request and to nothing
//  leaving before the confirm:
//
//    the analytics aggregates — ready or still bootstrapping
//    (and the bootstrap steps done), no chip when the overview
//    is silent about them;
//
//    the compression policy — running or paused on purpose,
//    the job id, no policy at all; its switch needs
//    "compression" typed BOTH ways, switching it on explains
//    why it is off during the backfill, and the toast follows
//    what the backend answered, not what was asked;
//
//    the hourly candles — the watermark (age, local time), the
//    refresh form (since a week ago, until optional), the
//    dates in the confirmation, the request without an empty
//    until, the button held without a since and while the
//    queued refresh runs; the backend's refusal of a range;
//
//    the reconciliation — queued with an empty body and
//    followed under its button; its run is the
//    verify_ingestion job's, so the jobs table follows the
//    same run, both ways.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach } from 'vitest';
import { screen, within, fireEvent } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { advance, panel, pollingClock } from '../../support/d/screen';
import {
  clearToasts, confirmAction, confirmation, expectToast, overviewWith, posted, queuedRun, renderSystem, systemLoaded, trail,
} from '../../support/d/system';


// The id every queued run gets, and the trail of a run just
// queued
const RUN_ID = f.runQueued().job_run_id;
const QUEUED = { steps: [['Queued', 'current'], ['Running', 'future'], ['Result', 'future']], id: `#${RUN_ID}` };


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// block
// -----------------------------------------------------------
//
// One of the maintenance panel's four blocks, found by its
// title.
//
// Used by:
//   - refreshButton, reconcileButton (below)
//   - every test (below)
// -----------------------------------------------------------

function block(title) {
  return within(panel('Maintenance')).getByText(title, { selector: 'span' }).parentElement.parentElement;
}







// -----------------------------------------------------------
// compressionSwitch
// -----------------------------------------------------------
//
// The compression policy's switch.
//
// Used by:
//   - the compression tests
// -----------------------------------------------------------

const compressionSwitch = () => screen.getByRole('switch', { name: 'Compression policy' });







// -----------------------------------------------------------
// refreshButton
// -----------------------------------------------------------
//
// The candles block's "Refresh".
//
// Used by:
//   - the candles tests
// -----------------------------------------------------------

const refreshButton = () => within(block('Hourly candles')).getByRole('button', { name: 'Refresh' });







// -----------------------------------------------------------
// reconcileButton
// -----------------------------------------------------------
//
// The reconciliation block's "Run reconciliation".
//
// Used by:
//   - the reconciliation tests
// -----------------------------------------------------------

const reconcileButton = () => within(block('Reconciliation with the chain')).getByRole('button', { name: 'Run reconciliation' });







// -----------------------------------------------------------
// jobRow
// -----------------------------------------------------------
//
// A row of the jobs table — the runs queued here are followed
// there too.
//
// Used by:
//   - the candles and reconciliation tests
// -----------------------------------------------------------

const jobRow = (name) => within(panel('Jobs')).getByText(name, { selector: 'div' }).closest('tr');







// -----------------------------------------------------------
// renderWith
// -----------------------------------------------------------
//
// Mounts the page with the overview answered by an edited
// copy of the fixture, and waits for it to land.
//
// Used by:
//   - the block tests
// -----------------------------------------------------------

async function renderWith(edit) {
  given.json('get', '/control/overview', overviewWith(edit));
  const rendered = renderSystem();
  await systemLoaded();
  return rendered;
}







// -----------------------------------------------------------
// The analytics aggregates
// -----------------------------------------------------------
//
// Read-only: ready or still bootstrapping, and the steps
// done.
// -----------------------------------------------------------

describe('Maintenance panel — the analytics aggregates', () => {

  it('says the aggregates are ready and kept live, with the bootstrap steps done', async () => {
    renderSystem();
    await systemLoaded();

    expect(within(panel('Maintenance')).getByText('Analytics, compression, candles and reconciliation')).toBeInTheDocument();
    const analytics = block('Analytics aggregates');
    expect(within(analytics).getByText('Ready')).toBeInTheDocument();
    expect(within(analytics).getByText('Position and market statistics are kept live, in the same write transaction.')).toBeInTheDocument();
    expect(within(analytics).getByText('Steps done:')).toBeInTheDocument();
    expect([...analytics.querySelectorAll('code')].map((step) => step.textContent)).toEqual(['markets', 'wm0', 'wm1', 'wm2', 'wm3']);
  });


  it('says the bootstrap is still filling while the aggregates are not ready', async () => {
    await renderWith((body) => { body.analytics = { aggregates_ready: false, bootstrap_progress: ['markets'] }; });

    const analytics = block('Analytics aggregates');
    expect(within(analytics).getByText('Backfilling')).toBeInTheDocument();
    expect(within(analytics).getByText('The initial backfill from the fills archive is running; until it finishes, the market list, the holders and the leaderboard are incomplete.')).toBeInTheDocument();
    expect([...analytics.querySelectorAll('code')].map((step) => step.textContent)).toEqual(['markets']);
  });


  it('lists no steps before the first one is done', async () => {
    await renderWith((body) => { body.analytics = { aggregates_ready: false, bootstrap_progress: [] }; });

    expect(within(block('Analytics aggregates')).queryByText('Steps done:')).toBeNull();
  });


  it('shows no chip when the overview says nothing about the aggregates', async () => {
    await renderWith((body) => { delete body.analytics; });

    const analytics = block('Analytics aggregates');
    expect(within(analytics).queryByText('Ready')).toBeNull();
    expect(within(analytics).queryByText('Backfilling')).toBeNull();
  });
});







// -----------------------------------------------------------
// The compression policy
// -----------------------------------------------------------
//
// Its state and its switch — typed both ways, the toast
// following the answer.
// -----------------------------------------------------------

describe('Maintenance panel — the compression policy', () => {

  it('shows a running policy with its job id and the switch on', async () => {
    renderSystem();
    await systemLoaded();

    const compression = block('Fills compression');
    expect(within(compression).getByText('Running')).toBeInTheDocument();
    expect(compression).toHaveTextContent('The compression policy is running. (job #1000)');
    expect(compressionSwitch()).toBeChecked();
    expect(within(compression).getByText('Enabled')).toBeInTheDocument();
  });


  it('shows a policy paused on purpose while the backfill runs, the switch off', async () => {
    await renderWith((body) => { body.compression.scheduled = false; });

    const compression = block('Fills compression');
    expect(within(compression).getByText('Paused')).toBeInTheDocument();
    expect(compression).toHaveTextContent('Paused on purpose while the history backfill runs. (job #1000)');
    expect(compressionSwitch()).not.toBeChecked();
    expect(within(compression).getByText('Disabled')).toBeInTheDocument();
  });


  it('says there is no policy, with no switch to flip, when the database has none', async () => {
    await renderWith((body) => { body.compression = null; });

    const compression = block('Fills compression');
    expect(within(compression).getByText('There is no compression policy.')).toBeInTheDocument();
    expect(screen.queryByRole('switch', { name: 'Compression policy' })).toBeNull();
  });


  it('asks for "compression" to be typed before switching the policy off, and sends nothing before', async () => {
    const calls = given.capture('post', '/control/compression', f.compressionState(false));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(compressionSwitch());
    const dialog = await confirmation('Disable the compression policy?');
    expect(within(dialog).getByText('New fill chunks will no longer be compressed — the database will grow faster.')).toBeInTheDocument();
    expect(within(dialog).queryByText(/^While the V2-era/)).toBeNull();
    expect(within(dialog).getByRole('button', { name: 'Disable' })).toBeDisabled();
    expect(calls).toHaveLength(0);
    await confirmAction(user, { title: 'Disable the compression policy?', phrase: 'compression', confirm: 'Disable' });

    expect(posted(calls)).toEqual([['/django/api/control/compression', { enabled: false }]]);
    await expectToast('Compression disabled');
  });


  it('asks for "compression" to switch it back on too, and says why it is off during the backfill', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.compression.scheduled = false; }));
    const calls = given.capture('post', '/control/compression', f.compressionState(true));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(compressionSwitch());
    const dialog = await confirmation('Enable the compression policy?');
    expect(within(dialog).getByText('TimescaleDB starts compressing the older fill chunks.')).toBeInTheDocument();
    expect(within(dialog).getByText('While the V2-era fills backfill runs, compression must stay off: the backfill writes into old time ranges, and writing into compressed chunks is very slow. Enable it once the fills backfill has finished.')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Enable' })).toBeDisabled();
    await confirmAction(user, { title: 'Enable the compression policy?', phrase: 'compression', confirm: 'Enable' });

    expect(posted(calls)).toEqual([['/django/api/control/compression', { enabled: true }]]);
    await expectToast('Compression enabled');
  });


  it('toasts what the backend answered, not what was asked', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.compression.scheduled = false; }));
    given.json('post', '/control/compression', f.compressionState(false));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(compressionSwitch());
    await confirmAction(user, { title: 'Enable the compression policy?', phrase: 'compression', confirm: 'Enable' });

    await expectToast('Compression disabled');
  });


  it("toasts the backend's 404 when the policy is gone", async () => {
    given.error('post', '/control/compression', 'no compression policy on trades', 404);
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(compressionSwitch());
    await confirmAction(user, { title: 'Disable the compression policy?', phrase: 'compression', confirm: 'Disable' });

    await expectToast('Not found: no compression policy on trades');
  });
});







// -----------------------------------------------------------
// The hourly candles
// -----------------------------------------------------------
//
// The watermark, the refresh form, the exact request and the
// queued refresh followed.
// -----------------------------------------------------------

describe('Maintenance panel — the hourly candles', () => {

  it('shows how far the candles are materialized — the age in bold, the local time in its tooltip and after it', async () => {
    freezeClock();
    renderSystem();
    await systemLoaded();

    const candles = block('Hourly candles');
    expect(candles).toHaveTextContent('Materialized up to 1 h ago (2026-10-26 13:00)');
    expect(within(candles).getByText('1 h ago')).toHaveAttribute('title', '2026-10-26 13:00');
  });


  it('shows a dash when nothing is materialized yet', async () => {
    await renderWith((body) => { body.candles = null; });

    const candles = block('Hourly candles');
    expect(candles).toHaveTextContent('Materialized up to —');
    expect(candles.textContent).not.toMatch(/\(\d{4}-\d{2}-\d{2}/);
  });


  it('offers a refresh from a week ago until now', async () => {
    freezeClock();
    renderSystem();
    await systemLoaded();

    expect(screen.getByLabelText('Since')).toHaveValue('2026-10-19');
    expect(screen.getByLabelText('Until (optional)')).toHaveValue('');
    expect(refreshButton()).toBeEnabled();
  });


  it('names the range in the confirmation and queues the refresh with since only — nothing before the confirm', async () => {
    freezeClock();
    const calls = given.capture('post', '/control/candles/refresh', f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(refreshButton());
    const dialog = await confirmation('Refresh the hourly candles?');
    expect(within(dialog).getByText('Period: 2026-10-19 – now. The job is queued.')).toBeInTheDocument();
    expect(within(dialog).getByText('A long period may load the database for a while.')).toBeInTheDocument();
    expect(calls).toHaveLength(0);
    await confirmAction(user, { title: 'Refresh the hourly candles?', confirm: 'Refresh' });

    expect(posted(calls)).toEqual([['/django/api/control/candles/refresh', { since: '2026-10-19' }]]);
    await expectToast(`Candle refresh queued (#${RUN_ID})`);
  });


  it('sends both dates when until is picked, and names them in the confirmation', async () => {
    const calls = given.capture('post', '/control/candles/refresh', f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    fireEvent.change(screen.getByLabelText('Since'), { target: { value: '2026-10-01' } });
    fireEvent.change(screen.getByLabelText('Until (optional)'), { target: { value: '2026-10-15' } });
    await user.click(refreshButton());
    const dialog = await confirmation('Refresh the hourly candles?');
    expect(within(dialog).getByText('Period: 2026-10-01 – 2026-10-15. The job is queued.')).toBeInTheDocument();
    await confirmAction(user, { title: 'Refresh the hourly candles?', confirm: 'Refresh' });

    expect(posted(calls)).toEqual([['/django/api/control/candles/refresh', { since: '2026-10-01', until: '2026-10-15' }]]);
  });


  it('holds "Refresh" while since is empty', async () => {
    renderSystem();
    await systemLoaded();

    fireEvent.change(screen.getByLabelText('Since'), { target: { value: '' } });

    expect(refreshButton()).toBeDisabled();
  });


  it("toasts the backend's refusal of a range that ends before it starts, and follows no run", async () => {
    given.error('post', '/control/candles/refresh', 'until must be after since', 400);
    const { user } = renderSystem();
    await systemLoaded();

    fireEvent.change(screen.getByLabelText('Until (optional)'), { target: { value: '2026-01-01' } });
    await user.click(refreshButton());
    await confirmAction(user, { title: 'Refresh the hourly candles?', confirm: 'Refresh' });

    await expectToast('Bad request: until must be after since');
    expect(within(block('Hourly candles')).queryByText('Queued')).toBeNull();
    expect(refreshButton()).toBeEnabled();
  });


  it('follows the queued refresh under the form and in the jobs table, holding the button until it is final', async () => {
    pollingClock();
    given.sequence('get', '/control/jobs/runs/:runId', [
      { body: queuedRun('refresh_candles', { status: 'running', started_at: f.at(1) }) },
      { body: queuedRun('refresh_candles', { status: 'ok', started_at: f.at(1), finished_at: f.at(4), duration_s: 3.2 }) },
    ]);
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(refreshButton());
    await confirmAction(user, { title: 'Refresh the hourly candles?', confirm: 'Refresh' });
    expect(trail(block('Hourly candles'))).toEqual(QUEUED);
    expect(trail(jobRow('refresh_candles'))).toEqual(QUEUED);
    expect(refreshButton()).toBeDisabled();

    await advance(3000);
    expect(trail(block('Hourly candles')).steps).toEqual([['Queued', 'done'], ['Running', 'current'], ['Result', 'future']]);

    await advance(3000);
    expect(trail(block('Hourly candles'))).toEqual({ steps: [['Queued', 'done'], ['Running', 'done'], ['Succeeded', 'done']], id: `#${RUN_ID} · 3.2 s` });
    await expectToast('refresh_candles: succeeded in 3.2 s');
    expect(refreshButton()).toBeEnabled();
  });
});







// -----------------------------------------------------------
// The reconciliation
// -----------------------------------------------------------
//
// Queued with an empty body and followed — the same run as
// the verify_ingestion row's.
// -----------------------------------------------------------

describe('Maintenance panel — the reconciliation', () => {

  it('explains the check and queues verify_ingestion with an empty body after the confirm', async () => {
    const calls = given.capture('post', '/control/reconcile', f.runQueued());
    const { user } = renderSystem();
    await systemLoaded();

    expect(within(block('Reconciliation with the chain')).getByText('Checks that every chain event was recorded exactly once; the results are in the reconciliation history.')).toBeInTheDocument();
    await user.click(reconcileButton());
    const dialog = await confirmation('Run the reconciliation now?');
    expect(within(dialog).getByText('Random chain windows are fetched again from the RPC and compared with the fills table.')).toBeInTheDocument();
    expect(calls).toHaveLength(0);
    await confirmAction(user, { title: 'Run the reconciliation now?', confirm: 'Run' });

    expect(posted(calls)).toEqual([['/django/api/control/reconcile', {}]]);
    await expectToast(`Reconciliation queued (#${RUN_ID})`);
  });


  it("follows its run under the button and in verify_ingestion's row, both held until it is final", async () => {
    pollingClock();
    given.json('get', '/control/jobs/runs/:runId', queuedRun('verify_ingestion', { status: 'failed', started_at: f.at(1), finished_at: f.at(300), duration_s: 295 }));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(reconcileButton());
    await confirmAction(user, { title: 'Run the reconciliation now?', confirm: 'Run' });
    expect(trail(block('Reconciliation with the chain'))).toEqual(QUEUED);
    expect(trail(jobRow('verify_ingestion'))).toEqual(QUEUED);
    expect(reconcileButton()).toBeDisabled();
    expect(within(jobRow('verify_ingestion')).getByRole('button', { name: 'Run' })).toBeDisabled();

    await advance(3000);
    const failed = { steps: [['Queued', 'done'], ['Running', 'done'], ['Failed', 'failed']], id: `#${RUN_ID} · 4 min 55 s` };
    expect(trail(block('Reconciliation with the chain'))).toEqual(failed);
    expect(trail(jobRow('verify_ingestion'))).toEqual(failed);
    await expectToast('verify_ingestion: failed — see the run history for its output');
    expect(reconcileButton()).toBeEnabled();
  });


  it('shows a verify_ingestion run started from the jobs table under the reconcile button too', async () => {
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(within(jobRow('verify_ingestion')).getByRole('button', { name: 'Run' }));
    await confirmAction(user, { title: 'Run "verify_ingestion" now?', confirm: 'Run' });

    expect(trail(block('Reconciliation with the chain'))).toEqual(QUEUED);
    expect(reconcileButton()).toBeDisabled();
  });
});
