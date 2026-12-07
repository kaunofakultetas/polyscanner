// -----------------------------------------------------------
//  [*] Tests — structural rules of the SPA
//
//  Rules about the code base as a whole rather than one
//  component, read from the source text:
//
//    - every API call in src/ — the routes built with apiUrl
//      (every GET), the apiPost routes, the axios calls on
//      API_BASE (the session) and the paths of the control
//      actions the system page's panels hand to onAction —
//      has a default handler in the test double; every one
//      lives under /django/api; axios is only ever handed such
//      a route (or the hooks' own endpoint argument); nothing
//      else talks to the network
//    - the route table: every page App.jsx imports is routed
//      once, every route but /login sits behind the session
//      guard, the catch-all is the not-found page, every
//      signed-in page draws the admin layout (directly or
//      through the edges frame), every page titles the browser
//      tab
//    - index.html: English, titled like the site
//    - the SPA remembers one thing, the sidebar's state, in
//      localStorage — no other storage, cookie or cache
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { defaultHandlers } from '../support/backend/handlers';
import { appRoutes, pageImports, readSource, sourceFiles, withoutComments } from '../support/shell/source';


// The code of every source file, comments blanked out
const CODE = sourceFiles().map(({ file, code }) => ({ file, code: withoutComments(code) }));

// The routes every signed-in page lives under, in App.jsx's
// order — the rules below pin the table to it
const ROUTES = [
  '/login', '/', '/markets', '/markets/:conditionId', '/wallets/:address', '/leaderboard',
  '/edges', '/edges/calibration', '/edges/crypto-updown', '/edges/crypto-updown/window/:conditionId',
  '/edges/crypto-updown/langas/:conditionId',
  '/edges/smart-money', '/edges/signals', '/edges/traders', '/system', '*',
];







// -----------------------------------------------------------
// callArguments
// -----------------------------------------------------------
//
// The argument list of the call whose "(" sits at `open`, as
// top-level arguments — strings, templates and nested
// brackets respected.
//
// Used by:
//   - apiCalls, axiosArguments (below)
// -----------------------------------------------------------

function callArguments(code, open) {

  const args = [];
  let depth = 0;
  let quote = null;
  let start = open + 1;

  for (let i = open; i < code.length; i += 1) {
    const c = code[i];
    if (quote) {
      if (c === '\\') i += 1;
      else if (c === quote) quote = null;
      continue;
    }
    if (c === '"' || c === "'" || c === '`') quote = c;
    else if ('([{'.includes(c)) depth += 1;
    else if (')]}'.includes(c)) {
      depth -= 1;
      if (depth === 0) {
        args.push(code.slice(start, i).trim());
        return args.filter(Boolean);
      }
    } else if (c === ',' && depth === 1) {
      args.push(code.slice(start, i).trim());
      start = i + 1;
    }
  }
  throw new Error(`unclosed call at ${open}`);
}







// -----------------------------------------------------------
// routeOf
// -----------------------------------------------------------
//
// A literal or template route as the API names it: template
// expressions become ":param" and the query string is
// dropped. Anything that is not a literal yields null.
//
// Used by:
//   - apiCalls (below)
// -----------------------------------------------------------

function routeOf(argument) {
  const literal = argument.match(/^(?:"([^"]*)"|'([^']*)'|`([^`]*)`)$/);
  if (!literal) return null;
  const raw = literal[1] ?? literal[2] ?? literal[3];
  return raw.replace(/\$\{[^}]*\}/g, ':param').split('?')[0];
}







// -----------------------------------------------------------
// apiCalls
// -----------------------------------------------------------
//
// Every API call in src/, each with its file, its method and
// its route under /django/api: the first argument of every
// apiUrl call (a GET — the hooks fetch what it builds), of
// every apiPost call (a POST), the API_BASE routes the
// session code hands to axios, and the `path` of every
// control action the system page runs through
// useControlAction (a POST). A call whose route is not a
// literal is kept with its expression instead.
//
// Used by:
//   - the backend-call rules (below)
// -----------------------------------------------------------

function apiCalls() {

  const calls = [];

  for (const { file, code } of CODE) {

    // (the helpers' own definitions in src/utils/api.js are
    // not calls)
    for (const match of code.matchAll(/(?<!function )\b(apiUrl|apiPost)\(/g)) {
      const [first = ''] = callArguments(code, match.index + match[0].length - 1);
      const route = routeOf(first);
      calls.push({ file, method: match[1] === 'apiPost' ? 'POST' : 'GET', ...(route ? { route } : { expression: first }) });
    }

    // (apiPost's own request — API_BASE plus the route it was
    // handed — is the plumbing of every apiPost call above)
    for (const match of code.matchAll(/\baxios\.(get|post)\(\s*`\$\{API_BASE\}([^`]*)`/g)) {
      if (match[2] === '${path}') continue;
      calls.push({ file, method: match[1].toUpperCase(), route: match[2].replace(/\$\{[^}]*\}/g, ':param') });
    }

    // The system page's panels hand each action to the page's
    // useControlAction runner through their onAction prop
    if (/\bonAction\(\{/.test(code)) {
      for (const match of code.matchAll(/\bpath:\s*(`[^`]*`|'[^']*')/g)) {
        calls.push({ file, method: 'POST', route: routeOf(match[1]) });
      }
    }
  }

  return calls;
}

