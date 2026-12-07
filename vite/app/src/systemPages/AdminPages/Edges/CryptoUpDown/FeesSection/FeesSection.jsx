// -----------------------------------------------------------
//  [*] CryptoUpDown — FeesSection
//
//  The fee regimes of the V1 exchange era, recovered from the
//  tape (an Alert says so first: since the V2 exchange,
//  2026-04-28, fees are read from chain fills and measured
//  nightly — regime B is NOT today's fee). V1 charges a
//  taker BUY's fee in outcome tokens, so a wallet that fully
//  exits keeps an exact residual — and the residual dates the
//  regimes:
//
//    none — fee-free (15m until 2026-01-06, 1h / 4h until
//           2026-03-05; 5m charged from its launch)
//    A    — 0.25·(p(1−p))² of notional, 1.56 % at p = 0.5
//    B    — 0.0722·(1−p), from 2026-03-31 on every horizon:
//           3.6 % at p = 0.5, about 7 % on long shots
//
//    fees_daily             — the daily median residual over
//                             the A curve (med_over_a) per
//                             horizon: ~0 without fees, 1 in A,
//                             2–4 in B (B / A depends on the
//                             price mix); days with n < 50 are
//                             left out. The regime start dates
//                             in the footer are read from the
//                             same series (first day ≥ 0.5 → A,
//                             ≥ 1.7 → B)
//    fees_residual_by_price — one month: the measured median
//                             fee per 5 % price bucket against
//                             the A curve (the `curve` column)
//                             and the B formula
//
//  The regime dating itself (regimeStarts, its thresholds and
//  the daily sample floor) lives in cryptoStats — the page's
//  fee tile reads it too.
//
//  Split into (root component last):
//
//    B_RATE         — the regime B coefficient (0.0722)
//    readStarts     — the regime-dating takeaway
//    readMonth      — the regime a month's mid-price fee matches
//    FeesSection    — the section (default export)
//
//  Used by:
//    - CryptoUpDown
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { Alert } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import LineChart from '@/components/Charts/LineChart/LineChart';
import DataTable from '@/components/DataTable/DataTable';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import useResultTable from '@/hooks/useResultTable';
import { EMPTY, formatNumber, formatPercent, formatPrice } from '@/utils/format';
import { horizonLabel } from '../../edgeLabels';
import { FEE_HORIZONS, MIN_DAY_FILLS, REGIME_B_FROM, regimeStarts } from '../cryptoStats';


// Regime B: fee = B_RATE · (1 − p) of notional
const B_RATE = 0.0722;







// -----------------------------------------------------------
// readStarts
// -----------------------------------------------------------
//
// The regime dating in one sentence: when B began (one date
// if every horizon switched the same day) and when A began,
// each date followed by the horizons that share it in
// brackets.
//
// Used by:
//   - FeesSection (below) — the timeline takeaway
// -----------------------------------------------------------

function readStarts(starts) {

  const grouped = (key) => {
    const byDate = new Map();
    for (const row of starts.filter((r) => r[key]).sort((a, b) => a[key].localeCompare(b[key]))) {
      byDate.set(row[key], [...(byDate.get(row[key]) ?? []), horizonLabel(row.horizon)]);
    }
    return [...byDate.entries()].map(([date, horizons]) => `${date} (${horizons.join(', ')})`).join(', ');
  };

  const bDates = new Set(starts.map((row) => row.b));
  const b = bDates.size === 1 && starts[0].b ? `Regime B (0.0722·(1−p)) on every horizon from ${starts[0].b}` : `Regime B (0.0722·(1−p)) from ${grouped('b') || EMPTY}`;
  const a = grouped('a');
  return a ? `${b}; regime A (0.25·(p(1−p))²) began on ${a}.` : `${b}.`;
}







// -----------------------------------------------------------
// readMonth
// -----------------------------------------------------------
//
// The regime a month's measured fee matches at p ≈ 0.5 (the
// two middle buckets): the measured median over the A curve,
// read with the same thresholds as the daily series.
//
// Used by:
//   - FeesSection (below) — the price-curve takeaway
// -----------------------------------------------------------

function readMonth(rows, month) {

  const middle = rows.filter((row) => row.p_bucket === '(0.45, 0.5]' || row.p_bucket === '(0.5, 0.55]');
  if (!middle.length) return null;

  const measured = middle.reduce((sum, row) => sum + row.n * row.median_ratio, 0) / middle.reduce((sum, row) => sum + row.n, 0);
  const ratio = measured / (middle.reduce((sum, row) => sum + row.n * row.curve, 0) / middle.reduce((sum, row) => sum + row.n, 0));

  let regime = 'between regimes (the regime changed that month)';
  if (ratio < 0.3) regime = 'almost no fees';
  else if (ratio >= 0.8 && ratio <= 1.25) regime = 'matches regime A (1.56%)';
  else if (ratio >= REGIME_B_FROM) regime = 'matches regime B (3.6%)';

  return `${month}: the measured fee at 50¢ is ${formatPercent(measured, { digits: 2 })} of volume — ${regime}.`;
}







