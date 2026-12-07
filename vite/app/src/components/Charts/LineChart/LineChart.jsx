// -----------------------------------------------------------
//  [*] Charts — LineChart
//
//  Trend over an ordered x (time, quarter, hour, lag): one
//  or more 2 px lines, each with an optional confidence BAND
//  (the series hue as a 12 % wash between its lo / hi
//  fields), an optional horizontal reference line (0, 0.5,
//  a benchmark) and — for a single series — an optional soft
//  area fill. One y-axis only: two measures of different
//  scale belong in two charts.
//
//  Interaction: a hairline crosshair snaps to the nearest x
//  and ONE tooltip lists every series there (value first,
//  then its band range when both bounds are known). Two or
//  more series get the legend row; a single series is named
//  by the ChartCard title.
//
//  Props:
//    data       rows (objects), in x order
//    xKey       the x field; xType 'category' (default) or
//               'number'; xFormat formats ticks + tooltip title;
//               xDomain, a min and a max, for a number axis
//               (default: the data's extent)
//    series     one entry per line: its key and name, and
//               optionally colorIndex, band (the names of its
//               lo / hi fields), dots and dashed — colorIndex
//               pins the entity's slot (default: its position
//               in the list); dots overrides the chart-wide
//               flag for one series; dashed draws a MODEL
//               curve (a formula, not data) with a 5-4 dash
//    yFormat    tick + value formatter; yDomain, a min and a
//               max; yTicks the exact y ticks (recharts' own
//               picks for a fixed domain can be odd)
//    reference  a y value and its label — a solid grey
//               hairline
//    referenceX an x value and its label — a vertical one (an
//               event at t = 0)
//    area       when set, a soft fill under a single series
//    curve      'monotone' (default, dense series) or 'linear'
//               — sparse estimates (quarters) must not be
//               smoothed into curves that overshoot the data
//    dots       when set, an 8 px marker on every point
//               (sparse series, so each estimate is visible)
//
//  Split into (root component last):
//
//    prepareRows — adds the __band_* / __area helper fields
//    LineChart   — the chart (default export)
//
//  Used by:
//    - CalibrationTrend — slope per quarter
//    - StrategyVerdict — the equity curves
//    - LatencySection — absorption after a fair-value jump
//    - FairValueSection — the calibration gap view
//    - BiasSection — "Up" frequency by hour / weekday
//    - FeesSection — the fee-regime timeline and the fee by
//      price (the model curves dashed)
//    - CoverageSection — markets and maker volume per month
//    - IdentifySection — the census of market creators
//    - FlowSection, DecaySection, BacktestSection (signals) —
//      y − p by price, the remaining edge, the equity curves
//    - UpdownWindow — FV_cal vs the market price, and the
//      Binance price
//    - CryptoUpDown — placeholder card
//    - EfficiencyMonitor — absorption and mispriced shares by
//      day
// -----------------------------------------------------------

import { useMemo } from 'react';
import { ResponsiveContainer, ComposedChart, Line, Area, XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine } from 'recharts';

import { AXIS_TICK, CHART_CHROME, seriesColor } from '@/components/Charts/chartTheme';
import ChartLegend from '@/components/Charts/ChartLegend/ChartLegend';
import ChartTooltip from '@/components/Charts/ChartTooltip/ChartTooltip';







// -----------------------------------------------------------
// prepareRows
// -----------------------------------------------------------
//
// Copies the rows with the helper fields recharts needs: a
// lo / hi pair per banded series (a range Area) and the
// __area mirror of a single filled series. The "__" prefix
// keeps them out of the tooltip.
//
// Used by:
//   - LineChart (below)
// -----------------------------------------------------------

function prepareRows(data, series, area) {
  return (data ?? []).map((row) => {
    const out = { ...row };
    for (const s of series) {
      if (s.band) out[`__band_${s.key}`] = [row[s.band.lo], row[s.band.hi]];
    }
    if (area && series.length === 1) out.__area = row[series[0].key];
    return out;
  });
}







