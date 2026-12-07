// -----------------------------------------------------------
//  [*] Tests — Login page (/login, the one public page)
//
//  The sign-in card on its route against the backend double:
//  what it shows (the mark, "Polyscanner" and its tagline,
//  the administrator hint, the e-mail field focused, the
//  password field, "Sign in", the footer, the tab title);
//  opening it ends the session — one POST /auth/logout with
//  an empty object, a failed logout swallowed, and a sign-in
//  submitted meanwhile held back until the logout has
//  answered, so the late logout can never kill the fresh
//  session; the sign-in itself — POST /auth/login with the
//  trimmed e-mail and the password exactly as typed (the
//  double takes only the administrator's), Enter in a field,
//  "Signing in" on a disabled button while it runs, a double
//  click sending once, then the hard navigation recorded by
//  the location double: to ?next= when it names a page of
//  this app (query included), to "/" for an open redirect
//  ("//evil.example", a full URL, "javascript:"), a relative
//  path or /login itself; empty fields refused before any
//  request; and every refusal in the page's own words — 401
//  (wrong e-mail or password, never saying which), 429 (the
//  15-minute lock-out), 400, a 5xx or a proxy's page with its
//  status, a dropped connection — with the fields kept and
//  the error cleared by the next attempt. Last, the failure
//  answers of POST /auth/login through the contract matrix.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { HttpResponse } from 'msw';
import { renderPage } from '../support/render';
import { given } from '../support/backend/server';
import { ADMIN_PASSWORD } from '../support/backend/handlers';
import { describeEndpointContract, VARIANTS, SAYS, settle } from '../support/backend/contract';
import { installLocationDouble } from '../support/location';
import { holdRequests } from '../support/c/requests';
import * as f from '../support/backend/fixtures';
import Login from '@/systemPages/PublicPages/Login/Login';


// The page's own sentences under the fields: a wrong e-mail
// or password, the lock-out, empty fields, no connection
const WRONG = 'Wrong email or password.';
const LOCKED = 'Too many failed attempts. Try again in 15 minutes.';
const MISSING = 'Enter your email and password.';
const OFFLINE = 'Could not reach the server. Try again.';

// What the login says for each failure of the contract
// matrix, keyed by the QueryError summary the variant carries
// (the login has no QueryError — it maps the status itself)
const LOGIN_SAYS = {
  [SAYS.server]: failedWith(500),
  [SAYS.badRequest]: MISSING,
  [SAYS.notFound]: failedWith(404),
  [SAYS.timeout]: failedWith(503),
  [SAYS.unreachable]: failedWith(502),
  [SAYS.network]: OFFLINE,
};







// -----------------------------------------------------------
// failedWith
// -----------------------------------------------------------
//
// The page's sentence for any other status it has no words
// of its own for — the status in brackets. A declaration, so
// LOGIN_SAYS above can use it.
//
// Used by:
//   - LOGIN_SAYS (above), the refusal tests
// -----------------------------------------------------------

function failedWith(status) {
  return `Sign-in failed (HTTP ${status}). Try again.`;
}







// -----------------------------------------------------------
// renderLogin
// -----------------------------------------------------------
//
// Mounts the page on /login as App.jsx does — a public route,
// so no session prop — at the route given, so a test can
// hand it a ?next=.
//
// Used by:
//   - every test below and the contract matrix
// -----------------------------------------------------------

const renderLogin = (route = '/login') => renderPage(<Login />, { route, path: '/login' });







// -----------------------------------------------------------
// emailField
// -----------------------------------------------------------
//
// The e-mail input, found by its label.
//
// Used by:
//   - fill (below), the card and refusal tests
// -----------------------------------------------------------

const emailField = () => screen.getByRole('textbox', { name: 'Email' });







// -----------------------------------------------------------
// passwordField
// -----------------------------------------------------------
//
// The password input — a password field has no role of its
// own, so it is found by its label (the required asterisk
// trails the label's text).
//
// Used by:
//   - fill (below), the card and refusal tests
// -----------------------------------------------------------

const passwordField = () => screen.getByLabelText(/^Password/);







// -----------------------------------------------------------
// submitButton
// -----------------------------------------------------------
//
// "Sign in" — the button as it stands while no sign-in
// is running.
//
// Used by:
//   - signIn (below), the button and refusal tests, the
//     contract matrix
// -----------------------------------------------------------

