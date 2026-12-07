// -----------------------------------------------------------
//  [*] Other — EmptyState
//
//  The explanatory placeholder for "nothing to show" — and
//  the reason why, which matters here: an empty table can
//  mean no data, a filter that matches nothing, or the
//  analytics aggregates still bootstrapping (`ready:
//  false`). Every one of those gets words, never a bare
//  "No rows".
//
//  Tones:
//    - neutral — nothing there (grey icon)
//    - pending — not ready yet / research running (the icon
//      sits on a soft burgundy tint, so "wait" reads
//      differently from "empty")
//
//  Used by:
//    - GridEmptyOverlay (the grids' noRowsOverlay), the
//      tables' empty rows
//    - ChartCard, FillsTable, the detail pages and most
//      panels
// -----------------------------------------------------------

import InboxOutlinedIcon from '@mui/icons-material/InboxOutlined';







// -----------------------------------------------------------
// EmptyState (default export)
// -----------------------------------------------------------
//
// `title` is the one-line headline, children the
// explanation (a sentence or two), `action` an optional
// button/link under it; `compact` tightens the padding for
// table cells and small panels.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function EmptyState({ icon: Icon = InboxOutlinedIcon, title, children, action, compact = false, tone = 'neutral' }) {

  const iconClasses = tone === 'pending'
    ? 'bg-[rgba(var(--mui-palette-primary-mainChannel)/0.08)] text-primary'
    : 'bg-gray-100 text-gray-400';

  return (
    <div className={`w-full flex flex-col items-center justify-center text-center ${compact ? 'py-6 px-4' : 'py-10 px-6'}`}>
      <div className={`rounded-full flex items-center justify-center mb-3 ${compact ? 'p-2.5' : 'p-3.5'} ${iconClasses}`}>
        <Icon sx={{ fontSize: compact ? 24 : 30 }} />
      </div>

      {title && <div className="text-[15px] font-semibold text-gray-700">{title}</div>}
      {children && <div className="mt-1 max-w-[560px] text-sm text-gray-500 leading-relaxed">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
