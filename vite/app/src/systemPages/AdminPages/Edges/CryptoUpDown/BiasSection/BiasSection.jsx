// -----------------------------------------------------------
//  [*] CryptoUpDown — BiasSection
//
//  Q3: are there cheap biases — Up bias, clock effects,
//  window-to-window momentum?
//
//    q3_momentum  — P(Up | previous Up) − P(Up | previous Down)
//                   per horizon (the "diff" rows), in pp with
//                   CIs: 15m outcomes mean-revert, but the
//                   opening price prices most of it (the
//                   unpriced residual is quoted)
//    q3_hour /    — P(Up) by hour of day (ET) or weekday for
//    q3_dow         the page's horizon, with the CI band around
//                   50 %; the takeaway counts how many cells
//                   exclude 50 % against what chance alone gives
//                   at α = 5 % — no clock effect survives
//    q3_open_bias — the last pre-window price vs the outcome,
//                   per asset (bias in pp with CIs); 5m TRAIN
//                   has outcomes but no prices (5m first
//                   traded on 2026-02-12), so bias is null there
//
//  Every takeaway reads the CI of the selected horizon ×
//  period instead of asserting the 15m TEST result.
//
//  Split into (root component last):
//
//    WEEKDAYS     — the weekday tags by dow, Monday first
//    CLOCK_VIEWS  — hour / weekday toggle values
//    pp           — a probability difference as signed pp
//    ci           — an estimate with its CI, in pp
//    readMomentum — the reversal takeaway of one horizon
//    readOpenBias — the pooled pre-window bias takeaway
//    BiasSection  — the section (default export)
//
//  Used by:
//    - CryptoUpDown
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import LineChart from '@/components/Charts/LineChart/LineChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent, formatPp, formatPrice } from '@/utils/format';
import { HORIZONS, horizonLabel } from '../../edgeLabels';
import { periodLabel } from '../cryptoStats';


// Weekday labels, Monday first (pandas dayofweek)
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

// The clock chart's two views
const CLOCK_VIEWS = [
  { value: 'hour', label: 'Hour (ET)' },
  { value: 'dow', label: 'Weekday' },
];







// -----------------------------------------------------------
// pp
// -----------------------------------------------------------
//
// A probability difference as signed probability points.
//
// Used by:
//   - BiasSection (below)
// -----------------------------------------------------------

function pp(value) {
  return formatPp(value, { signed: true });
}







// -----------------------------------------------------------
// ci
// -----------------------------------------------------------
//
// An estimate with its 95 % CI in pp, the unit printed once:
// the signed estimate with its unit, then both bounds in
// square brackets without it.
//
// Used by:
//   - readMomentum, readOpenBias, BiasSection (below)
// -----------------------------------------------------------

function ci(value, lo, hi) {
  const bare = (v) => pp(v).replace(' pp', '');
  return `${pp(value)} [${bare(lo)}, ${bare(hi)}]`;
}







// -----------------------------------------------------------
// readMomentum
// -----------------------------------------------------------
//
// One q3_momentum "diff" row as a sentence: is there a
// reversal (CI below 0), a continuation (above 0) or
// nothing — and how much of it the opening price leaves
// unpriced (resid_*; null where there were no prices).
//
// Used by:
//   - BiasSection (below) — the reversal takeaway
// -----------------------------------------------------------

function readMomentum(row) {

  const effect = `${horizonLabel(row.horizon)}: ${ci(row.p_up, row.lo, row.hi)}`;
  if (row.lo <= 0 && row.hi >= 0) return `${effect} — no significant link between consecutive windows.`;

  const direction = row.hi < 0 ? 'an "Up" window is more often followed by "Down", and vice versa' : 'the direction tends to repeat';
  if (row.resid_y_minus_p === null) return `${effect} — ${direction}; there are no prices for this period, so how much of it is priced in is unknown.`;

  const resid = ci(row.resid_y_minus_p, row.resid_lo, row.resid_hi);
  const priced = row.resid_lo <= 0 && row.resid_hi >= 0
    ? `the opening price prices it in (the unpriced part ${resid} is not significant)`
    : `the opening price prices most of it in, ${resid} stays unpriced`;
  return `${effect} — ${direction}; ${priced}.`;
}







