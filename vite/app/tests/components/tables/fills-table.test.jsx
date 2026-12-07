// -----------------------------------------------------------
//  [*] Tests — FillsTable (raw on-chain fills, "load more")
//
//  The fills table the way its two panels use it: fed by a
//  real useKeysetFeed over the market fills (MarketFills —
//  the market's outcome names) or over a wallet's own fills
//  (WalletFills — the condition id → market map the wallet
//  page builds from the wallet's positions), against the
//  backend double's keyset-paged fixtures:
//
//    - the columns of each mode and their header tooltips
//    - the rows as a user reads them: the local time to the
//      second (its age in the tooltip), the signer linked to
//      its wallet page and Polygonscan (market mode), the
//      market by its question or condition id linked to its
//      page (wallet mode), Maker / Taker, "Bought Yes" /
//      "Sold No" — the direction and the outcome token
//      actually traded, named by the market or by its number —
//      the price in cents, the amount in dollars, the token
//      amount, the data source (wallet mode), the transaction
//      with its Polygonscan link; "—" for every missing value
//    - "load more": the count and the server's window under
//      the table, "Show more" asking for the next page with
//      the cursor and the window pinned, "Loading…" while it
//      loads, the rows appended, "all fills of this period"
//      at the end; a failed page's line in the table's words
//      with a retry, the rows kept
//    - the first page's spinner, its failure (the red
//      QueryError with its retry and the panel's extra
//      actions), the empty window's explanation, and a new
//      filter keeping the old rows on screen, faded, until its
//      first page arrives
//    - the backend contract of both fills endpoints as the
//      table shows them
//
//  Times read in Europe/Vilnius: summer time ended on
//  2026-10-25, so the fills of the fixtures' day are UTC+2
//  and a window opening a week earlier starts at UTC+3. The
//  faded table is a Tailwind opacity class — with css: false
//  and no layout in jsdom, the class is its only witness.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { given, apiError } from '../../support/backend/server';
import { describeEndpointContract, expectQueryError, SAYS } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { LocationProbe, currentPath } from '../../support/b/router';
import * as f from '../../support/backend/fixtures';
import Panel from '@/components/Admin/Widget/Panel';
import FillsTable from '@/components/Tables/FillsTable/FillsTable';
import useKeysetFeed from '@/hooks/useKeysetFeed';
import { apiUrl } from '@/utils/api';


// The routes the two panels page through
const MARKET_FILLS = '/markets/:conditionId/trades';
const WALLET_FILLS = '/wallets/:address/trades';

// The columns of each mode, left to right
const MARKET_COLUMNS = ['Time', 'Wallet', 'Role', 'Action', 'Price', 'Amount', 'Size', 'Transaction'];
const WALLET_COLUMNS = ['Time', 'Market', 'Role', 'Action', 'Price', 'Amount', 'Size', 'Source', 'Transaction'];

// The open market's two pages as the market mode shows them
const MARKET_PAGE_1 = [
  ['2026-10-26 13:58:25', '0x6b6b…6b6b', 'Maker', 'Sold Yes', '41¢', '$820', '2,000', '0x000100…0001'],
  ['2026-10-26 13:58:25', '0x5a5a…5a5a', 'Taker', 'Bought Yes', '41¢', '$820', '2,000', '0x000200…0002'],
  ['2026-10-26 13:30:00', '0x6b6b…6b6b', 'Maker', 'Bought No', '60¢', '$300', '500', '0x000300…0003'],
  ['2026-10-26 13:30:00', '0x7c7c…7c7c', 'Taker', 'Sold No', '60¢', '$300', '500', '0x000400…0004'],
  ['2026-10-26 12:00:00', '0x6b6b…6b6b', 'Maker', 'Sold Yes', '39¢', '$1,560', '4,000', '0x000500…0005'],
];
const MARKET_PAGE_2 = [
  ['2026-10-26 11:00:00', '0x5a5a…5a5a', 'Taker', 'Bought Yes', '38¢', '$950', '2,500', '0x000600…0006'],
  ['2026-10-26 10:00:00', '0x6b6b…6b6b', 'Maker', 'Bought Yes', '37¢', '$740', '2,000', '0x000700…0007'],
  ['2026-10-26 09:00:00', '0x7c7c…7c7c', 'Taker', 'Sold Yes', '37¢', '$740', '2,000', '0x000800…0008'],
];

