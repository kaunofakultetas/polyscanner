// -----------------------------------------------------------
//  [*] Charts — ChartTooltip
//
//  The shared recharts tooltip content: the x label on top,
//  then one row per series at that x — a short line key in
//  the series color (or in the mark's own, for a chart that
//  colors its marks one by one), the VALUE in strong ink
//  first and the series name after it in secondary grey (the
//  reader already knows the series and wants the number).
//
//  Helper series (the confidence bands, keyed "__band_*",
//  error-bar keys) never get a row of their own; their
//  bounds are printed next to the value instead when the
//  caller passes `rangeOf`.
//
//  Labels come from API data, so they are rendered as text
//  nodes only — never as HTML.
//
//  Used by:
//    - LineChart, BarChart, DotWhiskerChart — as the content
//      of their recharts Tooltip
// -----------------------------------------------------------







// -----------------------------------------------------------
// ChartTooltip (default export)
// -----------------------------------------------------------
//
// Takes the props recharts passes (active, payload, label)
// plus five optional functions from the chart:
// `labelFormatter` turns the label and the payload into the
// header text, `valueFormatter` turns a row's value and its
// entry into the printed value, `rangeOf` gives an entry's
// "lo – hi" bounds text, `colorOf` gives the color of an
// entry's key where the chart colors its marks one by one
// (recharts hands over only the series color), and `footer`
// turns the payload into a last line, such as the sample
// size. Renders nothing while inactive, or when no series
// apart from the helper ones has a value at that x.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function ChartTooltip({ active, payload, label, labelFormatter, valueFormatter, rangeOf, colorOf, footer }) {

  if (!active || !payload?.length) return null;


  const rows = payload.filter((entry) => !String(entry.dataKey ?? '').startsWith('__') && entry.value !== null && entry.value !== undefined);
  if (!rows.length) return null;

  const title = labelFormatter ? labelFormatter(label, payload) : label;
  const extra = footer ? footer(payload) : null;

  return (
    <div className="rounded-lg border border-gray-200 bg-white/95 px-3 py-2 text-xs shadow-[0_4px_16px_rgba(0,0,0,0.12)] min-w-[140px]">
      {title !== null && title !== undefined && title !== '' && (
        <div className="mb-1 font-semibold text-gray-700">{title}</div>
      )}

      {rows.map((entry) => (
        <div key={`${entry.dataKey}-${entry.name}`} className="flex items-center gap-2 py-0.5">
          <span className="inline-block w-3 h-[2px] rounded-full shrink-0" style={{ backgroundColor: colorOf?.(entry) ?? entry.color ?? entry.payload?.fill }} />
          <span className="font-semibold text-gray-900 tabular-nums">
            {valueFormatter ? valueFormatter(entry.value, entry) : entry.value}
          </span>
          {rangeOf && rangeOf(entry) && <span className="text-gray-500 tabular-nums">{rangeOf(entry)}</span>}
          {entry.name && <span className="text-gray-500">{entry.name}</span>}
        </div>
      ))}

      {extra && <div className="mt-1 pt-1 border-t border-gray-100 text-gray-500">{extra}</div>}
    </div>
  );
}
