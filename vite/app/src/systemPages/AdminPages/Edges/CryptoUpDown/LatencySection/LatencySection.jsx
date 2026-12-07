// -----------------------------------------------------------
//  [*] CryptoUpDown — LatencySection
//
//  Q2: how fast do up/down prices catch up with Binance, and
//  who collects the stale quotes?
//
//    q2_event_response — after a fair-value jump of ≥ 10 pp
//                        within 3 s, the share of the jump the
//                        market price has absorbed, second by
//                        second (−10 … +30 s), for 5m and 15m,
//                        with CI bands; t = 0 is the jump
//    q2_stale_fills    — the return per $ of takers who hit the
//                        stale side, by how long after the jump
//                        they traded (1–2 s … 21–30 s), with CIs
//
//  The takeaways are computed from the page's period: the
//  absorption at 2 / 4 / 6 s, the time to half absorption
//  (linear between the seconds around 50 %) and the pick-off
//  return of the fastest and a slow bucket. On-chain block
//  time lags the off-chain match, so every latency here is an
//  upper bound — the note says so.
//
//  Both tables come from the page root (its tiles read them
//  too); halfLife lives in cryptoStats for the same reason.
//
//  Split into (root component last):
//
//    BUCKETS        — the delay buckets in order
//    LatencySection — the section (default export)
//
//  Used by:
//    - CryptoUpDown
// -----------------------------------------------------------

import { useMemo } from 'react';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import LineChart from '@/components/Charts/LineChart/LineChart';
import { formatPercent, formatUsd } from '@/utils/format';
import { halfLife, periodLabel } from '../cryptoStats';


// The pick-off delay buckets, fastest first
const BUCKETS = ['1-2s', '3-4s', '5-6s', '7-10s', '11-20s', '21-30s'];