// The line under the table: the count and the server's
// window (a week back, in summer time, to now)
const MARKET_WINDOW = '2026-10-19 15:00 – 2026-10-26 14:00';


// The contract matrix's huge-list variant draws 300 fills,
// each with its links, copy buttons and tooltips — about 11 s
// in jsdom on one CPU, too close to the suite's 20 s for a
// loaded machine
vi.setConfig({ testTimeout: 45000 });







// -----------------------------------------------------------
// marketsOf
// -----------------------------------------------------------
//
// The condition id → market map the wallet page builds from
// the wallet's positions: each position's question and
// outcome names.
//
// Used by:
//   - WalletFeed (below)
// -----------------------------------------------------------

function marketsOf(address) {
  return new Map(f.walletPositions(address).items.map((item) => [item.condition_id, { question: item.question, outcomes: item.outcomes }]));
}







// -----------------------------------------------------------
// MarketFeed
// -----------------------------------------------------------
//
// The table fed the way MarketFills feeds it: a keyset feed
// over the market's fills (a role filter when one is picked,
// 100 a page), the market's outcome names, the panel's empty
// texts — inside the panel it lives in.
//
// Used by:
//   - renderMarket (below)
// -----------------------------------------------------------

function MarketFeed({ conditionId = f.MARKET_OPEN, role = null, outcomes = f.marketDetail(f.MARKET_OPEN).outcomes, ...props }) {

  const feed = useKeysetFeed(apiUrl(`/markets/${conditionId}/trades`, { role, limit: 100 }));

  return (
    <Panel title="Latest fills">
      <FillsTable
        feed={feed}
        mode="market"
        outcomes={outcomes}
        emptyTitle="No fills"
        emptyText="This market had no fills in the chosen period."
        {...props}
      />
    </Panel>
  );
}







// -----------------------------------------------------------
// WalletFeed
// -----------------------------------------------------------
//
// The table fed the way WalletFills feeds it: a keyset feed
// over the wallet's own fills (100 a page), the market map
// the wallet page knows — inside the panel it lives in.
//
// Used by:
//   - renderWallet (below)
// -----------------------------------------------------------

function WalletFeed({ address = f.WALLET_SHARP, markets = marketsOf(address), ...props }) {

  const feed = useKeysetFeed(apiUrl(`/wallets/${address}/trades`, { limit: 100 }));

  return (
    <Panel title="Fills">
      <FillsTable feed={feed} mode="wallet" markets={markets} emptyTitle="No fills" {...props} />
    </Panel>
  );
}







// -----------------------------------------------------------
// renderMarket
// -----------------------------------------------------------
//
// Mounts the market feed on the market page's route, the
// location probe beside it.
//
// Used by:
//   - the market mode tests (below)
// -----------------------------------------------------------

function renderMarket(props = {}) {
  return renderPage(<><MarketFeed {...props} /><LocationProbe /></>, { route: `/markets/${f.MARKET_OPEN}` });
}







// -----------------------------------------------------------
// renderWallet
// -----------------------------------------------------------
//
// Mounts the wallet feed on its wallet page's route, the
// location probe beside it.
//
// Used by:
//   - the wallet mode tests (below)
// -----------------------------------------------------------

function renderWallet(props = {}) {
  return renderPage(<><WalletFeed {...props} /><LocationProbe /></>, { route: `/wallets/${props.address ?? f.WALLET_SHARP}` });
}







// -----------------------------------------------------------
// bodyRows
// -----------------------------------------------------------
//
// The table's body rows, the header row left out.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function bodyRows() {
  return screen.getAllByRole('row').slice(1);
}







// -----------------------------------------------------------
// rowTexts
// -----------------------------------------------------------
//
// Every body row as the texts of its cells, the way a reader
// goes along the row.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function rowTexts() {
  return bodyRows().map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent));
}







// -----------------------------------------------------------
// cellsOf
// -----------------------------------------------------------
//
// The cells of one body row, by its position from the top.
//
// Used by:
//   - the tests that look into one cell — a link, a tooltip
//     (below)
// -----------------------------------------------------------

