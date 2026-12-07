// -----------------------------------------------------------
//  [*] Admin — Panel
//
//  The white panel every page section lives in: drawn with a
//  hairline border and a 12 px radius, no shadow — the page
//  is one flat work surface, and a panel is a region of it,
//  not a card floating above it. An optional header row
//  carries the section title as an <h2>, a grey subtitle,
//  and actions (filters, toggles, buttons) on the right that
//  wrap under the title on narrow screens. Titles are words
//  alone: no icon in front of them, so a page of panels
//  reads as a list of headings rather than a row of badges.
//
//  `flush` drops the body padding for content that brings
//  its own (a DataGrid, an edge-to-edge table); `className`
//  lands on the panel (grid spans, heights).
//
//  Used by:
//    - ChartCard (the chart container is a Panel)
//    - every AdminPages/* page for its sections
// -----------------------------------------------------------







// -----------------------------------------------------------
// Panel (default export)
// -----------------------------------------------------------
//
// A <section>; header only when there is a title or actions
// to show, and its <h2> only with a title — a header of
// actions alone draws no empty heading for screen readers.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function Panel({ title, subtitle, actions, flush = false, className = '', bodyClassName = '', children }) {

  const hasHeader = Boolean(title || actions);

  return (
    <section className={`min-w-0 bg-white rounded-[12px] border border-rule ${className}`}>

      {hasHeader && (
        <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-4 sm:px-5 pt-4 sm:pt-[18px]">
          {/* The title block stays even without a title — it
              keeps the actions on the right */}
          <div className="min-w-0">
            {title && (
              <h2 className="m-0 text-[16px] leading-[22px] font-semibold text-gray-900 tracking-[-0.005em]">
                {title}
              </h2>
            )}
            {subtitle && <p className="m-0 mt-0.5 text-[13.5px] leading-snug text-gray-500 max-w-[80ch]">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}

      <div className={`${flush ? (hasHeader ? 'pt-3' : '') : `px-4 sm:px-5 pb-4 sm:pb-5 ${hasHeader ? 'pt-3' : 'pt-4 sm:pt-5'}`} ${bodyClassName}`}>
        {children}
      </div>

    </section>
  );
}
