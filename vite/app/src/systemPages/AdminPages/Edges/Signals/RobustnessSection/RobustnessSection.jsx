// -----------------------------------------------------------
//  [*] Signals — RobustnessSection
//
//  Is the flow increment robust? The study's refits with
//  frozen settings (robustness, ref = gb_meta: the flow's gain
//  beyond price + tape), for the page's family × period:
//
//    - other skilled sets: top 10 %, top 1 %, without market-
//      maker-like wallets, without hyperactive ones — the
//      stricter the set, the LESS it carries
//    - the flow split into its skill-labelled and generic parts
//      — generic flow alone makes the forecast worse
//    - walk-forward periods (their own period, not the filter's)
//      — nothing in 2025 H1, significant from 2025 H2 on
//
//  Split into (root component last):
//
//    readRobustness    — the takeaway
//    RobustnessSection — the section (default export)
//
//  Used by:
//    - Signals
// -----------------------------------------------------------


import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import { categoryLabel } from '@/utils/constants';
import { formatNumber, formatPercent } from '@/utils/format';
import { formatLogLoss } from '../../edgeLabels';
import { VARIANTS, famLabel, splitLabel, variantLabel } from '../signalsLabels';







// -----------------------------------------------------------
// readRobustness
// -----------------------------------------------------------
//
// The headline increment against the stricter sets and the
// generic-only flow, in one sentence; the conclusion ("the
// skill label carries it") only when this family × period
// shows it (generic flow hurts, top 1 % carries less).
//
// Used by:
//   - RobustnessSection (below)
// -----------------------------------------------------------

function readRobustness(rows) {

  const main = rows.find((row) => row.variant === 'main');
  const top1 = rows.find((row) => row.variant === 'set=top1');
  const generic = rows.find((row) => row.variant === 'only=generic');
  if (!main) return null;

  const parts = [`Main flow: ${formatLogLoss(main.d_ll)}`];
  if (top1) parts.push(`the narrower top 1% set — only ${formatLogLoss(top1.d_ll)}`);
  if (generic) parts.push(generic.d_ll_lo > 0 ? `generic flow alone makes the forecast worse (${formatLogLoss(generic.d_ll)})` : `generic flow alone — ${formatLogLoss(generic.d_ll)}`);
  const skillCarries = generic && generic.d_ll_lo > 0 && top1 && top1.d_ll > main.d_ll;
  return skillCarries
    ? `${parts.join('; ')}: it is the skill-labeled flow that carries the information, and a stricter selection does not add to it.`
    : `${parts.join('; ')}.`;
}







// -----------------------------------------------------------
// RobustnessSection (default export)
// -----------------------------------------------------------
//
// `filters` carries fam and split; `robustness` is the
// root's table. Walk-forward rows are matched by their own
// period.
//
// Used by:
//   - Signals
// -----------------------------------------------------------

export default function RobustnessSection({ filters, robustness }) {

  const { fam, split } = filters;

  const rows = VARIANTS
    .map((variant) => robustness.rows.find((row) => (
      row.fam === fam && row.variant === variant.value && row.ref === 'gb_meta'
      && (variant.value.startsWith('wf=') || String(row.split) === split)
    )))
    .filter(Boolean)
    .map((row) => ({ ...row, label: variantLabel(row.variant, categoryLabel) }));


  return (
    <ChartCard
      title="Is the result robust?"
      subtitle={`Flow contribution beyond price and tape, Δ log-loss · ${famLabel(fam)} · ${splitLabel(split)} (walk-forward test — its own periods) · 95% CI`}
      status={robustness.loading ? 'loading' : robustness.error ? 'error' : rows.length ? 'ready' : 'empty'}
      height={Math.max(240, rows.length * 30 + 44)}
      error={robustness.error}
      onRetry={robustness.refetch}
      emptyTitle="No data for this selection"
      emptyText="The robustness tests were run for the R and T families."
      takeaway={readRobustness(rows)}
      table={rows.length ? {
        rowKey: (row) => row.variant,
        rows,
        columns: [
          { key: 'label', label: 'Variant' },
          { key: 'split', label: 'Period', render: (row) => splitLabel(row.split) },
          { key: 'n', label: 'Rows', align: 'right', render: (row) => formatNumber(row.n) },
          { key: 'd_ll', label: 'Δ log-loss', align: 'right', render: (row) => `${formatLogLoss(row.d_ll)} [${formatLogLoss(row.d_ll_lo)}, ${formatLogLoss(row.d_ll_hi)}]` },
          { key: 'd_ll_rel', label: 'Relative', align: 'right', render: (row) => formatPercent(row.d_ll_rel, { digits: 2, signed: true }) },
        ],
      } : null}
      note="Every variant was refit with frozen settings; the set variants lack three taker-flow columns (computed for the main set only) — a small handicap."
    >
      <DotWhiskerChart
        name="Δ log-loss"
        data={rows.map((row) => ({ label: row.label, value: row.d_ll, lo: row.d_ll_lo, hi: row.d_ll_hi, n: row.n }))}
        valueFormat={formatLogLoss}
        reference={{ value: 0 }}
        labelWidth={230}
      />
    </ChartCard>
  );
}
