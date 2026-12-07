// -----------------------------------------------------------
//  [*] SmartMoney — FundingSection
//
//  Who funds whom (research/skill Q1): lifetime resolved PnL
//  by wallet tier — by turnover (q1_tiers_volume_<universe>)
//  or by maker share (q1_tiers_maker_<universe>) — with
//  bootstrap CIs, as diverging bars. Small wallets and pure
//  takers lose; the largest, maker-heavy wallets win.
//
//  Split into (root component last):
//
//    DIMS           — the two tier dimensions
//    tierLabel      — a tier name as printed (dash, spacing)
//    FundingSection — the section (default export)
//
//  Used by:
//    - SmartMoney
// -----------------------------------------------------------

import { useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent, formatSignedUsd, formatUsd } from '@/utils/format';


// The two tier dimensions of Q1 (table prefix, label)
const DIMS = [
  { value: 'volume', label: 'By volume' },
  { value: 'maker', label: 'By maker share' },
];







// -----------------------------------------------------------
// tierLabel
// -----------------------------------------------------------
//
// A tier as printed: an en dash in a range and a space after
// a leading < or >.
//
// Used by:
//   - FundingSection (below)
// -----------------------------------------------------------

function tierLabel(tier) {
  return String(tier).replace('-', '–').replace(/^([<>])/, '$1 ');
}







// -----------------------------------------------------------
// FundingSection (default export)
// -----------------------------------------------------------
//
// `filters` carries the universe: 'rest' (outside crypto
// up/down) or 'updown'. Its own dimension toggle.
//
// Used by:
//   - SmartMoney
// -----------------------------------------------------------

export default function FundingSection({ filters }) {

  const [dim, setDim] = useState('volume');
  const table = useResultTable('skill', `q1_tiers_${dim}_${filters.universe}`);


  const rows = table.rows.map((row) => ({
    ...row,
    label: tierLabel(row.tier),
    pnl: row.pnl_m * 1e6,
    pnl_lo: row.pnl_lo_m * 1e6,
    pnl_hi: row.pnl_hi_m * 1e6,
  }));
  const losing = rows.filter((row) => row.pnl_hi < 0);
  const winning = rows.filter((row) => row.pnl_lo > 0);
  const lost = losing.reduce((sum, row) => sum + row.pnl, 0);
  const won = winning.reduce((sum, row) => sum + row.pnl, 0);
  const takeaway = rows.length
    ? `The reliably losing tiers (${losing.map((row) => row.label).join(', ') || '—'}) lose ${formatSignedUsd(lost)} between them; the reliably profitable ones (${winning.map((row) => row.label).join(', ') || '—'}) earn ${formatSignedUsd(won)}.`
    : null;


  return (
    <ChartCard
      title="Who funds whom"
      subtitle={`PnL in resolved markets by wallet tier · ${filters.universe === 'updown' ? 'crypto Up/Down' : 'non-Up/Down'} markets · 95% CI`}
      actions={(
        <ToggleButtonGroup size="small" exclusive value={dim} onChange={(event, next) => next && setDim(next)} aria-label="Tier">
          {DIMS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
        </ToggleButtonGroup>
      )}
      status={table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty'}
      height={Math.max(240, rows.length * 34 + 50)}
      error={table.error}
      onRetry={table.refetch}
      takeaway={takeaway}
      table={rows.length ? {
        rowKey: (row) => row.tier,
        rows,
        columns: [
          { key: 'label', label: dim === 'volume' ? 'Volume' : 'Maker share' },
          { key: 'wallets', label: 'Wallets', align: 'right', render: (row) => formatNumber(row.wallets) },
          { key: 'share_profitable', label: 'Profitable', align: 'right', render: (row) => formatPercent(row.share_profitable, { digits: 0 }) },
          { key: 'usd_bn', label: 'Volume', align: 'right', render: (row) => formatUsd(row.usd_bn * 1e9) },
          { key: 'pnl', label: 'PnL', align: 'right', render: (row) => `${formatSignedUsd(row.pnl)} [${formatSignedUsd(row.pnl_lo)}, ${formatSignedUsd(row.pnl_hi)}]` },
          { key: 'roi', label: 'ROI', align: 'right', render: (row) => `${formatPercent(row.roi, { digits: 2, signed: true })} [${formatPercent(row.roi_lo, { digits: 2, signed: true })}, ${formatPercent(row.roi_hi, { digits: 2, signed: true })}]` },
          { key: 'median_pnl', label: 'Median', align: 'right', render: (row) => formatSignedUsd(row.median_pnl) },
        ],
      } : null}
      note="A wallet's whole life, resolved markets; bootstrap CIs. The market as a whole returns about zero: what some lose, others earn."
    >
      <BarChart
        data={rows}
        categoryKey="label"
        series={[{ key: 'pnl', name: 'PnL', errors: { lo: 'pnl_lo', hi: 'pnl_hi' } }]}
        orientation="horizontal"
        diverging
        valueFormat={(value) => (value ? formatSignedUsd(value) : '$0')}
        reference={{ value: 0 }}
        categoryWidth={100}
      />
    </ChartCard>
  );
}
