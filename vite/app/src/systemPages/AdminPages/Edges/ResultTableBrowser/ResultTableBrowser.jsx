// -----------------------------------------------------------
//  [*] Edges — ResultTableBrowser
//
//  Every result table a study published, one at a time: pick
//  a table, see its first rows as a plain table (numbers in
//  tabular figures, empty cells as "—"), with its size and
//  source file. It makes a freshly loaded study useful at
//  once — before its page gets bespoke charts, the raw
//  results are already browsable.
//
//    GET /django/api/edges/<study>/results/<name>
//
//  Split into (root component last):
//
//    PREVIEW_ROWS       — how many rows are shown
//    formatCell         — one cell value for display
//    ResultTableBrowser — the panel (default export)
//
//  Used by:
//    - EdgePage — the generic view of a loaded study
//    - CryptoUpDown, Signals, SmartMoney, TraderTaxonomy —
//      every table of the study, below the charts
// -----------------------------------------------------------

import { useState } from 'react';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import useResultTable from '@/hooks/useResultTable';
import { EMPTY, formatNumber } from '@/utils/format';


// Rows shown per table (the full table is in the study file)
const PREVIEW_ROWS = 200;







// -----------------------------------------------------------
// formatCell
// -----------------------------------------------------------
//
// Numbers whole from 100 up and with up to 4 decimals below,
// a value that rounds to zero as an unsigned "0"; null as
// "—", anything else as text.
//
// Used by:
//   - ResultTableBrowser (below) — every column's render
// -----------------------------------------------------------

function formatCell(value) {

  if (value === null || value === undefined || value === '') return EMPTY;
  if (typeof value === 'number') {
    // toLocaleString keeps the sign of a value that rounds to
    // zero, so a tiny negative would read "-0"
    const text = formatNumber(value, { digits: Math.abs(value) >= 100 ? 0 : 4 });
    return text === '-0' ? '0' : text;
  }
  return String(value);
}







// -----------------------------------------------------------
// ResultTableBrowser (default export)
// -----------------------------------------------------------
//
// `study` is the study key, `results` its document's result
// list — each table's name, columns, rows, truncated and
// file.
//
// Used by:
//   - EdgePage
// -----------------------------------------------------------

export default function ResultTableBrowser({ study, results }) {

  const [name, setName] = useState(results?.[0]?.name ?? '');
  const table = useResultTable(name ? study : null, name);
  const info = results?.find((result) => result.name === name);


  const columns = table.columns.map((column) => ({
    key: column,
    label: column,
    align: typeof table.rows[0]?.[column] === 'number' ? 'right' : 'left',
    render: (row) => formatCell(row[column]),
  }));

  const picker = (
    <FilterSelect
      label="Table"
      value={name}
      onChange={setName}
      width={260}
      options={(results ?? []).map((result) => ({ value: result.name, label: `${result.name} (${formatNumber(result.rows)})` }))}
    />
  );


  return (
    <Panel title="Result tables" subtitle="The study's published results, raw" actions={picker}>
      {!results?.length && <EmptyState compact title="No tables">This study published no result tables.</EmptyState>}
      {table.error && <QueryError error={table.error} onRetry={table.refetch} />}
      {table.loading && <PageLoading minHeight={200} />}

      {!table.loading && !table.error && name && (
        <>
          <DataTable
            columns={columns}
            rows={table.rows.slice(0, PREVIEW_ROWS)}
            rowKey={(row, index) => index}
            dense
            maxHeight={520}
          />
          <p className="m-0 mt-3 text-xs text-gray-500">
            Showing {formatNumber(Math.min(PREVIEW_ROWS, table.rows.length))} of {formatNumber(table.rows.length)} rows
            {table.truncated && ' (the API cut the table)'}{info?.file && <> · file <code className="font-mono">{info.file}</code></>}
          </p>
        </>
      )}
    </Panel>
  );
}
