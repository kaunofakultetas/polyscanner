// -----------------------------------------------------------
//  [*] useDocumentTitle — the browser tab title per page
//
//  The page's own name first, then "· Polyscanner", so
//  several open tabs stay tellable apart. A falsy title
//  (data still loading) leaves the current one alone.
// -----------------------------------------------------------

import { useEffect } from 'react';







// -----------------------------------------------------------
// useDocumentTitle (default export)
// -----------------------------------------------------------
//
// Takes the page's name and sets the tab title to it plus
// "· Polyscanner". While the name is still empty — its data
// loading — nothing changes; the title follows as soon as
// the name arrives.
//
// Used by:
//   - PageTitle — every page heading
//   - Login — the sign-in page (no PageTitle there)
//   - MarketDetail — its PageMessage and MarketFailure (a
//     market it cannot show has no heading of its own)
// -----------------------------------------------------------

export default function useDocumentTitle(title) {
  useEffect(() => {
    if (title) document.title = `${title} · Polyscanner`;
  }, [title]);
}
