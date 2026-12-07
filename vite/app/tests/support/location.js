// -----------------------------------------------------------
//  [*] Test support — the origin and the window.location double
//
//  jsdom's origin is pinned (vitest's default,
//  http://localhost:3000): the SPA's relative "/django/api/…"
//  requests resolve against it, and the msw handlers listen
//  on it (TEST_ORIGIN).
//
//  Routing needs no double: App.jsx runs its own
//  BrowserRouter, which jsdom supports through the History
//  API — tests set the start path with history.replaceState
//  (see app.jsx renderApp). What jsdom cannot do is a HARD
//  navigation: assigning window.location.href logs "Not
//  implemented" and stays put. The app navigates hard in
//  three places — the 401 reaction of every GET and POST
//  (redirectToLogin), the login page after a successful
//  sign-in, and the navbar's logout — and those are tested
//  with the installLocationDouble helper below, which swaps
//  the global `location` for a plain object that RECORDS the
//  navigations instead.
//
//  Used by:
//    - backend/server.js, backend/handlers.js — TEST_ORIGIN
//    - the 401 variants of the contract matrix, the login,
//      navbar and hook tests — installLocationDouble
// -----------------------------------------------------------

import { vi } from 'vitest';


export const TEST_ORIGIN = 'http://localhost:3000';







// -----------------------------------------------------------
// installLocationDouble
// -----------------------------------------------------------
//
// Replaces the global `location` (vi.stubGlobal — undone by
// setup.js' vi.unstubAllGlobals after the test) with a double
// standing at `path`: href, pathname, search and hash read
// like the real thing, reload() is counted in `reloads`, and
// assigning href (or calling assign / replace) records the
// target in `navigations` instead of leaving the page.
// Meant for elements rendered without App's BrowserRouter:
// under renderApp the router reads the double too (vitest's
// jsdom makes document.defaultView the global), so install it
// only AFTER the app has rendered. The double follows the
// History API — pushState and replaceState move it as they
// move a browser's location, without counting as navigations
// — so the router's own redirects (an old path sent on to its
// new one) keep working under it.
//
// Used by:
//   - backend/contract.js — the 401 variant
//   - the login, navbar, hook and system-page tests
// -----------------------------------------------------------

export function installLocationDouble(path = '/') {
  const state = { url: new URL(path, TEST_ORIGIN) };
  const double = {
    navigations: [],
    reloads: 0,
    get href() { return state.url.href; },
    set href(value) {
      double.navigations.push(String(value));
      state.url = new URL(String(value), state.url);
    },
    get origin() { return state.url.origin; },
    get pathname() { return state.url.pathname; },
    get search() { return state.url.search; },
    get hash() { return state.url.hash; },
    assign(value) { double.href = value; },
    replace(value) { double.href = value; },
    reload() { double.reloads += 1; },
    toString() { return state.url.href; },
  };
  vi.stubGlobal('location', double);

  for (const method of ['pushState', 'replaceState']) {
    const original = window.history[method].bind(window.history);
    vi.spyOn(window.history, method).mockImplementation((data, unused, url) => {
      original(data, unused, url);
      if (url !== undefined && url !== null) state.url = new URL(String(url), state.url);
    });
  }
  return double;
}