function cellsOf(index) {
  return within(bodyRows()[index]).getAllByRole('cell');
}







// -----------------------------------------------------------
// loadMoreButton
// -----------------------------------------------------------
//
// The "load more" button under the table, by the name it
// should have now ("Show more" unless told otherwise).
//
// Used by:
//   - the load more tests (below)
// -----------------------------------------------------------

function loadMoreButton(name = 'Show more') {
  return screen.getByRole('button', { name });
}







// -----------------------------------------------------------
// A market's fills
// -----------------------------------------------------------
//
// Market mode over the open market: the signer in every row,
// the outcome named by the market.
// -----------------------------------------------------------

describe('FillsTable — a market\'s fills', () => {

  it('lays out the market columns', async () => {
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    expect(screen.getAllByRole('columnheader').map((header) => header.textContent)).toEqual(MARKET_COLUMNS);
  });


  it('explains the columns a reader may not know in their headers\' tooltips', async () => {
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    const titles = Object.fromEntries(screen.getAllByRole('columnheader').map((header) => [header.textContent, header.getAttribute('title')]));
    expect(titles).toEqual({
      Time: 'Local time (Europe/Vilnius)',
      Wallet: null,
      Role: 'Maker — the resting order; taker — the summary record of the order that filled it',
      Action: null,
      Price: 'The price of the outcome token bought / sold',
      Amount: null,
      Size: 'Outcome tokens',
      Transaction: null,
    });
  });


  it('shows the first page, newest first: local time, signer, role, the outcome traded, price, amount, tokens, transaction', async () => {
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    expect(rowTexts()).toEqual(MARKET_PAGE_1);
  });


  it('names each fill\'s age in its time\'s tooltip', async () => {
    freezeClock();
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    expect(within(cellsOf(0)[0]).getByText('2026-10-26 13:58:25')).toHaveAttribute('title', '1 min ago');
    expect(within(cellsOf(2)[0]).getByText('2026-10-26 13:30:00')).toHaveAttribute('title', '30 min ago');
    expect(within(cellsOf(4)[0]).getByText('2026-10-26 12:00:00')).toHaveAttribute('title', '2 h ago');
  });


  it('links the signer to its wallet page and to Polygonscan', async () => {
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    const signer = cellsOf(0)[1];
    expect(within(signer).getByRole('link', { name: '0x6b6b…6b6b' })).toHaveAttribute('href', `/wallets/${f.WALLET_MAKER}`);
    expect(within(signer).getByRole('link', { name: 'Open in Polygonscan' })).toHaveAttribute('href', `https://polygonscan.com/address/${f.WALLET_MAKER}`);
  });


  it('opens the signer\'s wallet page inside the app', async () => {
    const { user } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    await user.click(within(cellsOf(1)[1]).getByRole('link', { name: '0x5a5a…5a5a' }));
    expect(currentPath()).toBe(`/wallets/${f.WALLET_SHARP}`);
  });


  it('links the transaction to Polygonscan only — it has no page in the app', async () => {
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    const tx = cellsOf(0)[7];
    const hash = f.marketTrades().trades[0].tx_hash;
    expect(within(tx).getAllByRole('link').map((link) => link.getAttribute('href'))).toEqual([`https://polygonscan.com/tx/${hash}`]);
  });


  it('names the traded token by its number when the market\'s outcome names are not known', async () => {
    renderMarket({ outcomes: null });
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    expect(rowTexts().map((row) => row[3])).toEqual(['Sold Outcome 1', 'Bought Outcome 1', 'Bought Outcome 2', 'Sold Outcome 2', 'Sold Outcome 1']);
  });


  it('names the outcomes of an up/down market by its own outcome names', async () => {
    given.json('get', MARKET_FILLS, f.marketTrades(f.MARKET_UPDOWN));
    renderMarket({ conditionId: f.MARKET_UPDOWN, outcomes: f.marketDetail(f.MARKET_UPDOWN).outcomes });
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    expect(rowTexts().map((row) => row[3])).toEqual(['Sold Up', 'Bought Up', 'Bought Down', 'Sold Down', 'Sold Up']);
  });
});







