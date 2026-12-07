// -----------------------------------------------------------
//  [*] WalletDetail — WalletPositions
//
//  Every market the wallet traded — closed positions
//  included — with realized or marked PnL, paged on the
//  server:
//
//    GET /django/api/wallets/<address>?sort&limit&offset
//
//  Sort by absolute PnL (biggest first) or by the latest
//  trade. A wallet with too many positions cannot be ranked
//  by PnL in time (the API answers 503 and suggests
//  sort=recent): the grid then switches to the latest trades
//  and says why. The position column names the side in its own
//  outcome (the amount, then that outcome's name), the entry
//  price is in that side's token (a "No" holder paid
//  1 − vwap_short1), cash is the net USD flow of the
//  wallet's fills there — net of the on-chain fees (V2 era;
//  the pre-2026-04-28 tape has none), and so is the PnL.
//
//  Each page's markets are reported up (onMarkets) so the
//  fills table below can name them; the row button filters
//  those fills to one market (onShowFills). While the
//  aggregates bootstrap (ready: false) the list is empty and
//  the grid says why.
//
//  Split into (root component last):
//
//    PAGE_SIZES      — the grid's page sizes
//    PNL_KIND_LABELS — realized / marked as short tags
//    positionText    — the held side in its outcome's words
//    entryPrice      — the held side's entry price
//    positionColumns — the grid columns
//    WalletPositions — the panel (default export)
//
//  Used by:
//    - WalletDetail
// -----------------------------------------------------------

import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Alert, IconButton, ToggleButton, ToggleButtonGroup, Tooltip } from '@mui/material';
import { DataGrid } from '@mui/x-data-grid';
import ReceiptLongOutlinedIcon from '@mui/icons-material/ReceiptLongOutlined';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';

import Panel from '@/components/Admin/Widget/Panel';
import GridEmptyOverlay from '@/components/DatagridCustomComponents/GridEmptyOverlay';
import { GRID_SX } from '@/components/DatagridCustomComponents/gridStyles';
import QueryError from '@/components/Other/QueryError/QueryError';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { categoryLabel } from '@/utils/constants';
import { EMPTY, formatPrice, formatTokens, formatUsd } from '@/utils/format';
import { formatDateTime, formatRelative } from '@/utils/timestamps';


// Page sizes offered by the grid footer (the API caps at 500)
const PAGE_SIZES = [25, 50, 100];

// realized = resolved market; marked = open, at the last
// maker price
const PNL_KIND_LABELS = {
  realized: 'realized',
  marked: 'marked',
};







// -----------------------------------------------------------
// positionText
// -----------------------------------------------------------
//
// position1 (net, token1 units) → the held side in its own
// outcome's words; a flat position reads "Closed".
//
// Used by:
//   - positionColumns (below)
// -----------------------------------------------------------

function positionText(row) {

  const position = Number(row.position1);
  if (!Number.isFinite(position) || Math.abs(position) < 1e-6) return 'Closed';

  const outcome = position > 0 ? row.outcomes?.[0] ?? 'Outcome 1' : row.outcomes?.[1] ?? 'Outcome 2';
  return `${formatTokens(Math.abs(position))} ${outcome}`;
}







// -----------------------------------------------------------
// entryPrice
// -----------------------------------------------------------
//
// The average entry price of the side the wallet holds, in
// that side's own token (a flat position shows the long
// side's VWAP when it has one).
//
// Used by:
//   - positionColumns (below)
// -----------------------------------------------------------

function entryPrice(row) {

  if (Number(row.position1) < 0) {
    return row.vwap_short1 === null || row.vwap_short1 === undefined ? null : 1 - row.vwap_short1;
  }
  return row.vwap_long1;
}







// -----------------------------------------------------------
// positionColumns
// -----------------------------------------------------------
//
// The grid columns; the last one is the "fills in this
// market" button. Sorting is the server's (the toggle).
//
// Used by:
//   - WalletPositions (below)
// -----------------------------------------------------------

