// -----------------------------------------------------------
//  [*] Edges — VerdictPanel
//
//  A study's conclusion, set the way a paper sets its
//  abstract: the first thing under a research page's title,
//  a white panel with the burgundy rule down its leading
//  edge, the word "Verdict" in burgundy, the conclusion in
//  large reading type (17 px, a generous line height, a
//  measure of about 90 characters) and the caveats under it
//  in small grey type. The pages keep their own words; this
//  file only decides how a verdict looks, once for all five
//  research areas.
//
//  Split into (root component last):
//
//    VerdictLead  — the conclusion paragraph (named export)
//    VerdictNote  — the caveats line (named export)
//    VerdictPanel — the panel itself (default export)
//
//  Used by:
//    - Calibration, CryptoUpDown, Signals, SmartMoney,
//      TraderTaxonomy — their VerdictCard
// -----------------------------------------------------------







// -----------------------------------------------------------
// VerdictLead (named export)
// -----------------------------------------------------------
//
// The conclusion in words — the paragraph a reader takes
// away; the page bolds its key sentences itself.
//
// Used by:
//   - every research page's VerdictCard
// -----------------------------------------------------------

export function VerdictLead({ children }) {
  return <p className="m-0 mt-2 text-[17px] leading-[1.6] text-gray-900 max-w-[92ch]">{children}</p>;
}







// -----------------------------------------------------------
// VerdictNote (named export)
// -----------------------------------------------------------
//
// The caveats under the conclusion: what the study did not
// find, that the results are research and not advice.
//
// Used by:
//   - every research page's VerdictCard
// -----------------------------------------------------------

export function VerdictNote({ children }) {
  return <p className="m-0 mt-3 text-[13px] leading-relaxed text-gray-500 max-w-[120ch]">{children}</p>;
}







// -----------------------------------------------------------
// VerdictPanel (default export)
// -----------------------------------------------------------
//
// A <section> (the pages' tests and assistive technology
// find the verdict as one region) holding the label and the
// caller's lead and note.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function VerdictPanel({ children }) {
  return (
    <section className="relative overflow-hidden bg-white rounded-[12px] border border-rule pl-6 pr-5 py-5 sm:pl-7 sm:pr-7">
      <span aria-hidden="true" className="absolute left-0 inset-y-0 w-[4px] bg-primary" />
      <div className="text-[13px] font-semibold text-primary">Verdict</div>
      {children}
    </section>
  );
}
