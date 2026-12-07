// -----------------------------------------------------------
//  [*] Tests — the API helpers (src/utils/api.js)
//
//  How the SPA builds its requests and reads their failures:
//  apiUrl puts a route under /django/api and leaves out the
//  filters left on "all"; safeNextPath and loginPath decide
//  where a sign-in may send the user back to — an internal
//  path only, never another host, never the login page — and
//  redirectToLogin is the hard navigation every 401 ends in;
//  apiPost sends a JSON object (an empty one by default) and
//  rejects with the axios error, restarting at /login on a
//  401; errorText gives every failure its summary
//  (the status decides, no answer at all is the network
//  sentence) and errorDetail the backend's own sentence; the
//  identifier checks accept a pasted address or condition id
//  in any case, padded with spaces, and nothing else.
//
//  Two ways past safeNextPath are pinned as known bugs: a
//  path with a backslash or a tab after its first slash,
//  which a browser reads as another host (an open redirect
//  after sign-in), and the login page written with a trailing
//  slash, a hash or capitals, which logs the user straight
//  out again.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import axios, { AxiosError } from 'axios';
import { matchPath } from 'react-router-dom';
import { given, apiError } from '../support/backend/server';
import { installLocationDouble, TEST_ORIGIN } from '../support/location';
import { SAYS } from '../support/backend/contract';
import * as f from '../support/backend/fixtures';
import {
  API_BASE, apiUrl, safeNextPath, loginPath, redirectToLogin, apiPost,
  errorText, errorDetail, normalizeHex, isAddress, isConditionId,
} from '@/utils/api';


// The network sentence — what a request nobody answered says
const NETWORK = 'Could not reach the server. Check your connection and try again.';

// Every status the app has its own summary for, as the
// sentence QueryError leads with
const STATUS_SUMMARIES = [
  [400, 'Bad request'],
  [403, 'Access denied'],
  [404, 'Not found'],
  [405, 'Action not allowed'],
  [429, 'Too many attempts — try again later'],
  [500, 'Server error'],
  [502, 'The server is unreachable right now'],
  [503, 'The query took too long'],
  [504, 'The server did not answer in time'],
];







// -----------------------------------------------------------
// answered
// -----------------------------------------------------------
//
// A failed axios request the server did answer — with the
// given status and body — built the way axios itself builds
// one, for the helpers that only read it.
//
// Used by:
//   - errorText, errorDetail (below)
// -----------------------------------------------------------

function answered(status, data) {
  return new AxiosError('Request failed', 'ERR_BAD_RESPONSE', {}, {}, { status, data });
}







// -----------------------------------------------------------
// unanswered
// -----------------------------------------------------------
//
// A failed axios request nobody answered: a dropped
// connection, an unreachable host — no response at all.
//
// Used by:
//   - errorText, errorDetail (below)
// -----------------------------------------------------------

function unanswered() {
  return new AxiosError('Network Error', 'ERR_NETWORK', {}, {});
}







// -----------------------------------------------------------
// apiUrl
// -----------------------------------------------------------
//
// The GET every page hands to its data hook: the route under
// the prefix, its parameters as a query string.
// -----------------------------------------------------------

describe('apiUrl', () => {

  it('puts a route under the API prefix the Caddy endpoint proxies', () => {
    expect(API_BASE).toBe('/django/api');
    expect(apiUrl('/markets')).toBe('/django/api/markets');
    expect(apiUrl(`/markets/${f.MARKET_OPEN}/trades`)).toBe(`/django/api/markets/${f.MARKET_OPEN}/trades`);
  });


  it('adds the parameters as a query string, in the order given', () => {
    expect(apiUrl('/markets', { q: 'euroleague', category: 'sports', limit: 50 }))
      .toBe('/django/api/markets?q=euroleague&category=sports&limit=50');
  });


  it('leaves out parameters that are null, undefined or empty — a filter left on "all" is simply not sent', () => {
    expect(apiUrl('/markets', { q: '', category: null, status: undefined, limit: 50 })).toBe('/django/api/markets?limit=50');
    expect(apiUrl('/markets', { q: '', category: null })).toBe('/django/api/markets');
  });


  it('keeps a zero and a false — they are values, not "all"', () => {
    expect(apiUrl('/leaderboard', { min_markets: 0, pending: false })).toBe('/django/api/leaderboard?min_markets=0&pending=false');
  });


  it('encodes what it is given — spaces, non-ASCII letters, reserved characters', () => {
    expect(apiUrl('/markets', { q: 'Žalgiris & co' })).toBe('/django/api/markets?q=%C5%BDalgiris+%26+co');
    expect(apiUrl('/markets', { q: 'a=b?c#d' })).toBe('/django/api/markets?q=a%3Db%3Fc%23d');
  });
});







