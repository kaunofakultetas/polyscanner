// -----------------------------------------------------------
//  [*] DataGrid custom components — shared grid styling
//
//  The look every DataGrid in the app shares, so the markets
//  list, the wallet positions and the leaderboard read as
//  one family with the plain DataTables: no outer border
//  (the Panel is the frame), small sentence-case grey
//  headers without column separators, tabular figures,
//  hairline row dividers in the warm neutrals, a soft
//  burgundy hover on the clickable rows and no focus outline
//  boxes on click.
// -----------------------------------------------------------







// -----------------------------------------------------------
// GRID_SX
// -----------------------------------------------------------
//
// The `sx` of every DataGrid; each grid spreads it first and
// adds its own height and corner radius after it, so those
// win.
//
// Used by:
//   - Markets, WalletPositions, Leaderboard
// -----------------------------------------------------------

export const GRID_SX = {
  border: 'none',
  fontSize: 13.5,
  '--DataGrid-containerBackground': '#ffffff',
  '--DataGrid-rowBorderColor': '#F1EEF0',
  '& .MuiDataGrid-columnHeaders': { borderBottom: '1px solid #E6E1E4' },
  '& .MuiDataGrid-columnHeaderTitle': {
    fontWeight: 600,
    fontSize: 12.5,
    color: '#736A70',
  },
  '& .MuiDataGrid-columnSeparator': { display: 'none' },
  '& .MuiDataGrid-cell': {
    fontVariantNumeric: 'tabular-nums',
    display: 'flex',
    alignItems: 'center',
    color: '#2E282C',
  },
  '& .MuiDataGrid-row': { cursor: 'pointer' },
  '& .MuiDataGrid-row:hover': { backgroundColor: 'rgba(123, 0, 63, 0.04)' },
  '& .MuiDataGrid-cell:focus, & .MuiDataGrid-cell:focus-within, & .MuiDataGrid-columnHeader:focus, & .MuiDataGrid-columnHeader:focus-within': {
    outline: 'none',
  },
  '& .MuiDataGrid-footerContainer': { borderTopColor: '#F1EEF0' },
  '& .MuiTablePagination-root, & .MuiTablePagination-selectLabel, & .MuiTablePagination-displayedRows': { fontSize: 13, color: '#5C5459' },
};
