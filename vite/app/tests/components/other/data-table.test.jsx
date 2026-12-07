// -----------------------------------------------------------
//  [*] Tests — DataTable, the plain table for small datasets
//
//  The holders, fills, job runs and audit lists and the table
//  view of every chart: a column header per column (its
//  label, its tooltip, its width), a cell per column per row
//  — the row's field unless the column renders it from the
//  row and its index — aligned as the column says; the table
//  named by its caption, which only assistive tech reads.
//  Rows can be clicked (the row and its index handed over),
//  tinted, and expanded into a full-width row under them; no
//  rows shows the caller's empty state in one full-width
//  cell; `dim` fades the rows while a refresh loads instead
//  of flashing empty; `maxHeight` makes it a scroll box under
//  a sticky header. The rows are the open market's holders.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import { formatTokens, shortHex } from '@/utils/format';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import DataTable from '@/components/DataTable/DataTable';


// The open market's holders, long side first
const HOLDERS = [...f.marketDetail(f.MARKET_OPEN).holders.long, ...f.marketDetail(f.MARKET_OPEN).holders.short];

// The columns of a holders table: a rank from the index, the
// wallet in monospace, the position right-aligned and
// formatted, the trade count as the row has it, a note that
// may wrap (no row has one)
const COLUMNS = [
  { key: 'rank', label: '#', render: (_row, index) => index + 1, width: 40 },
  { key: 'address', label: 'Wallet', headerTitle: 'Wallet address', mono: true, render: (row) => shortHex(row.address) },
  { key: 'position1', label: 'Position', align: 'right', render: (row) => formatTokens(row.position1) },
  { key: 'n_trades', label: 'Trades', align: 'right' },
  { key: 'note', label: 'Note', wrap: true },
];







// -----------------------------------------------------------
// bodyRows
// -----------------------------------------------------------
//
// The table's body rows — every row but the header's.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function bodyRows() {
  const [, ...rows] = within(screen.getByRole('table')).getAllByRole('row');
  return rows;
}







// -----------------------------------------------------------
// Header and cells
// -----------------------------------------------------------
//
// What each column shows. Alignment and the monospace or
// wrapping cells have no accessible handle; their classes are
// the witness.
// -----------------------------------------------------------

describe('DataTable — header and cells', () => {

  it('heads every column with its label, in order', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} />);

    expect(screen.getAllByRole('columnheader').map((th) => th.textContent)).toEqual(['#', 'Wallet', 'Position', 'Trades', 'Note']);
  });


  it('gives a header its tooltip and its width when the column has them', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} />);

    expect(screen.getByRole('columnheader', { name: 'Wallet' })).toHaveAttribute('title', 'Wallet address');
    expect(screen.getByRole('columnheader', { name: '#' })).toHaveStyle({ width: '40px' });
    expect(screen.getByRole('columnheader', { name: 'Position' })).not.toHaveAttribute('title');
  });


  it('shows the row\'s field in a cell unless the column renders it — from the row and its index', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} />);

    expect(bodyRows().map((row) => within(row).getAllByRole('cell').map((cell) => cell.textContent))).toEqual([
      ['1', '0x5a5a…5a5a', '25K', '42', ''],
      ['2', '0x7c7c…7c7c', '1,200', '3', ''],
      ['3', '0x6b6b…6b6b', '−8,000', '610', ''],
    ]);
  });


  it('is named by its caption, which only assistive tech reads', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} caption="Top holders" />);

    expect(screen.getByRole('table', { name: 'Top holders' })).toBeInTheDocument();
    expect(screen.getByText('Top holders')).toHaveClass('sr-only');
  });


  it('aligns a column\'s header and cells as told — left unless said otherwise', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} />);
    const [first] = bodyRows();
    const cells = within(first).getAllByRole('cell');

    expect(screen.getByRole('columnheader', { name: 'Position' })).toHaveClass('text-right');
    expect(cells[2]).toHaveClass('text-right');
    expect(screen.getByRole('columnheader', { name: 'Wallet' })).toHaveClass('text-left');
    expect(cells[1]).toHaveClass('text-left');
  });


  it('sets a mono column in monospace, and lets a wrap column break its text', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} />);
    const cells = within(bodyRows()[0]).getAllByRole('cell');

    expect(cells[1]).toHaveClass('font-mono');
    expect(cells[2]).not.toHaveClass('font-mono');
    expect(cells[4]).toHaveClass('whitespace-normal');
    expect(cells[2]).toHaveClass('whitespace-nowrap');
  });
});







// -----------------------------------------------------------
// Rows
// -----------------------------------------------------------
//
// Clicking, tinting and expanding a row.
// -----------------------------------------------------------

