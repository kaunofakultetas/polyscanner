// -----------------------------------------------------------
//  [*] MarketDetail — MarketFills
//
//  The market's newest raw fills with keyset "load more":
//
//    GET /django/api/markets/<id>/trades?role&since&limit&cursor
//
//  The API serves a window inside the LAST 7 DAYS only (older
//  history lives in the candles), so the windows are 1 h,
//  24 h (the API default) and 7 d — the last starts five
//  minutes short of seven days, so request latency and clock
//  skew can never push it past the limit. The role filter
//  picks maker rows, taker rows or both (volume counts maker
//  rows only).
//
//  Split into (root component last):
//
//    WINDOWS     — the time-window presets
//    ROLES       — the role filter values
//    MarketFills — the panel (default export)
//
//  Used by:
//    - MarketDetail
// -----------------------------------------------------------

import { useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import Panel from '@/components/Admin/Widget/Panel';
import FillsTable from '@/components/Tables/FillsTable/FillsTable';
import useKeysetFeed from '@/hooks/useKeysetFeed';
import { apiUrl } from '@/utils/api';
import { toApiTime } from '@/utils/timestamps';


// Window presets: `minutes` back from now; null = the API
// default (the last 24 hours)
const WINDOWS = [
  { value: '1h', label: '1 h', minutes: 60 },
  { value: '24h', label: '24 h', minutes: null },
  { value: '7d', label: '7 d', minutes: 7 * 24 * 60 - 5 },
];

// Which fill rows to show
const ROLES = [
  { value: 'all', label: 'All' },
  { value: 'maker', label: 'Maker' },
  { value: 'taker', label: 'Taker' },
];







// -----------------------------------------------------------
// MarketFills (default export)
// -----------------------------------------------------------
//
// `market` is the /markets/<id> document (its outcomes name
// the traded tokens in the table).
//
// Used by:
//   - MarketDetail
// -----------------------------------------------------------

export default function MarketFills({ market }) {

  const [role, setRole] = useState('all');
  const [timeWindow, setTimeWindow] = useState({ value: '24h', since: null });

  const feed = useKeysetFeed(apiUrl(`/markets/${market.condition_id}/trades`, {
    role: role !== 'all' ? role : null,
    since: timeWindow.since,
    limit: 100,
  }));


  // A preset's start is fixed when it is picked
  const pickWindow = (value) => {
    const preset = WINDOWS.find((option) => option.value === value);
    setTimeWindow({ value, since: preset.minutes ? toApiTime(new Date(Date.now() - preset.minutes * 60 * 1000)) : null });
  };


  const actions = (
    <div className="flex flex-wrap gap-2">
      <ToggleButtonGroup size="small" exclusive value={role} onChange={(event, value) => value && setRole(value)} aria-label="Role">
        {ROLES.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
      </ToggleButtonGroup>
      <ToggleButtonGroup size="small" exclusive value={timeWindow.value} onChange={(event, value) => value && pickWindow(value)} aria-label="Period">
        {WINDOWS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
      </ToggleButtonGroup>
    </div>
  );

  return (
    <Panel
      title="Latest fills"
      subtitle="Raw OrderFilled events from the chain; older history lives in the candles"
      actions={actions}
    >
      <FillsTable
        feed={feed}
        mode="market"
        outcomes={market.outcomes}
        emptyTitle="No fills"
        emptyText="This market had no fills in the chosen period."
      />
    </Panel>
  );
}
