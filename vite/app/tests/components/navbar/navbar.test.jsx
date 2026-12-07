// -----------------------------------------------------------
//  [*] Tests — Navbar (the burgundy top bar)
//
//  The bar on its own inside the production frame, rendered
//  at a route with the router's location probe beside it:
//
//    - the brand — the home link with the decorative mark,
//      the wordmark and the tagline — and the wallet search
//      in the middle of the bar
//    - the health dot: GET /health on mount and every 30 s
//      while the bar is on screen, its verdicts (Operational,
//      Degraded, Down read from the 503 document,
//      Unreachable when no document came back at all,
//      Checking… while nothing is known yet), the tooltip
//      with the state explained and the backend's problems in
//      its own words, the link to /system, and a newer
//      verdict replacing an older one — a later poll's 503
//      document or unreachable API included
//    - the verdict carried from one page's bar to the next
//      (the layout remounts the bar on every navigation, the
//      last /health answer lives module-wide): no grey flash
//      while the new bar's first answer is on the way, an
//      unreachable API remembered too, and the new bar's own
//      unreachable answer replacing the remembered verdict
//    - the signed-in email from the session
//    - the logout: the exact POST /auth/logout, then the hard
//      navigation to /login that the location double records
//      — only after the answer, and also when the POST fails,
//      never answers in time or meets a lost session
//    - the backend contract of GET /health as the dot reads it
//
//  The bar keeps its last /health answer in module state,
//  so every test mounts a FRESH copy of the frame and the bar
//  (vi.resetModules): no verdict leaks from one test into the
//  next, and the cross-page tests start from nothing.
// -----------------------------------------------------------

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, within, waitFor } from '@testing-library/react';
import { HttpResponse } from 'msw';
import { given } from '../../support/backend/server';
import { describeEndpointContract, settle } from '../../support/backend/contract';
import { installLocationDouble } from '../../support/location';
import { LocationProbe, currentPath } from '../../support/b/router';
import { fakeIntervals, nextPoll, settleUntil } from '../../support/b/polling';
import * as f from '../../support/backend/fixtures';

// The frame is loaded once up front, so the fresh copies each
// test takes below re-evaluate from the transform cache
// instead of transforming the whole app inside a hook
import '../../support/render';


// The tooltip lines of each verdict (src/utils/health.js)
const EXPLAINS = {
  Operational: 'Data is flowing normally.',
  Degraded: 'Problems detected — see the list.',
  Down: 'The database is unreachable or does not answer in time.',
  Unreachable: 'The API does not answer — the system may be restarting.',
  'Checking…': 'Waiting for the system status.',
};

// A wallet the search box in the bar opens
const ADDRESS = f.WALLET_SHARP;


// A fresh copy of the frame (renderPage and the session
// provider it mounts) and of the bar for every test — the
// bar remembers the last /health answer module-wide
let renderPage;
let Navbar;

beforeEach(async () => {
  vi.resetModules();
  ({ renderPage } = await import('../../support/render'));
  ({ default: Navbar } = await import('@/components/Navbar/Navbar'));
});







// -----------------------------------------------------------
// renderNavbar
// -----------------------------------------------------------
//
// Mounts this test's fresh bar with the location probe beside
// it, at a page of the app (the markets list unless the test
// names another) — the path a lost session's redirect to
// /login remembers.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderNavbar(route = '/markets') {
  return renderPage(<><Navbar /><LocationProbe /></>, { route });
}







// -----------------------------------------------------------
// healthDot
// -----------------------------------------------------------
//
// The dot's link as assistive technology names it — the data
// stream followed by the verdict the test expects — as it
// stands right now; throws when the dot says anything else.
//
// Used by:
//   - the health dot and cross-page tests (below)
// -----------------------------------------------------------

function healthDot(verdict) {
  return screen.getByRole('link', { name: `Data pipeline: ${verdict}` });
}







// -----------------------------------------------------------
// findHealthDot
// -----------------------------------------------------------
//
// The same link once the verdict the test expects has
// arrived — waits for the answer that brings it.
//
// Used by:
//   - every health dot, cross-page and contract test (below)
// -----------------------------------------------------------

