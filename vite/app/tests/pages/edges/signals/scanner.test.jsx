// -----------------------------------------------------------
//  [*] Tests — Signals: ScannerSection, the smart-money scanner
//  (GET /signals)
//
//  The live side of the signals study against the backend
//  double: the banner (analytics, not a strategy) with the
//  API's own research note; when the table was rebuilt and
//  the 5 min re-read; the controls — ranking, category,
//  skilled-holder floor, staleness — and the request each one
//  sends (limit 100 always); every column of a row — the
//  market linked to its page (a chain-only market by its
//  id), its category, the last price with its age and the
//  staleness chip, the skilled holders long / short, their
//  net position and flows, the bottom tier's flow, the
//  volume — and its dashes when a value is missing; the
//  pending state before the first build (ready: false), the
//  empty list, loading, a failed first read and a failed
//  re-read; the last answer kept while a new one loads; and
//  the backend contract of GET /signals.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { freezeClock } from '../../../support/setup';
import { optionsOf, pick, select, tableHeaders, tableRows } from '../../../support/f/edges';
import * as f from '../../../support/backend/fixtures';
import ScannerSection from '@/systemPages/AdminPages/Edges/Signals/ScannerSection/ScannerSection';


// The panel's title (also the table's caption)
const SCANNER = 'Smart-money scanner';

// The API's research note, which the banner always quotes
const NOTE = 'Research (signals): skilled flow adds little beyond the price, mostly in stale markets; no trading rule survived costs.';







// -----------------------------------------------------------
// renderScanner
// -----------------------------------------------------------
//
// The scanner on the signals page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderScanner() {
  return renderPage(<ScannerSection />, { route: '/edges/signals' });
}







// -----------------------------------------------------------
// scannerTable
// -----------------------------------------------------------
//
// The scanner's table, found by its caption once it is there.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function scannerTable() {
  return screen.findByRole('table', { name: SCANNER });
}







// -----------------------------------------------------------
// scannerWith
// -----------------------------------------------------------
//
// The fixtures' scanner answer with its markets replaced, or
// with the first market changed.
//
// Used by:
//   - the tests that vary the rows (below)
// -----------------------------------------------------------

function scannerWith({ markets, first } = {}) {
  const body = f.signals();
  if (markets) body.markets = markets;
  if (first) body.markets[0] = { ...body.markets[0], ...first, skilled: { ...body.markets[0].skilled, ...first.skilled } };
  return body;
}







// -----------------------------------------------------------
// The banner and the stamps
// -----------------------------------------------------------
//
// What the panel says before the table: the verdict, the
// research note, when the table was rebuilt.
// -----------------------------------------------------------

describe('ScannerSection — the banner and the stamps', () => {

  it('says it is analytics, not a strategy, and quotes the API\'s research note without a language override', async () => {
    renderScanner();
    const note = await screen.findByText(`Research note: ${NOTE}`);
    expect(note).not.toHaveAttribute('lang');
    expect(note.closest('[role="alert"]')).toHaveTextContent(
      'Analytics, not a strategy. The study found the skilled flow slightly informative beyond the price — almost only where the price is stale; no rule built on it beat costs out of sample, and the information\'s half-life is about 5 min. Read it, don\'t trade on it.',
    );
  });


  it('leaves the note line out when the answer carries none', async () => {
    given.json('get', '/signals', { ...f.signals(), note: null });
    renderScanner();
    await scannerTable();
    expect(screen.queryByText(/^Research note:/)).toBeNull();
  });


  it('says how long ago the table was rebuilt, and stamps the last read and the 5 min re-read', async () => {
    freezeClock();
    renderScanner();
    expect(await screen.findByText('Where the skilled wallets hold positions · recomputed 20 min ago')).toBeInTheDocument();
    expect(screen.getByText('Updated 14:00:00')).toBeInTheDocument();
    expect(screen.getByText('· every 300 s')).toBeInTheDocument();
  });


  it('shows the plain subtitle, the spinner and "Loading…" before the first answer', async () => {
    given.hang('get', '/signals');
    renderScanner();
    expect(await screen.findByText('Loading the scanner…')).toBeInTheDocument();
    expect(screen.getByText('Where the skilled wallets hold positions and traded in the last 24 h')).toBeInTheDocument();
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(screen.queryByRole('table')).toBeNull();
  });
});







// -----------------------------------------------------------
// The controls
// -----------------------------------------------------------
//
// Ranking, category, holder floor and staleness — the
// request each one sends.
// -----------------------------------------------------------

