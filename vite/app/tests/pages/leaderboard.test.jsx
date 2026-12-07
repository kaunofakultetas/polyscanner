// -----------------------------------------------------------
//  [*] Tests — Leaderboard page (route /leaderboard)
//
//  The wallet ranking against the backend double, mounted on
//  /leaderboard as the guard renders it, the router's address
//  read from a probe: the heading, the tab title and when the
//  ranking was computed; the first request (by PnL, at least
//  20 resolved markets, 100 wallets, no filter sent); one grid
//  row per wallet — the place, the wallet linked to its page,
//  PnL and ROI signed, win rate, volume, resolved markets
//  (all markets on hover), the archetype chip, the top
//  category, both skill scores with their tier chips, both
//  informedness scores, the last trade — a row click opening
//  the wallet, the ranked metric's column moved next to the
//  wallet and tinted, client-side sorting that leaves the API
//  alone; the metric switch (seven metrics, each its own
//  request, its own chart title); the filters — category,
//  archetype (suggestions or free text, a "Clear" button to
//  empty it), skill tier, the debounced minimum of resolved
//  markets (merged into a metric picked meanwhile), the list
//  size — in the URL (defaults left out), sent as parameters,
//  read back from a pasted link, junk values falling back to
//  the defaults; the top-ten chart card with its table view;
//  the fee footnote; the not-ready ranking (ready: false), the
//  empty and the still-computing informedness lists, the red
//  QueryError with its retry; and the backend contract of
//  GET /leaderboard, rows without an address among its
//  variants.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { given } from '../support/backend/server';
import { describeEndpointContract, expectQueryError, settle } from '../support/backend/contract';
import { freezeClock } from '../support/setup';
import { currentPath, currentQuery, renderRouted } from '../support/c/router';
import { columnOf, headersOf, rowElements, rowsOf, section } from '../support/c/reading';
import * as f from '../support/backend/fixtures';
import Leaderboard from '@/systemPages/AdminPages/Leaderboard/Leaderboard';


// The grid's columns while ranking by PnL, in order
const COLUMNS = [
  '#', 'Wallet', 'PnL', 'ROI', 'Win rate', 'Volume', 'Resolved', 'Archetype', 'Category',
  'Skill', 'Skill (crypto)', 'Informed', 'Informed (crypto)', 'Last',
];

// The two ranked wallets as their rows read (the clock frozen
// at FIXTURE_NOW)
const ROWS = [
  ['1', '0x5a5a…5a5a', '+$412.3K', '+21.7%', '61.0%', '$2.8M', '171', 'Professional trader', 'Sports', 'Top 1%4.12', '—', '3.05', '—', '3 h ago'],
  ['2', '0x6b6b…6b6b', '+$91.8K', '+0.5%', '52.0%', '$38.9M', '1,702', 'Market maker', 'Crypto Up/Down', '1.20', 'Top 5%2.40', '−0.80', '0.40', 'just now'],
];

// Each metric: its toggle, the chart title and the column
// the grid moves next to the wallet
const METRICS = [
  ['PnL', 'pnl', 'Top 10 by PnL', 'PnL'],
  ['ROI', 'roi', 'Top 10 by ROI', 'ROI'],
  ['Volume', 'volume', 'Top 10 by volume', 'Volume'],
  ['Skill', 'skill_score', 'Top 10 by skill score', 'Skill'],
  ['Skill (crypto)', 'skill_score_ud', 'Top 10 by crypto skill score', 'Skill (crypto)'],
  ['Informed', 'informed_score', 'Top 10 by informed score', 'Informed'],
  ['Informed (crypto)', 'informed_score_ud', 'Top 10 by crypto informed score', 'Informed (crypto)'],
];

// The text under the ranking
const FOOTNOTE = 'PnL and ROI are net of on-chain fees (V2 era); the fill tape has no fees before 2026-04-28, so earlier fills count without them. The score rankings (skill and informedness) leave out wallets with less than $10k of volume.';







