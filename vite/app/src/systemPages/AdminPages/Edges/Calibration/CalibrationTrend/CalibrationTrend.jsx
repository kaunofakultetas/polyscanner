// -----------------------------------------------------------
//  [*] Calibration — CalibrationTrend
//
//  Is the bias being arbitraged away? The recalibration slope
//  b per quarter (trend table) for every scope of the same
//  family as the page's selection — the pooled set and the
//  categories, or the up/down windows — at the page's anchor
//  and price construction, one line each, with the 95 % band
//  (b ± 1.96·se) around the SELECTED scope only. Quarters
//  with fewer than 50 markets are left out (too noisy to
//  plot).
//
//  Straight segments with a marker per quarter — each point
//  is an estimate, a smoothed curve would invent values
//  between them.
//
//  Colors follow the scope (its fixed position in SCOPES),
//  never its rank, so a line keeps its color whatever else is
//  shown. The takeaway quotes the summary_trend fit for the
//  selected scope: the slope's change per year and its z.
//
//  Split into (root component last):
//
//    MIN_MARKETS      — the per-quarter sample floor
//    readTrend        — the takeaway sentence
//    CalibrationTrend — the card (default export)
//
//  Used by:
//    - Calibration
// -----------------------------------------------------------

import { useMemo } from 'react';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import LineChart from '@/components/Charts/LineChart/LineChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, isMissing } from '@/utils/format';
import { SCOPES, anchorLabel, isUpdownScope, scopeLabel } from '../../edgeLabels';


// A quarter needs at least this many markets to be plotted
const MIN_MARKETS = 50;







// -----------------------------------------------------------
// readTrend
// -----------------------------------------------------------
//
// The takeaway sentence for a summary_trend row (stat
// "slope"): the label, the slope's change per year with
// three decimals, its z and the number of quarters, then
// the reading — |z| < 2 is no significant change, z ≥ 2 a
// significant rise, z ≤ −2 a significant fall. A fit the
// study could not estimate (too few quarters, which the
// real table has) comes with its change and z empty and
// gets no sentence.
//
// Used by:
//   - CalibrationTrend (below) — its takeaway
// -----------------------------------------------------------

function readTrend(row, label) {

  if (!row || isMissing(row.trend_per_year) || isMissing(row.z)) return null;
  const change = `${row.trend_per_year >= 0 ? '+' : '−'}${Math.abs(row.trend_per_year).toFixed(3)}`;

  let reading = 'no significant change: the bias is neither fading nor growing';
  if (row.z >= 2) reading = 'the slope is rising significantly: prices are getting more timid';
  if (row.z <= -2) reading = 'the slope is falling significantly';

  return `${label}: the slope changes by ${change} per year (z = ${row.z.toFixed(1)}, ${formatNumber(row.n_quarters)} quarters) — ${reading}.`;
}







// -----------------------------------------------------------
// CalibrationTrend (default export)
// -----------------------------------------------------------
//
// `filters` from the page's filter row.
//
// Used by:
//   - Calibration
// -----------------------------------------------------------

export default function CalibrationTrend({ filters, className = '' }) {

  const trend = useResultTable('calibration', 'trend');
  const summary = useResultTable('calibration', 'summary_trend');


  const { data, series, focus } = useMemo(() => {
    const updown = isUpdownScope(filters.scope);
    const family = SCOPES.filter((s) => Boolean(s.updown) === updown).map((s) => s.value);
    const rows = trend.rows.filter((row) => (
      row.anchor === filters.anchor && row.src === filters.src && family.includes(row.scope) && row.n >= MIN_MARKETS
    ));

    const present = family.filter((scope) => rows.some((row) => row.scope === scope));
    const highlighted = present.includes(filters.scope) ? filters.scope : present[0];
    const quarters = [...new Set(rows.map((row) => row.quarter))].sort();

    const points = quarters.map((quarter) => {
      const point = { quarter };
      for (const scope of present) {
        const row = rows.find((r) => r.scope === scope && r.quarter === quarter);
        point[scope] = row ? row.slope : null;
        if (row && scope === highlighted) {
          point.__lo = row.slope - 1.96 * row.slope_se;
          point.__hi = row.slope + 1.96 * row.slope_se;
        }
      }
      return point;
    });

    return {
      data: points,
      focus: highlighted,
      series: present.map((scope) => ({
        key: scope,
        name: scopeLabel(scope),
        colorIndex: family.indexOf(scope),
        band: scope === highlighted ? { lo: '__lo', hi: '__hi' } : undefined,
      })),
    };
  }, [trend.rows, filters]);


  const summaryRow = summary.rows.find((row) => row.scope === focus && row.anchor === filters.anchor && row.src === filters.src && row.stat === 'slope');

  let status = 'ready';
  if (trend.loading) status = 'loading';
  else if (trend.error) status = 'error';
  else if (!data.length) status = 'empty';


  return (
    <ChartCard
      title="Is the bias fading?"
      subtitle={`Slope b by quarter · ${anchorLabel(filters.anchor, { short: true })} · ${filters.src} price`}
      status={status}
      height={320}
      error={trend.error}
      onRetry={trend.refetch}
      emptyTitle="No trend for this selection"
      emptyText="The trend was computed for the moments E−24 h, T−24 h, T−7 d, L50 and the Up/Down W20, W50."
      takeaway={status === 'ready' ? readTrend(summaryRow, scopeLabel(focus)) : null}
      table={data.length ? {
        rowKey: (row) => row.quarter,
        rows: data,
        columns: [
          { key: 'quarter', label: 'Quarter' },
          ...series.map((s) => ({ key: s.key, label: s.name, align: 'right', render: (row) => (row[s.key] === null ? '—' : row[s.key].toFixed(2)) })),
        ],
      } : null}
      note={`The band is the 95% confidence interval of the selected group (${scopeLabel(focus ?? filters.scope)}); b = 1 is perfect calibration. Quarters with fewer than ${MIN_MARKETS} markets are left out.`}
      className={className}
    >
      <LineChart
        data={data}
        xKey="quarter"
        series={series}
        yFormat={(value) => Number(value).toFixed(2)}
        reference={{ y: 1, label: 'b = 1' }}
        curve="linear"
        dots
      />
    </ChartCard>
  );
}
