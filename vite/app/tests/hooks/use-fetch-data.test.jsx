// -----------------------------------------------------------
//  [*] Tests — useFetchData, the app's standard GET hook
//
//  Every behaviour its header documents, against the backend
//  double, with the order of the answers in the test's hands
//  where order is the point:
//    - the first answer: null data and the loading flag while
//      it is on the way, then the data, its moment
//      (updatedAt) and no error; one request without a
//      refreshInterval
//    - a failure: the axios error, the body kept on it (the
//      503 health document of a database that is down); a
//      401 is never reported — the whole page restarts at
//      /login, remembering where it was
//    - a new endpoint: back to null data and loading at once,
//      an error cleared; only the newest request may write,
//      so a slow answer to the old endpoint is dropped (the
//      race)
//    - polling (refreshInterval in seconds): the data stays
//      on screen while a poll runs, a failed poll keeps it
//      and only sets the error; a tick is skipped while a
//      request is still on the wire or the tab is hidden, a
//      tab coming back fetches at once; polling stops with
//      the page
//    - refetch: asks again, keeps the data while it runs,
//      clears an error, supersedes a poll in flight
//    - allowEmpty: no endpoint yet means no request and no
//      loading
//
//  The answer is kept with the endpoint it belongs to, so
//  even the first render under a new endpoint hands back
//  none of the previous endpoint's data.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { act, waitFor } from '@testing-library/react';
import { renderHookInFrame } from '../support/a/frame';
import { holdAnswers, recordRequests } from '../support/a/requests';
import { given, apiError } from '../support/backend/server';
import { installLocationDouble } from '../support/location';
import { settle } from '../support/backend/contract';
import { freezeClock } from '../support/setup';
import * as f from '../support/backend/fixtures';
import * as edges from '../support/backend/edges';
import { apiUrl, errorText } from '@/utils/api';
import useFetchData from '@/hooks/useFetchData';


// The endpoints the tests read — the study list and two
// study documents
const STUDIES = apiUrl('/edges');
const CALIBRATION = apiUrl('/edges/calibration');
const SIGNALS = apiUrl('/edges/signals');

// Poll intervals in the hook's unit, seconds: a tick every
// 50 ms, and one that never comes within a test
const FAST = 0.05;
const NEVER = 3600;

// Two different answers of the study list, to tell a poll's
// answer from the first one
const FIRST = edges.edgesList();
const SECOND = { studies: edges.edgesList().studies.slice(0, 2) };
const THIRD = { studies: edges.edgesList().studies.slice(0, 1) };







// -----------------------------------------------------------
// renderFetch
// -----------------------------------------------------------
//
// Mounts useFetchData in the app's frame with an endpoint, a
// refreshInterval and allowEmpty; `rerender` takes the same
// three as props, so a test can change any of them.
//
// Used by:
//   - every group below
// -----------------------------------------------------------

function renderFetch(endpoint, refreshInterval = null, allowEmpty = false) {
  return renderHookInFrame(
    (props) => useFetchData(props.endpoint, props.refreshInterval, props.allowEmpty),
    { initialProps: { endpoint, refreshInterval, allowEmpty } },
  );
}







// -----------------------------------------------------------
// tabHidden
// -----------------------------------------------------------
//
// Makes the tab report itself hidden (or visible) from now
// on; the returned spy flips it later. Undone by setup.js'
// restoreAllMocks.
//
// Used by:
//   - the polling group (below)
// -----------------------------------------------------------

function tabHidden(hidden) {
  return vi.spyOn(Document.prototype, 'hidden', 'get').mockReturnValue(hidden);
}







// -----------------------------------------------------------
// visibilityChanges
// -----------------------------------------------------------
//
// The browser's visibilitychange event — the tab hidden or
// shown again.
//
// Used by:
//   - the polling group (below)
// -----------------------------------------------------------

function visibilityChanges() {
  act(() => {
    document.dispatchEvent(new Event('visibilitychange'));
  });
}







// -----------------------------------------------------------
// The first answer
// -----------------------------------------------------------
//
// One request on mount; the data, its moment and the loading
// flag as a page reads them.
// -----------------------------------------------------------

