// -----------------------------------------------------------
//  [*] Tests — Overview: the backend contract of its four reads
//
//  Every response variant against each endpoint the dashboard
//  reads, the other three answering their happy path:
//
//    /health            — its failure is the red "API
//                         unreachable" alert with the badge on
//                         "Unreachable" (no document came
//                         back), its loading the badge on
//                         "Checking…"
//    /control/overview  — its failure leaves dashes and
//                         "Unknown" in the key numbers, its
//                         loading their skeletons
//    /edges             — its failure is the red QueryError
//                         where the findings go, with no
//                         published count and no area's state
//                         claimed
//    /signals           — its failure turns the scanner's chip
//                         into the failure's summary, never
//                         "Not ready yet" — rendered with
//                         published findings, the only state
//                         in which the chip shows
//
//  The 401 variant of each restarts at /login; the page stands
//  at "/", so no ?next= rides along.
// -----------------------------------------------------------

import { expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { given } from '../../support/backend/server';
import { describeEndpointContract, settle } from '../../support/backend/contract';
import { section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import * as edges from '../../support/backend/edges';
import Overview from '@/systemPages/AdminPages/Overview/Overview';


// A study list with findings to show, so the scanner's chip
// is on screen
const WITH_FINDINGS = (() => {
  const list = edges.edgesList();
  list.studies.find((study) => study.study === 'signals').summary_md = '1. **Flow adds information beyond the price, a little.** Daily scans.';
  return list;
})();







// -----------------------------------------------------------
// renderOverview
// -----------------------------------------------------------
//
// Mounts the dashboard on "/" with the session as App passes
// it.
//
// Used by:
//   - every matrix below
// -----------------------------------------------------------

const renderOverview = () => renderPage(<Overview authData={f.me()} />, { route: '/', path: '/' });







// -----------------------------------------------------------
// chrome
// -----------------------------------------------------------
//
// The page's own heading — it stands whatever the reads do.
//
// Used by:
//   - every matrix below
// -----------------------------------------------------------

const chrome = () => screen.getByRole('heading', { level: 1, name: 'Overview' });







// -----------------------------------------------------------
// fact
// -----------------------------------------------------------
//
// One value of "Key numbers", by its label: the
// label sits in the row's left column, the value is the
// row's last box.
//
// Used by:
//   - the control overview's matrix
// -----------------------------------------------------------

function fact(label) {
  return within(section('Key numbers')).getByText(label, { exact: true }).parentElement.parentElement.lastElementChild;
}







// -----------------------------------------------------------
// edgesArea
// -----------------------------------------------------------
//
// The highlighted "Edges" section at the foot of the
// dashboard.
//
// Used by:
//   - the study list's and the scanner's matrices
// -----------------------------------------------------------

const edgesArea = () => screen.getByRole('heading', { level: 2, name: 'Edges' }).closest('section');







// -----------------------------------------------------------
// GET /health
// -----------------------------------------------------------
//
// The pipeline's document: a failure is the red "API
// unreachable" alert, a hang the "Checking…" badge.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/health',
  fixture: f.health(),
  route: '/',
  render: () => renderOverview(),
  chrome,
  loaded: async () => {
    expect(await screen.findByText('System: Operational')).toBeInTheDocument();
    expect(screen.getByText('Block #96,412,881 · 52.8M rows since start')).toBeInTheDocument();
  },
  failed: async () => {
    expect(await screen.findByText('API unreachable')).toBeInTheDocument();
    expect(screen.getByText('System: Unreachable')).toBeInTheDocument();
  },
  loading: () => screen.queryByText('System: Checking…'),
});







// -----------------------------------------------------------
// GET /control/overview
// -----------------------------------------------------------
//
// The key numbers' source: a failure leaves dashes, a hang
// skeletons.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/control/overview',
  fixture: f.controlOverview(),
  route: '/',
  render: () => renderOverview(),
  chrome,
  loaded: async () => {
    expect(await within(section('Key numbers')).findByText('~1.9B')).toBeInTheDocument();
    expect(fact('Chain head')).toHaveTextContent('#96,412,883');
  },
  failed: async () => {
    await waitFor(() => expect(fact('Chain head')).toHaveTextContent('Unknown'));
    expect(fact('Trades in the database')).toHaveTextContent(/^—$/);
  },
  loading: () => fact('Trades in the database').querySelector('.MuiSkeleton-root'),
});







// -----------------------------------------------------------
// GET /edges
// -----------------------------------------------------------
//
// The study list: a failure is the red QueryError where the
// findings go — nothing reads as published or still running.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges',
  fixture: edges.edgesList(),
  route: '/',
  render: () => renderOverview(),
  chrome,
  loaded: async () => {
    expect(await within(edgesArea()).findByText(/· 5 of 5 published$/)).toBeInTheDocument();
  },
  failed: async (says) => {
    await settle(100);
    expect(within(edgesArea()).queryByText(says.summary)).not.toBeNull();
    expect(within(edgesArea()).queryByText(/\d+ of 5 published$/)).toBeNull();
    expect(within(edgesArea()).queryAllByText('Study in progress')).toHaveLength(0);
    expect(within(edgesArea()).queryByText('The research results are still being prepared')).toBeNull();
  },
});







// -----------------------------------------------------------
// GET /signals
// -----------------------------------------------------------
//
// The scanner: a failure is its chip's summary, never "Not
// ready yet".
// -----------------------------------------------------------

describeEndpointContract({
  path: '/signals',
  fixture: f.signals(),
  route: '/',
  render: () => {
    given.json('get', '/edges', WITH_FINDINGS);
    return renderOverview();
  },
  chrome,
  loaded: async () => {
    expect(await within(edgesArea()).findByText('Ready')).toBeInTheDocument();
  },
  failed: async (says) => {
    await within(edgesArea()).findByText('Smart-money scanner');
    await settle(100);
    expect(within(edgesArea()).queryByText(says.summary)).not.toBeNull();
    expect(within(edgesArea()).queryByText('Not ready yet')).toBeNull();
  },
});
