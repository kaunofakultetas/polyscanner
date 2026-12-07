// -----------------------------------------------------------
//  [*] Test support (analysis pages) — watching and holding
//  requests
//
//  Two things given.* cannot do. watchRequests lists every
//  request the page sends to the backend double, in order,
//  whatever answers it — for the tests that pin which
//  endpoints a page reads at all. holdRequests answers one
//  route only when the test says so: every request that
//  arrives is recorded (its query and body, like
//  given.capture) and kept waiting until the test releases
//  it, so a test can look at the page while a request is in
//  flight and then decide what lands — a body, a failure, or
//  nothing at all.
//
//  Both clean up after the test: the watcher unsubscribes
//  when the test finishes, the held route is dropped by the
//  harness' handler reset (setup.js).
//
//  Split into:
//
//    bodyOf        — a request's body as JSON, text or null
//    watchRequests — the list of every request sent
//    holdRequests  — a route answered on the test's word
//
//  Used by:
//    - the login, overview, markets, market and wallet tests
// -----------------------------------------------------------

import { onTestFinished } from 'vitest';
import { act, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { api, server, url, API } from '../backend/server';







// -----------------------------------------------------------
// bodyOf
// -----------------------------------------------------------
//
// What a request carried: its parsed JSON, the raw text when
// it is no JSON, or null when it had no body at all — the way
// given.capture reports it.
//
// Used by:
//   - holdRequests (below)
// -----------------------------------------------------------

async function bodyOf(request) {
  const text = await request.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}







// -----------------------------------------------------------
// watchRequests
// -----------------------------------------------------------
//
// Starts listening to the backend double and returns the
// list it fills: one "METHOD /route?query" line per request,
// in the order they were sent, the API prefix left out (as
// the tests name routes). Stops listening when the test
// finishes.
//
// Used by:
//   - the not-found and overview tests — the endpoints a page
//     reads
// -----------------------------------------------------------

export function watchRequests() {

  const seen = [];
  const listener = ({ request }) => {
    const requested = new URL(request.url);
    const route = requested.pathname.startsWith(API) ? requested.pathname.slice(API.length) : requested.pathname;
    seen.push(`${request.method} ${route}${requested.search}`);
  };

  server.events.on('request:start', listener);
  onTestFinished(() => server.events.removeListener('request:start', listener));
  return seen;
}







// -----------------------------------------------------------
// holdRequests
// -----------------------------------------------------------
//
// Takes over one route (method + route under the API prefix,
// msw params allowed): every request is recorded in `calls`
// — url, path params, query as an object, body — and waits.
// release answers the oldest waiting request with a JSON
// body (status 200 unless told otherwise) or with an msw
// response the test built itself (a failure, a dropped
// connection); it first waits for a request to be there, so
// the test never races the page. `waiting` says how many are
// still unanswered.
//
// Used by:
//   - the login tests — the logout the login waits for, the
//     button while signing in, the one request of a double
//     click
//   - the markets, candles and fills tests — what stays on
//     screen while the next answer is on its way
// -----------------------------------------------------------

export function holdRequests(method, route) {

  const pending = [];
  const held = {
    calls: [],

    get waiting() {
      return pending.length;
    },

    async release(answer = {}, { status = 200 } = {}) {
      await waitFor(() => {
        if (!pending.length) throw new Error(`no ${method.toUpperCase()} ${route} is waiting`);
      });
      const resolve = pending.shift();
      await act(async () => {
        resolve(answer instanceof Response ? answer : HttpResponse.json(answer, { status }));
      });
    },
  };

  server.use(http[method](url(api(route)), async ({ request, params }) => {
    const requested = new URL(request.url);
    held.calls.push({ url: request.url, params: { ...params }, query: Object.fromEntries(requested.searchParams), body: await bodyOf(request) });
    return new Promise((resolve) => { pending.push(resolve); });
  }));

  return held;
}