// -----------------------------------------------------------
// FeesSection (default export)
// -----------------------------------------------------------
//
// `filters` carries horizon and period: the horizon picks
// the price curve (1d has no fee series — then 15m); the
// month select defaults to the latest month. `daily` is the
// root's fees_daily table (its fee tile reads it too).
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function FeesSection({ filters, daily }) {

  const byPrice = useResultTable('crypto_updown', 'fees_residual_by_price');
  const horizon = FEE_HORIZONS.includes(filters.horizon) ? filters.horizon : '15m';
  const [month, setMonth] = useState(null);


  const timeline = useMemo(() => {
    const byDate = new Map();
    for (const row of daily.rows) {
      if (row.n < MIN_DAY_FILLS || !FEE_HORIZONS.includes(row.horizon)) continue;
      const point = byDate.get(row.date) ?? { date: row.date };
      point[row.horizon] = row.med_over_a;
      point[`${row.horizon}_n`] = row.n;
      byDate.set(row.date, point);
    }
    return [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
  }, [daily.rows]);
  const starts = useMemo(() => regimeStarts(daily.rows), [daily.rows]);

  const months = useMemo(() => [...new Set(byPrice.rows.filter((row) => row.horizon === horizon).map((row) => row.month))].sort(), [byPrice.rows, horizon]);
  const shownMonth = months.includes(month) ? month : months[months.length - 1];
  const curveRows = byPrice.rows
    .filter((row) => row.horizon === horizon && row.month === shownMonth)
    .sort((a, b) => a.mean_p - b.mean_p)
    .map((row) => ({ ...row, b_curve: B_RATE * (1 - row.mean_p) }));

  const statusOf = (table, rows) => (table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty');
  const ratioFormat = (value) => (value === null || value === undefined ? EMPTY : `${Number(value).toFixed(2)}×`);
  const feeFormat = (value) => formatPercent(value, { digits: 1 });


  return (
    <div className="flex flex-col gap-4">
      <Alert severity="info" sx={{ borderRadius: '12px' }}>
        <b>These are the V1 exchange-era fees</b>, recovered from the fill tape (until 2026-04-28), not today&apos;s rate.
        Since the V2 exchange, fees are read straight from the chain fills and measured nightly: in the Up/Down markets
        in May — about 1.9% at the mid price, less later.
      </Alert>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
        <ChartCard
          title="Fee regimes from the fill tape"
          subtitle="Daily median: measured fee / regime-A curve · 0 — no fees, 1 — regime A"
          status={statusOf(daily, timeline)}
          height={300}
          error={daily.error}
          onRetry={daily.refetch}
          takeaway={starts.length ? readStarts(starts) : null}
          table={timeline.length ? {
            rowKey: (row) => row.date,
            rows: timeline,
            columns: [
              { key: 'date', label: 'Day' },
              ...FEE_HORIZONS.map((h) => ({ key: h, label: horizonLabel(h), align: 'right', render: (row) => ratioFormat(row[h]) })),
            ],
          } : null}
          footer={starts.length ? (
            <DataTable
              dense
              caption="Regime start dates"
              rows={starts}
              rowKey={(row) => row.horizon}
              columns={[
                { key: 'horizon', label: 'Horizon', render: (row) => horizonLabel(row.horizon) },
                { key: 'first', label: 'Data from', render: (row) => row.first },
                { key: 'freeUntil', label: 'Fee-free', render: (row) => (row.freeUntil ? `until ${row.freeUntil}` : 'no') },
                { key: 'a', label: 'A from', render: (row) => row.a ?? EMPTY },
                { key: 'b', label: 'B from', render: (row) => row.b ?? EMPTY },
              ]}
            />
          ) : null}
          note={`Shown: days with at least ${MIN_DAY_FILLS} fills by fully exited wallets. The B / A ratio depends on the price: 2.3 at 50¢, more for longshots.`}
        >
          <LineChart
            data={timeline}
            xKey="date"
            series={FEE_HORIZONS.map((h, index) => ({ key: h, name: horizonLabel(h), colorIndex: index }))}
            yFormat={ratioFormat}
            reference={{ y: 1, label: 'Regime A' }}
            curve="linear"
          />
        </ChartCard>

        <ChartCard
          title="Measured fee by price"
          subtitle={`${horizonLabel(horizon)} · ${shownMonth ?? EMPTY} · median per 5% price bin`}
          actions={months.length ? (
            <FilterSelect
              label="Month"
              value={shownMonth}
              onChange={setMonth}
              options={[...months].reverse().map((value) => ({ value, label: value }))}
              width={130}
            />
          ) : null}
          status={statusOf(byPrice, curveRows)}
          height={300}
          error={byPrice.error}
          onRetry={byPrice.refetch}
          takeaway={curveRows.length ? readMonth(curveRows, shownMonth) : null}
          table={curveRows.length ? {
            rowKey: (row) => row.p_bucket,
            rows: curveRows,
            columns: [
              { key: 'mean_p', label: 'Mean price', render: (row) => formatPrice(row.mean_p) },
              { key: 'n', label: 'n', align: 'right', render: (row) => formatNumber(row.n) },
              { key: 'median_ratio', label: 'Measured', align: 'right', render: (row) => formatPercent(row.median_ratio, { digits: 2 }) },
              { key: 'curve', label: 'A curve', align: 'right', render: (row) => formatPercent(row.curve, { digits: 2 }) },
              { key: 'b_curve', label: 'B curve', align: 'right', render: (row) => formatPercent(row.b_curve, { digits: 2 }) },
            ],
          } : null}
          note="Fee — the residual tokens as a share of volume; the SELL-side and 1 d market fees are only assumed in the study, and maker rebates are unknown."
        >
          <LineChart
            data={curveRows}
            xKey="mean_p"
            xType="number"
            xFormat={formatPrice}
            xDomain={[0, 1]}
            series={[
              { key: 'median_ratio', name: 'Measured', colorIndex: 0, dots: true },
              { key: 'curve', name: 'A: 0.25·(p(1−p))²', colorIndex: 1, dashed: true },
              { key: 'b_curve', name: 'B: 0.0722·(1−p)', colorIndex: 2, dashed: true },
            ]}
            yFormat={feeFormat}
            curve="linear"
          />
        </ChartCard>
      </div>
    </div>
  );
}
