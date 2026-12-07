// -----------------------------------------------------------
//  [*] Signals — ForecastSection
//
//  How much each layer adds to the forecast, out of sample:
//
//    metrics_overall — the model ladder (price → recalibrated
//                      price → + the market's own tape → + wallet
//                      flow) as Δ log-loss vs the recalibrated
//                      price with CIs, for the page's family ×
//                      period; the table adds AUC, Brier, ECE and
//                      the calibration slope
//    robustness      — "main" = the flow's increment beyond
//                      price + tape (gb_flow vs gb_meta) with its
//                      CI, quoted in the takeaway; "main:<cat>"
//                      = the same per category (second view)
//    metrics_pricebin — the full model's gain per price bin
//                      (test only): it concentrates where the
//                      price is miscalibrated (p ≥ 0.85)
//
//  Split into (root component last):
//
//    VIEWS           — per category / per price toggle values
//    rel             — a relative change as a signed percent
//    readLadder      — the ladder takeaway
//    ForecastSection — the section (default export)
//
//  Used by:
//    - Signals
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import useResultTable from '@/hooks/useResultTable';
import { categoryLabel } from '@/utils/constants';
import { formatNumber, formatPercent, isMissing } from '@/utils/format';
import { binLabel, formatLogLoss } from '../../edgeLabels';
import { MODELS, famLabel, fixedText, splitLabel, variantLabel } from '../signalsLabels';


// The second card's two views
const VIEWS = [
  { value: 'category', label: 'By category' },
  { value: 'price', label: 'By price' },
];







// -----------------------------------------------------------
// rel
// -----------------------------------------------------------
//
// A relative change (d_ll_rel) as a signed percent, two
// decimals — the flow's increments are fractions of 1 %.
//
// Used by:
//   - readLadder, ForecastSection (below)
// -----------------------------------------------------------

function rel(value) {
  return formatPercent(value, { digits: 2, signed: true });
}







// -----------------------------------------------------------
// readLadder
// -----------------------------------------------------------
//
// The ladder in one sentence: the full model against the
// recalibrated price, then the flow's own part beyond price
// + tape (from robustness when it has the family, else the
// two log-losses' difference, without a CI). A log-loss the
// table leaves empty reads "—", and so does a difference it
// would be part of.
//
// Used by:
//   - ForecastSection (below)
// -----------------------------------------------------------

function readLadder(rows, flow) {

  const recal = rows.find((row) => row.model === 'recal');
  const full = rows.find((row) => row.model === 'gb_flow');
  const meta = rows.find((row) => row.model === 'gb_meta');
  if (!recal || !full) return null;

  const total = `Full model: log-loss ${fixedText(full.logloss, 4)} vs ${fixedText(recal.logloss, 4)} for the recalibrated price (${rel(full.d_ll_rel)})`;
  if (flow) return `${total}; the flow's own part beyond price and tape: ${formatLogLoss(flow.d_ll)} [${formatLogLoss(flow.d_ll_lo)}, ${formatLogLoss(flow.d_ll_hi)}] (${rel(flow.d_ll_rel)}).`;
  if (meta) {
    const own = isMissing(full.logloss) || isMissing(meta.logloss) ? null : full.logloss - meta.logloss;
    return `${total}; the flow's own part beyond price and tape: ${formatLogLoss(own)}.`;
  }
  return `${total}.`;
}







// -----------------------------------------------------------
// ForecastSection (default export)
// -----------------------------------------------------------
//
// `filters` carries fam and split; `robustness` is the
// root's robustness table (its flow tile reads it too).
//
// Used by:
//   - Signals
// -----------------------------------------------------------

