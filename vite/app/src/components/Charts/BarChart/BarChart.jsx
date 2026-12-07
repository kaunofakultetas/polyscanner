// -----------------------------------------------------------
//  [*] Charts — BarChart
//
//  Magnitude per category — columns (default) or horizontal
//  bars for long / many labels — in the house mark specs:
//  bars at most 24 px thick (the band's leftover stays air),
//  a 4 px rounded DATA end and a square baseline end (also
//  for negative values: recharts keeps the rect origin at
//  the value end, so one radius spec fits both signs), all
//  growing from one baseline — zero, which the value axis
//  therefore always includes (recharts' 'auto' alone would
//  start a chart of 2–9 % values at 2 %).
//
//  Color modes:
//    - series        one color per series (legend when ≥ 2);
//                    a single series is one hue for every
//                    bar — never a ramp over nominal labels
//    - diverging     one series, colored by sign (positive
//                    blue, negative red) — PnL, biases
//    - highlight     emphasis: bars the highlight predicate
//                    accepts in the accent, the rest grey
//
//  Optional error bars — per series, whose `errors` names
//  the row fields of its absolute lo / hi bounds (the
//  chart's own `errors` is the shorthand for a single
//  series) — a reference line (`reference`, a value and an
//  optional label) and `categoryInterval` to thin crowded
//  category ticks ('preserveStartEnd'). A given `valueDomain`
//  is a hard clamp: marks and whiskers beyond it are clipped
//  at the plot edge (a return below −100 % is impossible, a
//  CI reaching there must not squash the chart). The tooltip
//  prints each value's CI when the series has one.
//
//  Hover: each bar is its own target — the whole category
//  band lights up (cursor) and the tooltip shows the value,
//  keyed in the color its bar is drawn in.
//
//  Split into (root component last):
//
//    prepareRows — adds the __err_<key> offsets for ErrorBar
//    zeroDomain  — the value-axis domain anchored at zero
//    barFill     — the fill of one bar under the color mode
//    BarChart    — the chart (default export)
//
//  Used by:
//    - Leaderboard — the top-10 bars (diverging for PnL /
//      ROI, single hue for volume / skill)
//    - LongshotReturns — return per price bin, two series
//      with CIs
//    - LatencySection, RuleSection — returns per delay /
//      month, 5m and 15m with CIs
//    - WalletsSection — PnL by volume rank (diverging),
//      concentration, maker vs taker
//    - FreshnessSection, SkillSection (signals) — the key
//      freshness chart, future ROI per tier
//    - FundingSection, LuckSection (skill) — PnL by tier with
//      CIs, real vs luck, IC by sample
//    - ArchetypeSection, MarkoutSection (traders) — PnL per
//      archetype with CIs, markouts
//    - Signals, SmartMoney, TraderTaxonomy — placeholder
//      cards
//    - EfficiencyMonitor — pick-off return per day
//      (diverging)
// -----------------------------------------------------------

import { useMemo } from 'react';
import { ResponsiveContainer, BarChart as RechartsBarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine, ErrorBar, Cell } from 'recharts';

import { AXIS_TICK, CHART_CHROME, DEEMPHASIS, DIVERGING, seriesColor } from '@/components/Charts/chartTheme';
import ChartLegend from '@/components/Charts/ChartLegend/ChartLegend';
import ChartTooltip from '@/components/Charts/ChartTooltip/ChartTooltip';


// The mark spec: a bar never thicker than this, whatever the
// band width
const MAX_BAR_SIZE = 24;







// -----------------------------------------------------------
// prepareRows
// -----------------------------------------------------------
//
// ErrorBar wants offsets RELATIVE to the value (below and
// above); the API publishes absolute lo / hi bounds — this
// converts them into one __err_<key> helper field per series
// that carries `errors` (the chart-level `errors` prop is
// the single-series shorthand for the same thing).
//
// Used by:
//   - BarChart (below)
// -----------------------------------------------------------

