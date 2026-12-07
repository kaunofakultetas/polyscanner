// -----------------------------------------------------------
//  [*] CryptoUpDown — EfficiencyMonitor
//
//  The study's daily efficiency monitor (research/
//  crypto_updown P5), recomputed every night for the days
//  whose fills are fully ingested:
//
//    GET /django/api/updown/efficiency?asset=&horizon=&days=
//
//  The answer carries `days` and the rows, newest day first,
//  each with its day, asset and horizon plus windows, events,
//  absorbed_2, absorbed_4, absorbed_6, absorbed_30,
//  pickoff_usd, pickoff_pnl_per_usd, taker_usd,
//  mispriced_share_05, mispriced_share_20 and computed_at.
//
//  An event is a fair-value jump (|ΔFV over 3 s| ≥ 0.10 with a
//  market price ≤ 10 s old). Per day × asset × horizon: how
//  much of the jump the market price absorbed after 2 / 4 /
//  6 / 30 s (research TEST: 15 / 62 / 84 / 95 %), the taker
//  cost bought in the jump direction 1–10 s after an event
//  (the "pick-off") and its PnL per $ at resolution, and the
//  share of all taker cost executed ≥ 0.05 / 0.20 better than
//  the same-second fair value (TEST: 13–14 % / 0.7–1.7 %).
//  Faster absorption and a falling pick-off return would mean
//  the edge is closing.
//
//  With several assets / horizons in the filter a day's rows
//  are pooled: sums for counts and USD, taker-cost weights for
//  the mispriced shares, pick-off-cost weights for its PnL
//  per $, event weights for absorption (an approximation of
//  the ratio of sums — the note says so). The table lists
//  every row as published. Empty until the first nightly run
//  (05:40 local) — the panel says so.
//
//  Split into (root component last):
//
//    DAYS              — the period options
//    LAGS              — the absorption lags and their TEST values
//    ratio             — Σ weight·value / Σ weight
//    poolDays          — rows → one pooled row per day, oldest first
//    EfficiencyMonitor — the panel (default export)
//
//  Used by:
//    - CryptoUpDown — its "Monitoring" section
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';

import Panel from '@/components/Admin/Widget/Panel';
import StatTile from '@/components/Admin/Widget/StatTile';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import LineChart from '@/components/Charts/LineChart/LineChart';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { UPDOWN_ASSETS } from '@/utils/constants';
import { EMPTY, formatNumber, formatPercent, formatUsd } from '@/utils/format';
import { formatDateTime } from '@/utils/timestamps';
import { horizonLabel } from '../../edgeLabels';


// The period options (days back; the API allows 1…180)
const DAYS = [
  { value: 7, label: '7 d' },
  { value: 30, label: '30 d' },
  { value: 90, label: '90 d' },
  { value: 180, label: '180 d' },
];

// The absorption lags (s) with the study's TEST values
const LAGS = [
  { lag: 2, key: 'absorbed_2', test: 0.15 },
  { lag: 4, key: 'absorbed_4', test: 0.62 },
  { lag: 6, key: 'absorbed_6', test: 0.84 },
  { lag: 30, key: 'absorbed_30', test: 0.95 },
];







// -----------------------------------------------------------
// ratio
// -----------------------------------------------------------
//
// A weighted mean from its running sums [Σ w·v, Σ w]; null
// without weight.
//
// Used by:
//   - poolDays (below)
// -----------------------------------------------------------

function ratio([sum, weight]) {
  return weight > 0 ? sum / weight : null;
}







// -----------------------------------------------------------
// poolDays
// -----------------------------------------------------------
//
// The rows in view → one row per day (oldest first): counts
// and USD summed, the mispriced shares weighted by taker
// cost, the pick-off PnL per $ by pick-off cost, absorption
// by events; `pooled` marks a day made of several rows.
//
// Used by:
//   - EfficiencyMonitor (below) — tiles and charts
// -----------------------------------------------------------

