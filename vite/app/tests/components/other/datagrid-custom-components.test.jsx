// -----------------------------------------------------------
//  [*] Tests — the DataGrid's custom pieces
//      (src/components/DatagridCustomComponents/)
//
//  GridEmptyOverlay replaces the grid's stock "No rows": an
//  empty grid says WHY it is empty with the title and text
//  the page passes through slotProps.noRowsOverlay —
//  "No records" when it passes none — in a compact
//  EmptyState that takes the page's tone and icon too.
//  GRID_SX is the look the markets list, the wallet
//  positions and the leaderboard share: no frame of its own
//  (the panel is the frame), small sentence-case grey headers,
//  tabular figures, a pointer on the clickable rows. Both
//  are tested inside a real DataGrid, the way the pages
//  mount them.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { DataGrid } from '@mui/x-data-grid';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import GridEmptyOverlay from '@/components/DatagridCustomComponents/GridEmptyOverlay';
import { GRID_SX } from '@/components/DatagridCustomComponents/gridStyles';


// The markets list's first two columns
const COLUMNS = [
  { field: 'question', headerName: 'Market', flex: 1 },
  { field: 'volume_usd', headerName: 'Volume', type: 'number' },
];

// The fixture markets as grid rows
const ROWS = f.marketSummaries().map((m) => ({ ...m, id: m.condition_id }));







// -----------------------------------------------------------
// Grid
// -----------------------------------------------------------
//
// A DataGrid as the pages mount it — the overlay slot, the
// shared look (or another sx, for contrast) — in a box of its
// own; `overlay` is what the page passes to
// slotProps.noRowsOverlay. Virtualization is off: jsdom has
// no layout to measure.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function Grid({ rows = [], overlay, sx = GRID_SX }) {
  return (
    <div style={{ height: 400, width: 800 }}>
      <DataGrid
        rows={rows}
        columns={COLUMNS}
        slots={{ noRowsOverlay: GridEmptyOverlay }}
        slotProps={{ noRowsOverlay: overlay }}
        sx={sx}
        disableVirtualization
        hideFooter
      />
    </div>
  );
}







// -----------------------------------------------------------
// GridEmptyOverlay
// -----------------------------------------------------------
//
// What an empty grid says.
// -----------------------------------------------------------

describe('GridEmptyOverlay', () => {

  it('says why the grid is empty — the title and text the page passes through', async () => {
    renderPage(<Grid overlay={{ title: 'No markets found', text: 'Change the search or the filters.' }} />);

    expect(await screen.findByText('No markets found')).toBeInTheDocument();
    expect(screen.getByText('Change the search or the filters.')).toBeInTheDocument();
    expect(screen.queryByText('No rows')).toBeNull();
  });


  it('reads "No records" when the page passes no title', async () => {
    renderPage(<Grid />);

    expect(await screen.findByText('No records')).toBeInTheDocument();
  });


  it('takes the page\'s tone and icon — the aggregates still bootstrapping', async () => {
    renderPage(<Grid overlay={{ title: 'The data is being prepared', tone: 'pending', icon: HourglassTopRoundedIcon }} />);

    const icon = await screen.findByTestId('HourglassTopRoundedIcon');
    expect(icon.parentElement).toHaveClass('text-primary');
    // compact — the grids are only a few rows high while empty
    expect(getComputedStyle(icon).fontSize).toBe('24px');
  });


  it('stays away while the grid has rows', async () => {
    renderPage(<Grid rows={ROWS} overlay={{ title: 'No markets found' }} />);

    expect(await screen.findByText(f.QUESTION_OPEN)).toBeInTheDocument();
    expect(screen.queryByText('No markets found')).toBeNull();
  });
});







// -----------------------------------------------------------
// GRID_SX
// -----------------------------------------------------------
//
// The shared look is an sx rule on the grid's root — the
// computed style is the witness, a bare grid the contrast.
// -----------------------------------------------------------

describe('GRID_SX', () => {

  it('draws no frame of its own — the panel around it is the frame — where a bare grid draws one', async () => {
    const { unmount } = renderPage(<Grid rows={ROWS} />);
    await screen.findByText(f.QUESTION_OPEN);
    expect(getComputedStyle(screen.getByRole('grid').closest('.MuiDataGrid-root')).borderStyle).toBe('none');
    unmount();

    renderPage(<Grid rows={ROWS} sx={{}} />);
    await screen.findByText(f.QUESTION_OPEN);
    expect(getComputedStyle(screen.getByRole('grid').closest('.MuiDataGrid-root')).borderStyle).toBe('solid');
  });


  it('sets the column titles small, semibold and grey in sentence case — a bare grid\'s are not', async () => {
    const { unmount } = renderPage(<Grid rows={ROWS} />);
    const title = getComputedStyle(await screen.findByText('Volume'));
    expect(title.textTransform).not.toBe('uppercase');
    expect(title.fontSize).toBe('12.5px');
    expect(title.fontWeight).toBe('600');
    expect(title.color).toBe('rgb(115, 106, 112)');
    unmount();

    renderPage(<Grid rows={ROWS} sx={{}} />);
    expect(getComputedStyle(await screen.findByText('Volume')).fontSize).not.toBe('12.5px');
  });



  it('shows a pointer over the rows — they open a page — and tabular figures in the cells, unlike a bare grid', async () => {
    const cellOf = async () => (await screen.findByText(f.QUESTION_OPEN)).closest('[role="gridcell"]');

    const { unmount } = renderPage(<Grid rows={ROWS} />);
    const cell = await cellOf();
    expect(getComputedStyle(cell.closest('[role="row"]')).cursor).toBe('pointer');
    expect(getComputedStyle(cell).fontVariantNumeric).toBe('tabular-nums');
    unmount();

    renderPage(<Grid rows={ROWS} sx={{}} />);
    const bare = await cellOf();
    expect(getComputedStyle(bare.closest('[role="row"]')).cursor).not.toBe('pointer');
    expect(getComputedStyle(bare).fontVariantNumeric).not.toBe('tabular-nums');
  });
});
