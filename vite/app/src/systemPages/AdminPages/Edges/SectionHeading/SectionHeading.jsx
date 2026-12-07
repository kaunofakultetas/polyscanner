// -----------------------------------------------------------
//  [*] Edges — SectionHeading
//
//  The heading of one section of a long research page: its
//  anchor id (the target of the filter bar's jump links), the
//  title, a kicker ("Q1", "Live", "Data") and the question
//  the section answers. A research page is read like a paper
//  in chapters, so each heading opens with a hairline across
//  the page and a title clearly larger than the panels' —
//  the chapter, not another box. The kicker is a small
//  burgundy tag after the title: it says which of the
//  study's questions this is, in sentence case. scroll-mt
//  keeps the heading clear of the sticky filter bar after a
//  jump.
//
//  The `section` it takes carries exactly those four: id,
//  kicker, title and question.
//
//  Used by:
//    - CryptoUpDown, Signals, SmartMoney, TraderTaxonomy
// -----------------------------------------------------------







// -----------------------------------------------------------
// SectionHeading (default export)
// -----------------------------------------------------------
//
// A plain <header>: the title as an h2 (the page title is
// the h1) with the kicker tag beside it, the question under
// them in the muted ink.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function SectionHeading({ section }) {
  return (
    <header id={section.id} className="scroll-mt-4 lg:scroll-mt-28 mt-4 pt-6 border-t border-gray-300">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 className="m-0 text-[22px] leading-tight font-semibold text-gray-900 tracking-[-0.01em]">{section.title}</h2>
        <span className="text-[12px] leading-5 font-semibold text-primary bg-brand-soft rounded-full px-2.5">{section.kicker}</span>
      </div>
      <p className="m-0 mt-1.5 text-[15px] leading-relaxed text-gray-600 max-w-[80ch]">{section.question}</p>
    </header>
  );
}
