// -----------------------------------------------------------
//  [*] Test support (area F) — the crypto up/down and signals
//  research pages
//
//  What the tests of those two pages share: a way to feed a
//  section the table its page root would hand it (through
//  the real result-table hook, so the request, its loading
//  and its failure are the real ones), a way to answer one
//  result table with an edited copy of its fixture, and the
//  handful of reads every chart card needs — the card by its
//  title, its table view row by row, a filter select and its
//  options — and a catcher for the requests an unescaped
//  name sends past the API's routes.
//
//  The charts themselves draw nothing under jsdom (recharts
//  measures a zero-size box and logs a warning for every
//  chart); quietCharts drops exactly that warning so a page
//  test's output stays readable — every value a chart plots
//  is read from its card's table view instead.
//
//  Split into:
//
//    ResultTable      — a section fed one table, as its root does
//    fixtureRows      — a fixture table's rows as objects
//    answerTable      — one table answered with edited rows
//    quietCharts      — silence recharts' zero-size warning
//    card             — a chart card or panel by its title
//    findCard         — the same, waited for
//    openTable        — switch a card to its table view
//    tableRows        — a table's body rows as cell texts
//    tableHeaders     — a table's column headers
//    select           — a filter select by its label
//    pick             — choose an option of a filter select
//    optionsOf        — a filter select's option labels
//    tile             — a headline tile by its label
//    expectCardErrors — a failure in every card a table feeds
//    catchStrayRoutes — the API's 404 for an unknown /edges path
//
//  Used by:
//    - tests/pages/edges/crypto-updown/*
//    - tests/pages/edges/signals/*
// -----------------------------------------------------------

