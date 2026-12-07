// -----------------------------------------------------------
//  [*] Other — SignedValue
//
//  A signed result — PnL in dollars, ROI in percent, a bias
//  in probability points — in the delta convention: green
//  ink up, red ink down, grey for zero, and ALWAYS the
//  explicit sign ("+" or the true minus), so the direction
//  survives without color. The compact dollar value carries
//  the exact amount as a tooltip.
//
//  Used by:
//    - MarketHolders, WalletPositions, WalletProfile,
//      Leaderboard, WalletsSection, PersistenceSection,
//      ArchetypeSection — PnL and ROI cells and tiles
//    - MarketSmartMoney, ScannerSection — the smart-money
//      flows
//    - LiveDeviations, LiveWindows, UpdownWindow — the live
//      deviation / gap in pp
//    - EfficiencyMonitor — the pick-off return per $
// -----------------------------------------------------------

import { EMPTY, formatPercent, formatPp, formatSignedUsd, isMissing } from '@/utils/format';







// -----------------------------------------------------------
// SignedValue (default export)
// -----------------------------------------------------------
//
// Takes the `value` and how to read it: `format` is usd
// (dollars, the default), percent (a fraction such as an
// ROI) or pp (a probability difference). Dollars print
// compact with the exact amount as the tooltip, unless
// `compact` is turned off — then the full amount shows and
// there is no tooltip. A missing value is a grey EMPTY;
// `className` is added to the span.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function SignedValue({ value, format = 'usd', compact = true, className = '' }) {

  if (isMissing(value)) {
    return <span className={`text-gray-400 ${className}`}>{EMPTY}</span>;
  }


  const amount = Number(value);
  let text = formatSignedUsd(amount, { compact });
  if (format === 'percent') text = formatPercent(amount, { signed: true });
  if (format === 'pp') text = formatPp(amount, { signed: true });
  const exact = format === 'usd' && compact ? formatSignedUsd(amount, { compact: false }) : undefined;
  // Grey when the printed value rounds to zero (half a cent,
  // or half of the last printed percent digit)
  const zero = format === 'usd' ? Math.abs(amount) < 0.005 : Math.abs(amount) < 0.0005;
  const ink = zero ? 'text-gray-600' : amount > 0 ? 'text-good-ink' : 'text-bad-ink';

  return (
    <span title={exact} className={`font-semibold tabular-nums whitespace-nowrap ${ink} ${className}`}>
      {text}
    </span>
  );
}
