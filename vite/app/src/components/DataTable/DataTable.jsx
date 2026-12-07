// -----------------------------------------------------------
//  [*] DataTable — the plain table for small datasets
//
//  A light, styled HTML table for lists that do not need a
//  DataGrid: holders, fills, job runs, reconciliation and
//  audit history, and the table view of every chart. Sticky
//  header, tabular figures, hairline rows, a soft burgundy
//  hover on clickable rows, horizontal scrolling inside its
//  own box on narrow screens (the page itself never scrolls
//  sideways).
//
//  Columns are data: each has a key and a label, an align of
//  left, right or center, a `render` function that gets the
//  row and its index and returns the cell, and optionally
//  width, headerTitle, mono and wrap. Without `render` the
//  cell is the row's value under the key; `wrap` lets long
//  text break instead of staying on one line.
//
//  Row extras: `rowClassName` gives a row extra classes
//  (e.g. a failed run tinted red), and `renderExpanded`
//  draws an extra full-width row under a row whose key is in
//  `expandedKeys` (the job-run output tail).
//
//  `dim` fades the rows while a refresh is loading, so the
//  table keeps its frame instead of flashing empty.
//
//  Used by:
//    - ChartCard (table view), FillsTable, MarketHolders,
//      MarketSmartMoney
//    - JobsPanel, JobRunsPanel, ReconciliationPanel,
//      AuditPanel
//    - HorizonScores, LiveDeviations, StrategyVerdict,
//      ResultTableBrowser
//    - IdentifySection (methods), WalletsSection (named
//      wallets), FeesSection (regime dates), SkillSection
//      (tier cuts), ScannerSection (the smart-money scanner)
//    - LiveWindows (live up/down windows), PersistenceSection
//      (top wallets), ArchetypeSection (archetype profiles)
//    - EfficiencyMonitor — every day × asset × horizon row
// -----------------------------------------------------------

import { Fragment } from 'react';


// Horizontal alignment classes per column `align`
const ALIGN = {
  left: 'text-left',
  right: 'text-right',
  center: 'text-center',
};







// -----------------------------------------------------------
// DataTable (default export)
// -----------------------------------------------------------
//
// `rows` and `columns`, with `rowKey` giving each row its key
// from the row and its index (the index unless the caller
// says otherwise — and for a row whose key field a malformed
// answer left empty, which React would report as a missing
// key); `onRowClick` makes rows clickable (cursor
// + hover); `empty` is rendered in a full-width cell when
// there are no rows; `maxHeight` turns the box into a
// scroll area with the sticky header.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function DataTable({
  columns,
  rows,
  rowKey = (row, index) => index,
  onRowClick,
  rowClassName,
  renderExpanded,
  expandedKeys,
  empty,
  maxHeight,
  dim = false,
  dense = false,
  caption,
}) {

  const cellPadding = dense ? 'px-3 py-1.5' : 'px-3 py-2';

  return (
    <div className="w-full overflow-auto" style={{ maxHeight }}>
      <table className={`w-full border-collapse text-[13.5px] transition-opacity ${dim ? 'opacity-50' : ''}`}>
        {caption && <caption className="sr-only">{caption}</caption>}

        <thead className="sticky top-0 z-[1] bg-white">
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                title={column.headerTitle}
                style={{ width: column.width }}
                className={`${cellPadding} ${ALIGN[column.align ?? 'left']} text-[12.5px] font-semibold text-gray-500 border-b border-gray-200 whitespace-nowrap bg-white`}
              >
                {column.label}
              </th>
            ))}
          </tr>
        </thead>

        <tbody>
          {rows.map((row, index) => {
            const key = rowKey(row, index) ?? `#${index}`;
            const expanded = renderExpanded && expandedKeys?.has(key);
            return (
              <Fragment key={key}>
                <tr
                  onClick={onRowClick ? () => onRowClick(row, index) : undefined}
                  className={`${onRowClick ? 'cursor-pointer hover:bg-[rgba(123,0,63,0.04)]' : 'hover:bg-gray-50'} transition-colors ${rowClassName ? rowClassName(row) : ''}`}
                >
                  {columns.map((column) => (
                    <td
                      key={column.key}
                      className={`${cellPadding} ${ALIGN[column.align ?? 'left']} border-b border-gray-100 align-middle tabular-nums text-gray-800
                        ${column.wrap ? 'whitespace-normal break-words' : 'whitespace-nowrap'} ${column.mono ? 'font-mono text-[12.5px] tracking-[-0.01em]' : ''}`}
                    >
                      {column.render ? column.render(row, index) : row[column.key]}
                    </td>
                  ))}
                </tr>
                {expanded && (
                  <tr>
                    <td colSpan={columns.length} className="border-b border-gray-100 bg-gray-50 px-3 py-3">
                      {renderExpanded(row)}
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}

          {rows.length === 0 && empty && (
            <tr>
              <td colSpan={columns.length} className="p-0">{empty}</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
