// -----------------------------------------------------------
//  [*] Tests — useKeysetFeed, the "load more" lists
//
//  The keyset-paged fills against the backend double (the
//  market fills: five fills on the first page, three on the
//  second, the last), with the order of the answers in the
//  test's hands where order is the point:
//    - the first page: its rows (from `trades`, or the key
//      the caller names), whether more follow, and the window
//      the server settled on
//    - load more: the next page asked with the cursor AND the
//      same since / until — the server's, pinned over what
//      the endpoint asked for — the filters kept, one page at
//      a time, rows appended
//    - failures: a failed first page clears the list, a
//      failed load more keeps the rows and offers a retry; a
//      401 restarts at /login
//    - new filters: the old rows stay until the new first
//      page lands; a late first page or load-more answer of
//      the old filters is dropped, and a load more pressed
//      before the new first page lands asks nothing
//    - reload: the first page again, the error cleared, a
//      load more still on its way no longer counted as
//      loading
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { act, waitFor } from '@testing-library/react';
import { HttpResponse } from 'msw';
import { renderHookInFrame } from '../support/a/frame';
import { holdAnswers } from '../support/a/requests';
import { given, apiError } from '../support/backend/server';
import { installLocationDouble } from '../support/location';
import { settle } from '../support/backend/contract';
import * as f from '../support/backend/fixtures';
import { apiUrl } from '@/utils/api';
import useKeysetFeed from '@/hooks/useKeysetFeed';


// The route of the market fills, as the double names it
const TRADES = '/markets/:conditionId/trades';

// The open market's two pages of fills
const PAGE_ONE = f.marketTrades(f.MARKET_OPEN);
const PAGE_TWO = f.marketTrades(f.MARKET_OPEN, f.SECOND_PAGE);

// The first page under other filters — two fills, the last
// page of a shorter window
const OTHER_PAGE = { ...f.marketTrades(f.MARKET_OPEN), since: f.at(-86400), trades: PAGE_ONE.trades.slice(1, 3), next_cursor: null };

// The statement-timeout sentence of a 503
const TIMEOUT = 'the query took too long — narrow the time window or the filters';







// -----------------------------------------------------------
// fillsUrl
// -----------------------------------------------------------
//
// The open market's fills endpoint with the given filters,
// as MarketFills builds it.
//
// Used by:
//   - every group below
// -----------------------------------------------------------

function fillsUrl(params = {}) {
  return apiUrl(`/markets/${f.MARKET_OPEN}/trades`, params);
}







// -----------------------------------------------------------
// renderFeed
// -----------------------------------------------------------
//
// Mounts useKeysetFeed in the app's frame; `rerender` takes
// the endpoint (and the list key) as props, so a test can
// change the filters.
//
// Used by:
//   - every group below
// -----------------------------------------------------------

function renderFeed(endpoint, listKey) {
  return renderHookInFrame((props) => useKeysetFeed(props.endpoint, props.listKey), { initialProps: { endpoint, listKey } });
}







// -----------------------------------------------------------
// pagesByCursor
// -----------------------------------------------------------
//
// A capture body that answers the way the double does — the
// first page without a cursor, the second with one — and
// records every request it answers.
//
// Used by:
//   - the load more group (below)
// -----------------------------------------------------------

function pagesByCursor() {
  return given.capture('get', TRADES, ({ params, query }) => f.marketTrades(params.conditionId, query.get('cursor')));
}







// -----------------------------------------------------------
// loadMore
// -----------------------------------------------------------
//
// What the "Show more" button calls — the next page.
//
// Used by:
//   - the load more, failures, new filters and reload groups
//     (below)
// -----------------------------------------------------------

function loadMore(result) {
  act(() => {
    result.current.loadMore();
  });
}







// -----------------------------------------------------------
// reload
// -----------------------------------------------------------
//
// What the retry of a failed first page calls — the first
// page again.
//
// Used by:
//   - the reload group (below)
// -----------------------------------------------------------

function reload(result) {
  act(() => {
    result.current.reload();
  });
}







// -----------------------------------------------------------
// The first page
// -----------------------------------------------------------
//
// The rows, whether more follow, the window the server chose.
// -----------------------------------------------------------

