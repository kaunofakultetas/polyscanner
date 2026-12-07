// -----------------------------------------------------------
//  [*] Navbar — the white top bar
//
//  Shown on every signed-in page, beside the burgundy
//  navigation spine: the Polyscanner mark and name linking
//  to /, the wallet search in the middle, and on the right
//  the pipeline health pill (links to /system), the
//  signed-in email and the "Sign out" button. Below the `md`
//  breakpoint, where the layout hides the spine, a menu
//  button at the far left opens the same links as a drawer.
//
//  Logging out POSTs /django/api/auth/logout and then
//  hard-navigates to /login (the login page also ends the
//  session on mount, so a failed POST still logs out).
//
//  The health dot polls GET /django/api/health every 30 s;
//  the page layout (and so this bar) remounts on every
//  navigation, so the last known state is kept module-level
//  and the dot never flashes grey between pages.
//
//  Split into (root component last):
//
//    DOT_CLASSES     — dot colors per tone (the status scale)
//    Brand           — mark + wordmark home link
//    MenuButton      — opens the drawer below `md`
//    HealthIndicator — the pipeline status pill
//    LogoutButton    — "Sign out" (icon-only when narrow)
//    Navbar          — the bar itself (default export)
// -----------------------------------------------------------

import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button, IconButton, Tooltip } from '@mui/material';
import LogoutRoundedIcon from '@mui/icons-material/LogoutRounded';
import MenuRoundedIcon from '@mui/icons-material/MenuRounded';

import { useAuth } from '@/auth/AuthProvider';
import useFetchData from '@/hooks/useFetchData';
import { apiPost, apiUrl } from '@/utils/api';
import { healthStatus } from '@/utils/health';
import LogoMark from '@/components/Other/LogoMark/LogoMark';
import { MobileNav } from '@/components/Admin/Sidebar/Sidebar';
import WalletSearch from './WalletSearch/WalletSearch';


// The status scale's dot colors; the label beside the dot (or
// the tooltip on narrow screens) carries the state in words
const DOT_CLASSES = {
  good: 'bg-good',
  warn: 'bg-warn',
  bad: 'bg-bad',
  neutral: 'bg-gray-300',
};

// The newest /health answer any HealthIndicator has seen —
// the document, or none when the API could not be reached —
// survives the bar's remount on navigation
let lastHealth = null;







// -----------------------------------------------------------
// Brand
// -----------------------------------------------------------
//
// The home link: the burgundy mark always, the wordmark from
// `sm` up and the tagline only on wide screens.
//
// Used by:
//   - Navbar (below)
// -----------------------------------------------------------

function Brand() {
  return (
    <Link to="/" className="no-underline flex items-center gap-2.5 shrink-0 text-gray-900 rounded-md" aria-label="Polyscanner — overview">
      <LogoMark variant="brand" size={30} />
      <span className="hidden sm:flex flex-col leading-none">
        <span className="text-[16px] font-bold tracking-[-0.01em]">Polyscanner</span>
        <span className="hidden xl:block mt-1 text-[12px] font-medium text-gray-500">Polymarket market analytics</span>
      </span>
    </Link>
  );
}







// -----------------------------------------------------------
// MenuButton
// -----------------------------------------------------------
//
// The hamburger that opens MobileNav — shown only below the
// `md` breakpoint, where the spine is hidden.
//
// Used by:
//   - Navbar (below)
// -----------------------------------------------------------

function MenuButton({ onClick }) {
  return (
    <IconButton onClick={onClick} aria-label="Open the menu" size="small" sx={{ display: { xs: 'inline-flex', md: 'none' }, color: 'var(--mui-palette-text-primary)', marginLeft: '-4px' }}>
      <MenuRoundedIcon />
    </IconButton>
  );
}







// -----------------------------------------------------------
// HealthIndicator
// -----------------------------------------------------------
//
// A pill with the status dot and, from `md` up, the verdict
// ("Operational" / "Degraded" / "Down"); the tooltip lists
// the backend's problems. /health answers 503 WITH a
// document when the database is down, so the error's body is
// read too; no body at all means the API itself is gone.
//
// The dot follows the newest answer: a poll that fails after
// a good one replaces its verdict with the 503 document's,
// or with "Nepasiekiama" when no document came back. Until
// the bar has an answer of its own it shows the last one any
// bar saw, an unreachable API included.
//
// Used by:
//   - Navbar (below)
// -----------------------------------------------------------