function prepareRows(data, series) {

  const withErrors = series.filter((s) => s.errors);
  if (!withErrors.length) return data ?? [];

  return (data ?? []).map((row) => {
    const out = { ...row };
    for (const s of withErrors) {
      const value = row[s.key];
      const lo = row[s.errors.lo];
      const hi = row[s.errors.hi];
      if ([value, lo, hi].some((v) => v === null || v === undefined)) continue;
      out[`__err_${s.key}`] = [value - lo, hi - value];
    }
    return out;
  });
}







// -----------------------------------------------------------
// zeroDomain
// -----------------------------------------------------------
//
// A domain that starts at zero when every value (and CI
// bound) is ≥ 0, ends at zero when every one is ≤ 0, and is
// 'auto' at both ends otherwise — the data then spans zero
// anyway. The 'auto' end keeps recharts' nice rounded ticks.
//
// Used by:
//   - BarChart (below) — the default value-axis domain
// -----------------------------------------------------------

function zeroDomain(rows, series) {

  const values = rows
    .flatMap((row) => series.flatMap((s) => [row[s.key], s.errors ? row[s.errors.lo] : null, s.errors ? row[s.errors.hi] : null]))
    .filter((value) => value !== null && value !== undefined && Number.isFinite(Number(value)))
    .map(Number);

  if (values.every((value) => value >= 0)) return [0, 'auto'];
  if (values.every((value) => value <= 0)) return ['auto', 0];
  return ['auto', 'auto'];
}







// -----------------------------------------------------------
// barFill
// -----------------------------------------------------------
//
// The fill of one bar of a single-series chart: sign colors
// when diverging, accent / grey when highlighting, else the
// series' own slot.
//
// Used by:
//   - BarChart (below) — the fill of each per-bar Cell, and
//     the key of the bar's tooltip row
// -----------------------------------------------------------

function barFill(row, value, { diverging, highlight, base }) {

  if (diverging) return value < 0 ? DIVERGING.negative : DIVERGING.positive;
  if (highlight) return highlight(row) ? base : DEEMPHASIS;
  return base;
}







