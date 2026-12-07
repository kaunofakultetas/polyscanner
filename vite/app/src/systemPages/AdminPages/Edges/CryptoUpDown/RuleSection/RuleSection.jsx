// -----------------------------------------------------------
//  [*] CryptoUpDown — RuleSection
//
//  Q5: the best out-of-sample rule — a stale-quote taker
//  picked from 80 variants on 15m TRAIN and tested once (the
//  q5_test table) — shown as what it is: MEASURED, not
//  tradable without sub-second infrastructure.
//
//    delay   — net return per $ (after the actual fee
//              schedule, net_sched, with CI) when fills can
//              come D = 2 / 4 / 6 / 8 s after the decision
//              (window W = 5 s): it is gone from 6 s on
//    month   — the same at D = 4 s by month: the 5m edge decays
//    asset   — the same by asset for one horizon: only BTC (and
//              the tiny DOGE / BNB books) holds up
//
//  The rule itself: when maker liquidity trades at least 0.20
//  below the tail-floored fair value (either side), take it,
//  one trade per window. Its headline numbers come from the
//  slice ALL, D = 4, W = 5.
//
//  q5_test comes from the page root (its rule tile reads it
//  too); findTest lives in cryptoStats for the same reason.
//
//  Split into (root component last):
//
//    DELAYS      — the D values of the delay chart
//    pct         — a return as a signed percent
//    readAssets  — the per-asset takeaway
//    RuleSection — the section (default export)
//
//  Used by:
//    - CryptoUpDown
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { Alert, ToggleButton, ToggleButtonGroup } from '@mui/material';
import WarningAmberRoundedIcon from '@mui/icons-material/WarningAmberRounded';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import { formatNumber, formatPercent, formatUsd } from '@/utils/format';
import { horizonLabel } from '../../edgeLabels';
import { findTest } from '../cryptoStats';


// Fill delays tested with the W = 5 s evidence window (s)
const DELAYS = [2, 4, 6, 8];







// -----------------------------------------------------------
// pct
// -----------------------------------------------------------
//
// A return per $ as a signed percent, one decimal.
//
// Used by:
//   - RuleSection (below)
// -----------------------------------------------------------

function pct(value) {
  return formatPercent(value, { digits: 1, signed: true });
}







// -----------------------------------------------------------
// readAssets
// -----------------------------------------------------------
//
// Which assets are reliably positive (CI above 0) and which
// reliably negative (below 0) for the shown horizon.
//
// Used by:
//   - RuleSection (below) — the asset takeaway
// -----------------------------------------------------------

function readAssets(rows) {

  const positive = rows.filter((row) => row.lo > 0).map((row) => row.label);
  const negative = rows.filter((row) => row.hi < 0).map((row) => row.label);
  const plus = positive.length ? `Reliably positive (CI above 0): ${positive.join(', ')}` : 'No asset is reliably positive';
  const minus = negative.length ? `reliably negative: ${negative.join(', ')}` : 'none is reliably negative';
  return `${plus}; ${minus}.`;
}







