// -----------------------------------------------------------
//  [*] Test support — the system page (/system)
//
//  The control panel is one page with one confirmation dialog
//  every action goes through, the toasts that report the
//  outcome and three polled reads it refetches after each
//  action. These helpers mount it the way App's guard does,
//  find its dialog and its toasts, capture its reads, and
//  build the overview and run variations the tests hand to
//  the backend double — always fresh copies of the fixture
//  builders.
//
//  The confirmation is a MUI Modal, not a Dialog: its root is
//  role presentation and its title an h2, and while it is
//  open MUI hides the rest of the page from role queries —
//  the toasts included, which is why toastMessages reads the
//  hidden elements too.
//
//  Split into:
//
//    SYSTEM_ROUTE        — where the page lives
//    renderSystem        — the page as the guard renders it
//    systemLoaded        — waits for the overview to land
//    confirmation        — the open confirmation, by its title
//    confirmationClosed  — waits for it to go away
//    confirmAction       — answers an open confirmation
//    posted              — what a captured POST route received
//    toastMessages       — the texts of the toasts on screen
//    expectToast         — waits for one toast text
//    clearToasts         — empties the toast store
//    captureReads        — captures the three polled reads
//    overviewWith        — the overview with edits applied
//    queuedRun           — a tracked run's detail as the API
//                          answers it
//    trail               — a run's progress trail as it reads
//
//  Used by:
//    - tests/pages/system/*.test.jsx
// -----------------------------------------------------------

import { screen, waitFor, within } from '@testing-library/react';
import { expect } from 'vitest';
import toast from 'react-hot-toast';
import { renderPage } from '../render';
import { given } from '../backend/server';
import * as f from '../backend/fixtures';
import System from '@/systemPages/AdminPages/System/System';


// The page's route — App.jsx mounts it here, and the 401
// redirect remembers it as ?next=
export const SYSTEM_ROUTE = '/system';

// The icon each step of a run's progress trail draws, and the
// state it stands for (a step still to come has none)
const STEP_ICONS = {
  CheckRoundedIcon: 'done',
  AutorenewRoundedIcon: 'current',
  CloseRoundedIcon: 'failed',
  RemoveRoundedIcon: 'skipped',
};







// -----------------------------------------------------------
// renderSystem
// -----------------------------------------------------------
//
// The page inside the production frame, on its route, with
// the session App's guard hands it.
//
// Used by:
//   - every system page test
// -----------------------------------------------------------

export function renderSystem() {
  return renderPage(<System authData={f.me()} />, { route: SYSTEM_ROUTE, path: SYSTEM_ROUTE });
}







// -----------------------------------------------------------
// systemLoaded
// -----------------------------------------------------------
//
// Resolves once the control overview has landed — the panels
// render only then, the streams panel first.
//
// Used by:
//   - every system page test that reads a panel
// -----------------------------------------------------------

export function systemLoaded() {
  return screen.findByRole('heading', { level: 2, name: 'Streams' });
}







// -----------------------------------------------------------
// confirmation
// -----------------------------------------------------------
//
// Waits for the dialog titled with the action's question and
// hands back its root (the Modal's presentation element), for
// queries inside it.
//
// Used by:
//   - confirmAction (below)
//   - every action test that reads or answers the dialog
// -----------------------------------------------------------

export async function confirmation(title) {
  const heading = await screen.findByRole('heading', { level: 2, name: title });
  return heading.closest('[role="presentation"]');
}







// -----------------------------------------------------------
// confirmationClosed
// -----------------------------------------------------------
//
// Waits until the action's question is gone from the page —
// after the action ran, or after a cancel. The question is
// looked up as text, so the dialog's exit transition (still
// in the page, already hidden from roles) counts as open.
//
// Used by:
//   - confirmAction (below)
//   - the cancel and Esc tests
// -----------------------------------------------------------

export async function confirmationClosed(title) {
  await waitFor(() => expect(screen.queryByText(title)).toBeNull());
}







// -----------------------------------------------------------
// confirmAction
// -----------------------------------------------------------
//
// What an operator does with an open confirmation: types the
// phrase when the action asks for one (into the field that
// shows it as its placeholder), presses the confirm button
// and waits for the dialog to close — it closes only once the
// action has run, so the POST, its toast and the refresh are
// all done by then.
//
// Used by:
//   - every action test that runs an action to the end
// -----------------------------------------------------------

