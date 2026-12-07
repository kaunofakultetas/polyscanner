// -----------------------------------------------------------
//  [*] Test support — the SPA's source, read as text
//
//  App.jsx declares its routes as JSX inside AppRoutes, not as
//  an exported object — so the structural rules and the route
//  sweep read them from the source text: every <Route> with
//  its path, the page it renders and whether the session
//  guard wraps it, and the page modules App.jsx imports. A
//  small scanner, not a JSX parser: it reads the shapes
//  App.jsx uses and THROWS on anything it cannot read, so a
//  reshaped App.jsx fails loudly instead of yielding an empty
//  table every rule would pass over.
//
//  Split into:
//
//    APP_ROOT / SRC    — where the app and its source live
//    readSource        — one file as text
//    sourceFiles       — every .js / .jsx / .mjs under a folder
//    withoutComments   — code with the comments blanked out
//    routeTags         — the <Route> tags of a JSX text
//    appRoutes         — every route of App.jsx
//    pageImports       — the page modules App.jsx imports
//
//  Used by:
//    - core/structural.test.js — every rule
//    - core/app.test.jsx, contract/route-sweep.test.jsx — the
//      route table they must cover
// -----------------------------------------------------------

import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';


// vitest runs from vite/app (the container's /app)
export const APP_ROOT = process.cwd();
export const SRC = join(APP_ROOT, 'src');







// -----------------------------------------------------------
// readSource / sourceFiles
// -----------------------------------------------------------
//
// readSource reads one file, named by its path under
// vite/app, as text. sourceFiles reads every .js, .jsx and
// .mjs file under a folder — src unless told otherwise — each
// with its path relative to vite/app and its text.
//
// Used by:
//   - appRoutes / pageImports (below)
//   - core/structural.test.js
// -----------------------------------------------------------

export const readSource = (path) => readFileSync(join(APP_ROOT, path), 'utf8');

const walk = (dir) => readdirSync(dir).flatMap((name) => {
  const full = join(dir, name);
  return statSync(full).isDirectory() ? walk(full) : [full];
});

export const sourceFiles = (dir = SRC) => walk(dir)
  .filter((full) => /\.(jsx?|mjs)$/.test(full))
  .map((full) => ({ file: relative(APP_ROOT, full), code: readFileSync(full, 'utf8') }));







// -----------------------------------------------------------
// withoutComments
// -----------------------------------------------------------
//
// Blanks out block and line comments (a "//" right after a
// colon is a URL's, not a comment) — a banner that names a
// call or a route must not count as code.
//
// Used by:
//   - appRoutes, pageImports (below)
//   - core/structural.test.js — the call and storage scans
// -----------------------------------------------------------

export const withoutComments = (code) => code
  .replace(/\/\*[\s\S]*?\*\//g, '')
  .replace(/(^|[^:])\/\/.*$/gm, '$1');







// -----------------------------------------------------------
// routeTags
// -----------------------------------------------------------
//
// Every <Route> tag of a JSX text, in order, with its
// attribute text and whether it closes itself. A tag ends at
// the first ">" outside braces and quotes — a route's element
// attribute holds a JSX element, ">" and all. A <Routes> tag
// is never taken for one.
//
// Used by:
//   - appRoutes (below)
// -----------------------------------------------------------

function routeTags(jsx) {

  const tags = [];

  for (let i = 0; i < jsx.length; i += 1) {
    if (!jsx.startsWith('<Route', i) || !/[\s/>]/.test(jsx[i + 6])) continue;

    let depth = 0;
    let quote = null;
    let end = i + 6;
    for (; end < jsx.length; end += 1) {
      const c = jsx[end];
      if (quote) {
        if (c === quote) quote = null;
      } else if (c === '"' || c === "'" || c === '`') {
        quote = c;
      } else if (c === '{') {
        depth += 1;
      } else if (c === '}') {
        depth -= 1;
      } else if (c === '>' && depth === 0) {
        break;
      }
    }

    const attrs = jsx.slice(i + 6, end);
    tags.push({ attrs: attrs.trim(), selfClosing: attrs.trimEnd().endsWith('/') });
    i = end;
  }

  return tags;
}







// -----------------------------------------------------------
// appRoutes
// -----------------------------------------------------------
//
// Every <Route> of App.jsx in declaration order, each with its
// path, the page component it renders, and whether the
// session guard wraps it — an element written secured(Page)
// is guarded, a plain <Page /> element is public. The route
// table is flat (no nested routes, no index routes), and a
// route tag in any other shape throws.
//
// Used by:
//   - core/structural.test.js — the route rules
//   - core/app.test.jsx, contract/route-sweep.test.jsx — the
//     routes they visit
// -----------------------------------------------------------

export function appRoutes() {

  const app = withoutComments(readSource('src/App.jsx'));
  const tags = routeTags(app);
  if (tags.length === 0) throw new Error('no <Route> found in src/App.jsx — has the route table moved?');
  if (app.includes('</Route>') || tags.some((tag) => !tag.selfClosing)) throw new Error('nested <Route> in src/App.jsx — appRoutes reads a flat table only');

  return tags.map(({ attrs }) => {
    const path = attrs.match(/\bpath="([^"]*)"/)?.[1];
    const guarded = attrs.match(/\belement=\{secured\((\w+)\)\}/)?.[1];
    const plain = attrs.match(/\belement=\{<(\w+)\s*\/>\}/)?.[1];
    if (!path || !(guarded || plain)) throw new Error(`a <Route> appRoutes cannot read: <Route ${attrs}/>`);
    return { path, element: guarded ?? plain, secured: Boolean(guarded) };
  });
}







// -----------------------------------------------------------
// pageImports
// -----------------------------------------------------------
//
// Every page module App.jsx imports — the name it is imported
// under and its module path under src/systemPages, read from
// the default imports of '@/systemPages/…'. A static import is
// the only form the route table uses.
//
// Used by:
//   - core/structural.test.js
// -----------------------------------------------------------

export function pageImports() {
  const app = withoutComments(readSource('src/App.jsx'));
  return [...app.matchAll(/^import (\w+) from '@\/systemPages\/([^']+)';$/gm)].map(([, name, module]) => ({ name, module }));
}