// -----------------------------------------------------------
// A wallet's fills
// -----------------------------------------------------------
//
// Wallet mode: the market in every row instead of the
// signer, and the data source.
// -----------------------------------------------------------

describe('FillsTable — a wallet\'s fills', () => {

  it('lays out the wallet columns, the source explained in its header', async () => {
    renderWallet();
    await waitFor(() => expect(bodyRows()).toHaveLength(2));
    expect(screen.getAllByRole('columnheader').map((header) => header.textContent)).toEqual(WALLET_COLUMNS);
    expect(screen.getByRole('columnheader', { name: 'Source' })).toHaveAttribute(
      'title', 'Archive — the historical record (amounts rounded to cents); chain — decoded from Polygon (exact)',
    );
  });


  it('shows the wallet\'s own fills, each market by its question, the source in words', async () => {
    renderWallet();
    await waitFor(() => expect(bodyRows()).toHaveLength(2));
    expect(rowTexts()).toEqual([
      ['2026-10-26 13:58:25', f.QUESTION_OPEN, 'Taker', 'Bought Yes', '41¢', '$820', '2,000', 'Chain', '0x000200…0002'],
      ['2026-10-26 11:00:00', f.QUESTION_OPEN, 'Taker', 'Bought Yes', '38¢', '$950', '2,500', 'Chain', '0x000600…0006'],
    ]);
  });


  it('links a market\'s question to the market page, the whole question in its tooltip', async () => {
    const { user } = renderWallet();
    await waitFor(() => expect(bodyRows()).toHaveLength(2));
    const market = within(cellsOf(0)[1]).getByRole('link', { name: f.QUESTION_OPEN });
    expect(market).toHaveAttribute('href', `/markets/${f.MARKET_OPEN}`);
    expect(market).toHaveAttribute('title', f.QUESTION_OPEN);

    await user.click(market);
    expect(currentPath()).toBe(`/markets/${f.MARKET_OPEN}`);
  });


  it('falls back to the market\'s condition id, still linked, when the page does not know the market', async () => {
    renderWallet({ markets: new Map() });
    await waitFor(() => expect(bodyRows()).toHaveLength(2));
    const market = within(cellsOf(0)[1]).getByRole('link', { name: '0xa1a1…a1a1' });
    expect(market).toHaveAttribute('href', `/markets/${f.MARKET_OPEN}`);
    expect(within(cellsOf(0)[1]).queryByRole('link', { name: 'Open in Polygonscan' })).toBeNull();
    expect(rowTexts().map((row) => row[3])).toEqual(['Bought Outcome 1', 'Bought Outcome 1']);
  });


  it('falls back to the condition id for a known market without a question (a chain-discovered window)', async () => {
    const page = f.walletTrades(f.WALLET_MAKER);
    page.trades = page.trades.map((fill) => ({ ...fill, condition_id: f.MARKET_UPDOWN }));
    given.json('get', WALLET_FILLS, page);
    renderWallet({ address: f.WALLET_MAKER });
    await waitFor(() => expect(bodyRows()).toHaveLength(2));
    expect(rowTexts().map((row) => row[1])).toEqual(['0xc3c3…c3c3', '0xc3c3…c3c3']);
    expect(rowTexts().map((row) => row[3])).toEqual(['Sold Up', 'Bought Down']);
  });


  it.each([
    ['the downloaded tape', 'tape', 'Archive'],
    ['decoded chain rows', 'chain', 'Chain'],
    ['a source it does not know', 'mirror', 'mirror'],
    ['no source at all', null, '—'],
  ])('names %s as "%s"', async (_, source, label) => {
    const page = f.walletTrades();
    page.trades = page.trades.map((fill) => ({ ...fill, source }));
    given.json('get', WALLET_FILLS, page);
    renderWallet();
    await waitFor(() => expect(bodyRows()).toHaveLength(2));
    expect(rowTexts().map((row) => row[7])).toEqual([label, label]);
  });
});







// -----------------------------------------------------------
// Odd rows
// -----------------------------------------------------------
//
// What a fill shows when the API leaves a value out or sends
// one the table does not know — every missing value an em
// dash, never "0", "NaN" or an empty cell.
// -----------------------------------------------------------

