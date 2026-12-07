// -----------------------------------------------------------
//  [*] Test support (system and up/down window pages) — how
//  their parts read on screen
//
//  The two pages build their numbers out of the shared
//  widgets — the KPI tile, the white panel with its h2 title,
//  the label / value line — none of which carries a role or a
//  name of its own. These helpers find such a part by the
//  words a reader sees on it and hand back what it says, so a
//  test asserts what a tile or a line reads, not the markup
//  around it.
//
//  Split into:
//
//    panel        — a panel (section) found by its h2 title
//    tile         — a KPI tile's value, sub line, chip and
//                   tooltip
//    valueAfter   — the value printed right after a label
//    pollingClock — fake intervals (and Date) for the polls
//    advance      — moves that clock and lets the reads land
//
//  Used by:
//    - tests/pages/system/*.test.jsx
//    - tests/pages/updown-window/*.test.jsx
// -----------------------------------------------------------

import { act, screen } from '@testing-library/react';
import { vi } from 'vitest';
import { settle } from '../backend/contract';
import { FIXTURE_NOW } from '../backend/fixtures';







// -----------------------------------------------------------
// panel
// -----------------------------------------------------------
//
// The section card whose h2 carries the title. An open MUI
// dialog hides the page from role queries, so a test reading
// the page behind a confirmation passes hidden.
//
// Used by:
//   - the system page tests — every panel's scope
//   - the window page tests — the chart cards and the details
// -----------------------------------------------------------

export function panel(title, { hidden = false } = {}) {
  const heading = screen.getByRole('heading', { level: 2, name: title, hidden });
  const section = heading.closest('section');
  if (!section) throw new Error(`the heading "${title}" is not a panel's`);
  return section;
}







// -----------------------------------------------------------
// tile
// -----------------------------------------------------------
//
// A KPI tile as a reader takes it in: its big value, the
// grey line under it, the chip in its corner (null when
// there is none) and the tooltip on the value. The tile is
// found by its label, which StatTile prints in a span inside
// the span that also holds its icon, in the tile's header
// row — the sidebar's links, the configuration rows and the
// table headers that share some of the words are shaped
// differently (a list item, divs, cells), so they never
// match.
//
// Used by:
//   - the system page tests — the daemon strip
//   - the window page tests — fair value, price, gap, move,
//     outcome
// -----------------------------------------------------------

export function tile(label) {
  const box = screen.getAllByText(label, { selector: 'span' })
    .filter((name) => name.parentElement?.tagName === 'SPAN' && name.parentElement.parentElement?.tagName === 'DIV')
    .map((name) => name.parentElement.parentElement.parentElement)
    .find((candidate) => candidate && candidate.children[1]?.tagName === 'DIV');
  if (!box) throw new Error(`no tile labelled "${label}"`);

  const [header, value, sub] = box.children;
  return {
    value: value.textContent,
    sub: sub ? sub.textContent : null,
    status: header.children[1] ? header.children[1].textContent : null,
    title: value.getAttribute('title'),
    element: box,
  };
}







// -----------------------------------------------------------
// valueAfter
// -----------------------------------------------------------
//
// The text printed right after a label element — the shape
// of every label / value pair on these pages: a stream's
// facts, the configuration rows, the up/down monitor's lines
// and the window's details (a dt and its dd). `selector`
// names the label's element when the same words appear
// elsewhere in the scope; the label's own wrapper is skipped
// when the value sits beside the wrapper rather than beside
// the label (the configuration rows keep a hint under their
// label).
//
// Used by:
//   - the stream, configuration, up/down monitor and window
//     details tests
// -----------------------------------------------------------

export function valueAfter(scope, label, { selector = '*', wrapped = false } = {}) {
  const name = [...scope.querySelectorAll(selector)].find((element) => element.textContent === label && [...element.children].every((child) => child.textContent !== label));
  if (!name) throw new Error(`no label "${label}" in this scope`);
  const anchor = wrapped ? name.parentElement : name;
  return anchor.nextElementSibling ? anchor.nextElementSibling.textContent : null;
}







// -----------------------------------------------------------
// pollingClock
// -----------------------------------------------------------
//
// Both pages poll on setInterval (the panels every 10 or
// 60 s, the run tracker every 3 s, the window every 5 or
// 60 s). This fakes exactly those intervals and Date —
// frozen at FIXTURE_NOW unless the test names another moment
// — and leaves every timeout real, so msw, MUI's
// transitions, user-event and the waits of Testing Library
// keep their own clocks: findBy and waitFor then re-check on
// DOM changes, and a condition on a request count is awaited
// with vi.waitFor, which runs on vitest's own timers. Undone
// by setup.js' useRealTimers after the test.
//
// Used by:
//   - the polling, tracker and action tests of both pages
// -----------------------------------------------------------

export function pollingClock(now = FIXTURE_NOW) {
  vi.useFakeTimers({ now, toFake: ['Date', 'setInterval', 'clearInterval'] });
}







// -----------------------------------------------------------
// advance
// -----------------------------------------------------------
//
// Moves the fake clock of pollingClock — Date included, so
// ages and "has the window ended" move with it — firing the
// intervals that fall due, then lets the requests they fired
// land.
//
// Used by:
//   - the polling, tracker and action tests of both pages
// -----------------------------------------------------------

export async function advance(ms) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
  await settle();
}