describe('ScannerSection — the controls', () => {

  it('asks by net open flow, every category, at least 3 skilled holders, any staleness, 100 markets', async () => {
    const calls = given.capture('get', '/signals', f.signals());
    renderScanner();
    await scannerTable();
    expect(calls[0].query).toEqual({ sort: 'net_open', min_holders: '3', stale: 'any', limit: '100' });
    expect(select('Sort by')).toHaveTextContent('Net flow since open');
    expect(select('Category')).toHaveTextContent('All');
    expect(select('Skilled holders')).toHaveTextContent('≥ 3');
    expect(select('Freshness')).toHaveTextContent('All markets');
  });


  it('offers four rankings, every category, five holder floors and three staleness filters', async () => {
    const { user } = renderScanner();
    await scannerTable();
    expect(await optionsOf(user, 'Sort by')).toEqual(['Net flow since open', 'Net flow over 24 h', 'Number of skilled holders', 'Lean: long − short']);
    expect(await optionsOf(user, 'Category')).toEqual(['All', 'Politics', 'Sports', 'Crypto Up/Down', 'Other crypto', 'Economics', 'Culture', 'Weather', 'Other']);
    expect(await optionsOf(user, 'Skilled holders')).toEqual(['≥ 1', '≥ 3', '≥ 5', '≥ 10', '≥ 25']);
    expect(await optionsOf(user, 'Freshness')).toEqual(['All markets', 'No trades for > 1 h', 'No trades for > 24 h']);
  });


  it('sends each choice to the API', async () => {
    const calls = given.capture('get', '/signals', f.signals());
    const { user } = renderScanner();
    await scannerTable();
    await pick(user, 'Sort by', 'Lean: long − short');
    await waitFor(() => expect(calls.at(-1).query.sort).toBe('lean'));
    await pick(user, 'Category', 'Sports');
    await waitFor(() => expect(calls.at(-1).query.category).toBe('sports'));
    await pick(user, 'Skilled holders', '≥ 10');
    await waitFor(() => expect(calls.at(-1).query.min_holders).toBe('10'));
    await pick(user, 'Freshness', 'No trades for > 24 h');
    await waitFor(() => expect(calls.at(-1).query).toEqual({ sort: 'lean', category: 'sports', min_holders: '10', stale: '24h', limit: '100' }));
  });


  it('shows only the markets the API answers for a category', async () => {
    const { user } = renderScanner();
    const table = await scannerTable();
    await pick(user, 'Category', 'Crypto Up/Down');
    await waitFor(() => expect(tableRows(table)).toHaveLength(1));
    expect(within(table).getByRole('link', { name: '0xc3c3…c3c3' })).toBeInTheDocument();
    expect(screen.getByText(/^1 market\./)).toBeInTheDocument();
  });


  it('keeps the last answer on screen, faded, while the new one is on its way', async () => {
    const { user } = renderScanner();
    const table = await scannerTable();
    given.hang('get', '/signals');
    await pick(user, 'Sort by', 'Number of skilled holders');
    await settle(100);
    expect(tableRows(table)).toHaveLength(2);
    expect(screen.queryByText('Loading the scanner…')).toBeNull();
    // the fade is the table's own dim class — it is how "loading" shows
    expect(table).toHaveClass('opacity-50');
  });
});







// -----------------------------------------------------------
// The rows
// -----------------------------------------------------------
//
// Every column of a market, and the dashes for what is
// missing.
// -----------------------------------------------------------

describe('ScannerSection — the rows', () => {

  it('heads its columns, each with its explanation where it needs one', async () => {
    renderScanner();
    const table = await scannerTable();
    expect(tableHeaders(table)).toEqual(['Market', 'Price', 'Skilled long / short', 'Net position', 'Flow since open', 'Flow 24 h', 'Taker 24 h', 'Bottom 5% 24 h', 'Volume 24 h']);
    expect(within(table).getByRole('columnheader', { name: 'Price' })).toHaveAttribute('title', 'The last price of outcome 1 and the time since the last trade');
    expect(within(table).getByRole('columnheader', { name: 'Skilled long / short' })).toHaveAttribute('title', 'How many skilled (top 5%) holders hold outcome 1 / the other outcome');
    expect(within(table).getByRole('columnheader', { name: 'Net position' })).toHaveAttribute('title', 'The skilled holders\' outcome 1 tokens, summed');
    expect(within(table).getByRole('columnheader', { name: 'Taker 24 h' })).toHaveAttribute('title', 'Only the skilled wallets\' own taker trades');
  });


  it('shows a market with its question, category, price and age, holders, position and flows', async () => {
    freezeClock();
    renderScanner();
    const table = await scannerTable();
    expect(tableRows(table)[0]).toEqual([
      `${f.QUESTION_OPEN}Sports`, '41¢5 min – 1 h', '7 / 2', '+41.2K', '+$15.8K', '+$2.3K', '+$1.9K', '−$600', '$10.9K',
    ]);
    expect(within(table).getByRole('link', { name: f.QUESTION_OPEN })).toHaveAttribute('href', `/markets/${f.MARKET_OPEN}`);
    expect(within(table).getByText('41¢')).toHaveAttribute('title', '1 min ago');
    expect(within(table).getByText('5 min – 1 h').getAttribute('title')).toMatch(/^Time since the last trade\./);
  });


  it('links a chain-only market without a question by its id', async () => {
    renderScanner();
    const table = await scannerTable();
    expect(tableRows(table)[1]).toEqual(['0xc3c3…c3c3Crypto Up/Down', '63¢Active · ≤ 5 min', '3 / 0', '+2,700', '+$1.7K', '+$1.7K', '+$400', '$0.00', '$18.5K']);
    expect(within(table).getByRole('link', { name: '0xc3c3…c3c3' })).toHaveAttribute('href', `/markets/${f.MARKET_UPDOWN}`);
  });


  it('marks a stale price and the other freshness buckets with their chips', async () => {
    given.json('get', '/signals', scannerWith({
      markets: [
        { ...f.signals().markets[0], stale_bucket: '>24h' },
        { ...f.signals().markets[1], stale_bucket: '1h-24h' },
      ],
    }));
    renderScanner();
    const table = await scannerTable();
    expect(within(table).getByText('Stale price · > 24 h')).toBeInTheDocument();
    expect(within(table).getByText('1–24 h')).toBeInTheDocument();
  });


  it('writes dashes for a market without a price, a bucket, a category or skilled numbers', async () => {
    given.json('get', '/signals', scannerWith({
      markets: [{ condition_id: f.MARKET_OPEN, question: f.QUESTION_OPEN, slug: null, category: null, last_price1: null, last_at: null, stale_bucket: null, skilled: null, bottom_net_24h: null, usd_all_24h: null }],
    }));
    renderScanner();
    const table = await scannerTable();
    expect(tableRows(table)[0]).toEqual([f.QUESTION_OPEN, '——', '— / —', '—', '—', '—', '—', '—', '—']);
  });


  it('prints a net short position with the true minus and a category it does not know raw', async () => {
    given.json('get', '/signals', scannerWith({ first: { category: 'esports', skilled: { net_position_tokens: -1250.5 } } }));
    renderScanner();
    const table = await scannerTable();
    const [market, , , position] = tableRows(table)[0];
    expect(market).toBe(`${f.QUESTION_OPEN}esports`);
    expect(position).toBe('−1,250.5');
  });


  it('counts the markets and explains the units under the table', async () => {
    renderScanner();
    await scannerTable();
    expect(screen.getByText(/^2 markets\./)).toHaveTextContent('2 markets. Flows in USD, positive toward outcome 1; skilled = the top 5% by skill score (in crypto Up/Down markets, by that domain\'s own score).');
  });
});