// -----------------------------------------------------------
// renderBoard
// -----------------------------------------------------------
//
// Mounts the page on /leaderboard as the guard renders it, at
// the route given (query and all), next to the location
// probe that reports where the router stands.
//
// Used by:
//   - every test below and the contract matrix
// -----------------------------------------------------------

const renderBoard = (route = '/leaderboard') => renderRouted(<Leaderboard authData={f.me()} />, { route, path: '/leaderboard' });







// -----------------------------------------------------------
// ranked
// -----------------------------------------------------------
//
// Waits for the first wallet's link — the ranking is on
// screen.
//
// Used by:
//   - the ranking, metric, chart and filter tests, the
//     contract matrix
// -----------------------------------------------------------

const ranked = () => screen.findByRole('link', { name: '0x5a5a…5a5a' });







// -----------------------------------------------------------
// grid
// -----------------------------------------------------------
//
// The ranking's DataGrid.
//
// Used by:
//   - the ranking and metric tests, the loading checks
// -----------------------------------------------------------

const grid = () => screen.getByRole('grid');







// -----------------------------------------------------------
// metricButton
// -----------------------------------------------------------
//
// One toggle of the metric switch ("Metric"), by its label.
//
// Used by:
//   - the metric and filter tests
// -----------------------------------------------------------

const metricButton = (name) => within(screen.getByRole('group', { name: 'Metric' })).getByRole('button', { name });







// -----------------------------------------------------------
// minField
// -----------------------------------------------------------
//
// The debounced "Min. resolved markets" number input.
//
// Used by:
//   - the minimum-of-markets tests
// -----------------------------------------------------------

const minField = () => screen.getByRole('spinbutton', { name: 'Min. resolved markets' });







// -----------------------------------------------------------
// choose
// -----------------------------------------------------------
//
// Opens a select by its label and picks an option, then
// waits for the menu to close — an open menu hides the rest
// of the page from role queries.
//
// Used by:
//   - the category, tier and list-size tests
// -----------------------------------------------------------

async function choose(user, label, option) {
  await user.click(screen.getByRole('combobox', { name: new RegExp(`^${label}`) }));
  await user.click(await screen.findByRole('option', { name: option }));
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
}







// -----------------------------------------------------------
// boardWith
// -----------------------------------------------------------
//
// Answers /leaderboard with an edited copy of the fixture's
// ranking for the rest of the test.
//
// Used by:
//   - the chart and empty-list tests
// -----------------------------------------------------------

function boardWith(edit) {
  const body = f.leaderboard();
  edit(body);
  given.json('get', '/leaderboard', body);
}







// -----------------------------------------------------------
// The ranking
// -----------------------------------------------------------
//
// The rows of the default ranking (by PnL) as the API
// answers them: the columns, the values as a user reads
// them, the links into the wallets, the client-side sort.
// -----------------------------------------------------------

