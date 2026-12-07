// -----------------------------------------------------------
//  [*] Admin — Sidebar
//
//  The navigation spine of every signed-in page: a burgundy
//  column down the left edge, ported from the house
//  fisingas sidebar (Zabbix-style) — a narrow icon rail sits
//  in the page layout; moving the mouse over it expands the
//  full panel OVER the page content (the content does not
//  reflow), and leaving collapses it again after a short
//  delay. The pin button at the foot docks the sidebar open
//  instead — pinned, it takes its full width in the layout
//  like a classic sidebar. Both states expand to the
//  content-fit width, tracked continuously by a
//  ResizeObserver on an invisible ghost copy of the labels
//  (see useContentWidth); the pinned state is remembered in
//  localStorage ("sidebarOpen").
//
//  The spine carries the institution: its top corner, level
//  with the top bar, shows the Vilnius University seal on
//  the rail and, open, the faculty's name beside it; the
//  product's own name lives in the top bar.
//
//  The links live in the SECTIONS table — one entry per
//  group, labels written out here; the Edges group is
//  generated from EDGE_SECTIONS (utils/constants), the one
//  list the edges pages share. The row the current route
//  belongs to is lit (see findActiveHref): a white wash and
//  the house pink marker on its leading edge.
//
//  Below the `md` breakpoint the layout hides the spine; the
//  top bar's menu button opens the same links in a drawer
//  (MobileNav).
//
//  Split into (root component last):
//
//    SECTIONS              — the declarative link table
//    clampWidth            — sanity bounds on the width
//    findActiveHref        — which row the current URL is
//    useSidebarPreferences — pinned persistence
//    useHoverExpand        — fly-over hover state
//    useContentWidth       — ghost + ResizeObserver width
//    SpineCorner           — the VU seal + the faculty's name
//    SectionTitle          — a group's quiet heading
//    MenuItemContent       — icon + label (tooltip on rail)
//    MenuItem              — internal <Link> / external <a>
//    PinButton             — the dock/undock button
//    SidebarLinks          — SECTIONS rendered as the list
//    MobileNav             — the links as a drawer (named
//                            export, for the Navbar)
//    Sidebar               — slot + panel (default export)
// -----------------------------------------------------------

