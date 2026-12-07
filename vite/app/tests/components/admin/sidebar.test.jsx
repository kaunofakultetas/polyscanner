// -----------------------------------------------------------
//  [*] Tests — Sidebar (the left navigation)
//
//  The sidebar on its own inside the production frame, the
//  router's location probe beside it:
//
//    - the links: four groups (Main, Analytics, Edges,
//      Administration) with their labels and hrefs, the
//      research areas generated from
//      EDGE_SECTIONS in its order, the database tool opening
//      outside the app in a new tab, "Sign out" as a plain
//      link to /login
//    - the active row (aria-current): its page, everything
//      nested under it and its extra prefixes (a wallet is a
//      leaderboard row), the longest match winning, "/" only
//      on itself, never the external tool, following the
//      user's navigation
//    - docked or flying over: docked open on a wide screen,
//      the rail on a narrow one (under 1024 px, read from the
//      window width — not a media query) or when the user
//      undocked it last time ("sidebarOpen" in localStorage),
//      the pin button toggling and remembering, a blocked
//      storage changing nothing but the memory
//    - the fly-over: the mouse expands the panel OVER the
//      content (the layout slot keeps the rail's width) and
//      its leaving collapses it 200 ms later, a return within
//      that time keeping it open; a docked sidebar ignores
//      the mouse
//    - the content-fit width: the observer's report on the
//      invisible copy of the labels plus the row around them,
//      clamped to 140 – 400 px, followed when the labels
//      re-layout and remembered for the next page's sidebar
//
//  Open or collapsed shows in what a user sees — the group
//  titles (open) or plain dividers (the rail) — and in the
//  two widths, the layout slot's and the panel's, which are
//  inline styles and the only witness of the fly-over. The
//  sidebar keeps the last measured width in module state, so
//  every test mounts a fresh copy of its module.
// -----------------------------------------------------------

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { settle } from '../../support/backend/contract';
import { LocationProbe, currentPath } from '../../support/b/router';
import { installResizeObserverDouble } from '../../support/b/resize-observer';
import * as f from '../../support/backend/fixtures';
import { EDGE_SECTIONS } from '@/utils/constants';


// The group titles, top to bottom
const GROUPS = ['Main', 'Analytics', 'Edges', 'Administration'];

// The collapsed rail and the panel's width before anything
// was measured (px)
const RAIL = '52px';
const DEFAULT_WIDTH = '230px';

// The key the docked state is remembered under
const STORAGE_KEY = 'sidebarOpen';


// A fresh copy of the sidebar's module for every test — it
// keeps the last measured width module-wide
let Sidebar;

beforeEach(async () => {
  vi.resetModules();
  ({ default: Sidebar } = await import('@/components/Admin/Sidebar/Sidebar'));
});







// -----------------------------------------------------------
// renderSidebar
// -----------------------------------------------------------
//
// Mounts this test's fresh sidebar with the location probe
// beside it, at a page of the app (the markets list unless
// the test names another).
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderSidebar(route = '/markets') {
  return renderPage(<><Sidebar /><LocationProbe /></>, { route });
}







// -----------------------------------------------------------
// navigation
// -----------------------------------------------------------
//
// The sidebar's landmark — the slot that holds its place in
// the page layout.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function navigation() {
  return screen.getByRole('navigation', { name: 'Main navigation' });
}







// -----------------------------------------------------------
// panel
// -----------------------------------------------------------
//
// The panel inside the slot, the part that expands over the
// content — it has no role of its own, it is the slot's first
// child.
//
// Used by:
//   - the docking, fly-over and width tests (below)
// -----------------------------------------------------------

function panel() {
  return navigation().firstElementChild;
}







// -----------------------------------------------------------
// widths
// -----------------------------------------------------------
//
// The two widths that make docked and fly-over differ: the
// slot's (the room the page layout gives the sidebar) and the
// panel's (what the user sees).
//
// Used by:
//   - the docking, fly-over and width tests (below)
// -----------------------------------------------------------

function widths() {
  return { slot: navigation().style.width, panel: panel().style.width };
}







// -----------------------------------------------------------
// isExpanded
// -----------------------------------------------------------
//
// Whether the user sees the expanded sidebar: the group
// titles stand above the links — on the rail the four groups
// are only separated by dividers.
//
// Used by:
//   - the docking and fly-over tests (below)
// -----------------------------------------------------------