// -----------------------------------------------------------
// RuleSection (default export)
// -----------------------------------------------------------
//
// `table` = the root's q5_test table. Its own horizon toggle
// for the asset view (the rule was tested on 5m and 15m
// only).
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function RuleSection({ table }) {

  const [assetHorizon, setAssetHorizon] = useState('15m');
  const rows = table.rows;


  const delayData = useMemo(() => DELAYS.map((D) => {
    const entry = { label: `${D} s`, D };
    for (const horizon of ['5m', '15m']) {
      const row = findTest(rows, horizon, 'ALL', D, 5);
      if (!row) continue;
      entry[horizon] = row.net_sched;
      entry[`${horizon}_lo`] = row.net_sched_lo;
      entry[`${horizon}_hi`] = row.net_sched_hi;
      entry[`${horizon}_n`] = row.n_trades;
    }
    return entry;
  }), [rows]);

  // The month and asset views read each row's slice as text —
  // a row without one (a broken table) is in neither view
  // instead of taking the page down
  const monthData = useMemo(() => {
    const months = [...new Set(rows.filter((row) => String(row.slice).startsWith('month=')).map((row) => row.slice.slice(6)))].sort();
    return months.map((month) => {
      const entry = { label: month };
      for (const horizon of ['5m', '15m']) {
        const row = findTest(rows, horizon, `month=${month}`);
        if (!row) continue;
        entry[horizon] = row.net_sched;
        entry[`${horizon}_lo`] = row.net_sched_lo;
        entry[`${horizon}_hi`] = row.net_sched_hi;
      }
      return entry;
    });
  }, [rows]);

  const assetData = rows
    .filter((row) => row.horizon === assetHorizon && String(row.slice).startsWith('asset=') && Number(row.D) === 4 && Number(row.W) === 5)
    .map((row) => ({ label: row.slice.slice(6), value: row.net_sched, lo: row.net_sched_lo, hi: row.net_sched_hi, n: row.n_trades, usd: row.usd_per_day }))
    .sort((a, b) => b.usd - a.usd);


  const base15 = findTest(rows, '15m', 'ALL');
  const base5 = findTest(rows, '5m', 'ALL');
  const late15 = findTest(rows, '15m', 'ALL', 6);
  const late5 = findTest(rows, '5m', 'ALL', 6);
  const status = table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty';

  const delayTakeaway = base15 && base5 && late15 && late5
    ? `With a 4 s delay the rule nets ${pct(base15.net_sched)} (15 min) and ${pct(base5.net_sched)} (5 min) per $1; when the trade fills ≥ 6 s after the decision — ${pct(late15.net_sched)} and ${pct(late5.net_sched)}: the edge is gone.`
    : null;
  const first = monthData[0];
  const last = monthData[monthData.length - 1];
  const monthTakeaway = first?.['5m'] !== undefined && last?.['5m'] !== undefined
    ? `In the 5 min markets the net return fell from ${pct(first['5m'])} (${first.label}) to ${pct(last['5m'])} (${last.label}) — the edge is fading.`
    : null;

  const series = [
    { key: '5m', name: '5 min', colorIndex: 0, errors: { lo: '5m_lo', hi: '5m_hi' } },
    { key: '15m', name: '15 min', colorIndex: 1, errors: { lo: '15m_lo', hi: '15m_hi' } },
  ];


  return (
    <div className="flex flex-col gap-4">
      <Alert severity="warning" icon={<WarningAmberRoundedIcon />} sx={{ borderRadius: '12px' }}>
        <b>Measured, but not tradable without sub-second infrastructure.</b> It is a latency race: the edge depends on
        hitting a stale quote within a few seconds, it is concentrated in a few large trades and it is shrinking; in
        practice only a bot reacting to Binance could capture it, by pushing out the incumbents.
        {base15 && base5 && (
          <span className="block mt-1">
            In TEST (D = 4 s, W = 5 s): 15 min {pct(base15.net_sched)} per $1 ({formatUsd(base15.usd_per_day)} a day,
            {' '}{formatNumber(base15.n_trades)} trades); 5 min {pct(base5.net_sched)} ({formatUsd(base5.usd_per_day)} a day).
            The largest 1% of trades carry {formatPercent(base15.top1pct_pnl_share, { digits: 0 })} of the 15 min profit.
          </span>
        )}
      </Alert>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
        <ChartCard
          title="Return by delay"
          subtitle="Net return per $1 after the actual fees, by how many seconds later the trade fills · TEST"
          status={status}
          height={300}
          error={table.error}
          onRetry={table.refetch}
          takeaway={delayTakeaway}
          table={{
            rowKey: (row) => row.D,
            rows: delayData,
            columns: [
              { key: 'label', label: 'Delay D' },
              { key: '15m', label: '15 min', align: 'right', render: (row) => (row['15m'] === undefined ? '—' : `${pct(row['15m'])} [${pct(row['15m_lo'])}, ${pct(row['15m_hi'])}]`) },
              { key: '5m', label: '5 min', align: 'right', render: (row) => (row['5m'] === undefined ? '—' : `${pct(row['5m'])} [${pct(row['5m_lo'])}, ${pct(row['5m_hi'])}]`) },
            ],
          }}
          note="D — the seconds from the decision to the trades taken as evidence of liquidity; W = 5 s window. 95% CI."
        >
          <BarChart data={delayData} categoryKey="label" series={series} valueFormat={pct} reference={{ value: 0 }} />
        </ChartCard>

        <ChartCard
          title="Does the edge last?"
          subtitle="Net return per $1 by month · D = 4 s, W = 5 s · TEST"
          status={status}
          height={300}
          error={table.error}
          onRetry={table.refetch}
          takeaway={monthTakeaway}
          table={{
            rowKey: (row) => row.label,
            rows: monthData,
            columns: [
              { key: 'label', label: 'Month' },
              { key: '15m', label: '15 min', align: 'right', render: (row) => (row['15m'] === undefined ? '—' : `${pct(row['15m'])} [${pct(row['15m_lo'])}, ${pct(row['15m_hi'])}]`) },
              { key: '5m', label: '5 min', align: 'right', render: (row) => (row['5m'] === undefined ? '—' : `${pct(row['5m'])} [${pct(row['5m_lo'])}, ${pct(row['5m_hi'])}]`) },
            ],
          }}
        >
          <BarChart data={monthData} categoryKey="label" series={series} valueFormat={pct} reference={{ value: 0 }} />
        </ChartCard>
      </div>

      <ChartCard
        title="By asset"
        subtitle={`Net return per $1 · ${horizonLabel(assetHorizon)} · D = 4 s, W = 5 s · TEST · sorted by daily volume`}
        actions={(
          <ToggleButtonGroup size="small" exclusive value={assetHorizon} onChange={(event, next) => next && setAssetHorizon(next)} aria-label="Horizon">
            <ToggleButton value="15m" sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>15 min</ToggleButton>
            <ToggleButton value="5m" sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>5 min</ToggleButton>
          </ToggleButtonGroup>
        )}
        status={status === 'ready' && !assetData.length ? 'empty' : status}
        height={Math.max(180, assetData.length * 34 + 40)}
        error={table.error}
        onRetry={table.refetch}
        takeaway={assetData.length ? readAssets(assetData) : null}
        table={assetData.length ? {
          rowKey: (row) => row.label,
          rows: assetData,
          columns: [
            { key: 'label', label: 'Asset' },
            { key: 'value', label: 'Net return', align: 'right', render: (row) => `${pct(row.value)} [${pct(row.lo)}, ${pct(row.hi)}]` },
            { key: 'n', label: 'Trades', align: 'right', render: (row) => formatNumber(row.n) },
            { key: 'usd', label: 'Cost per day', align: 'right', render: (row) => formatUsd(row.usd) },
          ],
        } : null}
        note="The small DOGE and BNB books show large returns, but only a few hundred dollars of volume a day."
      >
        <DotWhiskerChart
          name="Net return"
          data={assetData}
          valueFormat={pct}
          reference={{ value: 0 }}
          labelWidth={60}
        />
      </ChartCard>
    </div>
  );
}