function findHealthDot(verdict) {
  return screen.findByRole('link', { name: `Data pipeline: ${verdict}` });
}







// -----------------------------------------------------------
// openTooltip
// -----------------------------------------------------------
//
// Hovers the dot that shows `verdict` and returns its tooltip
// once it has opened.
//
// Used by:
//   - the health dot tests (below)
// -----------------------------------------------------------

async function openTooltip(user, verdict) {
  await user.hover(await findHealthDot(verdict));
  return screen.findByRole('tooltip');
}







// -----------------------------------------------------------
// logoutButtons
// -----------------------------------------------------------
//
// The two "Sign out" buttons the bar always carries — the
// outlined text button shown from `sm` up and the icon
// button for narrow screens (jsdom applies no media query,
// so both are on screen) — told apart by their text.
//
// Used by:
//   - the logout tests (below)
// -----------------------------------------------------------

function logoutButtons() {
  const buttons = screen.getAllByRole('button', { name: 'Sign out' });
  return {
    text: buttons.find((button) => button.textContent === 'Sign out'),
    icon: buttons.find((button) => button.textContent === ''),
  };
}







// -----------------------------------------------------------
// The brand and the search
// -----------------------------------------------------------
//
// What the bar always shows, whatever the backend does: the
// home link and the wallet search.
// -----------------------------------------------------------

describe('Navbar — the brand and the search', () => {

  it('is the page banner, its brand link leading home with the wordmark and the tagline', () => {
    renderNavbar();
    const brand = within(screen.getByRole('banner')).getByRole('link', { name: 'Polyscanner — overview' });
    expect(brand).toHaveAttribute('href', '/');
    expect(within(brand).getByText('Polyscanner')).toBeInTheDocument();
    expect(within(brand).getByText('Polymarket market analytics')).toBeInTheDocument();
  });


  it('draws the mark as decoration — the wordmark carries the name', () => {
    renderNavbar();
    const mark = screen.getByRole('link', { name: 'Polyscanner — overview' }).querySelector('svg');
    expect(mark).toHaveAttribute('aria-hidden', 'true');
  });


  it('takes the user home from any page', async () => {
    const { user } = renderNavbar(`/markets/${f.MARKET_OPEN}`);
    await user.click(screen.getByRole('link', { name: 'Polyscanner — overview' }));
    expect(currentPath()).toBe('/');
  });


  it('holds the wallet search in the middle of the bar', () => {
    renderNavbar();
    const search = within(screen.getByRole('banner')).getByRole('search');
    expect(within(search).getByRole('textbox', { name: 'Wallet address or market condition id' })).toBeInTheDocument();
  });


  it('opens the wallet a user searched for from the bar', async () => {
    const { user } = renderNavbar();
    await user.type(screen.getByRole('textbox', { name: 'Wallet address or market condition id' }), `${ADDRESS}{Enter}`);
    expect(currentPath()).toBe(`/wallets/${ADDRESS}`);
  });
});







// -----------------------------------------------------------
// The health dot
// -----------------------------------------------------------
//
// The pill on the right: the backend's own verdict from GET
// /health (the 503 body included), its explanation and
// problems in the tooltip, a poll every 30 s. A poll that
// fails after a good answer replaces its verdict — the dot
// follows the newest answer.
// -----------------------------------------------------------