describe('Leaderboard — the ranking', () => {

  it('is titled "Leaderboard" — on the page and in the tab — and says when the ranking was computed', async () => {
    renderBoard();
    expect(screen.getByRole('heading', { level: 1, name: 'Leaderboard' })).toBeInTheDocument();
    expect(screen.getByText('Wallets ranked by their results in resolved markets')).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe('Leaderboard · Polyscanner'));
    expect(await screen.findByText('Computed 2026-10-26 08:00')).toBeInTheDocument();
  });


  it('asks for the 100 best by PnL with at least 20 resolved markets, sending no filter', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    renderBoard();
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query).toEqual({ metric: 'pnl', min_markets: '20', limit: '100' });
  });


  it('names its columns, the ranked PnL right after the wallet', async () => {
    renderBoard();
    await ranked();
    expect(headersOf(grid())).toEqual(COLUMNS);
  });


  it('shows a row per wallet in the API\'s order', async () => {
    freezeClock();
    renderBoard();
    await ranked();
    expect(rowsOf(grid())).toEqual(ROWS);
  });


  it('gives the number of all markets as the tooltip of the resolved ones', async () => {
    renderBoard();
    await ranked();
    expect(within(rowElements(grid())[0]).getByText('171')).toHaveAttribute('title', 'Markets in total: 214');
  });


  it('links each wallet to its page', async () => {
    renderBoard();
    expect(await ranked()).toHaveAttribute('href', `/wallets/${f.WALLET_SHARP}`);
    expect(screen.getByRole('link', { name: '0x6b6b…6b6b' })).toHaveAttribute('href', `/wallets/${f.WALLET_MAKER}`);
  });


  it('opens the wallet with a click anywhere on its row', async () => {
    const { user } = renderBoard();
    await ranked();
    await user.click(within(rowElements(grid())[1]).getByText('Market maker'));
    expect(await screen.findByText(`Other page: /wallets/${f.WALLET_MAKER}`)).toBeInTheDocument();
  });


  it('sorts the rows it has on a column click, without asking the API again — the place keeps the API\'s order visible', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    // (a sortable header's name carries its "Sort" button)
    await user.click(screen.getByRole('columnheader', { name: /^Volume/ }));
    await user.click(screen.getByRole('columnheader', { name: /^Volume/ }));
    await waitFor(() => expect(columnOf(grid(), '#')).toEqual(['2', '1']));
    expect(columnOf(grid(), 'Volume')).toEqual(['$38.9M', '$2.8M']);
    expect(calls).toHaveLength(1);
  });


  it('tints the ranked metric\'s column', async () => {
    renderBoard();
    await ranked();
    const [first] = rowElements(grid());
    expect(within(first).getByText('+$412.3K').closest('[role="gridcell"]')).toHaveClass('bg-[rgba(123,0,63,0.045)]');
    expect(within(first).getByText('$2.8M').closest('[role="gridcell"]')).not.toHaveClass('bg-[rgba(123,0,63,0.045)]');
  });


  it('says PnL and ROI are net of the on-chain fees, and who the score rankings leave out', async () => {
    renderBoard();
    await ranked();
    expect(screen.getByText(/^PnL and ROI are net of on-chain fees/)).toHaveTextContent(FOOTNOTE);
  });
});







// -----------------------------------------------------------
// The metric switch
// -----------------------------------------------------------
//
// Seven metrics, each its own request, its own chart title
// and its own column next to the wallet.
// -----------------------------------------------------------

describe('Leaderboard — the metric switch', () => {

  it('offers the seven metrics, PnL pressed', async () => {
    renderBoard();
    await ranked();
    expect(within(screen.getByRole('group', { name: 'Metric' })).getAllByRole('button').map((button) => button.textContent)).toEqual(METRICS.map(([label]) => label));
    expect(metricButton('PnL')).toHaveAttribute('aria-pressed', 'true');
  });


  it.each(METRICS.slice(1))('ranks by %s: the request, the URL, the chart title and the column next to the wallet', async (label, value, chartTitle, column) => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    await user.click(metricButton(label));
    await waitFor(() => expect(calls.at(-1).query.metric).toBe(value));
    expect(currentQuery()).toEqual({ metric: value });
    expect(await screen.findByRole('heading', { level: 2, name: chartTitle })).toBeInTheDocument();
    expect(headersOf(grid()).slice(0, 3)).toEqual(['#', 'Wallet', column]);
  });


  it('leaves the default metric out of the URL', async () => {
    const { user } = renderBoard('/leaderboard?metric=roi');
    await ranked();
    await user.click(metricButton('PnL'));
    await waitFor(() => expect(currentQuery()).toEqual({}));
  });


  it('keeps the metric when the pressed toggle is clicked again', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    await user.click(metricButton('PnL'));
    await settle(100);
    expect(metricButton('PnL')).toHaveAttribute('aria-pressed', 'true');
    expect(calls).toHaveLength(1);
  });
});







// -----------------------------------------------------------
// The top-ten chart
// -----------------------------------------------------------
//
// The bars themselves are drawn by recharts, which has no
// size to draw in under jsdom — the card's table view is the
// accessible twin that holds every value.
// -----------------------------------------------------------

