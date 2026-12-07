// -----------------------------------------------------------
//  [*] Other — StatusChip
//
//  A small rounded state label: icon + text on a
//  soft tint of the fixed status scale (globals.css status
//  tokens). State is never color alone — the icon and the
//  word carry it too, so the chip reads in grayscale and
//  for color-blind viewers.
//
//  Tones:
//    good    — check    (healthy, done, ok)
//    warn    — warning  (lagging, degraded, needs a look)
//    bad     — error    (failed, stopped, down)
//    info    — info     (queued, running, facts)
//    neutral — dash     (disabled, skipped, unknown)
//
//  `icon` overrides the tone's icon (a spinner for
//  "running", an hourglass for "waiting"); `spin` rotates
//  it.
//
//  Used by:
//    - StatTile — the status corner of a tile
//    - StaleChip, SkillTierChip — price freshness and skill
//      tiers
//    - UpdownFlags, UpdownFeed — up/down window flags and the
//      Binance feed pills
//    - Overview, Markets, MarketDetail, WalletPositions
//    - EdgePage, EdgesHome, EdgesSummary, LiveDeviations,
//      UpdownWindow
//    - the System page panels (incl. UpdownHealthPanel)
//    - WalletProfile — the "Informuotas" chips
// -----------------------------------------------------------

import CheckCircleRoundedIcon from '@mui/icons-material/CheckCircleRounded';
import WarningAmberRoundedIcon from '@mui/icons-material/WarningAmberRounded';
import ErrorRoundedIcon from '@mui/icons-material/ErrorRounded';
import InfoRoundedIcon from '@mui/icons-material/InfoRounded';
import RemoveCircleOutlineRoundedIcon from '@mui/icons-material/RemoveCircleOutlineRounded';


// Per tone: default icon, chip classes (tint + ink text that
// clears 4.5:1) and the icon's own color
const TONES = {
  good: { icon: CheckCircleRoundedIcon, chip: 'bg-good-soft text-good-ink', iconColor: 'text-good' },
  warn: { icon: WarningAmberRoundedIcon, chip: 'bg-warn-soft text-warn-ink', iconColor: 'text-warn-ink' },
  bad: { icon: ErrorRoundedIcon, chip: 'bg-bad-soft text-bad-ink', iconColor: 'text-bad' },
  info: { icon: InfoRoundedIcon, chip: 'bg-info-soft text-info-ink', iconColor: 'text-info' },
  neutral: { icon: RemoveCircleOutlineRoundedIcon, chip: 'bg-gray-100 text-gray-600', iconColor: 'text-gray-400' },
};







// -----------------------------------------------------------
// StatusChip (default export)
// -----------------------------------------------------------
//
// `tone` + `label` are required; the small `size` is the
// tile and table size, the default fits panel headers.
// `title` becomes a native tooltip (e.g. the full error
// text).
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function StatusChip({ tone = 'neutral', label, icon, spin = false, size = 'medium', title }) {

  const config = TONES[tone] ?? TONES.neutral;
  const Icon = icon ?? config.icon;
  const small = size === 'small';

  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 rounded-full font-semibold whitespace-nowrap shrink-0 ${config.chip}
        ${small ? 'text-[11px] leading-4 pl-1 pr-2 py-0.5' : 'text-xs leading-4 pl-1.5 pr-2.5 py-1'}`}
    >
      <Icon sx={{ fontSize: small ? 14 : 16 }} className={`${config.iconColor} ${spin ? 'animate-spin' : ''}`} />
      {label}
    </span>
  );
}
