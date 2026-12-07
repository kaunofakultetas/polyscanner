// -----------------------------------------------------------
//  [*] Other — FilterSelect
//
//  The small labelled dropdown of the filter rows: the label
//  always sits on the outline (shrunk) so an empty "all"
//  value still reads, long option lists scroll inside a
//  capped menu, and an optional grey hint under the field
//  explains the current choice (e.g. "uses future
//  information" for a last-trade anchor).
//
//  Each option carries a value and a label, and may be
//  disabled.
//
//  Used by:
//    - Calibration, CryptoUpDown, Signals, SmartMoney,
//      TraderTaxonomy — the study filter rows
//    - LiveDeviations, YesBias, ResultTableBrowser,
//      FeesSection (month), FlowSection (flow), DecaySection
//      (slice), ScannerSection (sort, category, holders,
//      staleness), LiveWindows (asset, horizon)
//    - EfficiencyMonitor (asset, horizon, period)
// -----------------------------------------------------------

import { MenuItem, TextField } from '@mui/material';







// -----------------------------------------------------------
// FilterSelect (default export)
// -----------------------------------------------------------
//
// Controlled: it shows `value` and hands the newly picked
// value to `onChange`; `width` sizes the field (220 px
// unless the caller says otherwise) and `hint` is the grey
// line under it.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function FilterSelect({ label, value, options, onChange, width = 220, hint }) {
  return (
    <TextField
      select
      size="small"
      label={label}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      helperText={hint}
      slotProps={{
        inputLabel: { shrink: true },
        select: { displayEmpty: true, MenuProps: { slotProps: { paper: { sx: { maxHeight: 420 } } } } },
        formHelperText: { sx: { mx: 0.5 } },
      }}
      sx={{ width, maxWidth: '100%' }}
    >
      {options.map((option) => (
        <MenuItem key={option.value} value={option.value} disabled={option.disabled}>{option.label}</MenuItem>
      ))}
    </TextField>
  );
}