describe('FillsTable — odd rows', () => {

  it('prints "—" for every value a fill does not carry, linking nowhere', async () => {
    const page = f.marketTrades();
    page.trades = [{ ...page.trades[0], time: null, address: null, price: null, usd_amount: null, token_amount: null, tx_hash: null, side: null }];
    page.next_cursor = null;
    given.json('get', MARKET_FILLS, page);
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(1));
    expect(rowTexts()).toEqual([['—', '—', 'Maker', 'Sold —', '—', '—', '—', '—']]);
    expect(within(bodyRows()[0]).queryAllByRole('link')).toEqual([]);
  });


  it('prints "—" for a wallet fill without its market', async () => {
    const page = f.walletTrades();
    page.trades = [{ ...page.trades[0], condition_id: null }];
    given.json('get', WALLET_FILLS, page);
    renderWallet();
    await waitFor(() => expect(bodyRows()).toHaveLength(1));
    expect(rowTexts()[0][1]).toBe('—');
    expect(within(cellsOf(0)[1]).queryByRole('link')).toBeNull();
  });


  it('shows a direction it does not know as the API names it', async () => {
    const page = f.marketTrades();
    page.trades = [{ ...page.trades[0], direction: 'MERGE' }];
    given.json('get', MARKET_FILLS, page);
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(1));
    expect(rowTexts()[0][3]).toBe('MERGE Yes');
  });


  it('prints sub-cent prices to the hundredth of a cent, small amounts to the cent and large token amounts compact', async () => {
    const page = f.marketTrades();
    page.trades = [{ ...page.trades[0], price: 0.004, usd_amount: 45.67, token_amount: 11417.5 }];
    given.json('get', MARKET_FILLS, page);
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(1));
    expect(rowTexts()[0].slice(4, 7)).toEqual(['0.40¢', '$45.67', '11.4K']);
  });


  it('keeps a large amount whole — the table never shortens money', async () => {
    const page = f.marketTrades();
    page.trades = [{ ...page.trades[0], usd_amount: 1284530.42 }];
    given.json('get', MARKET_FILLS, page);
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(1));
    expect(rowTexts()[0][5]).toBe('$1,284,530');
  });


  it('shows every fill of a page, also two with the same transaction and log index', async () => {
    const page = f.marketTrades();
    page.trades = [page.trades[0], { ...page.trades[0] }];
    given.json('get', MARKET_FILLS, page);
    renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(2));
  });
});







// -----------------------------------------------------------
// Loading more
// -----------------------------------------------------------
//
// The keyset pages: the line under the table, the next page
// asked for with the cursor and the first answer's window.
// -----------------------------------------------------------