describe('useFetchData — the first answer', () => {

  it('holds null data and the loading flag while the first answer is on the way', async () => {
    const held = holdAnswers('get', '/edges');
    const { result } = renderFetch(STUDIES);

    expect(result.current).toMatchObject({ data: null, loadingData: true, error: null, updatedAt: null });
    await waitFor(() => expect(held).toHaveLength(1));
    await settle();
    expect(result.current).toMatchObject({ data: null, loadingData: true, error: null, updatedAt: null });
  });


  it('hands over the answer, ends loading and stamps the moment it landed', async () => {
    freezeClock();
    const { result } = renderFetch(STUDIES);

    await waitFor(() => expect(result.current.loadingData).toBe(false));
    expect(result.current.data).toEqual(edges.edgesList());
    expect(result.current.error).toBeNull();
    expect(result.current.updatedAt).toEqual(new Date(f.FIXTURE_NOW));
  });


  it('asks the endpoint exactly as given, query string and all', async () => {
    const calls = given.capture('get', '/markets', f.marketList());
    const { result } = renderFetch(apiUrl('/markets', { q: 'euroleague', status: 'open' }));

    await waitFor(() => expect(result.current.data).not.toBeNull());
    expect(calls.map((call) => call.query)).toEqual([{ q: 'euroleague', status: 'open' }]);
  });


  it('asks once — without a refreshInterval nothing polls', async () => {
    const calls = given.capture('get', '/edges', FIRST);
    const { result } = renderFetch(STUDIES);

    await waitFor(() => expect(result.current.loadingData).toBe(false));
    await settle(250);
    expect(calls).toHaveLength(1);
  });
});







// -----------------------------------------------------------
// A failure
// -----------------------------------------------------------
//
// The axios error reaches the page — with the body the
// backend sent along.
// -----------------------------------------------------------

describe('useFetchData — a failure', () => {

  it('ends loading with the axios error and no data', async () => {
    given.error('get', '/edges', 'internal server error', 500);
    const { result } = renderFetch(STUDIES);

    await waitFor(() => expect(result.current.loadingData).toBe(false));
    expect(result.current.error.response.status).toBe(500);
    expect(errorText(result.current.error)).toBe('Server error');
    expect(result.current.data).toBeNull();
    expect(result.current.updatedAt).toBeNull();
  });


  it('keeps the body of the failure on the error — the 503 health document of a database that is down', async () => {
    given.json('get', '/health', f.healthDown(), { status: 503 });
    const { result } = renderFetch(apiUrl('/health'));

    await waitFor(() => expect(result.current.error).not.toBeNull());
    expect(result.current.error.response.status).toBe(503);
    expect(result.current.error.response.data).toEqual(f.healthDown());
    expect(result.current.data).toBeNull();
  });


  it('a dropped connection is an error with no response at all', async () => {
    given.networkError('get', '/edges');
    const { result } = renderFetch(STUDIES);

    await waitFor(() => expect(result.current.error).not.toBeNull());
    expect(result.current.error.response).toBeUndefined();
    expect(result.current.loadingData).toBe(false);
  });
});







// -----------------------------------------------------------
// A lost session
// -----------------------------------------------------------
//
// The 401 reaction — a hard navigation the location double
// records; the hook itself never reports it.
// -----------------------------------------------------------

describe('useFetchData — a lost session', () => {

  it('a 401 sends the whole page to /login, remembering it — the page sees no error', async () => {
    const location = installLocationDouble('/markets?q=euroleague');
    given.unauthorized('get', '/markets');
    const { result } = renderFetch(apiUrl('/markets', { q: 'euroleague' }));

    await waitFor(() => expect(location.navigations).toEqual(['/login?next=%2Fmarkets%3Fq%3Deuroleague']));
    expect(result.current).toMatchObject({ data: null, error: null, loadingData: true });
  });


  it('a 401 on a later poll redirects too, leaving the data on screen alone', async () => {
    const location = installLocationDouble('/');
    given.sequence('get', '/edges', [{ body: FIRST }, { status: 401, body: apiError('not logged in') }]);
    const { result } = renderFetch(STUDIES, FAST);

    // every later tick meets the same 401 and redirects again —
    // in the browser the first one has already left the page
    await waitFor(() => expect(location.navigations).toContain('/login'));
    expect(new Set(location.navigations)).toEqual(new Set(['/login']));
    expect(result.current.data).toEqual(FIRST);
    expect(result.current.error).toBeNull();
  });
});







// -----------------------------------------------------------
// A new endpoint
// -----------------------------------------------------------
//
// New params mean new data: the old answer goes, and a late
// answer to the old endpoint is never written.
// -----------------------------------------------------------

