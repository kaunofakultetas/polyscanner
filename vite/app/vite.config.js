// -----------------------------------------------------------
//  [*] Vite configuration
//
//  Plugins:
//    - react       — JSX + fast refresh
//    - tailwindcss — Tailwind v4 (no tailwind.config file)
//
//  Also sets up:
//    - '@' → src alias (matches imports like '@/hooks/...';
//      jsconfig.json mirrors it for the editor)
//    - dev server on 0.0.0.0:80 so the Docker dev container
//      (polyscanner-vite, Dockerfile.dev) is reachable
//      through the Caddy endpoint
//    - vendor chunks: the big libraries (MUI, the DataGrid,
//      the two chart libraries, markdown) are split into
//      their own bundles, so an app-only redeploy leaves them
//      in the browser cache (vite/Caddyfile caches /assets/*
//      for a year)
//    - the vitest block: jsdom, the tests/ tree, the shared
//      setup file (jest-dom matchers, the msw backend double,
//      browser API polyfills) and the coverage scope. Tests
//      run inside Docker only — see ../runTests.sh and
//      tests/README.md
// -----------------------------------------------------------

import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
  ],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
  },
  server: {
    host: '0.0.0.0',
    port: 80,
    allowedHosts: true,
  },
  build: {
    // The MUI chunk alone is ~600 kB minified (~180 kB over
    // the wire) — expected, not a regression worth a warning
    chunkSizeWarningLimit: 900,
    rollupOptions: {
      output: {
        manualChunks: {
          react: ['react', 'react-dom', 'react-router-dom'],
          mui: ['@mui/material', '@emotion/react', '@emotion/styled'],
          datagrid: ['@mui/x-data-grid'],
          charts: ['recharts', 'lightweight-charts'],
          markdown: ['react-markdown', 'remark-gfm'],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.{js,jsx}'],
    setupFiles: ['tests/support/setup.js'],
    // The app shows every time in the browser's zone through
    // formatters built once at load — the suite runs in the
    // users' zone, so an asserted time is the one they see
    env: { TZ: 'Europe/Vilnius' },
    // MUI and the DataGrid render slowly under jsdom, and the
    // contract matrices mount a page many times per file
    testTimeout: 20000,
    hookTimeout: 20000,
    css: false,
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{js,jsx}'],
      exclude: ['src/main.jsx'],
      reportsDirectory: 'coverage',
    },
  },
});