describe('useKeysetFeed — the first page', () => {

  it('starts loading with no rows, then holds the first page, its cursor and the window the server settled on', async () => {
    const { result } = renderFeed(fillsUrl({ role: 'all' }));

    expect(result.current).toMatchObject({ items: [], hasMore: false, loading: true, loadingMore: false, error: null, moreError: null, range: null });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.items).toEqual(PAGE_ONE.trades);
    expect(result.current.hasMore).toBe(true);
    expect(result.current.range).toEqual({ since: PAGE_ONE.since, until: PAGE_ONE.until });
  });


  it('says so on the last page — no cursor, nothing more', async () => {
    given.json('get', TRADES, PAGE_TWO);
    const { result } = renderFeed(fillsUrl());

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.items).toEqual(PAGE_TWO.trades);
    expect(result.current.hasMore).toBe(false);
  });


  it('reads the rows from the key the caller names — and an answer without them as no rows', async () => {
    given.json('get', TRADES, { since: PAGE_ONE.since, until: PAGE_ONE.until, items: PAGE_TWO.trades, next_cursor: null });
    const named = renderFeed(fillsUrl(), 'items');
    await waitFor(() => expect(named.result.current.loading).toBe(false));
    expect(named.result.current.items).toEqual(PAGE_TWO.trades);
    named.unmount();

    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.items).toEqual([]);
  });
});







// -----------------------------------------------------------
// Load more
// -----------------------------------------------------------
//
// The next page: the cursor, the same window, the filters
// kept, one page at a time.
// -----------------------------------------------------------

describe('useKeysetFeed — load more', () => {

  it('asks the next page with the cursor and the same window, the filters kept, and appends it', async () => {
    const calls = pagesByCursor();
    const { result } = renderFeed(fillsUrl({ role: 'taker', limit: 50 }));
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    loadMore(result);

    await waitFor(() => expect(result.current.items).toHaveLength(8));
    expect(new URL(calls[1].url).pathname).toBe(`/django/api/markets/${f.MARKET_OPEN}/trades`);
    expect(calls[1].query).toEqual({ role: 'taker', limit: '50', since: PAGE_ONE.since, until: PAGE_ONE.until, cursor: f.SECOND_PAGE });
    expect(result.current.items).toEqual([...PAGE_ONE.trades, ...PAGE_TWO.trades]);
    expect(result.current.hasMore).toBe(false);
  });


  it('pins the window the server settled on over the one the endpoint asked for — "now" never moves between pages', async () => {
    const settled = { since: '2026-10-18T22:00:00Z', until: f.at(0) };
    const calls = given.capture('get', TRADES, ({ query }) => (query.get('cursor') ? PAGE_TWO : { ...PAGE_ONE, ...settled }));
    const { result } = renderFeed(fillsUrl({ since: '2026-10-19' }));
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    loadMore(result);

    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1].query).toEqual({ ...settled, cursor: f.SECOND_PAGE });
    expect(result.current.range).toEqual(settled);
  });


  it('leaves out a bound the server did not set', async () => {
    const calls = given.capture('get', TRADES, ({ query }) => (query.get('cursor') ? PAGE_TWO : { ...PAGE_ONE, since: null }));
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    loadMore(result);

    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1].query).toEqual({ until: PAGE_ONE.until, cursor: f.SECOND_PAGE });
  });


  it('shows loadingMore while the next page is on its way, the rows staying', async () => {
    const held = holdAnswers('get', TRADES);
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    loadMore(result);

    expect(result.current).toMatchObject({ loadingMore: true, loading: false });
    expect(result.current.items).toEqual(PAGE_ONE.trades);
    await waitFor(() => expect(held).toHaveLength(2));
    held[1].answer(PAGE_TWO);
    await waitFor(() => expect(result.current.loadingMore).toBe(false));
    expect(result.current.items).toHaveLength(8);
  });


  it('asks one next page at a time — a second press while it loads does nothing', async () => {
    const held = holdAnswers('get', TRADES);
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    loadMore(result);
    loadMore(result);
    await settle(100);

    expect(held).toHaveLength(2);
  });


  it('a next page without rows in it appends none, its cursor still deciding whether more follow', async () => {
    given.capture('get', TRADES, ({ query }) => (query.get('cursor') ? { ...PAGE_TWO, trades: undefined } : PAGE_ONE));
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    loadMore(result);

    await waitFor(() => expect(result.current.hasMore).toBe(false));
    expect(result.current.items).toEqual(PAGE_ONE.trades);
  });


  it('asks nothing once the last page is in', async () => {
    const calls = pagesByCursor();
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(result.current.hasMore).toBe(true));
    loadMore(result);
    await waitFor(() => expect(result.current.hasMore).toBe(false));

    loadMore(result);
    await settle(100);

    expect(calls).toHaveLength(2);
  });
});







// -----------------------------------------------------------
// Failures
// -----------------------------------------------------------
//
// A failed first page empties the list; a failed load more
// keeps it and can be retried; a 401 restarts at /login.
// -----------------------------------------------------------

