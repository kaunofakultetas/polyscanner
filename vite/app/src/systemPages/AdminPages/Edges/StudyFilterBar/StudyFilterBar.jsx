// -----------------------------------------------------------
//  [*] Edges — StudyFilterBar
//
//  The one filter row of a long research page: its
//  FilterSelects (children) on the left, jump links to every
//  section (and the report, #report) on the right. Sticky
//  at the top of the scrolling content from `lg` up — on a
//  phone the wrapped row would cover the screen.
//
//  Split into (root component last):
//
//    jumpTo         — smooth scroll to an anchor
//    StudyFilterBar — the bar (default export)
//
//  Used by:
//    - CryptoUpDown, Signals — their StudyFilters
//    - SmartMoney, TraderTaxonomy — the universe / group
//      filter
// -----------------------------------------------------------







// -----------------------------------------------------------
// jumpTo
// -----------------------------------------------------------
//
// A jump link's click: scroll the anchor into view smoothly
// instead of the instant hash jump (the URL stays clean).
//
// Used by:
//   - StudyFilterBar (below)
// -----------------------------------------------------------

function jumpTo(event, id) {
  event.preventDefault();
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}







// -----------------------------------------------------------
// StudyFilterBar (default export)
// -----------------------------------------------------------
//
// `sections` lists the page's sections in order, each with
// its anchor id and the text of its jump link; the report
// link (#report, StudyReport's anchor) is always
// appended. The filter selects come in as children.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function StudyFilterBar({ sections, children }) {

  const links = [...sections, { id: 'report', link: 'Report' }];

  return (
    <div className="lg:sticky lg:top-0 z-20 -mx-4 sm:-mx-6 lg:-mx-8 px-4 sm:px-6 lg:px-8 py-3 bg-page/95 backdrop-blur-sm border-b border-gray-200">
      <div className="flex flex-wrap items-start gap-x-5 gap-y-3">
        <div className="flex flex-wrap items-start gap-3">{children}</div>
        <nav aria-label="Study sections" className="flex flex-wrap items-center gap-x-1 gap-y-1 pt-1.5 text-[13px]">
          {links.map((section) => (
            <a
              key={section.id}
              href={`#${section.id}`}
              onClick={(event) => jumpTo(event, section.id)}
              className="rounded-full px-2.5 py-1 text-gray-600 no-underline hover:bg-white hover:text-primary"
            >
              {section.link}
            </a>
          ))}
        </nav>
      </div>
    </div>
  );
}
