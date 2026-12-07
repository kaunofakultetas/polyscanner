// -----------------------------------------------------------
//  [*] API helpers — URLs, POSTs, errors, identifier checks
//
//  The app talks to the Django API on its own origin under
//  /django/api/... (the Caddy endpoint routes it), always
//  with the session cookie. GETs go through useFetchData /
//  useKeysetFeed; the few POSTs (login aside) go through
//  apiPost here. Both treat 401 the same way: the session is
//  gone, so the whole page restarts at /login — with ?next=
//  pointing back at where the user was.
//
//  Errors: the API answers 400 / 404 / 405 / 429 / 503 with
//  a message in the body's `error` field. The UI leads with
//  a short summary per status (errorText) and shows the
//  backend's message underneath as the detail (errorDetail)
//  — it names the exact parameter.
//
//  Identifiers are lowercase hex: addresses 0x + 40, condition
//  ids 0x + 64 (the API answers 400 for anything else).
// -----------------------------------------------------------

import axios from 'axios';


// Short summaries of the statuses the API (or the
// Caddy endpoint in front of it) can answer with
const STATUS_TEXTS = {
  400: 'Bad request',
  403: 'Access denied',
  404: 'Not found',
  405: 'Action not allowed',
  429: 'Too many attempts — try again later',
  500: 'Server error',
  502: 'The server is unreachable right now',
  503: 'The query took too long',
  504: 'The server did not answer in time',
};

// Wallet address: 0x + 40 lowercase hex
const ADDRESS_RE = /^0x[0-9a-f]{40}$/;

// Market condition id: 0x + 64 lowercase hex
const CONDITION_ID_RE = /^0x[0-9a-f]{64}$/;







// -----------------------------------------------------------
// API_BASE
// -----------------------------------------------------------
//
// The API's path prefix — Caddy proxies /django/* to the
// backend without stripping it, so it is part of every
// route.
//
// Used by:
//   - apiUrl, apiPost (below)
//   - AuthProvider, Login — the auth routes
// -----------------------------------------------------------

export const API_BASE = '/django/api';







// -----------------------------------------------------------
// apiUrl
// -----------------------------------------------------------
//
// An API route under API_BASE plus its query string, each
// value stringified and URL-encoded: parameters that are
// null, undefined or "" are left out, so a filter left on
// "all" simply is not sent — and with none left the path
// carries no "?" at all.
//
// Used by:
//   - every page that builds a GET for useFetchData or
//     useKeysetFeed
// -----------------------------------------------------------

export function apiUrl(path, params = {}) {

  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === '') continue;
    query.set(key, String(value));
  }

  const text = query.toString();
  return `${API_BASE}${path}${text ? `?${text}` : ''}`;
}







// -----------------------------------------------------------
// safeNextPath
// -----------------------------------------------------------
//
// The ?next= target after login, only if it is an internal
// path of this app — never one that points elsewhere (an open
// redirect), and never the login page itself; anything else
// gives null. A prefix check is not enough: the browser reads
// a backslash as a slash and drops tabs and newlines, so
// "/\host" or a "/" with a tab before another "/" leads to
// another host. The path is therefore parsed the way the
// browser will, must stay on this origin, and may hold no
// backslash or control character at all. The login page is
// refused however the router would still match it — a
// trailing slash, capitals, a query or a hash.
//
// Used by:
//   - loginPath (below)
//   - Login — where to go after a successful sign-in
// -----------------------------------------------------------

export function safeNextPath(value) {

  if (typeof value !== 'string' || !value.startsWith('/')) return null;
  if ([...value].some((ch) => ch === '\\' || ch < ' ' || ch === '\u007f')) return null;

  let url;
  try {
    url = new URL(value, window.location.origin);
  } catch {
    return null;
  }
  if (url.origin !== window.location.origin) return null;

  let path = url.pathname;
  try {
    path = decodeURIComponent(path);
  } catch {
    return null;
  }
  if (path.replace(/\/+$/, '').toLowerCase() === '/login') return null;
  return value;
}







// -----------------------------------------------------------
// loginPath
// -----------------------------------------------------------
//
// "/login", with ?next=<path> when there is a page worth
// returning to after signing in.
//
// Used by:
//   - redirectToLogin (below)
//   - App.jsx — the route guard's <Navigate>
// -----------------------------------------------------------

