// -----------------------------------------------------------
//  [*] Test support — the live up/down window page
//  (/edges/crypto-updown/window/:conditionId)
//
//  The page reads one endpoint, GET /updown/windows/{id}, and
//  draws everything from it — heading, tiles, two charts and
//  the details — so its tests vary that one answer: the
//  fixtures' BTC five-minute window (open, three minutes
//  left at FIXTURE_NOW) edited into the window a test is
//  about. These helpers mount the page on its route the way
//  App's guard does, build those variations from fresh
//  copies, read the details list, and read what the two
//  charts were handed (the tests that spy on the chart
//  component).
//
//  Split into:
//
//    WINDOW_PATH    — the route pattern
//    AFTER_END      — a moment after the window's end
//    renderWindow   — the page as the guard renders it
//    windowLoaded   — waits for the window to be drawn
//    windowWith     — the window answer with edits applied
//    resolvedAs     — the outcome of a resolved window
//    detail         — one line of "Window details"
//    chartOf        — the props the last render handed a
//                     chart
//
//  Used by:
//    - tests/pages/updown-window/*.test.jsx
// -----------------------------------------------------------

import { screen } from '@testing-library/react';
import { vi } from 'vitest';
import { renderPage } from '../render';
import * as f from '../backend/fixtures';
import LineChart from '@/components/Charts/LineChart/LineChart';
import UpdownWindow from '@/systemPages/AdminPages/Edges/UpdownWindow/UpdownWindow';


// The page's route pattern in App.jsx
export const WINDOW_PATH = '/edges/crypto-updown/window/:conditionId';

// Ten minutes after FIXTURE_NOW — the fixtures' window ended
// three minutes after it
export const AFTER_END = f.FIXTURE_NOW + 10 * 60 * 1000;







// -----------------------------------------------------------
// renderWindow
// -----------------------------------------------------------
//
// The page inside the production frame, on the route of the
// condition id given (the fixtures' up/down window unless the
// test names another — any text, a malformed one included),
// with the session App's guard hands it.
//
// Used by:
//   - every window page test
// -----------------------------------------------------------

export function renderWindow(conditionId = f.MARKET_UPDOWN) {
  return renderPage(<UpdownWindow authData={f.me()} />, { route: `/edges/crypto-updown/window/${conditionId}`, path: WINDOW_PATH });
}







// -----------------------------------------------------------
// windowLoaded
// -----------------------------------------------------------
//
// Resolves once a window has been drawn — its details panel
// is the last thing the page lays out.
//
// Used by:
//   - every window page test that reads the drawn page
// -----------------------------------------------------------

export function windowLoaded() {
  return screen.findByRole('heading', { level: 2, name: 'Window details' });
}







// -----------------------------------------------------------
// windowWith
// -----------------------------------------------------------
//
// A fresh copy of the fixtures' window answer with `edit`
// applied — an ambiguous start, a stale price, a resolved
// outcome, a window that cannot be priced …
//
// Used by:
//   - the window page tests
// -----------------------------------------------------------

export function windowWith(edit) {
  const body = f.updownWindow();
  edit(body);
  return body;
}







// -----------------------------------------------------------
// resolvedAs
// -----------------------------------------------------------
//
// The outcome block of a window the chain resolved: Up or
// Down, resolved a minute after the fixtures' window ended,
// with the Binance proxy's own verdict and move (Up and
// 5.34 bp unless told otherwise) and whether the two agree —
// null when the proxy has no verdict.
//
// Used by:
//   - the outcome and polling tests
// -----------------------------------------------------------

export function resolvedAs(up, { proxyUp = true, moveBp = 5.34 } = {}) {
  return {
    resolved: true, winning_index: up ? 0 : 1, up, resolved_at: f.at(240),
    proxy_up: proxyUp, proxy_move_bp: proxyUp === null ? null : moveBp, agrees: proxyUp === null ? null : up === proxyUp,
  };
}







// -----------------------------------------------------------
// detail
// -----------------------------------------------------------
//
// The text of one line of the "Window details" list — the dd
// beside the dt that carries the label.
//
// Used by:
//   - the details tests
// -----------------------------------------------------------

export function detail(label) {
  return screen.getByText(label, { selector: 'dt' }).nextElementSibling.textContent;
}







// -----------------------------------------------------------
// chartOf
// -----------------------------------------------------------
//
// The props the latest render handed one of the page's two
// line charts — the probability chart is the one whose first
// series is fv_cal, the Binance chart the one plotting s. A
// chart's series data is how it shows, and jsdom draws no
// SVG to read it from, so the tests that use this wrap the
// chart component in a spy (vi.mock with the real component
// kept as the implementation).
//
// Used by:
//   - tests/pages/updown-window/charts.test.jsx
// -----------------------------------------------------------

export function chartOf(firstSeries) {
  const calls = vi.mocked(LineChart).mock.calls.filter(([props]) => props.series[0].key === firstSeries);
  if (!calls.length) throw new Error(`no chart plotting ${firstSeries} was rendered`);
  return calls.at(-1)[0];
}
