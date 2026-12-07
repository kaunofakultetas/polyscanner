// -----------------------------------------------------------
//  [*] Calibration — HorizonScores
//
//  How good is the price at each moment? For the selected
//  scope and price construction, every snapshot anchor of
//  the calib_scores table:
//
//    - the recalibration slope b with its 95 % CI as dots and
//      whiskers around 1 (perfect calibration)
//    - a compact table: moment (+ markets), Brier score,
//      Brier skill vs the base rate, bias-corrected ECE and
//      b (+ its CI) — the row of the page's selected anchor
//      is highlighted
//
//  Anchors run from far to near (E−7 d → E−24 h,
//  T−7 d → T−1 h, L10 → L90, W100 → W10), so the table
//  shows the forecasts sharpening toward the stop. T and L
//  anchors use future information (they are defined from
//  the last trade / the market's life) — descriptive only.
//
//  Split into (root component last):
//
//    fixed           — n decimals or "—"
//    readHorizons    — the takeaway sentence
//    scoreColumns    — the table columns
//    HorizonScores   — the card (default export)
//
//  Used by:
//    - Calibration
// -----------------------------------------------------------


import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import DataTable from '@/components/DataTable/DataTable';
import { EMPTY, formatNumber, formatPp } from '@/utils/format';
import { ANCHORS, anchorLabel, scopeLabel } from '../../edgeLabels';







// -----------------------------------------------------------
// fixed
// -----------------------------------------------------------
//
// A number with `digits` decimals, EMPTY for null.
//
// Used by:
//   - readHorizons, scoreColumns (below)
// -----------------------------------------------------------

function fixed(value, digits) {
  return value === null || value === undefined ? EMPTY : Number(value).toFixed(digits);
}







// -----------------------------------------------------------
// readHorizons
// -----------------------------------------------------------
//
// The sharpening in one sentence: Brier from the farthest
// to the nearest anchor of the first family with two
// moments shown (T, then W, E, L), and the ECE range across
// all anchors — left out when no anchor has an ECE.
//
// Used by:
//   - HorizonScores (below) — its takeaway
// -----------------------------------------------------------

function readHorizons(rows) {

  if (rows.length < 2) return null;
  const family = ['T', 'W', 'E', 'L'].find((letter) => rows.filter((row) => row.anchor.startsWith(letter)).length >= 2);
  if (!family) return null;

  const members = rows.filter((row) => row.anchor.startsWith(family));
  const far = members[0];
  const near = members[members.length - 1];
  const eces = rows.map((row) => row.ece_bc).filter((value) => value !== null && value !== undefined);
  const range = eces.length ? `, while the calibration error (ECE) stays within ${(Math.min(...eces) * 100).toFixed(1)}–${formatPp(Math.max(...eces))}` : '';

  return `Forecasts sharpen closer to the end: Brier ${fixed(far.brier, 3)} (${anchorLabel(far.anchor, { short: true })}) → ${fixed(near.brier, 3)} (${anchorLabel(near.anchor, { short: true })})${range}.`;
}







// -----------------------------------------------------------
// scoreColumns
// -----------------------------------------------------------
//
// The horizon table's columns.
//
// Used by:
//   - HorizonScores (below)
// -----------------------------------------------------------

function scoreColumns() {
  return [
    {
      key: 'anchor',
      label: 'Moment',
      render: (row) => (
        <span>
          {anchorLabel(row.anchor, { short: true })}
          <span className="block text-[11px] font-normal text-gray-400">{formatNumber(row.n)} markets</span>
        </span>
      ),
    },
    { key: 'brier', label: 'Brier', align: 'right', headerTitle: 'Squared forecast error (lower is better)', render: (row) => fixed(row.brier, 3) },
    { key: 'bss', label: 'Skill', align: 'right', headerTitle: 'Brier improvement over the base rate (1 — perfect)', render: (row) => fixed(row.bss, 2) },
    { key: 'ece_bc', label: 'ECE', align: 'right', headerTitle: 'Calibration error with bias correction', render: (row) => formatPp(row.ece_bc) },
    {
      key: 'slope',
      label: 'Slope b',
      align: 'right',
      render: (row) => (
        <span>
          {fixed(row.slope, 2)}
          <span className="block text-[11px] font-normal text-gray-400">{fixed(row.slope_lo, 2)}–{fixed(row.slope_hi, 2)}</span>
        </span>
      ),
    },
  ];
}







// -----------------------------------------------------------
// HorizonScores (default export)
// -----------------------------------------------------------
//
// `filters` from the page's filter row, `scores` its
// calib_scores table.
//
// Used by:
//   - Calibration
// -----------------------------------------------------------

export default function HorizonScores({ filters, scores, className = '' }) {

  const rows = ANCHORS
    .map((anchor) => scores.rows.find((row) => row.scope === filters.scope && row.src === filters.src && row.anchor === anchor.value))
    .filter(Boolean);


  let status = 'ready';
  if (scores.loading) status = 'loading';
  else if (scores.error) status = 'error';
  else if (!rows.length) status = 'empty';

  const table = (
    <div className="mt-4">
      <DataTable
        columns={scoreColumns()}
        rows={rows}
        rowKey={(row) => row.anchor}
        dense
        rowClassName={(row) => (row.anchor === filters.anchor ? 'bg-[rgba(123,0,63,0.06)] font-semibold' : '')}
      />
    </div>
  );


  return (
    <ChartCard
      title="Scores by moment"
      subtitle={`${scopeLabel(filters.scope)} · ${filters.src} price · slope b with 95% CI`}
      status={status}
      height={Math.max(180, rows.length * 30 + 40)}
      error={scores.error}
      onRetry={scores.refetch}
      emptyTitle="No scores for this group"
      emptyText="Choose another market group or price construction."
      takeaway={status === 'ready' ? readHorizons(rows) : null}
      footer={status === 'ready' ? table : null}
      note="b > 1: prices are too timid (favorites win more often than the price implies); b < 1: they are over-confident. T and L moments rely on future information — for descriptive analysis only."
      className={className}
    >
      <DotWhiskerChart
        name="Slope b"
        data={rows.map((row) => ({ label: anchorLabel(row.anchor, { short: true }), value: row.slope, lo: row.slope_lo, hi: row.slope_hi, n: row.n }))}
        valueFormat={(value) => Number(value).toFixed(2)}
        reference={{ value: 1, label: 'b = 1' }}
        labelWidth={82}
      />
    </ChartCard>
  );
}
