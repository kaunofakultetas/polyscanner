// -----------------------------------------------------------
//  [*] Tests — useJobRunTracker, the system page's run
//  tracker, on its own
//
//  The hook behind every "queued → running → result" trail
//  of /system, mounted in a probe that lists the runs it
//  follows next to a Toaster, its polls driven on fake
//  intervals: a tracked run shows as queued at once, without
//  a request; every 3 s each run that is not final is read
//  again from GET /control/jobs/runs/{id} — none while
//  nothing is open, none after unmount, never two polls at
//  once; a final run drops out of the polls, its outcome is
//  announced exactly once (green with the duration, red with
//  the pointer to the run history, neutral for a skipped
//  run) and the page's onFinished — the latest one it was
//  handed — runs once per poll that saw a run finish; a newer
//  run of the same job replaces the older one, and an answer
//  that arrives for the replaced run (or names another job)
//  is dropped; a failed read is tried again on the next tick
//  without a word; a lost session sends the page to /login.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { act, screen, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { Toaster } from 'react-hot-toast';
import { server, url, api, given, apiError } from '../../support/backend/server';
import { settle } from '../../support/backend/contract';
import { installLocationDouble } from '../../support/location';
import { renderPage } from '../../support/render';
import { advance, pollingClock } from '../../support/d/screen';
import { clearToasts, expectToast, queuedRun, toastMessages } from '../../support/d/system';
import useJobRunTracker from '@/systemPages/AdminPages/System/useJobRunTracker';


// The run detail route the tracker reads
const DETAIL = '/control/jobs/runs/:runId';


// Every test starts with no toast left over from the one
// before, and with the tracker's polls on fake intervals —
// the clock where the fixtures are timed
beforeEach(() => {
  clearToasts();
  pollingClock();
});







// -----------------------------------------------------------
// TrackerProbe
// -----------------------------------------------------------
//
// The hook with what the page builds on it made visible: one
// line per followed run (job, id, status) and the Toaster its
// announcements land in. `expose` hands the test the hook's
// track function.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

function TrackerProbe({ onFinished, expose }) {

  const { runs, track } = useJobRunTracker({ onFinished });
  expose(track);

  return (
    <>
      <Toaster />
      <ul aria-label="Followed runs">
        {Object.values(runs).map((run) => <li key={run.name}>{`${run.name} #${run.id}: ${run.status}`}</li>)}
      </ul>
    </>
  );
}







// -----------------------------------------------------------
// mount
// -----------------------------------------------------------
//
// Renders the probe and hands back its track function,
// wrapped in act, and the onFinished spy.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

function mount(onFinished = vi.fn()) {
  let trackFn;
  const rendered = renderPage(<TrackerProbe onFinished={onFinished} expose={(fn) => { trackFn = fn; }} />);
  const track = (id, name) => act(() => { trackFn(id, name); });
  return { ...rendered, track, onFinished };
}







// -----------------------------------------------------------
// followed
// -----------------------------------------------------------
//
// The probe's lines — one per followed run: its job, its id
// and its status.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

const followed = () => screen.queryAllByRole('listitem').map((item) => item.textContent);







// -----------------------------------------------------------
// detailOf
// -----------------------------------------------------------
//
// Answers each run id with the detail the test gives for it —
// the API's 404 for any other — and hands back every request.
//
// Used by:
//   - the following and stray-answer tests
// -----------------------------------------------------------

function detailOf(details) {
  return given.capture('get', DETAIL, ({ params }) => details[params.runId] ?? HttpResponse.json(apiError(`no job run ${params.runId}`), { status: 404 }));
}







// -----------------------------------------------------------
// holdDetails
// -----------------------------------------------------------
//
// Keeps every detail answer until the test releases it with a
// body, and lists the run ids asked for meanwhile.
//
// Used by:
//   - the replaced-run and overlap tests
// -----------------------------------------------------------

function holdDetails() {
  const held = { requests: [], release: null };
  server.use(http.get(url(api(DETAIL)), ({ params }) => {
    held.requests.push(params.runId);
    return new Promise((resolve) => {
      held.release = async (body) => {
        resolve(HttpResponse.json(body));
        await settle();
      };
    });
  }));
  return held;
}







// -----------------------------------------------------------
// Following a run
// -----------------------------------------------------------
//
// From queued to final: the 3 s polls, the announcement,
// onFinished, several runs, the unmount.
// -----------------------------------------------------------

