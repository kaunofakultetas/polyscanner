// -----------------------------------------------------------
//  [*] Charts — CalibrationChart
//
//  The reliability diagram: for binned forecasts, the market
//  price (x, the implied probability) against how often the
//  outcome actually happened (y), on a square 0–100 % grid
//  with the diagonal of perfect calibration as the solid
//  grey reference. Points above the diagonal = the outcome
//  happened MORE often than priced (under-priced), below =
//  over-priced — the favorite–longshot bias reads straight
//  off it.
//
//  Each series is one forecaster / subset (the market
//  against a model, or two horizons): points sized by the
//  bin's sample `n` (a bin without one drawn as a bin of
//  one), joined by a thin line, with optional vertical CI
//  whiskers (`lo` / `hi`, drawn only where both bounds are
//  known — half an interval is no interval). Any two points
//  can sit side by side, so the palette's all-pairs rule
//  applies: AT MOST THREE series (further ones would repeat
//  colors under color-blindness) — fold or facet beyond
//  that.
//
//  A point carries p (the priced probability) and y (the
//  realized frequency), optionally n and the lo / hi bounds
//  of y; p, y and the bounds are fractions 0..1.
//
//  Split into (root component last):
//
//    MAX_SERIES          — the all-pairs series cap
//    TICKS               — the shared 0–100 % axis ticks
//    percentTick         — an axis tick as a whole percentage
//    hasInterval         — whether a point's CI is known
//    CalibrationTooltip  — the point readout
//    CalibrationChart    — the chart (default export)
//
//  Used by:
//    - ReliabilitySection — the reliability diagram
//    - FairValueSection — market vs fair value per 5 % bin
//    - Calibration, CryptoUpDown — placeholder cards
// -----------------------------------------------------------

import { ResponsiveContainer, ScatterChart, Scatter, XAxis, YAxis, ZAxis, CartesianGrid, Tooltip, ReferenceLine, ErrorBar } from 'recharts';

import { AXIS_TICK, CHART_CHROME, seriesColor } from '@/components/Charts/chartTheme';
import ChartLegend from '@/components/Charts/ChartLegend/ChartLegend';
import { formatNumber, formatPercent } from '@/utils/format';


// All-pairs forms carry three categorical series at most
// (the first three slots validate all-pairs)
const MAX_SERIES = 3;

// 0 – 100 % in 20-point steps on both axes
const TICKS = [0, 0.2, 0.4, 0.6, 0.8, 1];







// -----------------------------------------------------------
// percentTick
// -----------------------------------------------------------
//
// Axis tick label: a fraction as a whole percentage.
//
// Used by:
//   - CalibrationChart (below) — both axes
// -----------------------------------------------------------

function percentTick(value) {
  return formatPercent(value, { digits: 0 });
}







// -----------------------------------------------------------
// hasInterval
// -----------------------------------------------------------
//
// Whether a point carries both bounds of its CI. A table may
// leave one of them empty; with only one known, the tooltip
// would print a dash for the other and the whisker would
// reach to an offset computed from nothing, so such a point
// is drawn without its interval.
//
// Used by:
//   - CalibrationTooltip, CalibrationChart (below)
// -----------------------------------------------------------

function hasInterval(point) {
  return point.lo !== undefined && point.lo !== null && point.hi !== undefined && point.hi !== null;
}







// -----------------------------------------------------------
// CalibrationTooltip
// -----------------------------------------------------------
//
// The hovered point: its series, the priced probability, the
// realized frequency (with its CI when known) and the bin's
// sample size when it has one — values first, labels after.
//
// Used by:
//   - CalibrationChart (below) — its recharts Tooltip content
// -----------------------------------------------------------