// -----------------------------------------------------------
// BarChart (default export)
// -----------------------------------------------------------
//
// Takes the rows as `data`, the row field that names each
// category as `categoryKey`, and `series` — each with the
// field it plots (key), its legend name, an optional
// colorIndex and optional errors. Columns unless
// `orientation` says horizontal; `valueFormat` and
// `categoryFormat` shape the ticks and the tooltip;
// `diverging`, `highlight`, `errors`, `reference`,
// `valueDomain` and `categoryInterval` work as the file
// header says (a diverging chart without a reference still
// gets a line at zero), and `categoryWidth` is the room for
// category labels in the horizontal layout. Fills its
// parent's height (ChartCard's frame).
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function BarChart({
  data,
  categoryKey,
  series,
  orientation = 'vertical',
  valueFormat,
  categoryFormat,
  valueDomain,
  diverging = false,
  highlight,
  errors,
  reference,
  categoryWidth = 110,
  categoryInterval = 0,
}) {

  // The single-series `errors` shorthand becomes that series' own
  const allSeries = useMemo(
    () => (errors && series.length === 1 ? [{ ...series[0], errors }] : series),
    [series, errors],
  );
  const rows = useMemo(() => prepareRows(data, allSeries), [data, allSeries]);
  const domain = useMemo(() => valueDomain ?? zeroDomain(data ?? [], allSeries), [valueDomain, data, allSeries]);
  const horizontal = orientation === 'horizontal';
  const single = series.length === 1;
  // One series that diverges or highlights is colored bar by
  // bar (its Cells) instead of in the series' one hue
  const perBar = single && Boolean(diverging || highlight);

  const legend = series.length > 1
    ? series.map((s, index) => ({ label: s.name, color: seriesColor(s.colorIndex ?? index), kind: 'rect' }))
    : null;


  // "(lo – hi)" after a value whose series carries errors
  const rangeOf = (entry) => {
    const s = allSeries.find((candidate) => candidate.key === entry.dataKey);
    if (!s?.errors) return null;
    const lo = entry.payload?.[s.errors.lo];
    const hi = entry.payload?.[s.errors.hi];
    if (lo === null || lo === undefined || hi === null || hi === undefined) return null;
    const format = valueFormat ?? ((value) => value);
    return `(${format(lo)} – ${format(hi)})`;
  };


  // The tooltip keys a bar's value in the color the bar is
  // drawn in — recharts hands every entry the series' fill,
  // which a bar colored on its own does not wear
  const colorOf = (entry) => barFill(entry.payload, entry.value, { diverging, highlight, base: seriesColor(allSeries[0].colorIndex ?? 0) });


  const valueAxis = {
    type: 'number',
    tickFormatter: valueFormat,
    tick: AXIS_TICK,
    tickLine: false,
    domain,
    allowDataOverflow: Boolean(valueDomain),
  };
  const categoryAxis = {
    type: 'category',
    dataKey: categoryKey,
    tickFormatter: categoryFormat,
    tick: AXIS_TICK,
    tickLine: false,
    interval: categoryInterval,
  };


  return (
    <div className="h-full flex flex-col gap-2">
      {legend && <ChartLegend items={legend} />}

      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <RechartsBarChart
            data={rows}
            layout={horizontal ? 'vertical' : 'horizontal'}
            margin={{ top: 8, right: 16, bottom: 0, left: 0 }}
            barGap={2}
          >
            <CartesianGrid horizontal={!horizontal} vertical={horizontal} stroke={CHART_CHROME.grid} />

            {horizontal ? (
              <>
                <XAxis {...valueAxis} axisLine={false} />
                <YAxis {...categoryAxis} width={categoryWidth} axisLine={{ stroke: CHART_CHROME.axis }} />
              </>
            ) : (
              <>
                <XAxis {...categoryAxis} axisLine={{ stroke: CHART_CHROME.axis }} />
                <YAxis {...valueAxis} axisLine={false} width={58} />
              </>
            )}

            <Tooltip
              isAnimationActive={false}
              cursor={{ fill: 'rgba(17, 24, 39, 0.04)' }}
              content={<ChartTooltip labelFormatter={categoryFormat ? (label) => categoryFormat(label) : undefined} valueFormatter={valueFormat ? (value) => valueFormat(value) : undefined} rangeOf={rangeOf} colorOf={perBar ? colorOf : undefined} />}
            />

            {(reference || diverging) && (
              <ReferenceLine
                {...(horizontal ? { x: reference?.value ?? 0 } : { y: reference?.value ?? 0 })}
                stroke={CHART_CHROME.axis}
                strokeWidth={1}
                label={reference?.label ? { value: reference.label, position: 'insideTopRight', fill: CHART_CHROME.tick, fontSize: 11 } : undefined}
              />
            )}

            {allSeries.map((s, index) => {
              const base = seriesColor(s.colorIndex ?? index);
              return (
                <Bar
                  key={s.key}
                  dataKey={s.key}
                  name={s.name}
                  fill={base}
                  maxBarSize={MAX_BAR_SIZE}
                  radius={horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0]}
                  isAnimationActive={false}
                >
                  {perBar && rows.map((row, rowIndex) => (
                    <Cell key={rowIndex} fill={barFill(row, row[s.key], { diverging, highlight, base })} />
                  ))}
                  {s.errors && (
                    <ErrorBar dataKey={`__err_${s.key}`} direction={horizontal ? 'x' : 'y'} width={5} strokeWidth={1.25} stroke={CHART_CHROME.textSecondary} />
                  )}
                </Bar>
              );
            })}
          </RechartsBarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
