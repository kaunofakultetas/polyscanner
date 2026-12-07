// -----------------------------------------------------------
//  [*] Admin — WalletDetail (route /wallets/:address)
//
//  One wallet (an order signer), top to bottom:
//    - profile   — identity, results tiles, research scores
//                  (WalletProfile)
//    - positions — every market it traded, with PnL, paged
//                  on the server (WalletPositions)
//    - fills     — its own fills, keyset "load more", with an
//                  optional one-market filter (WalletFills)
//
//  GET /django/api/wallets/<address>?sort=recent&limit=1
//  loads the profile (the positions grid pages on its own;
//  "recent" because ranking every position of a big wallet
//  by PnL can time out, and the profile does not need it).
//  The address is validated first (0x + 40 hex, lowercased).
//  404 — the aggregates are ready and the wallet has neither
//  stats nor positions — gets a "not found" page; while they
//  bootstrap (ready: false) the page still renders: the fills
//  come straight from the trade tape and work regardless.
//
//  The positions grid reports each page's markets up, so the
//  fills table can print questions instead of condition ids;
//  its row button filters the fills to that market and
//  scrolls down to them.
//
//  Split into (root component last):
//
//    PageMessage  — the full-page invalid / not-found state
//    WalletDetail — the page itself (default export)
// -----------------------------------------------------------

import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Alert, Button } from '@mui/material';
import PersonSearchOutlinedIcon from '@mui/icons-material/PersonSearchOutlined';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import QueryError from '@/components/Other/QueryError/QueryError';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl, isAddress, normalizeHex } from '@/utils/api';
import { shortHex } from '@/utils/format';

import WalletProfile from './WalletProfile/WalletProfile';
import WalletPositions from './WalletPositions/WalletPositions';
import WalletFills from './WalletFills/WalletFills';







// -----------------------------------------------------------
// PageMessage
// -----------------------------------------------------------
//
// A whole-page EmptyState (invalid address, unknown wallet)
// with the way to the leaderboard.
//
// Used by:
//   - WalletDetail (below)
// -----------------------------------------------------------

function PageMessage({ title, children }) {
  return (
    <AdminPageLayout>
      <PageTitle title="Wallet" />
      <div className="bg-white rounded-[12px] border border-rule">
        <EmptyState
          icon={PersonSearchOutlinedIcon}
          title={title}
          action={<Button component={Link} to="/leaderboard" variant="contained">Go to the leaderboard</Button>}
        >
          {children}
        </EmptyState>
      </div>
    </AdminPageLayout>
  );
}







// -----------------------------------------------------------
// WalletDetail (default export)
// -----------------------------------------------------------
//
// Validates the route address, loads the profile, and holds
// the state the sections share: the markets seen so far and
// the fills' market filter (both reset per address).
//
// Used by:
//   - App.jsx — route /wallets/:address
// -----------------------------------------------------------

export default function WalletDetail() {

  const { address: rawAddress } = useParams();
  const address = normalizeHex(rawAddress);
  const valid = isAddress(address);

  const profile = useFetchData(valid ? apiUrl(`/wallets/${address}`, { sort: 'recent', limit: 1 }) : null, null, true);

  const [markets, setMarkets] = useState(() => new Map());
  const [marketFilter, setMarketFilter] = useState(null);
  const fillsRef = useRef(null);


  // Another wallet: forget the previous one's markets / filter
  useEffect(() => {
    setMarkets(new Map());
    setMarketFilter(null);
  }, [address]);


  // Merge a positions page into the condition id → market map
  const rememberMarkets = useCallback((items) => {
    setMarkets((previous) => {
      const next = new Map(previous);
      for (const item of items) next.set(item.condition_id, { question: item.question, outcomes: item.outcomes });
      return next;
    });
  }, []);


  // A positions row button: filter the fills, bring them into view
  const showFills = useCallback((conditionId, question) => {
    setMarketFilter({ conditionId, question });
    fillsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, []);


  if (!valid) {
    return (
      <PageMessage title="Invalid wallet address">
        A wallet address must be "0x" followed by 40 hexadecimal characters.
      </PageMessage>
    );
  }

  if (profile.error?.response?.status === 404) {
    return (
      <PageMessage title="Wallet not found">
        This wallet has neither stats nor positions — it has not signed any orders in Polymarket markets.
      </PageMessage>
    );
  }


  const title = `Wallet ${shortHex(address)}`;

  return (
    <AdminPageLayout>
      <PageTitle
        title={title}
        subtitle="The order signer's results, positions and fills"
      />

      {profile.loadingData && <PageLoading label="Loading the wallet…" minHeight={320} />}
      {!profile.loadingData && !profile.data && <QueryError error={profile.error} onRetry={profile.refetch} />}

      {profile.data && (
        <div className="flex flex-col gap-4">
          {profile.data.ready === false && (
            <Alert severity="info" sx={{ borderRadius: '12px' }}>
              The analytics aggregates are still being prepared — positions and stats appear once the initial
              backfill finishes. The fills are shown already.
            </Alert>
          )}

          <WalletProfile detail={profile.data} />
          <WalletPositions address={address} onMarkets={rememberMarkets} onShowFills={showFills} />

          <div ref={fillsRef} className="scroll-mt-4">
            <WalletFills
              key={address}
              address={address}
              markets={markets}
              marketFilter={marketFilter}
              onClearMarket={() => setMarketFilter(null)}
              lastActivity={profile.data.stats?.last_at}
            />
          </div>
        </div>
      )}
    </AdminPageLayout>
  );
}
