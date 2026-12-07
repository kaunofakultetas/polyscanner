// -----------------------------------------------------------
//  [*] Test support (frame and building blocks) — where the
//  router stands
//
//  renderPage mounts its element in a MemoryRouter, so a
//  client-side navigation (a click on a router link, the
//  search box's own navigation) never touches
//  window.location. The tests of the bar, the search box,
//  the sidebar, the tiles and the fills table read the
//  router's own location instead, through a probe rendered
//  beside the component under test.
//
//  Split into:
//
//    LocationProbe — prints the router's path and query
//    currentPath   — reads what the probe prints
//
//  Used by:
//    - components/navbar, components/admin, components/tables
//      — the navigation their links and the search box cause
// -----------------------------------------------------------

import { screen } from '@testing-library/react';
import { useLocation } from 'react-router-dom';







// -----------------------------------------------------------
// LocationProbe
// -----------------------------------------------------------
//
// Renders the router's current path and query string, and
// nothing else, so a test can tell where a click took the
// user without a page mounted at the target.
//
// Used by:
//   - the navbar, wallet search, sidebar, stat tile and fills
//     table tests
// -----------------------------------------------------------

export function LocationProbe() {
  const location = useLocation();
  return <output data-testid="router-location">{`${location.pathname}${location.search}`}</output>;
}







// -----------------------------------------------------------
// currentPath
// -----------------------------------------------------------
//
// The path and query the probe shows at this moment.
//
// Used by:
//   - the navbar, wallet search, sidebar, stat tile and fills
//     table tests
// -----------------------------------------------------------

export function currentPath() {
  return screen.getByTestId('router-location').textContent;
}
