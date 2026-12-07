// -----------------------------------------------------------
//  [*] Tests — useControlAction, the system page's action
//  runner, on its own
//
//  The hook wired the way System wires it — the page's single
//  ConfirmDialog fed by setRequest, a Toaster, a refresh and
//  a track callback the test watches — and driven with
//  actions of the test's own making, so the defaults no panel
//  reaches are tested too: the dialog gets the action's
//  question, description, content, variant, confirm label and
//  phrase as given; nothing is posted before the confirm; an
//  action without a body posts an empty object, a body given
//  as a function is read when the dialog confirms (the forms
//  inside the dialog), an action without a success sentence
//  toasts "Done", success() gets the backend's answer; a run
//  is tracked only when the answer names one AND the action
//  names its job; refresh runs once after a success and once
//  after a failure; a failure toasts the short summary with
//  the backend's sentence; a lost session sends the page to
//  /login with the page it was on.
//
//  The panels' own actions are tested through the page in
//  the panel files.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach, vi } from 'vitest';
import { useState } from 'react';
import { screen, within, waitFor } from '@testing-library/react';
import { Toaster } from 'react-hot-toast';
import { given } from '../../support/backend/server';
import { installLocationDouble } from '../../support/location';
import { renderPage } from '../../support/render';
import { clearToasts, confirmAction, confirmation, expectToast, posted, toastMessages } from '../../support/d/system';
import { settle } from '../../support/backend/contract';
import ConfirmDialog from '@/components/Other/ConfirmDialog/ConfirmDialog';
import useControlAction from '@/systemPages/AdminPages/System/useControlAction';


// The route the test actions post to (any route the double
// answers will do — the hook posts to whatever path the
// action names)
const ROUTE = '/control/reconcile';
const PATH = '/django/api/control/reconcile';


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// Probe
// -----------------------------------------------------------
//
// The hook as System uses it: its request state feeding the
// one ConfirmDialog, a Toaster for the toasts, and a button
// that runs the test's action.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

function Probe({ action, refresh, track }) {

  const [request, setRequest] = useState(null);
  const run = useControlAction({ setRequest, refresh, track });

  return (
    <>
      <Toaster />
      <button type="button" onClick={() => run(action)}>Action</button>
      <ConfirmDialog request={request} onClose={() => setRequest(null)} />
    </>
  );
}







// -----------------------------------------------------------
// renderProbe
// -----------------------------------------------------------
//
// Mounts the probe with an action — a plain one unless the
// test edits it — and watched refresh and track callbacks.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

function renderProbe(fields = {}) {
  const refresh = vi.fn();
  const track = vi.fn();
  const action = { title: 'Are you sure?', confirmText: 'Yes', path: ROUTE, ...fields };
  const rendered = renderPage(<Probe action={action} refresh={refresh} track={track} />);
  return { ...rendered, action, refresh, track };
}







// -----------------------------------------------------------
// open
// -----------------------------------------------------------
//
// Presses the probe's button and waits for the confirmation
// it asks with.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

async function open(user, title = 'Are you sure?') {
  await user.click(screen.getByRole('button', { name: 'Action' }));
  return confirmation(title);
}







// -----------------------------------------------------------
// The dialog
// -----------------------------------------------------------
//
// What the action hands the page's confirmation, and nothing
// posted before the confirm.
// -----------------------------------------------------------

describe('useControlAction — the confirmation', () => {

  it("hands the dialog the action's question, description, content, confirm label and phrase as given", async () => {
    const calls = given.capture('post', ROUTE, { job_run_id: 7 });
    const { user } = renderProbe({
      title: 'Delete everything?', description: 'This cannot be undone.', content: <p>An extra explanation</p>,
      variant: 'danger', confirmText: 'Delete', confirmPhrase: 'everything',
    });

    const dialog = await open(user, 'Delete everything?');

    expect(within(dialog).getByText('This cannot be undone.')).toBeInTheDocument();
    expect(within(dialog).getByText('An extra explanation')).toBeInTheDocument();
    expect(within(dialog).getByPlaceholderText('everything')).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Delete' })).toBeDisabled();
    expect(calls).toHaveLength(0);
  });


  it('names the confirm button "Confirm" when the action gives no label', async () => {
    const { user } = renderProbe({ confirmText: undefined });

    const dialog = await open(user);

    expect(within(dialog).getByRole('button', { name: 'Confirm' })).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The request
// -----------------------------------------------------------
//
// The body the POST carries: none, an object, or what a
// function reads at confirm time.
// -----------------------------------------------------------

describe('useControlAction — the request', () => {

  it('posts an empty object when the action names no body', async () => {
    const calls = given.capture('post', ROUTE, {});
    const { user } = renderProbe();

    await open(user);
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });

    expect(posted(calls)).toEqual([[PATH, {}]]);
  });


  it('posts the body object the action names', async () => {
    const calls = given.capture('post', ROUTE, {});
    const { user } = renderProbe({ body: { stream: 'fills', paused: true } });

    await open(user);
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });

    expect(posted(calls)).toEqual([[PATH, { stream: 'fills', paused: true }]]);
  });


  it('reads a body given as a function when the dialog confirms, not when it opens', async () => {
    const calls = given.capture('post', ROUTE, {});
    const form = { value: 'opened' };
    const { user } = renderProbe({ body: () => ({ value: form.value }) });

    await open(user);
    form.value = 'confirmed';
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });

    expect(posted(calls)).toEqual([[PATH, { value: 'confirmed' }]]);
  });
});