// -----------------------------------------------------------
// LineChart (default export)
// -----------------------------------------------------------
//
// Fills its parent's height (ChartCard's frame): the legend
// row, then the plot in the remaining space.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function LineChart({ data, xKey, xType = 'category', xFormat, xDomain, series, yFormat, yDomain, yTicks, reference, referenceX, area = false, curve = 'monotone', dots = false }) {

  const rows = useMemo(() => prepareRows(data, series, area), [data, series, area]);
  const colorOf = (s, index) => seriesColor(s.colorIndex ?? index);

  const legend = series.length > 1
    ? series.map((s, index) => ({ label: s.name, color: colorOf(s, index), kind: s.dashed ? 'dashed' : 'line' }))
    : null;


  // "lo – hi" after a value whose series carries a band — left
  // out unless both bounds are known
  const rangeOf = (entry) => {
    const band = entry.payload?.[`__band_${entry.dataKey}`];
    if (!band || band.some((bound) => bound === null || bound === undefined)) return null;
    const format = yFormat ?? ((v) => v);
    return `(${format(band[0])} – ${format(band[1])})`;
  };


  return (
    <div className="h-full flex flex-col gap-2">
      {legend && <ChartLegend items={legend} />}

      <div className="flex-1 min-h-0">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 8, right: 14, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={CHART_CHROME.grid} />
            <XAxis
              dataKey={xKey}
              type={xType}
              domain={xType === 'number' ? (xDomain ?? ['dataMin', 'dataMax']) : undefined}
              tickFormatter={xFormat}
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={{ stroke: CHART_CHROME.axis }}
              minTickGap={28}
            />
            <YAxis
              tickFormatter={yFormat}
              tick={AXIS_TICK}
              tickLine={false}
              axisLine={false}
              width={58}
              domain={yDomain ?? ['auto', 'auto']}
              ticks={yTicks}
            />
            <Tooltip
              isAnimationActive={false}
              cursor={{ stroke: CHART_CHROME.crosshair, strokeWidth: 1 }}
              content={<ChartTooltip labelFormatter={xFormat ? (label) => xFormat(label) : undefined} valueFormatter={yFormat ? (value) => yFormat(value) : undefined} rangeOf={rangeOf} />}
            />

            {reference && (
              <ReferenceLine
                y={reference.y}
                stroke={CHART_CHROME.reference}
                strokeWidth={1}
                label={reference.label ? { value: reference.label, position: 'insideTopRight', fill: CHART_CHROME.tick, fontSize: 11 } : undefined}
              />
            )}

            {referenceX && (
              <ReferenceLine
                x={referenceX.x}
                stroke={CHART_CHROME.reference}
                strokeWidth={1}
                label={referenceX.label ? { value: referenceX.label, position: 'insideTopLeft', fill: CHART_CHROME.tick, fontSize: 11 } : undefined}
              />
            )}

            {series.map((s, index) => s.band && (
              <Area
                key={`__band_${s.key}`}
                dataKey={`__band_${s.key}`}
                stroke="none"
                fill={colorOf(s, index)}
                fillOpacity={0.12}
                isAnimationActive={false}
                activeDot={false}
                legendType="none"
              />
            ))}

            {area && series.length === 1 && (
              <Area dataKey="__area" stroke="none" fill={colorOf(series[0], 0)} fillOpacity={0.1} isAnimationActive={false} activeDot={false} legendType="none" />
            )}

            {series.map((s, index) => (
              <Line
                key={s.key}
                type={curve}
                dataKey={s.key}
                name={s.name}
                stroke={colorOf(s, index)}
                strokeWidth={2}
                strokeDasharray={s.dashed ? '5 4' : undefined}
                strokeLinecap="round"
                strokeLinejoin="round"
                dot={(s.dots ?? dots) ? { r: 4, fill: colorOf(s, index), stroke: CHART_CHROME.surface, strokeWidth: 2 } : false}
                activeDot={{ r: 4, stroke: CHART_CHROME.surface, strokeWidth: 2 }}
                isAnimationActive={false}
                connectNulls
              />
            ))}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