import { expect, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import useResultTable from '@/hooks/useResultTable';
import { api, apiError, given, server, url } from '../backend/server';
import { RESULT_TABLES } from '../backend/edges';


// The warning recharts logs for a chart in a box without a
// size — every chart under jsdom
const ZERO_SIZE_WARNING = /The width\(0\) and height\(0\) of chart should be greater than 0/;

// The API's routes under /edges (config/urls.py): the study
// list, the live calibration gaps, a study, one of its
// result tables — a parameter never spans a "/"
const EDGES_ROUTES = [/^\/edges$/, /^\/edges\/calibration\/live$/, /^\/edges\/[^/]+$/, /^\/edges\/[^/]+\/results\/[^/]+$/];







// -----------------------------------------------------------
// ResultTable
// -----------------------------------------------------------
//
// Fetches one result table with the app's own hook and hands
// it to its children (a render function) — the way the page
// roots fetch the tables their tiles share and pass them to
// the sections that chart them. Nest two for a section fed
// two tables.
//
// Used by:
//   - the tests of the sections that take a table as a prop
//     (FairValueSection, LatencySection, RuleSection,
//     FeesSection and the signals sections)
// -----------------------------------------------------------

export function ResultTable({ study, name, children }) {
  const table = useResultTable(study, name);
  return children(table);
}







// -----------------------------------------------------------
// fixtureRows
// -----------------------------------------------------------
//
// A fresh copy of one fixture table's rows, each zipped with
// the column names into an object — the shape the pages see
// after useResultTable, and the shape answerTable takes back.
//
// Used by:
//   - answerTable (below)
//   - tests that build a variation of a fixture row
// -----------------------------------------------------------

export function fixtureRows(study, name) {
  const table = RESULT_TABLES[`${study}/${name}`];
  return table.rows.map((row) => Object.fromEntries(table.columns.map((column, index) => [column, row[index]])));
}







// -----------------------------------------------------------
// answerTable
// -----------------------------------------------------------
//
// Answers GET /edges/{study}/results/{name} for the rest of
// the test with a copy of its fixture whose rows `edit` has
// rewritten: it gets the rows as objects and returns the new
// list (a missing column becomes an empty cell). Returns the
// body it answers with.
//
// Used by:
//   - every section test that varies a table
// -----------------------------------------------------------

export function answerTable(study, name, edit) {
  const body = structuredClone(RESULT_TABLES[`${study}/${name}`]);
  body.rows = edit(fixtureRows(study, name)).map((row) => body.columns.map((column) => (column in row ? row[column] : null)));
  given.json('get', `/edges/${study}/results/${name}`, body);
  return body;
}







// -----------------------------------------------------------
// quietCharts
// -----------------------------------------------------------
//
// Filters recharts' zero-size warning out of console.warn for
// the rest of the test (setup.js restores the console after
// it); every other warning still prints.
//
// Used by:
//   - the beforeEach of every file that renders charts
// -----------------------------------------------------------

export function quietCharts() {
  const warn = console.warn;
  vi.spyOn(console, 'warn').mockImplementation((...args) => {
    if (ZERO_SIZE_WARNING.test(String(args[0]))) return;
    warn(...args);
  });
}







// -----------------------------------------------------------
// card
// -----------------------------------------------------------
//
// The card (a Panel's section element, every ChartCard
// included) whose heading reads `title`, for within()
// queries. A page's section heading may carry the same
// title as the card under it — it sits in no section, so
// it is never taken for the card. A page hidden behind an
// open menu is searched with `hidden`.
//
// Used by:
//   - every section and page test
// -----------------------------------------------------------

export function card(title, { hidden = false } = {}) {
  const cards = screen.getAllByRole('heading', { level: 2, name: title, hidden }).map((heading) => heading.closest('section')).filter(Boolean);
  expect(cards, `one card titled "${title}"`).toHaveLength(1);
  return cards[0];
}







// -----------------------------------------------------------
// findCard
// -----------------------------------------------------------
//
// card (above), waited for — a section renders its cards
// before their data, but a page renders its sections only
// once the study is in.
//
// Used by:
//   - the page and section tests
// -----------------------------------------------------------

export async function findCard(title) {
  await screen.findAllByRole('heading', { level: 2, name: title });
  return card(title);
}







// -----------------------------------------------------------
// openTable
// -----------------------------------------------------------
//
// Switches a chart card to its table view (the "Table"
// toggle) and returns the table it shows.
//
// Used by:
//   - the section tests — every value a chart plots
// -----------------------------------------------------------

export async function openTable(user, cardElement) {
  await user.click(within(cardElement).getByRole('button', { name: 'Table' }));
  return within(cardElement).getByRole('table');
}







// -----------------------------------------------------------
// tableRows
// -----------------------------------------------------------
//
// A table's body rows, each the text of its cells as a user
// reads them (the header row left out).
//
// Used by:
//   - the section tests — table views and plain tables
// -----------------------------------------------------------

export function tableRows(table) {
  return within(table).getAllByRole('row').slice(1).map((row) => within(row).queryAllByRole('cell').map((cell) => cell.textContent));
}







// -----------------------------------------------------------
// tableHeaders
// -----------------------------------------------------------
//
// A table's column headers, as their texts.
//
// Used by:
//   - the section tests — table views and plain tables
// -----------------------------------------------------------

export function tableHeaders(table) {
  return within(table).getAllByRole('columnheader').map((header) => header.textContent);
}







// -----------------------------------------------------------
// select
// -----------------------------------------------------------
//
// A filter select by its label, within an element or the
// whole page: MUI's TextField select is a combobox named by
// its label followed by the value it shows.
//
// Used by:
//   - pick, optionsOf (below)
//   - tests reading the value a select shows
// -----------------------------------------------------------

export function select(label, container = document.body) {
  const escaped = label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return within(container).getByRole('combobox', { name: new RegExp(`^${escaped}( |$)`) });
}







// -----------------------------------------------------------
// pick
// -----------------------------------------------------------
//
// Opens a filter select and chooses the option with that
// label, then waits for the menu to be gone — while it
// closes, MUI keeps the page behind it hidden from role
// queries.
//
// Used by:
//   - the tests of every filter row and selector
// -----------------------------------------------------------

export async function pick(user, label, option, container = document.body) {
  await user.click(select(label, container));
  await user.click(within(await screen.findByRole('listbox')).getByRole('option', { name: option }));
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
}







// -----------------------------------------------------------
// optionsOf
// -----------------------------------------------------------
//
// Opens a filter select, reads every option's label and
// closes it again (Escape), waiting for the menu to be gone.
//
// Used by:
//   - the tests of every filter row and selector
// -----------------------------------------------------------

export async function optionsOf(user, label, container = document.body) {
  await user.click(select(label, container));
  const options = within(await screen.findByRole('listbox')).getAllByRole('option').map((option) => option.textContent);
  await user.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
  return options;
}







// -----------------------------------------------------------
// tile
// -----------------------------------------------------------
//
// A headline tile (StatTile) by its label, for its whole
// text — label, value and sub line. A tile has no role or
// name of its own, and its label may read like a chart's
// legend or a table header: the label is the tile's
// truncating caption span, the tile its white full-height
// card — StatTile's own markup is the only handle.
//
// Used by:
//   - the page tests (headline tiles), EfficiencyMonitor's
//     tests (the latest day)
// -----------------------------------------------------------

export function tile(label) {
  const tiles = screen.getAllByText(label, { selector: 'span.truncate' }).map((element) => element.closest('div.h-full.min-w-0')).filter(Boolean);
  expect(tiles, `one tile labelled "${label}"`).toHaveLength(1);
  return tiles[0];
}







// -----------------------------------------------------------
// expectCardErrors
// -----------------------------------------------------------
//
// A failure as a page shows it: the red QueryError in every
// card the table feeds (`titles`) — the variant's summary,
// and the backend's sentence under it when the
// answer carried one — and in no other card.
//
// Used by:
//   - support/f/crypto-root-tables.jsx,
//     support/f/signals-root-tables.jsx — the root tables'
//     matrices
// -----------------------------------------------------------

export async function expectCardErrors(titles, says) {
  expect(await screen.findAllByText(says.summary)).toHaveLength(titles.length);
  for (const title of titles) {
    const alert = within(card(title)).getByRole('alert');
    expect(alert).toHaveTextContent(says.summary);
    if (says.detail) expect(alert).toHaveTextContent(says.detail);
  }
}







// -----------------------------------------------------------
// catchStrayRoutes
// -----------------------------------------------------------
//
// For the rest of the test, answers every GET under /edges
// that matches none of the API's routes — the extra path
// segments an unescaped "/" in a study or table name would
// make — the way Django answers an unknown path (its JSON
// 404), and records each such path for the test to assert
// on. Requests on the real routes fall through to their own
// handlers. Without it the double has no handler for such a
// path, and the harness fails the test after it has ended
// rather than in it.
//
// Used by:
//   - the crypto up/down and signals page tests — a study
//     document with hostile names
// -----------------------------------------------------------

export function catchStrayRoutes() {
  const stray = [];
  server.use(http.get(url(api('/edges/*')), ({ request }) => {
    const path = new URL(request.url).pathname.replace(api(''), '');
    if (EDGES_ROUTES.some((route) => route.test(path))) return undefined;
    stray.push(path);
    return HttpResponse.json(apiError('not found'), { status: 404 });
  }));
  return stray;
}