function positionColumns(onShowFills) {
  return [
    {
      field: 'question',
      headerName: 'Market',
      flex: 1,
      minWidth: 240,
      renderCell: (params) => (
        <div className="min-w-0 py-1.5 leading-snug">
          <Link
            to={`/markets/${params.row.condition_id}`}
            onClick={(event) => event.stopPropagation()}
            className="no-underline text-gray-900 hover:text-primary font-medium line-clamp-2 whitespace-normal"
            title={params.row.question ?? params.row.condition_id}
          >
            {params.row.question ?? <span className="font-mono text-gray-500">{params.row.condition_id}</span>}
          </Link>
          <div className="mt-0.5 text-[11px] text-gray-500">{categoryLabel(params.row.category) ?? EMPTY}</div>
        </div>
      ),
    },
    { field: 'position1', headerName: 'Position', width: 140, align: 'right', headerAlign: 'right', valueGetter: (value, row) => positionText(row) },
    {
      field: 'entry',
      headerName: 'Entry price',
      description: 'Average purchase price of the held side\'s token',
      width: 110,
      align: 'right',
      headerAlign: 'right',
      valueGetter: (value, row) => entryPrice(row),
      valueFormatter: (value) => formatPrice(value),
    },
    {
      field: 'cash',
      headerName: 'Cash flow',
      description: 'Net USD flow of the wallet\'s trades in this market',
      width: 130,
      align: 'right',
      headerAlign: 'right',
      renderCell: (params) => <SignedValue value={params.value} className="!font-normal" />,
    },
    { field: 'usd_vol', headerName: 'Volume', width: 100, align: 'right', headerAlign: 'right', valueFormatter: (value) => formatUsd(value) },
    {
      field: 'pnl',
      headerName: 'PnL',
      width: 150,
      align: 'right',
      headerAlign: 'right',
      renderCell: (params) => (
        <span className="inline-flex items-baseline gap-1.5">
          <SignedValue value={params.value} />
          {params.row.pnl_kind && <span className="text-[11px] text-gray-400">{PNL_KIND_LABELS[params.row.pnl_kind] ?? params.row.pnl_kind}</span>}
        </span>
      ),
    },
    {
      field: 'resolved',
      headerName: 'Status',
      width: 110,
      renderCell: (params) => (params.value
        ? <StatusChip tone="neutral" label="Resolved" size="small" />
        : <StatusChip tone="info" label="Open" size="small" />),
    },
    {
      field: 'last_at',
      headerName: 'Last',
      description: 'Last trade in this market',
      width: 120,
      renderCell: (params) => <span title={formatDateTime(params.value)}>{formatRelative(params.value)}</span>,
    },
    {
      field: 'actions',
      headerName: '',
      width: 56,
      sortable: false,
      renderCell: (params) => (
        <Tooltip title="Show the fills in this market">
          <IconButton
            size="small"
            aria-label="Show the fills in this market"
            onClick={(event) => {
              event.stopPropagation();
              onShowFills(params.row.condition_id, params.row.question);
            }}
          >
            <ReceiptLongOutlinedIcon sx={{ fontSize: 18 }} />
          </IconButton>
        </Tooltip>
      ),
    },
  ];
}







// -----------------------------------------------------------
// WalletPositions (default export)
// -----------------------------------------------------------
//
// `address` comes validated and lowercase; `onMarkets` is
// handed every loaded page's rows; `onShowFills`, given a
// condition id and its question, filters the fills section.
//
// Used by:
//   - WalletDetail
// -----------------------------------------------------------