function HealthIndicator() {

  const { data, error } = useFetchData(apiUrl('/health'), 30);

  // useFetchData keeps the last good data through a failed
  // poll, so once a poll fails its error is the newest answer:
  // the 503 document in its body, or no document at all
  const body = error ? error.response?.data : data;
  const doc = body?.status ? body : null;
  const unreachable = Boolean(error) && !doc;


  // Remember the newest answer for the next page's bar
  useEffect(() => {
    if (doc || unreachable) lastHealth = { doc, unreachable };
  }, [doc, unreachable]);


  // No answer of its own yet (or a body that is no health
  // document): the remembered one stands in, so the dot never
  // flashes grey between pages
  const shown = doc || unreachable ? { doc, unreachable } : lastHealth;
  const state = healthStatus(shown?.doc, { unreachable: shown?.unreachable });
  const problems = shown?.doc?.problems ?? [];

  const tooltip = (
    <div className="text-[13px] leading-snug max-w-[320px]">
      <div className="font-semibold">Data pipeline: {state.label}</div>
      <div className="opacity-85">{state.text}</div>
      {problems.length > 0 && (
        <ul className="m-0 mt-1 pl-4">
          {problems.map((problem) => <li key={problem}>{problem}</li>)}
        </ul>
      )}
    </div>
  );


  return (
    <Tooltip title={tooltip}>
      <Link
        to="/system"
        aria-label={`Data pipeline: ${state.label}`}
        className="no-underline flex items-center gap-2 h-[34px] px-3 rounded-full border border-rule bg-white hover:bg-gray-50 hover:border-rule-strong transition-colors text-gray-800 text-[13px] font-semibold"
      >
        <span className="relative flex w-2.5 h-2.5">
          {state.tone === 'good' && <span className={`absolute inline-flex h-full w-full rounded-full opacity-60 animate-ping ${DOT_CLASSES.good}`} />}
          <span className={`relative inline-flex w-2.5 h-2.5 rounded-full ${DOT_CLASSES[state.tone] ?? DOT_CLASSES.neutral}`} />
        </span>
        <span className="hidden md:inline">{state.label}</span>
      </Link>
    </Tooltip>
  );
}







// -----------------------------------------------------------
// LogoutButton
// -----------------------------------------------------------
//
// The outlined "Sign out" button; below `sm` it shrinks to
// the icon alone (with the word as tooltip and aria-label).
//
// Used by:
//   - Navbar (below)
// -----------------------------------------------------------

function LogoutButton({ onClick }) {
  return (
    <>
      <Button
        onClick={onClick}
        variant="outlined"
        size="small"
        startIcon={<LogoutRoundedIcon />}
        sx={{ display: { xs: 'none', sm: 'inline-flex' } }}
      >
        Sign out
      </Button>

      <Tooltip title="Sign out">
        <IconButton
          onClick={onClick}
          aria-label="Sign out"
          size="small"
          sx={{ display: { xs: 'inline-flex', sm: 'none' }, color: 'var(--mui-palette-text-secondary)' }}
        >
          <LogoutRoundedIcon fontSize="small" />
        </IconButton>
      </Tooltip>
    </>
  );
}







// -----------------------------------------------------------
// Navbar (default export)
// -----------------------------------------------------------
//
// 60 px high, white with a hairline under it, across the
// page column of the layout (the spine runs beside it).
//
// Used by:
//   - AdminPageLayout — every signed-in page
// -----------------------------------------------------------

export default function Navbar() {

  const { authData } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);


  const logout = async () => {
    try {
      await apiPost('/auth/logout');
    } catch {
      // The login page ends the session on mount anyway
    }
    window.location.href = '/login';
  };


  return (
    <header className="relative z-30 h-[60px] shrink-0 flex items-center gap-2 sm:gap-4 px-3 sm:px-5 lg:px-8 bg-white border-b border-rule">
      <MenuButton onClick={() => setMenuOpen(true)} />
      <Brand />

      <div className="flex-1 min-w-0 flex justify-center">
        <WalletSearch />
      </div>

      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        <HealthIndicator />
        {authData?.email && (
          <span className="hidden lg:inline max-w-[220px] truncate text-[13px] text-gray-600" title={authData.email}>
            {authData.email}
          </span>
        )}
        <LogoutButton onClick={logout} />
      </div>

      <MobileNav open={menuOpen} onClose={() => setMenuOpen(false)} />
    </header>
  );
}