function poolDays(rows) {

  const days = new Map();
  const add = (sums, value, weight) => {
    if (value === null || value === undefined || !(weight > 0)) return;
    sums[0] += value * weight;
    sums[1] += weight;
  };

  for (const row of rows) {
    if (!days.has(row.day)) {
      days.set(row.day, { day: row.day, parts: 0, windows: 0, events: 0, pickoff_usd: 0, taker_usd: 0, absorbed: LAGS.map(() => [0, 0]), pnl: [0, 0], m05: [0, 0], m20: [0, 0] });
    }
    const day = days.get(row.day);
    day.parts += 1;
    day.windows += row.windows ?? 0;
    day.events += row.events ?? 0;
    day.pickoff_usd += row.pickoff_usd ?? 0;
    day.taker_usd += row.taker_usd ?? 0;
    LAGS.forEach((lag, index) => add(day.absorbed[index], row[lag.key], row.events));
    add(day.pnl, row.pickoff_pnl_per_usd, row.pickoff_usd);
    add(day.m05, row.mispriced_share_05, row.taker_usd);
    add(day.m20, row.mispriced_share_20, row.taker_usd);
  }

  return [...days.values()]
    .sort((a, b) => a.day.localeCompare(b.day))
    .map((day) => ({
      day: day.day,
      pooled: day.parts > 1,
      windows: day.windows,
      events: day.events,
      pickoff_usd: day.pickoff_usd,
      taker_usd: day.taker_usd,
      ...Object.fromEntries(LAGS.map((lag, index) => [lag.key, ratio(day.absorbed[index])])),
      pickoff_pnl_per_usd: ratio(day.pnl),
      mispriced_share_05: ratio(day.m05),
      mispriced_share_20: ratio(day.m20),
    }));
}







