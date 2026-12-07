// -----------------------------------------------------------
//  [*] Test support — the data hooks inside the app's frame
//
//  The hook tests read a hook's answer object directly (its
//  data, its loading flags, the functions it hands back), so
//  they mount the hook with Testing Library's renderHook —
//  but inside the same frame renderPage gives a page: the
//  memory router at a route, the real AuthProvider (which
//  asks /auth/me, answered by the default handler) and App's
//  theme. No hook under test is fed a context the real app
//  would not provide.
//
//  There is no error boundary around the hook: a hook that
//  throws fails its test with its own message.
//
//  Used by:
//    - tests/hooks/* — useFetchData, useKeysetFeed, useStudy,
//      useResultTable, useDocumentTitle
// -----------------------------------------------------------

import { renderHook } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '@/auth/AuthProvider';
import Providers from '@/providers';







// -----------------------------------------------------------
// renderHookInFrame
// -----------------------------------------------------------
//
// Mounts the hook callback in the production frame, the
// router standing at `route` ("/" unless the test names
// another), and returns renderHook's result: `result.current`
// is the hook's newest answer, `rerender` hands the callback
// new props (a changed endpoint, a new title) and `unmount`
// closes the page. `initialProps` are the callback's first
// props.
//
// Used by:
//   - every test in tests/hooks/
// -----------------------------------------------------------

export function renderHookInFrame(hook, { initialProps, route = '/' } = {}) {

  const Frame = ({ children }) => (
    <MemoryRouter initialEntries={[route]}>
      <AuthProvider>
        <Providers>{children}</Providers>
      </AuthProvider>
    </MemoryRouter>
  );

  return renderHook(hook, { initialProps, wrapper: Frame });
}
