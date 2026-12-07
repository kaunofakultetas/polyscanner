// -----------------------------------------------------------
//  [*] Other — StaleChip
//
//  How stale a market's price is — the age of its last fill
//  in research/signals' freshness buckets, as a StatusChip:
//
//    <=5m    info    "Active · ≤ 5 min"
//    5m-1h   neutral "5 min – 1 h"
//    1h-24h  neutral "1–24 h"
//    >24h    warn    "Stale price · > 24 h"
//
//  The bucket matters for reading smart-money flow: the study
//  found the flow informative almost only where the price is
//  stale (> 24 h) and worthless where the market is actively
//  trading — the tooltip says so. A null bucket (no fills
//  yet) renders "—".
//
//  Used by:
//    - MarketSmartMoney — next to the panel's note
//    - ScannerSection (Signals) — the scanner rows
// -----------------------------------------------------------

import AccessTimeRoundedIcon from '@mui/icons-material/AccessTimeRounded';
import BoltRoundedIcon from '@mui/icons-material/BoltRounded';
import HistoryToggleOffRoundedIcon from '@mui/icons-material/HistoryToggleOffRounded';

import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { EMPTY } from '@/utils/format';


// Per bucket: chip tone, label and icon
const BUCKETS = {
  '<=5m': { tone: 'info', label: 'Active · ≤ 5 min', icon: BoltRoundedIcon },
  '5m-1h': { tone: 'neutral', label: '5 min – 1 h', icon: AccessTimeRoundedIcon },
  '1h-24h': { tone: 'neutral', label: '1–24 h', icon: AccessTimeRoundedIcon },
  '>24h': { tone: 'warn', label: 'Stale price · > 24 h', icon: HistoryToggleOffRoundedIcon },
};

// The tooltip every chip carries
const HINT = 'Time since the last trade. In the study, smart-money flow carries information almost only when the price is stale (> 24 h); in an active market the price already has it.';







// -----------------------------------------------------------
// StaleChip (default export)
// -----------------------------------------------------------
//
// `bucket` = the API's stale_bucket; `size` as StatusChip.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function StaleChip({ bucket, size = 'small' }) {

  const config = BUCKETS[bucket];
  if (!config) return <span className="text-gray-400">{EMPTY}</span>;
  return <StatusChip tone={config.tone} label={config.label} icon={config.icon} size={size} title={HINT} />;
}