describe('useJobRunTracker — following a run', () => {

  it('shows a tracked run as queued at once, without asking the API', async () => {
    const calls = detailOf({});
    const { track } = mount();

    await track(12072, 'verify_ingestion');

    expect(followed()).toEqual(['verify_ingestion #12072: requested']);
    expect(calls).toHaveLength(0);
  });


  it('reads an open run every 3 s and shows what it reports', async () => {
    const calls = detailOf({ 12072: queuedRun('verify_ingestion', { status: 'running', started_at: '2026-10-26T12:00:02Z' }) });
    const { track } = mount();
    await track(12072, 'verify_ingestion');

    await advance(2999);
    expect(calls).toHaveLength(0);
    await advance(1);
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    expect(new URL(calls[0].url).pathname).toBe('/django/api/control/jobs/runs/12072');
    await waitFor(() => expect(followed()).toEqual(['verify_ingestion #12072: running']));

    await advance(3000);
    await vi.waitFor(() => expect(calls).toHaveLength(2));
  });


  it('asks nothing while no run is followed', async () => {
    const calls = detailOf({});
    mount();

    await advance(9000);

    expect(calls).toHaveLength(0);
  });


  it('stops reading a run once it is final, and announces a success with its duration', async () => {
    const calls = detailOf({ 12072: queuedRun('verify_ingestion', { status: 'ok', duration_s: 295 }) });
    const { track } = mount();
    await track(12072, 'verify_ingestion');

    await advance(3000);
    await expectToast('verify_ingestion: succeeded in 4 min 55 s');
    expect(followed()).toEqual(['verify_ingestion #12072: ok']);

    await advance(9000);
    expect(calls).toHaveLength(1);
    expect(toastMessages()).toEqual(['verify_ingestion: succeeded in 4 min 55 s']);
  });


  it.each([
    ['a success without a duration', { status: 'ok' }, 'refresh_signals: succeeded'],
    ['a failure, pointing to the run history', { status: 'failed', duration_s: 12 }, 'refresh_signals: failed — see the run history for its output'],
    ['a skipped run', { status: 'skipped', duration_s: 0 }, 'refresh_signals: skipped'],
  ])('announces %s', async (_, fields, text) => {
    detailOf({ 12072: queuedRun('refresh_signals', fields) });
    const { track } = mount();
    await track(12072, 'refresh_signals');

    await advance(3000);

    await expectToast(text);
  });


  it('runs onFinished once, when the run finishes — not on the polls before', async () => {
    given.sequence('get', DETAIL, [
      { body: queuedRun('verify_ingestion', { status: 'running' }) },
      { body: queuedRun('verify_ingestion', { status: 'failed', duration_s: 40 }) },
    ]);
    const { track, onFinished } = mount();
    await track(12072, 'verify_ingestion');

    await advance(3000);
    await waitFor(() => expect(followed()).toEqual(['verify_ingestion #12072: running']));
    expect(onFinished).not.toHaveBeenCalled();

    await advance(3000);
    await waitFor(() => expect(followed()).toEqual(['verify_ingestion #12072: failed']));
    await vi.waitFor(() => expect(onFinished).toHaveBeenCalledTimes(1));

    await advance(6000);
    expect(onFinished).toHaveBeenCalledTimes(1);
  });


  it('calls the onFinished it was handed last', async () => {
    detailOf({ 12072: queuedRun('verify_ingestion', { status: 'ok', duration_s: 3 }) });
    const first = vi.fn();
    const latest = vi.fn();
    let trackFn;
    const { rerender } = renderPage(<TrackerProbe onFinished={first} expose={(fn) => { trackFn = fn; }} />);
    act(() => { trackFn(12072, 'verify_ingestion'); });
    rerender(<TrackerProbe onFinished={latest} expose={(fn) => { trackFn = fn; }} />);

    await advance(3000);

    await vi.waitFor(() => expect(latest).toHaveBeenCalledTimes(1));
    expect(first).not.toHaveBeenCalled();
  });


  it('announces a run only once, even when the same run is tracked again', async () => {
    detailOf({ 12072: queuedRun('verify_ingestion', { status: 'ok', duration_s: 3 }) });
    const { track, onFinished } = mount();
    await track(12072, 'verify_ingestion');
    await advance(3000);
    await expectToast('verify_ingestion: succeeded in 3 s');

    await track(12072, 'verify_ingestion');
    await advance(3000);
    await waitFor(() => expect(followed()).toEqual(['verify_ingestion #12072: ok']));

    expect(toastMessages()).toEqual(['verify_ingestion: succeeded in 3 s']);
    expect(onFinished).toHaveBeenCalledTimes(1);
  });


  it('reads every open run in one poll, and keeps following the open one when the other finishes', async () => {
    const calls = detailOf({
      12072: queuedRun('verify_ingestion', { status: 'running' }),
      12073: queuedRun('refresh_candles', { id: 12073, status: 'ok', duration_s: 2 }),
    });
    const { track } = mount();
    await track(12072, 'verify_ingestion');
    await track(12073, 'refresh_candles');

    await advance(3000);
    await vi.waitFor(() => expect(calls.map((call) => call.params.runId)).toEqual(['12072', '12073']));
    await waitFor(() => expect(followed()).toEqual(['verify_ingestion #12072: running', 'refresh_candles #12073: ok']));

    await advance(3000);
    await vi.waitFor(() => expect(calls.map((call) => call.params.runId)).toEqual(['12072', '12073', '12072']));
  });


  it('stops polling when the page closes', async () => {
    const calls = detailOf({ 12072: queuedRun('verify_ingestion', { status: 'running' }) });
    const { track, unmount } = mount();
    await track(12072, 'verify_ingestion');

    unmount();
    await advance(9000);

    expect(calls).toHaveLength(0);
  });
});