describe('useKeysetFeed — failures', () => {

  it('a failed first page leaves no rows, no cursor and the error', async () => {
    given.error('get', TRADES, TIMEOUT, 503);
    const { result } = renderFeed(fillsUrl());

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error.response.status).toBe(503);
    expect(result.current).toMatchObject({ items: [], hasMore: false, range: null, moreError: null });
  });


  it('a failed first page under new filters clears the rows the old filters left', async () => {
    given.capture('get', TRADES, ({ query }) => (query.get('role') === 'maker' ? HttpResponse.json(apiError(TIMEOUT), { status: 503 }) : PAGE_ONE));
    const { result, rerender } = renderFeed(fillsUrl({ role: 'all' }));
    await waitFor(() => expect(result.current.items).toHaveLength(5));

    rerender({ endpoint: fillsUrl({ role: 'maker' }) });

    await waitFor(() => expect(result.current.error).not.toBeNull());
    expect(result.current).toMatchObject({ items: [], hasMore: false });
  });


  it('a failed load more keeps the rows and the cursor and sets moreError — the retry then appends the page', async () => {
    let failed = false;
    given.capture('get', TRADES, ({ query }) => {
      if (!query.get('cursor')) return PAGE_ONE;
      if (failed) return PAGE_TWO;
      failed = true;
      return HttpResponse.json(apiError(TIMEOUT), { status: 503 });
    });
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    loadMore(result);
    await waitFor(() => expect(result.current.moreError).not.toBeNull());
    expect(result.current.moreError.response.status).toBe(503);
    expect(result.current).toMatchObject({ items: PAGE_ONE.trades, hasMore: true, error: null, loadingMore: false });

    loadMore(result);
    expect(result.current.moreError).toBeNull();
    await waitFor(() => expect(result.current.items).toHaveLength(8));
    expect(result.current.moreError).toBeNull();
  });


  it('a 401 on the first page restarts at /login, remembering the page', async () => {
    const location = installLocationDouble(`/markets/${f.MARKET_OPEN}`);
    given.unauthorized('get', TRADES);
    renderFeed(fillsUrl());

    await waitFor(() => expect(location.navigations).toEqual([`/login?next=%2Fmarkets%2F${f.MARKET_OPEN}`]));
  });


  it('a 401 on load more restarts at /login too', async () => {
    const location = installLocationDouble(`/wallets/${f.WALLET_SHARP}`);
    given.capture('get', TRADES, ({ query }) => (query.get('cursor') ? HttpResponse.json(apiError('not logged in'), { status: 401 }) : PAGE_ONE));
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    loadMore(result);

    await waitFor(() => expect(location.navigations).toEqual([`/login?next=%2Fwallets%2F${f.WALLET_SHARP}`]));
    expect(result.current.moreError).toBeNull();
  });
});







// -----------------------------------------------------------
// New filters
// -----------------------------------------------------------
//
// A new endpoint loads a fresh first page; whatever the old
// one still had on the wire is dropped.
// -----------------------------------------------------------

