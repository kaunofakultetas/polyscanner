// -----------------------------------------------------------
//  [*] Test support — rendering the whole application
//
//  renderApp mounts the REAL App.jsx — its own BrowserRouter,
//  session guard and every route — started at a route
//  through the History API. It lives apart from render.jsx
//  on purpose: App imports every page of the app, MUI's
//  DataGrid and both chart libraries with them, and a file
//  that renders one component or one page should not pay
//  for loading all of that.
//
//  Used by:
//    - the App / routing / guard tests, the route sweep, the
//      smoke test, the 404 page and the edges home tests
// -----------------------------------------------------------

import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from '@/App';







// -----------------------------------------------------------
// renderApp
// -----------------------------------------------------------
//
// The whole application: App.jsx with its own BrowserRouter,
// session check and guard, the location moved to `route`
// first (history.replaceState — jsdom keeps the origin).
// Returns Testing Library's result plus a userEvent
// instance, as renderPage does.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export function renderApp({ route = '/' } = {}) {
  window.history.replaceState(null, '', route);
  const user = userEvent.setup();
  const result = render(<App />);
  return { ...result, user };
}
