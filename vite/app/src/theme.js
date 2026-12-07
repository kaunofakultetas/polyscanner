// -----------------------------------------------------------
//  [*] MUI theme — the VU burgundy, quiet controls
//
//  Single light theme used across the whole app, the MUI
//  half of the tokens in globals.css:
//    - primary.main — the VU burgundy (buttons, links,
//      switches, meters, outcome 1, the navigation spine)
//    - primary.dark — its deeper pressed / hover shade; the
//      house pink lives on as the accent token of
//      globals.css (focus ring, active row, live pulse)
//    - background.default — the mist canvas the white
//      panels sit on (bg-page in Tailwind)
//    - success / warning / error — the fixed status scale
//      (the same hexes as the status tokens in globals.css)
//
//  cssVariables: MUI emits every palette value as a CSS
//  custom property (--mui-*), so non-MUI styling (Tailwind
//  arbitrary values, the theme bridge in globals.css) can
//  reference the same colors — the burgundy is
//  --mui-palette-primary-main, and tints are built from the
//  --mui-palette-primary-mainChannel triplet.
//
//  Typography: Archivo, self-hosted (globals.css); buttons
//  keep sentence case — the labels ("Run now") read better
//  than all-caps.
//
//  Component overrides keep every control in one family:
//  8 px corners, hairline borders instead of shadows, 32 /
//  38 px buttons, and small (40 px) text fields by default,
//  so a filter bar of selects and searches sits at one
//  height. The toggle groups are drawn as segmented
//  controls (a grey track, the chosen segment a white chip
//  in burgundy) — the app uses them for every filter and
//  view switch.
// -----------------------------------------------------------

import { createTheme } from '@mui/material/styles';


// The ink and the neutrals of globals.css, for the overrides
// below (MUI cannot read Tailwind's theme variables)
const INK = '#201B1E';
const MUTED = '#5C5459';
const RULE = '#E6E1E4';
const RULE_STRONG = '#D6CFD3';
const BRAND = '#7B003F';

// The soft lift of anything floating over the page: menus,
// popovers, dialogs — a short shadow plus a hairline ring
const FLOATING_SHADOW = '0 10px 30px rgba(32, 27, 30, 0.14), 0 0 0 1px rgba(32, 27, 30, 0.06)';