describe('DataTable — rows', () => {

  it('hands a clicked row and its index to onRowClick — the holder\'s wallet page', async () => {
    const onRowClick = vi.fn();
    const { user } = renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} onRowClick={onRowClick} />);

    await user.click(within(bodyRows()[2]).getByText('0x6b6b…6b6b'));

    expect(onRowClick).toHaveBeenCalledTimes(1);
    expect(onRowClick).toHaveBeenCalledWith(HOLDERS[2], 2);
    expect(bodyRows()[2]).toHaveClass('cursor-pointer');
  });


  it('rows are not clickable without onRowClick', async () => {
    const { user } = renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} />);

    await user.click(within(bodyRows()[0]).getByText('0x5a5a…5a5a'));

    expect(bodyRows()[0]).not.toHaveClass('cursor-pointer');
  });


  it('tints the rows rowClassName names — a short position', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} rowClassName={(row) => (row.position1 < 0 ? 'bg-bad-soft' : '')} />);

    expect(bodyRows().map((row) => row.classList.contains('bg-bad-soft'))).toEqual([false, false, true]);
  });


  it('draws a full-width row under each expanded row, and only under those', () => {
    renderPage(
      <DataTable
        columns={COLUMNS}
        rows={HOLDERS}
        rowKey={(row) => row.address}
        expandedKeys={new Set([f.WALLET_CASUAL])}
        renderExpanded={(row) => <span>Last trade {row.last_at}</span>}
      />,
    );
    const rows = bodyRows();

    expect(rows).toHaveLength(4);
    const expanded = within(rows[2]).getByRole('cell');
    expect(expanded).toHaveAttribute('colspan', '5');
    expect(expanded).toHaveTextContent(`Last trade ${HOLDERS[1].last_at}`);
    expect(within(rows[3]).getByText('0x6b6b…6b6b')).toBeInTheDocument();
  });


  it('expands nothing without renderExpanded, whatever expandedKeys says', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} rowKey={(row) => row.address} expandedKeys={new Set([f.WALLET_SHARP])} />);

    expect(bodyRows()).toHaveLength(3);
  });


  // React reports an undefined key as a missing one — a defect
  // the console guard of setup.js fails the test on
  it('keys a row whose key field is empty by its position — every row drawn, no missing-key report', () => {
    const rows = [HOLDERS[0], { ...HOLDERS[1], address: null }, { ...HOLDERS[2], address: undefined }];
    renderPage(<DataTable columns={COLUMNS} rows={rows} rowKey={(row) => row.address} />);

    expect(bodyRows()).toHaveLength(3);
    expect(within(bodyRows()[0]).getByText(shortHex(HOLDERS[0].address))).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Empty, dim and scrolling
// -----------------------------------------------------------
//
// No rows, a refresh loading, a long list.
// -----------------------------------------------------------

describe('DataTable — empty, dim and scrolling', () => {

  it('shows the empty state in one full-width cell under the header when there are no rows', () => {
    renderPage(<DataTable columns={COLUMNS} rows={[]} empty={<EmptyState compact title="No holders" />} />);
    const rows = bodyRows();

    expect(rows).toHaveLength(1);
    const cell = within(rows[0]).getByRole('cell');
    expect(cell).toHaveAttribute('colspan', '5');
    expect(within(cell).getByText('No holders')).toBeInTheDocument();
    expect(screen.getAllByRole('columnheader')).toHaveLength(5);
  });


  it('with no rows and nothing to say, draws just the header', () => {
    renderPage(<DataTable columns={COLUMNS} rows={[]} />);

    expect(bodyRows()).toEqual([]);
    expect(screen.getAllByRole('columnheader')).toHaveLength(5);
  });


  it('fades the rows while a refresh loads, keeping them on screen', () => {
    const { rerender } = renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} dim />);
    expect(screen.getByRole('table')).toHaveClass('opacity-50');
    expect(bodyRows()).toHaveLength(3);

    rerender(<DataTable columns={COLUMNS} rows={HOLDERS} />);
    expect(screen.getByRole('table')).not.toHaveClass('opacity-50');
  });


  it('dense tightens the cells for long lists — the fills', () => {
    const { rerender } = renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} dense />);
    expect(within(bodyRows()[0]).getAllByRole('cell')[0]).toHaveClass('py-1.5');

    rerender(<DataTable columns={COLUMNS} rows={HOLDERS} />);
    expect(within(bodyRows()[0]).getAllByRole('cell')[0]).toHaveClass('py-2');
  });


  it('maxHeight makes it a scroll box of that height under a sticky header', () => {
    renderPage(<DataTable columns={COLUMNS} rows={HOLDERS} maxHeight={620} />);
    const table = screen.getByRole('table');

    expect(table.parentElement).toHaveStyle({ maxHeight: '620px' });
    expect(table.querySelector('thead')).toHaveClass('sticky');
  });
});
