// -----------------------------------------------------------
//  [*] useKeysetFeed — keyset-paginated lists ("load more")
//
//  The fill endpoints page by keyset, not offset: each page
//  carries next_cursor, and the next request passes it back
//  as ?cursor= WITH THE SAME since/until. The first request
//  usually leaves the window to the server, whose default
//  window ends at the current moment — so the hook takes
//  since/until from the first answer and pins them on every
//  later page; otherwise "now" would move between pages and
//  rows could be skipped or repeated.
//
//  Behavior worth knowing:
//    - a new endpoint (other filters) loads a fresh first
//      page; the old rows stay on screen (dimmed by the
//      table) until it arrives — no flash
//    - a first page on its way (new filters or a reload)
//      leaves nothing to load more from: the old cursor and
//      window are retired at once, so a "load more" pressed
//      meanwhile asks nothing, and a "load more" still in
//      flight stops counting as loading
//    - only the newest first-page request may write; a
//      "load more" answer that arrives after the filters
//      changed or a reload started is dropped
//    - a failed first page clears the list and sets `error`;
//      a failed "load more" keeps the rows and sets
//      `moreError` (the button offers a retry)
//    - 401 → /login, like every GET
// -----------------------------------------------------------

import { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';
import { redirectToLogin } from '@/utils/api';







// -----------------------------------------------------------
// withParams
// -----------------------------------------------------------
//
// The endpoint with extra query parameters set (replacing
// any it already carries); null values are skipped.
//
// Used by:
//   - useKeysetFeed (below) — the "load more" URL
// -----------------------------------------------------------

function withParams(endpoint, params) {

  const url = new URL(endpoint, window.location.origin);
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined) url.searchParams.set(key, value);
  }
  return `${url.pathname}${url.search}`;
}







// -----------------------------------------------------------
// useKeysetFeed (default export)
// -----------------------------------------------------------
//
// Takes the first page's endpoint and the key the rows sit
// under in each answer — trades unless the caller names
// another. Hands back the rows gathered so far as `items`,
// `hasMore` while a next page exists and `loadMore` to
// append it; `loading` covers the first page and
// `loadingMore` the next ones, `error` and `moreError` their
// failures, and `reload` starts over from the first page.
// `range` is the since/until window the server settled on.
//
// Used by:
//   - MarketFills, WalletFills — both feed FillsTable
// -----------------------------------------------------------

export default function useKeysetFeed(endpoint, listKey = 'trades') {

  const [items, setItems] = useState([]);
  const [nextCursor, setNextCursor] = useState(null);
  const [range, setRange] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(null);
  const [moreError, setMoreError] = useState(null);

  // The newest first-page request id, the cursor + pinned
  // window the next page needs, and the "load more" on its
  // way (refs: loadMore must read the values of the latest
  // answer, not of its own render)
  const latestRequest = useRef(0);
  const pageState = useRef({ cursor: null, since: null, until: null });
  const moreRequest = useRef(null);


  const loadFirst = useCallback(async () => {
    const request = ++latestRequest.current;

    // The previous answer's cursor and window must not page
    // the first page that is coming (other filters may sit
    // behind it), and a "load more" still in flight will be
    // dropped, so it can never clear its own spinner
    pageState.current = { cursor: null, since: null, until: null };
    moreRequest.current = null;
    setLoading(true);
    setLoadingMore(false);
    setError(null);
    setMoreError(null);

    try {
      const response = await axios.get(endpoint, { withCredentials: true });
      if (request !== latestRequest.current) return;

      const body = response.data;
      pageState.current = { cursor: body.next_cursor ?? null, since: body.since, until: body.until };
      setItems(body[listKey] ?? []);
      setNextCursor(body.next_cursor ?? null);
      setRange({ since: body.since, until: body.until });
      setLoading(false);
    } catch (err) {
      if (request !== latestRequest.current) return;
      if (err.response?.status === 401) {
        redirectToLogin();
        return;
      }
      pageState.current = { cursor: null, since: null, until: null };
      setItems([]);
      setNextCursor(null);
      setError(err);
      setLoading(false);
    }
  }, [endpoint, listKey]);


  const loadMore = useCallback(async () => {
    const { cursor, since, until } = pageState.current;
    if (!cursor || moreRequest.current) return;

    // Not a new id: a first-page load started meanwhile makes
    // this answer stale, and it is dropped
    const request = latestRequest.current;
    const mine = {};
    moreRequest.current = mine;
    setLoadingMore(true);
    setMoreError(null);

    try {
      const response = await axios.get(withParams(endpoint, { since, until, cursor }), { withCredentials: true });
      if (request !== latestRequest.current) return;

      const body = response.data;
      pageState.current = { ...pageState.current, cursor: body.next_cursor ?? null };
      setItems((previous) => [...previous, ...(body[listKey] ?? [])]);
      setNextCursor(body.next_cursor ?? null);
    } catch (err) {
      if (request !== latestRequest.current) return;
      if (err.response?.status === 401) {
        redirectToLogin();
        return;
      }
      setMoreError(err);
    } finally {
      // A retired "load more" leaves the flag alone — it may
      // belong to the one pressed after the new first page
      if (moreRequest.current === mine) {
        moreRequest.current = null;
        setLoadingMore(false);
      }
    }
  }, [endpoint, listKey]);


  // A fresh first page whenever the endpoint changes; the
  // cleanup retires whatever is still in flight
  useEffect(() => {
    loadFirst();
    return () => {
      latestRequest.current += 1;
      moreRequest.current = null;
      setLoadingMore(false);
    };
  }, [loadFirst]);


  return {
    items,
    hasMore: Boolean(nextCursor),
    loading,
    loadingMore,
    error,
    moreError,
    loadMore,
    reload: loadFirst,
    range,
  };
}
