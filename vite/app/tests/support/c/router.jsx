// -----------------------------------------------------------
//  [*] Test support (analysis pages) — where the router stands
//
//  The analysis pages navigate in-app all the time — a grid
//  row opens a market, a holder opens a wallet, a pasted
//  condition id jumps to its market, the filters rewrite the
//  query string. renderPage's memory router has no address
//  bar to look at, so these helpers mount the page on its
//  route pattern next to a probe that prints the router's
//  current path and query, plus a catch-all that stands in
//  for whatever page a link leads to — the probe outlives the
//  page it left.
//
//  Split into:
//
//    LocationProbe   — prints pathname + search
//    OtherPage       — the stand-in for any other route
//    renderRouted    — the page on its pattern, the probe
//                      and the stand-in, in renderPage's frame
//    currentPath     — what the probe prints
//    currentQuery    — the probe's query as an object
//
//  Used by:
//    - the analysis page tests (markets, leaderboard, market
//      detail, wallet detail, not-found)
// -----------------------------------------------------------

import { Route, Routes, useLocation } from 'react-router-dom';
import { screen } from '@testing-library/react';
import { renderPage } from '../render';







// -----------------------------------------------------------
// LocationProbe
// -----------------------------------------------------------
//
// An invisible-to-the-user line with the router's pathname
// and query string, re-rendered on every navigation.
//
// Used by:
//   - renderRouted (below)
// -----------------------------------------------------------

export function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location-probe">{`${location.pathname}${location.search}`}</output>;
}







// -----------------------------------------------------------
// OtherPage
// -----------------------------------------------------------
//
// What the router shows once a link has left the page under
// test: one line naming the path it arrived at, so a test can
// tell a market page from a wallet page without mounting
// either.
//
// Used by:
//   - renderRouted (below)
// -----------------------------------------------------------

function OtherPage() {
  const { pathname } = useLocation();
  return <p>Other page: {pathname}</p>;
}







// -----------------------------------------------------------
// renderRouted
// -----------------------------------------------------------
//
// renderPage with the element mounted on its route pattern
// (`path`), every other path answered by OtherPage, and the
// LocationProbe beside the routes; starts at `route`. Returns
// renderPage's result (the userEvent instance included).
//
// Used by:
//   - the analysis page tests
// -----------------------------------------------------------

export function renderRouted(element, { route, path }) {
  return renderPage(
    <>
      <Routes>
        <Route path={path} element={element} />
        <Route path="*" element={<OtherPage />} />
      </Routes>
      <LocationProbe />
    </>,
    { route },
  );
}







// -----------------------------------------------------------
// currentPath
// -----------------------------------------------------------
//
// The router's path and query string as the probe prints
// them.
//
// Used by:
//   - the analysis page tests — where a click or a filter
//     took the router
// -----------------------------------------------------------

export function currentPath() {
  return screen.getByTestId('location-probe').textContent;
}







// -----------------------------------------------------------
// currentQuery
// -----------------------------------------------------------
//
// The probe's query string as a plain object of its
// parameters — empty when the URL carries none.
//
// Used by:
//   - the markets and leaderboard tests — the filters in the
//     URL
// -----------------------------------------------------------

export function currentQuery() {
  const text = currentPath();
  const index = text.indexOf('?');
  return index === -1 ? {} : Object.fromEntries(new URLSearchParams(text.slice(index + 1)));
}
