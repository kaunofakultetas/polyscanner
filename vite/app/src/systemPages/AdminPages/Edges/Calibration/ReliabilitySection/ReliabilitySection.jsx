// -----------------------------------------------------------
//  [*] Calibration — ReliabilitySection
//
//  Is the price a probability? The reliability diagram of
//  the selected scope × anchor × price construction, from
//  the study's calib_curve table (24 price bins): the bin's
//  mean price (x) against how often outcome 1 actually won
//  (y), with 95 % CIs clustered by event, on the 45° line of
//  perfect calibration.
//
//  Because the deviations are small (1–2 pp) and a 0–100 %
//  diagram hides them, a second view plots the GAP itself
//  (realized − priced, pp) per bin around zero.
//
//  The takeaway reads the matching calib_scores row: ECE,
//  the recalibration slope b with its CI and what it means —
//  b ≈ 1 calibrated, b > 1 prices too timid (the favorite–
//  longshot bias), b < 1 over-confident (typical of stale,
//  one-sided prices).
//
//  Split into (root component last):
//
//    VIEWS              — diagram / gap
//    readScore          — the takeaway sentence
//    binTable           — the table-view columns + rows
//    ReliabilitySection — the card (default export)
//
//  Used by:
//    - Calibration
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import CalibrationChart from '@/components/Charts/CalibrationChart/CalibrationChart';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent, formatPp, isMissing } from '@/utils/format';
import { anchorLabel, binLabel, scopeLabel } from '../../edgeLabels';


// The two ways to look at the curve
const VIEWS = [
  { value: 'curve', label: 'Curve' },
  { value: 'gap', label: 'Gap' },
];







// -----------------------------------------------------------
// readScore
// -----------------------------------------------------------
//
// The one-line reading of a calib_scores row above the
// chart. The reading IS the slope and its CI, so a row
// without them (empty CSV cells) gives no reading at all.
//
// Used by:
//   - ReliabilitySection (below) — its takeaway
// -----------------------------------------------------------

function readScore(score) {

  if ([score.slope, score.slope_lo, score.slope_hi].some(isMissing)) return null;
  const slope = `${score.slope.toFixed(2)} [${score.slope_lo.toFixed(2)}–${score.slope_hi.toFixed(2)}]`;
  let reading = 'prices are calibrated — the slope\'s interval includes 1';
  if (score.slope_lo > 1) reading = 'prices are too timid — favorites win more often than the price implies (the favorite–longshot bias)';
  if (score.slope_hi < 1) reading = 'prices are over-confident — typical of stale or one-sided prices';

  return `ECE ${formatPp(score.ece_bc)}, slope b = ${slope}, ${formatNumber(score.n)} markets: ${reading}.`;
}







// -----------------------------------------------------------
// binTable
// -----------------------------------------------------------
//
// The table view: every bin with its sample, mean price,
// realized frequency with CI and the gap.
//
// Used by:
//   - ReliabilitySection (below)
// -----------------------------------------------------------

function binTable(points) {
  return {
    rowKey: (row) => row.bin,
    rows: points,
    columns: [
      { key: 'bin_label', label: 'Price bin', render: (row) => binLabel(row.bin_label) },
      { key: 'n', label: 'Markets', align: 'right', render: (row) => formatNumber(row.n) },
      { key: 'p_mean', label: 'Mean price', align: 'right', render: (row) => formatPercent(row.p_mean) },
      { key: 'y_mean', label: 'Realized frequency', align: 'right', render: (row) => formatPercent(row.y_mean) },
      { key: 'ci', label: '95% CI', align: 'right', render: (row) => `${formatPercent(row.y_lo)} – ${formatPercent(row.y_hi)}` },
      { key: 'gap', label: 'Gap', align: 'right', render: (row) => formatPp(row.gap, { signed: true }) },
    ],
  };
}







// -----------------------------------------------------------
// ReliabilitySection (default export)
// -----------------------------------------------------------
//
// `filters` carries scope, anchor and src from the page's
// filter row; `scores` is the page's calib_scores table.
//
// Used by:
//   - Calibration
// -----------------------------------------------------------

export default function ReliabilitySection({ filters, scores, className = '' }) {

  const curve = useResultTable('calibration', 'calib_curve');
  const [view, setView] = useState('curve');


  const points = useMemo(() => curve.rows
    .filter((row) => row.scope === filters.scope && row.anchor === filters.anchor && row.src === filters.src)
    .sort((a, b) => a.bin - b.bin), [curve.rows, filters]);

  const score = scores.rows.find((row) => row.scope === filters.scope && row.anchor === filters.anchor && row.src === filters.src);


  let status = 'ready';
  if (curve.loading) status = 'loading';
  else if (curve.error) status = 'error';
  else if (!points.length) status = 'empty';

  const toggle = (
    <ToggleButtonGroup size="small" exclusive value={view} onChange={(event, next) => next && setView(next)} aria-label="View">
      {VIEWS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
    </ToggleButtonGroup>
  );


  return (
    <ChartCard
      title="Calibration curve"
      subtitle={`${scopeLabel(filters.scope)} · ${anchorLabel(filters.anchor, { short: true })} · ${filters.src} price`}
      actions={toggle}
      status={status}
      height={380}
      error={curve.error}
      onRetry={curve.refetch}
      emptyTitle="No data for this selection"
      emptyText="The study did not compute this moment and price construction for this market group — choose another (e.g. E−24 h and pit)."
      takeaway={score && status === 'ready' ? readScore(score) : null}
      table={points.length ? binTable(points) : null}
      note="Each point is a price bin: its mean price and how often outcome 1 actually won; the whiskers are 95% confidence intervals, clustered by event. The diagonal is perfect calibration."
      className={className}
    >
      {view === 'curve' ? (
        <CalibrationChart
          series={[{ name: scopeLabel(filters.scope), points: points.map((row) => ({ p: row.p_mean, y: row.y_mean, lo: row.y_lo, hi: row.y_hi, n: row.n })) }]}
        />
      ) : (
        <DotWhiskerChart
          name="Gap"
          orientation="vertical"
          data={points.map((row) => ({ label: binLabel(row.bin_label), value: row.gap, lo: row.gap_lo, hi: row.gap_hi, n: row.n }))}
          valueFormat={(value) => formatPp(value, { signed: true })}
          reference={{ value: 0, label: 'Perfect' }}
          categoryInterval="preserveStartEnd"
        />
      )}
    </ChartCard>
  );
}
