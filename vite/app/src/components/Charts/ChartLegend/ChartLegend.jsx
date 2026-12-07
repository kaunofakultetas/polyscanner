// -----------------------------------------------------------
//  [*] Charts — ChartLegend
//
//  The HTML legend row above a chart: one key per series —
//  a short line for line series (dashed for a model curve),
//  a rounded square for bars /
//  areas, a dot for scatter points, a hollow square for the
//  up-candle outline — followed by the label in text ink
//  (never in the series color: a light hue is illegible as
//  text). Present whenever a chart shows two or more series;
//  a single series is named by the chart title instead.
//
//  Used by:
//    - LineChart, BarChart, CalibrationChart, CandleChart —
//      the legend row above their plot
// -----------------------------------------------------------







// -----------------------------------------------------------
// LegendKey
// -----------------------------------------------------------
//
// The small swatch mirroring the mark: line, dashed line,
// rect, dot or hollow.
//
// Used by:
//   - ChartLegend (below)
// -----------------------------------------------------------

function LegendKey({ kind, color }) {

  if (kind === 'line') {
    return <span className="inline-block w-4 h-[2px] rounded-full" style={{ backgroundColor: color }} />;
  }
  if (kind === 'dashed') {
    return <span className="inline-block w-4 border-t-2 border-dashed" style={{ borderColor: color }} />;
  }
  if (kind === 'dot') {
    return <span className="inline-block w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />;
  }
  if (kind === 'hollow') {
    return <span className="inline-block w-2.5 h-3 rounded-[2px] border-2 bg-white" style={{ borderColor: color }} />;
  }
  return <span className="inline-block w-2.5 h-3 rounded-[2px]" style={{ backgroundColor: color }} />;
}







// -----------------------------------------------------------
// ChartLegend (default export)
// -----------------------------------------------------------
//
// Takes `items`, each with a label, a color and the kind of
// key it draws — line, dashed, rect, dot or hollow; the row
// wraps onto more lines on narrow cards.
//
// Used by:
//   - LineChart, BarChart, CalibrationChart, CandleChart
// -----------------------------------------------------------

export default function ChartLegend({ items }) {

  if (!items?.length) return null;

  return (
    <ul className="m-0 p-0 list-none flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-gray-600">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <LegendKey kind={item.kind} color={item.color} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}
