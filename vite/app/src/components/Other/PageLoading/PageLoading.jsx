// -----------------------------------------------------------
//  [*] Other — PageLoading
//
//  The standard "content is loading" filler: a centered
//  burgundy spinner (+ optional label) taking the place of a
//  page or panel while its FIRST answer is on the way.
//  Refreshes never show it — polled panels keep their data
//  on screen (see useFetchData).
//
//  Used by:
//    - MarketDetail, WalletDetail, EdgePage — the whole page
//      before the first answer
//    - ChartCard, FillsTable, the System and edges panels — a
//      panel's first load
// -----------------------------------------------------------

import CircularProgress from '@mui/material/CircularProgress';







// -----------------------------------------------------------
// PageLoading (default export)
// -----------------------------------------------------------
//
// A flex filler never shorter than `minHeight` (200 px by
// default), so a bare panel does not collapse around the
// spinner.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function PageLoading({ label, minHeight = 200 }) {
  return (
    <div className="flex-1 h-full flex flex-col items-center justify-center gap-3 p-5" style={{ minHeight }}>
      <CircularProgress size={32} />
      {label && <div className="text-sm text-gray-500">{label}</div>}
    </div>
  );
}
