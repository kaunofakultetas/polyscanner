// -----------------------------------------------------------
//  [*] Tables — FillsTable
//
//  Raw on-chain fills (OrderFilled events, from the order
//  signer's point of view) as a table with keyset "load
//  more". The same table serves both sides:
//    - mode "market" — a market's fills: the wallet column
//      links to each signer; outcome names come from the
//      market's `outcomes`
//    - mode "wallet" — one wallet's fills across markets:
//      the market column shows the question when the page
//      knows it (`markets`, mapping a condition_id to its
//      question and outcomes, built from the wallet's
//      positions), else the condition id
//
//  Each row: local time (seconds), who / which market, maker
//  or taker, "Bought" / "Sold" with the outcome token
//  actually traded, price of that token in cents, USD
//  amount, token amount, data source (the historical tape
//  is rounded to cents, chain rows are exact) and the
//  transaction with its Polygonscan link.
//
//  Paging state lives in the useKeysetFeed the parent owns
//  (the parent also owns the filters that shape its URL).
//
//  Split into (root component last):
//
//    DIRECTION_LABELS — BUY / SELL in words
//    SOURCE_LABELS    — tape / chain in words
//    outcomeLabel     — token1 / token2 → outcome name
//    fillColumns      — the column set per mode
//    LoadMoreBar      — count, window and "Show more"
//    FillsTable       — the table (default export)
//
//  Used by:
//    - MarketFills (MarketDetail), WalletFills (WalletDetail)
// -----------------------------------------------------------

import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '@mui/material';
import ExpandMoreRoundedIcon from '@mui/icons-material/ExpandMoreRounded';

import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import HexId from '@/components/Other/HexId/HexId';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import { errorText } from '@/utils/api';
import { EMPTY, formatNumber, formatPrice, formatTokens, formatUsd } from '@/utils/format';
import { LOCAL_TIME_ZONE, formatDateTime, formatRelative } from '@/utils/timestamps';


// The signer's side of the fill
const DIRECTION_LABELS = {
  BUY: 'Bought',
  SELL: 'Sold',
};

// Where the row comes from: the downloaded tape (history
// before the V2 switch, amounts rounded to cents) or decoded
// from chain (exact)
const SOURCE_LABELS = {
  tape: 'Archive',
  chain: 'Chain',
};







// -----------------------------------------------------------
// outcomeLabel
// -----------------------------------------------------------
//
// The outcome token a fill traded, by name: side "token1" is
// outcome 0 (the market's first outcome name), "token2"
// outcome 1; without the market's outcome names it says
// "Outcome 1" / "Outcome 2"; a fill of a market not yet in
// the catalog has no side at all.
//
// Used by:
//   - fillColumns (below) — the "Action" column
// -----------------------------------------------------------

function outcomeLabel(side, outcomes) {

  if (side === 'token1') return outcomes?.[0] ?? 'Outcome 1';
  if (side === 'token2') return outcomes?.[1] ?? 'Outcome 2';
  return EMPTY;
}







// -----------------------------------------------------------
// fillColumns
// -----------------------------------------------------------
//
// The DataTable columns for a mode: "market" shows the
// wallet, "wallet" the market and the data source.
//
// Used by:
//   - FillsTable (below)
// -----------------------------------------------------------