describe('useFetchData — a new endpoint', () => {

  it('goes back to null data and loading at once, then shows the new answer', async () => {
    const { result, rerender } = renderFetch(CALIBRATION);
    await waitFor(() => expect(result.current.data).toEqual(edges.studyDoc('calibration')));
    const held = holdAnswers('get', '/edges/signals');

    rerender({ endpoint: SIGNALS, refreshInterval: null, allowEmpty: false });

    expect(result.current).toMatchObject({ data: null, loadingData: true, error: null, updatedAt: null });
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(edges.studyDoc('signals'));
    await waitFor(() => expect(result.current.data).toEqual(edges.studyDoc('signals')));
    expect(result.current.loadingData).toBe(false);
  });


  it('clears the error the previous endpoint left', async () => {
    given.error('get', '/edges/calibration', 'internal server error', 500);
    const { result, rerender } = renderFetch(CALIBRATION);
    await waitFor(() => expect(result.current.error).not.toBeNull());

    rerender({ endpoint: SIGNALS, refreshInterval: null, allowEmpty: false });

    expect(result.current.error).toBeNull();
    await waitFor(() => expect(result.current.data).toEqual(edges.studyDoc('signals')));
  });


  it('drops a slow answer to the previous endpoint that lands after the new one — the race', async () => {
    const old = holdAnswers('get', '/edges/calibration');
    const current = holdAnswers('get', '/edges/signals');
    const { result, rerender } = renderFetch(CALIBRATION);
    await waitFor(() => expect(old).toHaveLength(1));

    rerender({ endpoint: SIGNALS, refreshInterval: null, allowEmpty: false });
    await waitFor(() => expect(current).toHaveLength(1));
    current[0].answer(edges.studyDoc('signals'));
    await waitFor(() => expect(result.current.data).toEqual(edges.studyDoc('signals')));

    old[0].answer(edges.studyDoc('calibration'));
    await settle(100);
    expect(result.current.data).toEqual(edges.studyDoc('signals'));
  });


  it('drops it as well while the new endpoint is still loading', async () => {
    const old = holdAnswers('get', '/edges/calibration');
    holdAnswers('get', '/edges/signals');
    const { result, rerender } = renderFetch(CALIBRATION);
    await waitFor(() => expect(old).toHaveLength(1));

    rerender({ endpoint: SIGNALS, refreshInterval: null, allowEmpty: false });
    old[0].answer(edges.studyDoc('calibration'));
    await settle(100);

    expect(result.current).toMatchObject({ data: null, loadingData: true });
  });


  it('drops a late failure of the previous endpoint too — the new data keeps no error', async () => {
    const old = holdAnswers('get', '/edges/calibration');
    const { result, rerender } = renderFetch(CALIBRATION);
    await waitFor(() => expect(old).toHaveLength(1));

    rerender({ endpoint: SIGNALS, refreshInterval: null, allowEmpty: false });
    await waitFor(() => expect(result.current.data).toEqual(edges.studyDoc('signals')));
    old[0].answer(apiError('internal server error'), { status: 500 });
    await settle(100);

    expect(result.current.error).toBeNull();
    expect(result.current.data).toEqual(edges.studyDoc('signals'));
  });


  it('never hands back the previous endpoint\'s data under the new endpoint', async () => {
    const renders = [];
    const { result, rerender } = renderHookInFrame(({ endpoint }) => {
      const answer = useFetchData(endpoint);
      renders.push({ endpoint, data: answer.data });
      return answer;
    }, { initialProps: { endpoint: CALIBRATION } });
    await waitFor(() => expect(result.current.data).not.toBeNull());
    holdAnswers('get', '/edges/signals');

    rerender({ endpoint: SIGNALS });

    expect(renders.filter((render) => render.endpoint === SIGNALS && render.data !== null)).toEqual([]);
  });
});







// -----------------------------------------------------------
// Polling
// -----------------------------------------------------------
//
// refreshInterval in seconds; the ticks that are skipped, and
// the fetch a tab coming back makes.
// -----------------------------------------------------------

