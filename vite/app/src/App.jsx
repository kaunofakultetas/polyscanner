// -----------------------------------------------------------
//  [*] App — routing and global providers
//
//  The root of the React app: sets up the router, auth and
//  theme providers, and declares every route.
//
//  Route groups:
//    - public pages — /login (opening it also logs out)
//    - admin pages  — everything else, behind the `secured`
//                     guard (a session is required; every
//                     account is an administrator today);
//                     without one the guard sends the user to
//                     /login?next=<where they wanted to go>
//
//  Admin pages by sidebar section:
//    Main           — / (Overview)
//    Analytics      — /markets, /markets/:conditionId,
//                     /wallets/:address, /leaderboard
//    Edges          — /edges and its five research pages, plus
//                     one live crypto up/down window
//                     (/edges/crypto-updown/window/:conditionId;
//                     the old /langas/ path redirects there)
//    Administration — /system
//
//  Split into (root component last):
//
//    LegacyWindowRedirect — the window page's old path
//    AppRoutes            — the <Routes> table + guard
//    App                  — provider stack (default export)
// -----------------------------------------------------------

import { BrowserRouter, Routes, Route, Navigate, useLocation, useParams } from 'react-router-dom';
import { AuthProvider, useAuth } from './auth/AuthProvider';
import Providers from './providers';
import { loginPath } from '@/utils/api';

// Public pages
import LoginPage from '@/systemPages/PublicPages/Login/Login';

// Admin pages — analysis
import OverviewPage from '@/systemPages/AdminPages/Overview/Overview';
import MarketsPage from '@/systemPages/AdminPages/Markets/Markets';
import MarketDetailPage from '@/systemPages/AdminPages/MarketDetail/MarketDetail';
import WalletDetailPage from '@/systemPages/AdminPages/WalletDetail/WalletDetail';
import LeaderboardPage from '@/systemPages/AdminPages/Leaderboard/Leaderboard';

// Admin pages — edges (the research pages)
import EdgesHomePage from '@/systemPages/AdminPages/Edges/EdgesHome/EdgesHome';
import CalibrationPage from '@/systemPages/AdminPages/Edges/Calibration/Calibration';
import CryptoUpDownPage from '@/systemPages/AdminPages/Edges/CryptoUpDown/CryptoUpDown';
import UpdownWindowPage from '@/systemPages/AdminPages/Edges/UpdownWindow/UpdownWindow';
import SmartMoneyPage from '@/systemPages/AdminPages/Edges/SmartMoney/SmartMoney';
import SignalsPage from '@/systemPages/AdminPages/Edges/Signals/Signals';
import TraderTaxonomyPage from '@/systemPages/AdminPages/Edges/TraderTaxonomy/TraderTaxonomy';

// Admin pages — administration
import SystemPage from '@/systemPages/AdminPages/System/System';
import NotFoundPage from '@/systemPages/AdminPages/NotFound/NotFound';







// -----------------------------------------------------------
// LegacyWindowRedirect
// -----------------------------------------------------------
//
// The window page lived under /edges/crypto-updown/langas/
// while the app was in Lithuanian; a link kept from then
// lands on the same window under /window/, its query and
// hash carried over.
//
// Used by:
//   - AppRoutes (below) — the old /langas/ route
// -----------------------------------------------------------

function LegacyWindowRedirect() {
  const { conditionId } = useParams();
  const { search, hash } = useLocation();
  return <Navigate to={`/edges/crypto-updown/window/${conditionId}${search}${hash}`} replace />;
}







// -----------------------------------------------------------
// AppRoutes
// -----------------------------------------------------------
//
// The route table. The guard renders nothing while the
// session check is still running (so a logged-in user isn't
// bounced to /login before the check finishes) and passes
// authData on to the page.
//
// Used by:
//   - App (below)
// -----------------------------------------------------------

function AppRoutes() {

  const { authData, loading } = useAuth();
  const location = useLocation();


  // Session guard — remembers the requested page as ?next=
  const secured = (Component) => {
    if (loading) return null;
    if (!authData) return <Navigate to={loginPath(location.pathname + location.search)} replace />;
    return <Component authData={authData} />;
  };


  return (
    <Routes>

      {/* Login page — public; opening it ends the session */}
      <Route path="/login" element={<LoginPage />} />

      {/* Analysis */}
      <Route path="/" element={secured(OverviewPage)} />
      <Route path="/markets" element={secured(MarketsPage)} />
      <Route path="/markets/:conditionId" element={secured(MarketDetailPage)} />
      <Route path="/wallets/:address" element={secured(WalletDetailPage)} />
      <Route path="/leaderboard" element={secured(LeaderboardPage)} />

      {/* Edges — the research areas */}
      <Route path="/edges" element={secured(EdgesHomePage)} />
      <Route path="/edges/calibration" element={secured(CalibrationPage)} />
      <Route path="/edges/crypto-updown" element={secured(CryptoUpDownPage)} />
      <Route path="/edges/crypto-updown/window/:conditionId" element={secured(UpdownWindowPage)} />
      <Route path="/edges/crypto-updown/langas/:conditionId" element={secured(LegacyWindowRedirect)} />
      <Route path="/edges/smart-money" element={secured(SmartMoneyPage)} />
      <Route path="/edges/signals" element={secured(SignalsPage)} />
      <Route path="/edges/traders" element={secured(TraderTaxonomyPage)} />

      {/* Administration */}
      <Route path="/system" element={secured(SystemPage)} />

      {/* Anything else */}
      <Route path="*" element={secured(NotFoundPage)} />

    </Routes>
  );
}







// -----------------------------------------------------------
// App (default export)
// -----------------------------------------------------------
//
// The provider stack, outermost first: router → auth →
// theme.
//
// Used by:
//   - main.jsx — mounted into #root
// -----------------------------------------------------------

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Providers>
          <AppRoutes />
        </Providers>
      </AuthProvider>
    </BrowserRouter>
  );
}
