// -----------------------------------------------------------
//  [*] Other — UpdownFlags
//
//  The flags of a live crypto up/down window (upcoming,
//  ambiguous_start, stale_feed, no_open_price, no_sigma,
//  no_fills, perp_feed) as small StatusChips with their
//  label and a tooltip saying what the flag does
//  to the fair value (UPDOWN_FLAGS). An unknown flag is
//  shown raw in a neutral chip, so a new backend flag is
//  never hidden.
//
//  Used by:
//    - LiveWindows — the table's flags column
//    - UpdownWindow — the ambiguous-start chip in the heading
// -----------------------------------------------------------

import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { UPDOWN_FLAGS } from '@/utils/constants';
import { EMPTY } from '@/utils/format';







// -----------------------------------------------------------
// UpdownFlags (default export)
// -----------------------------------------------------------
//
// `flags` = the window's flags array; `size` as StatusChip;
// `empty` renders "—" for no flags instead of nothing.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function UpdownFlags({ flags, size = 'small', empty = false }) {

  if (!flags?.length) return empty ? <span className="text-gray-400">{EMPTY}</span> : null;

  return (
    <span className="inline-flex flex-wrap gap-1">
      {flags.map((flag) => {
        const config = UPDOWN_FLAGS[flag] ?? { tone: 'neutral', label: flag, hint: flag };
        return <StatusChip key={flag} tone={config.tone} label={config.label} size={size} title={config.hint} />;
      })}
    </span>
  );
}