// -----------------------------------------------------------
// safeNextPath
// -----------------------------------------------------------
//
// Where the login page may send the user after a successful
// sign-in: an internal path, or nothing.
// -----------------------------------------------------------

describe('safeNextPath', () => {

  it('keeps an internal path with its query and hash', () => {
    for (const path of ['/', '/markets?q=euroleague&category=sports', `/markets/${f.MARKET_OPEN}`, '/edges/crypto-updown#identification']) {
      expect(safeNextPath(path), path).toBe(path);
    }
  });


  it('refuses another host, a full URL, a scheme and a relative path', () => {
    for (const value of ['//evil.example', '//evil.example/markets', 'https://evil.example', `${TEST_ORIGIN}/markets`, 'javascript:alert(1)', 'markets']) {
      expect(safeNextPath(value), value).toBeNull();
    }
  });


  it('refuses the login page itself — a sign-in never lands on it again', () => {
    expect(safeNextPath('/login')).toBeNull();
    expect(safeNextPath('/login?next=%2Fmarkets')).toBeNull();
  });


  it('refuses what is not a path at all — nothing, an empty string, a number, an object', () => {
    for (const value of [null, undefined, '', 42, { path: '/markets' }]) {
      expect(safeNextPath(value)).toBeNull();
    }
  });


  it('faces paths a browser and the router read differently from a plain prefix check — the premise of the tests below', () => {
    // a backslash, a tab or a newline after the first slash
    // turns the path into another host
    expect(new URL('/\\evil.example', TEST_ORIGIN).host).toBe('evil.example');
    expect(new URL('/\t/evil.example', TEST_ORIGIN).host).toBe('evil.example');
    expect(new URL('/\n/evil.example', TEST_ORIGIN).host).toBe('evil.example');
    // the router serves the login page for a trailing slash
    // and for capitals; a hash is not part of the path at all
    expect(matchPath('/login', '/login/')).not.toBeNull();
    expect(matchPath('/login', '/LOGIN')).not.toBeNull();
    expect(new URL('/login#top', TEST_ORIGIN).pathname).toBe('/login');
  });


  it('refuses a path a browser reads as another host — a backslash after the first slash', () => {
    expect(safeNextPath('/\\evil.example')).toBeNull();
    expect(safeNextPath('/\\/evil.example')).toBeNull();
  });


  it('refuses a path whose tab or newline the browser drops into "//"', () => {
    expect(safeNextPath('/\t/evil.example')).toBeNull();
    expect(safeNextPath('/\n/evil.example')).toBeNull();
  });


  it('refuses the login page however it is written — a trailing slash, a hash, capitals', () => {
    for (const value of ['/login/', '/login#top', '/LOGIN']) {
      expect(safeNextPath(value), value).toBeNull();
    }
  });
});







// -----------------------------------------------------------
// loginPath
// -----------------------------------------------------------
//
// The login page's address, remembering the page worth
// returning to.
// -----------------------------------------------------------

describe('loginPath', () => {

  it('remembers a page, query and all, in ?next=', () => {
    expect(loginPath('/markets?q=euroleague&category=sports')).toBe('/login?next=%2Fmarkets%3Fq%3Deuroleague%26category%3Dsports');
    expect(loginPath(`/wallets/${f.WALLET_SHARP}`)).toBe(`/login?next=%2Fwallets%2F${f.WALLET_SHARP}`);
  });


  it('is the bare /login for the home page, for nothing and for anything unsafe', () => {
    for (const value of ['/', undefined, null, '', '//evil.example', '/login', '/login?next=%2Fsystem']) {
      expect(loginPath(value), String(value)).toBe('/login');
    }
  });
});







// -----------------------------------------------------------
// redirectToLogin
// -----------------------------------------------------------
//
// The 401 reaction of every GET and POST — a hard navigation
// the location double records.
// -----------------------------------------------------------

