// -----------------------------------------------------------
//  [*] Tests — App: the routes, their titles and the guard
//
//  The real App.jsx, booted at each of its routes through its
//  own BrowserRouter and session check: every route renders
//  its page and titles the browser tab "<page> · Polyscanner";
//  without a session every route but the login page sends the
//  visitor to /login, remembering the page (with its query)
//  in ?next=; while the session check is still running the
//  guard renders nothing rather than bouncing a signed-in user;
//  a failed check counts as signed out; opening the login page
//  ends the session; an unknown path is the not-found page.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderApp } from '../support/app';
import { given } from '../support/backend/server';
import { settle } from '../support/backend/contract';
import { appRoutes } from '../support/shell/source';
import * as f from '../support/backend/fixtures';


// A concrete path for every route of App.jsx, with the tab
// title its page sets once its data is in — the up/down
// window is titled by its asset, horizon and local start and
// end times — and, for the window page's old path, where the
// visit lands
const WINDOW_PATH = `/edges/crypto-updown/window/${f.MARKET_UPDOWN}`;
const VISITS = {
  '/login': ['/login', 'Sign in · Polyscanner'],
  '/': ['/', 'Overview · Polyscanner'],
  '/markets': ['/markets', 'Markets · Polyscanner'],
  '/markets/:conditionId': [`/markets/${f.MARKET_OPEN}`, `${f.QUESTION_OPEN} · Polyscanner`],
  '/wallets/:address': [`/wallets/${f.WALLET_SHARP}`, 'Wallet 0x5a5a…5a5a · Polyscanner'],
  '/leaderboard': ['/leaderboard', 'Leaderboard · Polyscanner'],
  '/edges': ['/edges', 'Edges · Polyscanner'],
  '/edges/calibration': ['/edges/calibration', 'Calibration and biases · Polyscanner'],
  '/edges/crypto-updown': ['/edges/crypto-updown', 'Crypto Up/Down · Polyscanner'],
  '/edges/crypto-updown/window/:conditionId': [WINDOW_PATH, 'BTC · 5 min · 13:58–14:03 · Polyscanner'],
  '/edges/crypto-updown/langas/:conditionId': [`/edges/crypto-updown/langas/${f.MARKET_UPDOWN}`, 'BTC · 5 min · 13:58–14:03 · Polyscanner', WINDOW_PATH],
  '/edges/smart-money': ['/edges/smart-money', 'Smart money · Polyscanner'],
  '/edges/signals': ['/edges/signals', 'Signals · Polyscanner'],
  '/edges/traders': ['/edges/traders', 'Trader taxonomy · Polyscanner'],
  '/system': ['/system', 'System · Polyscanner'],
  '*': ['/no-such-page', 'Page not found · Polyscanner'],
};







// -----------------------------------------------------------
// The routes
// -----------------------------------------------------------

describe('App — every route renders its page and titles the tab', () => {

  it('knows a visit for every route of App.jsx', () => {
    expect(Object.keys(VISITS)).toEqual(appRoutes().map((route) => route.path));
  });


  for (const [pattern, [path, title, landing = path]] of Object.entries(VISITS)) {
    it(`${pattern} → "${title}"`, async () => {
      renderApp({ route: path });

      await waitFor(() => expect(document.title).toBe(title));
      expect(window.location.pathname).toBe(landing);
    });
  }


  it('sends a link to the window page\'s old path on to /window/, its query and hash kept', async () => {
    renderApp({ route: `/edges/crypto-updown/langas/${f.MARKET_UPDOWN}?from=live#tiles` });

    await waitFor(() => expect(window.location.pathname).toBe(WINDOW_PATH));
    expect(window.location.search).toBe('?from=live');
    expect(window.location.hash).toBe('#tiles');
  });
});







// -----------------------------------------------------------
// The session guard
// -----------------------------------------------------------

describe('App — the session guard', () => {

  for (const route of appRoutes().filter((r) => r.secured)) {
    const [path] = VISITS[route.path];

    it(`without a session, ${route.path} sends the visitor to /login and remembers the page`, async () => {
      given.unauthorized('get', '/auth/me');
      renderApp({ route: path });

      await waitFor(() => expect(window.location.pathname).toBe('/login'));
      expect(window.location.search).toBe(path === '/' ? '' : `?next=${encodeURIComponent(path)}`);
    });
  }


  it('remembers the query string as well as the path', async () => {
    given.unauthorized('get', '/auth/me');
    renderApp({ route: '/markets?q=euroleague&category=sports' });

    await waitFor(() => expect(window.location.pathname).toBe('/login'));
    expect(new URLSearchParams(window.location.search).get('next')).toBe('/markets?q=euroleague&category=sports');
  });


  it('renders nothing while the session check is still running — no bounce to /login', async () => {
    given.hang('get', '/auth/me');
    renderApp({ route: '/markets' });

    await settle(300);
    expect(window.location.pathname).toBe('/markets');
    expect(screen.queryByRole('heading', { name: 'Markets' })).toBeNull();
  });


  it('treats a failed session check as signed out', async () => {
    given.error('get', '/auth/me', 'internal server error', 500);
    renderApp({ route: '/system' });

    await waitFor(() => expect(window.location.pathname).toBe('/login'));
    expect(window.location.search).toBe('?next=%2Fsystem');
  });


  it('lets a visitor without a session open the login page itself', async () => {
    given.unauthorized('get', '/auth/me');
    renderApp({ route: '/login' });

    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
    expect(window.location.pathname).toBe('/login');
  });


  it('ends the session when the login page opens', async () => {
    const logouts = given.capture('post', '/auth/logout', f.loggedOut());
    renderApp({ route: '/login' });

    await waitFor(() => expect(logouts).toHaveLength(1));
  });
});







// -----------------------------------------------------------
// Unknown paths
// -----------------------------------------------------------

describe('App — unknown paths', () => {

  it('shows the not-found page to a signed-in user', async () => {
    renderApp({ route: '/no-such-page' });

    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
  });


  it('sends a visitor without a session to /login first', async () => {
    given.unauthorized('get', '/auth/me');
    renderApp({ route: '/no-such-page' });

    await waitFor(() => expect(window.location.pathname).toBe('/login'));
    expect(window.location.search).toBe('?next=%2Fno-such-page');
  });
});