function fillColumns(mode, outcomes, markets) {

  const timeColumn = {
    key: 'time',
    label: 'Time',
    headerTitle: `Local time (${LOCAL_TIME_ZONE})`,
    render: (row) => (
      <span title={formatRelative(row.time)} className="text-gray-700">
        {formatDateTime(row.time, { seconds: true })}
      </span>
    ),
  };

  const walletColumn = {
    key: 'address',
    label: 'Wallet',
    render: (row) => <HexId value={row.address} to={`/wallets/${row.address}`} explorer="address" />,
  };

  const marketColumn = {
    key: 'condition_id',
    label: 'Market',
    wrap: true,
    render: (row) => {
      const market = markets?.get(row.condition_id);
      if (market?.question) {
        return (
          <Link to={`/markets/${row.condition_id}`} className="text-primary no-underline hover:underline line-clamp-2 min-w-[220px] max-w-[380px] inline-block" title={market.question}>
            {market.question}
          </Link>
        );
      }
      return <HexId value={row.condition_id} to={row.condition_id ? `/markets/${row.condition_id}` : undefined} />;
    },
  };

  const actionColumn = {
    key: 'direction',
    label: 'Action',
    render: (row) => {
      const names = mode === 'wallet' ? markets?.get(row.condition_id)?.outcomes : outcomes;
      return (
        <span>
          <span className={`font-semibold ${row.direction === 'BUY' ? 'text-gray-900' : 'text-gray-600'}`}>{DIRECTION_LABELS[row.direction] ?? row.direction}</span>{' '}
          <span className="text-gray-700">{outcomeLabel(row.side, names)}</span>
        </span>
      );
    },
  };

  const roleColumn = {
    key: 'role',
    label: 'Role',
    headerTitle: 'Maker — the resting order; taker — the summary record of the order that filled it',
    render: (row) => (
      <span className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-semibold ${row.role === 'maker' ? 'bg-gray-100 text-gray-700' : 'bg-info-soft text-info-ink'}`}>
        {row.role === 'maker' ? 'Maker' : 'Taker'}
      </span>
    ),
  };

  const numberColumns = [
    { key: 'price', label: 'Price', align: 'right', headerTitle: 'The price of the outcome token bought / sold', render: (row) => formatPrice(row.price) },
    { key: 'usd_amount', label: 'Amount', align: 'right', render: (row) => formatUsd(row.usd_amount, { compact: false }) },
    { key: 'token_amount', label: 'Size', align: 'right', headerTitle: 'Outcome tokens', render: (row) => formatTokens(row.token_amount) },
  ];

  const sourceColumn = {
    key: 'source',
    label: 'Source',
    headerTitle: 'Archive — the historical record (amounts rounded to cents); chain — decoded from Polygon (exact)',
    render: (row) => <span className="text-gray-500">{SOURCE_LABELS[row.source] ?? row.source ?? EMPTY}</span>,
  };

  const txColumn = {
    key: 'tx_hash',
    label: 'Transaction',
    render: (row) => <HexId value={row.tx_hash} explorer="tx" head={8} tail={4} />,
  };


  if (mode === 'wallet') {
    return [timeColumn, marketColumn, roleColumn, actionColumn, ...numberColumns, sourceColumn, txColumn];
  }
  return [timeColumn, walletColumn, roleColumn, actionColumn, ...numberColumns, txColumn];
}







// -----------------------------------------------------------
// LoadMoreBar
// -----------------------------------------------------------
//
// Under the table: how many fills are shown and over which
// window (the server's since / until, pinned for every
// page), and the "Show more" button while there are
// more — or the retry line after a failed page.
//
// Used by:
//   - FillsTable (below)
// -----------------------------------------------------------

function LoadMoreBar({ feed }) {

  if (!feed.items.length) return null;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 pt-3">
      <div className="text-xs text-gray-500 tabular-nums">
        Showing {formatNumber(feed.items.length)} fills
        {feed.range && <> · {formatDateTime(feed.range.since)} – {formatDateTime(feed.range.until)}</>}
        {!feed.hasMore && <> · all fills of this period</>}
      </div>

      <div className="flex items-center gap-3">
        {feed.moreError && <span className="text-xs font-semibold text-bad-ink">{errorText(feed.moreError)}</span>}
        {feed.hasMore && (
          <Button
            variant="outlined"
            size="small"
            startIcon={<ExpandMoreRoundedIcon />}
            onClick={feed.loadMore}
            disabled={feed.loadingMore}
          >
            {feed.loadingMore ? 'Loading…' : feed.moreError ? 'Try again' : 'Show more'}
          </Button>
        )}
      </div>
    </div>
  );
}







// -----------------------------------------------------------
// FillsTable (default export)
// -----------------------------------------------------------
//
// `feed` is a useKeysetFeed result; `emptyTitle` /
// `emptyText` explain an empty window; `errorActions` are
// extra buttons next to the retry of a failed first page
// (the wallet page offers shorter windows after a timeout).
//
// Used by:
//   - MarketFills, WalletFills
// -----------------------------------------------------------

export default function FillsTable({ feed, mode = 'market', outcomes, markets, emptyTitle, emptyText, errorActions }) {

  const columns = useMemo(() => fillColumns(mode, outcomes, markets), [mode, outcomes, markets]);


  if (feed.error) {
    return (
      <QueryError error={feed.error} onRetry={feed.reload}>
        {errorActions}
      </QueryError>
    );
  }


  const empty = feed.loading
    ? <PageLoading minHeight={160} />
    : <EmptyState compact title={emptyTitle ?? 'No fills'}>{emptyText}</EmptyState>;

  return (
    <div>
      <DataTable
        columns={columns}
        rows={feed.items}
        rowKey={(row, index) => `${row.tx_hash}:${row.log_index}:${index}`}
        dim={feed.loading && feed.items.length > 0}
        empty={empty}
        maxHeight={620}
        dense
      />
      <LoadMoreBar feed={feed} />
    </div>
  );
}
