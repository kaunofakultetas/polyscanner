// -----------------------------------------------------------
//  [*] Signals — FreshnessSection
//
//  The key result of the signals study: WHERE wallet flow
//  helps the forecast.
//
//    freshness — Δ log-loss of adding the flow (vs the model
//                on price + the market's own tape, gb_meta)
//                by the age of the market's last maker fill,
//                with the price-shape + tape increment beside
//                it for scale. Almost all of the flow's gain
//                sits in markets untouched for > 24 h; where a
//                market is actively trading (≤ 5 min) the
//                flow makes the forecast slightly WORSE — the
//                price already contains it
//    by_month  — the flow increment month by month (walk-
//                forward view): nothing in mid-2025,
//                significant every month from 2025-11
//
//  Both follow the page's family (R / T; U has no freshness
//  split) and — freshness only — the period.
//
//  Split into (root component last):
//
//    readFreshness    — the key chart's takeaway
//    significantSince — first month from which every month's
//                       CI stays below 0
//    FreshnessSection — the section (default export)
//
//  Used by:
//    - Signals
// -----------------------------------------------------------

import { useMemo } from 'react';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent } from '@/utils/format';
import { formatLogLoss } from '../../edgeLabels';
import { STALE_BUCKETS, famLabel, splitLabel } from '../signalsLabels';







// -----------------------------------------------------------
// readFreshness
// -----------------------------------------------------------
//
// The stalest and the freshest bucket in one sentence: the
// flow's gain where the price is old, and what it does where
// the market is trading.
//
// Used by:
//   - FreshnessSection (below)
// -----------------------------------------------------------

function readFreshness(rows) {

  const stale = rows.find((row) => row.stale === '>24h');
  const fresh = rows.find((row) => row.stale === '<=5m');
  if (!stale || !fresh) return null;

  const ci = (row) => `${formatLogLoss(row.flow)} [${formatLogLoss(row.flow_lo)}, ${formatLogLoss(row.flow_hi)}]`;
  let freshText = `is not significant (${formatLogLoss(fresh.flow)})`;
  if (fresh.flow_lo > 0) freshText = `even makes the forecast worse (${ci(fresh)})`;
  else if (fresh.flow_hi < 0) freshText = `helps (${ci(fresh)})`;

  return `In markets with no trade for > 24 h (${formatPercent(stale.share, { digits: 0 })} of rows), the flow improves log-loss by ${ci(stale)}; when the last trade is ≤ 5 min old, it ${freshText}: an active market's price already reflects the flow.`;
}







// -----------------------------------------------------------
// significantSince
// -----------------------------------------------------------
//
// The first month from which the flow increment's CI stays
// below 0 in every later month too; null if the last month
// is not significant.
//
// Used by:
//   - FreshnessSection (below) — the monthly takeaway
// -----------------------------------------------------------

function significantSince(rows) {

  let since = null;
  for (let i = rows.length - 1; i >= 0; i -= 1) {
    if (!(rows[i].d_ll_hi < 0)) break;
    since = rows[i].month;
  }
  return since;
}







// -----------------------------------------------------------
// FreshnessSection (default export)
// -----------------------------------------------------------
//
// `filters` carries fam and split; `freshness` is the root's
// freshness table (its stale-markets tile reads it too).
//
// Used by:
//   - Signals
// -----------------------------------------------------------