// -----------------------------------------------------------
// The outcome
// -----------------------------------------------------------
//
// The toasts, the tracking, the refresh and the 401 after the
// POST.
// -----------------------------------------------------------

describe('useControlAction — the outcome', () => {

  it('toasts "Done" when the action has no success sentence of its own', async () => {
    given.json('post', ROUTE, {});
    const { user } = renderProbe();

    await open(user);
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });

    await expectToast('Done');
  });


  it("hands success() the backend's answer", async () => {
    given.json('post', ROUTE, { reset: 4 });
    const success = vi.fn((data) => `Requeued: ${data.reset}`);
    const { user } = renderProbe({ success });

    await open(user);
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });

    await expectToast('Requeued: 4');
    expect(success).toHaveBeenCalledWith({ reset: 4 });
  });


  it('tracks the run the answer names under the job the action names', async () => {
    given.json('post', ROUTE, { job_run_id: 12072 });
    const { user, track } = renderProbe({ job: 'verify_ingestion' });

    await open(user);
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });

    expect(track).toHaveBeenCalledTimes(1);
    expect(track).toHaveBeenCalledWith(12072, 'verify_ingestion');
  });


  it('tracks nothing when the action names no job, or the answer names no run', async () => {
    given.sequence('post', ROUTE, [{ body: { job_run_id: 12072 } }, { body: { ok: true } }]);
    const first = renderProbe();
    await open(first.user);
    await confirmAction(first.user, { title: 'Are you sure?', confirm: 'Yes' });
    first.unmount();

    const second = renderProbe({ job: 'verify_ingestion' });
    await open(second.user);
    await confirmAction(second.user, { title: 'Are you sure?', confirm: 'Yes' });

    expect(first.track).not.toHaveBeenCalled();
    expect(second.track).not.toHaveBeenCalled();
  });


  it('refreshes once after a success and once after a failure', async () => {
    given.sequence('post', ROUTE, [{ body: {} }, { status: 400, body: { error: 'nope' } }]);
    const { user, refresh } = renderProbe();

    await open(user);
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });
    expect(refresh).toHaveBeenCalledTimes(1);

    await open(user);
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });
    expect(refresh).toHaveBeenCalledTimes(2);
    await expectToast('Bad request: nope');
  });


  it("toasts a failure's summary with the backend's sentence, tracks nothing and shows no success", async () => {
    given.error('post', ROUTE, 'stream must be fills or discovery', 400);
    const success = vi.fn(() => 'Succeeded');
    const { user, track } = renderProbe({ success, job: 'verify_ingestion' });

    await open(user);
    await confirmAction(user, { title: 'Are you sure?', confirm: 'Yes' });

    await expectToast('Bad request: stream must be fills or discovery');
    expect(toastMessages()).toEqual(['Bad request: stream must be fills or discovery']);
    expect(success).not.toHaveBeenCalled();
    expect(track).not.toHaveBeenCalled();
  });


  it('sends the page to /login with the page it was on — its query included — when the session is gone', async () => {
    const location = installLocationDouble('/system?tab=jobs');
    given.unauthorized('post', ROUTE);
    const { user } = renderProbe();

    await open(user);
    await user.click(screen.getByRole('button', { name: 'Yes' }));

    await waitFor(() => expect(location.navigations).toEqual(['/login?next=%2Fsystem%3Ftab%3Djobs']));
    await settle();
  });
});
