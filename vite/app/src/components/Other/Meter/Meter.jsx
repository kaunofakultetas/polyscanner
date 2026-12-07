// -----------------------------------------------------------
//  [*] Other — Meter
//
//  A horizontal progress track: the fill is the burgundy
//  (or a status tone), the unfilled track a light tint of
//  the SAME color, so the state reads across the whole bar;
//  the percentage sits to the right in tabular figures.
//  Exposed to assistive tech as a progressbar.
//
//  Used by:
//    - BackfillProgress (Overview), StreamsPanel (System) —
//      the backfill blocks done / total
// -----------------------------------------------------------

import { formatPercent } from '@/utils/format';


// Fill + track per tone — the track is always the fill's own
// hue at low opacity
const TONES = {
  primary: { fill: 'bg-primary', track: 'bg-[rgba(var(--mui-palette-primary-mainChannel)/0.12)]' },
  good: { fill: 'bg-good', track: 'bg-good/15' },
  bad: { fill: 'bg-bad', track: 'bg-bad/15' },
};







// -----------------------------------------------------------
// Meter (default export)
// -----------------------------------------------------------
//
// `value` is a percentage 0..100 (clamped); null draws an
// empty track with "—". `label` overrides the printed value,
// a `label` of false hides it; `ariaLabel` names the bar.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function Meter({ value, tone = 'primary', label, ariaLabel, height = 8 }) {

  const known = value !== null && value !== undefined && Number.isFinite(Number(value));
  const percent = known ? Math.min(100, Math.max(0, Number(value))) : 0;
  const colors = TONES[tone] ?? TONES.primary;

  return (
    <div className="flex items-center gap-3 min-w-0">
      <div
        role="progressbar"
        aria-label={ariaLabel}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={known ? percent : undefined}
        className={`relative flex-1 min-w-0 rounded-full overflow-hidden ${colors.track}`}
        style={{ height }}
      >
        <div
          className={`absolute inset-y-0 left-0 rounded-full transition-[width] duration-700 ease-out ${colors.fill}`}
          style={{ width: `${percent}%` }}
        />
      </div>

      {label !== false && (
        <span className="shrink-0 min-w-[52px] text-right text-sm font-semibold tabular-nums text-gray-700">
          {label ?? (known ? formatPercent(percent / 100, { digits: percent < 10 ? 2 : 1 }) : '—')}
        </span>
      )}
    </div>
  );
}
