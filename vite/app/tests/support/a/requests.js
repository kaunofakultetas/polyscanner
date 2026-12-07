// -----------------------------------------------------------
//  [*] Test support — answers the test releases, requests
//      seen
//
//  The data hooks' hardest promises are about ORDER: an
//  answer to an old endpoint landing after the new one's, a
//  poll superseded by a refetch, a "load more" answer
//  arriving after the filters changed, a tick skipped while
//  a request is still on the wire. given.slow can only guess
//  at timing; these helpers put the test in charge of it
//  instead:
//
//    holdAnswers    — every request to a route waits until
//                     the test answers that very request
//    recordRequests — every request the double sees, so a
//                     test can say nothing was asked at all
//
//  Both build on the shared msw server and are undone by the
//  handler reset of setup.js (holdAnswers) or at the end of
//  the test (recordRequests).
//
//  Used by:
//    - tests/hooks/* — the race, polling and paging tests
//    - tests/components/other/query-error — the retry's reads
// -----------------------------------------------------------

import { onTestFinished } from 'vitest';
import { http, HttpResponse } from 'msw';
import { server, url, api } from '../backend/server';







// -----------------------------------------------------------
// holdAnswers
// -----------------------------------------------------------
//
// Takes over a route — the method and the route under the API
// prefix, as given.* names them, msw params allowed — for the
// rest of the test: every request to it is recorded and left
// waiting. The returned list grows by one entry per request,
// in arrival order; each entry carries the request's URL,
// path and query (as an object) and the ways to end it —
// `answer` with a JSON body (status 200 unless told
// otherwise) or `drop` as a broken connection. A request the
// test never answers simply hangs, like given.hang.
//
// Used by:
//   - tests/hooks/use-fetch-data, use-keyset-feed, use-study,
//     use-result-table
// -----------------------------------------------------------

export function holdAnswers(method, route) {

  const held = [];

  server.use(http[method](url(api(route)), ({ request }) => new Promise((resolve) => {
    const requested = new URL(request.url);
    held.push({
      url: request.url,
      path: requested.pathname,
      query: Object.fromEntries(requested.searchParams),
      answer: (body, { status = 200 } = {}) => resolve(HttpResponse.json(body, { status })),
      drop: () => resolve(HttpResponse.error()),
    });
  })));

  return held;
}







// -----------------------------------------------------------
// recordRequests
// -----------------------------------------------------------
//
// Every request the backend double sees from now until the
// end of the test, each as its method and its path with the
// query string — all but the session check the frame's
// AuthProvider makes on mount, which no hook test is about.
// The listener is removed when the test finishes.
//
// Used by:
//   - tests/hooks/use-fetch-data, use-result-table — "no
//     request at all" for an endpoint that is not known yet
//   - tests/components/other/query-error — the retry's second
//     read
// -----------------------------------------------------------

export function recordRequests() {

  const seen = [];
  const listener = ({ request }) => {
    const { pathname, search } = new URL(request.url);
    if (pathname !== api('/auth/me')) seen.push(`${request.method} ${pathname}${search}`);
  };

  server.events.on('request:start', listener);
  onTestFinished(() => server.events.removeListener('request:start', listener));
  return seen;
}