describe('useFetchData — polling', () => {

  it('asks again and again on the refreshInterval', async () => {
    const calls = given.capture('get', '/edges', FIRST);
    renderFetch(STUDIES, FAST);

    await waitFor(() => expect(calls.length).toBeGreaterThanOrEqual(3));
  });


  it('keeps the data on screen while a poll runs, then takes the poll\'s answer', async () => {
    const held = holdAnswers('get', '/edges');
    const { result } = renderFetch(STUDIES, FAST);
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(FIRST);
    await waitFor(() => expect(result.current.data).toEqual(FIRST));

    await waitFor(() => expect(held).toHaveLength(2));
    expect(result.current).toMatchObject({ data: FIRST, loadingData: false });

    held[1].answer(SECOND);
    await waitFor(() => expect(result.current.data).toEqual(SECOND));
  });


  it('moves updatedAt to the moment each good answer landed', async () => {
    freezeClock();
    const held = holdAnswers('get', '/edges');
    const { result } = renderFetch(STUDIES, FAST);
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(FIRST);
    await waitFor(() => expect(result.current.updatedAt).toEqual(new Date(f.FIXTURE_NOW)));

    vi.setSystemTime(f.FIXTURE_NOW + 15_000);
    await waitFor(() => expect(held).toHaveLength(2));
    held[1].answer(SECOND);
    await waitFor(() => expect(result.current.updatedAt).toEqual(new Date(f.FIXTURE_NOW + 15_000)));
  });


  it('a failed poll keeps the data and its moment, only setting the error — the next good poll clears it', async () => {
    freezeClock();
    const held = holdAnswers('get', '/edges');
    const { result } = renderFetch(STUDIES, FAST);
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(FIRST);
    await waitFor(() => expect(result.current.data).toEqual(FIRST));

    vi.setSystemTime(f.FIXTURE_NOW + 15_000);
    await waitFor(() => expect(held).toHaveLength(2));
    held[1].answer(apiError('the query took too long — narrow the time window or the filters'), { status: 503 });
    await waitFor(() => expect(result.current.error).not.toBeNull());
    expect(result.current).toMatchObject({ data: FIRST, loadingData: false, updatedAt: new Date(f.FIXTURE_NOW) });

    await waitFor(() => expect(held).toHaveLength(3));
    held[2].answer(SECOND);
    await waitFor(() => expect(result.current.error).toBeNull());
    expect(result.current.data).toEqual(SECOND);
  });


  it('skips a tick while the previous request is still on the wire', async () => {
    const held = holdAnswers('get', '/edges');
    renderFetch(STUDIES, FAST);
    await waitFor(() => expect(held).toHaveLength(1));

    // six ticks' worth of time with the first request unanswered
    await settle(300);
    expect(held).toHaveLength(1);

    held[0].answer(FIRST);
    await waitFor(() => expect(held).toHaveLength(2));
  });


  it('skips the ticks while the tab is hidden, and polls again once it is visible', async () => {
    const hidden = tabHidden(true);
    const calls = given.capture('get', '/edges', FIRST);
    renderFetch(STUDIES, FAST);

    // the mount fetch does not wait for the tab
    await waitFor(() => expect(calls).toHaveLength(1));
    await settle(300);
    expect(calls).toHaveLength(1);

    hidden.mockReturnValue(false);
    await waitFor(() => expect(calls.length).toBeGreaterThanOrEqual(2));
  });


  it('fetches at once when the tab comes back into view — and nothing when it goes away', async () => {
    const hidden = tabHidden(false);
    const calls = given.capture('get', '/edges', FIRST);
    const { result } = renderFetch(STUDIES, NEVER);
    await waitFor(() => expect(result.current.data).toEqual(FIRST));

    hidden.mockReturnValue(true);
    visibilityChanges();
    await settle(100);
    expect(calls).toHaveLength(1);

    hidden.mockReturnValue(false);
    visibilityChanges();
    await waitFor(() => expect(calls).toHaveLength(2));
  });


  it('a tab coming back while a request is still on the wire asks nothing more', async () => {
    tabHidden(false);
    const held = holdAnswers('get', '/edges');
    renderFetch(STUDIES, NEVER);
    await waitFor(() => expect(held).toHaveLength(1));

    visibilityChanges();
    await settle(100);
    expect(held).toHaveLength(1);
  });


  it('without a refreshInterval a tab coming back asks nothing', async () => {
    tabHidden(false);
    const calls = given.capture('get', '/edges', FIRST);
    const { result } = renderFetch(STUDIES);
    await waitFor(() => expect(result.current.data).toEqual(FIRST));

    visibilityChanges();
    await settle(100);
    expect(calls).toHaveLength(1);
  });


  it('stops polling once the page closes', async () => {
    const calls = given.capture('get', '/edges', FIRST);
    const { unmount } = renderFetch(STUDIES, FAST);
    await waitFor(() => expect(calls.length).toBeGreaterThanOrEqual(2));

    unmount();
    // a request already on its way may still arrive
    await settle(150);
    const asked = calls.length;
    await settle(300);
    expect(calls).toHaveLength(asked);
  });
});







