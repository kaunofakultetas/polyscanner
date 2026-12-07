// -----------------------------------------------------------
//  [*] Signals — ScannerSection
//
//  "Smart-money scanner": the live side of the signals
//  study — every live, unresolved market where skilled
//  wallets hold a position or traded in the last 24 h:
//
//    GET /django/api/signals
//
//  The page sends sort (net_open, net_24h, holders or lean),
//  the category once one is picked, min_holders (3 until
//  changed), stale (any, 1h or 24h) and a fixed limit of
//  100. The answer carries ready, computed_at, sort,
//  category, min_holders, stale, limit, the research `note`
//  and markets — each with condition_id, question, slug,
//  category, last_price1, last_at and stale_bucket, the
//  skilled wallets' n_long, n_short, net_position_tokens,
//  net_flow_open, net_flow_24h and taker_net_24h under
//  skilled, then bottom_net_24h and usd_all_24h.
//
//  The table is rebuilt hourly (job refresh_signals) — the
//  page re-reads it every 5 min. Flows are USD, + = toward
//  token1 (outcome 1). ANALYTICS, NOT A STRATEGY: the banner
//  says so before the table, and the API's own `note` (the
//  research verdict) is always shown. `ready: false` (before
//  the first build) is a pending state, not an error;
//  chain-only markets have no question — their id links
//  instead.
//
//  Split into (root component last):
//
//    POLL_SECONDS   — the refresh interval
//    SORTS          — the ranking options
//    STALE_OPTIONS  — the staleness filter
//    MIN_HOLDERS    — the holder-count floor options
//    scannerColumns — the table columns
//    ScannerSection — the panel (default export)
//
//  Used by:
//    - Signals — ready and placeholder states alike
// -----------------------------------------------------------

import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Alert } from '@mui/material';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import HexId from '@/components/Other/HexId/HexId';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import RefreshStamp from '@/components/Other/RefreshStamp/RefreshStamp';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import StaleChip from '@/components/Other/StaleChip/StaleChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { CATEGORIES, categoryLabel } from '@/utils/constants';
import { formatNumber, formatPrice, formatTokens, formatUsd } from '@/utils/format';
import { formatRelative } from '@/utils/timestamps';


// The table is rebuilt hourly; re-read it every 5 min (s)
const POLL_SECONDS = 300;

// Ranking options (the API's sort)
const SORTS = [
  { value: 'net_open', label: 'Net flow since open' },
  { value: 'net_24h', label: 'Net flow over 24 h' },
  { value: 'holders', label: 'Number of skilled holders' },
  { value: 'lean', label: 'Lean: long − short' },
];

// The staleness filter (the API's stale)
const STALE_OPTIONS = [
  { value: 'any', label: 'All markets' },
  { value: '1h', label: 'No trades for > 1 h' },
  { value: '24h', label: 'No trades for > 24 h' },
];

// Minimum skilled holders long or short
const MIN_HOLDERS = [1, 3, 5, 10, 25].map((value) => ({ value, label: `≥ ${value}` }));







// -----------------------------------------------------------
// scannerColumns
// -----------------------------------------------------------
//
// Market (link, category), the last price with its staleness,
// the skilled holders long / short, their net position and
// flows (open, 24 h, own taker fills), the bottom tier's 24 h
// flow and the market's 24 h volume.
//
// Used by:
//   - ScannerSection (below)
// -----------------------------------------------------------

function scannerColumns() {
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
      key: 'last_price1',
      label: 'Price',
      align: 'right',
      headerTitle: 'The last price of outcome 1 and the time since the last trade',
      render: (row) => (
        <span className="inline-flex flex-col items-end gap-1">
          <span title={row.last_at ? formatRelative(row.last_at) : undefined}>{formatPrice(row.last_price1)}</span>
          <StaleChip bucket={row.stale_bucket} />
        </span>
      ),
    },
    {
      key: 'holders',
      label: 'Skilled long / short',
      align: 'right',
      headerTitle: 'How many skilled (top 5%) holders hold outcome 1 / the other outcome',
      render: (row) => (
        <span className="tabular-nums">
          <span className="text-good-ink font-semibold">{formatNumber(row.skilled?.n_long)}</span>
          <span className="text-gray-400"> / </span>
          <span className="text-bad-ink font-semibold">{formatNumber(row.skilled?.n_short)}</span>
        </span>
      ),
    },
    { key: 'net_position', label: 'Net position', align: 'right', headerTitle: 'The skilled holders\' outcome 1 tokens, summed', render: (row) => formatTokens(row.skilled?.net_position_tokens, { signed: true }) },
    { key: 'net_open', label: 'Flow since open', align: 'right', render: (row) => <SignedValue value={row.skilled?.net_flow_open} /> },
    { key: 'net_24h', label: 'Flow 24 h', align: 'right', render: (row) => <SignedValue value={row.skilled?.net_flow_24h} /> },
    { key: 'taker_24h', label: 'Taker 24 h', align: 'right', headerTitle: 'Only the skilled wallets\' own taker trades', render: (row) => <SignedValue value={row.skilled?.taker_net_24h} /> },
    { key: 'bottom_24h', label: 'Bottom 5% 24 h', align: 'right', render: (row) => <SignedValue value={row.bottom_net_24h} /> },
    { key: 'usd_all_24h', label: 'Volume 24 h', align: 'right', render: (row) => formatUsd(row.usd_all_24h) },
  ];
}







