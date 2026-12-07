// -----------------------------------------------------------
//  [*] Admin — MarketDetail (route /markets/:conditionId)
//
//  One market, top to bottom:
//    - heading   — the question, with category, status and
//                  neg-risk chips
//    - details   — outcomes + token ids, resolution, ids,
//                  event, description (MarketHeader) beside
//                  the trading stats tiles (MarketStats)
//    - candles   — hourly OHLC + volume (MarketCandles)
//    - holders   — top 20 long / short with PnL
//                  (MarketHolders)
//    - smart money — where the skilled wallets stand, with
//                  the research verdict and the price's
//                  staleness (MarketSmartMoney)
//    - fills     — the newest raw fills, keyset "load more"
//                  (MarketFills)
//
//  GET /django/api/markets/<id> feeds the heading, details,
//  stats and holders; candles, smart money and fills fetch
//  their own. The id is validated before any request (0x + 64
//  hex, lowercased); 404 gets a "not found" page of its own.
//  Both of those pages name the browser tab after their
//  message — they have no heading that would.
//  With ready: false the document is complete except stats
//  and holders — those panels explain the wait themselves.
//
//  Split into (root component last):
//
//    Breadcrumb   — "Markets › …" back link
//    TitleChips   — category / status / neg-risk chips
//    PageMessage   — the full-page invalid / not-found state
//    MarketFailure — a market that could not be read
//    MarketDetail  — the page itself (default export)
// -----------------------------------------------------------

import { Link, useParams } from 'react-router-dom';
import { Button } from '@mui/material';
import ChevronRightRoundedIcon from '@mui/icons-material/ChevronRightRounded';
import SearchOffRoundedIcon from '@mui/icons-material/SearchOffRounded';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import QueryError from '@/components/Other/QueryError/QueryError';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import useDocumentTitle from '@/hooks/useDocumentTitle';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl, isConditionId, normalizeHex } from '@/utils/api';
import { categoryLabel } from '@/utils/constants';
import { shortHex } from '@/utils/format';

import MarketHeader from './MarketHeader/MarketHeader';
import MarketStats from './MarketStats/MarketStats';
import MarketCandles from './MarketCandles/MarketCandles';
import MarketHolders from './MarketHolders/MarketHolders';
import MarketSmartMoney from './MarketSmartMoney/MarketSmartMoney';
import MarketFills from './MarketFills/MarketFills';







// -----------------------------------------------------------
// Breadcrumb
// -----------------------------------------------------------
//
// The way back to the list, above the heading.
//
// Used by:
//   - MarketDetail (below)
// -----------------------------------------------------------

function Breadcrumb({ label }) {
  return (
    <nav aria-label="Breadcrumb" className="mb-2 flex items-center gap-1 text-[13px] text-gray-500 min-w-0">
      <Link to="/markets" className="no-underline text-primary hover:underline shrink-0">Markets</Link>
      <ChevronRightRoundedIcon sx={{ fontSize: 16 }} className="shrink-0" />
      <span className="truncate">{label}</span>
    </nav>
  );
}







// -----------------------------------------------------------
// TitleChips
// -----------------------------------------------------------
//
// The chips beside the question: category, open / resolved
// (with the winner), neg-risk and a closed-but-unresolved
// hint from the catalog flags.
//
// Used by:
//   - MarketDetail (below)
// -----------------------------------------------------------

function TitleChips({ market }) {

  const resolution = market.resolution;
  const category = categoryLabel(market.stats?.category);

  return (
    <>
      {category && <span className="rounded-full bg-white border border-gray-200 px-2.5 py-1 text-xs font-semibold text-gray-600">{category}</span>}
      {resolution
        ? <StatusChip tone="neutral" label={resolution.winning_outcome ? `Resolved · ${resolution.winning_outcome}` : 'Resolved · split payout'} />
        : <StatusChip tone="info" label={market.closed ? 'Closed, awaiting resolution' : 'Open'} />}
      {market.neg_risk && <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-600">Neg-risk</span>}
    </>
  );
}







// -----------------------------------------------------------
// PageMessage
// -----------------------------------------------------------
//
// A whole-page EmptyState (invalid id, unknown market) with
// the way back to the list. It renders no PageTitle, so it
// names the browser tab after its message itself — the tab
// would keep the previous page's title otherwise.
//
// Used by:
//   - MarketDetail (below)
// -----------------------------------------------------------

function PageMessage({ title, children }) {

  useDocumentTitle(title);


  return (
    <AdminPageLayout>
      <Breadcrumb label="Market" />
      <div className="bg-white rounded-[12px] border border-rule">
        <EmptyState
          icon={SearchOffRoundedIcon}
          title={title}
          action={<Button component={Link} to="/markets" variant="contained">Go to the market list</Button>}
        >
          {children}
        </EmptyState>
      </div>
    </AdminPageLayout>
  );
}







// -----------------------------------------------------------
// MarketFailure
// -----------------------------------------------------------
//
// A market whose read failed for any reason but a 404: its
// short id in the breadcrumb and in the browser tab (which
// would keep the previous page's title otherwise), the red
// QueryError with its retry under it.
//
// Used by:
//   - MarketDetail (below)
// -----------------------------------------------------------

function MarketFailure({ conditionId, error, onRetry }) {

  const label = shortHex(conditionId, 10, 8);
  useDocumentTitle(label);


  return (
    <AdminPageLayout>
      <Breadcrumb label={label} />
      <QueryError error={error} onRetry={onRetry} />
    </AdminPageLayout>
  );
}







// -----------------------------------------------------------
// MarketDetail (default export)
// -----------------------------------------------------------
//
// Validates the route id, loads the market document and lays
// the sections out; loading and errors take the whole page
// (nothing below makes sense without the document).
//
// Used by:
//   - App.jsx — route /markets/:conditionId
// -----------------------------------------------------------

export default function MarketDetail() {

  const { conditionId: rawId } = useParams();
  const conditionId = normalizeHex(rawId);
  const valid = isConditionId(conditionId);

  const { data, loadingData, error, refetch } = useFetchData(valid ? apiUrl(`/markets/${conditionId}`) : null, null, true);


  if (!valid) {
    return (
      <PageMessage title="Invalid market id">
        A market condition id must be "0x" followed by 64 hexadecimal characters.
      </PageMessage>
    );
  }

  if (error?.response?.status === 404) {
    return (
      <PageMessage title="Market not found">
        There is no such market in the catalog. New markets appear once they are discovered on chain.
      </PageMessage>
    );
  }

  if (loadingData || (!data && !error)) {
    return (
      <AdminPageLayout>
        <Breadcrumb label={shortHex(conditionId, 10, 8)} />
        <PageLoading label="Loading the market…" minHeight={360} />
      </AdminPageLayout>
    );
  }

  if (!data) return <MarketFailure conditionId={conditionId} error={error} onRetry={refetch} />;


  const title = data.question || shortHex(data.condition_id, 10, 8);

  return (
    <AdminPageLayout>
      <Breadcrumb label={title} />
      <PageTitle title={title} documentTitle={title}>
        <TitleChips market={data} />
      </PageTitle>

      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-stretch">
          <MarketHeader market={data} className="xl:col-span-5" />
          <MarketStats market={data} className="xl:col-span-7" />
        </div>

        <MarketCandles market={data} />
        <MarketHolders market={data} />
        <MarketSmartMoney market={data} />
        <MarketFills market={data} />
      </div>
    </AdminPageLayout>
  );
}
