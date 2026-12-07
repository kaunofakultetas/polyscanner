// -----------------------------------------------------------
//  [*] Test support — the msw backend double
//
//  The SPA never talks to a real backend in this suite. msw
//  (Mock Service Worker, node build) intercepts every request
//  the code under test issues — axios with its relative
//  "/django/api/…" URLs, exactly as in production — and
//  answers from handlers:
//
//    - handlers.js holds the DEFAULT answer for every endpoint
//      the SPA calls (the happy path, bodies shaped like the
//      real API's — swagger.yaml — with values from
//      fixtures.js)
//    - a test declares deviations through `given` below (an
//      error answer, a proxy's HTML page, an empty body, a
//      wrong shape, a hang, a dropped connection, a lost
//      session), which take precedence until setup.js resets
//      the handlers after the test
//    - contract.js turns those deviations into a matrix a
//      page test runs against each endpoint it consumes
//
//  Handlers are registered with ABSOLUTE urls on the jsdom
//  origin (TEST_ORIGIN): jsdom resolves the relative requests
//  against it.
//
//  Used by:
//    - setup.js — lifecycle, the unhandled-request verdict
//    - every test that shapes a backend answer (given.*)
// -----------------------------------------------------------

import { http, HttpResponse, delay } from 'msw';
import { setupServer } from 'msw/node';
import { defaultHandlers } from './handlers';
import { TEST_ORIGIN } from '../location';


// Requests no handler answered during the current test —
// setup.js fails the test on them (see allowUnhandledRequests)
export const unhandledRequests = [];


export const server = setupServer(...defaultHandlers);

server.events.on('request:unhandled', ({ request }) => {
  unhandledRequests.push({ method: request.method, url: request.url });
});







// -----------------------------------------------------------
// API
// -----------------------------------------------------------
//
// The API's path prefix, as src/utils/api.js names it — the
// Caddy endpoint proxies /django/* without stripping it, so
// every route the SPA calls and every handler path starts
// with it.
//
// Used by:
//   - api (below), handlers.js, contract.js
//   - tests that name an endpoint for given.* or capture
// -----------------------------------------------------------

export const API = '/django/api';







// -----------------------------------------------------------
// api
// -----------------------------------------------------------
//
// An API route as the SPA requests it: the route under the
// /django/api prefix. Tests name endpoints by the route the
// API documents (the swagger path without its prefix), msw
// params and wildcards allowed.
//
// Used by:
//   - given (below), contract.js, handlers.js
//   - page and component tests — the endpoints they override
// -----------------------------------------------------------

export const api = (route) => `${API}${route}`;







// -----------------------------------------------------------
// url
// -----------------------------------------------------------
//
// A "/django/api/…" path made absolute on the jsdom origin
// (TEST_ORIGIN), where the handlers listen. The path may
// carry msw params and wildcards; a URL that is already
// absolute is returned unchanged.
//
// Used by:
//   - given (below), contract.js, handlers.js
// -----------------------------------------------------------

export const url = (path) => (/^https?:\/\//.test(path) ? path : `${TEST_ORIGIN}${path}`);







// -----------------------------------------------------------
// apiError
// -----------------------------------------------------------
//
// The body of every API failure: an object whose error field
// holds the backend's English sentence ("unknown market",
// "condition_id must be 0x followed by 64 hex characters" …),
// which the pages show under their own summary.
//
// Used by:
//   - given.error (below), handlers.js, contract.js — the
//     failure variants
// -----------------------------------------------------------

export const apiError = (message) => ({ error: message });







// -----------------------------------------------------------
// given
// -----------------------------------------------------------
//
// One-liners that override the answer of a single endpoint
// for the rest of the test. Each takes the HTTP method (get
// or post) and a route under the API prefix (msw params
// allowed). Every override goes through server.use and so is
// dropped by the handler reset in setup.js afterEach.
//
// json answers any body, with status 200 unless the test
// names another; error answers the API's own failure body
// carrying the test's message, a 400 unless told otherwise;
// unauthorized is the API's 401 for a session that is gone;
// html is a proxy's HTML error page, a 502 Bad Gateway unless
// the test gives its own status and page; text is a
// text/plain body and empty an answer with no body at all,
// both 200 unless told otherwise; networkError is a dropped
// connection, hang a request that never answers, and slow
// answers the body only after the given number of
// milliseconds.
//
// capture answers with a body and hands back the list of
// every request that arrived — its URL, its path params, its
// query (the URL's search params as an object) and its body
// (the parsed JSON or text a POST carried, else null). The
// body may also be a function of the request's path params
// and query (here the search params as they are) that
// returns the answer's body; the body, or what the function
// returns, may be a whole msw response the test built itself.
//
// sequence answers each call with the next response of a
// list, the last one repeating: a dropped connection, an HTML
// page (a 502 unless it names a status) or a JSON body (an
// empty object with status 200 unless it gives others).
//
// Used by:
//   - page, component, hook and core tests
// -----------------------------------------------------------

const respond = (method, route, resolver) => {
  server.use(http[method](url(api(route)), resolver));
};

export const given = {

  json(method, route, body, { status = 200 } = {}) {
    respond(method, route, () => HttpResponse.json(body, { status }));
  },

  error(method, route, message, status = 400) {
    respond(method, route, () => HttpResponse.json(apiError(message), { status }));
  },

  unauthorized(method, route) {
    respond(method, route, () => HttpResponse.json(apiError('not logged in'), { status: 401 }));
  },

  html(method, route, status = 502, text = '<html><body><h1>502 Bad Gateway</h1></body></html>') {
    respond(method, route, () => new HttpResponse(text, { status, headers: { 'Content-Type': 'text/html' } }));
  },

  text(method, route, text, status = 200) {
    respond(method, route, () => new HttpResponse(text, { status, headers: { 'Content-Type': 'text/plain' } }));
  },

  empty(method, route, status = 200) {
    respond(method, route, () => new HttpResponse(null, { status }));
  },

  networkError(method, route) {
    respond(method, route, () => HttpResponse.error());
  },

  hang(method, route) {
    respond(method, route, () => new Promise(() => {}));
  },

  slow(method, route, ms, body = {}, { status = 200 } = {}) {
    respond(method, route, async () => {
      await delay(ms);
      return HttpResponse.json(body, { status });
    });
  },

  capture(method, route, body = {}, { status = 200 } = {}) {
    const calls = [];
    respond(method, route, async ({ request, params }) => {
      const requested = new URL(request.url);
      const text = await request.text();
      let sent = null;
      if (text) {
        try { sent = JSON.parse(text); } catch { sent = text; }
      }
      calls.push({ url: request.url, params: { ...params }, query: Object.fromEntries(requested.searchParams), body: sent });
      const answer = typeof body === 'function' ? body({ params, query: requested.searchParams }) : body;
      return answer instanceof Response ? answer : HttpResponse.json(answer, { status });
    });
    return calls;
  },

  sequence(method, route, responses) {
    let i = 0;
    respond(method, route, () => {
      const step = responses[Math.min(i, responses.length - 1)];
      i += 1;
      if (step.error) return HttpResponse.error();
      if (step.html) return new HttpResponse(step.html, { status: step.status ?? 502, headers: { 'Content-Type': 'text/html' } });
      return HttpResponse.json(step.body ?? {}, { status: step.status ?? 200 });
    });
  },
};
