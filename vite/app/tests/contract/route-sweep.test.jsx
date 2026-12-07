// -----------------------------------------------------------
//  [*] Tests — the route sweep: every route under every
//  backend failure
//
//  Each signed-in route of App.jsx, booted in the real App
//  with the session in place while EVERY other read of the
//  API fails the same way at once — a server error, the
//  proxy's HTML page, a dropped connection, a statement
//  timeout, a request that never answers, a session that is
//  gone. Whatever a page reads, it must keep standing: the
//  navbar and its own heading stay on screen, nothing
//  crashes, and no raw failure leaks to the user — no axios
//  message, no "[object Object]", no NaN or undefined where a
//  number or a name should be — and a page with data of its
//  own says, in a red alert, that the read failed. A lost
//  session sends the whole page to /login, remembering where
//  the user was.
//
//  The per-endpoint matrices of the page tests go deeper; this
//  sweep proves no route was left without any failure
//  handling at all.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { renderApp } from '../support/app';
import { server, url, api, apiError } from '../support/backend/server';
import { settle } from '../support/backend/contract';
import { installLocationDouble } from '../support/location';
import { appRoutes } from '../support/shell/source';
import * as f from '../support/backend/fixtures';


// A concrete path and the heading every signed-in route shows
// whatever its data does — and, for the window page's old
// path, the page it lands on
const VISITS = {
  '/': [`/`, 'Overview'],
  '/markets': ['/markets', 'Markets'],
  '/markets/:conditionId': [`/markets/${f.MARKET_OPEN}`, null],
  '/wallets/:address': [`/wallets/${f.WALLET_SHARP}`, null],
  '/leaderboard': ['/leaderboard', 'Leaderboard'],
  '/edges': ['/edges', 'Edges'],
  '/edges/calibration': ['/edges/calibration', 'Calibration and biases'],
  '/edges/crypto-updown': ['/edges/crypto-updown', 'Crypto Up/Down'],
  '/edges/crypto-updown/window/:conditionId': [`/edges/crypto-updown/window/${f.MARKET_UPDOWN}`, null],
  // the window page's old path — the page it lands on is the
  // one the login remembers
  '/edges/crypto-updown/langas/:conditionId': [`/edges/crypto-updown/langas/${f.MARKET_UPDOWN}`, null, `/edges/crypto-updown/window/${f.MARKET_UPDOWN}`],
  '/edges/smart-money': ['/edges/smart-money', 'Smart money'],
  '/edges/signals': ['/edges/signals', 'Signals'],
  '/edges/traders': ['/edges/traders', 'Trader taxonomy'],
  '/system': ['/system', 'System'],
  '*': ['/no-such-page', 'Page not found'],
};

// The failure modes, each the answer every read but the
// session check gets, and whether it is a failure the page
// must report (a hang is not, yet)
const MODES = [
  { name: 'a server error (500)', respond: () => HttpResponse.json(apiError('internal server error'), { status: 500 }), fails: true },
  { name: "the proxy's HTML page (502)", respond: () => new HttpResponse('<html><body><h1>502 Bad Gateway</h1></body></html>', { status: 502, headers: { 'Content-Type': 'text/html' } }), fails: true },
  { name: 'a dropped connection', respond: () => HttpResponse.error(), fails: true },
  { name: 'a statement timeout (503)', respond: () => HttpResponse.json(apiError('the query took too long — narrow the time window or the filters'), { status: 503 }), fails: true },
  { name: 'a request that never answers', respond: () => new Promise(() => {}), fails: false },
];

// What must never reach the screen: axios' own English, an
// object printed as text, a broken number or a missing name
const LEAKS = /Request failed with status code|Network Error|\[object Object\]|\bNaN\b|\bundefined\b/;







// -----------------------------------------------------------
// failEveryRead
// -----------------------------------------------------------
//
// Answers every GET under the API prefix with the mode's
// response — all but the session check, which falls through
// to its default handler, so the guard lets the page render.
//
// Used by:
//   - the sweeps (below)
// -----------------------------------------------------------

function failEveryRead(respond) {
  server.use(http.get(url(api('/*')), ({ request }) => (
    new URL(request.url).pathname === api('/auth/me') ? undefined : respond()
  )));
}







// -----------------------------------------------------------
// expectPageStands
// -----------------------------------------------------------
//
// The page is still drawn: the navbar's home link and, where
// the route has a fixed heading, that heading; no failure
// text leaks.
//
// Used by:
//   - the sweeps (below)
// -----------------------------------------------------------

async function expectPageStands(heading) {
  expect(await screen.findByRole('link', { name: 'Polyscanner — overview' })).toBeInTheDocument();
  if (heading) expect(screen.getByRole('heading', { level: 1, name: heading })).toBeInTheDocument();
  expect(document.body.textContent).not.toMatch(LEAKS);
}







// -----------------------------------------------------------
// The failure sweep
// -----------------------------------------------------------

describe('route sweep — every read fails', () => {

  it('visits every signed-in route of App.jsx', () => {
    expect(Object.keys(VISITS)).toEqual(appRoutes().filter((r) => r.secured).map((r) => r.path));
  });


  for (const [pattern, [path, heading]] of Object.entries(VISITS)) {
    describe(pattern, () => {

      for (const mode of MODES) {
        it(`stands under ${mode.name}`, async () => {
          failEveryRead(mode.respond);
          renderApp({ route: path });

          await settle(400);
          await expectPageStands(heading);
          // a page with data of its own says the read failed —
          // the not-found page has none, the navbar's dot alone
          // turns red there
          if (mode.fails && pattern !== '*') {
            await waitFor(() => expect(document.querySelectorAll('.MuiAlert-standardError').length).toBeGreaterThan(0));
          }
        });
      }
    });
  }
});







// -----------------------------------------------------------
// The lost-session sweep
// -----------------------------------------------------------

describe('route sweep — the session is gone', () => {

  for (const [pattern, [path, , landing = path]] of Object.entries(VISITS)) {
    it(`${pattern} restarts at /login, remembering the page`, async () => {
      server.use(http.get(url(api('/*')), ({ request }) => (
        new URL(request.url).pathname === api('/auth/me') ? undefined : HttpResponse.json(apiError('not logged in'), { status: 401 })
      )));
      renderApp({ route: path });
      // the page renders once the session check is in — by
      // then the double must be there to see its reads' 401
      // reaction
      const location = installLocationDouble(path);

      await waitFor(() => expect(location.navigations.length).toBeGreaterThan(0));
      expect(location.navigations[0]).toBe(landing === '/' ? '/login' : `/login?next=${encodeURIComponent(landing)}`);
    });
  }
});
