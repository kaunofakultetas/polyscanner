// -----------------------------------------------------------
//  [*] Signals — DecaySection
//
//  How fast the skilled wallets' information is priced — an
//  event study on their taker fills (decay): the edge at the
//  trade's own price (long1 · (y − p), pp per share, before
//  costs) and what a follower would still get 1 min … 24 h
//  later, for the skilled, a random control and the bottom
//  tier. Skilled fills beat their price and a follower keeps
//  a small residual; the half-life is minutes in the main
//  markets and seconds in sports and crypto up/down.
//
//  Its own controls: the domain (main / crypto up/down) and
//  the slice (category, trade size, period, …).
//
//  Split into (root component last):
//
//    DOMAINS      — the two domains
//    pp2          — a per-share edge as signed pp, two decimals
//    DecaySection — the section (default export)
//
//  Used by:
//    - Signals
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import LineChart from '@/components/Charts/LineChart/LineChart';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import { formatNumber, formatPp } from '@/utils/format';
import { DECAY_GROUPS, DECAY_HORIZONS, DECAY_SLICES, halfLifeText } from '../signalsLabels';


// The event study's two domains
const DOMAINS = [
  { value: 'main', label: 'Main markets' },
  { value: 'crypto_updown', label: 'Crypto Up/Down' },
];







// -----------------------------------------------------------
// pp2
// -----------------------------------------------------------
//
// A per-share edge (a probability difference) as signed pp
// with two decimals — the effects are tenths of a point.
//
// Used by:
//   - DecaySection (below)
// -----------------------------------------------------------

function pp2(value) {
  return formatPp(value, { digits: 2, signed: true });
}







// -----------------------------------------------------------
// DecaySection (default export)
// -----------------------------------------------------------
//
// `decay` = the root's decay table (its half-life tile reads
// it too). Rows are trade-weighted (weight = 'trade').
//
// Used by:
//   - Signals
// -----------------------------------------------------------

export default function DecaySection({ decay }) {

  const [domain, setDomain] = useState('main');
  const [slice, setSlice] = useState('all');


  const rows = decay.rows.filter((row) => row.domain === domain && row.weight === 'trade');
  const slices = DECAY_SLICES.filter((option) => rows.some((row) => row.slice === option.value));
  const shownSlice = slices.some((option) => option.value === slice) ? slice : 'all';
  const sliceRows = rows.filter((row) => row.slice === shownSlice);

  const curve = useMemo(() => DECAY_HORIZONS.map((horizon) => {
    const point = { key: horizon.key, label: horizon.label };
    for (const group of DECAY_GROUPS) {
      const row = sliceRows.find((r) => r.group === group.value);
      if (!row) continue;
      point[group.value] = row[horizon.key];
      point[`${group.value}_lo`] = row[`${horizon.key}_lo`];
      point[`${group.value}_hi`] = row[`${horizon.key}_hi`];
    }
    return point;
  }), [sliceRows]);

  const top = sliceRows.find((row) => row.group === 'top');
  const half = halfLifeText(top?.half_life_s);
  const takeaway = top
    ? `Skilled taker trades beat their own price by ${pp2(top.own)} [${pp2(top.own_lo).replace(' pp', '')}, ${pp2(top.own_hi).replace(' pp', '')}] per share; a follower keeps ${pp2(top.rem_5m)} after 5 min and ${pp2(top.rem_1h)} after 1 h${half ? `; half-life ${half}` : ''}.${domain === 'main' && shownSlice === 'all' ? ' By the study\'s estimate, the residual is about 1/5 of the spread and fees.' : ''}`
    : null;


  return (
    <ChartCard
      title="How much edge is left for a follower"
      subtitle={`Edge per share, pp, before costs · ${DOMAINS.find((option) => option.value === domain).label} · ${slices.find((option) => option.value === shownSlice)?.label ?? shownSlice} · 95% CI bands`}
      actions={(
        <div className="flex flex-wrap items-center gap-2">
          <ToggleButtonGroup size="small" exclusive value={domain} onChange={(event, next) => next && setDomain(next)} aria-label="Domain">
            {DOMAINS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
          </ToggleButtonGroup>
          <FilterSelect label="Slice" value={shownSlice} onChange={setSlice} options={slices} width={200} />
        </div>
      )}
      status={decay.loading ? 'loading' : decay.error ? 'error' : sliceRows.length ? 'ready' : 'empty'}
      height={320}
      error={decay.error}
      onRetry={decay.refetch}
      takeaway={takeaway}
      table={sliceRows.length ? {
        rowKey: (row) => row.group,
        rows: DECAY_GROUPS.map((group) => sliceRows.find((row) => row.group === group.value)).filter(Boolean),
        columns: [
          { key: 'group', label: 'Group', render: (row) => DECAY_GROUPS.find((group) => group.value === row.group)?.label ?? row.group },
          { key: 'n', label: 'Trades', align: 'right', render: (row) => formatNumber(row.n) },
          ...DECAY_HORIZONS.map((horizon) => ({ key: horizon.key, label: horizon.label, align: 'right', render: (row) => pp2(row[horizon.key]) })),
          { key: 'half_life_s', label: 'Half-life', align: 'right', render: (row) => (row.group === 'top' ? halfLifeText(row.half_life_s) ?? '—' : '—') },
        ],
      } : null}
      note="Edge = long1 · (outcome − price after h): positive means the trade's direction was right. Control — a random 1% of all taker trades; skilled and bottom — a 10% sample."
    >
      <LineChart
        data={curve}
        xKey="label"
        series={DECAY_GROUPS.map((group) => ({ key: group.value, name: group.label, colorIndex: group.colorIndex, band: { lo: `${group.value}_lo`, hi: `${group.value}_hi` } }))}
        yFormat={pp2}
        reference={{ y: 0 }}
        curve="linear"
        dots
      />
    </ChartCard>
  );
}