// -----------------------------------------------------------
// LatencySection (default export)
// -----------------------------------------------------------
//
// `filters` carries horizon and period; both charts compare
// 5m and 15m (the only horizons measured at second
// resolution), so only the period applies. `events` and
// `stale` are the root's q2_event_response and
// q2_stale_fills tables.
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function LatencySection({ filters, events, stale }) {

  const period = filters.period;


  const { curve, fifteen, five } = useMemo(() => {
    const rows = events.rows.filter((row) => row.period === period);
    const lags = [...new Set(rows.map((row) => row.lag_s))].sort((a, b) => a - b);
    const points = lags.map((lag) => {
      const point = { lag_s: lag };
      for (const horizon of ['5m', '15m']) {
        const row = rows.find((r) => r.horizon === horizon && r.lag_s === lag);
        point[horizon] = row ? row.absorbed : null;
        point[`${horizon}_lo`] = row ? row.abs_lo : null;
        point[`${horizon}_hi`] = row ? row.abs_hi : null;
      }
      return point;
    });
    const of = (horizon) => rows.filter((row) => row.horizon === horizon).sort((a, b) => a.lag_s - b.lag_s);
    return { curve: points, fifteen: of('15m'), five: of('5m') };
  }, [events.rows, period]);

  const buckets = useMemo(() => BUCKETS.map((bucket) => {
    const entry = { bucket, label: bucket.replace('-', '–').replace('s', ' s') };
    for (const horizon of ['5m', '15m']) {
      const row = stale.rows.find((r) => r.horizon === horizon && r.period === period && r.bucket === bucket);
      if (!row) continue;
      entry[horizon] = row.pnl_per_usd;
      entry[`${horizon}_lo`] = row.pnl_lo;
      entry[`${horizon}_hi`] = row.pnl_hi;
      entry[`${horizon}_usd`] = row.usd_taker_cost;
    }
    return entry;
  }).filter((entry) => entry['15m'] !== undefined || entry['5m'] !== undefined), [stale.rows, period]);


  const at = (lag) => fifteen.find((row) => row.lag_s === lag)?.absorbed;
  const half = halfLife(fifteen);
  const halfFive = halfLife(five);
  const absorbedTakeaway = fifteen.length
    ? `After a ≥ 10 pp fair-value jump the 15 min market prices in ${formatPercent(at(2), { digits: 0 })} within 2 s, ${formatPercent(at(4), { digits: 0 })} within 4 s, ${formatPercent(at(6), { digits: 0 })} within 6 s${half !== null ? `; half the jump within ~${half.toFixed(1)} s${halfFive !== null ? ` (5 min: ~${halfFive.toFixed(1)} s)` : ''}` : ''}.`
    : null;

  const fastest = buckets.find((entry) => entry.bucket === '1-2s');
  const slow = buckets.find((entry) => entry.bucket === '11-20s');
  const staleTakeaway = fastest?.['15m'] !== undefined
    ? `Takers who hit a stale quote within 1–2 s earned ${formatPercent(fastest['15m'], { signed: true })} per $1 (15 min)${slow?.['15m'] !== undefined ? `; after 11–20 s only ${formatPercent(slow['15m'], { signed: true })}` : ''}.`
    : null;

  const pct0 = (value) => formatPercent(value, { digits: 0 });
  const pctSigned = (value) => formatPercent(value, { digits: 0, signed: true });


  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
      <ChartCard
        title="How fast the price catches up with Binance"
        subtitle={`Share of a fair-value jump priced in · ${periodLabel(period)} · 95% CI`}
        status={events.loading ? 'loading' : events.error ? 'error' : curve.length ? 'ready' : 'empty'}
        height={320}
        error={events.error}
        onRetry={events.refetch}
        takeaway={absorbedTakeaway}
        table={curve.length ? {
          rowKey: (row) => row.lag_s,
          rows: curve.filter((row) => row.lag_s >= 0),
          columns: [
            { key: 'lag_s', label: 'After the jump', render: (row) => `${row.lag_s} s` },
            { key: '15m', label: '15 min', align: 'right', render: (row) => pct0(row['15m']) },
            { key: '5m', label: '5 min', align: 'right', render: (row) => pct0(row['5m']) },
          ],
        } : null}
        note="Time is the chain's block time, which lags the off-chain match of the trade, so every latency is an upper bound."
      >
        <LineChart
          data={curve}
          xKey="lag_s"
          xType="number"
          xFormat={(value) => `${value} s`}
          series={[
            { key: '5m', name: '5 min', colorIndex: 0, band: { lo: '5m_lo', hi: '5m_hi' } },
            { key: '15m', name: '15 min', colorIndex: 1, band: { lo: '15m_lo', hi: '15m_hi' } },
          ]}
          yFormat={pct0}
          yDomain={[-0.25, 1]}
          yTicks={[-0.25, 0, 0.25, 0.5, 0.75, 1]}
          reference={{ y: 0.5, label: '50%' }}
          referenceX={{ x: 0, label: 'jump' }}
          curve="linear"
        />
      </ChartCard>

      <ChartCard
        title="Who picks off the stale quotes"
        subtitle={`Takers' return per $1 by delay after the jump · ${periodLabel(period)} · before fees`}
        status={stale.loading ? 'loading' : stale.error ? 'error' : buckets.length ? 'ready' : 'empty'}
        height={320}
        error={stale.error}
        onRetry={stale.refetch}
        takeaway={staleTakeaway}
        table={buckets.length ? {
          rowKey: (row) => row.bucket,
          rows: buckets,
          columns: [
            { key: 'label', label: 'Delay' },
            { key: '15m', label: '15 min', align: 'right', render: (row) => (row['15m'] === undefined ? '—' : `${pctSigned(row['15m'])} [${pctSigned(row['15m_lo'])}, ${pctSigned(row['15m_hi'])}]`) },
            { key: '15m_usd', label: 'Volume', align: 'right', render: (row) => formatUsd(row['15m_usd']) },
            { key: '5m', label: '5 min', align: 'right', render: (row) => (row['5m'] === undefined ? '—' : `${pctSigned(row['5m'])} [${pctSigned(row['5m_lo'])}, ${pctSigned(row['5m_hi'])}]`) },
          ],
        } : null}
        note="Return per $1 of taker cost, valued when the market resolves; 95% CI. After 10 s the edge all but disappears."
      >
        <BarChart
          data={buckets}
          categoryKey="label"
          series={[
            { key: '5m', name: '5 min', colorIndex: 0, errors: { lo: '5m_lo', hi: '5m_hi' } },
            { key: '15m', name: '15 min', colorIndex: 1, errors: { lo: '15m_lo', hi: '15m_hi' } },
          ]}
          valueFormat={pctSigned}
          reference={{ value: 0 }}
          categoryInterval="preserveStartEnd"
        />
      </ChartCard>
    </div>
  );
}