export function loginPath(next) {

  const target = safeNextPath(next);
  if (!target || target === '/') return '/login';
  return `/login?next=${encodeURIComponent(target)}`;
}







// -----------------------------------------------------------
// redirectToLogin
// -----------------------------------------------------------
//
// The 401 reaction: a hard navigation to /login (a full page
// load, so no stale state survives), remembering the current
// page as ?next=.
//
// Used by:
//   - apiPost (below)
//   - useFetchData, useKeysetFeed, useJobRunTracker — any GET
//     answering 401
// -----------------------------------------------------------

export function redirectToLogin() {
  window.location.href = loginPath(window.location.pathname + window.location.search);
}







// -----------------------------------------------------------
// apiPost
// -----------------------------------------------------------
//
// POST a JSON object to an API route, resolve with the
// response body. A 401 restarts at /login; every other
// failure rejects with the axios error (feed it to
// errorText / errorDetail). The body must be an object —
// the control routes answer 400 for anything else, so the
// default is {}.
//
// Used by:
//   - Navbar — POST /auth/logout
//   - useControlAction — every system-page action
// -----------------------------------------------------------

export async function apiPost(path, body = {}) {

  try {
    const response = await axios.post(`${API_BASE}${path}`, body, { withCredentials: true });
    return response.data;
  } catch (error) {
    if (error.response?.status === 401) redirectToLogin();
    throw error;
  }
}







// -----------------------------------------------------------
// errorText
// -----------------------------------------------------------
//
// An axios error → one short sentence for the screen:
// no response at all is a network problem, otherwise the
// status decides (STATUS_TEXTS), falling back to the bare
// code. A successful status only arrives here from a hook
// that judged the answer itself unusable — it came back with
// nothing in it — and is worded as exactly that.
//
// Used by:
//   - QueryError — every failed GET
//   - useControlAction — the error toasts
//   - FillsTable — the "load more" failure line
//   - EdgesSummary — the scanner's failure chip
// -----------------------------------------------------------

export function errorText(error) {

  if (!error) return '';
  if (!error.response) return 'Could not reach the server. Check your connection and try again.';

  const status = error.response.status;
  if (status >= 200 && status < 300) return 'The server answered without data';
  return STATUS_TEXTS[status] ?? `Error (HTTP ${status})`;
}







// -----------------------------------------------------------
// errorDetail
// -----------------------------------------------------------
//
// The backend's own message — the `error` field of the
// answer's body — or null; shown in smaller type under
// errorText.
//
// Used by:
//   - QueryError, useControlAction
//   - EdgesSummary — the scanner's failure chip tooltip
// -----------------------------------------------------------

export function errorDetail(error) {
  const message = error?.response?.data?.error;
  return typeof message === 'string' && message ? message : null;
}







// -----------------------------------------------------------
// normalizeHex
// -----------------------------------------------------------
//
// Trimmed, lowercased text — pasted addresses often carry
// checksum capitals and stray whitespace, the API wants
// lowercase.
//
// Used by:
//   - isAddress, isConditionId (below)
//   - WalletSearch, Markets, MarketDetail, WalletDetail —
//     route params and pasted ids
// -----------------------------------------------------------

export function normalizeHex(value) {
  return String(value ?? '').trim().toLowerCase();
}







// -----------------------------------------------------------
// isAddress
// -----------------------------------------------------------
//
// A wallet address: 0x + 40 hex (any case, trimmed).
//
// Used by:
//   - WalletSearch — the top-bar search
//   - WalletDetail — validates the :address route param
// -----------------------------------------------------------

export function isAddress(value) {
  return ADDRESS_RE.test(normalizeHex(value));
}







// -----------------------------------------------------------
// isConditionId
// -----------------------------------------------------------
//
// A market condition id: 0x + 64 hex (any case, trimmed).
//
// Used by:
//   - WalletSearch, Markets — a pasted condition id opens
//     the market directly
//   - MarketDetail — validates the :conditionId route param
// -----------------------------------------------------------

export function isConditionId(value) {
  return CONDITION_ID_RE.test(normalizeHex(value));
}
