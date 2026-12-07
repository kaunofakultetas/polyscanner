// -----------------------------------------------------------
//  [*] Admin — StatTile
//
//  One headline number set as type — a key figure, the way
//  an annual report or an instrument's readout prints it,
//  not a KPI card: a thin ink rule on top, the label under
//  it, the number large in Archivo widened to 112 % with
//  tabular figures, and one grey line of context. No box, no
//  shadow, no icon — a row of tiles reads as one strip of
//  figures on whatever it sits on (the canvas or a panel).
//
//    label   — sentence case, no colon
//    value   — the number (already formatted by the caller)
//    sub     — one grey line of context under the value
//    visual  — an optional small drawing between the value
//              and the context line (the odds bar under a
//              market's last price)
//    status  — an optional StatusChip (its tone and label)
//              in the corner — state never rides on color
//              alone
//    to      — makes the whole tile a router link; its rule
//              and label turn burgundy under the pointer
//
//  `loading` shows a skeleton bar in place of the value, so
//  a grid of tiles keeps its shape while the first answer
//  is on the way. The caller's grid spaces the tiles (wide
//  column gaps let the rules read as separate figures).
//
//  Used by:
//    - PipelineTiles (Overview), MarketStats, WalletProfile
//    - System — the top figures strip
//    - Calibration, CryptoUpDown, Signals, SmartMoney,
//      TraderTaxonomy — the headline figures
//    - UpdownWindow — fair value, price, gap, move and
//      outcome
//    - EdgePage — the placeholder figures row
//    - EfficiencyMonitor — the latest day of the efficiency
//      monitor
// -----------------------------------------------------------

import { Link } from 'react-router-dom';
import Skeleton from '@mui/material/Skeleton';
import StatusChip from '@/components/Other/StatusChip/StatusChip';







// -----------------------------------------------------------
// StatTile (default export)
// -----------------------------------------------------------
//
// Fills its grid cell (h-full); `title` is a native tooltip
// on the value (e.g. the exact figure behind a compact
// amount).
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function StatTile({ label, value, sub, visual, status, title, to, loading = false, className = '' }) {

  const tile = (
    <div className={`h-full min-w-0 flex flex-col pt-3 border-t border-gray-800 ${to ? 'transition-colors group-hover:border-primary' : ''} ${className}`}>

      <div className="flex items-start justify-between gap-2 min-w-0 min-h-[22px]">
        {/* The label's own span sits in a wrapper span — the
            tile's DOM shape the tests read a tile by */}
        <span className="min-w-0 flex items-center">
          <span className={`truncate text-[13px] leading-[20px] font-medium text-gray-600 ${to ? 'transition-colors group-hover:text-primary' : ''}`}>{label}</span>
        </span>
        {status && !loading && <StatusChip tone={status.tone} label={status.label} icon={status.icon} spin={status.spin} size="small" title={status.title} />}
      </div>

      <div className="mt-1.5 figure text-[26px] leading-[1.1] text-gray-900 truncate" title={title}>
        {loading ? <Skeleton variant="text" width="55%" sx={{ fontSize: 26 }} /> : value}
        {/* Inside the value block: the drawing belongs to the
            number, and the context line stays the tile's
            third child */}
        {visual && !loading && <div className="mt-2.5 flex">{visual}</div>}
      </div>

      {sub && !loading && <div className="mt-1.5 text-[12.5px] leading-snug text-gray-500 break-words">{sub}</div>}
      {loading && <Skeleton variant="text" width="80%" sx={{ fontSize: 12 }} />}

    </div>
  );

  if (to) {
    return (
      <Link to={to} className="group no-underline block h-full min-w-0 rounded-sm">
        {tile}
      </Link>
    );
  }

  return tile;
}
