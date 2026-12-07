// -----------------------------------------------------------
//  [*] TraderTaxonomy — MarkoutSection
//
//  Markouts: how a fill's value moves after it, per archetype
//  (mo_by_archetype) — the price 5 min, 1 h and 1 day later
//  and at resolution against the fill price, in basis points
//  of notional, for the archetype's taker or maker fills in
//  the page's market group. Retail taker fills are already
//  losing an hour later; professional flow is ahead before
//  resolution — the groups separate long before the outcome.
//  insider_like is selected ex post, from bets that already
//  won, so its markout is large by construction: it stays in
//  the table view but not in the chart or the takeaway (the
//  note says so), where it would dwarf every real group.
//
//  Split into (root component last):
//
//    ROLES          — taker / maker toggle values
//    EX_POST        — the archetype kept out of the chart
//    bp             — basis points as signed text
//    MarkoutSection — the section (default export)
//
//  Used by:
//    - TraderTaxonomy
// -----------------------------------------------------------

import { useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import ArchetypeChip from '@/components/Other/ArchetypeChip/ArchetypeChip';
import useResultTable from '@/hooks/useResultTable';
import { archetypeLabel } from '@/utils/constants';
import { formatNumber, formatUsd } from '@/utils/format';


// Whose fills: the archetype as taker or as maker
const ROLES = [
  { value: 'taker', label: 'Taker fills' },
  { value: 'maker', label: 'Maker fills' },
];

// Selected from winning bets — its markout is not evidence
const EX_POST = 'insider_like';







// -----------------------------------------------------------
// bp
// -----------------------------------------------------------
//
// Basis points rounded to whole ones, with an explicit sign
// (the true minus) and a "bp" unit — no sign for a value
// that rounds to zero, which would otherwise read "−0 bp";
// "—" for a missing value.
//
// Used by:
//   - MarkoutSection (below)
// -----------------------------------------------------------

function bp(value) {

  if (value === null || value === undefined) return '—';
  const body = Math.abs(value).toFixed(0);
  const sign = Number(body) === 0 ? '' : value > 0 ? '+' : '−';
  return `${sign}${body} bp`;
}







// -----------------------------------------------------------
// MarkoutSection (default export)
// -----------------------------------------------------------
//
// `filters` carries grp; the section has its own taker /
// maker toggle.
//
// Used by:
//   - TraderTaxonomy
// -----------------------------------------------------------

export default function MarkoutSection({ filters }) {

  const table = useResultTable('traders', 'mo_by_archetype');
  const [role, setRole] = useState('taker');


  const rows = table.rows
    .filter((row) => row.grp === filters.grp && row.role === role)
    .map((row) => ({ ...row, label: archetypeLabel(row.archetype) }))
    .sort((a, b) => b.bp_res - a.bp_res);
  const charted = rows.filter((row) => row.archetype !== EX_POST);
  const exPost = rows.find((row) => row.archetype === EX_POST);
  const best = charted[0];
  const worst = charted[charted.length - 1];

  const takeaway = best && worst
    ? `By resolution, "${archetypeLabel(best.archetype)}" ${role === 'taker' ? 'taker' : 'maker'} fills earn ${bp(best.bp_res)} (${bp(best.bp_1h)} after 1 h), "${archetypeLabel(worst.archetype)}" fills ${bp(worst.bp_res)} (already ${bp(worst.bp_1h)} after 1 h): the groups separate well before the outcome.`
    : null;


  return (
    <ChartCard
      title="Whose trades are informed"
      subtitle={`Change in a fill's value up to resolution, bp of volume · the archetype's ${role === 'taker' ? 'taker' : 'maker'} fills · ${filters.grp === 'updown' ? 'crypto Up/Down' : 'non-Up/Down'} markets`}
      actions={(
        <ToggleButtonGroup size="small" exclusive value={role} onChange={(event, next) => next && setRole(next)} aria-label="Role">
          {ROLES.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
        </ToggleButtonGroup>
      )}
      status={table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty'}
      height={Math.max(260, charted.length * 30 + 50)}
      error={table.error}
      onRetry={table.refetch}
      takeaway={takeaway}
      table={rows.length ? {
        rowKey: (row) => row.archetype,
        rows,
        columns: [
          { key: 'archetype', label: 'Archetype', render: (row) => <ArchetypeChip archetype={row.archetype} /> },
          { key: 'fills', label: 'Fills', align: 'right', render: (row) => formatNumber(row.fills, { compact: true }) },
          { key: 'usd', label: 'Volume', align: 'right', render: (row) => formatUsd(row.usd) },
          { key: 'bp_5m', label: '+5 min', align: 'right', render: (row) => bp(row.bp_5m) },
          { key: 'bp_1h', label: '+1 h', align: 'right', render: (row) => bp(row.bp_1h) },
          { key: 'bp_1d', label: '+1 d', align: 'right', render: (row) => bp(row.bp_1d) },
          { key: 'bp_res', label: 'Resolution', align: 'right', render: (row) => bp(row.bp_res) },
        ],
      } : null}
      note={`The markout is the price h later (or the outcome) minus the fill price, in the fill's direction, in bp of volume, before fees.${exPost ? ` "${archetypeLabel(EX_POST)}" (${bp(exPost.bp_res)}) is in the table only: it is selected ex post, from bets that already won.` : ''}`}
    >
      <BarChart
        data={charted}
        categoryKey="label"
        series={[{ key: 'bp_res', name: 'Up to resolution' }]}
        orientation="horizontal"
        diverging
        valueFormat={bp}
        reference={{ value: 0 }}
        categoryWidth={130}
      />
    </ChartCard>
  );
}