function isExpanded() {
  const titles = GROUPS.filter((title) => screen.queryByText(title));
  const dividers = within(navigation()).queryAllByRole('separator');
  if (titles.length === GROUPS.length && dividers.length === 0) return true;
  if (titles.length === 0 && dividers.length === GROUPS.length) return false;
  throw new Error(`half-expanded sidebar: ${titles.length} titles, ${dividers.length} dividers`);
}







// -----------------------------------------------------------
// groupLinks
// -----------------------------------------------------------
//
// The links of one group (shown while expanded), each as its
// label and href.
//
// Used by:
//   - the link tests (below)
// -----------------------------------------------------------

function groupLinks(title) {
  const group = screen.getByText(title).parentElement.parentElement;
  return within(group).getAllByRole('link').map((link) => [link.textContent, link.getAttribute('href')]);
}







// -----------------------------------------------------------
// activeRows
// -----------------------------------------------------------
//
// The labels of the rows marked as the current page.
//
// Used by:
//   - the active row tests (below)
// -----------------------------------------------------------

function activeRows() {
  return within(navigation()).getAllByRole('link')
    .filter((link) => link.getAttribute('aria-current') === 'page')
    .map((link) => link.textContent);
}







// -----------------------------------------------------------
// pinButton
// -----------------------------------------------------------
//
// The dock / undock button, by the name it has in the state
// the test expects ("Unpin the side menu" while docked,
// "Pin the side menu" while not).
//
// Used by:
//   - the docking tests (below)
// -----------------------------------------------------------

function pinButton(name) {
  return within(navigation()).getByRole('button', { name });
}







// -----------------------------------------------------------
// The links
// -----------------------------------------------------------
//
// The whole navigation, group by group, with the labels
// verbatim; the research areas come from the one list
// the edges pages share.
// -----------------------------------------------------------

describe('Sidebar — the links', () => {

  it('is the main navigation, its links in four titled groups', () => {
    renderSidebar();
    const titles = within(navigation()).getAllByText(new RegExp(`^(${GROUPS.join('|')})$`)).map((title) => title.textContent);
    expect(titles).toEqual(GROUPS);
    expect(within(navigation()).getAllByRole('link')).toHaveLength(12);
  });


  it('Main holds the overview', () => {
    renderSidebar();
    expect(groupLinks('Main')).toEqual([['Overview', '/']]);
  });


  it('Analytics holds the markets and the leaderboard', () => {
    renderSidebar();
    expect(groupLinks('Analytics')).toEqual([['Markets', '/markets'], ['Leaderboard', '/leaderboard']]);
  });


  it('Edges opens with the summary, then one link per research area of EDGE_SECTIONS, in its order', () => {
    renderSidebar();
    expect(groupLinks('Edges')).toEqual([
      ['Summary', '/edges'],
      ...EDGE_SECTIONS.map((section) => [section.title, section.path]),
    ]);
  });


  it('names the research areas by their titles, each with its own icon', () => {
    renderSidebar();
    const areas = [
      ['Calibration and biases', 'BalanceIcon'],
      ['Crypto Up/Down', 'CurrencyBitcoinIcon'],
      ['Smart money', 'PsychologyOutlinedIcon'],
      ['Signals', 'SensorsIcon'],
      ['Trader taxonomy', 'GroupsOutlinedIcon'],
    ];
    for (const [label, icon] of areas) {
      const link = within(navigation()).getByRole('link', { name: label });
      expect(within(link).getByTestId(icon), label).toBeInTheDocument();
    }
  });


  it('Administration holds the system page, the database tool and the logout', () => {
    renderSidebar();
    expect(groupLinks('Administration')).toEqual([['System', '/system'], ['Database', '/dbgate/'], ['Sign out', '/login']]);
  });


  it('opens the database tool outside the app, in a new tab that cannot reach back', () => {
    renderSidebar();
    const tool = within(navigation()).getByRole('link', { name: 'Database' });
    expect(tool).toHaveAttribute('target', '_blank');
    expect(tool).toHaveAttribute('rel', 'noopener noreferrer');
  });


  it('leads to a page inside the app without leaving it', async () => {
    const { user } = renderSidebar('/');
    await user.click(within(navigation()).getByRole('link', { name: 'Markets' }));
    expect(currentPath()).toBe('/markets');
  });


  it('makes "Sign out" a plain link to /login — the login page ends the session', async () => {
    const { user } = renderSidebar('/system');
    await user.click(within(navigation()).getByRole('link', { name: 'Sign out' }));
    expect(currentPath()).toBe('/login');
  });
});