function CalibrationTooltip({ active, payload }) {

  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  const color = payload[0].color ?? payload[0].payload?.fill;

  return (
    <div className="rounded-lg border border-gray-200 bg-white/95 px-3 py-2 text-xs shadow-[0_4px_16px_rgba(0,0,0,0.12)]">
      <div className="mb-1 flex items-center gap-2 font-semibold text-gray-700">
        <span className="inline-block w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
        {point.__series}
      </div>
      <div className="tabular-nums"><b className="text-gray-900">{formatPercent(point.p)}</b> <span className="text-gray-500">market price</span></div>
      <div className="tabular-nums">
        <b className="text-gray-900">{formatPercent(point.y)}</b>{' '}
        {hasInterval(point) && <span className="text-gray-500">({formatPercent(point.lo)} – {formatPercent(point.hi)}) </span>}
        <span className="text-gray-500">realized frequency</span>
      </div>
      {point.n !== undefined && point.n !== null && <div className="mt-1 text-gray-500 tabular-nums">n = {formatNumber(point.n)}</div>}
    </div>
  );
}







// -----------------------------------------------------------
// CalibrationChart (default export)
// -----------------------------------------------------------
//
// Takes `series` — each with a name, its points and an
// optional colorIndex — and draws the first MAX_SERIES of
// them, with a legend once there are two or more; `xLabel`
// and `yLabel` replace the default axis titles. Fills
// its parent's height; the plot keeps the full width (a
// strict square would waste most of a wide card).
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function CalibrationChart({ series, xLabel = 'Market price (forecast)', yLabel = 'Realized frequency' }) {

  const shown = (series ?? []).slice(0, MAX_SERIES);
  const legend = shown.length > 1
    ? shown.map((s, index) => ({ label: s.name, color: seriesColor(s.colorIndex ?? index), kind: 'dot' }))
    : null;


  return (
    <div className="h-full flex flex-col gap-2">
      {legend && <ChartLegend items={legend} />}

      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 8, right: 16, bottom: 18, left: 6 }}>
            <CartesianGrid stroke={CHART_CHROME.grid} />
            <XAxis
              type="number"
              dataKey="p"
              domain={[0, 1]}
              ticks={TICKS}
              tickFormatter={percentTick}
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={{ stroke: CHART_CHROME.axis }}
              label={{ value: xLabel, position: 'insideBottom', offset: -12, fill: CHART_CHROME.tick, fontSize: 12 }}
            />
            <YAxis
              type="number"
              dataKey="y"
              domain={[0, 1]}
              ticks={TICKS}
              tickFormatter={percentTick}
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={52}
              label={{ value: yLabel, angle: -90, position: 'insideLeft', offset: 4, fill: CHART_CHROME.tick, fontSize: 12, style: { textAnchor: 'middle' } }}
            />
            <ZAxis type="number" dataKey="__size" range={[40, 260]} />
            <Tooltip isAnimationActive={false} cursor={false} content={<CalibrationTooltip />} />

            <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke={CHART_CHROME.reference} strokeWidth={1} ifOverflow="hidden" />

            {shown.map((s, index) => {
              const color = seriesColor(s.colorIndex ?? index);
              const points = (s.points ?? []).map((point) => ({
                ...point,
                // The size the ZAxis reads: a bin without a
                // sample size is drawn as a bin of one, while
                // its own n stays missing — the tooltip then
                // names no sample
                __size: point.n ?? 1,
                __series: s.name,
                __err: hasInterval(point) ? [point.y - point.lo, point.hi - point.y] : undefined,
              }));
              return (
                <Scatter
                  key={s.name}
                  name={s.name}
                  data={points}
                  fill={color}
                  stroke={CHART_CHROME.surface}
                  strokeWidth={2}
                  line={{ stroke: color, strokeWidth: 1.5 }}
                  lineType="joint"
                  isAnimationActive={false}
                >
                  {points.some((point) => point.__err) && (
                    <ErrorBar dataKey="__err" direction="y" width={5} strokeWidth={1.25} stroke={color} />
                  )}
                </Scatter>
              );
            })}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
