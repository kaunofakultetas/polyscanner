// -----------------------------------------------------------
//  [*] Other — PageTitle
//
//  The standard heading row of every signed-in page: the
//  page's single <h1>, set large in ink, a grey subtitle
//  under it (kept to a readable measure), and — as children
//  — the page-level extras (refresh stamp, status badge,
//  buttons) pushed to the right edge, wrapping under the
//  title on narrow screens. The title stands on its own
//  words: the navigation already shows each page's icon.
//
//  Also names the browser tab (useDocumentTitle), from
//  `documentTitle` when the visible title is not plain text.
//
//  Used by:
//    - every AdminPages/* page
// -----------------------------------------------------------

import useDocumentTitle from '@/hooks/useDocumentTitle';







// -----------------------------------------------------------
// PageTitle (default export)
// -----------------------------------------------------------
//
// One per page. `title` is the visible heading, `subtitle`
// the explanatory line, children the right-hand extras.
//
// Used by:
//   - Overview, Markets, MarketDetail, WalletDetail,
//     Leaderboard, System, EdgesHome, EdgePage, NotFound
// -----------------------------------------------------------

export default function PageTitle({ title, subtitle, documentTitle, children }) {

  useDocumentTitle(documentTitle ?? (typeof title === 'string' ? title : null));

  return (
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3 mb-6">
      {/* The heading block in a wrapper of its own — the row's
          DOM shape the page tests read the extras through */}
      <div className="min-w-0 flex items-start">
        <div className="min-w-0">
          <h1 className="m-0 text-[26px] sm:text-[30px] font-semibold text-gray-900 leading-[1.15] tracking-[-0.015em] break-words">
            {title}
          </h1>
          {subtitle && <p className="m-0 mt-1.5 text-[15px] leading-relaxed text-gray-600 max-w-[72ch]">{subtitle}</p>}
        </div>
      </div>

      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}
