// -----------------------------------------------------------
//  [*] Calibration — YesBias
//
//  Is "Yes" overpriced? The mean of (p1 − win1) — how far the
//  price of outcome 1 sits above how often it actually won —
//  per category, as dots and whiskers (95 % CI) around 0,
//  from the yes_bias table (measure "mean(p1 - win1)", all
//  price bins pooled) for the page's anchor and price
//  construction, a market wording type (Yes/No, Over/Under,
//  team names, Up/Down) and binary vs neg-risk markets.
//
//  The study finds the bias in binary Yes/No markets (about
//  +2 pp, larger in politics) and close to zero elsewhere;
//  anchored on the last trade (T) it flips sign — last-trade
//  anchors use future information, the note says so.
//
//  Split into (root component last):
//
//    MEASURE  — the pooled measure's name in the table
//    NEG_RISK — binary / neg-risk toggle values
//    readBias — the takeaway sentence
//    YesBias  — the card (default export)
//
//  Used by:
//    - Calibration
// -----------------------------------------------------------

import { useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import { formatNumber, formatPp } from '@/utils/format';
import { MARKET_TYPES, SCOPES, anchorLabel, scopeLabel } from '../../edgeLabels';


// The pooled (all price bins) measure of the yes_bias table
const MEASURE = 'mean(p1 - win1)';

// Binary Yes/No markets vs neg-risk multi-outcome ones
const NEG_RISK = [
  { value: 'binary', label: 'Binary' },
  { value: 'neg_risk', label: 'Neg-risk' },
];







// -----------------------------------------------------------
// readBias
// -----------------------------------------------------------
//
// The pooled row (all non-up/down markets) and the largest
// category bias, in one sentence; null without the pooled
// row.
//
// Used by:
//   - YesBias (below) — its takeaway
// -----------------------------------------------------------

function readBias(rows) {

  const pooled = rows.find((row) => row.scope === 'all_ex_updown');
  if (!pooled) return null;

  const categories = rows.filter((row) => row.scope !== 'all_ex_updown');
  const top = categories.reduce((best, row) => (best === null || row.diff > best.diff ? row : best), null);
  const signed = (value) => formatPp(value, { signed: true });

  return `Outcome 1 costs on average ${signed(pooled.diff)} [${signed(pooled.lo)}, ${signed(pooled.hi)}] more than it wins${top ? `; most of all in ${scopeLabel(top.scope).toLowerCase()} (${signed(top.diff)})` : ''}.`;
}







// -----------------------------------------------------------
// YesBias (default export)
// -----------------------------------------------------------
//
// `filters` from the page's filter row, `table` the page's
// yes_bias table (it also feeds a headline tile).
//
// Used by:
//   - Calibration
// -----------------------------------------------------------

export default function YesBias({ filters, table, className = '' }) {

  const [marketType, setMarketType] = useState('yes_no');
  const [negRisk, setNegRisk] = useState('binary');


  const rows = table.rows
    .filter((row) => (
      row.measure === MEASURE && row.qbin_label === 'ALL' && row.anchor === filters.anchor
      && row.src === filters.src && row.atype === marketType && row.neg_risk === negRisk
    ))
    .sort((a, b) => SCOPES.findIndex((s) => s.value === a.scope) - SCOPES.findIndex((s) => s.value === b.scope));


  let status = 'ready';
  if (table.loading) status = 'loading';
  else if (table.error) status = 'error';
  else if (!rows.length) status = 'empty';

  const controls = (
    <div className="flex flex-wrap items-center gap-2">
      <FilterSelect label="Market type" value={marketType} onChange={setMarketType} options={MARKET_TYPES} width={190} />
      <ToggleButtonGroup size="small" exclusive value={negRisk} onChange={(event, next) => next && setNegRisk(next)} aria-label="Market structure">
        {NEG_RISK.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
      </ToggleButtonGroup>
    </div>
  );


  return (
    <ChartCard
      title='"Yes" bias'
      subtitle={`Mean (price − win) of outcome 1, pp · ${anchorLabel(filters.anchor, { short: true })} · ${filters.src} price`}
      actions={controls}
      status={status}
      height={Math.max(160, rows.length * 32 + 40)}
      error={table.error}
      onRetry={table.refetch}
      emptyTitle="No data for this selection"
      emptyText="The bias was computed for the moments E−24 h, T−24 h, T−7 d, L50 (and the Up/Down W20, W50) — choose one of them or another price construction."
      takeaway={status === 'ready' ? readBias(rows) : null}
      table={rows.length ? {
        rowKey: (row) => row.scope,
        rows,
        columns: [
          { key: 'scope', label: 'Group', render: (row) => scopeLabel(row.scope) },
          { key: 'n', label: 'Markets', align: 'right', render: (row) => formatNumber(row.n) },
          { key: 'diff', label: 'Bias', align: 'right', render: (row) => formatPp(row.diff, { signed: true }) },
          { key: 'ci', label: '95% CI', align: 'right', render: (row) => `${formatPp(row.lo, { signed: true })} – ${formatPp(row.hi, { signed: true })}` },
        ],
      } : null}
      note='A positive value means outcome 1 (usually "Yes") is overpriced. Last-trade moments (T) use future information and flip the bias.'
      className={className}
    >
      <DotWhiskerChart
        name="Bias"
        data={rows.map((row) => ({ label: scopeLabel(row.scope), value: row.diff, lo: row.lo, hi: row.hi, n: row.n }))}
        valueFormat={(value) => formatPp(value, { signed: true })}
        reference={{ value: 0 }}
        labelWidth={210}
      />
    </ChartCard>
  );
}