// -----------------------------------------------------------
// EfficiencyMonitor (default export)
// -----------------------------------------------------------
//
// Its own filters (asset, horizon, period) on the page, then
// either the empty state or: the latest day's tiles,
// absorption by day, pick-off returns and mispriced shares
// by day, and a panel with every row — cards directly under
// the section heading, like the study's sections.
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function EfficiencyMonitor() {

  const [asset, setAsset] = useState('');
  const [horizon, setHorizon] = useState('');
  const [days, setDays] = useState(30);

  const { data, loadingData, error, refetch } = useFetchData(apiUrl('/updown/efficiency', { asset: asset || null, horizon: horizon || null, days }));
  const rows = useMemo(() => data?.rows ?? [], [data]);
  const pooled = useMemo(() => poolDays(rows), [rows]);


  const last = pooled[pooled.length - 1];
  const anyPooled = pooled.some((day) => day.pooled);
  const pct = (value, digits = 0) => formatPercent(value, { digits });
  const signedPct = (value) => formatPercent(value, { digits: 1, signed: true });
  const dayLabel = (day) => String(day).slice(5);
  const scope = `${asset ? asset.toUpperCase() : 'all assets'} · ${horizon ? horizonLabel(horizon) : 'all horizons'}`;

  const period = pooled.reduce((sums, day) => ({
    pickoff: sums.pickoff + day.pickoff_usd,
    pnl: sums.pnl + (day.pickoff_pnl_per_usd ?? 0) * day.pickoff_usd,
    pnlWeight: sums.pnlWeight + (day.pickoff_pnl_per_usd === null ? 0 : day.pickoff_usd),
  }), { pickoff: 0, pnl: 0, pnlWeight: 0 });
  const periodPnl = period.pnlWeight > 0 ? period.pnl / period.pnlWeight : null;

  // Absorption can overshoot (> 100 %) or reverse (< 0): widen
  // the 0–100 % axis only when the data leave it
  const absorbedValues = pooled.flatMap((day) => LAGS.map((lag) => day[lag.key])).filter((value) => value !== null && value !== undefined);
  const absorbedDomain = [Math.min(0, ...absorbedValues), Math.max(1, ...absorbedValues)];
  const absorbedTicks = absorbedDomain[0] === 0 && absorbedDomain[1] === 1 ? [0, 0.25, 0.5, 0.75, 1] : undefined;

  const absorbedTakeaway = last
    ? `${last.day}: ${pct(last.absorbed_2)} of the Binance jump absorbed within 2 s, ${pct(last.absorbed_4)} within 4 s, ${pct(last.absorbed_30)} within 30 s (study TEST: 15%, 62%, 95%).`
    : null;
  const pickoffTakeaway = pooled.length
    ? `Over ${pooled.length} d, takers bought ${formatUsd(period.pickoff)} in the direction of the jump within 1–10 s; their return to resolution: ${periodPnl === null ? EMPTY : signedPct(periodPnl)} per $1.`
    : null;
  const mispricedTakeaway = last
    ? `${last.day}: ${pct(last.mispriced_share_05, 1)} of taker volume filled ≥ 0.05 better than the fair value (TEST 13–14%), ≥ 0.20 better — ${pct(last.mispriced_share_20, 1)} (TEST 0.7–1.7%).`
    : null;


  const filtersRow = (
    <div className="flex flex-wrap items-center gap-3">
      <FilterSelect label="Asset" value={asset} onChange={setAsset} options={[{ value: '', label: 'All' }, ...UPDOWN_ASSETS]} width={150} />
      <FilterSelect
        label="Horizon"
        value={horizon}
        onChange={setHorizon}
        options={[{ value: '', label: 'All' }, { value: '5m', label: '5 min' }, { value: '15m', label: '15 min' }, { value: '4h', label: '4 h' }]}
        width={130}
      />
      <FilterSelect label="Period" value={days} onChange={(value) => setDays(Number(value))} options={DAYS} width={120} />
      <span className="text-xs text-gray-500">Resolved windows by UTC day · {scope}</span>
    </div>
  );


  return (
    <div className="flex flex-col gap-4">
      {filtersRow}

      {error && !data && <QueryError error={error} onRetry={refetch} />}
      {!data && loadingData && <Panel><PageLoading label="Loading the monitor…" minHeight={180} /></Panel>}

      {data && rows.length === 0 && (
        <Panel>
          <EmptyState tone="pending" icon={HourglassTopRoundedIcon} title="No monitoring data yet">
            The measures are computed every night (05:40 local time) for the days whose fills are fully loaded. The first
            results appear after the first run{asset || horizon ? ' — or there are no days for the chosen filters yet' : ''}.
          </EmptyState>
        </Panel>
      )}

      {data && rows.length > 0 && (
        <>
          <div className="grid grid-cols-1 min-[480px]:grid-cols-2 xl:grid-cols-4 gap-x-6 gap-y-5">
            <StatTile label="Events" value={formatNumber(last.events)} sub={`${last.day} · fair-value jumps with a fresh price · ${formatNumber(last.windows)} resolved windows`} />
            <StatTile label="Absorbed within 4 s" value={pct(last.absorbed_4)} sub={`Share of the Binance jump · study TEST 62%${last.pooled ? ' · event-weighted' : ''}`} />
            <StatTile label="Pick-off return" value={<SignedValue value={last.pickoff_pnl_per_usd} format="percent" />} sub={`Per $1 to resolution · picked off ${formatUsd(last.pickoff_usd)}`} />
            <StatTile label="Better than fair value" value={pct(last.mispriced_share_05, 1)} sub={`Taker volume ≥ 0.05 better · TEST 13–14% · ≥ 0.20: ${pct(last.mispriced_share_20, 1)}`} />
          </div>

          <ChartCard
            title="How much of a Binance jump the market absorbs"
            subtitle={`Share of a fair-value jump absorbed after 2 / 4 / 6 / 30 s, by day · ${scope}`}
            status="ready"
            height={300}
            takeaway={absorbedTakeaway}
            table={{
              rowKey: (row) => row.day,
              rows: [...pooled].reverse(),
              columns: [
                { key: 'day', label: 'Day' },
                { key: 'events', label: 'Events', align: 'right', render: (row) => formatNumber(row.events) },
                ...LAGS.map((lag) => ({ key: lag.key, label: `${lag.lag} s`, align: 'right', render: (row) => pct(row[lag.key]) })),
              ],
            }}
            note={`An event is a fair-value jump of ≥ 0.10 within 3 s while the market price is at most 10 s old. Study TEST: ${LAGS.map((lag) => `${lag.lag} s — ${pct(lag.test)}`).join(', ')}.${anyPooled ? ' Days of several assets or horizons are pooled as an event-weighted mean.' : ''}`}
          >
            <LineChart
              data={pooled}
              xKey="day"
              xFormat={dayLabel}
              series={LAGS.map((lag, index) => ({ key: lag.key, name: `After ${lag.lag} s`, colorIndex: index }))}
              yFormat={(value) => pct(value)}
              yDomain={absorbedDomain}
              yTicks={absorbedTicks}
              dots={pooled.length <= 14}
              curve="linear"
            />
          </ChartCard>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
            <ChartCard
              title="Stale-quote pick-offs"
              subtitle="Taker buys in the direction of the jump within 1–10 s of an event: return per $1 to resolution, by day"
              status={pooled.some((day) => day.pickoff_pnl_per_usd !== null) ? 'ready' : 'empty'}
              height={260}
              takeaway={pickoffTakeaway}
              table={{
                rowKey: (row) => row.day,
                rows: [...pooled].reverse(),
                columns: [
                  { key: 'day', label: 'Day' },
                  { key: 'pickoff_usd', label: 'Picked off', align: 'right', render: (row) => formatUsd(row.pickoff_usd) },
                  { key: 'pickoff_pnl_per_usd', label: 'Return per $1', align: 'right', render: (row) => <SignedValue value={row.pickoff_pnl_per_usd} format="percent" /> },
                  { key: 'taker_usd', label: 'All taker volume', align: 'right', render: (row) => formatUsd(row.taker_usd) },
                ],
              }}
              note="Picked off — the taker cost paid in the direction of the jump; return — its realized PnL at resolution divided by that cost."
            >
              <BarChart
                data={pooled}
                categoryKey="day"
                categoryFormat={dayLabel}
                series={[{ key: 'pickoff_pnl_per_usd', name: 'Return per $1' }]}
                diverging
                valueFormat={signedPct}
                reference={{ value: 0 }}
                categoryInterval="preserveStartEnd"
              />
            </ChartCard>

            <ChartCard
              title="Trades better than fair value"
              subtitle="Share of taker volume filled ≥ 0.05 and ≥ 0.20 better than that second's fair value, by day"
              status="ready"
              height={260}
              takeaway={mispricedTakeaway}
              table={{
                rowKey: (row) => row.day,
                rows: [...pooled].reverse(),
                columns: [
                  { key: 'day', label: 'Day' },
                  { key: 'taker_usd', label: 'Taker volume', align: 'right', render: (row) => formatUsd(row.taker_usd) },
                  { key: 'mispriced_share_05', label: '≥ 0.05', align: 'right', render: (row) => pct(row.mispriced_share_05, 1) },
                  { key: 'mispriced_share_20', label: '≥ 0.20', align: 'right', render: (row) => pct(row.mispriced_share_20, 1) },
                ],
              }}
              note="Study TEST: ≥ 0.05 — 13–14%, ≥ 0.20 — 0.7–1.7% of taker volume. Pooled days are weighted by taker volume."
            >
              <LineChart
                data={pooled}
                xKey="day"
                xFormat={dayLabel}
                series={[
                  { key: 'mispriced_share_05', name: '≥ 0.05', colorIndex: 0 },
                  { key: 'mispriced_share_20', name: '≥ 0.20', colorIndex: 1 },
                ]}
                yFormat={(value) => pct(value, 1)}
                dots={pooled.length <= 14}
                curve="linear"
              />
            </ChartCard>
          </div>

          <Panel title="All rows" subtitle="Day × asset × horizon, as published">
            <DataTable
              dense
              maxHeight={420}
              caption="Daily efficiency monitor rows"
              rows={rows}
              rowKey={(row) => `${row.day}-${row.asset}-${row.horizon}`}
              columns={[
                { key: 'day', label: 'Day' },
                { key: 'asset', label: 'Asset', render: (row) => String(row.asset).toUpperCase() },
                { key: 'horizon', label: 'Horizon', render: (row) => horizonLabel(row.horizon) },
                { key: 'windows', label: 'Windows', align: 'right', render: (row) => formatNumber(row.windows) },
                { key: 'events', label: 'Events', align: 'right', render: (row) => formatNumber(row.events) },
                ...LAGS.map((lag) => ({ key: lag.key, label: `Absorbed ${lag.lag} s`, align: 'right', render: (row) => pct(row[lag.key]) })),
                { key: 'pickoff_usd', label: 'Picked off', align: 'right', render: (row) => formatUsd(row.pickoff_usd) },
                { key: 'pickoff_pnl_per_usd', label: 'Return per $1', align: 'right', render: (row) => <SignedValue value={row.pickoff_pnl_per_usd} format="percent" /> },
                { key: 'taker_usd', label: 'Taker volume', align: 'right', render: (row) => formatUsd(row.taker_usd) },
                { key: 'mispriced_share_05', label: '≥ 0.05', align: 'right', render: (row) => pct(row.mispriced_share_05, 1) },
                { key: 'mispriced_share_20', label: '≥ 0.20', align: 'right', render: (row) => pct(row.mispriced_share_20, 1) },
              ]}
            />
            <p className="m-0 mt-2 text-xs text-gray-500">
              Computed {formatDateTime(rows[0]?.computed_at)} · a research monitor, not a trading signal.
            </p>
          </Panel>
        </>
      )}
    </div>
  );
}
