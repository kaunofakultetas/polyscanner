// -----------------------------------------------------------
//  [*] Tests — AdminPageLayout (the frame of every signed-in
//  page)
//
//  The layout around a stand-in page, inside the production
//  frame: the burgundy navbar on top (the home link, the
//  wallet search, the health dot linked to /system, the
//  signed-in e-mail from the session, "Sign out"), the
//  sidebar beside the content with every section's links and
//  the current page's row marked, the page itself inside the
//  one main landmark — bar, navigation and content in reading
//  order — and the react-hot-toast Toaster the copy buttons
//  and control actions report through: a toast raised
//  anywhere on the page appears (a HexId's copy confirmation
//  included), below the 60 px bar, while without the layout
//  nothing would show it.
// -----------------------------------------------------------

import { afterEach, describe, it, expect, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import toast from 'react-hot-toast';
import { renderPage } from '../support/render';
import { settle } from '../support/backend/contract';
import * as f from '../support/backend/fixtures';
import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import HexId from '@/components/Other/HexId/HexId';


// Every link of the sidebar, in its order
const SIDEBAR_LINKS = [
  'Overview', 'Markets', 'Leaderboard', 'Summary', 'Calibration and biases', 'Crypto Up/Down',
  'Smart money', 'Signals', 'Trader taxonomy', 'System', 'Database', 'Sign out',
];


// The toast store is module-wide: what one test raised must
// not show up in the next test's Toaster
afterEach(() => {
  act(() => toast.remove());
});







// -----------------------------------------------------------
// renderLayout
// -----------------------------------------------------------
//
// Frames a stand-in page — a heading and a line of text,
// unless the test hands in its own — at a route, whose row
// the sidebar marks.
//
// Used by:
//   - every test below but the one without a layout
// -----------------------------------------------------------

function renderLayout(route = '/markets', children = <><h1>A test page</h1><p>The page content</p></>) {
  return renderPage(<AdminPageLayout>{children}</AdminPageLayout>, { route });
}







// -----------------------------------------------------------
// The frame
// -----------------------------------------------------------
//
// The navbar on top, the sidebar beside the content with the
// current page's row marked, the page inside the main
// landmark.
// -----------------------------------------------------------

describe('AdminPageLayout — the frame', () => {

  it('puts the navbar on top: the home link, the wallet search, the health dot, the e-mail and "Sign out"', async () => {
    renderLayout();
    const bar = screen.getByRole('banner');
    expect(within(bar).getByRole('link', { name: 'Polyscanner — overview' })).toHaveAttribute('href', '/');
    expect(within(bar).getByRole('search')).toBeInTheDocument();
    expect(within(bar).getByRole('textbox', { name: 'Wallet address or market condition id' })).toBeInTheDocument();
    expect(await within(bar).findByRole('link', { name: 'Data pipeline: Operational' })).toHaveAttribute('href', '/system');
    expect(await within(bar).findByText(f.ADMIN_EMAIL)).toBeInTheDocument();
    expect(within(bar).getAllByRole('button', { name: 'Sign out' }).length).toBeGreaterThan(0);
  });


  it('puts the sidebar beside the content, with every section\'s links in order', async () => {
    renderLayout();
    const sidebar = screen.getByRole('navigation', { name: 'Main navigation' });
    expect(within(sidebar).getAllByRole('link').map((link) => link.textContent)).toEqual(SIDEBAR_LINKS);
    for (const heading of ['Main', 'Analytics', 'Edges', 'Administration']) {
      expect(within(sidebar).getByText(heading)).toBeInTheDocument();
    }
    await settle();
  });


  it.each([
    ['/markets', 'Markets'],
    [`/markets/${f.MARKET_OPEN}`, 'Markets'],
    [`/wallets/${f.WALLET_SHARP}`, 'Leaderboard'],
    ['/edges', 'Summary'],
    ['/edges/calibration', 'Calibration and biases'],
    ['/', 'Overview'],
  ])('marks the row of the page it frames as the current one (%s → %s)', async (route, label) => {
    renderLayout(route);
    const sidebar = screen.getByRole('navigation', { name: 'Main navigation' });
    expect(within(sidebar).getAllByRole('link', { current: 'page' }).map((link) => link.textContent)).toEqual([label]);
    await settle();
  });


  it('renders the page itself inside the one main landmark, the bar and the sidebar outside it', async () => {
    renderLayout();
    const main = screen.getByRole('main');
    expect(within(main).getByRole('heading', { level: 1, name: 'A test page' })).toBeInTheDocument();
    expect(within(main).getByText('The page content')).toBeInTheDocument();
    expect(screen.getAllByRole('main')).toHaveLength(1);
    expect(main).not.toContainElement(screen.getByRole('banner'));
    expect(main).not.toContainElement(screen.getByRole('navigation', { name: 'Main navigation' }));
    await settle();
  });


  // jsdom lays nothing out, so the class is the witness: an
  // unpositioned scroll area lets an absolutely positioned
  // element inside the page (a table's screen-reader caption)
  // escape it and stretch the window's scroll past the layout
  it('makes the scrolling content area the containing block of what the page positions', async () => {
    renderLayout('/markets', <table><caption className="sr-only">Table</caption><tbody><tr><td>1</td></tr></tbody></table>);
    const main = screen.getByRole('main');
    expect(main).toHaveClass('relative', 'overflow-auto');
    expect(within(main).getByRole('table', { name: 'Table' })).toBeInTheDocument();
    await settle();
  });


  it('lays the landmarks out in reading order: the bar, the navigation, then the content', async () => {
    renderLayout();
    const [bar, sidebar, main] = [screen.getByRole('banner'), screen.getByRole('navigation', { name: 'Main navigation' }), screen.getByRole('main')];
    expect(bar.compareDocumentPosition(sidebar) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(sidebar.compareDocumentPosition(main) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await settle();
  });


  it('shows the signed-in e-mail only once the session check has answered', async () => {
    renderLayout();
    expect(screen.queryByText(f.ADMIN_EMAIL)).toBeNull();
    expect(await screen.findByText(f.ADMIN_EMAIL)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The toaster
// -----------------------------------------------------------
//
// react-hot-toast draws nothing without a <Toaster>; the
// layout mounts the one every page reports through.
// -----------------------------------------------------------

describe('AdminPageLayout — the toaster', () => {

  it('shows a toast raised anywhere on the page', async () => {
    renderLayout();
    act(() => {
      toast.success('Job started');
    });
    expect(await screen.findByText('Job started')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Job started');
  });


  it('shows an error toast too, with its own message', async () => {
    renderLayout();
    act(() => {
      toast.error('Could not copy');
    });
    expect(await screen.findByText('Could not copy')).toBeInTheDocument();
  });


  it('carries the copy confirmation of an identifier on the page', async () => {
    // jsdom is no secure context, and its fallback (execCommand)
    // does not exist there — the clipboard API path is the one
    // a browser on the deployment takes
    vi.stubGlobal('isSecureContext', true);
    const { user } = renderLayout('/markets', <HexId value={f.WALLET_SHARP} />);
    await user.click(screen.getByRole('button', { name: 'Copy' }));
    expect(await screen.findByText('Copied')).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(f.WALLET_SHARP);
  });


  it('places the toasts below the 60 px bar — 72 px from the top of the window', async () => {
    renderLayout();
    act(() => {
      toast('A message');
    });
    const message = await screen.findByText('A message');
    const container = message.closest('[style*="position: fixed"]');
    expect(container).not.toBeNull();
    expect(container.style.top).toBe('72px');
  });


  it('has no toaster outside the layout — a toast raised there shows nowhere', async () => {
    renderPage(<p>Without the frame</p>);
    act(() => {
      toast('Shown nowhere');
    });
    await settle(100);
    expect(screen.queryByText('Shown nowhere')).toBeNull();
  });


  it('lists the toasts of the frame once, whatever page is in it', async () => {
    renderLayout();
    act(() => {
      toast('First');
      toast('Second');
    });
    expect(await screen.findByText('First')).toBeInTheDocument();
    expect(screen.getByText('Second')).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByRole('status')).toHaveLength(2));
  });
});
