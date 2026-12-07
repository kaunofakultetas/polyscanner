// -----------------------------------------------------------
//  [*] Tests — the system page's action runner
//  (useControlAction, through the page)
//
//  The one path every control action takes on /system: the
//  panel describes the action, the page's single
//  confirmation asks, the POST goes out only on the confirm,
//  a toast reports the result and every panel is read again.
//  Tested here once for all panels, with a job switch (a plain
//  confirm) and a live-tail pause (a typed one) as the
//  vehicles: Esc and "Cancel" send nothing; while the POST
//  is on its way the dialog cannot be dismissed and both
//  buttons wait; it closes once the answer is in — after a
//  failure too; the three reads are asked again after either
//  outcome; every failure toasts the short summary with
//  the backend's sentence after it (only the summary when the
//  answer carries none), as an error toast; a lost session
//  sends the page to /login remembering /system; a typed
//  confirmation starts empty every time, Enter submits it only
//  once the phrase matches.
//
//  The Enter path ends as the button does: the dialog closes
//  after an Enter-confirmed action, and a second Enter while
//  it runs sends nothing.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { screen, within, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import toast from 'react-hot-toast';
import { server, url, api, given } from '../../support/backend/server';
import { settle } from '../../support/backend/contract';
import { installLocationDouble } from '../../support/location';
import * as f from '../../support/backend/fixtures';
import {
  captureReads, clearToasts, confirmAction, confirmation, confirmationClosed, expectToast, posted, renderSystem, systemLoaded, toastMessages,
} from '../../support/d/system';


// The vehicles: switching off a job (a plain confirm) and
// pausing the fills tail (the stream's name typed)
const TOGGLE = '/control/jobs/:name';
const TOGGLE_TITLE = 'Disable "attribute_pending"?';
const PAUSE = '/control/streams/:stream/pause';
const PAUSE_TITLE = 'Pause the "Fills" live tail?';


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// openToggle
// -----------------------------------------------------------
//
// Mounts the page and opens the plain vehicle's confirmation
// — switching attribute_pending off.
//
// Used by:
//   - the dismiss, busy, refresh and failure tests
// -----------------------------------------------------------

async function openToggle() {
  const rendered = renderSystem();
  await systemLoaded();
  await rendered.user.click(screen.getByRole('switch', { name: 'attribute_pending enabled' }));
  const dialog = await confirmation(TOGGLE_TITLE);
  return { ...rendered, dialog };
}







// -----------------------------------------------------------
// openPause
// -----------------------------------------------------------
//
// Mounts the page and opens the typed vehicle's confirmation
// — pausing the fills tail — handing back its phrase field
// too.
//
// Used by:
//   - the typed-phrase and Enter tests
// -----------------------------------------------------------

async function openPause() {
  const rendered = renderSystem();
  await systemLoaded();
  await rendered.user.click(screen.getByRole('switch', { name: '"Fills" live tail' }));
  const dialog = await confirmation(PAUSE_TITLE);
  return { ...rendered, dialog, field: within(dialog).getByPlaceholderText('fills') };
}







// -----------------------------------------------------------
// holdPost
// -----------------------------------------------------------
//
// Keeps a POST route's answer until the test releases it —
// for what the dialog does while the action is on its way —
// and counts the requests that arrived meanwhile. release
// waits for the request to have arrived first.
//
// Used by:
//   - the busy-dialog and double-Enter tests
// -----------------------------------------------------------

function holdPost(route) {
  let answer;
  const held = {
    requests: 0,
    release: async (body) => {
      await waitFor(() => expect(answer).toBeDefined());
      answer(HttpResponse.json(body));
      await settle();
    },
  };
  server.use(http.post(url(api(route)), () => {
    held.requests += 1;
    return new Promise((resolve) => { answer = resolve; });
  }));
  return held;
}







// -----------------------------------------------------------
// Nothing without the confirm
// -----------------------------------------------------------
//
// Every way of leaving the confirmation without confirming
// sends nothing; a typed phrase never outlives its dialog.
// -----------------------------------------------------------