import { useState, useRef, useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import Tooltip from '@mui/material/Tooltip';
import Drawer from '@mui/material/Drawer';
import IconButton from '@mui/material/IconButton';
import { EDGE_SECTIONS } from '@/utils/constants';

// Pin/unpin the sidebar, close the drawer
import KeyboardDoubleArrowLeftRoundedIcon from '@mui/icons-material/KeyboardDoubleArrowLeftRounded';
import KeyboardDoubleArrowRightRoundedIcon from '@mui/icons-material/KeyboardDoubleArrowRightRounded';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';

// Main
import SpaceDashboardOutlinedIcon from '@mui/icons-material/SpaceDashboardOutlined';

// Analytics
import CandlestickChartOutlinedIcon from '@mui/icons-material/CandlestickChartOutlined';
import EmojiEventsOutlinedIcon from '@mui/icons-material/EmojiEventsOutlined';

// Edges
import InsightsOutlinedIcon from '@mui/icons-material/InsightsOutlined';

// Administration
import TuneOutlinedIcon from '@mui/icons-material/TuneOutlined';
import StorageIcon from '@mui/icons-material/Storage';
import ExitToAppIcon from '@mui/icons-material/ExitToApp';


// The icon rail's width (px) — the collapsed sidebar
const RAIL_WIDTH = 52;

// The expanded width is content-fit (the widest label, as
// reported live by the ResizeObserver in useContentWidth,
// plus LABEL_SURROUND); this default only bridges the first
// frame before the observer fires
const DEFAULT_EXPANDED_WIDTH = 230;

// Lower sanity bound on the content-fit width
const MIN_EXPANDED_WIDTH = 140;

// Upper sanity bound on the content-fit width
const MAX_EXPANDED_WIDTH = 400;

// Everything around a label in a row: the list's 2×6px
// padding, the row's 10px left padding, the 20px icon, the
// label's 12px margin and the row's 12px right padding
const LABEL_SURROUND = 12 + 10 + 20 + 12 + 12;

// How long the panel stays expanded after the mouse leaves —
// bridges small gaps so the panel doesn't flicker
const CLOSE_DELAY_MS = 200;

// The dark tooltip of the rail, beside the burgundy
const RAIL_TOOLTIP = { tooltip: { sx: { backgroundColor: '#201B1E', fontSize: '13px' } } };







// -----------------------------------------------------------
// SECTIONS
// -----------------------------------------------------------
//
// The whole navigation as data: one entry per section, labels
// are literal strings. Adding a link is a one-line
// edit here — no JSX involved.
//
// Entry fields:
//   - title    — section heading
//   - items[]  — href, icon component, label,
//                `external: true` for links that open in a
//                new tab via a plain <a> (dbgate lives
//                outside the SPA), and `activeAlso` — extra
//                path prefixes that light the row up (a
//                wallet page belongs to the leaderboard row;
//                market pages already nest under /markets)
//
// "Sign out" is a plain link to /login: opening the login
// page ends the session (see Login).
//
// Used by:
//   - SidebarLinks (below) — rendered as the link list
//   - Sidebar (below) — the ghost measurer's label copies
// -----------------------------------------------------------

const SECTIONS = [
  {
    title: 'Main',
    items: [
      { href: '/', icon: SpaceDashboardOutlinedIcon, label: 'Overview' },
    ],
  },
  {
    title: 'Analytics',
    items: [
      { href: '/markets', icon: CandlestickChartOutlinedIcon, label: 'Markets' },
      { href: '/leaderboard', icon: EmojiEventsOutlinedIcon, label: 'Leaderboard', activeAlso: ['/wallets'] },
    ],
  },
  {
    title: 'Edges',
    items: [
      { href: '/edges', icon: InsightsOutlinedIcon, label: 'Summary' },
      ...EDGE_SECTIONS.map((section) => ({ href: section.path, icon: section.icon, label: section.title })),
    ],
  },
  {
    title: 'Administration',
    items: [
      { href: '/system', icon: TuneOutlinedIcon, label: 'System' },
      { href: '/dbgate/', icon: StorageIcon, label: 'Database', external: true },
      { href: '/login', icon: ExitToAppIcon, label: 'Sign out' },
    ],
  },
];







// -----------------------------------------------------------
// clampWidth
// -----------------------------------------------------------
//
// Sanity bounds on the expanded width — the value itself is
// always content-driven, this only guards the extremes.
//
// Used by:
//   - useContentWidth (below)
// -----------------------------------------------------------

function clampWidth(width) {
  return Math.min(Math.max(width, MIN_EXPANDED_WIDTH), MAX_EXPANDED_WIDTH);
}







// -----------------------------------------------------------
// findActiveHref
// -----------------------------------------------------------
//
// The href of the row the current URL belongs to: an internal
// link is active on its exact path, on everything nested
// under it (/markets/0x… lights up the markets row) and on
// its activeAlso prefixes. The LONGEST matched prefix wins,
// so /edges/calibration beats /edges and the summary row only
// lights up on /edges itself. External rows never match; "/"
// only matches exactly, since every path nests under it.
//
// Used by:
//   - Sidebar, MobileNav (below) — recomputed on every
//     navigation
// -----------------------------------------------------------

function findActiveHref(sections, pathname) {

  let best = null;
  let bestLength = -1;

  for (const section of sections) {
    for (const item of section.items) {
      if (item.external) continue;
      for (const prefix of [item.href, ...(item.activeAlso ?? [])]) {
        const matches = pathname === prefix || (prefix !== '/' && pathname.startsWith(prefix + '/'));
        if (matches && prefix.length > bestLength) {
          best = item.href;
          bestLength = prefix.length;
        }
      }
    }
  }

  return best;
}







// -----------------------------------------------------------
// useSidebarPreferences
// -----------------------------------------------------------
//
// The persisted pinned (docked open) state. The sidebar
// remounts with the page layout on every navigation, and the
// useState initializer re-reads the stored value each time —
// no extra syncing is needed. Storage can throw (private
// mode, blocked site data) — then it just is not remembered.
//
// Used by:
//   - Sidebar (below)
// -----------------------------------------------------------

function useSidebarPreferences() {

  // Pinned/floating — remembered across page loads; on narrow
  // screens it starts floating so the rail leaves room for
  // the page content (it can still be pinned by hand)
  const [pinned, setPinned] = useState(() => {
    try {
      return window.innerWidth >= 1024 && localStorage.getItem('sidebarOpen') !== 'false';
    } catch {
      return window.innerWidth >= 1024;
    }
  });


  const togglePinned = () => {
    const newValue = !pinned;
    setPinned(newValue);
    try {
      localStorage.setItem('sidebarOpen', newValue);
    } catch {
      // Not remembered — the toggle still works for this page
    }
  };


  return { pinned, togglePinned };
}







// -----------------------------------------------------------
// useHoverExpand
// -----------------------------------------------------------
//
// The fly-over hover state: entering the panel expands it
// immediately, leaving collapses it only after a short delay
// so briefly crossing the panel edge doesn't flicker it shut.
//
// Used by:
//   - Sidebar (below)
// -----------------------------------------------------------

function useHoverExpand() {

  const [hovered, setHovered] = useState(false);
  const closeTimer = useRef(null);


  const onMouseEnter = () => {
    clearTimeout(closeTimer.current);
    setHovered(true);
  };

  const onMouseLeave = () => {
    clearTimeout(closeTimer.current);
    closeTimer.current = setTimeout(() => setHovered(false), CLOSE_DELAY_MS);
  };


  // A pending close must not fire after the unmount
  useEffect(() => () => clearTimeout(closeTimer.current), []);

  return { hovered, onMouseEnter, onMouseLeave };
}







// -----------------------------------------------------------
// useContentWidth
// -----------------------------------------------------------
//
// The content-fit expanded width, tracked continuously: a
// ResizeObserver watches the invisible ghost copy of the
// labels (rendered by the root at natural max-content width)
// and recalibrates whenever its size actually changes — new
// menu items, the late-arriving Archivo font (font-display:
// swap re-layouts the labels once the woff2 loads). One-shot
// DOM measurement would go stale on exactly those events; the
// observer fires by itself the moment the ghost is laid out
// again.
//
// Used by:
//   - Sidebar (below)
// -----------------------------------------------------------

// The last width any observer reported — module-level, so the
// sidebar (remounted with the page layout on every
// navigation) starts at the already-known width instead of
// the DEFAULT, and doesn't visibly resize for a frame on
// every page switch
let lastMeasuredWidth = DEFAULT_EXPANDED_WIDTH;

function useContentWidth(ghostRef) {

  const [expandedWidth, setExpandedWidth] = useState(() => lastMeasuredWidth);


  useEffect(() => {
    const ghost = ghostRef.current;
    if (!ghost) return;

    const observer = new ResizeObserver((entries) => {
      const labelWidth = entries[0]?.contentRect?.width ?? 0;
      // A ghost that isn't laid out yet reports ~0 — keep the
      // previous value
      if (labelWidth < 30) return;
      lastMeasuredWidth = clampWidth(Math.ceil(labelWidth) + LABEL_SURROUND);
      setExpandedWidth(lastMeasuredWidth);
    });

    observer.observe(ghost);
    return () => observer.disconnect();
  }, [ghostRef]);


  return expandedWidth;
}







// -----------------------------------------------------------
// SpineCorner
// -----------------------------------------------------------
//
// The top of the spine, 60 px high so it lines up with the
// top bar beside it: the Vilnius University seal (the
// faculty's own white artwork) on the burgundy, and — once
// the panel is open — the institution's name beside it in
// the interface's own type, two short lines that stay
// legible where the official lockup's lettering would shrink
// to a few pixels (the full lockup leads the login page).
//
// Used by:
//   - Sidebar, MobileNav (below)
// -----------------------------------------------------------

function SpineCorner({ open }) {
  return (
    <div className="relative shrink-0 h-[60px] border-b border-white/10 overflow-hidden">
      <img src="/img/vu-seal-white.png" alt="" width={34} height={34} className="absolute left-[9px] top-[13px]" />
      <div className={`absolute left-[54px] top-[14px] whitespace-nowrap leading-none transition-opacity duration-300 ${open ? 'opacity-100' : 'opacity-0'}`}>
        <div className="text-[13.5px] font-semibold text-white">Kaunas Faculty</div>
        <div className="mt-[4px] text-[11.5px] font-medium text-white/65">Vilnius University</div>
      </div>
    </div>
  );
}







// -----------------------------------------------------------
// SectionTitle
// -----------------------------------------------------------
//
// The quiet heading above a group of links, in sentence
// case. When the sidebar is collapsed a hairline replaces
// the title so the grouping stays visible. The row keeps the
// same height in both states so the links don't jump while
// the panel expands.
//
// Used by:
//   - SidebarLinks (below) — one per section
// -----------------------------------------------------------

function SectionTitle({ title, open }) {
  return (
    <div className="mt-[18px] mb-[4px] h-[16px] flex items-center px-[10px]">
      {open
        ? <p className="m-0 text-[12px] font-semibold text-white/55 whitespace-nowrap">{title}</p>
        : <hr className="w-full m-0 h-px border-0 bg-white/15" />
      }
    </div>
  );
}







// -----------------------------------------------------------
// MenuItemContent
// -----------------------------------------------------------
//
// One row: icon + label. On the collapsed rail the label is
// invisible and a right-hand tooltip names the row on hover;
// once the panel is open the label itself is visible and the
// tooltip is suppressed. The lit row (the page's own) gets a
// white wash, full-white ink and the house pink marker on its
// leading edge; the others brighten on hover.
//
// Used by:
//   - MenuItem (below)
// -----------------------------------------------------------

function MenuItemContent({ icon: Icon, label, open, active }) {

  const [hovered, setHovered] = useState(false);

  return (
    <Tooltip
      open={!open && hovered}
      title={label}
      placement="right"
      disableInteractive
      arrow={false}
      slotProps={RAIL_TOOLTIP}
    >
      <li
        onMouseEnter={() => setHovered(true)}
        onMouseLeave={() => setHovered(false)}
        onClick={() => setHovered(false)}
        className={`flex items-center h-[36px] pl-[10px] pr-[12px] my-[2px] cursor-pointer whitespace-nowrap rounded-[8px] transition-colors
          ${active ? 'bg-white/[0.14] text-white shadow-[inset_3px_0_0_var(--color-accent)]' : 'text-white/80 hover:bg-white/[0.08] hover:text-white'}`}
      >
        <Icon style={{ fontSize: '20px' }} className={`shrink-0 ${active ? 'opacity-100' : 'opacity-75'}`} />
        {/* Always in the DOM so the sidebar can measure its
            automatic width and the row height stays constant —
            invisible (not just clipped) on the rail, fading in
            as the panel expands; truncates with … when a label
            outgrows the clamped panel width */}
        <span className={`flex-1 min-w-0 overflow-hidden text-ellipsis text-[14px] leading-[18px] font-medium ml-[12px] transition-opacity duration-300 ${open ? 'opacity-100' : 'opacity-0'}`}>{label}</span>
      </li>
    </Tooltip>
  );
}







// -----------------------------------------------------------
// MenuItem
// -----------------------------------------------------------
//
// Wraps a row in the right kind of link: react-router <Link>
// for routes inside the SPA, a plain <a target="_blank"> for
// external tools (they live outside the SPA's router). The
// internal link announces itself as the current page while
// its row is lit.
//
// Used by:
//   - SidebarLinks (below)
// -----------------------------------------------------------

function MenuItem({ href, icon, label, open, active, external = false }) {

  if (external) {
    return (
      <a href={href} className="no-underline" target="_blank" rel="noopener noreferrer">
        <MenuItemContent icon={icon} label={label} open={open} active={active} />
      </a>
    );
  }

  return (
    <Link to={href} className="no-underline" aria-current={active ? 'page' : undefined}>
      <MenuItemContent icon={icon} label={label} open={open} active={active} />
    </Link>
  );
}







// -----------------------------------------------------------
// PinButton
// -----------------------------------------------------------
//
// The dock/undock button at the foot of the spine: a double
// chevron pointing the way the spine will go — left to fold
// it to the rail, right to dock it open. Its action is named
// in both the tooltip and the accessible label.
//
// Used by:
//   - Sidebar (below)
// -----------------------------------------------------------

function PinButton({ pinned, onToggle }) {

  const label = pinned ? 'Unpin the side menu' : 'Pin the side menu';
  const Icon = pinned ? KeyboardDoubleArrowLeftRoundedIcon : KeyboardDoubleArrowRightRoundedIcon;

  return (
    <Tooltip title={label} placement="right" disableInteractive arrow={false} slotProps={RAIL_TOOLTIP}>
      <button
        type="button"
        onClick={onToggle}
        aria-label={label}
        className="flex items-center justify-center w-[40px] h-[34px] rounded-[8px] border-0 bg-transparent text-white/70 hover:text-white hover:bg-white/[0.08] cursor-pointer transition-colors"
      >
        <Icon style={{ fontSize: '20px' }} />
      </button>
    </Tooltip>
  );
}







// -----------------------------------------------------------
// SidebarLinks
// -----------------------------------------------------------
//
// SECTIONS rendered: one SectionTitle per group, then its
// MenuItems; the row matching the current route is marked
// active.
//
// Used by:
//   - Sidebar, MobileNav (below)
// -----------------------------------------------------------

function SidebarLinks({ open, activeHref }) {
  return (
    <>
      {SECTIONS.map((section) => (
        <div key={section.title}>
          <SectionTitle title={section.title} open={open} />
          {section.items.map((item) => (
            <MenuItem
              key={item.href}
              href={item.href}
              icon={item.icon}
              label={item.label}
              open={open}
              active={item.href === activeHref}
              external={item.external}
            />
          ))}
        </div>
      ))}
    </>
  );
}







// -----------------------------------------------------------
// MobileNav (named export)
// -----------------------------------------------------------
//
// The same links for narrow screens, where the layout hides
// the spine: a burgundy drawer from the left edge with the
// seal and the faculty's name, a close button and every row
// open. A link
// navigates — and the page layout, the bar holding this
// drawer included, remounts on every navigation, so the
// drawer closes by itself; Escape and the backdrop close it
// too.
//
// Used by:
//   - Navbar — its menu button, below the `md` breakpoint
// -----------------------------------------------------------

export function MobileNav({ open, onClose }) {

  const { pathname } = useLocation();
  const activeHref = findActiveHref(SECTIONS, pathname);

  return (
    <Drawer
      open={open}
      onClose={onClose}
      slotProps={{ paper: { sx: { width: 'min(300px, 86vw)', backgroundColor: 'var(--mui-palette-primary-main)', color: '#fff' } } }}
    >
      <nav aria-label="Main navigation" className="flex flex-col h-full">
        <div className="relative">
          <SpineCorner open />
          <IconButton aria-label="Close the menu" onClick={onClose} sx={{ position: 'absolute', right: 8, top: 12, color: 'rgba(255,255,255,0.8)' }}>
            <CloseRoundedIcon />
          </IconButton>
        </div>
        <ul className="list-none m-0 px-[6px] pb-6 flex-1 overflow-y-auto scrollbar-thin">
          <SidebarLinks open activeHref={activeHref} />
        </ul>
      </nav>
    </Drawer>
  );
}







// -----------------------------------------------------------
// Sidebar (default export)
// -----------------------------------------------------------
//
// Two nested boxes: the SLOT participates in the page grid
// (rail width, or the expanded width when pinned) and the
// PANEL is absolutely positioned inside it, full height, so
// a hover expansion grows the panel over the page content —
// and over the top bar — without reflowing it. Both pinned
// and fly-over expand to the automatic content-fit width.
//
// Used by:
//   - AdminPageLayout — every signed-in page
// -----------------------------------------------------------

export default function Sidebar() {

  // Which row the open page is — plain derived state,
  // recomputed on every navigation
  const { pathname } = useLocation();
  const activeHref = findActiveHref(SECTIONS, pathname);

  const ghostRef = useRef(null);

  const { hovered, onMouseEnter, onMouseLeave } = useHoverExpand();
  const { pinned, togglePinned } = useSidebarPreferences();
  const expandedWidth = useContentWidth(ghostRef);


  const open = pinned || hovered;
  const overlaying = open && !pinned;

  return (
    // The slot — holds layout space: just the rail, or the
    // full width when the sidebar is pinned
    <nav
      aria-label="Main navigation"
      className="relative h-full shrink-0 transition-[width] duration-300 ease-in-out"
      style={{ width: pinned ? expandedWidth : RAIL_WIDTH }}
    >
      {/* The panel — flies over the content when hover-expanded */}
      <div
        onMouseEnter={onMouseEnter}
        onMouseLeave={onMouseLeave}
        className={`absolute inset-y-0 left-0 z-40 flex flex-col bg-primary text-white overflow-hidden transition-[width,box-shadow] duration-300 ease-in-out ${overlaying ? 'shadow-[10px_0_30px_rgba(32,27,30,0.28)]' : ''}`}
        style={{ width: open ? expandedWidth : RAIL_WIDTH }}
      >
        {/* Ghost measurer — an invisible, zero-height copy of
            every label at natural width, watched by the
            ResizeObserver in useContentWidth. Same typography
            classes as the real labels so it measures true. */}
        <div ref={ghostRef} aria-hidden="true" className="absolute invisible h-0 overflow-hidden w-max whitespace-nowrap text-[14px] font-medium">
          {SECTIONS.flatMap((section) => section.items).map((item) => (
            <div key={item.href}>{item.label}</div>
          ))}
        </div>

        <SpineCorner open={open} />

        <ul className="list-none m-0 px-[6px] pb-4 flex-1 overflow-y-auto overflow-x-hidden scrollbar-thin">
          <SidebarLinks open={open} activeHref={activeHref} />
        </ul>

        <div className="shrink-0 px-[6px] py-[10px] border-t border-white/10">
          <PinButton pinned={pinned} onToggle={togglePinned} />
        </div>
      </div>
    </nav>
  );
}