describe('useKeysetFeed — new filters', () => {

  it('keeps the old rows on screen while the new first page loads — no flash — then replaces them', async () => {
    const { result, rerender } = renderFeed(fillsUrl({ role: 'all' }));
    await waitFor(() => expect(result.current.items).toHaveLength(5));
    const held = holdAnswers('get', TRADES);

    rerender({ endpoint: fillsUrl({ role: 'taker' }) });

    expect(result.current.loading).toBe(true);
    expect(result.current.items).toEqual(PAGE_ONE.trades);
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(OTHER_PAGE);
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.items).toEqual(OTHER_PAGE.trades);
    expect(result.current.range).toEqual({ since: OTHER_PAGE.since, until: OTHER_PAGE.until });
    expect(result.current.hasMore).toBe(false);
  });


  it('drops a slow first page of the old filters that lands after the new one', async () => {
    const held = holdAnswers('get', TRADES);
    const { result, rerender } = renderFeed(fillsUrl({ role: 'all' }));
    await waitFor(() => expect(held).toHaveLength(1));

    rerender({ endpoint: fillsUrl({ role: 'taker' }) });
    await waitFor(() => expect(held).toHaveLength(2));
    held[1].answer(OTHER_PAGE);
    await waitFor(() => expect(result.current.items).toEqual(OTHER_PAGE.trades));

    held[0].answer(PAGE_ONE);
    await settle(100);
    expect(result.current.items).toEqual(OTHER_PAGE.trades);
    expect(result.current.hasMore).toBe(false);
  });


  it('drops a late failure of the old filters\' first page — the new rows stay, with no error', async () => {
    const held = holdAnswers('get', TRADES);
    const { result, rerender } = renderFeed(fillsUrl({ role: 'all' }));
    await waitFor(() => expect(held).toHaveLength(1));

    rerender({ endpoint: fillsUrl({ role: 'taker' }) });
    await waitFor(() => expect(held).toHaveLength(2));
    held[1].answer(OTHER_PAGE);
    await waitFor(() => expect(result.current.items).toEqual(OTHER_PAGE.trades));

    held[0].answer(apiError(TIMEOUT), { status: 503 });
    await settle(100);
    expect(result.current.error).toBeNull();
    expect(result.current.items).toEqual(OTHER_PAGE.trades);
  });


  it('drops a load-more failure that arrives after the filters changed — no retry offered for the old filters', async () => {
    const held = holdAnswers('get', TRADES);
    const { result, rerender } = renderFeed(fillsUrl({ role: 'all' }));
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.hasMore).toBe(true));
    loadMore(result);
    await waitFor(() => expect(held).toHaveLength(2));

    rerender({ endpoint: fillsUrl({ role: 'taker' }) });
    await waitFor(() => expect(held).toHaveLength(3));
    held[2].answer(OTHER_PAGE);
    await waitFor(() => expect(result.current.items).toEqual(OTHER_PAGE.trades));
    held[1].answer(apiError(TIMEOUT), { status: 503 });
    await settle(100);

    expect(result.current.moreError).toBeNull();
  });


  it('drops a load-more answer that arrives after the filters changed, and stops showing it as loading', async () => {
    const held = holdAnswers('get', TRADES);
    const { result, rerender } = renderFeed(fillsUrl({ role: 'all' }));
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.hasMore).toBe(true));
    loadMore(result);
    await waitFor(() => expect(held).toHaveLength(2));

    rerender({ endpoint: fillsUrl({ role: 'taker' }) });

    expect(result.current.loadingMore).toBe(false);
    await waitFor(() => expect(held).toHaveLength(3));
    held[2].answer(OTHER_PAGE);
    await waitFor(() => expect(result.current.items).toEqual(OTHER_PAGE.trades));

    held[1].answer(PAGE_TWO);
    await settle(100);
    expect(result.current.items).toEqual(OTHER_PAGE.trades);
  });


  it('does not page the new filters with the old window\'s cursor while their first page loads', async () => {
    const held = holdAnswers('get', TRADES);
    const { result, rerender } = renderFeed(fillsUrl({ role: 'all' }));
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.hasMore).toBe(true));

    rerender({ endpoint: fillsUrl({ role: 'taker' }) });
    await waitFor(() => expect(held).toHaveLength(2));
    loadMore(result);
    await settle(100);

    expect(held.filter((request) => request.query.role === 'taker' && request.query.cursor)).toEqual([]);
  });
});







// -----------------------------------------------------------
// Reload
// -----------------------------------------------------------
//
// The first page again — the retry of a failed first page.
// -----------------------------------------------------------

describe('useKeysetFeed — reload', () => {

  it('asks the first page again, the rows staying on screen until it lands', async () => {
    const calls = pagesByCursor();
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(result.current.items).toHaveLength(5));

    reload(result);

    expect(result.current.loading).toBe(true);
    expect(result.current.items).toEqual(PAGE_ONE.trades);
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(calls.map((call) => call.query.cursor)).toEqual([undefined, undefined]);
  });


  it('recovers from a failed first page — the error cleared at once, the page in when it lands', async () => {
    given.sequence('get', TRADES, [{ status: 503, body: apiError(TIMEOUT) }, { body: PAGE_ONE }]);
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(result.current.error).not.toBeNull());

    reload(result);

    expect(result.current.error).toBeNull();
    await waitFor(() => expect(result.current.items).toEqual(PAGE_ONE.trades));
    expect(result.current.hasMore).toBe(true);
  });


  it('a reload while a load more is on its way leaves nothing loading once both answered', async () => {
    const held = holdAnswers('get', TRADES);
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.hasMore).toBe(true));
    loadMore(result);
    await waitFor(() => expect(held).toHaveLength(2));

    reload(result);
    await waitFor(() => expect(held).toHaveLength(3));
    held[2].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.loading).toBe(false));
    held[1].answer(PAGE_TWO);
    await settle(100);

    expect(result.current.loadingMore).toBe(false);
  });


  it('a retired load more landing late does not free a second press while the current one is on its way', async () => {
    const held = holdAnswers('get', TRADES);
    const { result } = renderFeed(fillsUrl());
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.hasMore).toBe(true));
    loadMore(result);
    await waitFor(() => expect(held).toHaveLength(2));

    reload(result);
    await waitFor(() => expect(held).toHaveLength(3));
    held[2].answer(PAGE_ONE);
    await waitFor(() => expect(result.current.loading).toBe(false));
    loadMore(result);
    await waitFor(() => expect(held).toHaveLength(4));
    held[1].answer(PAGE_TWO);
    await settle(100);

    expect(result.current.loadingMore).toBe(true);
    loadMore(result);
    await settle(100);
    expect(held).toHaveLength(4);

    held[3].answer(PAGE_TWO);
    await waitFor(() => expect(result.current.loadingMore).toBe(false));
    expect(result.current.items).toEqual([...PAGE_ONE.trades, ...PAGE_TWO.trades]);
  });
});
