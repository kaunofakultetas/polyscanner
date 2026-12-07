// -----------------------------------------------------------
//  [*] Admin — Markets (route /markets)
//
//  The traded-market list: search by question, filter by
//  category and status, sort by volume or by the latest
//  trade, and page through the result on the server:
//
//    GET /django/api/markets?q&category&status&sort&limit&offset
//
//  The API pages by limit / offset + has_more (no totals),
//  so the grid runs in server mode with an unknown row count
//  (its footer reads "of more than …" instead of a total);
//  offsets end at 10,000, so paging stops on the last page
//  short of that cap even while more markets exist.
//
//  Every filter lives in the URL query — the search, the
//  category, status and sort, the page and its size — so
//  the back button, a reload and a pasted link all land on
//  the same view (a status, sort, page or size the page does
//  not offer falls back to its default). The search is
//  debounced and needs 3+ characters (the API's minimum); a
//  pasted condition id opens that market directly.
//
//  While the analytics aggregates bootstrap the API answers
//  ready: false with a partial (often empty) list — an info
//  line says so, and the empty grid explains why instead of
//  a bare "no rows". The previous page stays on screen while
//  the next one loads.
//
//  Split into (root component last):
//
//    PAGE_SIZES / MAX_OFFSET / STATUS_OPTIONS / SORT_OPTIONS
//    MarketCell       — question + outcomes in the first column
//    MarketStatus     — open / resolved (winner) chip
//    marketColumns    — the grid's column set
//    readFilters      — URL query → filter values
//    useMarketFilters — the URL-backed filter state
//    SearchField      — the debounced question search
//    FiltersBar       — search + category + status + sort
//    Markets          — the page itself (default export)
// -----------------------------------------------------------

import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Alert, InputAdornment, MenuItem, TextField, ToggleButton, ToggleButtonGroup } from '@mui/material';
import { DataGrid } from '@mui/x-data-grid';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import SearchOffRoundedIcon from '@mui/icons-material/SearchOffRounded';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import Panel from '@/components/Admin/Widget/Panel';
import OddsBar from '@/components/Other/OddsBar/OddsBar';
import GridEmptyOverlay from '@/components/DatagridCustomComponents/GridEmptyOverlay';
import { GRID_SX } from '@/components/DatagridCustomComponents/gridStyles';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import QueryError from '@/components/Other/QueryError/QueryError';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl, isConditionId, normalizeHex } from '@/utils/api';
import { CATEGORIES, categoryLabel } from '@/utils/constants';
import { EMPTY, formatNumber, formatPrice, formatUsd } from '@/utils/format';
import { formatDateTime, formatRelative } from '@/utils/timestamps';


// Page sizes offered by the grid footer (the API caps at 200)
const PAGE_SIZES = [25, 50, 100];

// The API refuses offsets beyond this (10000 itself is the
// last page it serves)
const MAX_OFFSET = 10000;

// Status filter values (the API's ?status=)
const STATUS_OPTIONS = [
  { value: 'all', label: 'All' },
  { value: 'open', label: 'Open' },
  { value: 'resolved', label: 'Resolved' },
];

// Sort orders (the API's ?sort=)
const SORT_OPTIONS = [
  { value: 'volume', label: 'By volume' },
  { value: 'recent', label: 'By latest trade' },
];







// -----------------------------------------------------------
// MarketCell
// -----------------------------------------------------------
//
// The first column: the question as a real link (so it can
// open in a new tab) clamped to two lines, and under it the
// outcomes and a neg-risk badge in small grey type.
//
// Used by:
//   - marketColumns (below)
// -----------------------------------------------------------

function MarketCell({ row }) {
  return (
    <div className="min-w-0 py-1.5 leading-snug">
      <Link
        to={`/markets/${row.condition_id}`}
        onClick={(event) => event.stopPropagation()}
        className="no-underline text-gray-900 hover:text-primary font-medium line-clamp-2 whitespace-normal"
        title={row.question ?? row.condition_id}
      >
        {row.question ?? <span className="font-mono text-gray-500">{row.condition_id}</span>}
      </Link>
      <div className="mt-0.5 flex items-center gap-2 text-[11px] text-gray-500 truncate">
        {(row.outcomes ?? []).join(' / ') || EMPTY}
        {row.neg_risk && <span className="rounded bg-gray-100 px-1.5 py-px font-semibold text-gray-600">Neg-risk</span>}
      </div>
    </div>
  );
}







