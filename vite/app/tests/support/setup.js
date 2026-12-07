// -----------------------------------------------------------
//  [*] Test support — the vitest setup file
//
//  Runs before every test file (test.setupFiles in
//  vite.config.js):
//
//    - jest-dom matchers (toBeInTheDocument, toBeDisabled, …)
//    - the browser APIs jsdom lacks that MUI, the DataGrid,
//      the chart libraries and the app's own components touch:
//      ResizeObserver, IntersectionObserver, matchMedia,
//      pointer capture, scrollIntoView / scrollTo,
//      createObjectURL, canvas contexts
//    - the msw backend double (backend/server.js): started
//      once per file, handlers reset after every test, and a
//      request that no handler answers FAILS the test — a page
//      calling an endpoint the double does not know is exactly
//      the kind of drift this suite exists to catch
//    - a clean slate per test: DOM, URL (back to "/"), title,
//      media queries, localStorage, timers and a frozen clock,
//      stubbed globals (the location double) and environment
//      variables (a test's TZ), mocks
//    - a console guard: React's own bug reports (a missing
//      key, a state update on another component while
//      rendering, an unknown DOM prop, a hook-order change)
//      fail the test that caused them; act() warnings are
//      printed but tolerated (an answer landing after the last
//      assertion is not a defect)
//    - React's per-element owner stacks off (see below) — a
//      sixth of every render's time, for debugging detail no
//      test reads
//
//  Nothing here reaches a real backend, browser or the
//  network — the whole suite is self-contained to vite/app.
// -----------------------------------------------------------

import '@testing-library/jest-dom/vitest';
import * as React from 'react';
import { afterAll, afterEach, beforeAll, beforeEach, vi } from 'vitest';
import { cleanup, configure } from '@testing-library/react';
import { server, unhandledRequests } from './backend/server';
import { resetQueuedRuns } from './backend/handlers';
import { FIXTURE_NOW } from './backend/fixtures';


// Messages console.error may carry that mean the code under
// test has a bug (not a test-timing artefact)
const FATAL_CONSOLE_PATTERNS = [
  /unique "key" prop/,
  /Cannot update a component .* while rendering a different component/,
  /Maximum update depth exceeded/,
  /React does not recognize the .* prop on a DOM element/,
  /Invalid DOM property/,
  /Rendered more hooks than during the previous render/,
  /Rendered fewer hooks than expected/,
  /Invalid hook call/,
  /Objects are not valid as a React child/,
];







// -----------------------------------------------------------
// Browser API polyfills
// -----------------------------------------------------------
//
// Installed once per file, before any component code runs.
// Each stub is the smallest thing that keeps the library that
// needs it from throwing; tests that care about the real
// behaviour (a media query, a resize, a scroll position)
// override per test.
//
// Used by:
//   - every rendered component, implicitly
// -----------------------------------------------------------

class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}

class IntersectionObserverStub {
  constructor() { this.root = null; this.rootMargin = ''; this.thresholds = []; }
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() { return []; }
}

// matchMedia: every query reports "does not match" unless a
// test sets one (see mediaQueryMatches) — reset before every
// test
const matchingQueries = new Set();

export function mediaQueryMatches(query, matches = true) {
  if (matches) matchingQueries.add(query); else matchingQueries.delete(query);
}

function matchMediaStub(query) {
  return {
    matches: matchingQueries.has(query),
    media: query,
    onchange: null,
    addListener() {},
    removeListener() {},
    addEventListener() {},
    removeEventListener() {},
    dispatchEvent() { return false; },
  };
}

// findBy*/waitFor give up after 1 s by default — too little
// for a full page (the session check + a page's queries + MUI
// and the DataGrid) on a loaded machine; nothing in the suite
// is meant to be timing-sensitive at that scale
configure({ asyncUtilTimeout: 5000 });

beforeAll(() => {
  globalThis.ResizeObserver ??= ResizeObserverStub;
  globalThis.IntersectionObserver ??= IntersectionObserverStub;
  window.matchMedia = matchMediaStub;
  window.scrollTo = () => {};
  Element.prototype.scrollIntoView ??= function () {};
  Element.prototype.scrollTo ??= function () {};
  Element.prototype.setPointerCapture ??= function () {};
  Element.prototype.releasePointerCapture ??= function () {};
  Element.prototype.hasPointerCapture ??= function () { return false; };
  URL.createObjectURL = () => 'blob:test';
  URL.revokeObjectURL = () => {};
  // The candle chart (lightweight-charts) probes a 2D context;
  // jsdom would log "not implemented" — an inert context is
  // enough
  HTMLCanvasElement.prototype.getContext = () => null;
});







