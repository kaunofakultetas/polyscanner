// -----------------------------------------------------------
//  [*] Tests — the system page's backend contract
//
//  The contract matrix (support/backend/contract.js) for
//  every endpoint /system reads — the control overview, the
//  run history, the audit log, the up/down monitors and a
//  run's output tail — each mounted the way the page mounts
//  it: every failure must reach the screen as the red alert
//  with its short summary and the backend's sentence
//  (in place of the page for the overview, inside its own
//  panel for the others), a lost session must restart at
//  /login remembering /system, every malformed body must
//  leave the page standing, a hang must hold the loading
//  state and a slow answer must land.
//
//  The failure half of the matrix also runs against one
//  control POST (switching a job off), whose failures reach
//  the screen as an error toast with the same summary and
//  sentence, and whose hang holds the confirmation busy.
// -----------------------------------------------------------

import { screen, within } from '@testing-library/react';
import { beforeEach, expect } from 'vitest';
import { describeEndpointContract, expectQueryError, VARIANTS } from '../../support/backend/contract';
import * as f from '../../support/backend/fixtures';
import { panel } from '../../support/d/screen';
import { SYSTEM_ROUTE, clearToasts, confirmation, expectToast, renderSystem, systemLoaded } from '../../support/d/system';


// The failure, session and timing variants — the ones that
// mean something for a POST
const POST_VARIANTS = VARIANTS.filter((variant) => ['failed', 'login', 'loading'].includes(variant.expect)).map((variant) => variant.name);


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// heading
// -----------------------------------------------------------
//
// The page's own h1 — the chrome every variant must leave
// standing, read through an open confirmation too.
//
// Used by:
//   - every matrix (below)
// -----------------------------------------------------------

const heading = () => screen.getByRole('heading', { level: 1, name: 'System', hidden: true });







// -----------------------------------------------------------
// inPanel
// -----------------------------------------------------------
//
// Waits for the panels to be drawn and asserts QueryError's
// summary and the backend's sentence inside the panel that
// read the failing endpoint.
//
// Used by:
//   - the run history, audit and up/down monitor matrices
// -----------------------------------------------------------

async function inPanel(title, says) {
  await systemLoaded();
  await expectQueryError(says);
  const box = panel(title);
  expect(within(box).getByText(says.summary)).toBeInTheDocument();
  if (says.detail) expect(within(box).getAllByText(says.detail).length).toBeGreaterThan(0);
}







// -----------------------------------------------------------
// openOutput
// -----------------------------------------------------------
//
// Mounts the page and opens the failed reconciliation's row
// onto its output — the request the run detail matrix
// answers.
//
// Used by:
//   - the run detail matrix
// -----------------------------------------------------------

async function openOutput() {
  const { user } = renderSystem();
  await systemLoaded();
  const id = await within(panel('Run history')).findByText('12069', { selector: 'span' });
  await user.click(within(id.closest('tr')).getByRole('button', { name: 'Show' }));
}







// -----------------------------------------------------------
// outputRow
// -----------------------------------------------------------
//
// The row that opened under the failed reconciliation with
// its output.
//
// Used by:
//   - the run detail matrix
// -----------------------------------------------------------

const outputRow = () => within(panel('Run history')).getByText('12069', { selector: 'span' }).closest('tr').nextElementSibling;







// -----------------------------------------------------------
// GET /control/overview
// -----------------------------------------------------------
//
// The page itself: a failure replaces the panels with the
// alert; the filler holds while it hangs.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/control/overview',
  fixture: f.controlOverview(),
  route: SYSTEM_ROUTE,
  render: () => { renderSystem(); },
  chrome: heading,
  loaded: async () => {
    await systemLoaded();
    expect(screen.getAllByText('#96,412,883').length).toBeGreaterThan(0);
  },
  failed: expectQueryError,
  loading: () => screen.getByText('Loading the system status…'),
});







// -----------------------------------------------------------
// GET /control/jobs/runs
// -----------------------------------------------------------
//
// The run history: a failure is the alert inside its panel, a
// hang its spinner.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/control/jobs/runs',
  fixture: f.jobRuns(),
  route: SYSTEM_ROUTE,
  render: () => { renderSystem(); },
  chrome: heading,
  loaded: async () => {
    await systemLoaded();
    expect(await within(panel('Run history')).findByText('12071', { selector: 'span' })).toBeInTheDocument();
  },
  failed: (says) => inPanel('Run history', says),
  loading: () => within(panel('Run history')).getByRole('progressbar'),
});







// -----------------------------------------------------------
// GET /control/audit
// -----------------------------------------------------------
//
// The audit log: a failure is the alert inside its panel, a
// hang its spinner.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/control/audit',
  fixture: f.auditLog(),
  route: SYSTEM_ROUTE,
  render: () => { renderSystem(); },
  chrome: heading,
  loaded: async () => {
    await systemLoaded();
    expect(await within(panel('Audit log')).findByText('Job run')).toBeInTheDocument();
  },
  failed: (says) => inPanel('Audit log', says),
  loading: () => within(panel('Audit log')).getByRole('progressbar'),
});







// -----------------------------------------------------------
// GET /updown/health
// -----------------------------------------------------------
//
// The up/down monitors: a failure is the alert inside their
// panel, a hang its spinner.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/updown/health',
  fixture: f.updownHealth(),
  route: SYSTEM_ROUTE,
  render: () => { renderSystem(); },
  chrome: heading,
  loaded: async () => {
    await systemLoaded();
    expect(await within(panel('Crypto Up/Down monitoring')).findByText('Identification')).toBeInTheDocument();
  },
  failed: (says) => inPanel('Crypto Up/Down monitoring', says),
  loading: () => within(panel('Crypto Up/Down monitoring')).getByRole('progressbar'),
});







// -----------------------------------------------------------
// GET /control/jobs/runs/{run_id}
// -----------------------------------------------------------
//
// A run's output tail, read when its row is opened.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/control/jobs/runs/:runId',
  fixture: f.jobRunDetail(12069),
  route: SYSTEM_ROUTE,
  render: openOutput,
  chrome: () => screen.getByRole('heading', { level: 2, name: 'Run history' }),
  loaded: async () => {
    expect(await within(outputRow()).findByText(/RpcError: eth_getLogs failed after 8 attempts/)).toBeInTheDocument();
  },
  failed: async (says) => {
    expect(await within(outputRow()).findByText(says.summary)).toBeInTheDocument();
    if (says.detail) expect(within(outputRow()).getByText(says.detail)).toBeInTheDocument();
  },
  loading: () => within(outputRow()).getByRole('progressbar'),
});







// -----------------------------------------------------------
// POST /control/jobs/{name}
// -----------------------------------------------------------
//
// Switching attribute_pending off: a failure is an error
// toast, a hang keeps the confirmation busy.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/control/jobs/:name',
  method: 'post',
  fixture: f.jobToggled('attribute_pending', false),
  route: SYSTEM_ROUTE,
  only: POST_VARIANTS,
  render: async () => {
    const { user } = renderSystem();
    await systemLoaded();
    await user.click(screen.getByRole('switch', { name: 'attribute_pending enabled' }));
    const dialog = await confirmation('Disable "attribute_pending"?');
    await user.click(within(dialog).getByRole('button', { name: 'Disable' }));
  },
  chrome: heading,
  failed: (says) => expectToast(says.detail ? `${says.summary}: ${says.detail}` : says.summary),
  loading: () => screen.getByRole('button', { name: 'Disable' }).disabled && screen.getByRole('button', { name: 'Cancel' }).disabled,
});