// -----------------------------------------------------------
// Pending, empty and failed
// -----------------------------------------------------------
//
// Before the first build, when the filters match nothing,
// and when a read fails.
// -----------------------------------------------------------

describe('ScannerSection — pending, empty and failed', () => {

  it('says the scanner is not built yet — a pending state, not an error — before the first hourly run', async () => {
    given.json('get', '/signals', { ...f.signals(), ready: false, markets: [] });
    renderScanner();
    expect(await screen.findByText('The scanner is not ready yet')).toBeInTheDocument();
    expect(screen.getByText(/^The table is recomputed every hour \(the refresh_signals job\)/)).toBeInTheDocument();
    expect(screen.queryByRole('table')).toBeNull();
    expect(screen.getAllByRole('alert')).toHaveLength(1);
  });


  it('says no markets were found and suggests a lower holder floor', async () => {
    given.json('get', '/signals', scannerWith({ markets: [] }));
    renderScanner();
    await scannerTable();
    expect(screen.getByText('No markets found')).toBeInTheDocument();
    expect(screen.getByText('Change the filters — e.g. lower the skilled-holder floor.')).toBeInTheDocument();
    expect(screen.getByText(/^0 markets\./)).toBeInTheDocument();
  });


  it('shows a failed first read with the backend\'s sentence and recovers on "Try again"', async () => {
    given.error('get', '/signals', 'min_holders must be between 1 and 100');
    const { user } = renderScanner();
    await expectQueryError({ summary: SAYS.badRequest, detail: 'min_holders must be between 1 and 100' });
    given.json('get', '/signals', f.signals());
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await scannerTable()).toBeInTheDocument();
  });


  it('re-reads the table every 5 minutes and keeps the rows, without an error, when a re-read fails', async () => {
    vi.useFakeTimers({ now: f.FIXTURE_NOW, shouldAdvanceTime: true });
    const answers = [];
    given.capture('get', '/signals', () => {
      answers.push(answers.length);
      return answers.length === 1 ? f.signals() : new Response(JSON.stringify({ error: 'internal server error' }), { status: 500, headers: { 'Content-Type': 'application/json' } });
    });
    renderScanner();
    const table = await scannerTable();
    await act(async () => { await vi.advanceTimersByTimeAsync(300000); });
    await waitFor(() => expect(answers).toHaveLength(2));
    await settle(100);
    expect(tableRows(table)).toHaveLength(2);
    expect(screen.queryByText(SAYS.server)).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// Every response variant of GET /signals: failures are the
// QueryError, loading the spinner, the table lands with the
// data.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/signals',
  fixture: f.signals(),
  route: '/edges/signals',
  render: () => { renderScanner(); },
  chrome: () => screen.getByRole('heading', { level: 2, name: SCANNER }),
  loaded: async () => { expect(within(await scannerTable()).getByRole('link', { name: f.QUESTION_OPEN })).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => screen.getByText('Loading the scanner…'),
});
