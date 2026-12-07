// -----------------------------------------------------------
//  [*] WalletDetail — WalletFills
//
//  The wallet's own fills (orders it signed), newest first,
//  keyset "load more":
//
//    GET /django/api/wallets/<address>/trades
//        ?since&until&condition_id&limit&cursor
//
//  A window spans at most 90 days anywhere in history. The
//  presets count back from now (7 / 30 / 90 d; 30 d is the
//  API default, 90 d starts an hour short of the limit); a
//  custom "From" date opens a 30-day window from that day.
//
//  Smart default: a wallet whose last trade is older than a
//  month would open on an empty table, so it starts on the
//  30 days BEFORE its last trade instead (the profile knows
//  last_at).
//
//  An optional market filter (set from the positions table)
//  narrows the fills to one market; the chip clears it. On a
//  statement timeout (503) the error offers the 7-day window
//  in one click — big wallets can be slow over 30+ days.
//
//  Split into (root component last):
//
//    PRESETS       — the relative windows
//    initialWindow — the smart default
//    WindowControls — presets + custom start date
//    WalletFills   — the panel (default export)
//
//  Used by:
//    - WalletDetail
// -----------------------------------------------------------

import { useState } from 'react';
import { Button, Chip, TextField, ToggleButton, ToggleButtonGroup } from '@mui/material';

import Panel from '@/components/Admin/Widget/Panel';
import FillsTable from '@/components/Tables/FillsTable/FillsTable';
import useKeysetFeed from '@/hooks/useKeysetFeed';
import { apiUrl } from '@/utils/api';
import { parseTimestamp, toApiTime, toDateInputValue } from '@/utils/timestamps';


// Relative windows: `minutes` back from now; null = the API
// default (30 days)
const PRESETS = [
  { value: '7d', label: '7 d', minutes: 7 * 24 * 60 },
  { value: '30d', label: '30 d', minutes: null },
  { value: '90d', label: '90 d', minutes: 90 * 24 * 60 - 60 },
];

// Length of a custom window (and of the smart default)
const CUSTOM_DAYS = 30;

// A day in milliseconds
const DAY_MS = 24 * 3600 * 1000;







// -----------------------------------------------------------
// initialWindow
// -----------------------------------------------------------
//
// The first window: the API default, unless the wallet's
// last trade is older than 30 days — then the 30 days up to
// (one minute past) that trade.
//
// Used by:
//   - WalletFills (below) — the useState initializer
// -----------------------------------------------------------

function initialWindow(lastActivity) {

  const last = parseTimestamp(lastActivity);
  if (!last || last.getTime() > Date.now() - CUSTOM_DAYS * DAY_MS) {
    return { value: '30d', since: null, until: null, date: '' };
  }

  const start = new Date(last.getTime() - CUSTOM_DAYS * DAY_MS);
  return {
    value: null,
    since: toApiTime(start),
    until: toApiTime(new Date(last.getTime() + 60 * 1000)),
    date: toDateInputValue(start),
  };
}







// -----------------------------------------------------------
// WindowControls
// -----------------------------------------------------------
//
// The preset toggle and the "From" date input.
//
// Used by:
//   - WalletFills (below) — the panel actions
// -----------------------------------------------------------

function WindowControls({ timeWindow, onPreset, onDate }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <ToggleButtonGroup size="small" exclusive value={timeWindow.value} onChange={(event, value) => value && onPreset(value)} aria-label="Period">
        {PRESETS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
      </ToggleButtonGroup>
      <TextField
        type="date"
        size="small"
        label={`From (${CUSTOM_DAYS} d)`}
        value={timeWindow.date}
        onChange={(event) => onDate(event.target.value)}
        slotProps={{ inputLabel: { shrink: true }, htmlInput: { max: new Date().toISOString().slice(0, 10) } }}
        sx={{ width: 165, '& input': { py: '6.5px', fontSize: 13 } }}
      />
    </div>
  );
}







// -----------------------------------------------------------
// WalletFills (default export)
// -----------------------------------------------------------
//
// `address` is the wallet; `markets`, mapping a condition id
// to its question and outcomes, names the markets in the
// table; `marketFilter` (a conditionId with its question, or
// null) and `onClearMarket` drive the market chip;
// `lastActivity` feeds the smart default.
//
// Used by:
//   - WalletDetail
// -----------------------------------------------------------

export default function WalletFills({ address, markets, marketFilter, onClearMarket, lastActivity }) {

  const [timeWindow, setTimeWindow] = useState(() => initialWindow(lastActivity));

  const feed = useKeysetFeed(apiUrl(`/wallets/${address}/trades`, {
    since: timeWindow.since,
    until: timeWindow.until,
    condition_id: marketFilter?.conditionId ?? null,
    limit: 100,
  }));


  const pickPreset = (value) => {
    const preset = PRESETS.find((option) => option.value === value);
    const since = preset.minutes ? toApiTime(new Date(Date.now() - preset.minutes * 60 * 1000)) : null;
    setTimeWindow({ value, since, until: null, date: '' });
  };

  const pickDate = (value) => {
    if (!value) return pickPreset('30d');
    const [year, month, day] = value.split('-').map(Number);
    const start = new Date(year, month - 1, day);
    setTimeWindow({ value: null, since: toApiTime(start), until: toApiTime(new Date(start.getTime() + CUSTOM_DAYS * DAY_MS)), date: value });
  };


  // After a statement timeout: one click to the lightest window
  const timedOut = feed.error?.response?.status === 503;
  const errorActions = timedOut && timeWindow.value !== '7d'
    ? <Button size="small" variant="outlined" color="inherit" onClick={() => pickPreset('7d')}>Show 7 d</Button>
    : null;


  return (
    <Panel
      title="Fills"
      subtitle="Fills of the orders the wallet signed; one window spans at most 90 days"
      actions={<WindowControls timeWindow={timeWindow} onPreset={pickPreset} onDate={pickDate} />}
    >
      {marketFilter && (
        <div className="mb-3">
          <Chip
            label={`Market: ${marketFilter.question ?? marketFilter.conditionId}`}
            onDelete={onClearMarket}
            size="small"
            sx={{ maxWidth: '100%', backgroundColor: 'rgba(123,0,63,0.08)', color: 'primary.main', fontWeight: 600 }}
          />
        </div>
      )}

      <FillsTable
        feed={feed}
        mode="wallet"
        markets={markets}
        errorActions={errorActions}
        emptyTitle="No fills"
        emptyText={marketFilter ? 'The wallet did not trade in this market in the chosen period.' : 'The wallet did not trade in the chosen period — pick another period.'}
      />
    </Panel>
  );
}