// -----------------------------------------------------------
// readOpenBias
// -----------------------------------------------------------
//
// The pooled ("ALL") q3_open_bias row as a sentence: the
// average pre-window price and whether it over- or
// under-prices Up (bias = price − outcome).
//
// Used by:
//   - BiasSection (below) — the pre-window takeaway
// -----------------------------------------------------------

function readOpenBias(row) {

  if (row.bias === null) return `No pre-window prices for this period; realized "Up" frequency ${formatPercent(row.p_up)} [${formatPercent(row.p_up_lo)}, ${formatPercent(row.p_up_hi)}].`;
  const verdict = row.bias_lo <= 0 && row.bias_hi >= 0 ? 'no "Up" bias' : row.bias > 0 ? '"Up" is overpriced' : '"Up" is underpriced';
  return `All assets pooled: mean pre-window price ${formatPrice(row.mean_p_open)}, realized "Up" frequency ${formatPercent(row.p_up)}, bias ${ci(row.bias, row.bias_lo, row.bias_hi)} — ${verdict}.`;
}







// -----------------------------------------------------------
// BiasSection (default export)
// -----------------------------------------------------------
//
// `filters` carries horizon and period from the page's
// filter row.
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function BiasSection({ filters }) {

  const momentum = useResultTable('crypto_updown', 'q3_momentum');
  const hours = useResultTable('crypto_updown', 'q3_hour');
  const weekdays = useResultTable('crypto_updown', 'q3_dow');
  const openBias = useResultTable('crypto_updown', 'q3_open_bias');
  const [clockView, setClockView] = useState('hour');


  const momentumRows = HORIZONS
    .map((h) => momentum.rows.find((row) => row.horizon === h.value && row.period === filters.period && String(row.prev) === 'diff'))
    .filter(Boolean);
  const focusMomentum = momentumRows.find((row) => row.horizon === filters.horizon) ?? momentumRows.find((row) => row.horizon === '15m');

  const clockTable = clockView === 'hour' ? hours : weekdays;
  const clockRows = useMemo(() => clockTable.rows
    .filter((row) => row.horizon === filters.horizon && row.period === filters.period)
    .sort((a, b) => (clockView === 'hour' ? a.hour_et - b.hour_et : a.dow - b.dow))
    .map((row) => ({
      label: clockView === 'hour' ? `${String(row.hour_et).padStart(2, '0')}` : WEEKDAYS[row.dow] ?? row.dow,
      p_up: row.p_up,
      lo: row.p_up_lo,
      hi: row.p_up_hi,
      n: row.n,
    })), [clockTable.rows, filters, clockView]);
  const outside = clockRows.filter((row) => row.lo > 0.5 || row.hi < 0.5).length;

  const assetRows = openBias.rows
    .filter((row) => row.horizon === filters.horizon && row.period === filters.period)
    .sort((a, b) => (a.asset === 'ALL' ? -1 : b.asset === 'ALL' ? 1 : a.asset.localeCompare(b.asset)));
  const biasRows = assetRows.filter((row) => row.bias !== null);
  const pooled = assetRows.find((row) => row.asset === 'ALL');

  const statusOf = (table, rows) => (table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty');


  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
        <ChartCard
          title="Reversal between consecutive windows"
          subtitle={`P(Up | previous Up) − P(Up | previous Down), pp · ${periodLabel(filters.period)}`}
          status={statusOf(momentum, momentumRows)}
          height={Math.max(180, momentumRows.length * 40 + 40)}
          error={momentum.error}
          onRetry={momentum.refetch}
          takeaway={focusMomentum ? readMomentum(focusMomentum) : null}
          table={momentumRows.length ? {
            rowKey: (row) => row.horizon,
            rows: momentumRows,
            columns: [
              { key: 'horizon', label: 'Horizon', render: (row) => horizonLabel(row.horizon) },
              { key: 'n', label: 'Windows', align: 'right', render: (row) => formatNumber(row.n) },
              { key: 'p_up', label: 'Difference', align: 'right', render: (row) => ci(row.p_up, row.lo, row.hi) },
              { key: 'resid', label: 'Unpriced', align: 'right', render: (row) => (row.resid_y_minus_p === null ? '—' : ci(row.resid_y_minus_p, row.resid_lo, row.resid_hi)) },
            ],
          } : null}
          note='A negative value — an "Up" window is more often followed by "Down", and vice versa; the effect is in the Binance price itself. Unpriced — the outcome minus the opening price; for 15 min the study estimates it below the fees. 95% CI.'
        >
          <DotWhiskerChart
            name="Difference"
            data={momentumRows.map((row) => ({ label: horizonLabel(row.horizon), value: row.p_up, lo: row.lo, hi: row.hi, n: row.n }))}
            valueFormat={pp}
            reference={{ value: 0 }}
            labelWidth={70}
          />
        </ChartCard>

        <ChartCard
          title='Before the window: is "Up" overpriced?'
          subtitle={`Last pre-window price − realized "Up" frequency, pp · ${horizonLabel(filters.horizon)} · ${periodLabel(filters.period)}`}
          status={statusOf(openBias, biasRows)}
          height={Math.max(180, biasRows.length * 32 + 40)}
          error={openBias.error}
          onRetry={openBias.refetch}
          emptyTitle="No pre-window prices"
          emptyText="5 min markets only started trading on 2026-02-12, so they have no prices in TRAIN — choose TEST."
          takeaway={pooled ? readOpenBias(pooled) : null}
          table={biasRows.length ? {
            rowKey: (row) => row.asset,
            rows: assetRows,
            columns: [
              { key: 'asset', label: 'Asset', render: (row) => (row.asset === 'ALL' ? 'All' : row.asset) },
              { key: 'n', label: 'Windows', align: 'right', render: (row) => formatNumber(row.n) },
              { key: 'p_up', label: 'P(Up)', align: 'right', render: (row) => formatPercent(row.p_up) },
              { key: 'n_open', label: 'With price', align: 'right', render: (row) => formatNumber(row.n_open) },
              { key: 'bias', label: 'Bias', align: 'right', render: (row) => (row.bias === null ? '—' : ci(row.bias, row.bias_lo, row.bias_hi)) },
            ],
          } : null}
        >
          <DotWhiskerChart
            name="Bias"
            data={biasRows.map((row) => ({ label: row.asset === 'ALL' ? 'All' : row.asset, value: row.bias, lo: row.bias_lo, hi: row.bias_hi, n: row.n_open }))}
            valueFormat={pp}
            reference={{ value: 0 }}
            labelWidth={60}
          />
        </ChartCard>
      </div>

      <ChartCard
        title="Are there time-of-day effects?"
        subtitle={`"Up" frequency by ${clockView === 'hour' ? 'hour (ET)' : 'weekday'} · ${horizonLabel(filters.horizon)} · ${periodLabel(filters.period)} · 95% CI band`}
        actions={(
          <ToggleButtonGroup size="small" exclusive value={clockView} onChange={(event, next) => next && setClockView(next)} aria-label="View">
            {CLOCK_VIEWS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
          </ToggleButtonGroup>
        )}
        status={statusOf(clockTable, clockRows)}
        height={280}
        error={clockTable.error}
        onRetry={clockTable.refetch}
        emptyTitle="No data for this horizon"
        emptyText="Time-of-day effects were computed for the 5 min, 15 min and 1 h markets."
        takeaway={clockRows.length ? `In ${outside} of ${clockRows.length} ${clockView === 'hour' ? 'hour' : 'day'}${clockRows.length === 1 ? '' : 's'} the CI excludes 50% — chance alone would give ~${(clockRows.length * 0.05).toFixed(1)}; the study's verdict: no time-of-day or weekday effect survives multiple testing.` : null}
        table={clockRows.length ? {
          rowKey: (row) => row.label,
          rows: clockRows,
          columns: [
            { key: 'label', label: clockView === 'hour' ? 'Hour (ET)' : 'Day' },
            { key: 'n', label: 'Windows', align: 'right', render: (row) => formatNumber(row.n) },
            { key: 'p_up', label: '"Up" frequency', align: 'right', render: (row) => `${formatPercent(row.p_up)} [${formatPercent(row.lo)}, ${formatPercent(row.hi)}]` },
          ],
        } : null}
        note="Hours in New York time (ET), as in the markets' windows. 144 cells across all horizons, the largest |z| = 3.35; the TRAIN and TEST hourly profiles correlate at most 0.34."
      >
        <LineChart
          data={clockRows}
          xKey="label"
          series={[{ key: 'p_up', name: '"Up" frequency', band: { lo: 'lo', hi: 'hi' } }]}
          yFormat={(value) => formatPercent(value, { digits: 0 })}
          reference={{ y: 0.5, label: '50%' }}
          curve="linear"
          dots
        />
      </ChartCard>
    </div>
  );
}