// -----------------------------------------------------------
// MarketStatus
// -----------------------------------------------------------
//
// "Open" (info) or "Resolved" with the winning outcome —
// "split payout" when no single outcome won.
//
// Used by:
//   - marketColumns (below)
// -----------------------------------------------------------

function MarketStatus({ row }) {

  if (row.status !== 'resolved') return <StatusChip tone="info" label="Open" size="small" />;

  const winner = row.winning_index === null || row.winning_index === undefined
    ? 'split payout'
    : row.outcomes?.[row.winning_index] ?? `Outcome ${row.winning_index + 1}`;
  return <StatusChip tone="neutral" label={`Resolved · ${winner}`} size="small" title={formatDateTime(row.resolved_at)} />;
}







// -----------------------------------------------------------
// marketColumns
// -----------------------------------------------------------
//
// The grid columns. Sorting is the server's job (the sort
// select), so column sorting is off — a client sort of one
// page would lie about the whole list.
//
// Used by:
//   - Markets (below)
// -----------------------------------------------------------

function marketColumns() {
  return [
    {
      field: 'question',
      headerName: 'Market',
      flex: 1,
      minWidth: 300,
      renderCell: (params) => <MarketCell row={params.row} />,
    },
    {
      field: 'category',
      headerName: 'Category',
      width: 170,
      valueFormatter: (value) => categoryLabel(value) ?? EMPTY,
    },
    {
      field: 'status',
      headerName: 'Status',
      width: 190,
      renderCell: (params) => <MarketStatus row={params.row} />,
    },
    {
      field: 'last_price1',
      headerName: 'Price',
      description: 'Price of the last maker trade, in terms of outcome 1 (usually "Yes")',
      width: 170,
      align: 'right',
      headerAlign: 'right',
      renderCell: (params) => (
        <span className="w-full flex items-center justify-end gap-3 tabular-nums">
          <span>
            {formatPrice(params.value)}{' '}
            <span className="text-[11.5px] text-gray-500">{params.row.outcomes?.[0] ?? ''}</span>
          </span>
          <OddsBar value={params.value} width={44} />
        </span>
      ),
    },
    {
      field: 'volume_usd',
      headerName: 'Volume',
      description: 'Volume of the maker trades, USD',
      width: 120,
      align: 'right',
      headerAlign: 'right',
      renderCell: (params) => <span title={formatUsd(params.value, { compact: false })}>{formatUsd(params.value)}</span>,
    },
    {
      field: 'n_fills',
      headerName: 'Trades',
      description: 'Number of maker trades',
      width: 110,
      align: 'right',
      headerAlign: 'right',
      valueFormatter: (value) => formatNumber(value, { compact: true }),
    },
    {
      field: 'last_trade_at',
      headerName: 'Last trade',
      width: 170,
      renderCell: (params) => <span title={formatDateTime(params.value)}>{formatRelative(params.value)}</span>,
    },
  ];
}







// -----------------------------------------------------------
// readFilters
// -----------------------------------------------------------
//
// The URL query read into the filter values — q, category,
// status, sort, page and pageSize — with the defaults filled
// in. Anything the API would refuse (a stale or hand-edited
// link) falls back to its default instead of reaching it: a
// search outside 3–200 characters, a category, status, sort
// or page size the page does not offer, a page that is no
// whole number or lies beyond the offset cap.
//
// Used by:
//   - useMarketFilters (below)
// -----------------------------------------------------------

function readFilters(params) {

  const size = Number(params.get('size'));
  const pageSize = PAGE_SIZES.includes(size) ? size : 50;
  const page = Number(params.get('page') ?? 0);
  const q = (params.get('q') ?? '').trim();
  const category = (params.get('category') ?? '').trim().toLowerCase();
  const status = params.get('status');
  const sort = params.get('sort');
  return {
    q: q.length >= 3 && q.length <= 200 ? q : '',
    category: CATEGORIES.some((option) => option.value === category) ? category : '',
    status: STATUS_OPTIONS.some((option) => option.value === status) ? status : 'all',
    sort: SORT_OPTIONS.some((option) => option.value === sort) ? sort : 'volume',
    page: Number.isInteger(page) && page >= 0 && page * pageSize <= MAX_OFFSET ? page : 0,
    pageSize,
  };
}







// -----------------------------------------------------------
// useMarketFilters
// -----------------------------------------------------------
//
// The filter state, stored in the URL query, plus
// setFilters, which merges in a patch of changed filters —
// any change but a page move goes back to the first page;
// defaults are left out of the URL. The merge starts from
// the CURRENT query, kept in a ref after every render:
// react-router's functional setParams would hand it the
// query of the render that created the caller, and the
// debounced search, landing 400 ms after the keystroke that
// armed it, would undo a filter picked in between.
//
// Used by:
//   - Markets (below)
// -----------------------------------------------------------

