// -----------------------------------------------------------
//  [*] Calibration — LongshotReturns
//
//  The favorite–longshot bias in money: the average return of
//  $1 spent buying an outcome token at a given price
//  (win / price − 1, before fees and spread), per price bin,
//  for outcome 1 (answer1, usually "Yes") and outcome 2 side
//  by side, with 95 % CIs — from the flb_returns table for
//  the page's scope × anchor × price construction and a
//  market subset (all / binary / neg-risk).
//
//  Cheap longshots lose a large share of every dollar,
//  favorites earn a few percent — the takeaway quotes the
//  5–10¢ bin and the best favorite bin (≥ 80¢) of the
//  current selection.
//
//  Split into (root component last):
//
//    RETURN_DOMAIN   — the clamped return axis
//    SUBSETS         — market subset toggle values
//    pivotBins       — rows → one entry per bin, both tokens
//    readReturns     — the takeaway sentence
//    LongshotReturns — the card (default export)
//
//  Used by:
//    - Calibration
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent } from '@/utils/format';
import { anchorLabel, binLabel, scopeLabel } from '../../edgeLabels';


// The return axis: a $1 stake can lose at most 100 %; CIs
// reaching past that (normal approximation) are clipped
const RETURN_DOMAIN = [-1, 0.75];

// Which markets the returns cover
const SUBSETS = [
  { value: 'all', label: 'All' },
  { value: 'binary', label: 'Binary' },
  { value: 'neg_risk', label: 'Neg-risk' },
];







// -----------------------------------------------------------
// pivotBins
// -----------------------------------------------------------
//
// flb_returns rows (one per bin × token) → one entry per bin
// with ret / lo / hi / n for token 1 and token 2, in bin
// order.
//
// Used by:
//   - LongshotReturns (below)
// -----------------------------------------------------------

function pivotBins(rows) {

  const bins = new Map();
  for (const row of rows) {
    const entry = bins.get(row.qbin) ?? { qbin: row.qbin, bin: row.qbin_label, label: binLabel(row.qbin_label) };
    entry[`ret${row.token}`] = row.ret;
    entry[`lo${row.token}`] = row.ret_lo;
    entry[`hi${row.token}`] = row.ret_hi;
    entry[`n${row.token}`] = row.n;
    bins.set(row.qbin, entry);
  }
  return [...bins.values()].sort((a, b) => a.qbin - b.qbin);
}







// -----------------------------------------------------------
// readReturns
// -----------------------------------------------------------
//
// The takeaway sentence from the pivoted bins: what the
// 5–10¢ longshots return per $1 on each outcome, and the
// best return among the favorites (bins from 80¢ up),
// before fees and spread; null when those bins are missing.
//
// Used by:
//   - LongshotReturns (below) — its takeaway
// -----------------------------------------------------------

function readReturns(bins) {

  const longshot = bins.find((bin) => bin.bin === '0.05-0.10');
  const favorites = bins.filter((bin) => Number(String(bin.bin).split('-')[0]) >= 0.8);
  const best = Math.max(...favorites.flatMap((bin) => [bin.ret1, bin.ret2]).filter((value) => value !== undefined && value !== null));
  if (!longshot || !Number.isFinite(best)) return null;

  const pct = (value) => formatPercent(value, { digits: 0, signed: true });
  return `Longshots (5–10¢) return ${pct(longshot.ret1)} (outcome 1) and ${pct(longshot.ret2)} (outcome 2) on every $1, favorites (≥ 80¢) up to ${pct(best)} — before fees and spread.`;
}







// -----------------------------------------------------------
// LongshotReturns (default export)
// -----------------------------------------------------------
//
// `filters` from the page's filter row.
//
// Used by:
//   - Calibration
// -----------------------------------------------------------

export default function LongshotReturns({ filters }) {

  const table = useResultTable('calibration', 'flb_returns');
  const [subset, setSubset] = useState('all');


  const bins = useMemo(() => pivotBins(table.rows.filter((row) => (
    row.scope === filters.scope && row.anchor === filters.anchor && row.src === filters.src && row.neg_risk_s === subset
  ))), [table.rows, filters, subset]);


  let status = 'ready';
  if (table.loading) status = 'loading';
  else if (table.error) status = 'error';
  else if (!bins.length) status = 'empty';

  const pct = (value) => formatPercent(value, { digits: 0, signed: true });
  const toggle = (
    <ToggleButtonGroup size="small" exclusive value={subset} onChange={(event, next) => next && setSubset(next)} aria-label="Markets">
      {SUBSETS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
    </ToggleButtonGroup>
  );


  return (
    <ChartCard
      title="Return by purchase price"
      subtitle={`Favorite–longshot bias · ${scopeLabel(filters.scope)} · ${anchorLabel(filters.anchor, { short: true })} · ${filters.src} price`}
      actions={toggle}
      status={status}
      height={340}
      error={table.error}
      onRetry={table.refetch}
      emptyTitle="No returns for this selection"
      emptyText="Returns were computed for the moments E−24 h, T−24 h, T−7 d, L50 and the Up/Down W20, W50 — choose one of them."
      takeaway={status === 'ready' ? readReturns(bins) : null}
      table={bins.length ? {
        rowKey: (row) => row.qbin,
        rows: bins,
        columns: [
          { key: 'label', label: 'Price' },
          { key: 'ret1', label: 'Outcome 1', align: 'right', render: (row) => `${pct(row.ret1)} [${pct(row.lo1)}, ${pct(row.hi1)}]` },
          { key: 'n1', label: 'n', align: 'right', render: (row) => formatNumber(row.n1) },
          { key: 'ret2', label: 'Outcome 2', align: 'right', render: (row) => `${pct(row.ret2)} [${pct(row.lo2)}, ${pct(row.hi2)}]` },
          { key: 'n2', label: 'n', align: 'right', render: (row) => formatNumber(row.n2) },
        ],
      } : null}
      note="Return = win / price − 1 per $1, before fees and spread; the whiskers are 95% confidence intervals (clipped at −100% and +75% — a loss cannot exceed the stake). The cheapest bins have small samples, so their intervals are wide."
    >
      <BarChart
        data={bins}
        categoryKey="label"
        series={[
          { key: 'ret1', name: 'Outcome 1 (answer1)', errors: { lo: 'lo1', hi: 'hi1' } },
          { key: 'ret2', name: 'Outcome 2 (answer2)', errors: { lo: 'lo2', hi: 'hi2' } },
        ]}
        valueFormat={pct}
        valueDomain={RETURN_DOMAIN}
        reference={{ value: 0 }}
        categoryInterval="preserveStartEnd"
      />
    </ChartCard>
  );
}