// -----------------------------------------------------------
// The active row
// -----------------------------------------------------------
//
// The row of the page that is open sits on the brand tint and
// carries aria-current="page": its own path, anything nested
// under it, its extra prefixes; the longest match wins and
// "/" matches only itself.
// -----------------------------------------------------------

describe('Sidebar — the active row', () => {

  it.each([
    ['/', 'Overview'],
    ['/markets', 'Markets'],
    [`/markets/${f.MARKET_OPEN}`, 'Markets'],
    ['/leaderboard', 'Leaderboard'],
    [`/wallets/${f.WALLET_SHARP}`, 'Leaderboard'],
    ['/wallets', 'Leaderboard'],
    ['/edges', 'Summary'],
    ['/edges/calibration', 'Calibration and biases'],
    ['/edges/crypto-updown', 'Crypto Up/Down'],
    [`/edges/crypto-updown/window/${f.MARKET_UPDOWN}`, 'Crypto Up/Down'],
    ['/edges/smart-money', 'Smart money'],
    ['/edges/signals', 'Signals'],
    ['/edges/traders', 'Trader taxonomy'],
    ['/system', 'System'],
  ])('on %s lights up "%s" alone', (route, label) => {
    renderSidebar(route);
    expect(activeRows()).toEqual([label]);
  });


  it.each([
    ['a path no row owns', '/no-such-page'],
    ['a path that only starts like a row', '/marketsx'],
    ['a path that only starts like the edges', '/edges-archive'],
    ['the external database tool\'s own path', '/dbgate/'],
  ])('lights up no row on %s (%s)', (_, route) => {
    renderSidebar(route);
    expect(activeRows()).toEqual([]);
  });


  it('follows the user\'s navigation', async () => {
    const { user } = renderSidebar('/markets');
    expect(activeRows()).toEqual(['Markets']);

    await user.click(within(navigation()).getByRole('link', { name: 'Signals' }));
    expect(activeRows()).toEqual(['Signals']);
  });
});







// -----------------------------------------------------------
// Docked or flying over
// -----------------------------------------------------------
//
// Docked, the sidebar takes its full width in the layout;
// undocked, the layout keeps only the 52 px rail. Wide
// screens start docked unless the user undocked it last time;
// narrow ones always start on the rail.
// -----------------------------------------------------------