const submitButton = () => screen.getByRole('button', { name: 'Sign in' });







// -----------------------------------------------------------
// fill
// -----------------------------------------------------------
//
// Types the e-mail and the password the way a user does, key
// by key; an empty value leaves its field untouched.
//
// Used by:
//   - signIn (below), the Enter and double-click tests
// -----------------------------------------------------------

async function fill(user, email, password) {
  if (email) await user.type(emailField(), email);
  if (password) await user.type(passwordField(), password);
}







// -----------------------------------------------------------
// signIn
// -----------------------------------------------------------
//
// Fills both fields — the administrator's account unless the
// test names another — and presses the button.
//
// Used by:
//   - the logout, sign-in and refusal tests, the contract
//     matrix
// -----------------------------------------------------------

async function signIn(user, email = f.ADMIN_EMAIL, password = ADMIN_PASSWORD) {
  await fill(user, email, password);
  await user.click(submitButton());
}







// -----------------------------------------------------------
// The sign-in card
// -----------------------------------------------------------
//
// What the page shows before anyone types: the product, the
// fields, the button, the footer and the tab title.
// -----------------------------------------------------------

describe('The sign-in card', () => {

  it('shows the mark, the product and its tagline, the administrator hint and the two fields', () => {
    renderLogin();
    expect(screen.getByRole('heading', { level: 1, name: 'Polyscanner' })).toBeInTheDocument();
    // the mark is decoration — the heading next to it names it
    expect(screen.getByRole('heading', { level: 1 }).previousElementSibling).toHaveAttribute('aria-hidden', 'true');
    expect(screen.getByText('Polymarket market and trader analytics')).toBeInTheDocument();
    expect(screen.getByText('Sign in with the administrator account.')).toBeInTheDocument();
    expect(emailField()).toHaveAttribute('type', 'email');
    expect(emailField()).toHaveAttribute('autocomplete', 'username');
    expect(passwordField()).toHaveAttribute('type', 'password');
    expect(passwordField()).toHaveAttribute('autocomplete', 'current-password');
    expect(submitButton()).toHaveAttribute('type', 'submit');
    expect(screen.getByText('Copyright © | All Rights Reserved | VUKnF')).toBeInTheDocument();
  });


  it('puts the cursor in the e-mail field', () => {
    renderLogin();
    expect(emailField()).toHaveFocus();
  });


  it('titles the tab "Sign in · Polyscanner"', async () => {
    renderLogin();
    await waitFor(() => expect(document.title).toBe('Sign in · Polyscanner'));
  });


  it('shows no error line before a sign-in has failed', () => {
    renderLogin();
    expect(screen.queryByRole('alert')).toBeNull();
  });
});







// -----------------------------------------------------------
// Opening the page ends the session
// -----------------------------------------------------------
//
// The house pattern: /login is also the logout. The page
// POSTs /auth/logout on mount and remembers that request, so
// a sign-in waits for it instead of racing it.
// -----------------------------------------------------------

describe('Opening the page ends the session', () => {

  it('POSTs /auth/logout once, with an empty object, as soon as the page opens', async () => {
    const logouts = given.capture('post', '/auth/logout', f.loggedOut());
    renderLogin();
    await waitFor(() => expect(logouts).toHaveLength(1));
    expect(logouts[0].body).toEqual({});
    await settle(100);
    expect(logouts).toHaveLength(1);
  });


  it('lets the user sign in although the logout failed', async () => {
    given.networkError('post', '/auth/logout');
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user);
    await waitFor(() => expect(location.navigations).toEqual(['/']));
    expect(screen.queryByRole('alert')).toBeNull();
  });


  it('holds a sign-in back until the logout has answered — the late logout never kills the new session', async () => {
    const logout = holdRequests('post', '/auth/logout');
    const logins = given.capture('post', '/auth/login', f.me());
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user);
    expect(await screen.findByRole('button', { name: 'Signing in' })).toBeDisabled();
    await settle(150);
    expect(logins).toHaveLength(0);
    await logout.release(f.loggedOut());
    await waitFor(() => expect(logins).toHaveLength(1));
    await waitFor(() => expect(location.navigations).toEqual(['/']));
  });
});







