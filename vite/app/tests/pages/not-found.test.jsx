// -----------------------------------------------------------
//  [*] Tests — NotFound page (every path the route table does
//  not know)
//
//  The catch-all of the signed-in app on its own, mounted as
//  App.jsx mounts it (behind the guard, the session handed
//  in): the heading "Page not found", the card "There is no
//  such page" with the reason, the tab title, the one way
//  back — "To the overview", a router link to "/" — and the frame
//  around it (the navbar, the sidebar with no row marked, the
//  content area); it reads nothing of its own, only the
//  session check and the navbar's health dot reach the
//  backend. Then the page inside the real App: deep or
//  mistyped paths under the routed sections land here too.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import { renderPage } from '../support/render';
import { renderApp } from '../support/app';
import { settle } from '../support/backend/contract';
import { LocationProbe, currentPath } from '../support/c/router';
import { watchRequests } from '../support/c/requests';
import * as f from '../support/backend/fixtures';
import NotFound from '@/systemPages/AdminPages/NotFound/NotFound';







// -----------------------------------------------------------
// renderNotFound
// -----------------------------------------------------------
//
// Mounts the page on the catch-all route with a stand-in for
// the overview at "/" and the location probe beside them, so
// the way back can be followed.
//
// Used by:
//   - the card tests
// -----------------------------------------------------------

function renderNotFound(route = '/no-such-page') {
  return renderPage(
    <>
      <Routes>
        <Route path="/" element={<p>The overview page</p>} />
        <Route path="*" element={<NotFound authData={f.me()} />} />
      </Routes>
      <LocationProbe />
    </>,
    { route },
  );
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------
//
// The page on its own: what it says, the tab title, the way
// back, the frame around it, and the requests it causes.
// -----------------------------------------------------------

describe('NotFound page', () => {

  it('says the page does not exist, and why that may be', () => {
    renderNotFound();
    expect(screen.getByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
    expect(screen.getByText('There is no such page')).toBeInTheDocument();
    expect(screen.getByText('The link may be outdated or mistyped. Use the side menu or go back to the overview.')).toBeInTheDocument();
  });


  it('titles the tab "Page not found · Polyscanner"', async () => {
    renderNotFound();
    await waitFor(() => expect(document.title).toBe('Page not found · Polyscanner'));
  });


  it('offers one way back — "To the overview", a link to the overview', () => {
    renderNotFound();
    const main = screen.getByRole('main');
    expect(within(main).getAllByRole('link').map((link) => [link.textContent, link.getAttribute('href')])).toEqual([['To the overview', '/']]);
  });


  it('"To the overview" is followed by the router, without a page load', async () => {
    const { user } = renderNotFound();
    await user.click(screen.getByRole('link', { name: 'To the overview' }));
    expect(await screen.findByText('The overview page')).toBeInTheDocument();
    expect(currentPath()).toBe('/');
  });


  it('stands in the admin frame: the navbar, the sidebar and the content area', async () => {
    renderNotFound();
    expect(within(screen.getByRole('banner')).getByRole('link', { name: 'Polyscanner — overview' })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument();
    expect(within(screen.getByRole('main')).getByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
    await settle();
  });


  it('marks no sidebar row as the current page — an unknown path belongs to none', async () => {
    renderNotFound();
    const sidebar = screen.getByRole('navigation', { name: 'Main navigation' });
    expect(within(sidebar).queryAllByRole('link', { current: 'page' })).toEqual([]);
    await settle();
  });


  it('reads nothing of its own — only the session check and the navbar\'s health dot reach the backend', async () => {
    const seen = watchRequests();
    renderNotFound();
    await waitFor(() => expect(seen).toContain('GET /health'));
    await settle(150);
    expect([...seen].sort()).toEqual(['GET /auth/me', 'GET /health']);
  });
});







// -----------------------------------------------------------
// In the App
// -----------------------------------------------------------
//
// The real route table: paths that look like a routed page
// but are not one end on the not-found card, behind the
// guard, the URL left as typed.
// -----------------------------------------------------------

describe('NotFound page in the App', () => {

  it.each([
    ['a mistyped section', '/marktes'],
    ['the wallet list, which has no page', '/wallets'],
    ['extra segments under a market', `/markets/${f.MARKET_OPEN}/extra`],
    ['a research area that does not exist', '/edges/insiders'],
    ['an up/down window without its id', '/edges/crypto-updown/window'],
    ['extra segments under the system page', '/system/jobs'],
  ])('%s (%s) lands on the not-found card inside the frame', async (_, route) => {
    renderApp({ route });
    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument();
    expect(window.location.pathname).toBe(route);
    await settle();
  });
});