export default function FreshnessSection({ filters, freshness }) {

  const monthly = useResultTable('signals', 'by_month');
  const { fam, split } = filters;


  const buckets = useMemo(() => STALE_BUCKETS.map((bucket) => {
    const of = (increment) => freshness.rows.find((row) => row.fam === fam && row.split === split && row.stale === bucket.value && row.increment === increment);
    const [flow, meta, total] = [of('flow'), of('meta'), of('total')];
    if (!flow) return null;
    return {
      stale: bucket.value,
      label: `${bucket.label} · ${formatPercent(flow.share, { digits: 0 })}`,
      share: flow.share,
      n: flow.n,
      flow: flow.d_ll,
      flow_lo: flow.d_ll_lo,
      flow_hi: flow.d_ll_hi,
      meta: meta?.d_ll,
      meta_lo: meta?.d_ll_lo,
      meta_hi: meta?.d_ll_hi,
      total: total?.d_ll,
    };
  }).filter(Boolean), [freshness.rows, fam, split]);

  const months = monthly.rows
    .filter((row) => row.fam === fam && row.increment === 'flow')
    .sort((a, b) => a.month.localeCompare(b.month));
  const since = significantSince(months);

  const statusOf = (table, rows) => (table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty');
  const noU = 'Crypto Up/Down markets (U) trade without pause — there is no data for this breakdown; choose R or T.';


  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
      <ChartCard
        className="xl:col-span-7"
        title="Where the flow helps: by the age of the last trade"
        subtitle={`Δ log-loss from adding the wallet flow · ${famLabel(fam)} · ${splitLabel(split)} · lower is better · 95% CI`}
        status={statusOf(freshness, buckets)}
        height={320}
        error={freshness.error}
        onRetry={freshness.refetch}
        emptyTitle="No data for this selection"
        emptyText={fam === 'U' ? noU : undefined}
        takeaway={readFreshness(buckets)}
        table={buckets.length ? {
          rowKey: (row) => row.stale,
          rows: buckets,
          columns: [
            { key: 'label', label: 'Age · share of rows' },
            { key: 'n', label: 'Rows', align: 'right', render: (row) => formatNumber(row.n) },
            { key: 'flow', label: 'Flow', align: 'right', render: (row) => `${formatLogLoss(row.flow)} [${formatLogLoss(row.flow_lo)}, ${formatLogLoss(row.flow_hi)}]` },
            { key: 'meta', label: 'Price shape + tape', align: 'right', render: (row) => formatLogLoss(row.meta) },
            { key: 'total', label: 'Total vs baseline', align: 'right', render: (row) => formatLogLoss(row.total) },
          ],
        } : null}
        note="Flow — LightGBM with the wallet flow vs the same model without it; price shape + tape — that model vs the recalibrated price. Age — the time from the last maker fill to the decision."
      >
        <BarChart
          data={buckets}
          categoryKey="label"
          series={[
            { key: 'flow', name: 'Flow beyond price and tape', colorIndex: 0, errors: { lo: 'flow_lo', hi: 'flow_hi' } },
            { key: 'meta', name: 'Price shape + tape', colorIndex: 1, errors: { lo: 'meta_lo', hi: 'meta_hi' } },
          ]}
          valueFormat={formatLogLoss}
          reference={{ value: 0 }}
          categoryInterval="preserveStartEnd"
        />
      </ChartCard>

      <ChartCard
        className="xl:col-span-5"
        title="Flow contribution by month"
        subtitle={`Δ log-loss from adding the flow · ${famLabel(fam)} · walk-forward view · 95% CI`}
        status={statusOf(monthly, months)}
        height={320}
        error={monthly.error}
        onRetry={monthly.refetch}
        emptyTitle="No data for this selection"
        emptyText={fam === 'U' ? noU : undefined}
        takeaway={months.length ? (since ? `The flow improves the forecast every month from ${since} on (CI below 0); before that, not significantly.` : 'In the last month the flow\'s contribution is not significant.') : null}
        table={months.length ? {
          rowKey: (row) => row.month,
          rows: months,
          columns: [
            { key: 'month', label: 'Month' },
            { key: 'n', label: 'Rows', align: 'right', render: (row) => formatNumber(row.n) },
            { key: 'd_ll', label: 'Δ log-loss', align: 'right', render: (row) => `${formatLogLoss(row.d_ll)} [${formatLogLoss(row.d_ll_lo)}, ${formatLogLoss(row.d_ll_hi)}]` },
            { key: 'd_ll_rel', label: 'Relative', align: 'right', render: (row) => formatPercent(row.d_ll_rel, { digits: 2, signed: true }) },
          ],
        } : null}
      >
        <DotWhiskerChart
          name="Δ log-loss"
          orientation="vertical"
          data={months.map((row) => ({ label: row.month, value: row.d_ll, lo: row.d_ll_lo, hi: row.d_ll_hi, n: row.n }))}
          valueFormat={formatLogLoss}
          reference={{ value: 0 }}
          categoryInterval="preserveStartEnd"
        />
      </ChartCard>
    </div>
  );
}