describe('Leaderboard — the top-ten chart', () => {

  it('titles the card by the metric and the filters', async () => {
    renderBoard();
    await ranked();
    const card = section('Top 10 by PnL');
    expect(within(card).getByText('With the chosen filters')).toBeInTheDocument();
  });


  it('lists the top wallets with the metric in its own format in the table view', async () => {
    const { user } = renderBoard();
    await ranked();
    const card = section('Top 10 by PnL');
    await user.click(within(card).getByRole('button', { name: 'Table' }));
    const table = within(card).getByRole('table', { name: 'Top 10 by PnL' });
    expect(headersOf(table)).toEqual(['Wallet', 'PnL']);
    expect(rowsOf(table)).toEqual([['0x5a5a…5a5a', '$412.3K'], ['0x6b6b…6b6b', '$91.8K']]);
  });


  it.each([
    ['roi', 'ROI', [['0x5a5a…5a5a', '21.7%'], ['0x6b6b…6b6b', '0.5%']]],
    ['skill_score', 'Skill', [['0x5a5a…5a5a', '4.12'], ['0x6b6b…6b6b', '1.20']]],
    ['skill_score_ud', 'Skill (crypto)', [['0x6b6b…6b6b', '2.40']]],
  ])('prints the %s values in their own format, leaving out wallets without one', async (metric, label, rows) => {
    const { user } = renderBoard(`/leaderboard?metric=${metric}`);
    await ranked();
    const card = screen.getByRole('heading', { level: 2, name: /^Top 10 by/ }).closest('section');
    await user.click(within(card).getByRole('button', { name: 'Table' }));
    const table = within(card).getByRole('table');
    expect(headersOf(table)).toEqual(['Wallet', label]);
    expect(rowsOf(table)).toEqual(rows);
  });


  it('takes ten wallets at most', async () => {
    boardWith((body) => {
      body.wallets = Array.from({ length: 12 }, (_, i) => ({ ...body.wallets[0], rank: i + 1, address: `0x${String(i).padStart(2, '0').repeat(20)}`, pnl_resolved: 1000 - i }));
    });
    const { user } = renderBoard();
    await screen.findByRole('link', { name: '0x0000…0000' });
    const card = section('Top 10 by PnL');
    await user.click(within(card).getByRole('button', { name: 'Table' }));
    expect(rowsOf(within(card).getByRole('table'))).toHaveLength(10);
  });


  it('draws no chart card for an empty list', async () => {
    boardWith((body) => { body.wallets = []; });
    renderBoard();
    expect(await screen.findByText('No wallets found')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 2, name: /^Top 10/ })).toBeNull();
  });


  it('says there is nothing to compare when no top wallet has the metric', async () => {
    boardWith((body) => { for (const wallet of body.wallets) wallet.informed_score_ud = null; });
    renderBoard('/leaderboard?metric=informed_score_ud');
    await ranked();
    expect(within(section('Top 10 by crypto informed score')).getByText('Nothing to compare.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Filters
// -----------------------------------------------------------
//
// Category, archetype, tier, the minimum of resolved markets
// and the list size — in the URL (defaults left out) and in
// the request.
// -----------------------------------------------------------

describe('Leaderboard — filters', () => {

  it('filters by the wallets\' top category', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    await choose(user, 'Category', 'Sports');
    await waitFor(() => expect(calls.at(-1).query.category).toBe('sports'));
    expect(currentQuery()).toEqual({ category: 'sports' });
  });


  it('suggests the archetypes by their names and filters by the one picked', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    await user.type(screen.getByRole('combobox', { name: 'Archetype' }), 'Market');
    await user.click(await screen.findByRole('option', { name: 'Market maker' }));
    await waitFor(() => expect(calls.at(-1).query.archetype).toBe('market_maker'));
    expect(currentQuery()).toEqual({ archetype: 'market_maker' });
    expect(screen.getByRole('combobox', { name: 'Archetype' })).toHaveValue('Market maker');
  });


  it('takes a free-text archetype as the API\'s label — lowercase, underscores for spaces', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    await user.type(screen.getByRole('combobox', { name: 'Archetype' }), 'New Robot{Enter}');
    await waitFor(() => expect(calls.at(-1).query.archetype).toBe('new_robot'));
    expect(currentQuery()).toEqual({ archetype: 'new_robot' });
  });


  it('shows the archetype of a pasted link by its name', async () => {
    renderBoard('/leaderboard?archetype=pro_trader');
    await ranked();
    expect(screen.getByRole('combobox', { name: 'Archetype' })).toHaveValue('Professional trader');
  });


  it('filters by skill tier', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    await choose(user, 'Skill tier', 'Top 1%');
    await waitFor(() => expect(calls.at(-1).query.tier).toBe('top1'));
    expect(currentQuery()).toEqual({ tier: 'top1' });
  });


  it('offers the tiers "All tiers", "Top 1%", "Top 5%" and "Bottom 5%"', async () => {
    const { user } = renderBoard();
    await ranked();
    await user.click(screen.getByRole('combobox', { name: /^Skill tier/ }));
    expect((await screen.findAllByRole('option')).map((option) => option.textContent)).toEqual(['All tiers', 'Top 1%', 'Top 5%', 'Bottom 5%']);
    await user.keyboard('{Escape}');
  });


  it('commits the minimum of resolved markets 500 ms after the last keystroke', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    expect(minField()).toHaveValue(20);
    await user.clear(minField());
    await user.type(minField(), '50');
    await waitFor(() => expect(calls.at(-1).query.min_markets).toBe('50'));
    expect(currentQuery()).toEqual({ min: '50' });
    expect(calls.filter((call) => call.query.min_markets === '5')).toEqual([]);
  });


  it.each([
    ['a negative number', '-3'],
    ['a fraction', '2.5'],
    ['an empty field', ''],
  ])('commits nothing for %s', async (_, typed) => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    await user.clear(minField());
    if (typed) await user.type(minField(), typed);
    await settle(700);
    expect(calls).toHaveLength(1);
    expect(currentQuery()).toEqual({});
  });


  it('lets the minimum go down to zero', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    renderBoard('/leaderboard?min=0');
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query.min_markets).toBe('0');
  });


  it('changes the list size', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    const { user } = renderBoard();
    await ranked();
    await choose(user, 'Show', '200');
    await waitFor(() => expect(calls.at(-1).query.limit).toBe('200'));
    expect(currentQuery()).toEqual({ limit: '200' });
  });


  it('reads every filter from a pasted link, and shows them in the controls', async () => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    renderBoard('/leaderboard?metric=skill_score_ud&category=crypto_updown&archetype=market_maker&tier=top&min=5&limit=50');
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query).toEqual({ metric: 'skill_score_ud', min_markets: '5', category: 'crypto_updown', archetype: 'market_maker', tier: 'top', limit: '50' });
    expect(metricButton('Skill (crypto)')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('combobox', { name: /^Category/ })).toHaveTextContent('Crypto Up/Down');
    expect(screen.getByRole('combobox', { name: 'Archetype' })).toHaveValue('Market maker');
    expect(screen.getByRole('combobox', { name: /^Skill tier/ })).toHaveTextContent('Top 5%');
    expect(minField()).toHaveValue(5);
    expect(screen.getByRole('combobox', { name: /^Show/ })).toHaveTextContent('50');
  });


  it.each([
    ['an unknown metric', '/leaderboard?metric=luck'],
    ['an unknown tier', '/leaderboard?tier=top10'],
    ['a negative minimum', '/leaderboard?min=-5'],
    ['a minimum that is no whole number', '/leaderboard?min=2.5'],
    ['a list size it does not offer', '/leaderboard?limit=7'],
    ['a category the API does not know', '/leaderboard?category=astrology'],
  ])('falls back to the defaults for %s in the URL', async (_, route) => {
    const calls = given.capture('get', '/leaderboard', f.leaderboard());
    renderBoard(route);
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].query).toEqual({ metric: 'pnl', min_markets: '20', limit: '100' });
  });


  it('never lets a late minimum undo a metric picked meanwhile', async () => {
    const { user } = renderBoard();
    await ranked();
    await user.clear(minField());
    await user.type(minField(), '30');
    await user.click(metricButton('ROI'));
    await waitFor(() => expect(currentQuery()).toEqual({ metric: 'roi', min: '30' }), { timeout: 1500 });
  });


  it('names the archetype field\'s clear button "Clear"', async () => {
    renderBoard('/leaderboard?archetype=pro_trader');
    await ranked();
    // the button shows on hover and focus only — jsdom never
    // applies that, so it is read by its attributes
    const [clear] = within(screen.getByRole('combobox', { name: 'Archetype' }).parentElement).getAllByRole('button', { hidden: true });
    expect(clear).toHaveAttribute('aria-label', 'Clear');
    expect(clear).toHaveAttribute('title', 'Clear');
  });
});







