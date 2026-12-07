// -----------------------------------------------------------
//  [*] Other — UpdownFeed
//
//  The Binance reference feed of the live crypto up/down fair
//  value, one small pill per symbol (the feed is keyed by
//  symbol, each with asset, venue, last, lag_s, stale and
//  close): the asset, its last close when the answer carries
//  one, the lag of the newest 1 s bar and — when the feed is
//  stale (lag > 10 s) — a warn chip. HYPE is priced off the
//  USD-M perpetual (venue perp), which the pill notes.
//
//  Used by:
//    - LiveWindows — above the live table (with closes)
//    - UpdownHealthPanel (System) — the feed block
// -----------------------------------------------------------

import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { UPDOWN_ASSETS } from '@/utils/constants';
import { formatNumber } from '@/utils/format';
import { formatDateTime, formatDuration } from '@/utils/timestamps';


// Display order of the assets (the API keys by symbol)
const ORDER = UPDOWN_ASSETS.map((asset) => asset.label);







// -----------------------------------------------------------
// UpdownFeed (default export)
// -----------------------------------------------------------
//
// `feed` = the API's feed object; nothing renders without
// entries.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function UpdownFeed({ feed }) {

  const entries = Object.entries(feed ?? {})
    .sort(([, a], [, b]) => ORDER.indexOf(a.asset) - ORDER.indexOf(b.asset));
  if (!entries.length) return null;

  return (
    <ul className="m-0 p-0 list-none flex flex-wrap gap-2">
      {entries.map(([symbol, row]) => (
        <li
          key={symbol}
          title={`${symbol}${row.venue === 'perp' ? ' — USD-M perpetual (Binance has no HYPE spot pair)' : ''} · last 1 s price ${formatDateTime(row.last, { seconds: true })}`}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-[12px] tabular-nums ${row.stale ? 'border-warn/60 bg-warn-soft' : 'border-gray-200 bg-white'}`}
        >
          <span className="font-semibold text-gray-800">{row.asset}</span>
          {row.close !== undefined && row.close !== null && <span className="text-gray-700">{formatNumber(row.close, { digits: row.close < 10 ? 5 : 2 })}</span>}
          <span className="text-gray-500">{row.lag_s === null || row.lag_s === undefined ? '—' : formatDuration(row.lag_s)}</span>
          {row.venue === 'perp' && <span className="text-[10.5px] text-gray-500">perp</span>}
          {row.stale && <StatusChip tone="warn" label="Stale" size="small" />}
        </li>
      ))}
    </ul>
  );
}