describe('Control actions — nothing is sent without the confirm', () => {

  it('sends nothing when the confirmation is dismissed with Esc', async () => {
    const calls = given.capture('post', TOGGLE, f.jobToggled('attribute_pending', false));
    const { user } = await openToggle();

    await user.keyboard('{Escape}');

    await confirmationClosed(TOGGLE_TITLE);
    await settle(100);
    expect(calls).toHaveLength(0);
  });


  it('sends nothing when the operator presses "Cancel"', async () => {
    const calls = given.capture('post', TOGGLE, f.jobToggled('attribute_pending', false));
    const { user, dialog } = await openToggle();

    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));

    await confirmationClosed(TOGGLE_TITLE);
    await settle(100);
    expect(calls).toHaveLength(0);
    expect(toastMessages()).toEqual([]);
  });


  it('sends nothing when Enter is pressed in the typed field before the phrase matches', async () => {
    const calls = given.capture('post', PAUSE, f.streamPaused('fills', 'live', true));
    const { user, field } = await openPause();

    await user.type(field, 'fill{Enter}');

    await settle(100);
    expect(calls).toHaveLength(0);
    expect(screen.getByText(PAUSE_TITLE)).toBeInTheDocument();
  });


  it('starts every typed confirmation empty — a phrase typed before a cancel is gone', async () => {
    const { user, dialog, field } = await openPause();
    await user.type(field, 'fills');
    expect(within(dialog).getByRole('button', { name: 'Pause' })).toBeEnabled();
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    await confirmationClosed(PAUSE_TITLE);

    await user.click(screen.getByRole('switch', { name: '"Fills" live tail' }));

    const again = await confirmation(PAUSE_TITLE);
    expect(within(again).getByPlaceholderText('fills')).toHaveValue('');
    expect(within(again).getByRole('button', { name: 'Pause' })).toBeDisabled();
  });
});







// -----------------------------------------------------------
// While the action is on its way
// -----------------------------------------------------------
//
// The busy dialog: it waits for the answer and cannot be
// dismissed meanwhile.
// -----------------------------------------------------------