// -----------------------------------------------------------
// Not ready, empty and failed rankings
// -----------------------------------------------------------
//
// Before the first nightly rebuild, with nothing to list,
// with informedness scores still being computed, and when
// the request fails or is still on its way.
// -----------------------------------------------------------

describe('Leaderboard — not ready, empty and failed', () => {

  it('explains that the nightly rebuild has not published a ranking yet, with the way to the jobs', async () => {
    given.json('get', '/leaderboard', { ...f.leaderboard(), ready: false, computed_at: null, wallets: [] });
    renderBoard();
    expect(await screen.findByText('The leaderboard is not ready yet')).toBeInTheDocument();
    expect(screen.getByText(/^The ranking is published by the nightly wallet-stats rebuild/)).toHaveTextContent(
      'The ranking is published by the nightly wallet-stats rebuild (the rebuild_wallet_stats job), which starts once the analytics aggregates are ready. The first rebuild has not run yet.',
    );
    expect(screen.getByRole('link', { name: 'See the jobs' })).toHaveAttribute('href', '/system');
    expect(screen.queryByRole('grid')).toBeNull();
    expect(screen.queryByText(/^PnL and ROI are net of on-chain fees/)).toBeNull();
    expect(screen.queryByText(/^Computed/)).toBeNull();
  });


  it('says no wallet matches when the filters leave nothing', async () => {
    given.json('get', '/leaderboard', { ...f.leaderboard(), wallets: [] });
    renderBoard('/leaderboard?min=5000');
    expect(await screen.findByText('No wallets found')).toBeInTheDocument();
    expect(screen.getByText('No wallet matches the chosen filters — lower the minimum number of markets or change the filters.')).toBeInTheDocument();
  });


  it.each([['Informed', 'informed_score'], ['Informed (crypto)', 'informed_score_ud']])('says the %s scores are still being computed when that ranking is empty', async (_, metric) => {
    given.json('get', '/leaderboard', { ...f.leaderboard(), wallets: [] });
    renderBoard(`/leaderboard?metric=${metric}`);
    expect(await screen.findByText('No scores yet')).toBeInTheDocument();
    expect(screen.getByText('The informedness scores are still being computed: they appear once the whole markout history is folded in (about a day).')).toBeInTheDocument();
  });


  it('shows the red QueryError with the backend\'s sentence, and "Try again" loads the ranking', async () => {
    given.sequence('get', '/leaderboard', [
      { status: 503, body: { error: 'the query took too long — narrow the time window or the filters' } },
      { body: f.leaderboard() },
    ]);
    const { user } = renderBoard();
    await expectQueryError({ summary: 'The query took too long', detail: 'the query took too long — narrow the time window or the filters' });
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await ranked()).toBeInTheDocument();
    expect(currentPath()).toBe('/leaderboard');
  });


  it('shows the grid\'s progress bar while the ranking is on its way', async () => {
    given.hang('get', '/leaderboard');
    renderBoard();
    await settle(100);
    expect(within(grid()).getByRole('progressbar')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// Every response variant against GET /leaderboard: its
// failure is the red QueryError above the grid, its loading
// the grid's progress bar, the heading and the filters
// standing throughout.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/leaderboard',
  fixture: f.leaderboard(),
  route: '/leaderboard',
  render: () => renderBoard(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Leaderboard' }) && screen.getByRole('group', { name: 'Metric' }),
  loaded: async () => {
    expect(await ranked()).toBeInTheDocument();
  },
  failed: expectQueryError,
  loading: () => within(grid()).queryByRole('progressbar'),
});