// -----------------------------------------------------------
// Replaced runs and stray answers
// -----------------------------------------------------------
//
// Answers that must not land: a replaced run's, another
// job's, and no two polls at once.
// -----------------------------------------------------------

describe('useJobRunTracker — replaced runs and stray answers', () => {

  it('follows only the newest run of a job — an older one is replaced and never read', async () => {
    const calls = detailOf({ 12080: queuedRun('verify_ingestion', { id: 12080, status: 'running' }) });
    const { track } = mount();
    await track(12072, 'verify_ingestion');
    await track(12080, 'verify_ingestion');

    expect(followed()).toEqual(['verify_ingestion #12080: requested']);
    await advance(3000);

    await vi.waitFor(() => expect(calls.map((call) => call.params.runId)).toEqual(['12080']));
  });


  it('drops the answer for a run that a newer run of the job replaced while it was on its way', async () => {
    const held = holdDetails();
    const { track, onFinished } = mount();
    await track(12072, 'verify_ingestion');
    await advance(3000);
    await vi.waitFor(() => expect(held.requests).toEqual(['12072']));

    await track(12080, 'verify_ingestion');
    await act(async () => { await held.release(queuedRun('verify_ingestion', { status: 'ok', duration_s: 9 })); });

    expect(followed()).toEqual(['verify_ingestion #12080: requested']);
    expect(toastMessages()).toEqual([]);
    expect(onFinished).not.toHaveBeenCalled();
  });


  it('drops an answer that names another job — the run stays queued and is asked again', async () => {
    const calls = detailOf({ 12072: queuedRun('rebuild_wallet_stats', { status: 'ok', duration_s: 9 }) });
    const { track } = mount();
    await track(12072, 'verify_ingestion');

    await advance(3000);
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    await settle();
    expect(followed()).toEqual(['verify_ingestion #12072: requested']);
    expect(toastMessages()).toEqual([]);

    await advance(3000);
    await vi.waitFor(() => expect(calls).toHaveLength(2));
  });


  it('never starts a poll while the previous one is still waiting for its answer', async () => {
    const held = holdDetails();
    const { track } = mount();
    await track(12072, 'verify_ingestion');

    await advance(3000);
    await vi.waitFor(() => expect(held.requests).toHaveLength(1));
    await advance(3000);
    await advance(3000);
    expect(held.requests).toHaveLength(1);

    await act(async () => { await held.release(queuedRun('verify_ingestion', { status: 'running' })); });
    await advance(3000);
    await vi.waitFor(() => expect(held.requests).toHaveLength(2));
  });
});







// -----------------------------------------------------------
// Failed reads
// -----------------------------------------------------------
//
// A failed read is retried silently; a lost session restarts
// at /login.
// -----------------------------------------------------------

describe('useJobRunTracker — failed reads', () => {

  it.each([
    ['a server error', () => given.sequence('get', DETAIL, [{ status: 500, body: apiError('internal server error') }, { body: queuedRun('verify_ingestion', { status: 'running' }) }])],
    ['a dropped connection', () => given.sequence('get', DETAIL, [{ error: true }, { body: queuedRun('verify_ingestion', { status: 'running' }) }])],
    ['a 404 for a run the API does not know yet', () => given.sequence('get', DETAIL, [{ status: 404, body: apiError('no job run 12072') }, { body: queuedRun('verify_ingestion', { status: 'running' }) }])],
  ])('tries again on the next tick after %s, without a word', async (_, answer) => {
    answer();
    const { track } = mount();
    await track(12072, 'verify_ingestion');

    await advance(3000);
    await settle();
    expect(followed()).toEqual(['verify_ingestion #12072: requested']);
    expect(toastMessages()).toEqual([]);

    await advance(3000);
    await waitFor(() => expect(followed()).toEqual(['verify_ingestion #12072: running']));
  });


  it('sends the page to /login, remembering where it was, when the session is gone', async () => {
    const location = installLocationDouble('/system');
    given.unauthorized('get', DETAIL);
    const { track } = mount();
    await track(12072, 'verify_ingestion');

    await advance(3000);

    await waitFor(() => expect(location.navigations).toEqual(['/login?next=%2Fsystem']));
  });
});