describe('Sidebar — docked or flying over', () => {

  it('starts docked open on a wide screen with nothing remembered — the slot as wide as the panel', () => {
    renderSidebar();
    expect(isExpanded()).toBe(true);
    expect(widths()).toEqual({ slot: DEFAULT_WIDTH, panel: DEFAULT_WIDTH });
    expect(pinButton('Unpin the side menu')).toBeInTheDocument();
  });


  it('names the pin button\'s action in its tooltip too', async () => {
    const { user } = renderSidebar();
    await user.hover(pinButton('Unpin the side menu'));
    expect(await screen.findByRole('tooltip')).toHaveTextContent('Unpin the side menu');
  });


  it('undocks to the 52 px rail with the pin button and remembers the choice', () => {
    renderSidebar();
    fireEvent.click(pinButton('Unpin the side menu'));

    expect(isExpanded()).toBe(false);
    expect(widths()).toEqual({ slot: RAIL, panel: RAIL });
    expect(pinButton('Pin the side menu')).toBeInTheDocument();
    expect(localStorage.getItem(STORAGE_KEY)).toBe('false');
  });


  it('docks again with the same button and remembers that too', () => {
    renderSidebar();
    fireEvent.click(pinButton('Unpin the side menu'));
    fireEvent.click(pinButton('Pin the side menu'));

    expect(isExpanded()).toBe(true);
    expect(widths()).toEqual({ slot: DEFAULT_WIDTH, panel: DEFAULT_WIDTH });
    expect(localStorage.getItem(STORAGE_KEY)).toBe('true');
  });


  it('leaves the panel flying over the content when undocked under the mouse, until the mouse leaves', async () => {
    const { user } = renderSidebar();
    const pin = pinButton('Unpin the side menu');
    await user.click(pin);

    expect(widths()).toEqual({ slot: RAIL, panel: DEFAULT_WIDTH });
    expect(isExpanded()).toBe(true);

    await user.unhover(pin);
    await waitFor(() => expect(isExpanded()).toBe(false));
    expect(widths()).toEqual({ slot: RAIL, panel: RAIL });
  });


  it('starts on the rail when the user undocked it last time', () => {
    localStorage.setItem(STORAGE_KEY, 'false');
    renderSidebar();
    expect(isExpanded()).toBe(false);
    expect(widths()).toEqual({ slot: RAIL, panel: RAIL });
    expect(pinButton('Pin the side menu')).toBeInTheDocument();
  });


  it.each([
    ['docked', 'true'],
    ['an unknown value', 'sometimes'],
  ])('starts docked when the memory says %s — only "false" undocks', (_, stored) => {
    localStorage.setItem(STORAGE_KEY, stored);
    renderSidebar();
    expect(isExpanded()).toBe(true);
    expect(widths().slot).toBe(DEFAULT_WIDTH);
  });


  it('starts on the rail on a narrow screen (under 1024 px), whatever was remembered', () => {
    vi.stubGlobal('innerWidth', 1023);
    localStorage.setItem(STORAGE_KEY, 'true');
    renderSidebar();
    expect(isExpanded()).toBe(false);
    expect(widths()).toEqual({ slot: RAIL, panel: RAIL });
  });


  it('counts a screen of exactly 1024 px as wide', () => {
    vi.stubGlobal('innerWidth', 1024);
    renderSidebar();
    expect(isExpanded()).toBe(true);
  });


  it('can still be docked by hand on a narrow screen — and starts on the rail again next time', () => {
    vi.stubGlobal('innerWidth', 800);
    const first = renderSidebar();
    fireEvent.click(pinButton('Pin the side menu'));
    expect(widths()).toEqual({ slot: DEFAULT_WIDTH, panel: DEFAULT_WIDTH });
    expect(localStorage.getItem(STORAGE_KEY)).toBe('true');
    first.unmount();

    renderSidebar();
    expect(widths()).toEqual({ slot: RAIL, panel: RAIL });
  });


  it('decides by the screen alone when the storage is blocked, and the pin still works', () => {
    const blocked = () => {
      throw new DOMException('The operation is insecure.', 'SecurityError');
    };
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(blocked);
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(blocked);

    const wide = renderSidebar();
    expect(isExpanded()).toBe(true);
    fireEvent.click(pinButton('Unpin the side menu'));
    expect(widths()).toEqual({ slot: RAIL, panel: RAIL });
    wide.unmount();

    vi.stubGlobal('innerWidth', 800);
    renderSidebar();
    expect(isExpanded()).toBe(false);
  });
});







// -----------------------------------------------------------
// The fly-over
// -----------------------------------------------------------
//
// An undocked sidebar expands while the mouse is over it —
// over the content, the slot staying at the rail's width —
// and collapses 200 ms after the mouse left. The timing tests
// fake setTimeout and drive the mouse with fireEvent.
// -----------------------------------------------------------