// -----------------------------------------------------------
// holdOwnerStacksAtLimit
// -----------------------------------------------------------
//
// React's development build captures a stack trace and a
// console task for every element it creates — the "owner
// stack" its DevTools and warnings point at — but only for
// the first 10,000 elements a second: past that it falls back
// to one shared placeholder, so large renders stay fast. The
// suite renders whole pages hundreds of times, and the
// capture alone took about a sixth of the run. Holding the
// counter React checks at its limit makes the fallback
// permanent: the warnings keep their messages and the
// component that owns the element (the console guard below
// reads those), only the stack trace attached to them gets
// generic. Should a React release rename the counter, this
// does nothing and the suite is merely slower again.
//
// Used by:
//   - every rendering test, implicitly
// -----------------------------------------------------------

function holdOwnerStacksAtLimit() {
  const internals = React.__CLIENT_INTERNALS_DO_NOT_USE_OR_WARN_USERS_THEY_CANNOT_UPGRADE;
  if (!internals || !('recentlyCreatedOwnerStacks' in internals)) return;
  Object.defineProperty(internals, 'recentlyCreatedOwnerStacks', { get: () => 10000, set: () => {}, configurable: true });
}

holdOwnerStacksAtLimit();







// -----------------------------------------------------------
// freezeClock
// -----------------------------------------------------------
//
// Stops Date at FIXTURE_NOW (or the moment given) for the rest
// of the test — only Date: timers, requestAnimationFrame and
// performance keep running, so waitFor and the app's polling
// work as usual. Pages that show ages, countdowns or staleness
// read the clock; a test asserting one of those freezes it
// where the fixtures are timed. Undone by the vi.useRealTimers
// of the per-test slate.
//
// Used by:
//   - page and component tests that assert a time-relative text
// -----------------------------------------------------------

export function freezeClock(now = FIXTURE_NOW) {
  vi.useFakeTimers({ now, toFake: ['Date'] });
}







// -----------------------------------------------------------
// Backend double lifecycle
// -----------------------------------------------------------
//
// One msw server per test file: the default handlers (the
// happy path for every endpoint the SPA calls) come back after
// each test, so a test only ever declares the deviation it is
// about. A request no handler matched is recorded by
// backend/server.js and fails the test in afterEach — unless
// the test declared it expects one (allowUnhandledRequests).
//
// Used by:
//   - every test, implicitly
// -----------------------------------------------------------

let unhandledAllowed = false;

export function allowUnhandledRequests() {
  unhandledAllowed = true;
}

// A test that deliberately provokes one of the FATAL console
// messages declares the pattern(s) it expects — those lines
// are then not counted against it
const allowedConsoleErrors = [];

export function allowConsoleErrors(...patterns) {
  allowedConsoleErrors.push(...patterns);
}

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'bypass' });
});

afterAll(() => {
  server.close();
});







// -----------------------------------------------------------
// Per-test slate
// -----------------------------------------------------------
//
// Before: the URL back at "/", an empty title, no media query
// matching, the console guard armed. After: React trees
// unmounted, handlers and the double's queued run reset,
// storage wiped, real timers and
// clock, stubbed globals, environment variables and mocks
// undone — then the unhandled-request and console verdicts,
// which come last so the cleanup has happened even when they
// fail the test.
//
// Used by:
//   - every test, implicitly
// -----------------------------------------------------------

const consoleErrors = [];
let originalConsoleError;

beforeEach(() => {
  window.history.replaceState(null, '', '/');
  document.title = '';
  matchingQueries.clear();
  unhandledAllowed = false;
  unhandledRequests.length = 0;
  consoleErrors.length = 0;
  allowedConsoleErrors.length = 0;
  originalConsoleError = console.error;
  console.error = (...args) => {
    consoleErrors.push(args.map((a) => (a instanceof Error ? a.message : String(a))).join(' '));
    originalConsoleError(...args);
  };
});

afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetQueuedRuns();
  localStorage.clear();
  sessionStorage.clear();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  console.error = originalConsoleError;

  if (unhandledRequests.length && !unhandledAllowed) {
    const list = unhandledRequests.map((r) => `${r.method} ${r.url}`).join('\n  ');
    throw new Error(`request(s) the backend double has no handler for — add one in tests/support/backend/handlers.js or answer it in the test:\n  ${list}`);
  }

  const fatal = consoleErrors.filter((msg) =>
    FATAL_CONSOLE_PATTERNS.some((re) => re.test(msg)) && !allowedConsoleErrors.some((re) => re.test(msg)));
  if (fatal.length) {
    throw new Error(`console.error reported a defect during this test:\n  ${fatal.join('\n  ')}`);
  }
});