describe('Navbar — the health dot', () => {

  it('asks GET /health on mount and says "Operational" for an ok document, linking to the system page', async () => {
    const calls = given.capture('get', '/health', f.health());
    renderNavbar();
    const dot = await findHealthDot('Operational');
    expect(dot).toHaveAttribute('href', '/system');
    expect(within(dot).getByText('Operational')).toBeInTheDocument();
    expect(calls).toHaveLength(1);
  });


  it('takes the user to the system page', async () => {
    const { user } = renderNavbar();
    await user.click(await findHealthDot('Operational'));
    expect(currentPath()).toBe('/system');
  });


  it('names the state in its tooltip and explains it, with no problem list while there is none', async () => {
    const { user } = renderNavbar();
    const tooltip = await openTooltip(user, 'Operational');
    expect(within(tooltip).getByText('Data pipeline: Operational')).toBeInTheDocument();
    expect(within(tooltip).getByText(EXPLAINS.Operational)).toBeInTheDocument();
    expect(within(tooltip).queryByRole('list')).toBeNull();
  });


  it('says "Degraded" for a degraded document and lists the backend\'s problems in its own words', async () => {
    given.json('get', '/health', f.healthDegraded());
    const { user } = renderNavbar();
    const tooltip = await openTooltip(user, 'Degraded');
    expect(within(tooltip).getByText('Data pipeline: Degraded')).toBeInTheDocument();
    expect(within(tooltip).getByText(EXPLAINS.Degraded)).toBeInTheDocument();
    expect(within(tooltip).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'fills live tail idle for 412 s',
      'fills live tail error: eth_getLogs timed out',
    ]);
  });


  it('reads the 503 answer\'s own document — "Down", the database named as the problem', async () => {
    given.json('get', '/health', f.healthDown(), { status: 503 });
    const { user } = renderNavbar();
    const tooltip = await openTooltip(user, 'Down');
    expect(within(tooltip).getByText(EXPLAINS.Down)).toBeInTheDocument();
    expect(within(tooltip).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['database unreachable']);
  });


  it('takes a status it does not know for "Down"', async () => {
    given.json('get', '/health', { ...f.health(), status: 'maintenance' });
    renderNavbar();
    expect(await findHealthDot('Down')).toBeInTheDocument();
  });


  it.each([
    ['a dropped connection', () => given.networkError('get', '/health')],
    ["the proxy's HTML page (502)", () => given.html('get', '/health')],
    ['a 500 with no body', () => given.empty('get', '/health', 500)],
    ['an API error without a health document', () => given.error('get', '/health', 'internal server error', 500)],
  ])('says "Unreachable" when no health document came back — %s', async (_, answer) => {
    answer();
    const { user } = renderNavbar();
    const tooltip = await openTooltip(user, 'Unreachable');
    expect(within(tooltip).getByText('Data pipeline: Unreachable')).toBeInTheDocument();
    expect(within(tooltip).getByText(EXPLAINS.Unreachable)).toBeInTheDocument();
  });


  it('says "Checking…" while nothing is known yet and the first answer is on the way', async () => {
    given.hang('get', '/health');
    const { user } = renderNavbar();
    const tooltip = await openTooltip(user, 'Checking…');
    expect(within(tooltip).getByText(EXPLAINS['Checking…'])).toBeInTheDocument();
  });


  it('asks again every 30 seconds while the bar is on screen', async () => {
    fakeIntervals();
    const calls = given.capture('get', '/health', f.health());
    renderNavbar();
    await findHealthDot('Operational');
    expect(calls).toHaveLength(1);

    await nextPoll(29.999);
    await settle();
    expect(calls).toHaveLength(1);

    await nextPoll(0.001);
    await settleUntil(() => expect(calls).toHaveLength(2));
    // the answer lands before the next tick — a tick is skipped
    // while a request is still on the wire
    await settle();

    await nextPoll(30);
    await settleUntil(() => expect(calls).toHaveLength(3));
  });


  it('stops asking once the bar is gone', async () => {
    fakeIntervals();
    const calls = given.capture('get', '/health', f.health());
    const { unmount } = renderNavbar();
    await findHealthDot('Operational');
    unmount();

    await nextPoll(90);
    await settle(100);
    expect(calls).toHaveLength(1);
  });


  it('lets a later poll\'s verdict replace the earlier one', async () => {
    fakeIntervals();
    given.sequence('get', '/health', [{ body: f.health() }, { body: f.healthDegraded() }]);
    renderNavbar();
    await findHealthDot('Operational');

    await nextPoll();
    expect(await settleUntil(() => healthDot('Degraded'))).toBeInTheDocument();
  });


  it('turns to "Down" when a later poll gets the 503 down document', async () => {
    fakeIntervals();
    let answered = 0;
    given.capture('get', '/health', () => {
      answered += 1;
      return answered === 1 ? f.health() : HttpResponse.json(f.healthDown(), { status: 503 });
    });
    renderNavbar();
    await findHealthDot('Operational');

    await nextPoll();
    await settleUntil(() => expect(answered).toBe(2));
    await settle();
    expect(healthDot('Down')).toBeInTheDocument();
  });


  it('turns to "Unreachable" when a later poll cannot reach the API', async () => {
    fakeIntervals();
    let answered = 0;
    given.capture('get', '/health', () => {
      answered += 1;
      return answered === 1 ? f.health() : HttpResponse.error();
    });
    renderNavbar();
    await findHealthDot('Operational');

    await nextPoll();
    await settleUntil(() => expect(answered).toBe(2));
    await settle();
    expect(healthDot('Unreachable')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The verdict across pages
// -----------------------------------------------------------
//
// Every page wraps itself in the layout, so the bar remounts
// on every navigation; the last health answer lives at
// module level and the next bar starts from it. Each test
// mounts a bar, takes it away and mounts the next one — the
// way a navigation does.
// -----------------------------------------------------------

describe('Navbar — the verdict across pages', () => {

  it('starts the next page\'s bar on the verdict the last one saw — no grey "Checking…" while its own answer is on the way', async () => {
    given.json('get', '/health', f.healthDegraded());
    const first = renderNavbar();
    await findHealthDot('Degraded');
    first.unmount();

    given.hang('get', '/health');
    const { user } = renderNavbar('/leaderboard');
    expect(healthDot('Degraded')).toBeInTheDocument();
    const tooltip = await openTooltip(user, 'Degraded');
    expect(within(tooltip).getAllByRole('listitem')).toHaveLength(2);
  });


  it('replaces the remembered verdict with the new bar\'s own answer', async () => {
    const first = renderNavbar();
    await findHealthDot('Operational');
    first.unmount();

    given.json('get', '/health', f.healthDegraded());
    renderNavbar('/leaderboard');
    expect(healthDot('Operational')).toBeInTheDocument();
    expect(await findHealthDot('Degraded')).toBeInTheDocument();
  });


  it('remembers the 503 down document too', async () => {
    given.json('get', '/health', f.healthDown(), { status: 503 });
    const first = renderNavbar();
    await findHealthDot('Down');
    first.unmount();

    given.hang('get', '/health');
    renderNavbar('/system');
    expect(healthDot('Down')).toBeInTheDocument();
  });


  it('remembers an unreachable API too — the next bar starts on it, not on an older verdict', async () => {
    const first = renderNavbar();
    await findHealthDot('Operational');
    first.unmount();

    given.networkError('get', '/health');
    const second = renderNavbar('/leaderboard');
    await findHealthDot('Unreachable');
    second.unmount();

    given.hang('get', '/health');
    renderNavbar('/system');
    expect(healthDot('Unreachable')).toBeInTheDocument();
  });


  it('says "Unreachable" on a page opened while the API is unreachable', async () => {
    let answered = 0;
    given.capture('get', '/health', () => {
      answered += 1;
      return answered === 1 ? f.health() : HttpResponse.error();
    });
    const first = renderNavbar();
    await findHealthDot('Operational');
    first.unmount();

    renderNavbar('/leaderboard');
    await waitFor(() => expect(answered).toBe(2));
    await settle();
    expect(healthDot('Unreachable')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The session
// -----------------------------------------------------------
//
// The signed-in email beside the logout, from the session
// the frame's AuthProvider checked.
// -----------------------------------------------------------

describe('Navbar — the session', () => {

  it('shows the signed-in email, the whole address in its native tooltip', async () => {
    renderNavbar();
    const email = await within(screen.getByRole('banner')).findByText(f.ADMIN_EMAIL);
    expect(email).toHaveAttribute('title', f.ADMIN_EMAIL);
  });


  it('shows no email without a session', async () => {
    const sessions = given.capture('get', '/auth/me', { error: 'not logged in' }, { status: 401 });
    renderNavbar();
    await waitFor(() => expect(sessions).toHaveLength(1));
    await settle();
    expect(screen.queryByText(f.ADMIN_EMAIL)).toBeNull();
    expect(screen.getByRole('link', { name: 'Polyscanner — overview' })).toBeInTheDocument();
  });


  it('shows no email when the session carries none', async () => {
    const sessions = given.capture('get', '/auth/me', { ...f.me(), email: '' });
    renderNavbar();
    await waitFor(() => expect(sessions).toHaveLength(1));
    await settle();
    expect(screen.queryByText(f.ADMIN_EMAIL)).toBeNull();
    expect(screen.queryByTitle(/@/)).toBeNull();
  });
});







// -----------------------------------------------------------
// Logging out
// -----------------------------------------------------------
//
// Either "Sign out" button POSTs /auth/logout (an empty
// JSON object, as apiPost sends by default) and, once that
// answered, navigates hard to /login — whatever the answer
// was, since the login page ends the session on mount anyway.
// -----------------------------------------------------------

describe('Navbar — logging out', () => {

  it('offers "Sign out" as an outlined text button and, for narrow screens, as an icon with the same name', () => {
    renderNavbar();
    const { text, icon } = logoutButtons();
    expect(text).toBeInTheDocument();
    expect(within(icon).getByTestId('LogoutRoundedIcon')).toBeInTheDocument();
  });


  it.each([
    ['the text button', 'text'],
    ['the icon button', 'icon'],
  ])('%s POSTs /auth/logout with an empty body, then navigates hard to /login', async (_, which) => {
    const location = installLocationDouble('/markets');
    const calls = given.capture('post', '/auth/logout', f.loggedOut());
    const { user } = renderNavbar();
    await user.click(logoutButtons()[which]);

    await waitFor(() => expect(location.navigations).toEqual(['/login']));
    expect(calls).toHaveLength(1);
    expect(calls[0].body).toEqual({});
  });


  it('leaves only once the logout has answered', async () => {
    const location = installLocationDouble('/markets');
    given.slow('post', '/auth/logout', 400, f.loggedOut());
    const { user } = renderNavbar();
    await user.click(logoutButtons().text);

    await settle(100);
    expect(location.navigations).toEqual([]);
    await waitFor(() => expect(location.navigations).toEqual(['/login']));
  });


  it.each([
    ['a server error', () => given.error('post', '/auth/logout', 'internal server error', 500)],
    ['a dropped connection', () => given.networkError('post', '/auth/logout')],
    ["the proxy's HTML page (502)", () => given.html('post', '/auth/logout')],
  ])('still navigates to /login when the logout POST fails — %s', async (_, answer) => {
    const location = installLocationDouble('/markets');
    answer();
    const { user } = renderNavbar();
    await user.click(logoutButtons().text);

    await waitFor(() => expect(location.navigations).toEqual(['/login']));
  });


  it('ends at /login also when the session was already gone (a 401 on the logout itself)', async () => {
    const location = installLocationDouble('/markets');
    given.unauthorized('post', '/auth/logout');
    const { user } = renderNavbar();
    await user.click(logoutButtons().text);

    await waitFor(() => expect(location.navigations.at(-1)).toBe('/login'));
    expect(location.navigations.every((to) => to.startsWith('/login'))).toBe(true);
  });
});







// -----------------------------------------------------------
// Backend contract — GET /health
// -----------------------------------------------------------
//
// The dot on a fresh bar (nothing remembered). Loaded:
// "Operational" for the ok document. A failure without a
// health document in its body: "Unreachable". While the
// request hangs: "Checking…". Whatever the body, the brand
// link and the logout stay on screen.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/health',
  fixture: f.health(),
  route: '/markets',
  render: () => renderNavbar('/markets'),
  chrome: () => screen.getByRole('link', { name: 'Polyscanner — overview' }) && logoutButtons().text,
  loaded: async () => {
    expect(await findHealthDot('Operational')).toHaveAttribute('href', '/system');
  },
  failed: async () => {
    expect(await findHealthDot('Unreachable')).toHaveAttribute('href', '/system');
  },
  loading: () => healthDot('Checking…'),
});