// The one theme instance — built once at import time
const theme = createTheme({
  cssVariables: true,

  palette: {
    mode: 'light',
    primary: {
      main: BRAND,        // rgb(123, 0, 63) — the VU burgundy
      dark: '#5C002F',
      light: '#A3245C',
      contrastText: '#ffffff',
    },
    success: { main: '#0ca30c', dark: '#006300', contrastText: '#ffffff' },
    warning: { main: '#fab219', dark: '#7a4f00', contrastText: '#1f1300' },
    error: { main: '#d03b3b', dark: '#a32020', contrastText: '#ffffff' },
    info: { main: '#2a78d6', dark: '#1c5cab', contrastText: '#ffffff' },
    text: { primary: INK, secondary: MUTED },
    divider: RULE,
    background: {
      default: '#F4F2F3',
      paper: '#ffffff',
    },
  },

  shape: { borderRadius: 8 },

  typography: {
    fontFamily: "'Archivo', system-ui, -apple-system, 'Segoe UI', sans-serif",
    button: { textTransform: 'none', fontWeight: 600, letterSpacing: 0 },
  },

  components: {
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: {
          borderRadius: 8,
          transition: 'background-color 150ms, border-color 150ms, color 150ms, transform 80ms',
          '&:active': { transform: 'translateY(1px)' },
        },
        sizeSmall: { minHeight: 32, padding: '4px 12px', fontSize: 13 },
        sizeMedium: { minHeight: 38, fontSize: 14 },
        outlined: {
          borderColor: RULE_STRONG,
          backgroundColor: '#ffffff',
          '&:hover': { borderColor: 'rgba(123, 0, 63, 0.45)', backgroundColor: 'rgba(123, 0, 63, 0.04)' },
        },
      },
    },
    MuiIconButton: {
      styleOverrides: {
        root: { borderRadius: 8 },
      },
    },
    MuiToggleButtonGroup: {
      styleOverrides: {
        root: {
          backgroundColor: '#EFEBED',
          borderRadius: 9,
          padding: 2,
          gap: 2,
        },
        grouped: {
          border: 0,
          borderRadius: '7px !important',
          margin: '0 !important',
        },
      },
    },
    MuiToggleButton: {
      styleOverrides: {
        root: {
          border: 0,
          color: MUTED,
          fontWeight: 600,
          textTransform: 'none',
          letterSpacing: 0,
          lineHeight: 1.2,
          transition: 'background-color 150ms, color 150ms, box-shadow 150ms',
          '&:hover': { backgroundColor: 'rgba(255, 255, 255, 0.65)', color: INK },
          '&.Mui-selected, &.Mui-selected:hover': {
            backgroundColor: '#ffffff',
            color: BRAND,
            boxShadow: '0 1px 2px rgba(32, 27, 30, 0.14), 0 0 0 1px rgba(32, 27, 30, 0.04)',
          },
        },
        sizeSmall: { padding: '5px 11px', fontSize: 13 },
        sizeMedium: { padding: '7px 14px', fontSize: 14 },
      },
    },
    MuiTextField: {
      defaultProps: { size: 'small' },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          borderRadius: 8,
          backgroundColor: '#ffffff',
          '& .MuiOutlinedInput-notchedOutline': { borderColor: RULE_STRONG },
          '&:hover:not(.Mui-focused):not(.Mui-disabled) .MuiOutlinedInput-notchedOutline': { borderColor: '#A39AA0' },
        },
      },
    },
    MuiInputLabel: {
      styleOverrides: {
        root: { color: MUTED },
      },
    },
    MuiMenu: {
      styleOverrides: {
        paper: { boxShadow: FLOATING_SHADOW, borderRadius: 10 },
      },
    },
    MuiPopover: {
      styleOverrides: {
        paper: { boxShadow: FLOATING_SHADOW, borderRadius: 10 },
      },
    },
    MuiAutocomplete: {
      defaultProps: { size: 'small' },
      styleOverrides: {
        paper: { boxShadow: FLOATING_SHADOW, borderRadius: 10 },
      },
    },
    MuiMenuItem: {
      styleOverrides: {
        root: { fontSize: 14, borderRadius: 6, margin: '0 4px' },
      },
    },
    MuiDialog: {
      styleOverrides: {
        paper: { borderRadius: 14, boxShadow: FLOATING_SHADOW },
      },
    },
    MuiAlert: {
      styleOverrides: {
        root: { borderRadius: 10, fontSize: 14, alignItems: 'flex-start' },
        standardInfo: { backgroundColor: '#F1F5FB', color: '#1F3F66', border: '1px solid #DCE6F3' },
        standardWarning: { backgroundColor: '#FDF6E7', color: '#5E4100', border: '1px solid #F3E2BB' },
        standardError: { backgroundColor: '#FCF0F0', color: '#7E1B1B', border: '1px solid #F2D3D3' },
        standardSuccess: { backgroundColor: '#EEF7EE', color: '#0E4D12', border: '1px solid #D3EAD3' },
      },
    },
    MuiAlertTitle: {
      styleOverrides: {
        root: { fontWeight: 600, fontSize: 14, marginBottom: 2 },
      },
    },
    MuiTooltip: {
      defaultProps: { arrow: true, disableInteractive: true },
      styleOverrides: {
        tooltip: { backgroundColor: INK, fontSize: 12.5, lineHeight: 1.45, borderRadius: 6, padding: '6px 9px' },
        arrow: { color: INK },
      },
    },
    MuiSkeleton: {
      styleOverrides: {
        root: { backgroundColor: 'rgba(32, 27, 30, 0.07)' },
      },
    },
    MuiChip: {
      styleOverrides: {
        root: { borderRadius: 6, fontWeight: 600 },
      },
    },
    MuiDivider: {
      styleOverrides: {
        root: { borderColor: RULE },
      },
    },
  },
});

export default theme;