// -----------------------------------------------------------
// ScannerSection (default export)
// -----------------------------------------------------------
//
// The banner (verdict + the API's note), the controls, the
// refresh stamp and the table; the last answer stays on
// screen while a new one loads.
//
// Used by:
//   - Signals
// -----------------------------------------------------------

export default function ScannerSection() {

  const [sort, setSort] = useState('net_open');
  const [category, setCategory] = useState('');
  const [minHolders, setMinHolders] = useState(3);
  const [stale, setStale] = useState('any');

  const endpoint = apiUrl('/signals', { sort, category: category || null, min_holders: minHolders, stale, limit: 100 });
  const { data, loadingData, error, refetch, updatedAt } = useFetchData(endpoint, POLL_SECONDS);
  const lastData = useRef(null);
  if (data) lastData.current = data;
  const shown = data ?? lastData.current;
  const rows = shown?.markets ?? [];


  const controls = (
    <div className="flex flex-wrap items-center gap-3">
      <FilterSelect label="Sort by" value={sort} onChange={setSort} options={SORTS} width={250} />
      <FilterSelect label="Category" value={category} onChange={setCategory} options={[{ value: '', label: 'All' }, ...CATEGORIES]} width={180} />
      <FilterSelect label="Skilled holders" value={minHolders} onChange={setMinHolders} options={MIN_HOLDERS} width={150} />
      <FilterSelect label="Freshness" value={stale} onChange={setStale} options={STALE_OPTIONS} width={200} />
    </div>
  );


  return (
    <Panel
      title="Smart-money scanner"
      subtitle={shown?.computed_at ? `Where the skilled wallets hold positions · recomputed ${formatRelative(shown.computed_at)}` : 'Where the skilled wallets hold positions and traded in the last 24 h'}
      actions={<RefreshStamp updatedAt={updatedAt} every={POLL_SECONDS} />}
    >
      <Alert severity="warning" icon={<InfoOutlinedIcon />} sx={{ borderRadius: '12px', mb: 2 }}>
        <b>Analytics, not a strategy.</b> The study found the skilled flow slightly informative beyond the price — almost only
        where the price is stale; no rule built on it beat costs out of sample, and the information's half-life is about
        5 min. Read it, don't trade on it.
        {shown?.note && <span className="block mt-1 text-xs text-gray-600">Research note: {shown.note}</span>}
      </Alert>

      <div className="mb-3">{controls}</div>

      {error && !shown && <QueryError error={error} onRetry={refetch} />}
      {!shown && loadingData && <PageLoading label="Loading the scanner…" minHeight={180} />}

      {shown && shown.ready === false && (
        <EmptyState icon={HourglassTopRoundedIcon} tone="pending" title="The scanner is not ready yet">
          The table is recomputed every hour (the refresh_signals job) as soon as the analytics aggregates and the
          nightly wallet statistics with their skill scores are ready.
        </EmptyState>
      )}

      {shown && shown.ready !== false && (
        <>
          <DataTable
            columns={scannerColumns()}
            rows={rows}
            rowKey={(row) => row.condition_id}
            dense
            maxHeight={560}
            dim={loadingData}
            caption="Smart-money scanner"
            empty={<EmptyState compact title="No markets found">Change the filters — e.g. lower the skilled-holder floor.</EmptyState>}
          />
          <p className="m-0 mt-3 text-xs leading-relaxed text-gray-500">
            {formatNumber(rows.length)} {rows.length === 1 ? 'market' : 'markets'}. Flows in USD, positive toward outcome 1;
            skilled = the top 5% by skill score (in crypto Up/Down markets, by that domain's own score).
          </p>
        </>
      )}
    </Panel>
  );
}