// -----------------------------------------------------------
// Signing in
// -----------------------------------------------------------
//
// The request the page sends, the in-flight button, and
// where the hard navigation leads once the backend accepted
// the administrator.
// -----------------------------------------------------------

describe('Signing in', () => {

  it('POSTs /auth/login with the trimmed e-mail and the password, then restarts the app at "/"', async () => {
    const logins = given.capture('post', '/auth/login', f.me());
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user, `   ${f.ADMIN_EMAIL}  `);
    await waitFor(() => expect(location.navigations).toEqual(['/']));
    expect(logins).toHaveLength(1);
    expect(logins[0].body).toEqual({ email: f.ADMIN_EMAIL, password: ADMIN_PASSWORD });
  });


  it("is accepted by the backend double's administrator account and leaves the page", async () => {
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user);
    await waitFor(() => expect(location.navigations).toEqual(['/']));
    expect(screen.queryByRole('alert')).toBeNull();
  });


  it('sends the password exactly as typed, spaces included', async () => {
    const logins = given.capture('post', '/auth/login', f.me());
    installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user, f.ADMIN_EMAIL, '  secret phrase  ');
    await waitFor(() => expect(logins).toHaveLength(1));
    expect(logins[0].body.password).toBe('  secret phrase  ');
  });


  it('sends an e-mail the browser would call malformed — the form leaves the verdict to the backend', async () => {
    const logins = given.capture('post', '/auth/login', HttpResponse.json({ error: 'wrong email or password' }, { status: 401 }));
    const { user } = renderLogin();
    await signIn(user, 'admin', ADMIN_PASSWORD);
    expect(await screen.findByRole('alert')).toHaveTextContent(WRONG);
    expect(logins[0].body.email).toBe('admin');
  });


  it('signs in with Enter in the password field', async () => {
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await fill(user, f.ADMIN_EMAIL, `${ADMIN_PASSWORD}{Enter}`);
    await waitFor(() => expect(location.navigations).toEqual(['/']));
  });


  it('returns to the page named in ?next=, its query included', async () => {
    const location = installLocationDouble('/login');
    const { user } = renderLogin(`/login?next=${encodeURIComponent('/markets?q=euroleague&category=sports')}`);
    await signIn(user);
    await waitFor(() => expect(location.navigations).toEqual(['/markets?q=euroleague&category=sports']));
  });


  it.each([
    ['a protocol-relative URL (an open redirect)', '//evil.example'],
    ['a full URL', 'https://evil.example/phish'],
    ['a javascript: URL', 'javascript:alert(1)'],
    ['a path without its leading slash', 'markets'],
    ['the login page itself', '/login'],
    ['the login page with a next of its own', '/login?next=%2Fmarkets'],
  ])('ignores ?next= when it is %s and goes to "/"', async (_, next) => {
    const location = installLocationDouble('/login');
    const { user } = renderLogin(`/login?next=${encodeURIComponent(next)}`);
    await signIn(user);
    await waitFor(() => expect(location.navigations).toEqual(['/']));
  });


  it('shows "Signing in" on a disabled button while the sign-in is on its way', async () => {
    holdRequests('post', '/auth/login');
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user);
    expect(await screen.findByRole('button', { name: 'Signing in' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Sign in' })).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(location.navigations).toEqual([]);
  });


  it('sends one sign-in for a double click', async () => {
    const login = holdRequests('post', '/auth/login');
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await fill(user, f.ADMIN_EMAIL, ADMIN_PASSWORD);
    await user.dblClick(submitButton());
    await screen.findByRole('button', { name: 'Signing in' });
    await settle(150);
    expect(login.calls).toHaveLength(1);
    await login.release(f.me());
    await waitFor(() => expect(location.navigations).toEqual(['/']));
  });


  it('keeps the spinner after the backend accepted — the full page load takes over from there', async () => {
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user);
    await waitFor(() => expect(location.navigations).toEqual(['/']));
    expect(screen.getByRole('button', { name: 'Signing in' })).toBeDisabled();
  });


  it.each([
    ['both fields are empty', '', ''],
    ['the e-mail is only spaces', '   ', ADMIN_PASSWORD],
    ['the password is empty', f.ADMIN_EMAIL, ''],
  ])('asks for both fields without a request when %s', async (_, email, password) => {
    const logins = given.capture('post', '/auth/login', f.me());
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user, email, password);
    expect(await screen.findByRole('alert')).toHaveTextContent(MISSING);
    await settle(100);
    expect(logins).toHaveLength(0);
    expect(location.navigations).toEqual([]);
    expect(submitButton()).toBeEnabled();
  });
});







