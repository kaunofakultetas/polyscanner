// -----------------------------------------------------------
//  [*] useFetchData — the app's standard GET hook
//
//  Fetches JSON from an endpoint (with the session cookie)
//  and returns { data, loadingData, error, refetch,
//  updatedAt }.
//
//  Behavior worth knowing:
//    - data starts as null (every API answer here is an
//      object) and is null — with loadingData true — from
//      the very render in which the endpoint changes: the
//      answer is kept together with the endpoint it belongs
//      to, so a page never shows the previous endpoint's
//      data under new params, not even for one render
//    - a poll or refetch KEEPS the current data while it
//      runs; a failed poll keeps it too and only sets
//      `error` (pages show the data plus a quiet warning)
//    - only the newest request may write state: a slow
//      answer to an older endpoint or a superseded poll is
//      dropped (the analytics queries can take seconds, so
//      this race is real)
//    - a 401 hard-redirects the whole page to /login (with
//      ?next= back here) — consumers never see auth errors
//    - refreshInterval (seconds) turns on polling; a tick is
//      skipped while the previous request is still running
//      or the tab is hidden, and a tab coming back into
//      view fetches at once; changing only the interval
//      re-arms the timer without fetching again (a page that
//      slows its polling once the data is final does not
//      read it twice)
//    - allowEmpty + falsy endpoint skips fetching entirely
//      (for conditional fetches); loading just ends
//    - error is the axios error; error.response.data still
//      carries the body — /health answers 503 WITH a
//      document whose status is down
//
//  Used all over: every page and panel that GETs from the
//  API (Overview, Markets, MarketDetail, WalletDetail,
//  Leaderboard, System, the Navbar health dot).
// -----------------------------------------------------------

import { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';
import { redirectToLogin } from '@/utils/api';







// -----------------------------------------------------------
// useFetchData (default export)
// -----------------------------------------------------------
//
// Takes the endpoint, an optional refresh interval in
// seconds and the allowEmpty flag. The endpoint alone is
// fetched once (and again whenever it changes); an interval
// polls it at that pace; allowEmpty lets the endpoint be
// null or "" while its parameters are not known yet — then
// nothing is fetched at all.
//
// Besides the data, loadingData and error it hands back
// `refetch`, for a manual refresh such as right after an
// action, and `updatedAt`, the Date of the last good answer.
// -----------------------------------------------------------

export default function useFetchData(endpoint, refreshInterval = null, allowEmpty = false) {

  // The last answer together with the endpoint it belongs to —
  // what a render hands back only while that endpoint is still
  // the one asked for
  const [answer, setAnswer] = useState({ endpoint, data: null, loadingData: true, error: null, updatedAt: null });

  // Request bookkeeping: the id of the newest request (only it
  // may write state) and how many are still on the wire
  const latestRequest = useRef(0);
  const pending = useRef(0);


  const fetchData = useCallback(async () => {
    // Conditional fetch support: no endpoint yet → just stop loading
    if (allowEmpty && !endpoint) {
      setAnswer({ endpoint, data: null, loadingData: false, error: null, updatedAt: null });
      return;
    }

    const request = ++latestRequest.current;
    pending.current += 1;

    try {
      const response = await axios.get(endpoint, { withCredentials: true });
      if (request !== latestRequest.current) return;
      setAnswer({ endpoint, data: response.data, loadingData: false, error: null, updatedAt: new Date() });
    } catch (err) {
      if (request !== latestRequest.current) return;
      if (err.response?.status === 401) {
        // Session expired/missing — restart at the login page
        redirectToLogin();
        return;
      }
      // A failed poll keeps the data it already had for this
      // endpoint; a first answer that fails has none
      setAnswer((prev) => (prev.endpoint === endpoint
        ? { ...prev, loadingData: false, error: err }
        : { endpoint, data: null, loadingData: false, error: err, updatedAt: null }));
    } finally {
      pending.current -= 1;
    }
  }, [endpoint, allowEmpty]);


  // Fetch on mount and whenever the endpoint changes. The
  // cleanup retires every request in flight, so nothing lands
  // after the endpoint changed or the page closed.
  useEffect(() => {
    fetchData();
    return () => {
      latestRequest.current += 1;
    };
  }, [fetchData]);


  // With a refreshInterval, poll until unmount — re-armed, not
  // refetched, when only the interval changes
  useEffect(() => {
    if (!refreshInterval) return undefined;

    const tick = () => {
      if (document.hidden || pending.current > 0) return;
      fetchData();
    };
    const onVisibilityChange = () => {
      if (!document.hidden) tick();
    };

    const interval = setInterval(tick, refreshInterval * 1000);
    document.addEventListener('visibilitychange', onVisibilityChange);

    return () => {
      clearInterval(interval);
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [fetchData, refreshInterval]);


  // An answer for another endpoint is not this endpoint's —
  // until the first one arrives this endpoint is loading
  const current = answer.endpoint === endpoint
    ? answer
    : { data: null, loadingData: true, error: null, updatedAt: null };

  return { data: current.data, loadingData: current.loadingData, error: current.error, refetch: fetchData, updatedAt: current.updatedAt };
}