describe('redirectToLogin', () => {

  it('navigates hard to /login, remembering the page and its query', () => {
    const location = installLocationDouble('/markets?q=euroleague&status=open');
    redirectToLogin();
    expect(location.navigations).toEqual(['/login?next=%2Fmarkets%3Fq%3Deuroleague%26status%3Dopen']);
  });


  it('from the home page, it is the bare /login', () => {
    const location = installLocationDouble('/');
    redirectToLogin();
    expect(location.navigations).toEqual(['/login']);
  });
});







// -----------------------------------------------------------
// apiPost
// -----------------------------------------------------------
//
// The control actions' POST, against the backend double.
// -----------------------------------------------------------

describe('apiPost', () => {

  it('POSTs the JSON body to the route under the API prefix and resolves with the answer', async () => {
    const calls = given.capture('post', '/control/compression', f.compressionState(false));

    const data = await apiPost('/control/compression', { enabled: false });

    expect(data).toEqual(f.compressionState(false));
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe(`${TEST_ORIGIN}/django/api/control/compression`);
    expect(calls[0].body).toEqual({ enabled: false });
  });


  it('sends an empty object when the caller gives no body — the control routes refuse anything else', async () => {
    const calls = given.capture('post', '/control/reconcile', f.runQueued());

    expect(await apiPost('/control/reconcile')).toEqual(f.runQueued());
    expect(calls[0].body).toEqual({});
  });


  it('rejects with the axios error on a failure — its status and the backend\'s sentence on it — and stays on the page', async () => {
    const location = installLocationDouble('/system');
    given.error('post', '/control/compression', 'enabled must be true or false');

    const error = await apiPost('/control/compression', { enabled: 'yes' }).catch((e) => e);

    expect(error).toBeInstanceOf(AxiosError);
    expect(error.response.status).toBe(400);
    expect(errorText(error)).toBe('Bad request');
    expect(errorDetail(error)).toBe('enabled must be true or false');
    expect(location.navigations).toEqual([]);
  });


  it('a 401 restarts the page at /login, remembering it — and still rejects', async () => {
    const location = installLocationDouble('/system');
    given.unauthorized('post', '/control/reconcile');

    const error = await apiPost('/control/reconcile').catch((e) => e);

    expect(error.response.status).toBe(401);
    expect(location.navigations).toEqual(['/login?next=%2Fsystem']);
  });


  it('a dropped connection rejects with no response — the network sentence', async () => {
    given.networkError('post', '/control/reconcile');

    const error = await apiPost('/control/reconcile').catch((e) => e);

    expect(error.response).toBeUndefined();
    expect(errorText(error)).toBe(NETWORK);
  });
});







// -----------------------------------------------------------
// errorText
// -----------------------------------------------------------
//
// The summary of a failure — the status decides,
// the body never does.
// -----------------------------------------------------------

describe('errorText', () => {

  it.each(STATUS_SUMMARIES)('%i reads "%s"', (status, summary) => {
    expect(errorText(answered(status, apiError('whatever the backend said')))).toBe(summary);
  });


  it('names the bare code of a status it has no sentence for', () => {
    expect(errorText(answered(418, apiError('teapot')))).toBe('Error (HTTP 418)');
    expect(errorText(answered(501, null))).toBe('Error (HTTP 501)');
  });


  it('says the server could not be reached when nothing answered at all', () => {
    expect(errorText(unanswered())).toBe(NETWORK);
  });


  it('says the answer was empty for a successful status a hook rejected for having nothing in it', () => {
    expect(errorText(answered(200, null))).toBe('The server answered without data');
    expect(errorText(answered(204, ''))).toBe('The server answered without data');
  });


  it('is empty when there is no failure', () => {
    expect(errorText(null)).toBe('');
    expect(errorText(undefined)).toBe('');
  });


  it('agrees with the summaries the contract matrix expects of every page', () => {
    expect(errorText(answered(500))).toBe(SAYS.server);
    expect(errorText(answered(400))).toBe(SAYS.badRequest);
    expect(errorText(answered(404))).toBe(SAYS.notFound);
    expect(errorText(answered(503))).toBe(SAYS.timeout);
    expect(errorText(answered(502))).toBe(SAYS.unreachable);
    expect(errorText(unanswered())).toBe(SAYS.network);
  });


  it('reads a real failed request the same way — the API\'s error, the proxy\'s HTML page, a dropped connection', async () => {
    const fail = () => axios.get(apiUrl('/edges')).catch((e) => e);

    given.error('get', '/edges', 'internal server error', 500);
    const server = await fail();
    expect([errorText(server), errorDetail(server)]).toEqual(['Server error', 'internal server error']);

    given.html('get', '/edges');
    const proxy = await fail();
    expect([errorText(proxy), errorDetail(proxy)]).toEqual(['The server is unreachable right now', null]);

    given.networkError('get', '/edges');
    const dropped = await fail();
    expect([errorText(dropped), errorDetail(dropped)]).toEqual([NETWORK, null]);
  });
});







