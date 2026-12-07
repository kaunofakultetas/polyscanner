// -----------------------------------------------------------
//  [*] Test support — rendering with the app's providers
//
//  Pages and components are rendered the way App.jsx frames
//  them in production, so nothing in a test is fed a context
//  the real app would not provide:
//
//    MemoryRouter  — for renderPage: starts at `route`, with
//                    the page mounted on the route PATTERN
//                    (`path`) so useParams gives it its
//                    :conditionId / :address
//    AuthProvider  — the real session provider: it asks
//                    /auth/me (the double answers the signed-in
//                    administrator), and the navbar reads the
//                    email from it
//    Providers     — App's own MUI theme + CssBaseline
//
//  renderPage puts the frame above around any element. The
//  whole application (App.jsx with its own router and every
//  route) is app.jsx's renderApp — kept apart, so a file
//  that renders one component does not load every page.
//
//  Used by:
//    - every component and page test
// -----------------------------------------------------------

import { Component } from 'react';
import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider } from '@/auth/AuthProvider';
import Providers from '@/providers';







// -----------------------------------------------------------
// TestErrorBoundary
// -----------------------------------------------------------
//
// Catches a render-time throw of the element under test and
// shows it as "render crashed: <message>" — so a page that
// cannot cope with a backend answer fails its test with the
// real message instead of an unhandled exception from deep
// inside React (contract.js' expectNoCrash reads it). The app
// itself has no such boundary.
//
// Used by:
//   - renderPage (below)
// -----------------------------------------------------------

export class TestErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return <div data-testid="render-crashed">render crashed: {String(this.state.error?.message ?? this.state.error)}</div>;
    }
    return this.props.children;
  }
}







// -----------------------------------------------------------
// renderPage
// -----------------------------------------------------------
//
// Renders an element inside the production frame (see the
// header) and returns Testing Library's result plus a
// userEvent instance. The frame is Testing Library's
// `wrapper`, so a rerender keeps it — and the page's state —
// and only swaps the element.
//
// `route` is the memory router's initial entry, "/" unless
// the test names another. `path` is the route pattern the
// element is mounted on, so useParams reads its params from
// the route; without it the element is rendered directly
// inside the router. A page the guard would render gets the
// session the way App passes it — the test hands it its
// authData prop.
//
// Used by:
//   - component and page tests
// -----------------------------------------------------------

export function renderPage(ui, { route = '/', path } = {}) {
  const user = userEvent.setup();

  const Frame = ({ children }) => (
    <MemoryRouter initialEntries={[route]}>
      <AuthProvider>
        <Providers>
          <TestErrorBoundary>{children}</TestErrorBoundary>
        </Providers>
      </AuthProvider>
    </MemoryRouter>
  );
  const mounted = (element) => (path ? <Routes><Route path={path} element={element} /></Routes> : element);

  const result = render(mounted(ui), { wrapper: Frame });

  return { ...result, rerender: (next) => result.rerender(mounted(next)), user };
}
