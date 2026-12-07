// -----------------------------------------------------------
//  [*] Test support — reading the research pages
//
//  What the tests of the research hub and its pages share:
//  the frame a research page is rendered in (as App's guard
//  renders it, on its route), the places a user reads a
//  number from — a chart card or panel by its title, a card's
//  table view (the accessible twin of every chart), a stat
//  tile by its label — the way a user changes a filter (an
//  MUI select), and the result tables of the backend double:
//  as objects, for the values a test expects, or as an edited
//  copy for the answer a test hands to the double.
//
//  The charts themselves draw nothing under jsdom (their
//  ResponsiveContainer measures 0 × 0), so a value is read
//  where the user can read it without hovering: the table
//  view, a tile, a takeaway, a legend.
//
//  Split into:
//
//    renderResearchPage — a research page on its route
//    card               — a chart card or panel by its title
//    showTable          — a card switched to its table view
//    bodyRows           — a table's rows as cell texts
//    headerTexts        — a table's column headers
//    tile               — a stat tile by its label
//    choose             — pick an option of a filter select
//    tableRows          — a result table's rows as objects
//    tableWith          — an edited copy of a result table
//    answerTable        — that copy as the double's answer
//    refuseTable        — the API's 404 for a missing table
//
//  Used by:
//    - tests/pages/edges — the hub, the frame and its parts,
//      the calibration, smart-money and trader taxonomy
//      pages and their sections
// -----------------------------------------------------------

import { expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../render';
import { given } from '../backend/server';
import { RESULT_TABLES } from '../backend/edges';
import * as f from '../backend/fixtures';







// -----------------------------------------------------------
// renderResearchPage
// -----------------------------------------------------------
//
// Mounts a research page the way App's guard does: on its
// route (a hash or query after the path is kept in the
// location, the pattern is the bare path) with the session's
// authData. Hands back what renderPage does.
//
// Used by:
//   - the calibration, smart-money and trader taxonomy page
//     tests, the frame tests
// -----------------------------------------------------------

export function renderResearchPage(Page, route) {
  return renderPage(<Page authData={f.me()} />, { route, path: route.split(/[?#]/)[0] });
}







// -----------------------------------------------------------
// card
// -----------------------------------------------------------
//
// The panel (a chart card, the report, the browser) whose
// heading is exactly `title` — the <section> the Panel draws
// around its header and body. A section heading of the page
// that shares the title sits outside any panel and is
// skipped; more than one panel with the title is the test's
// mistake and throws.
//
// Used by:
//   - showTable (below), every section test
// -----------------------------------------------------------

export function card(title) {
  const panels = screen.getAllByRole('heading', { name: title })
    .map((heading) => heading.closest('section'))
    .filter(Boolean);
  if (panels.length !== 1) throw new Error(`expected one panel titled "${title}", found ${panels.length}`);
  return panels[0];
}







// -----------------------------------------------------------
// showTable
// -----------------------------------------------------------
//
// Switches the chart card titled `title` to its table view
// (the "Table" toggle, which a card only offers once it has
// data) and hands back the table it then shows.
//
// Used by:
//   - the section tests — the values behind every chart
// -----------------------------------------------------------

export async function showTable(user, title) {
  await user.click(within(card(title)).getByRole('button', { name: 'Table' }));
  return within(card(title)).getByRole('table');
}







// -----------------------------------------------------------
// bodyRows
// -----------------------------------------------------------
//
// A table's data rows — the rows with cells, the header row
// left out — as lists of their cells' trimmed text.
//
// Used by:
//   - the section, browser and live-table tests
// -----------------------------------------------------------

export function bodyRows(table) {
  return within(table).getAllByRole('row')
    .map((row) => within(row).queryAllByRole('cell').map((cell) => cell.textContent.trim()))
    .filter((cells) => cells.length);
}







// -----------------------------------------------------------
// headerTexts
// -----------------------------------------------------------
//
// A table's column headers, as written.
//
// Used by:
//   - the section, browser and live-table tests
// -----------------------------------------------------------

export function headerTexts(table) {
  return within(table).getAllByRole('columnheader').map((header) => header.textContent);
}







// -----------------------------------------------------------
// tile
// -----------------------------------------------------------
//
// The stat tile labelled `label`: the label's text outside
// any heading, section header, table, legend or button (a
// chart card or a section's kicker may share the words),
// climbed up to the tile that holds the label row, the value
// and the line under it.
//
// Used by:
//   - the page tests — the headline tiles and the
//     placeholder tiles
// -----------------------------------------------------------

export function tile(label) {
  const labels = screen.getAllByText(label).filter((element) => !element.closest('h1, h2, h3, header, th, td, li, button'));
  if (labels.length !== 1) throw new Error(`expected one tile labelled "${label}", found ${labels.length}`);
  return labels[0].parentElement.parentElement.parentElement;
}







// -----------------------------------------------------------
// choose
// -----------------------------------------------------------
//
// Picks `option` (its whole text) in the filter select named
// `label` the way a user does — open the list, click the
// entry — and waits for the list to close, so the next query
// never meets a menu on its way out.
//
// Used by:
//   - the page and section tests — every filter change
// -----------------------------------------------------------

export async function choose(user, label, option) {
  await user.click(screen.getByRole('combobox', { name: label }));
  await user.click(await screen.findByRole('option', { name: option }));
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
}







// -----------------------------------------------------------
// tableRows
// -----------------------------------------------------------
//
// The rows of the double's result table `name` of `study` as
// objects keyed by its columns — what useResultTable makes of
// the answer — for a test to compute what it expects. A fresh
// copy every call.
//
// Used by:
//   - tableWith (below), the section tests
// -----------------------------------------------------------

export function tableRows(study, name) {
  const table = RESULT_TABLES[`${study}/${name}`];
  if (!table) throw new Error(`the double holds no table ${study}/${name}`);
  return table.rows.map((row) => Object.fromEntries(table.columns.map((column, index) => [column, row[index]])));
}







// -----------------------------------------------------------
// tableWith
// -----------------------------------------------------------
//
// A copy of the double's answer for the result table `name`
// of `study` whose rows `edit` rewrote: it gets the rows as
// objects (tableRows) and returns the rows to send, which go
// back into arrays in column order — a field the table has no
// column for is dropped, a missing one is null. Without
// `edit` the copy is unchanged.
//
// Used by:
//   - answerTable (below), the contract matrices' fixtures
// -----------------------------------------------------------

export function tableWith(study, name, edit = (rows) => rows) {
  const table = structuredClone(RESULT_TABLES[`${study}/${name}`]);
  const rows = edit(tableRows(study, name));
  return { ...table, rows: rows.map((row) => table.columns.map((column) => row[column] ?? null)) };
}







// -----------------------------------------------------------
// answerTable
// -----------------------------------------------------------
//
// Makes the double answer the result table `name` of `study`
// with an edited copy (tableWith) for the rest of the test.
//
// Used by:
//   - the page and section tests
// -----------------------------------------------------------

export function answerTable(study, name, edit) {
  given.json('get', `/edges/${study}/results/${name}`, tableWith(study, name, edit));
}







// -----------------------------------------------------------
// refuseTable
// -----------------------------------------------------------
//
// Makes the double answer the result table `name` of `study`
// with the API's 404 — a table the study did not publish.
//
// Used by:
//   - the page and section tests
// -----------------------------------------------------------

export function refuseTable(study, name) {
  given.error('get', `/edges/${study}/results/${name}`, `no result table ${study}/${name}`, 404);
}