export default function ForecastSection({ filters, robustness }) {

  const overall = useResultTable('signals', 'metrics_overall');
  const byPrice = useResultTable('signals', 'metrics_pricebin');
  const [view, setView] = useState('category');
  const { fam, split } = filters;


  const ladder = MODELS
    .map((model) => overall.rows.find((row) => row.fam === fam && row.split === split && row.model === model.value))
    .filter(Boolean)
    .map((row) => ({ ...row, label: MODELS.find((model) => model.value === row.model).label }));
  const flow = robustness.rows.find((row) => row.fam === fam && row.variant === 'main' && String(row.split) === split && row.ref === 'gb_meta');

  const categories = useMemo(() => robustness.rows
    .filter((row) => row.fam === fam && String(row.split) === split && row.ref === 'gb_meta' && row.variant.startsWith('main:') && !row.variant.startsWith('main:fresh'))
    .map((row) => ({ ...row, label: variantLabel(row.variant, categoryLabel) }))
    .sort((a, b) => a.d_ll - b.d_ll), [robustness.rows, fam, split]);

  const prices = byPrice.rows
    .filter((row) => row.fam === fam && row.model === 'gb_flow')
    .sort((a, b) => parseFloat(a.pbin.slice(1)) - parseFloat(b.pbin.slice(1)))
    .map((row) => ({ ...row, label: binLabel(row.pbin.replace(/[[)]/g, '').replace(', ', '-')) }));

  const statusOf = (table, rows) => (table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty');
  const second = view === 'category'
    ? { table: robustness, rows: categories }
    : { table: byPrice, rows: prices };
  const best = categories[0];
  const bestPrice = [...prices].sort((a, b) => a.d_ll - b.d_ll)[0];


  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
      <ChartCard
        title="Model ladder"
        subtitle={`Δ log-loss vs the recalibrated price · ${famLabel(fam)} · ${splitLabel(split)} · lower is better · 95% CI`}
        status={statusOf(overall, ladder)}
        height={Math.max(220, ladder.length * 36 + 44)}
        error={overall.error}
        onRetry={overall.refetch}
        takeaway={readLadder(ladder, flow)}
        table={ladder.length ? {
          rowKey: (row) => row.model,
          rows: ladder,
          columns: [
            { key: 'label', label: 'Model' },
            { key: 'logloss', label: 'Log-loss', align: 'right', render: (row) => fixedText(row.logloss, 4) },
            { key: 'd_ll', label: 'Δ vs baseline', align: 'right', render: (row) => (row.d_ll === null ? '—' : `${formatLogLoss(row.d_ll)} [${formatLogLoss(row.d_ll_lo)}, ${formatLogLoss(row.d_ll_hi)}]`) },
            { key: 'auc', label: 'AUC', align: 'right', render: (row) => fixedText(row.auc, 3) },
            { key: 'brier', label: 'Brier', align: 'right', render: (row) => fixedText(row.brier, 4) },
            { key: 'ece', label: 'ECE', align: 'right', render: (row) => fixedText(row.ece, 4) },
            { key: 'cal_slope', label: 'Slope', align: 'right', render: (row) => fixedText(row.cal_slope, 2) },
          ],
        } : null}
        note={`Tape — the market's own trade metadata (volume, momentum, spread, age); flow — the wallets' positions and flows. ${formatNumber(ladder[0]?.n)} rows, ${formatNumber(ladder[0]?.n_mkt)} markets.`}
      >
        <DotWhiskerChart
          name="Δ log-loss"
          data={ladder.filter((row) => row.model !== 'recal').map((row) => ({ label: row.label, value: row.d_ll, lo: row.d_ll_lo, hi: row.d_ll_hi, n: row.n }))}
          valueFormat={formatLogLoss}
          reference={{ value: 0 }}
          labelWidth={190}
        />
      </ChartCard>

      <ChartCard
        title={view === 'category' ? 'Where the flow helps: by category' : 'Where the model helps: by price'}
        subtitle={view === 'category'
          ? `Flow contribution beyond price and tape · ${famLabel(fam)} · ${splitLabel(split)} · 95% CI`
          : `Full model vs the recalibrated price · ${famLabel(fam)} · TEST · 95% CI`}
        actions={(
          <ToggleButtonGroup size="small" exclusive value={view} onChange={(event, next) => next && setView(next)} aria-label="View">
            {VIEWS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
          </ToggleButtonGroup>
        )}
        status={statusOf(second.table, second.rows)}
        height={Math.max(220, second.rows.length * 32 + 44)}
        error={second.table.error}
        onRetry={second.table.refetch}
        emptyTitle="No data for this selection"
        emptyText={view === 'category' ? 'The category breakdown was computed for the R and T families.' : undefined}
        takeaway={view === 'category'
          ? (best ? `The flow helps most in "${best.label}": ${formatLogLoss(best.d_ll)} [${formatLogLoss(best.d_ll_lo)}, ${formatLogLoss(best.d_ll_hi)}]; in ${categories.filter((row) => row.d_ll_lo <= 0 && row.d_ll_hi >= 0).length} of ${categories.length} categories it is not significant.` : null)
          : (bestPrice ? `The largest gain is when the price is ${bestPrice.label}: ${formatLogLoss(bestPrice.d_ll)} (${rel(bestPrice.d_ll_rel)}); that is where the price is worst calibrated.` : null)}
        table={second.rows.length ? {
          rowKey: (row) => row.label,
          rows: second.rows,
          columns: [
            { key: 'label', label: view === 'category' ? 'Category' : 'Price' },
            { key: 'n', label: 'Rows', align: 'right', render: (row) => formatNumber(row.n) },
            { key: 'd_ll', label: 'Δ log-loss', align: 'right', render: (row) => `${formatLogLoss(row.d_ll)} [${formatLogLoss(row.d_ll_lo)}, ${formatLogLoss(row.d_ll_hi)}]` },
            { key: 'd_ll_rel', label: 'Relative', align: 'right', render: (row) => rel(row.d_ll_rel) },
          ],
        } : null}
      >
        <DotWhiskerChart
          name="Δ log-loss"
          data={second.rows.map((row) => ({ label: row.label, value: row.d_ll, lo: row.d_ll_lo, hi: row.d_ll_hi, n: row.n }))}
          valueFormat={formatLogLoss}
          reference={{ value: 0 }}
          labelWidth={110}
        />
      </ChartCard>
    </div>
  );
}
