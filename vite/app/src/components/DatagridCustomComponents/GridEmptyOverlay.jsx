// -----------------------------------------------------------
//  [*] DataGrid custom components — GridEmptyOverlay
//
//  The DataGrid's "no rows" overlay replaced by an
//  EmptyState, so an empty grid says WHY it is empty — the
//  aggregates still bootstrapping, a filter matching
//  nothing — instead of the stock "No rows". The grid passes
//  whatever the page puts in slotProps.noRowsOverlay
//  (title, text, tone, icon) straight through.
//
//  Used by:
//    - Markets, WalletPositions, Leaderboard — as the
//      `noRowsOverlay` slot
// -----------------------------------------------------------

import EmptyState from '@/components/Other/EmptyState/EmptyState';







// -----------------------------------------------------------
// GridEmptyOverlay (default export)
// -----------------------------------------------------------
//
// Centered inside the grid's body area; compact, because the
// grids are often only a few rows high while empty.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function GridEmptyOverlay({ title, text, tone, icon }) {
  return (
    <div className="h-full flex items-center justify-center">
      <EmptyState compact title={title ?? 'No records'} tone={tone} icon={icon}>
        {text}
      </EmptyState>
    </div>
  );
}