// -----------------------------------------------------------
// errorDetail
// -----------------------------------------------------------
//
// The backend's own English sentence, shown under the summary
// — or nothing.
// -----------------------------------------------------------

describe('errorDetail', () => {

  it('is the backend\'s own sentence — it names the exact parameter', () => {
    expect(errorDetail(answered(400, apiError('limit must be between 1 and 200')))).toBe('limit must be between 1 and 200');
    expect(errorDetail(answered(503, apiError('the query took too long — narrow the time window or the filters'))))
      .toBe('the query took too long — narrow the time window or the filters');
  });


  it('is null when the answer carries no sentence — an HTML page, no body, an empty or non-text error, another field', () => {
    for (const body of ['<html><body><h1>502 Bad Gateway</h1></body></html>', '', null, { error: '' }, { error: 42 }, { message: 'nope' }]) {
      expect(errorDetail(answered(502, body)), JSON.stringify(body)).toBeNull();
    }
  });


  it('is null without an answer, and without a failure', () => {
    expect(errorDetail(unanswered())).toBeNull();
    expect(errorDetail(null)).toBeNull();
    expect(errorDetail(undefined)).toBeNull();
  });
});







// -----------------------------------------------------------
// normalizeHex
// -----------------------------------------------------------
//
// A pasted identifier made comparable: checksum capitals and
// stray whitespace gone.
// -----------------------------------------------------------

describe('normalizeHex', () => {

  it('trims and lowercases a pasted checksum address', () => {
    expect(normalizeHex(`  0x${'5A'.repeat(20)}\n`)).toBe(f.WALLET_SHARP);
  });


  it('turns nothing into an empty string and anything else into its text', () => {
    expect(normalizeHex(null)).toBe('');
    expect(normalizeHex(undefined)).toBe('');
    expect(normalizeHex(42)).toBe('42');
  });
});







// -----------------------------------------------------------
// isAddress
// -----------------------------------------------------------
//
// The wallet search and the wallet page's route check: 0x and
// 40 hex digits, in any case, nothing else.
// -----------------------------------------------------------

describe('isAddress', () => {

  it('accepts a wallet address in any case, padded with spaces', () => {
    expect(isAddress(f.WALLET_SHARP)).toBe(true);
    expect(isAddress(f.WALLET_MAKER.toUpperCase())).toBe(true);
    expect(isAddress(` ${f.WALLET_CASUAL} `)).toBe(true);
  });


  it('refuses a wrong length, a missing prefix, a non-hex digit, a condition id and nothing', () => {
    for (const value of [f.WALLET_SHARP.slice(0, -1), `${f.WALLET_SHARP}a`, f.WALLET_SHARP.slice(2), `0x${'g'.repeat(40)}`, f.MARKET_OPEN, '', null, undefined]) {
      expect(isAddress(value), String(value)).toBe(false);
    }
  });
});







// -----------------------------------------------------------
// isConditionId
// -----------------------------------------------------------
//
// The market search and the market page's route check: 0x
// and 64 hex digits, in any case, nothing else.
// -----------------------------------------------------------

describe('isConditionId', () => {

  it('accepts a market condition id in any case, padded with spaces', () => {
    expect(isConditionId(f.MARKET_OPEN)).toBe(true);
    expect(isConditionId(f.MARKET_RESOLVED.toUpperCase())).toBe(true);
    expect(isConditionId(`\t${f.MARKET_UPDOWN} `)).toBe(true);
  });


  it('refuses a wrong length, a missing prefix, a non-hex digit, an address and nothing', () => {
    for (const value of [f.MARKET_OPEN.slice(0, -1), `${f.MARKET_OPEN}a`, f.MARKET_OPEN.slice(2), `0x${'z'.repeat(64)}`, f.WALLET_SHARP, '', null, undefined]) {
      expect(isConditionId(value), String(value)).toBe(false);
    }
  });
});
