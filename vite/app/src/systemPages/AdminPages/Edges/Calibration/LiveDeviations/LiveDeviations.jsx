// -----------------------------------------------------------
//  [*] Calibration — LiveDeviations
//
//  "Live calibration deviations": the study's recalibration
//  applied to what trades right now, polled every 60 s:
//
//    GET /django/api/edges/calibration/live
//
//  The page sends the lookback window in minutes (60 until
//  changed), a fixed limit of 100, the category once one is
//  picked, and actionable as 1 only while the switch for
//  rows over the costs is on. The answer carries
//  window_minutes, the fits, and markets by |edge1|, largest
//  first — each with condition_id, question, category,
//  group, anchor, p_pit, p_adj, edge1, half_spread, fee,
//  actionable, last_fill_at and its fit (a, b, n, source).
//
//  p_pit is the point-in-time two-sided mid over the window,
//  p_adj the study's recalibrated probability for the
//  market's group, edge1 = p_adj − p_pit (positive = outcome
//  1 is cheap). `fee` is the taker fee per token of buying
//  the cheap side at its ask — the on-chain fee rate measured
//  nightly (job refresh_fees) × the ask, in the same price
//  units as half_spread. "Actionable" means |edge1| exceeds
//  half the spread + that fee + a 1 % margin.
//
//  This is INFORMATION, not a trading signal — the study found
//  no rule that survives realistic costs out of sample, and
//  the banner says so before anything else. The server caches
//  30 s and a cold answer can take several seconds; the
//  previous rows stay on screen meanwhile, dimmed, and give
//  way to the error if the new filters' request fails — a
//  failed poll of the same filters keeps its rows and says
//  nothing. Categories can be empty while the analytics
//  aggregates bootstrap, and chain-only up/down markets are
//  left out (no text → unknown window).
//
//  Split into (root component last):
//
//    WINDOWS        — the lookback choices (minutes)
//    POLL_SECONDS   — the refresh interval
//    liveColumns    — the table columns
//    LiveDeviations — the panel (default export)
//
//  Used by:
//    - Calibration
// -----------------------------------------------------------

import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert } from '@mui/material';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import HexId from '@/components/Other/HexId/HexId';
import IOSSwitch from '@/components/Other/IOSSwitch/IOSSwitch';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import RefreshStamp from '@/components/Other/RefreshStamp/RefreshStamp';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { CATEGORIES, categoryLabel } from '@/utils/constants';
import { formatNumber, formatPercent, formatPrice } from '@/utils/format';
import { formatDateTime, formatRelative } from '@/utils/timestamps';
import { anchorLabel, scopeLabel } from '../../edgeLabels';


// Lookback windows of the point-in-time price (minutes)
const WINDOWS = [
  { value: 30, label: '30 min' },
  { value: 60, label: '1 h' },
  { value: 180, label: '3 h' },
];

// How often the table refreshes (s) — the server caches 30 s
const POLL_SECONDS = 60;







// -----------------------------------------------------------
// liveColumns
// -----------------------------------------------------------
//
// Market (link), the fitted group and anchor (the fit in the
// tooltip), the live price, the recalibrated probability,
// the deviation with its direction, the two costs (half the
// spread, the taker fee), the cost test and the last fill.
//
// Used by:
//   - LiveDeviations (below)
// -----------------------------------------------------------

function liveColumns() {
  return [
    {
      key: 'question',
      label: 'Market',
      wrap: true,
      render: (row) => (
        <div className="min-w-[220px] max-w-[420px]">
          {row.question
            ? <Link to={`/markets/${row.condition_id}`} className="no-underline text-gray-900 hover:text-primary font-medium line-clamp-2">{row.question}</Link>
            : <HexId value={row.condition_id} to={`/markets/${row.condition_id}`} />}
          {row.category && <div className="text-[11px] text-gray-500">{categoryLabel(row.category)}</div>}
        </div>
      ),
    },
    {
      key: 'group',
      label: 'Model',
      headerTitle: 'The study group and moment whose recalibration is applied',
      render: (row) => (
        <span title={row.fit ? `a = ${row.fit.a}, b = ${row.fit.b}, n = ${formatNumber(row.fit.n)} (${row.fit.source})` : undefined}>
          <span className="text-gray-800">{scopeLabel(row.group)}</span>
          <span className="block text-[11px] text-gray-500">{anchorLabel(row.anchor, { short: true })}{row.fit ? ` · b = ${Number(row.fit.b).toFixed(2)}` : ''}</span>
        </span>
      ),
    },
    { key: 'p_pit', label: 'Price', align: 'right', headerTitle: 'The instantaneous two-sided mid price (the probability of outcome 1)', render: (row) => formatPercent(row.p_pit) },
    { key: 'p_adj', label: 'Recalibrated', align: 'right', headerTitle: 'The study\'s recalibrated probability', render: (row) => formatPercent(row.p_adj) },
    {
      key: 'edge1',
      label: 'Deviation',
      align: 'right',
      headerTitle: 'Recalibrated probability − price; positive — outcome 1 is cheap',
      render: (row) => (
        <span className="inline-flex flex-col items-end">
          <SignedValue value={row.edge1} format="pp" />
          <span className="text-[11px] text-gray-500">{row.edge1 > 0 ? 'Outcome 1 cheap' : 'Outcome 1 expensive'}</span>
        </span>
      ),
    },
    { key: 'half_spread', label: 'Half spread', align: 'right', render: (row) => formatPrice(row.half_spread) },
    { key: 'fee', label: 'Fee', align: 'right', headerTitle: 'The taker fee per token of buying the cheap side at the ask (the rate measured on chain)', render: (row) => formatPrice(row.fee) },
    {
      key: 'actionable',
      label: 'Exceeds costs',
      headerTitle: '|deviation| > half the spread + the fee + a 1% margin',
      render: (row) => (row.actionable
        ? <StatusChip tone="warn" label="Exceeds" size="small" />
        : <span className="text-xs text-gray-400">No</span>),
    },
    {
      key: 'last_fill_at',
      label: 'Last trade',
      render: (row) => <span title={formatDateTime(row.last_fill_at, { seconds: true })} className="text-gray-600">{formatRelative(row.last_fill_at)}</span>,
    },
  ];
}







