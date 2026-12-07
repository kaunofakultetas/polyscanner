// -----------------------------------------------------------
//  [*] Tests — Calibration › LiveDeviations ("Live
//  calibration deviations")
//
//  The study's recalibration applied to what trades now, from
//  GET /edges/calibration/live: the warning that this is
//  information, not a trading signal, before anything else;
//  the request with its lookback, its limit and only the
//  filters set (the category, "Only above costs"); the window,
//  category and cost switch; the table — the market linked to
//  its page (its id when it has no question) with its
//  category, the fitted group and moment with the fit in the
//  tooltip, the live price and the recalibrated probability,
//  the signed deviation and which side is cheap, half the
//  spread and the taker fee in cents, the cost test, the last
//  fill's age (Europe/Vilnius time in the tooltip); the line
//  under it; the refresh stamp and the 60 s poll; the empty
//  texts with and without the cost filter; the spinner, the
//  error and its retry; the previous rows kept while a new
//  filter loads, and the error instead of them when the new
//  filter's answer fails. Then the backend contract matrix of
//  the live route.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import * as f from '../../../support/backend/fixtures';
import { freezeClock } from '../../../support/setup';
import { bodyRows, card, choose, headerTexts } from '../../../support/e/research';
import LiveDeviations from '@/systemPages/AdminPages/Edges/Calibration/LiveDeviations/LiveDeviations';


// The panel's title
const TITLE = 'Live calibration deviations';

// The line under the table, after its counts
const NOTE = 'The fee is the taker rate measured on chain (refreshed nightly) × the ask price, in the same units as the spread. Categories can be empty while the analytics aggregates are being prepared; Up/Down markets found on chain are left out (without their text, their window is unknown).';







// -----------------------------------------------------------
// liveAnswer
// -----------------------------------------------------------
//
// The double's live answer with its fits named the way the
// API names them — a category's fit at E−24 h (group_of) —
// where the shared fixture writes "sports:30d+" and "mid". A
// fresh copy every call.
//
// Used by:
//   - renderPanel and the tests (below)
// -----------------------------------------------------------

function liveAnswer() {
  const body = f.calibrationLive();
  body.markets[0] = { ...body.markets[0], group: 'sports', anchor: 'E24h' };
  body.markets[1] = { ...body.markets[1], group: 'economics', anchor: 'E24h' };
  return body;
}







// -----------------------------------------------------------
// renderPanel
// -----------------------------------------------------------
//
// The panel, answered with the API-worded live table unless
// the test answers it itself.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderPanel({ answer = true } = {}) {
  if (answer) given.json('get', '/edges/calibration/live', liveAnswer());
  return renderPage(<LiveDeviations />);
}







// -----------------------------------------------------------
// liveTable
// -----------------------------------------------------------
//
// The deviations table, once the answer is in.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function liveTable() {
  await screen.findByText(/markets?, window/);
  return within(card(TITLE)).getByRole('table');
}







// -----------------------------------------------------------
// The panel
// -----------------------------------------------------------

describe('LiveDeviations — the panel', () => {

  it('says, before anything else, that this is information and not a trading signal', async () => {
    renderPanel();

    const warning = within(card(TITLE)).getByRole('alert');
    expect(warning).toHaveTextContent(/^This is information, not a trading signal\. The study found no rule that survives realistic costs out of sample/);
    expect(within(warning).getByText('This is information, not a trading signal.').tagName).toBe('B');
    await liveTable();
  });


  it('names what it compares', async () => {
    renderPanel();

    expect(within(card(TITLE)).getByText('Where the current price differs from the study\'s recalibrated probability')).toBeInTheDocument();
    await liveTable();
  });


  it('asks for the last hour\'s deviations, at most 100, sending no filter that is not set', async () => {
    const calls = given.capture('get', '/edges/calibration/live', liveAnswer());
    renderPanel({ answer: false });
    await liveTable();

    expect(calls.map((call) => call.query)).toEqual([{ window: '60', limit: '100' }]);
  });


  it('shows when it was refreshed (Europe/Vilnius) and how often it refreshes', async () => {
    freezeClock();
    renderPanel();
    await liveTable();

    expect(within(card(TITLE)).getByText(/^Updated 14:00:00/)).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('· every 60 s')).toBeInTheDocument();
  });


  it('asks again every 60 s', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls = given.capture('get', '/edges/calibration/live', liveAnswer());
    renderPanel({ answer: false });
    await liveTable();

    await act(async () => { await vi.advanceTimersByTimeAsync(60000); });

    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1].query).toEqual({ window: '60', limit: '100' });
  });
});







// -----------------------------------------------------------
// The table
// -----------------------------------------------------------

