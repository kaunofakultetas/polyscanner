// -----------------------------------------------------------
//  [*] Providers — MUI theme wrapper
//
//  Wraps the app in the MUI ThemeProvider (theme built by
//  src/theme.js) and resets browser styles with CssBaseline
//  (which also paints the body in the grey page plane).
//
//  Every page, the login page included, renders inside the
//  theme — the login card's fields focus in the brand
//  burgundy through primary.main, so no page needs its own
//  field styling.
//
//  The app is light-only (no dark mode), so there is no
//  color-mode context here.
// -----------------------------------------------------------

import { ThemeProvider } from '@mui/material/styles';
import CssBaseline from '@mui/material/CssBaseline';
import theme from '@/theme';







// -----------------------------------------------------------
// Providers (default export)
// -----------------------------------------------------------
//
// The theme + baseline pair around everything the router
// renders.
//
// Used by:
//   - App.jsx — wraps AppRoutes
// -----------------------------------------------------------

export default function Providers({ children }) {
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      {children}
    </ThemeProvider>
  );
}
