// -----------------------------------------------------------
//  [*] MarketDetail — MarketCandles
//
//  The hourly candle chart of the market (CandleChart in a
//  ChartCard, with its table view) over a chosen window:
//
//    GET /django/api/markets/<id>/candles?since=…
//
//  Windows: 24 h / 7 d / 30 d / 90 d back from now, "All
//  time" (the API default: first to last trade, capped to
//  the last 90 days — the last 7 days while the market has
//  no stats yet) and a custom start date (90 days from
//  there). One call spans at most 90 days, so "90 d" starts
//  two hours short of that — the API widens windows to whole
//  hours and would refuse the overshoot.
//
//  A preset's `since` is fixed at the moment it is picked
//  (never recomputed per render — that would refetch
//  forever). The previous candles stay on screen, faded,
//  while a new window loads; a window whose request fails
//  shows its failure with a retry instead — never the
//  previous window's candles under the newly picked one.
//
//  When part of the window is not materialized yet
//  (complete: false) the note says up to where the candles
//  are final; an empty window explains itself — before the
//  aggregates are ready the default window is only the last
//  week, so old markets need a start date.
//
//  Split into (root component last):
//
//    RANGES        — the window presets
//    candleTable   — the table-view columns + rows
//    RangeControls — presets + the custom start date
//    MarketCandles — the card (default export)
//
//  Used by:
//    - MarketDetail
// -----------------------------------------------------------

import { useRef, useState } from 'react';
import { TextField, ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import CandleChart from '@/components/Charts/CandleChart/CandleChart';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { formatNumber, formatPrice, formatUsd } from '@/utils/format';
import { LOCAL_TIME_ZONE, formatDateTime, toApiTime } from '@/utils/timestamps';


// Window presets: `hours` back from now; null = the API's
// own default window
const RANGES = [
  { value: '24h', label: '24 h', hours: 24 },
  { value: '7d', label: '7 d', hours: 24 * 7 },
  { value: '30d', label: '30 d', hours: 24 * 30 },
  { value: '90d', label: '90 d', hours: 24 * 90 - 2 },
  { value: 'life', label: 'All time', hours: null, hint: 'From the first to the last trade (at most 90 d)' },
];







// -----------------------------------------------------------
// candleTable
// -----------------------------------------------------------
//
// The ChartCard table view: every candle, newest first.
//
// Used by:
//   - MarketCandles (below)
// -----------------------------------------------------------

function candleTable(candles) {
  return {
    rowKey: (row) => row.time,
    rows: [...candles].reverse(),
    columns: [
      { key: 'time', label: 'Hour', render: (row) => formatDateTime(row.time) },
      { key: 'open', label: 'Open', align: 'right', render: (row) => formatPrice(row.open) },
      { key: 'high', label: 'High', align: 'right', render: (row) => formatPrice(row.high) },
      { key: 'low', label: 'Low', align: 'right', render: (row) => formatPrice(row.low) },
      { key: 'close', label: 'Close', align: 'right', render: (row) => formatPrice(row.close) },
      { key: 'vwap', label: 'VWAP', align: 'right', render: (row) => formatPrice(row.vwap) },
      { key: 'volume_usd', label: 'Volume', align: 'right', render: (row) => formatUsd(row.volume_usd) },
      { key: 'n_fills', label: 'Trades', align: 'right', render: (row) => formatNumber(row.n_fills) },
    ],
  };
}







// -----------------------------------------------------------
// RangeControls
// -----------------------------------------------------------
//
// The preset toggle and the custom "From" date; picking a
// date deselects the presets.
//
// Used by:
//   - MarketCandles (below) — the card's actions
// -----------------------------------------------------------

function RangeControls({ range, onPreset, onDate }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <ToggleButtonGroup
        size="small"
        exclusive
        value={range.preset}
        onChange={(event, value) => value && onPreset(value)}
        aria-label="Period"
      >
        {RANGES.map((option) => (
          <ToggleButton
            key={option.value}
            value={option.value}
            title={option.hint}
            sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}
          >
            {option.label}
          </ToggleButton>
        ))}
      </ToggleButtonGroup>

      <TextField
        type="date"
        size="small"
        label="From"
        value={range.date}
        onChange={(event) => onDate(event.target.value)}
        slotProps={{ inputLabel: { shrink: true }, htmlInput: { max: new Date().toISOString().slice(0, 10) } }}
        sx={{ width: 160, '& input': { py: '6.5px', fontSize: 13 } }}
      />
    </div>
  );
}







// -----------------------------------------------------------
// MarketCandles (default export)
// -----------------------------------------------------------
//
// `market` is the /markets/<id> document (condition id,
// outcomes, and whether it has stats yet).
//
// Used by:
//   - MarketDetail
// -----------------------------------------------------------

export default function MarketCandles({ market }) {

  const [range, setRange] = useState({ preset: 'life', since: null, date: '' });

  const endpoint = apiUrl(`/markets/${market.condition_id}/candles`, { since: range.since });
  const { data, loadingData, error, refetch } = useFetchData(endpoint);


  // Keep the previous window's candles while the next loads —
  // but not once that request failed: under the newly picked
  // window they would pass for its answer
  const lastData = useRef(null);
  if (data) lastData.current = data;
  const shown = data ?? (error ? null : lastData.current);


  const pickPreset = (value) => {
    const preset = RANGES.find((option) => option.value === value);
    const since = preset.hours ? toApiTime(new Date(Date.now() - preset.hours * 3600 * 1000)) : null;
    setRange({ preset: value, since, date: '' });
  };

  const pickDate = (value) => {
    if (!value) return pickPreset('life');
    const [year, month, day] = value.split('-').map(Number);
    setRange({ preset: null, since: toApiTime(new Date(year, month - 1, day)), date: value });
  };


  const candles = shown?.candles ?? [];
  const status = error && !shown ? 'error' : !shown ? 'loading' : candles.length ? 'ready' : 'empty';
  const outcome = market.outcomes?.[0] ?? 'Outcome 1';

  const emptyText = !market.stats && range.preset === 'life'
    ? 'Until the market statistics are computed, the default period is the last 7 days. Pick an earlier start date ("From").'
    : 'There were no trades in this period — pick another period.';

  const note = (
    <>
      Prices of "{outcome}" (outcome 1), in cents; the volume counts maker trades only. Times are in your local
      time zone ({LOCAL_TIME_ZONE}).
      {shown && shown.complete === false && (
        <span className="block mt-1 text-warn-ink">
          Part of the period is not materialized yet: the candles are final up to {formatDateTime(shown.materialized_until)};
          later ones appear after the next refresh.
        </span>
      )}
    </>
  );


  return (
    <ChartCard
      title="Hourly candles"
      subtitle={shown ? `${formatDateTime(shown.since)} – ${formatDateTime(shown.until)}` : error ? undefined : 'Loading…'}
      actions={<RangeControls range={range} onPreset={pickPreset} onDate={pickDate} />}
      status={status}
      height={440}
      refreshing={loadingData && Boolean(shown)}
      error={error}
      onRetry={refetch}
      emptyTitle="No candles"
      emptyText={emptyText}
      table={candles.length ? candleTable(candles) : null}
      note={note}
    >
      <CandleChart candles={candles} />
    </ChartCard>
  );
}
