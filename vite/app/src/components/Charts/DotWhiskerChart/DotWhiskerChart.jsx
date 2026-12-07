// -----------------------------------------------------------
//  [*] Charts — DotWhiskerChart
//
//  Estimates with their confidence intervals, one per
//  category: a dot for the point estimate, a whisker for the
//  CI, and a reference line where "no effect" sits (slope 1,
//  bias 0). The honest form for research numbers whose value
//  is NOT a magnitude from zero — a bar from 0 to a slope of
//  1.04 would shout a difference of 1.04 where the story is
//  the 0.04.
//
//  Orientation:
//    horizontal — categories down the y-axis (default; long
//                 labels like categories or horizons)
//    vertical   — categories along the x-axis (many short
//                 labels like price bins)
//
//  Each data row carries a label and a value, optionally its
//  lo / hi bounds and its count n; the tooltip shows the
//  value with the bounds after it and n as its last line,
//  and a row without lo / hi gets a dot only. One series,
//  one hue (the title names it).
//  `domain` / `ticks` fix the value axis (a rate ends at
//  exactly 100 %); `categoryInterval` 'preserveStartEnd'
//  thins crowded category labels on narrow cards.
//
//  Split into (root component last):
//
//    prepareRows     — adds the __err offsets for ErrorBar
//    DotWhiskerChart — the chart (default export)
//
//  Used by:
//    - HorizonScores, YesBias, ReliabilitySection (the gap
//      view) — the calibration edge page
//    - ValidationSection, FairValueSection, RuleSection,
//      BiasSection — the crypto up/down edge page
//    - FreshnessSection, ForecastSection, FlowSection,
//      BacktestSection, RobustnessSection — the signals edge
//      page
//    - PersistenceSection — the smart-money edge page (next-
//      quarter ROI)
//    - InsiderSection — the traders edge page (win rate over
//      price)
// -----------------------------------------------------------

import { useMemo } from 'react';
import { ResponsiveContainer, ComposedChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine, ErrorBar } from 'recharts';

import { AXIS_TICK, CHART_CHROME, seriesColor } from '@/components/Charts/chartTheme';
import ChartTooltip from '@/components/Charts/ChartTooltip/ChartTooltip';
import { formatNumber } from '@/utils/format';







// -----------------------------------------------------------
// prepareRows
// -----------------------------------------------------------
//
// ErrorBar wants offsets relative to the value; the rows
// carry absolute lo / hi — converted into __err.
//
// Used by:
//   - DotWhiskerChart (below)
// -----------------------------------------------------------

function prepareRows(data) {
  return (data ?? []).map((row) => {
    const known = [row.value, row.lo, row.hi].every((v) => v !== null && v !== undefined && Number.isFinite(Number(v)));
    return known ? { ...row, __err: [row.value - row.lo, row.hi - row.value] } : row;
  });
}







// -----------------------------------------------------------
// DotWhiskerChart (default export)
// -----------------------------------------------------------
//
// Takes the rows as `data`, the series `name` the tooltip
// shows, a `valueFormat` for the axis ticks and the tooltip,
// and an optional `reference` — the value of the "no
// effect" line and, if wanted, its label. `orientation`,
// `domain`, `ticks` and `categoryInterval` work as the file
// header says; `colorIndex` picks the series hue and
// `labelWidth` the room for category labels in the
// horizontal layout. Fills its parent's height (ChartCard's
// frame).
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function DotWhiskerChart({
  data,
  name,
  valueFormat,
  orientation = 'horizontal',
  reference,
  domain,
  ticks,
  colorIndex = 0,
  labelWidth = 170,
  categoryInterval = 0,
}) {

  const rows = useMemo(() => prepareRows(data), [data]);
  const color = seriesColor(colorIndex);
  const horizontal = orientation === 'horizontal';
  const format = valueFormat ?? ((value) => value);


  const valueAxis = {
    type: 'number',
    domain: domain ?? ['auto', 'auto'],
    ticks,
    tickFormatter: valueFormat,
    tick: AXIS_TICK,
    tickLine: false,
  };
  // Padding keeps the first / last category off the plot
  // edge (its whisker and label clear of the value axis)
  const categoryAxis = {
    type: 'category',
    dataKey: 'label',
    tick: AXIS_TICK,
    tickLine: false,
    interval: categoryInterval,
    padding: horizontal ? { top: 12, bottom: 12 } : { left: 28, right: 28 },
  };

  const rangeOf = (entry) => {
    const { lo, hi } = entry.payload ?? {};
    if (lo === null || lo === undefined || hi === null || hi === undefined) return null;
    return `(${format(lo)} – ${format(hi)})`;
  };
  const footer = (payload) => {
    const n = payload?.[0]?.payload?.n;
    return n ? `n = ${formatNumber(n)}` : null;
  };


  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={rows} layout={horizontal ? 'vertical' : 'horizontal'} margin={{ top: 14, right: 18, bottom: 0, left: 0 }}>
        <CartesianGrid horizontal={!horizontal} vertical={horizontal} stroke={CHART_CHROME.grid} />

        {horizontal ? (
          <>
            <XAxis {...valueAxis} axisLine={false} />
            <YAxis {...categoryAxis} width={labelWidth} axisLine={{ stroke: CHART_CHROME.axis }} />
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
          content={<ChartTooltip valueFormatter={(value) => format(value)} rangeOf={rangeOf} footer={footer} />}
        />

        {reference && (
          <ReferenceLine
            {...(horizontal ? { x: reference.value } : { y: reference.value })}
            stroke={CHART_CHROME.reference}
            strokeWidth={1}
            label={reference.label ? { value: reference.label, position: horizontal ? 'top' : 'insideTopRight', fill: CHART_CHROME.tick, fontSize: 11 } : undefined}
          />
        )}

        <Line
          dataKey="value"
          name={name}
          stroke="none"
          legendType="none"
          isAnimationActive={false}
          dot={{ r: 4.5, fill: color, stroke: CHART_CHROME.surface, strokeWidth: 2 }}
          activeDot={{ r: 6, fill: color, stroke: CHART_CHROME.surface, strokeWidth: 2 }}
        >
          <ErrorBar dataKey="__err" direction={horizontal ? 'x' : 'y'} width={6} strokeWidth={1.75} stroke={color} />
        </Line>
      </ComposedChart>
    </ResponsiveContainer>
  );
}