export async function confirmAction(user, { title, confirm, phrase }) {
  const dialog = await confirmation(title);
  if (phrase) await user.type(within(dialog).getByPlaceholderText(phrase), phrase);
  await user.click(within(dialog).getByRole('button', { name: confirm }));
  await confirmationClosed(title);
}







// -----------------------------------------------------------
// posted
// -----------------------------------------------------------
//
// The requests a captured POST route received, each as its
// path under the origin and the JSON body it carried — the
// exact request an action sent.
//
// Used by:
//   - every action test
// -----------------------------------------------------------

export const posted = (calls) => calls.map((call) => [new URL(call.url).pathname, call.body]);







// -----------------------------------------------------------
// toastMessages
// -----------------------------------------------------------
//
// The texts of the toasts on screen. react-hot-toast draws
// every message as a polite status region inside the page's
// Toaster; the hidden ones are read too, because a toast
// lands while the confirmation still hides the page.
//
// Used by:
//   - expectToast (below)
//   - the tests that count the toasts
// -----------------------------------------------------------

export const toastMessages = () => screen.queryAllByRole('status', { hidden: true }).map((element) => element.textContent);







// -----------------------------------------------------------
// expectToast
// -----------------------------------------------------------
//
// Waits until a toast with exactly this text is on screen.
//
// Used by:
//   - the action, tracker and toast tests
// -----------------------------------------------------------

export async function expectToast(text) {
  await waitFor(() => expect(toastMessages()).toContain(text));
}







// -----------------------------------------------------------
// clearToasts
// -----------------------------------------------------------
//
// Empties the toast store. It lives at module level and
// outlives a test's unmount, so every file calls this before
// each test — a toast of the previous test would otherwise
// show up in the next one's Toaster.
//
// Used by:
//   - every system page test file, before each test
// -----------------------------------------------------------

export function clearToasts() {
  toast.remove();
}







// -----------------------------------------------------------
// captureReads
// -----------------------------------------------------------
//
// Answers the page's three polled reads with their happy
// bodies (the run list filtered by its name parameter like
// the API) and hands back every request each one received —
// the refresh after an action and the 10 s poll are counted
// on these.
//
// Used by:
//   - the polling and refresh tests
// -----------------------------------------------------------

export function captureReads() {
  return {
    overview: given.capture('get', '/control/overview', f.controlOverview()),
    runs: given.capture('get', '/control/jobs/runs', ({ query }) => {
      const body = f.jobRuns();
      body.runs = body.runs.filter((run) => !query.get('name') || run.name === query.get('name'));
      return body;
    }),
    audit: given.capture('get', '/control/audit', f.auditLog()),
  };
}







// -----------------------------------------------------------
// overviewWith
// -----------------------------------------------------------
//
// A fresh control overview with `edit` applied to it — the
// variations the panels are tested on (a paused tail, failed
// segments, a disabled job, compression off …).
//
// Used by:
//   - the panel tests
// -----------------------------------------------------------

export function overviewWith(edit) {
  const body = f.controlOverview();
  edit(body);
  return body;
}







// -----------------------------------------------------------
// queuedRun
// -----------------------------------------------------------
//
// The detail GET /control/jobs/runs/{id} answers for a run
// requested from this page: a manual run of `name` by the
// administrator, still queued unless `fields` says otherwise
// (running, finished with a duration, failed, skipped).
//
// Used by:
//   - the run tracker and progress tests
// -----------------------------------------------------------

export function queuedRun(name, fields = {}) {
  return {
    ...f.jobRun({
      id: f.runQueued().job_run_id, name, status: 'requested', trigger: 'manual', requested_by: f.ADMIN_EMAIL,
      requested_at: f.at(-10), started_at: null, finished_at: null, duration_s: null,
    }),
    output_tail: '',
    ...fields,
  };
}







// -----------------------------------------------------------
// trail
// -----------------------------------------------------------
//
// A run's progress trail (RunProgress) inside `scope`, as an
// operator reads it: its three steps, each with its word and
// the state its icon shows — done (a tick), current (the
// spinner), failed (a cross), skipped (a dash) or future (an
// empty ring) — and the grey run id with the duration after
// it. The trail is found by its first word, "Queued".
//
// Used by:
//   - the jobs, maintenance and progress tests
// -----------------------------------------------------------

export function trail(scope) {
  const root = within(scope).getByText('Queued').parentElement;
  const [first, , second, , third, id] = root.children;
  const step = (dot) => [dot.textContent, STEP_ICONS[dot.querySelector('svg')?.getAttribute('data-testid')] ?? 'future'];
  return { steps: [first, second, third].map(step), id: id.textContent };
}