describe('Sidebar — the fly-over', () => {

  beforeEach(() => {
    localStorage.setItem(STORAGE_KEY, 'false');
  });


  it('expands over the content when the mouse enters — the layout slot keeps the rail\'s width', () => {
    renderSidebar();
    fireEvent.mouseEnter(panel());
    expect(isExpanded()).toBe(true);
    expect(widths()).toEqual({ slot: RAIL, panel: DEFAULT_WIDTH });
  });


  it('collapses 200 ms after the mouse leaves, not sooner', () => {
    renderSidebar();
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    fireEvent.mouseEnter(panel());
    fireEvent.mouseLeave(panel());

    act(() => vi.advanceTimersByTime(199));
    expect(isExpanded()).toBe(true);

    act(() => vi.advanceTimersByTime(1));
    expect(isExpanded()).toBe(false);
    expect(widths()).toEqual({ slot: RAIL, panel: RAIL });
  });


  it('stays open when the mouse comes back within the delay', () => {
    renderSidebar();
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    fireEvent.mouseEnter(panel());
    fireEvent.mouseLeave(panel());
    act(() => vi.advanceTimersByTime(150));
    fireEvent.mouseEnter(panel());

    act(() => vi.advanceTimersByTime(1000));
    expect(isExpanded()).toBe(true);
  });


  it('shows a hovered rail row\'s label in place — the panel expands, no tooltip covers it', async () => {
    const { user } = renderSidebar();
    await user.hover(within(navigation()).getByRole('link', { name: 'Markets' }));
    expect(isExpanded()).toBe(true);
    await settle(300);
    expect(screen.queryByRole('tooltip')).toBeNull();
  });


  it('keeps every link named for assistive technology on the rail too', () => {
    renderSidebar();
    expect(isExpanded()).toBe(false);
    expect(within(navigation()).getByRole('link', { name: 'Leaderboard' })).toHaveAttribute('href', '/leaderboard');
  });


  it('ignores the mouse while docked', () => {
    localStorage.setItem(STORAGE_KEY, 'true');
    renderSidebar();
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    fireEvent.mouseEnter(panel());
    fireEvent.mouseLeave(panel());

    act(() => vi.advanceTimersByTime(1000));
    expect(isExpanded()).toBe(true);
    expect(widths()).toEqual({ slot: DEFAULT_WIDTH, panel: DEFAULT_WIDTH });
  });
});







// -----------------------------------------------------------
// The content-fit width
// -----------------------------------------------------------
//
// The expanded width is the widest label (what the observer
// reports about the invisible copy of the labels) plus the
// 66 px around a label in its row, clamped to 140 – 400 px;
// a report under 30 px (a copy not laid out yet) is ignored.
// -----------------------------------------------------------

describe('Sidebar — the content-fit width', () => {

  it('watches an invisible copy of every label, kept away from assistive technology', () => {
    const { observers } = installResizeObserverDouble();
    renderSidebar();
    const [ghost] = observers.flatMap((observer) => observer.targets);
    expect(ghost).toHaveAttribute('aria-hidden', 'true');
    expect([...ghost.children].map((row) => row.textContent)).toEqual(
      within(navigation()).getAllByRole('link').map((link) => link.textContent),
    );
  });


  it('opens to the widest label plus the row around it', () => {
    const { report } = installResizeObserverDouble();
    renderSidebar();
    report(150);
    expect(widths()).toEqual({ slot: '216px', panel: '216px' });
  });


  it('rounds a fractional label width up to the next pixel', () => {
    const { report } = installResizeObserverDouble();
    renderSidebar();
    report(149.2);
    expect(widths().slot).toBe('216px');
  });


  it('ignores a report from a copy not laid out yet (under 30 px)', () => {
    const { report } = installResizeObserverDouble();
    renderSidebar();
    report(150);
    report(12);
    expect(widths().slot).toBe('216px');
  });


  it.each([
    [60, '140px'],
    [500, '400px'],
  ])('clamps a label width of %s px to %s', (label, width) => {
    const { report } = installResizeObserverDouble();
    renderSidebar();
    report(label);
    expect(widths().slot).toBe(width);
  });


  it('follows the labels when they lay out again (the web font arriving)', () => {
    const { report } = installResizeObserverDouble();
    renderSidebar();
    report(150);
    report(170);
    expect(widths()).toEqual({ slot: '236px', panel: '236px' });
  });


  it('flies over at the same width', () => {
    localStorage.setItem(STORAGE_KEY, 'false');
    const { report } = installResizeObserverDouble();
    renderSidebar();
    report(150);
    fireEvent.mouseEnter(panel());
    expect(widths()).toEqual({ slot: RAIL, panel: '216px' });
  });


  it('starts the next page\'s sidebar at the width already measured — no resize on every page switch', () => {
    const { report } = installResizeObserverDouble();
    const first = renderSidebar();
    report(150);
    first.unmount();

    renderSidebar('/leaderboard');
    expect(widths().slot).toBe('216px');
  });


  it('stops watching once the sidebar is gone', () => {
    const { observers } = installResizeObserverDouble();
    const { unmount } = renderSidebar();
    unmount();
    expect(observers.every((observer) => observer.disconnected)).toBe(true);
  });
});