describe('Control actions — while the POST is on its way', () => {

  it('holds the dialog: both buttons wait, the confirm spins, Esc is ignored', async () => {
    const held = holdPost(TOGGLE);
    const { user, dialog } = await openToggle();

    await user.click(within(dialog).getByRole('button', { name: 'Disable' }));
    await waitFor(() => expect(held.requests).toBe(1));

    const confirm = within(dialog).getByRole('button', { name: 'Disable' });
    expect(confirm).toBeDisabled();
    expect(within(confirm).getByRole('progressbar')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toBeDisabled();
    await user.keyboard('{Escape}');
    await settle(100);
    expect(screen.getByText(TOGGLE_TITLE)).toBeInTheDocument();
    expect(held.requests).toBe(1);

    await held.release(f.jobToggled('attribute_pending', false));
    await confirmationClosed(TOGGLE_TITLE);
    await expectToast('"attribute_pending" disabled');
  });
});







// -----------------------------------------------------------
// After the action
// -----------------------------------------------------------
//
// The toast and the refresh of every panel, after a success
// and after a failure alike.
// -----------------------------------------------------------

describe('Control actions — after the action', () => {

  it('reads the overview, the run history and the audit log again after a success', async () => {
    const reads = captureReads();
    given.capture('post', TOGGLE, f.jobToggled('attribute_pending', false));
    const { user } = await openToggle();
    await vi.waitFor(() => expect(reads.audit).toHaveLength(1));

    await confirmAction(user, { title: TOGGLE_TITLE, confirm: 'Disable' });

    await vi.waitFor(() => expect([reads.overview.length, reads.runs.length, reads.audit.length]).toEqual([2, 2, 2]));
    expect(reads.runs[1].query).toEqual({ limit: '50' });
  });


  it('reads them again after a failure too — a refused action may have raced a change made elsewhere', async () => {
    const reads = captureReads();
    given.error('post', TOGGLE, 'enabled must be true or false', 400);
    const { user } = await openToggle();
    await vi.waitFor(() => expect(reads.audit).toHaveLength(1));

    await confirmAction(user, { title: TOGGLE_TITLE, confirm: 'Disable' });

    await expectToast('Bad request: enabled must be true or false');
    await vi.waitFor(() => expect([reads.overview.length, reads.runs.length, reads.audit.length]).toEqual([2, 2, 2]));
  });


  it('reports a success as a success toast and a failure as an error toast', async () => {
    const success = vi.spyOn(toast, 'success');
    const failure = vi.spyOn(toast, 'error');
    given.sequence('post', TOGGLE, [{ body: f.jobToggled('attribute_pending', false) }, { status: 500, body: { error: 'internal server error' } }]);
    const { user } = await openToggle();

    await confirmAction(user, { title: TOGGLE_TITLE, confirm: 'Disable' });
    expect(success).toHaveBeenCalledWith('"attribute_pending" disabled', expect.anything());
    expect(failure).not.toHaveBeenCalled();

    await user.click(screen.getByRole('switch', { name: 'attribute_pending enabled' }));
    await confirmAction(user, { title: TOGGLE_TITLE, confirm: 'Disable' });
    expect(failure).toHaveBeenCalledWith('Server error: internal server error', expect.anything());
    expect(success).toHaveBeenCalledTimes(1);
  });


  it.each([
    ["a 400 with the backend's sentence", 'Bad request: enabled must be true or false', () => given.error('post', TOGGLE, 'enabled must be true or false', 400)],
    ['a 404', 'Not found: unknown job attribute_pending', () => given.error('post', TOGGLE, 'unknown job attribute_pending', 404)],
    ['a 429', 'Too many attempts — try again later: slow down', () => given.error('post', TOGGLE, 'slow down', 429)],
    ['a 503 statement timeout', 'The query took too long: the query took too long — narrow the time window or the filters', () => given.error('post', TOGGLE, 'the query took too long — narrow the time window or the filters', 503)],
    ['a status the app has no words for (409)', 'Error (HTTP 409): job is locked', () => given.error('post', TOGGLE, 'job is locked', 409)],
    ['a 500 with no body', 'Server error', () => given.empty('post', TOGGLE, 500)],
    ["the proxy's HTML page (502)", 'The server is unreachable right now', () => given.html('post', TOGGLE)],
    ["the proxy's timeout page (504)", 'The server did not answer in time', () => given.html('post', TOGGLE, 504, '<html><body><h1>504 Gateway Time-out</h1></body></html>')],
    ['a dropped connection', 'Could not reach the server. Check your connection and try again.', () => given.networkError('post', TOGGLE)],
    ['an error field that is not a sentence', 'Bad request', () => given.json('post', TOGGLE, { error: { code: 7 } }, { status: 400 })],
  ])('toasts %s as "%s"', async (_, text, answer) => {
    answer();
    const { user } = await openToggle();

    await confirmAction(user, { title: TOGGLE_TITLE, confirm: 'Disable' });

    await expectToast(text);
    expect(toastMessages()).toHaveLength(1);
  });


  it('sends the page to /login, remembering /system, when the session is gone', async () => {
    const location = installLocationDouble('/system');
    given.unauthorized('post', TOGGLE);
    const { user } = await openToggle();

    await user.click(within(await confirmation(TOGGLE_TITLE)).getByRole('button', { name: 'Disable' }));

    await waitFor(() => expect(location.navigations).toEqual(['/login?next=%2Fsystem']));
  });
});







// -----------------------------------------------------------
// Enter in the typed field
// -----------------------------------------------------------
//
// Enter submits the typed confirmation once the phrase
// matches — through ConfirmDialog's own confirm, not the
// modal's button, and ends the way the button does: the
// dialog closed, the action sent once.
// -----------------------------------------------------------

describe('Control actions — Enter in the typed field', () => {

  it('sends the pause once Enter is pressed with the phrase typed', async () => {
    const calls = given.capture('post', PAUSE, f.streamPaused('fills', 'live', true));
    const { user, field } = await openPause();

    await user.type(field, 'fills{Enter}');

    await expectToast('"Fills" live tail paused');
    expect(posted(calls)).toEqual([['/django/api/control/streams/fills/pause', { target: 'live', paused: true }]]);
  });


  // ConfirmDialog.jsx PhraseField's Enter calls the dialog's
  // confirm directly — UniversalModal's handleConfirm, which
  // closes it after onConfirm, is skipped
  it('closes the dialog once an Enter-confirmed action has run', async () => {
    given.capture('post', PAUSE, f.streamPaused('fills', 'live', true));
    const { user, field } = await openPause();

    await user.type(field, 'fills{Enter}');

    await expectToast('"Fills" live tail paused');
    await confirmationClosed(PAUSE_TITLE);
  });


  // confirm() checks only the phrase, not that an action is
  // already running, and the field stays live while it does
  it('sends the pause only once when Enter is pressed twice', async () => {
    const held = holdPost(PAUSE);
    const { user, field } = await openPause();

    await user.type(field, 'fills{Enter}');
    await waitFor(() => expect(held.requests).toBe(1));
    await user.keyboard('{Enter}');
    await settle(100);

    expect(held.requests).toBe(1);
  });
});