function useMarketFilters() {

  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);


  // The query of the latest render — a setFilters handed out
  // renders ago (the debounced search's) still merges into it
  const latestParams = useRef(params);
  useEffect(() => {
    latestParams.current = params;
  }, [params]);


  const setFilters = (patch) => {
    const next = { ...readFilters(latestParams.current), ...patch };
    if (!('page' in patch)) next.page = 0;

    const query = {};
    if (next.q) query.q = next.q;
    if (next.category) query.category = next.category;
    if (next.status !== 'all') query.status = next.status;
    if (next.sort !== 'volume') query.sort = next.sort;
    if (next.page > 0) query.page = String(next.page);
    if (next.pageSize !== 50) query.size = String(next.pageSize);
    setParams(query, { replace: true });
  };


  return { filters, setFilters };
}







// -----------------------------------------------------------
// SearchField
// -----------------------------------------------------------
//
// The question search: typing updates the URL 400 ms after
// the last keystroke, and only with 3+ characters (fewer
// clears the search — the hint says why). Enter on a pasted
// condition id opens that market instead.
//
// Used by:
//   - FiltersBar (below)
// -----------------------------------------------------------

function SearchField({ value, onSearch }) {

  const navigate = useNavigate();
  const [text, setText] = useState(value);


  // Follow the URL when it changes from outside (back button)
  useEffect(() => {
    setText(value);
  }, [value]);


  // Debounced push into the URL
  useEffect(() => {
    const trimmed = text.trim();
    if (trimmed === value || isConditionId(trimmed)) return undefined;
    const timer = setTimeout(() => onSearch(trimmed.length >= 3 ? trimmed : ''), 400);
    return () => clearTimeout(timer);
  }, [text]);


  const trimmed = text.trim();
  const tooShort = trimmed.length > 0 && trimmed.length < 3;
  const pastedId = isConditionId(trimmed);

  return (
    <TextField
      size="small"
      value={text}
      onChange={(event) => setText(event.target.value)}
      onKeyDown={(event) => {
        if (event.key === 'Enter' && pastedId) navigate(`/markets/${normalizeHex(trimmed)}`);
      }}
      placeholder="Search by question or paste a condition id…"
      helperText={pastedId ? 'Press Enter to open this market' : tooShort ? 'Type at least 3 characters' : ' '}
      slotProps={{
        input: {
          startAdornment: (
            <InputAdornment position="start">
              <SearchRoundedIcon sx={{ fontSize: 19 }} />
            </InputAdornment>
          ),
        },
        htmlInput: { 'aria-label': 'Search markets', maxLength: 200 },
        formHelperText: { sx: { mx: 0.5, minHeight: 20 } },
      }}
      sx={{ flex: '1 1 320px', minWidth: 0, backgroundColor: 'transparent' }}
    />
  );
}







// -----------------------------------------------------------
// FiltersBar
// -----------------------------------------------------------
//
// One row above the grid scoping everything under it: the
// search, then category, status and sort; wraps on narrow
// screens.
//
// Used by:
//   - Markets (below)
// -----------------------------------------------------------

function FiltersBar({ filters, setFilters }) {
  return (
    <div className="flex flex-wrap items-start gap-3">
      <SearchField value={filters.q} onSearch={(q) => setFilters({ q })} />

      <TextField
        select
        size="small"
        label="Category"
        value={filters.category}
        onChange={(event) => setFilters({ category: event.target.value })}
        slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}
        sx={{ width: 210 }}
      >
        <MenuItem value="">All categories</MenuItem>
        {CATEGORIES.map((c) => <MenuItem key={c.value} value={c.value}>{c.label}</MenuItem>)}
      </TextField>

      <ToggleButtonGroup
        size="small"
        exclusive
        value={filters.status}
        onChange={(event, status) => status && setFilters({ status })}
        aria-label="Status"
        sx={{ height: 40 }}
      >
        {STATUS_OPTIONS.map((option) => (
          <ToggleButton key={option.value} value={option.value} sx={{ px: 1.5 }}>{option.label}</ToggleButton>
        ))}
      </ToggleButtonGroup>

      <TextField
        select
        size="small"
        label="Sort"
        value={filters.sort}
        onChange={(event) => setFilters({ sort: event.target.value })}
        sx={{ width: 230 }}
      >
        {SORT_OPTIONS.map((option) => <MenuItem key={option.value} value={option.value}>{option.label}</MenuItem>)}
      </TextField>
    </div>
  );
}