// A handler's path (absolute, msw params) against a call's
// route: segment-wise, a ":param" on either side matching
// anything
const handlerMatches = (handler, method, route) => {
  if (handler.info.method.toUpperCase() !== method) return false;
  const handlerPath = String(handler.info.path).replace(/^http:\/\/localhost:3000\/django\/api/, '');
  const hs = handlerPath.split('/');
  const cs = route.split('/');
  if (hs.length !== cs.length) return false;
  return hs.every((segment, i) => segment.startsWith(':') || cs[i].startsWith(':') || segment === cs[i]);
};







// -----------------------------------------------------------
// axiosArguments
// -----------------------------------------------------------
//
// The first argument of every axios call in src/, with its
// file — what axios is handed to request.
//
// Used by:
//   - the backend-call rules (below)
// -----------------------------------------------------------

function axiosArguments() {
  return CODE.flatMap(({ file, code }) => [...code.matchAll(/\baxios\.(get|post|put|patch|delete)\(/g)].map((match) => {
    const [first = ''] = callArguments(code, match.index + match[0].length - 1);
    return { file, first };
  }));
}







// -----------------------------------------------------------
// appRedirects
// -----------------------------------------------------------
//
// The names of the components App.jsx defines itself, its
// route table and the root aside — the redirects that keep an
// old path working (the window page's /langas/ path).
//
// Used by:
//   - the route-table rules (below)
// -----------------------------------------------------------

function appRedirects() {
  const app = withoutComments(readSource('src/App.jsx'));
  return [...app.matchAll(/^function (\w+)\(/gm)].map(([, name]) => name).filter((name) => name !== 'AppRoutes');
}







// -----------------------------------------------------------
// The backend calls
// -----------------------------------------------------------

describe('structural rules — the backend calls', () => {

  const calls = apiCalls();


  it('finds the SPA\'s calls — every page\'s, the navbar\'s, the session\'s and the control actions\'', () => {
    expect(calls.length).toBeGreaterThanOrEqual(30);
    const files = new Set(calls.map((call) => call.file));
    for (const file of [
      'src/auth/AuthProvider.jsx', 'src/components/Navbar/Navbar.jsx', 'src/systemPages/PublicPages/Login/Login.jsx',
      'src/systemPages/AdminPages/Markets/Markets.jsx', 'src/hooks/useResultTable.js', 'src/systemPages/AdminPages/System/JobsPanel/JobsPanel.jsx',
    ]) {
      expect(files, file).toContain(file);
    }
    // a template route, a control action's path and a session call
    expect(calls).toContainEqual({ file: 'src/hooks/useResultTable.js', method: 'GET', route: '/edges/:param/results/:param' });
    expect(calls).toContainEqual({ file: 'src/systemPages/AdminPages/System/MaintenancePanel/MaintenancePanel.jsx', method: 'POST', route: '/control/reconcile' });
    expect(calls).toContainEqual({ file: 'src/auth/AuthProvider.jsx', method: 'GET', route: '/auth/me' });
  });


  it('every API call in src/ has a default handler in the test double', () => {
    const unhandled = calls
      .filter((call) => call.route && !defaultHandlers.some((handler) => handlerMatches(handler, call.method, call.route)))
      .map((call) => `${call.method} ${call.route} (${call.file})`);
    expect(unhandled).toEqual([]);
  });


  it('every route is a literal under /django/api — the only computed one is apiPost\'s, the control actions\' path', () => {
    expect(readSource('src/utils/api.js')).toMatch(/export const API_BASE = '\/django\/api';/);
    const computed = calls.filter((call) => call.expression).map(({ file, method, expression }) => `${method} ${expression} (${file})`);
    expect(computed).toEqual(['POST action.path (src/systemPages/AdminPages/System/useControlAction.js)']);
    const elsewhere = calls.filter((call) => call.route && !call.route.startsWith('/')).map((call) => `${call.route} (${call.file})`);
    expect(elsewhere).toEqual([]);
  });


  it('axios is only handed an API route — an apiUrl, an API_BASE route, or the hooks\' own endpoint argument', () => {
    const offenders = axiosArguments()
      .filter(({ first }) => !(/^apiUrl\(/.test(first) || /^`\$\{API_BASE\}/.test(first) || first === 'endpoint' || /^withParams\(endpoint,/.test(first)))
      .map(({ file, first }) => `${first} (${file})`);
    expect(offenders).toEqual([]);
  });


  it('nothing else talks to the network — no fetch, XMLHttpRequest, WebSocket, EventSource, beacon or bare axios call', () => {
    const offenders = CODE.filter(({ code }) => (
      /(?<![\w.$])fetch\(|\bnew\s+(XMLHttpRequest|WebSocket|EventSource)\b|\bsendBeacon\(|\baxios\(|\baxios\.(create|request)\(/.test(code)
    )).map(({ file }) => file);
    expect(offenders).toEqual([]);
  });
});







// -----------------------------------------------------------
// The route table
// -----------------------------------------------------------

describe('structural rules — the route table', () => {

  const routes = appRoutes();


  it('reads App.jsx\'s routes', () => {
    expect(routes.map((route) => route.path)).toEqual(ROUTES);
    expect(routes.find((route) => route.path === '*').element).toBe('NotFoundPage');
  });


  it('puts every route but the login page behind the session guard', () => {
    expect(routes.filter((route) => !route.secured).map((route) => route.path)).toEqual(['/login']);
  });


  it('imports every page module once, and routes every one it imports', () => {
    const imports = pageImports();
    expect(new Set(imports.map((entry) => entry.name)).size).toBe(imports.length);
    const routed = routes.map((route) => route.element);
    for (const { name } of imports) expect(routed, name).toContain(name);
    for (const element of routed) expect([...imports.map((entry) => entry.name), ...appRedirects()], element).toContain(element);
    expect(new Set(routed).size).toBe(routed.length);
  });


  it('routes App.jsx\'s own components only as redirects — each renders nothing but a replacing <Navigate>', () => {
    const app = withoutComments(readSource('src/App.jsx'));
    for (const name of appRedirects()) {
      const body = app.slice(app.indexOf(`function ${name}(`)).split(/\n}\n/)[0];
      expect(body, name).toMatch(/return <Navigate\b[^>]*\sreplace\s*\/>;\s*$/);
    }
  });


  it('every page module default-exports its component', () => {
    for (const { module } of pageImports()) {
      expect(readSource(`src/systemPages/${module}.jsx`), module).toMatch(/^export default function \w+\(/m);
    }
  });


  it('every signed-in page draws the admin layout — itself, or through the edges frame', () => {
    for (const { module } of pageImports().filter((entry) => entry.module.startsWith('AdminPages/'))) {
      const code = readSource(`src/systemPages/${module}.jsx`);
      expect(/<AdminPageLayout\b|<EdgePage\b/.test(code), module).toBe(true);
    }
    expect(readSource('src/systemPages/AdminPages/Edges/EdgePage/EdgePage.jsx')).toMatch(/<AdminPageLayout\b/);
  });


  it('every page titles the browser tab — through its PageTitle, the edges frame, or the title hook', () => {
    for (const { module } of pageImports()) {
      const code = readSource(`src/systemPages/${module}.jsx`);
      expect(/<PageTitle\b|<EdgePage\b|useDocumentTitle\(/.test(code), module).toBe(true);
    }
    expect(readSource('src/components/Other/PageTitle/PageTitle.jsx')).toMatch(/useDocumentTitle\(/);
  });


  it('every redirect of the guard replaces the history entry', () => {
    const app = withoutComments(readSource('src/App.jsx'));
    const navigates = [...app.matchAll(/<Navigate\b[^>]*\/>/g)].map(([tag]) => tag);
    expect(navigates.length).toBeGreaterThan(0);
    for (const tag of navigates) expect(tag, tag).toMatch(/\sreplace(\s|\/)/);
  });
});







// -----------------------------------------------------------
// index.html
// -----------------------------------------------------------

describe('structural rules — index.html', () => {

  it('declares the page English and titles it Polyscanner — the suffix of every page title', () => {
    const html = readSource('index.html');
    expect(html).toMatch(/<html lang="en">/);
    expect(html.match(/<title>([^<]*)<\/title>/)?.[1]).toBe('Polyscanner');
    expect(readSource('src/hooks/useDocumentTitle.js')).toMatch(/`\$\{title\} · Polyscanner`/);
  });
});







// -----------------------------------------------------------
// What the SPA remembers
// -----------------------------------------------------------

describe('structural rules — what the SPA remembers', () => {

  it('persists only through localStorage — no sessionStorage, cookie, IndexedDB or Cache API', () => {
    const offenders = CODE.filter(({ code }) => /\bsessionStorage\b|document\.cookie|\bindexedDB\b|\bcaches\./.test(code)).map(({ file }) => file);
    expect(offenders).toEqual([]);
  });


  it('writes one key — whether the sidebar is open', () => {
    const keys = CODE.flatMap(({ code }) => [...code.matchAll(/\blocalStorage\.setItem\(\s*'([^']*)'/g)].map((m) => m[1]));
    const writes = CODE.flatMap(({ code }) => [...code.matchAll(/\blocalStorage\.setItem\(/g)]);
    expect(keys).toEqual(['sidebarOpen']);
    expect(writes).toHaveLength(keys.length);
  });
});