// -----------------------------------------------------------
// refetch
// -----------------------------------------------------------
//
// The manual refresh a page offers — the retry button, the
// refresh after an action.
// -----------------------------------------------------------

describe('useFetchData — refetch', () => {

  it('asks again and keeps the data on screen while it runs', async () => {
    const held = holdAnswers('get', '/edges');
    const { result } = renderFetch(STUDIES);
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(FIRST);
    await waitFor(() => expect(result.current.data).toEqual(FIRST));

    act(() => {
      result.current.refetch();
    });
    await waitFor(() => expect(held).toHaveLength(2));
    expect(result.current).toMatchObject({ data: FIRST, loadingData: false });

    held[1].answer(SECOND);
    await waitFor(() => expect(result.current.data).toEqual(SECOND));
  });


  it('a refetch that succeeds after a failure clears the error — the retry button', async () => {
    given.sequence('get', '/edges', [{ status: 500, body: apiError('internal server error') }, { body: FIRST }]);
    const { result } = renderFetch(STUDIES);
    await waitFor(() => expect(result.current.error).not.toBeNull());

    act(() => {
      result.current.refetch();
    });

    await waitFor(() => expect(result.current.error).toBeNull());
    expect(result.current.data).toEqual(FIRST);
  });


  it('supersedes a poll in flight — the poll\'s late answer is dropped', async () => {
    const held = holdAnswers('get', '/edges');
    const { result } = renderFetch(STUDIES, FAST);
    await waitFor(() => expect(held).toHaveLength(1));
    held[0].answer(FIRST);
    await waitFor(() => expect(held).toHaveLength(2));

    act(() => {
      result.current.refetch();
    });
    await waitFor(() => expect(held).toHaveLength(3));
    held[2].answer(THIRD);
    await waitFor(() => expect(result.current.data).toEqual(THIRD));

    held[1].answer(SECOND);
    await settle(100);
    expect(result.current.data).toEqual(THIRD);
  });


  it('hands back the same refetch across renders until the endpoint changes', async () => {
    const { result, rerender } = renderFetch(STUDIES);
    await waitFor(() => expect(result.current.loadingData).toBe(false));
    const refetch = result.current.refetch;

    rerender({ endpoint: STUDIES, refreshInterval: null, allowEmpty: false });
    expect(result.current.refetch).toBe(refetch);

    rerender({ endpoint: CALIBRATION, refreshInterval: null, allowEmpty: false });
    expect(result.current.refetch).not.toBe(refetch);
  });
});







// -----------------------------------------------------------
// allowEmpty
// -----------------------------------------------------------
//
// A conditional fetch: while the endpoint is not known yet,
// nothing is asked and nothing loads.
// -----------------------------------------------------------

describe('useFetchData — allowEmpty', () => {

  it('with no endpoint yet it asks nothing and is not loading', async () => {
    const seen = recordRequests();
    const { result, rerender } = renderFetch(null, null, true);

    await waitFor(() => expect(result.current.loadingData).toBe(false));
    expect(result.current).toMatchObject({ data: null, error: null, updatedAt: null });

    rerender({ endpoint: '', refreshInterval: FAST, allowEmpty: true });
    await settle(150);
    expect(result.current.loadingData).toBe(false);
    expect(seen).toEqual([]);
  });


  it('fetches once the endpoint becomes known', async () => {
    const { result, rerender } = renderFetch(null, null, true);
    await waitFor(() => expect(result.current.loadingData).toBe(false));

    rerender({ endpoint: CALIBRATION, refreshInterval: null, allowEmpty: true });

    expect(result.current.loadingData).toBe(true);
    await waitFor(() => expect(result.current.data).toEqual(edges.studyDoc('calibration')));
  });


  it('drops the data — and an answer still on its way — when the endpoint goes away again', async () => {
    const held = holdAnswers('get', '/edges/calibration');
    const { result, rerender } = renderFetch(CALIBRATION, null, true);
    await waitFor(() => expect(held).toHaveLength(1));

    rerender({ endpoint: null, refreshInterval: null, allowEmpty: true });
    expect(result.current).toMatchObject({ data: null, loadingData: false });

    held[0].answer(edges.studyDoc('calibration'));
    await settle(100);
    expect(result.current).toMatchObject({ data: null, loadingData: false });
  });


  it('with an endpoint it fetches as usual', async () => {
    const { result } = renderFetch(SIGNALS, null, true);

    expect(result.current.loadingData).toBe(true);
    await waitFor(() => expect(result.current.data).toEqual(edges.studyDoc('signals')));
  });
});
