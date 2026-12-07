// -----------------------------------------------------------
//  [*] Test support (analysis pages) — reading panels, tiles
//  and tables the way a user scans them
//
//  The analysis pages are made of a few shared shapes: the
//  white Panel card with its section heading, the StatTile
//  with a label, a value, a status chip and a grey line, and
//  two kinds of tables — the DataGrid (markets, positions,
//  leaderboard: role grid, gridcells) and the plain DataTable
//  (holders, fills, the chart table views: role table,
//  cells). These helpers find a section by its heading and
//  read a table as rows of cell texts in column order, so a
//  test can say "the second row reads …" instead of digging
//  through markup.
//
//  Split into:
//
//    section     — the Panel card under a section heading
//    tileOf      — a StatTile by its label
//    headersOf   — the column headers of a table or grid
//    rowElements — the data rows themselves (to click them)
//    cellsOf     — one row's cells, gridcells or plain cells
//    rowsOf      — the data rows as lists of cell texts
//    columnOf    — one column's cell texts, by its header
//
//  Used by:
//    - the overview, markets, leaderboard, market and wallet
//      tests
// -----------------------------------------------------------

import { screen, within } from '@testing-library/react';







// -----------------------------------------------------------
// section
// -----------------------------------------------------------
//
// The Panel card (a <section>) whose header carries the
// heading — an <h2> by default, since every Panel titles
// itself with one.
//
// Used by:
//   - the page tests — scoping queries to one panel
// -----------------------------------------------------------

export function section(name, { level = 2 } = {}) {
  return screen.getByRole('heading', { level, name }).closest('section');
}







// -----------------------------------------------------------
// tileOf
// -----------------------------------------------------------
//
// The StatTile whose label reads `label` (inside `container`,
// the whole page unless given): the label sits in the tile's
// top row next to the status chip, the value and the grey
// line follow — the tile is the label row's parent.
//
// Used by:
//   - the overview tiles, the market stats and the wallet
//     result tiles
// -----------------------------------------------------------

export function tileOf(label, container = document.body) {
  const candidates = within(container).getAllByText(label, { exact: true });
  for (const candidate of candidates) {
    const topRow = candidate.parentElement?.parentElement;
    const tile = topRow?.parentElement;
    if (tile && tile.firstElementChild === topRow && tile.children.length >= 2) return tile;
  }
  throw new Error(`no StatTile labelled "${label}"`);
}







// -----------------------------------------------------------
// headersOf
// -----------------------------------------------------------
//
// The column header texts of a table or a grid, in order.
//
// Used by:
//   - the grid tests — the column set and its order
// -----------------------------------------------------------

export function headersOf(container) {
  return within(container).getAllByRole('columnheader').map((header) => header.textContent.trim());
}







// -----------------------------------------------------------
// rowElements
// -----------------------------------------------------------
//
// The data rows of a table or grid — the rows holding cells
// (gridcells in a DataGrid, cells in a DataTable), the
// header row left out. An empty table's single explanatory
// row counts as a row with one cell.
//
// Used by:
//   - rowsOf, columnOf (below)
//   - tests that click a row
// -----------------------------------------------------------

export function rowElements(container) {
  return within(container).queryAllByRole('row')
    .filter((row) => within(row).queryAllByRole('gridcell').length || within(row).queryAllByRole('cell').length);
}







// -----------------------------------------------------------
// cellsOf
// -----------------------------------------------------------
//
// The cells of one data row, gridcells or plain cells.
//
// Used by:
//   - rowsOf, columnOf (below)
// -----------------------------------------------------------

function cellsOf(row) {
  const gridcells = within(row).queryAllByRole('gridcell');
  return gridcells.length ? gridcells : within(row).queryAllByRole('cell');
}







// -----------------------------------------------------------
// rowsOf
// -----------------------------------------------------------
//
// Every data row as the list of its cells' texts, in column
// order.
//
// Used by:
//   - the grid and table tests
// -----------------------------------------------------------

export function rowsOf(container) {
  return rowElements(container).map((row) => cellsOf(row).map((cell) => cell.textContent.trim()));
}







// -----------------------------------------------------------
// columnOf
// -----------------------------------------------------------
//
// One column's cell texts, top to bottom, found by the
// header's text.
//
// Used by:
//   - the grid and table tests
// -----------------------------------------------------------

export function columnOf(container, header) {
  const index = headersOf(container).indexOf(header);
  if (index === -1) throw new Error(`no column "${header}" (columns: ${headersOf(container).join(', ')})`);
  return rowElements(container).map((row) => cellsOf(row)[index]?.textContent.trim());
}
