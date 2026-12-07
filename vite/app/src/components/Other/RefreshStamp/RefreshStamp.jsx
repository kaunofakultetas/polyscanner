// -----------------------------------------------------------
//  [*] Other — RefreshStamp
//
//  The small grey note of an auto-refreshing page —
//  "Updated" with the local time of the last answer, and
//  "every …" with the poll interval in seconds — with a softly
//  pulsing dot while the page polls, so a reader knows the
//  numbers are live and how old they are. Before the first
//  answer it says "Loading…".
//
//  Used by:
//    - Overview, System, UpdownWindow — in their PageTitle
//      row
//    - LiveDeviations, ScannerSection, LiveWindows — in their
//      panel header
// -----------------------------------------------------------

import { formatDateTime } from '@/utils/timestamps';







// -----------------------------------------------------------
// RefreshStamp (default export)
// -----------------------------------------------------------
//
// `updatedAt` is useFetchData's Date of the last good answer,
// `every` the poll interval in seconds.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function RefreshStamp({ updatedAt, every }) {

  const time = updatedAt ? formatDateTime(updatedAt, { seconds: true }).slice(11) : null;

  return (
    <span className="inline-flex items-center gap-2 text-xs text-gray-500 tabular-nums">
      <span className="relative flex w-2 h-2">
        <span className="absolute inline-flex h-full w-full rounded-full bg-good opacity-50 animate-ping" />
        <span className="relative inline-flex w-2 h-2 rounded-full bg-good" />
      </span>
      {time ? `Updated ${time}` : 'Loading…'}
      {every && <span className="text-gray-400">· every {every} s</span>}
    </span>
  );
}