// -----------------------------------------------------------
// Refusals
// -----------------------------------------------------------
//
// Every failure in the page's own words, the typed fields
// kept for another try, no navigation, and the line gone the
// moment the next attempt starts.
// -----------------------------------------------------------

describe('Refusals', () => {

  it('says "Wrong email or password." for a wrong password and keeps what was typed', async () => {
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user, f.ADMIN_EMAIL, 'wrong-password');
    expect(await screen.findByRole('alert')).toHaveTextContent(new RegExp(`^${WRONG}$`));
    expect(emailField()).toHaveValue(f.ADMIN_EMAIL);
    expect(passwordField()).toHaveValue('wrong-password');
    expect(submitButton()).toBeEnabled();
    expect(location.navigations).toEqual([]);
  });


  it('says the same for an account that does not exist — never which half was wrong', async () => {
    const { user } = renderLogin();
    await signIn(user, 'other@polyscanner.test', ADMIN_PASSWORD);
    expect(await screen.findByRole('alert')).toHaveTextContent(new RegExp(`^${WRONG}$`));
  });


  it.each([
    ['the lock-out after too many attempts (429)', () => given.error('post', '/auth/login', 'too many failed logins — try again in 15 minutes', 429), LOCKED],
    ["the backend's 400 for a malformed body", () => given.error('post', '/auth/login', 'body must be {"email": "...", "password": "..."}', 400), MISSING],
    ['a server error (500)', () => given.error('post', '/auth/login', 'internal server error', 500), failedWith(500)],
    ['a statement timeout (503)', () => given.error('post', '/auth/login', 'the query took too long', 503), failedWith(503)],
    ["a proxy's HTML page (502)", () => given.html('post', '/auth/login'), failedWith(502)],
    ['a dropped connection', () => given.networkError('post', '/auth/login'), OFFLINE],
  ])('says it in its own words for %s', async (_, answer, sentence) => {
    answer();
    const location = installLocationDouble('/login');
    const { user } = renderLogin();
    await signIn(user);
    expect(await screen.findByRole('alert')).toHaveTextContent(sentence);
    expect(emailField()).toHaveValue(f.ADMIN_EMAIL);
    expect(submitButton()).toBeEnabled();
    expect(location.navigations).toEqual([]);
  });


  it('drops the error line the moment the next attempt starts', async () => {
    const { user } = renderLogin();
    await signIn(user, f.ADMIN_EMAIL, 'wrong-password');
    await screen.findByRole('alert');
    holdRequests('post', '/auth/login');
    await user.click(submitButton());
    expect(await screen.findByRole('button', { name: 'Signing in' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
  });


  it('replaces an empty-fields error with the backend refusal of the next attempt', async () => {
    const { user } = renderLogin();
    await user.click(submitButton());
    expect(await screen.findByRole('alert')).toHaveTextContent(MISSING);
    await signIn(user, f.ADMIN_EMAIL, 'wrong-password');
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(WRONG));
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The failure answers of POST /auth/login and a request that
// never answers: the render signs in (the click is its last
// step, so the variant answers the sign-in), each failure
// must end in the page's own sentence for that status, and a
// hanging sign-in holds the "Signing in" button. A 401 is
// not a lost session here but the wrong-password answer, and
// a 200 of any shape is a success the hard navigation takes
// over — both are covered above, not by the matrix.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/auth/login',
  method: 'post',
  fixture: f.me(),
  route: '/login',
  only: VARIANTS.filter((variant) => variant.expect === 'failed' || variant.expect === 'loading').map((variant) => variant.name),
  render: async () => {
    const { user } = renderLogin();
    await signIn(user);
  },
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Polyscanner' }),
  failed: async (says) => {
    expect(await screen.findByRole('alert')).toHaveTextContent(LOGIN_SAYS[says.summary]);
    expect(submitButton()).toBeEnabled();
  },
  loading: () => screen.getByRole('button', { name: 'Signing in' }),
});