describe('LiveDeviations — the table', () => {

  it('heads its columns', async () => {
    renderPanel();

    expect(headerTexts(await liveTable())).toEqual(['Market', 'Model', 'Price', 'Recalibrated', 'Deviation', 'Half spread', 'Fee', 'Exceeds costs', 'Last trade']);
  });


  it('shows each market with its fit, prices, deviation, costs, cost test and last fill', async () => {
    freezeClock();
    renderPanel();

    expect(bodyRows(await liveTable())).toEqual([
      [`${f.QUESTION_OPEN}Sports`, 'SportsE−24 h · b = 1.06', '41.0%', '46.8%', '+5.8 ppOutcome 1 cheap', '1¢', '1.2¢', 'Exceeds', '1 min ago'],
      [`${f.QUESTION_RESOLVED}Economics`, 'EconomicsE−24 h · b = 1.01', '91.0%', '91.7%', '+0.7 ppOutcome 1 cheap', '0.50¢', '0.40¢', 'No', '2 d ago'],
    ]);
  });


  it('links each market to its page', async () => {
    renderPanel();
    await liveTable();

    expect(screen.getByRole('link', { name: f.QUESTION_OPEN })).toHaveAttribute('href', `/markets/${f.MARKET_OPEN}`);
    expect(screen.getByRole('link', { name: f.QUESTION_RESOLVED })).toHaveAttribute('href', `/markets/${f.MARKET_RESOLVED}`);
  });


  it('links a market without a question by its shortened id', async () => {
    const body = liveAnswer();
    body.markets[0] = { ...body.markets[0], question: null };
    given.json('get', '/edges/calibration/live', body);
    renderPanel({ answer: false });
    await liveTable();

    expect(screen.getByRole('link', { name: '0xa1a1…a1a1' })).toHaveAttribute('href', `/markets/${f.MARKET_OPEN}`);
  });


  it('puts the fit in the model\'s tooltip and the exact last fill time in its own', async () => {
    freezeClock();
    renderPanel();
    await liveTable();

    expect(screen.getByTitle('a = 0.04, b = 1.06, n = 18,342 (research)')).toHaveTextContent('SportsE−24 h · b = 1.06');
    expect(screen.getByText('1 min ago')).toHaveAttribute('title', '2026-10-26 13:58:25');
  });


  it('says the outcome is expensive when the deviation is negative', async () => {
    const body = liveAnswer();
    body.markets[0] = { ...body.markets[0], p_adj: 0.352, edge1: -0.058 };
    given.json('get', '/edges/calibration/live', body);
    renderPanel({ answer: false });

    expect(bodyRows(await liveTable())[0][4]).toBe('−5.8 ppOutcome 1 expensive');
  });


  it('names an up/down window\'s fit and shows a fit it does not know as the API named it', async () => {
    const body = liveAnswer();
    body.markets[0] = { ...body.markets[0], group: 'updown_15m', anchor: 'W10' };
    body.markets[1] = { ...body.markets[1], group: 'esports', anchor: 'E12h', fit: null };
    given.json('get', '/edges/calibration/live', body);
    renderPanel({ answer: false });

    const rows = bodyRows(await liveTable());
    expect(rows[0][1]).toBe('Up/Down · 15 minW10 · b = 1.06');
    expect(rows[1][1]).toBe('esportsE12h');
  });


  it('counts the markets, the window and the fits under the table', async () => {
    renderPanel();
    await liveTable();

    expect(screen.getByText(/markets?, window/)).toHaveTextContent(`2 markets, window 60 min, fitted models: 12. ${NOTE}`);
  });
});







// -----------------------------------------------------------
// The filters
// -----------------------------------------------------------

