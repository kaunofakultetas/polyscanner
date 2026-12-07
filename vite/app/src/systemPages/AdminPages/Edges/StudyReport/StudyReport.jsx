// -----------------------------------------------------------
//  [*] Edges — StudyReport
//
//  A study's own words, at the bottom of its page (anchor
//  #report — the "Study report" button in the page heading
//  jumps here): the executive summary (summary_md, open)
//  and the full findings report (findings_md, closed by
//  default — it is long), both rendered markdown with their
//  GFM tables. A page showing a second, supporting study
//  (the crypto page's methods) passes its own `anchor`,
//  `title` and a closed summary.
//
//  Split into (root component last):
//
//    Collapsible — a titled show / hide block
//    StudyReport — the panel (default export)
//
//  Used by:
//    - Calibration, CryptoUpDown, Signals, SmartMoney,
//      TraderTaxonomy, EdgePage (the generic study view)
//    - IdentifySection — the methods study's report (own
//      anchor, summary closed)
// -----------------------------------------------------------

import { useState } from 'react';
import ExpandMoreRoundedIcon from '@mui/icons-material/ExpandMoreRounded';

import Panel from '@/components/Admin/Widget/Panel';
import Markdown from '@/components/Markdown/Markdown';
import { formatDateTime } from '@/utils/timestamps';







// -----------------------------------------------------------
// Collapsible
// -----------------------------------------------------------
//
// A full-width header button (title + chevron) over its
// content; `defaultOpen` sets the first state.
//
// Used by:
//   - StudyReport (below)
// -----------------------------------------------------------

function Collapsible({ title, hint, defaultOpen = false, children }) {

  const [open, setOpen] = useState(defaultOpen);

  return (
    <div className="border-t border-gray-100 first:border-t-0">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="w-full flex items-center justify-between gap-3 py-3 bg-transparent border-0 cursor-pointer text-left"
      >
        <span>
          <span className="text-sm font-semibold text-gray-800">{title}</span>
          {hint && <span className="ml-2 text-xs text-gray-400">{hint}</span>}
        </span>
        <ExpandMoreRoundedIcon className={`text-gray-400 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && <div className="pb-4">{children}</div>}
    </div>
  );
}







// -----------------------------------------------------------
// StudyReport (default export)
// -----------------------------------------------------------
//
// `doc` is the /edges/<study> document; `anchor` / `title`
// default to the page's own report, `summaryOpen` to an
// open summary.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function StudyReport({ doc, anchor = 'report', title = 'Study report', summaryOpen = true }) {
  return (
    <section id={anchor} className="scroll-mt-4">
      <Panel
        title={title}
        subtitle={`${doc.title} · published ${formatDateTime(doc.loaded_at)}`}
      >
        <Collapsible title="Summary" hint="key findings" defaultOpen={summaryOpen}>
          <Markdown>{doc.summary_md}</Markdown>
        </Collapsible>
        <Collapsible title="Full report" hint="methods, tables, caveats">
          <Markdown>{doc.findings_md}</Markdown>
        </Collapsible>
      </Panel>
    </section>
  );
}