// -----------------------------------------------------------
// Markets (default export)
// -----------------------------------------------------------
//
// The heading, the filters, the ready: false notice and the
// server-paginated grid; a row click opens the market.
//
// Used by:
//   - App.jsx — route /markets
// -----------------------------------------------------------

export default function Markets() {

  const navigate = useNavigate();
  const { filters, setFilters } = useMarketFilters();
  const columns = useMemo(() => marketColumns(), []);

  const endpoint = apiUrl('/markets', {
    q: filters.q || null,
    category: filters.category || null,
    status: filters.status !== 'all' ? filters.status : null,
    sort: filters.sort,
    limit: filters.pageSize,
    offset: filters.page * filters.pageSize,
  });
  const { data, loadingData, error, refetch } = useFetchData(endpoint);


  // Keep the previous page on screen while the next one loads
  const lastData = useRef(null);
  if (data) lastData.current = data;
  const shown = data ?? lastData.current;


  const rows = shown?.markets ?? [];
  const notReady = shown?.ready === false;
  const hasNextPage = Boolean(shown?.has_more) && (filters.page + 1) * filters.pageSize <= MAX_OFFSET;

  // Unknown total (-1) while the API has more (also past the
  // offset cap: more exist, they just cannot be paged to); on
  // the real last page it is exact — otherwise MUI keeps
  // printing "of more than" even for an empty or final page
  const rowCount = shown?.has_more ? -1 : filters.page * filters.pageSize + rows.length;

  // With the total unknown MUI keeps "Go to next page" enabled
  // whatever paginationMeta says, so on the last page short of
  // the offset cap the button is switched off by hand — the
  // next offset would be refused
  const atOffsetCap = Boolean(shown?.has_more) && !hasNextPage;

  // A row the API sent without a condition id still needs an
  // id of its own — the grid throws on a row without one and
  // the whole page goes blank — so it falls back to its place
  // in the list
  const rowId = (row) => row.condition_id ?? `row-${rows.indexOf(row)}`;

  const overlay = notReady
    ? {
        title: 'The market list is still being prepared',
        text: 'The list is built from the market statistics, which are complete once the initial analytics aggregate backfill finishes. You can open a market right now, though — paste its condition id into the search field.',
        tone: 'pending',
        icon: HourglassTopRoundedIcon,
      }
    : {
        title: 'No markets found',
        text: 'No market matches the chosen filters — change the search phrase or the filters.',
        icon: SearchOffRoundedIcon,
      };


  return (
    <AdminPageLayout>
      <PageTitle
        title="Markets"
        subtitle="All traded Polymarket markets with their trading statistics"
      />

      <div className="flex flex-col gap-3">
        <FiltersBar filters={filters} setFilters={setFilters} />

        {notReady && (
          <Alert severity="info" sx={{ borderRadius: '12px' }}>
            The analytics aggregates are still being prepared — the market list may be incomplete until the initial backfill finishes.
          </Alert>
        )}

        {error && <QueryError error={error} onRetry={refetch} />}

        <Panel flush>
          <DataGrid
            rows={rows}
            columns={columns}
            getRowId={rowId}
            rowHeight={58}
            columnHeaderHeight={44}
            loading={loadingData}
            disableColumnSorting
            disableColumnMenu
            disableRowSelectionOnClick
            paginationMode="server"
            rowCount={rowCount}
            paginationMeta={{ hasNextPage }}
            pageSizeOptions={PAGE_SIZES}
            paginationModel={{ page: filters.page, pageSize: filters.pageSize }}
            onPaginationModelChange={(model) => setFilters({ page: model.pageSize !== filters.pageSize ? 0 : model.page, pageSize: model.pageSize })}
            onRowClick={(params) => navigate(`/markets/${params.row.condition_id}`)}
            slots={{ noRowsOverlay: GridEmptyOverlay }}
            slotProps={{
              noRowsOverlay: overlay,
              loadingOverlay: { variant: 'linear-progress', noRowsVariant: 'linear-progress' },
              basePagination: atOffsetCap ? { material: { slotProps: { actions: { nextButton: { disabled: true } } } } } : undefined,
            }}
            sx={{ ...GRID_SX, height: rows.length ? `min(${44 + rows.length * 58 + 56}px, max(460px, calc(100vh - 330px)))` : 360, borderRadius: '12px' }}
          />
        </Panel>
      </div>
    </AdminPageLayout>
  );
}