describe('LiveDeviations — the filters', () => {

  it('starts on the last hour, every category, every deviation', async () => {
    renderPanel();
    await liveTable();

    expect(screen.getByRole('combobox', { name: 'Window' })).toHaveTextContent('1 h');
    expect(screen.getByRole('combobox', { name: 'Category' })).toHaveTextContent('All');
    expect(screen.getByRole('switch', { name: 'Only above costs' })).not.toBeChecked();
  });


  it('offers the three lookbacks and every category but crypto up/down', async () => {
    const { user } = renderPanel();
    await liveTable();

    await user.click(screen.getByRole('combobox', { name: 'Window' }));
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['30 min', '1 h', '3 h']);
    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());

    await user.click(screen.getByRole('combobox', { name: 'Category' }));
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['All', 'Politics', 'Sports', 'Other crypto', 'Economics', 'Culture', 'Weather', 'Other']);
  });


  it('asks for the chosen lookback', async () => {
    const calls = given.capture('get', '/edges/calibration/live', liveAnswer());
    const { user } = renderPanel({ answer: false });
    await liveTable();

    await choose(user, 'Window', '3 h');

    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1].query).toEqual({ window: '180', limit: '100' });
  });


  it('asks for the chosen category, and for every one again on "All"', async () => {
    const calls = given.capture('get', '/edges/calibration/live', liveAnswer());
    const { user } = renderPanel({ answer: false });
    await liveTable();

    await choose(user, 'Category', 'Sports');
    await waitFor(() => expect(calls).toHaveLength(2));
    await choose(user, 'Category', 'All');

    await waitFor(() => expect(calls).toHaveLength(3));
    expect(calls[1].query).toEqual({ window: '60', limit: '100', category: 'sports' });
    expect(calls[2].query).toEqual({ window: '60', limit: '100' });
  });


  it('asks only for the deviations above costs when the switch is on', async () => {
    const calls = given.capture('get', '/edges/calibration/live', liveAnswer());
    const { user } = renderPanel({ answer: false });
    await liveTable();

    await user.click(screen.getByRole('switch', { name: 'Only above costs' }));

    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1].query).toEqual({ window: '60', limit: '100', actionable: '1' });
    expect(screen.getByRole('switch', { name: 'Only above costs' })).toBeChecked();
  });


  it('keeps the previous rows on screen while the new filter\'s answer is on its way', async () => {
    const { user } = renderPanel();
    await liveTable();
    given.hang('get', '/edges/calibration/live');

    await choose(user, 'Window', '30 min');
    await settle(100);

    expect(screen.getByRole('link', { name: f.QUESTION_OPEN })).toBeInTheDocument();
    expect(screen.queryByText('Computing the deviations…')).toBeNull();
  });


  it('shows the new filter\'s rows once they arrive', async () => {
    const { user } = renderPanel();
    await liveTable();
    const sports = liveAnswer();
    sports.markets = sports.markets.slice(0, 1);
    given.json('get', '/edges/calibration/live', sports);

    await choose(user, 'Category', 'Sports');

    await waitFor(() => expect(screen.queryByRole('link', { name: f.QUESTION_RESOLVED })).toBeNull());
    expect(screen.getByText(/markets?, window/)).toHaveTextContent(/^1 market, window 60 min/);
  });


  it('says a filter\'s answer failed instead of showing the previous filter\'s rows', async () => {
    const { user } = renderPanel();
    await liveTable();
    given.error('get', '/edges/calibration/live', 'internal server error', 500);

    await choose(user, 'Category', 'Culture');
    await settle(300);

    expect(within(card(TITLE)).getByText(SAYS.server)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: f.QUESTION_OPEN })).toBeNull();
  });
});







// -----------------------------------------------------------
// Empty, loading and failed
// -----------------------------------------------------------

describe('LiveDeviations — empty, loading and failed', () => {

  it('says no market traded two-sided in the window', async () => {
    given.json('get', '/edges/calibration/live', { ...liveAnswer(), markets: [] });
    renderPanel({ answer: false });

    expect(await within(card(TITLE)).findByText('No deviations')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('No market traded two-sided in the chosen window.')).toBeInTheDocument();
    expect(screen.getByText(/markets?, window/)).toHaveTextContent(/^0 markets, window 60 min/);
  });


  it('says no deviation clears the costs — exactly what the study found — with the switch on', async () => {
    const { user } = renderPanel();
    await liveTable();
    given.json('get', '/edges/calibration/live', { ...liveAnswer(), markets: [] });

    await user.click(screen.getByRole('switch', { name: 'Only above costs' }));

    expect(await within(card(TITLE)).findByText('No deviations above costs')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText('No current deviation exceeds half the spread + the fee + a 1% margin — exactly what the study found.')).toBeInTheDocument();
  });


  it('computes while the first answer is on its way, the stamp saying it loads', async () => {
    given.hang('get', '/edges/calibration/live');
    renderPanel({ answer: false });

    expect(await within(card(TITLE)).findByText('Computing the deviations…')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText(/^Loading…/)).toBeInTheDocument();
    expect(within(card(TITLE)).queryByRole('table')).toBeNull();
  });


  it('shows a failed first answer as the red error, and recovers on retry', async () => {
    given.sequence('get', '/edges/calibration/live', [{ status: 503, body: { error: 'the query took too long — narrow the time window or the filters' } }, { body: liveAnswer() }]);
    const { user } = renderPanel({ answer: false });

    await expectQueryError({ summary: SAYS.timeout, detail: 'the query took too long — narrow the time window or the filters' });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByRole('link', { name: f.QUESTION_OPEN })).toBeInTheDocument();
    expect(screen.queryByText(SAYS.timeout)).toBeNull();
  });


  it('keeps the rows and says nothing when a later poll fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    given.sequence('get', '/edges/calibration/live', [{ body: liveAnswer() }, { status: 500, body: { error: 'internal server error' } }]);
    renderPanel({ answer: false });
    await liveTable();

    await act(async () => { await vi.advanceTimersByTimeAsync(60000); });
    await settle(100);

    expect(screen.getByRole('link', { name: f.QUESTION_OPEN })).toBeInTheDocument();
    expect(screen.queryByText(SAYS.server)).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The live route under every answer it can get: a failure is
// the red QueryError in the panel, the loading state its
// "Computing the deviations…", the data the markets' links.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/calibration/live',
  fixture: f.calibrationLive(),
  render: () => renderPanel({ answer: false }),
  chrome: () => screen.getByRole('heading', { level: 2, name: TITLE }),
  loaded: async () => { expect(await screen.findByRole('link', { name: f.QUESTION_OPEN })).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  loading: () => screen.getByText('Computing the deviations…'),
});
