// -----------------------------------------------------------
//  [*] CryptoUpDown — CoverageSection
//
//  What the study stands on: the up/down markets found on the
//  tape per month and horizon (coverage_tape, summed over
//  assets and slug families — the Sep–Oct 2025 "up-or-down"
//  15m slugs count as 15m), as maker $ volume or as the
//  number of markets that traded. The takeaway totals the
//  table (markets, fills, maker $) and dates the 5m launch:
//  listed from 2025-12, first traded 2026-02 — which is why
//  every 5m result is an out-of-sample transfer from 15m.
//
//  Split into (root component last):
//
//    MEASURES        — the two views (maker $ / traded markets)
//    COVER_HORIZONS  — the series, fastest first
//    monthlyRows     — the table summed to month × horizon
//    CoverageSection — the section (default export)
//
//  Used by:
//    - CryptoUpDown
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import LineChart from '@/components/Charts/LineChart/LineChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatUsd } from '@/utils/format';
import { horizonLabel } from '../../edgeLabels';


// The chart's two measures (coverage_tape columns)
const MEASURES = [
  { value: 'usd_maker', label: 'Maker volume', format: (value) => (value ? formatUsd(value) : '$0') },
  { value: 'n_traded', label: 'Traded markets', format: (value) => formatNumber(value, { compact: true }) },
];

// One line per horizon, fastest first
const COVER_HORIZONS = ['5m', '15m', '1h', '4h', '1d'];







// -----------------------------------------------------------
// monthlyRows
// -----------------------------------------------------------
//
// coverage_tape summed per month: for every horizon its
// markets, traded markets, maker / taker fills and maker $
// under "<horizon>_<column>", plus the month's totals.
//
// Used by:
//   - CoverageSection (below)
// -----------------------------------------------------------

function monthlyRows(rows) {

  const byMonth = new Map();
  for (const row of rows) {
    const month = byMonth.get(row.month) ?? { month: row.month };
    for (const column of ['n_markets', 'n_traded', 'n_maker_fills', 'n_taker_fills', 'usd_maker']) {
      const key = `${row.horizon}_${column}`;
      month[key] = (month[key] ?? 0) + (row[column] ?? 0);
      month[column] = (month[column] ?? 0) + (row[column] ?? 0);
    }
    byMonth.set(row.month, month);
  }
  return [...byMonth.values()].sort((a, b) => a.month.localeCompare(b.month));
}







// -----------------------------------------------------------
// CoverageSection (default export)
// -----------------------------------------------------------
//
// No filters apply — coverage is the whole sample.
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function CoverageSection() {

  const tape = useResultTable('crypto_updown', 'coverage_tape');
  const [measure, setMeasure] = useState('usd_maker');
  const months = useMemo(() => monthlyRows(tape.rows), [tape.rows]);
  const shown = MEASURES.find((option) => option.value === measure);


  const total = (column) => months.reduce((sum, row) => sum + (row[column] ?? 0), 0);
  const fiveListed = months.find((row) => row['5m_n_markets'] > 0)?.month;
  const fiveTraded = months.find((row) => row['5m_usd_maker'] > 0)?.month;
  const takeaway = months.length
    ? `${formatNumber(total('n_markets'))} markets, ${formatNumber(total('n_traded'))} of them traded; ${formatNumber(total('n_maker_fills') + total('n_taker_fills'), { compact: true })} fills and ${formatUsd(total('usd_maker'))} of maker volume.${fiveListed && fiveTraded && fiveListed !== fiveTraded ? ` 5 min markets have been listed since ${fiveListed}, but trading in them began only in ${fiveTraded}.` : ''}`
    : null;

  const series = COVER_HORIZONS.map((horizon, index) => ({ key: `${horizon}_${measure}`, name: horizonLabel(horizon), colorIndex: index }));


  return (
    <ChartCard
      title="Data coverage"
      subtitle={`${shown.label} per month by horizon · all assets`}
      actions={(
        <ToggleButtonGroup size="small" exclusive value={measure} onChange={(event, next) => next && setMeasure(next)} aria-label="Measure">
          {MEASURES.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
        </ToggleButtonGroup>
      )}
      status={tape.loading ? 'loading' : tape.error ? 'error' : months.length ? 'ready' : 'empty'}
      height={280}
      error={tape.error}
      onRetry={tape.refetch}
      takeaway={takeaway}
      table={months.length ? {
        rowKey: (row) => row.month,
        rows: months,
        columns: [
          { key: 'month', label: 'Month' },
          ...COVER_HORIZONS.map((horizon) => ({ key: `${horizon}_${measure}`, label: horizonLabel(horizon), align: 'right', render: (row) => (row[`${horizon}_${measure}`] ? shown.format(row[`${horizon}_${measure}`]) : '—') })),
          { key: measure, label: 'Total', align: 'right', render: (row) => shown.format(row[measure]) },
        ],
      } : null}
      note="Markets are assigned an asset, horizon and window from the slug and the question text; fills come from the historical fill tape."
    >
      <LineChart
        data={months}
        xKey="month"
        series={series}
        yFormat={shown.format}
        curve="linear"
        dots
      />
    </ChartCard>
  );
}