describe('FillsTable — loading more', () => {

  it('counts the fills shown and names the server\'s window under the table', async () => {
    renderMarket();
    expect(await screen.findByText(`Showing 5 fills · ${MARKET_WINDOW}`)).toBeInTheDocument();
    expect(loadMoreButton()).toBeEnabled();
  });


  it('asks for the next page with the cursor and the window the first answer pinned, and appends it', async () => {
    const calls = given.capture('get', MARKET_FILLS, ({ query }) => f.marketTrades(f.MARKET_OPEN, query.get('cursor')));
    const { user } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    await user.click(loadMoreButton());

    await waitFor(() => expect(bodyRows()).toHaveLength(8));
    expect(rowTexts()).toEqual([...MARKET_PAGE_1, ...MARKET_PAGE_2]);
    expect(calls.map((call) => call.query)).toEqual([
      { limit: '100' },
      { limit: '100', since: f.at(-7 * 86400), until: f.at(0), cursor: f.SECOND_PAGE },
    ]);
  });


  it('says the window is complete after the last page, and offers no more', async () => {
    const { user } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    await user.click(loadMoreButton());

    expect(await screen.findByText(`Showing 8 fills · ${MARKET_WINDOW} · all fills of this period`)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Show more' })).toBeNull();
  });


  it('says "Loading…" on a disabled button while the next page is on the way, the rows staying', async () => {
    const { user } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    given.hang('get', MARKET_FILLS);
    await user.click(loadMoreButton());

    expect(await screen.findByRole('button', { name: 'Loading…' })).toBeDisabled();
    expect(bodyRows()).toHaveLength(5);
  });


  it('asks for the next page once, however fast the user clicks', async () => {
    const calls = given.capture('get', MARKET_FILLS, ({ query }) => f.marketTrades(f.MARKET_OPEN, query.get('cursor')));
    const { user } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    await user.dblClick(loadMoreButton());

    await waitFor(() => expect(bodyRows()).toHaveLength(8));
    expect(calls).toHaveLength(2);
  });


  it.each([
    ['a server error', { status: 500, body: apiError('internal server error') }, SAYS.server],
    ['a statement timeout', { status: 503, body: apiError('the query took too long — narrow the time window or the filters') }, SAYS.timeout],
    ['a dropped connection', { error: true }, SAYS.network],
  ])('keeps the rows after a failed page (%s), says so in the table\'s words and offers a retry', async (_, failure, line) => {
    given.sequence('get', MARKET_FILLS, [{ body: f.marketTrades() }, failure]);
    const { user } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    await user.click(loadMoreButton());

    expect(await screen.findByText(line)).toBeInTheDocument();
    expect(loadMoreButton('Try again')).toBeEnabled();
    expect(bodyRows()).toHaveLength(5);
    expect(screen.queryByRole('alert')).toBeNull();
  });


  it('loads the page on the retry and the failure line goes', async () => {
    given.sequence('get', MARKET_FILLS, [
      { body: f.marketTrades() },
      { status: 500, body: apiError('internal server error') },
      { body: f.marketTrades(f.MARKET_OPEN, f.SECOND_PAGE) },
    ]);
    const { user } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    await user.click(loadMoreButton());
    await user.click(await screen.findByRole('button', { name: 'Try again' }));

    await waitFor(() => expect(bodyRows()).toHaveLength(8));
    expect(screen.queryByText(SAYS.server)).toBeNull();
  });


  it('pages a wallet\'s fills the same way', async () => {
    const calls = given.capture('get', WALLET_FILLS, ({ query }) => f.walletTrades(f.WALLET_MAKER, query.get('cursor')));
    const { user } = renderWallet({ address: f.WALLET_MAKER });
    expect(await screen.findByText('Showing 2 fills · 2026-09-26 15:00 – 2026-10-26 14:00')).toBeInTheDocument();
    await user.click(loadMoreButton());

    expect(await screen.findByText('Showing 4 fills · 2026-09-26 15:00 – 2026-10-26 14:00 · all fills of this period')).toBeInTheDocument();
    expect(calls[1].query).toEqual({ limit: '100', since: f.at(-30 * 86400), until: f.at(0), cursor: f.SECOND_PAGE });
    expect(rowTexts().map((row) => row[8])).toEqual(['0x000100…0001', '0x000300…0003', '0x000500…0005', '0x000700…0007']);
  });


  it('says the window is complete at once for a wallet with one page', async () => {
    renderWallet();
    expect(await screen.findByText('Showing 2 fills · 2026-09-26 15:00 – 2026-10-26 14:00 · all fills of this period')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Show more' })).toBeNull();
  });
});







// -----------------------------------------------------------
// The first page
// -----------------------------------------------------------
//
// Before, instead of and between the rows: the spinner, the
// failure, the empty window, and a filter change.
// -----------------------------------------------------------

describe('FillsTable — the first page', () => {

  it('spins under the column headers while the first page is on the way', async () => {
    given.hang('get', MARKET_FILLS);
    renderMarket();
    expect(await screen.findByRole('progressbar')).toBeInTheDocument();
    expect(screen.getAllByRole('columnheader').map((header) => header.textContent)).toEqual(MARKET_COLUMNS);
    expect(screen.queryByText(/^Showing /)).toBeNull();
  });


  it('explains an empty window in the panel\'s words, with no count line', async () => {
    given.json('get', MARKET_FILLS, { ...f.marketTrades(), trades: [], next_cursor: null });
    renderMarket();
    expect(await screen.findByText('No fills')).toBeInTheDocument();
    expect(screen.getByText('This market had no fills in the chosen period.')).toBeInTheDocument();
    expect(screen.queryByText(/^Showing /)).toBeNull();
  });


  it('says "No fills" on its own when the panel gives no words', async () => {
    given.json('get', MARKET_FILLS, { ...f.marketTrades(), trades: [], next_cursor: null });
    renderMarket({ emptyTitle: undefined, emptyText: undefined });
    expect(await screen.findByText('No fills')).toBeInTheDocument();
  });


  it('shows a failed first page as the red QueryError instead of the table, with a retry that loads it', async () => {
    given.sequence('get', MARKET_FILLS, [{ status: 500, body: apiError('internal server error') }, { body: f.marketTrades() }]);
    const { user } = renderMarket();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(screen.queryByRole('table')).toBeNull();

    await user.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Try again' }));
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    expect(screen.queryByRole('alert')).toBeNull();
  });


  it('puts the panel\'s extra actions beside the retry of a failed first page', async () => {
    given.error('get', WALLET_FILLS, 'the query took too long — narrow the time window or the filters', 503);
    renderWallet({ errorActions: <button type="button">Show 7 d</button> });
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(SAYS.timeout);
    expect(within(alert).getAllByRole('button').map((button) => button.textContent)).toEqual(['Show 7 d', 'Try again']);
  });


  it('keeps the old rows on screen, faded, while a new filter\'s first page is on the way', async () => {
    const { rerender } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
    given.hang('get', MARKET_FILLS);

    rerender(<><MarketFeed role="maker" /><LocationProbe /></>);
    await waitFor(() => expect(screen.getByRole('table')).toHaveClass('opacity-50'));
    expect(rowTexts()).toEqual(MARKET_PAGE_1);
    expect(screen.queryByRole('progressbar')).toBeNull();
  });


  it('shows the new filter\'s rows once they arrive', async () => {
    const calls = given.capture('get', MARKET_FILLS, ({ query }) => {
      const page = f.marketTrades();
      if (query.get('role') === 'maker') page.trades = page.trades.filter((fill) => fill.role === 'maker');
      return page;
    });
    const { rerender } = renderMarket();
    await waitFor(() => expect(bodyRows()).toHaveLength(5));

    rerender(<><MarketFeed role="maker" /><LocationProbe /></>);
    await waitFor(() => expect(bodyRows()).toHaveLength(3));
    expect(rowTexts().every((row) => row[2] === 'Maker')).toBe(true);
    expect(screen.getByRole('table')).not.toHaveClass('opacity-50');
    expect(calls.at(-1).query).toEqual({ role: 'maker', limit: '100' });
  });
});







// -----------------------------------------------------------
// Backend contract — GET /markets/{condition_id}/trades
// -----------------------------------------------------------
//
// The table as the market page feeds it, in its panel. Loaded:
// the first page's five rows. A failure: the red QueryError
// in place of the table. While the first page hangs: the
// spinner. Whatever the body, the panel's heading stands.
// -----------------------------------------------------------

describeEndpointContract({
  path: MARKET_FILLS,
  fixture: f.marketTrades(),
  route: `/markets/${f.MARKET_OPEN}`,
  render: () => renderMarket(),
  chrome: () => screen.getByRole('heading', { level: 2, name: 'Latest fills' }),
  loaded: async () => {
    await waitFor(() => expect(bodyRows()).toHaveLength(5));
  },
  failed: expectQueryError,
  loading: () => screen.getByRole('progressbar'),
});







// -----------------------------------------------------------
// Backend contract — GET /wallets/{address}/trades
// -----------------------------------------------------------
//
// The table as the wallet page feeds it, in its panel.
// Loaded: the wallet's two fills. Otherwise as above.
// -----------------------------------------------------------

describeEndpointContract({
  path: WALLET_FILLS,
  fixture: f.walletTrades(),
  route: `/wallets/${f.WALLET_SHARP}`,
  render: () => renderWallet(),
  chrome: () => screen.getByRole('heading', { level: 2, name: 'Fills' }),
  loaded: async () => {
    await waitFor(() => expect(bodyRows()).toHaveLength(2));
  },
  failed: expectQueryError,
  loading: () => screen.getByRole('progressbar'),
});