// -----------------------------------------------------------
// LiveDeviations (default export)
// -----------------------------------------------------------
//
// The banner, the controls (window, category, "Only above
// costs"), the refresh stamp and the table.
//
// Used by:
//   - Calibration
// -----------------------------------------------------------

export default function LiveDeviations() {

  const [windowMinutes, setWindowMinutes] = useState(60);
  const [category, setCategory] = useState('');
  const [actionableOnly, setActionableOnly] = useState(false);

  const endpoint = apiUrl('/edges/calibration/live', {
    window: windowMinutes,
    limit: 100,
    category: category || null,
    actionable: actionableOnly ? 1 : null,
  });
  const { data, loadingData, error, refetch, updatedAt } = useFetchData(endpoint, POLL_SECONDS);


  // The previous answer stays while new filters load (cold
  // answers take seconds) — but not once their request has
  // failed: the error then shows instead of rows that belong
  // to other filters. A failed poll keeps `data`, so its rows
  // stay.
  const lastData = useRef(null);
  if (data) lastData.current = data;
  const shown = data ?? (error ? null : lastData.current);
  const rows = shown?.markets ?? [];


  const controls = (
    <div className="flex flex-wrap items-center gap-3">
      <FilterSelect label="Window" value={windowMinutes} onChange={setWindowMinutes} options={WINDOWS} width={120} />
      <FilterSelect
        label="Category"
        value={category}
        onChange={setCategory}
        options={[{ value: '', label: 'All' }, ...CATEGORIES.filter((c) => c.value !== 'crypto_updown')]}
        width={180}
      />
      <label className="inline-flex items-center gap-2 cursor-pointer select-none text-[13px] text-gray-700">
        <IOSSwitch checked={actionableOnly} onChange={(event) => setActionableOnly(event.target.checked)} slotProps={{ input: { 'aria-label': 'Only above costs' } }} />
        Only above costs
      </label>
    </div>
  );

  const empty = (
    <EmptyState compact title={actionableOnly ? 'No deviations above costs' : 'No deviations'}>
      {actionableOnly
        ? 'No current deviation exceeds half the spread + the fee + a 1% margin — exactly what the study found.'
        : 'No market traded two-sided in the chosen window.'}
    </EmptyState>
  );


  return (
    <Panel
      title="Live calibration deviations"
      subtitle="Where the current price differs from the study's recalibrated probability"
      actions={<RefreshStamp updatedAt={updatedAt} every={POLL_SECONDS} />}
    >
      <Alert severity="warning" icon={<InfoOutlinedIcon />} sx={{ borderRadius: '12px', mb: 2 }}>
        <b>This is information, not a trading signal.</b> The study found no rule that survives realistic costs out
        of sample: a deviation shows where the price differs from the recalibrated probability, not that it can be
        traded for a profit.
      </Alert>

      <div className="mb-3">{controls}</div>

      {error && !shown && <QueryError error={error} onRetry={refetch} />}
      {!shown && loadingData && <PageLoading label="Computing the deviations…" minHeight={180} />}

      {shown && (
        <>
          <DataTable
            columns={liveColumns()}
            rows={rows}
            rowKey={(row) => row.condition_id}
            dense
            maxHeight={480}
            dim={loadingData}
            empty={empty}
          />
          <p className="m-0 mt-3 text-xs leading-relaxed text-gray-500">
            {formatNumber(rows.length)} {rows.length === 1 ? 'market' : 'markets'}, window {shown.window_minutes} min, fitted models: {formatNumber(shown.fits)}.
            The fee is the taker rate measured on chain (refreshed nightly) × the ask price, in the same units as the
            spread. Categories can be empty while the analytics aggregates are being prepared; Up/Down markets found
            on chain are left out (without their text, their window is unknown).
          </p>
        </>
      )}
    </Panel>
  );
}