export default function WalletPositions({ address, onMarkets, onShowFills }) {

  const navigate = useNavigate();
  const [sort, setSort] = useState('pnl');
  const [paginationModel, setPaginationModel] = useState({ page: 0, pageSize: 50 });
  const columns = useMemo(() => positionColumns(onShowFills), [onShowFills]);

  const endpoint = apiUrl(`/wallets/${address}`, {
    sort,
    limit: paginationModel.pageSize,
    offset: paginationModel.page * paginationModel.pageSize,
  });
  const { data, loadingData, error, refetch } = useFetchData(endpoint);
  const [fellBack, setFellBack] = useState(false);


  // Too many positions to rank by PnL in time → the latest trades
  useEffect(() => {
    if (sort !== 'pnl' || error?.response?.status !== 503) return;
    setSort('recent');
    setFellBack(true);
    setPaginationModel((model) => ({ ...model, page: 0 }));
  }, [error, sort]);


  // Keep the previous page on screen while the next one loads
  const lastData = useRef(null);
  if (data) lastData.current = data;
  const shown = data ?? lastData.current;


  // Report the page's markets up for the fills table
  useEffect(() => {
    if (data?.positions?.items?.length) onMarkets(data.positions.items);
  }, [data, onMarkets]);


  const rows = shown?.positions?.items ?? [];
  const notReady = shown?.ready === false;
  const hasNextPage = Boolean(shown?.positions?.has_more);

  // Unknown total (-1) while more pages exist; on the last page
  // it is exact — otherwise MUI keeps printing "of more than"
  // even for an empty list
  const rowCount = hasNextPage ? -1 : paginationModel.page * paginationModel.pageSize + rows.length;

  // A row the API sent without a condition id still needs an
  // id of its own — the grid throws on a row without one and
  // the whole page goes blank — so it falls back to its place
  // in the list
  const rowId = (row) => row.condition_id ?? `row-${rows.indexOf(row)}`;

  const overlay = notReady
    ? {
        title: 'The positions are still being computed',
        text: 'The position list appears once the initial analytics aggregate backfill finishes. The fills below are shown already.',
        tone: 'pending',
        icon: HourglassTopRoundedIcon,
      }
    : { title: 'No positions', text: 'This wallet has no positions in any market yet.' };

  const sortToggle = (
    <ToggleButtonGroup
      size="small"
      exclusive
      value={sort}
      onChange={(event, value) => {
        if (!value) return;
        setSort(value);
        setPaginationModel((model) => ({ ...model, page: 0 }));
      }}
      aria-label="Sort"
    >
      <ToggleButton value="pnl" sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>By PnL</ToggleButton>
      <ToggleButton value="recent" sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>Most recent</ToggleButton>
    </ToggleButtonGroup>
  );


  return (
    <Panel
      title="Positions"
      subtitle="Every market the wallet traded, with realized or marked PnL (net of on-chain fees; before 2026-04-28 without them)"
      actions={sortToggle}
      flush
    >
      {fellBack && sort === 'recent' && (
        <div className="px-4 sm:px-5 pb-3">
          <Alert severity="info" sx={{ borderRadius: '12px' }}>
            There are too many positions to sort by PnL in time — showing the most recent instead.
          </Alert>
        </div>
      )}
      {error && !(sort === 'pnl' && error.response?.status === 503) && <div className="px-4 sm:px-5 pb-3"><QueryError error={error} onRetry={refetch} /></div>}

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
        paginationModel={paginationModel}
        onPaginationModelChange={(model) => setPaginationModel(model.pageSize !== paginationModel.pageSize ? { ...model, page: 0 } : model)}
        onRowClick={(params) => navigate(`/markets/${params.row.condition_id}`)}
        slots={{ noRowsOverlay: GridEmptyOverlay }}
        slotProps={{
          noRowsOverlay: overlay,
          loadingOverlay: { variant: 'linear-progress', noRowsVariant: 'linear-progress' },
        }}
        sx={{ ...GRID_SX, height: rows.length ? Math.min(560, 44 + rows.length * 58 + 56) : 300, borderRadius: '0 0 12px 12px' }}
      />
    </Panel>
  );
}
