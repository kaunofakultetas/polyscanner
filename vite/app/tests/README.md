# Frontend tests

The vitest suite of the Polyscanner GUI: every page, component, hook and helper
rendered in jsdom against a fake backend (msw), with no real backend, browser or
network anywhere.

## Running

```sh
../runTests.sh                      # the whole suite, in a throwaway container
../runTests.sh tests/pages          # a folder, a file, or -t "test name"
```

`runTests.sh` builds the builder stage of the production Dockerfile (so
`npm run build` must pass first) and runs vitest in it — the host needs no node.
It gives the container all eight cores and vitest eight workers: the suite is
CPU-bound — whole pages rendered in React's development build — so cores are
what it waits on (see "Speed" below).
While developing, the dev variant of `polyscanner-vite` (Dockerfile.dev, the app
bind-mounted — see docker-compose.yml) is quicker:

```sh
sudo docker exec -it -w /app -e TMPDIR=/app/node_modules/.tmp polyscanner-vite npx vitest run tests/pages/markets.test.jsx
```

(its root filesystem is read-only, so vitest's temp files go under
`node_modules/.tmp` — on disk, ignored by git and docker; not `/dev/shm`, whose
64 MB fill up after a few dozen runs). `npx eslint tests` lints the suite like
the app.

## Layout

| Folder | What lives there |
|---|---|
| `support/` | The harness: `setup.js` (polyfills, the backend double's lifecycle, the per-test slate, `freezeClock`, the console and unhandled-request guards), `render.jsx` (`renderPage`, the app's providers around one element), `app.jsx` (`renderApp`, the whole App — its own module, so a file that renders one component does not load every page), `location.js` (the origin, the location double), `backend/` (the msw server with `given.*`, the default `handlers.js`, `fixtures.js` and the research studies' `edges.js`, the `contract.js` matrix) and `shell/source.js` (the source read as text) |
| `core/` | The app as a whole: the harness smoke test, structural rules (every API call has a handler …), App routing, titles and the session guard |
| `components/` | Shared components: the navbar and its wallet search, the sidebar, widgets, charts, tables, the small `Other/` pieces |
| `hooks/` | The data hooks (`useFetchData`, `useKeysetFeed`, `useStudy`, `useResultTable`, `useDocumentTitle`) |
| `utils/` | The pure helpers: API URLs and errors, number and time formatting, health thresholds, constants |
| `pages/` | One file per page (a folder for the big ones), behaviour plus the backend contract of every endpoint the page reads — the system page's folder also holds its action runner (`useControlAction`) and run tracker (`useJobRunTracker`) |
| `contract/` | The route sweep: every route under every backend failure mode |

## Rules

- **Nothing real.** Every request goes to the msw double. A request no handler
  answers fails the test — add a default handler in
  `support/backend/handlers.js` (a new endpoint in `src/`) or answer it in the
  test with `given.*`. `core/structural.test.js` checks every call in `src/` has
  a default handler.
- **Declare only the deviation.** Default handlers answer the happy path from
  `fixtures.js` and `edges.js`, in the exact shape `swagger.yaml` documents;
  a test overrides one endpoint with `given.json / error / unauthorized / html /
  text / empty / networkError / hang / slow / capture / sequence`. Every
  fixture comes from a builder that returns a fresh copy: take one, edit it
  (`{ ...f.marketDetail(), stats: null }`) and hand it to `given.json`.
- **Routes are named without the prefix.** `given.error('get',
  '/markets/:conditionId', …)` — the double adds `/django/api`, as `apiUrl`
  does in the app.
- **Globals through `vi.stubGlobal`.** The location double (`window.location` —
  the app's hard navigations: the 401 redirect, the login, the logout),
  `navigator.clipboard`, timers — all undone after each test by `setup.js`.
  localStorage is cleared after each test.
- **No bug fixed from here.** A test that finds a defect in `src/` does not
  change `src/`: it pins the defect with `it.fails` (the contract matrix's
  `pins`) and a one-line description, so the suite stays green while the bug is
  on record.
- **Assert what a user sees.** Roles, labels and the English texts
  verbatim; no snapshots, no class names, no implementation internals unless
  the behaviour lives there (a chart's series data is how a chart shows).
- **Console discipline.** React's bug reports (a missing key, a hook order
  change …) fail the test; a test that provokes one on purpose declares it with
  `allowConsoleErrors(/…/)`.

## Practical notes

What the suite learned the hard way:

- **The clock.** The fixtures are timed around `FIXTURE_NOW`; a page that
  shows an age, a countdown or staleness compares against `Date.now()`.
  A test asserting one calls `freezeClock()` (setup.js) — it fakes `Date` only,
  so `waitFor`, timers and the app's polling keep working.
- **Time zone.** The suite runs in Europe/Vilnius (`test.env` in
  vite.config.js): the app's formatters are built once at load, so a per-test
  `TZ` change would come too late.
- **The session.** `renderPage` wraps the element in the real `AuthProvider`,
  which asks `/auth/me`; a page the guard renders gets `authData={f.me()}` as
  App passes it.
- **Hard navigations.** `installLocationDouble` before `renderPage`, or right
  after `renderApp` (before the page's reads answer) — the app navigates hard
  on a 401, after a login and after a logout, and the double records it in
  `navigations`.
- **Dialogs.** An open MUI dialog hides the rest of the page from role queries
  (`aria-hidden`) — read the page behind it with `{ hidden: true }`.
- **Re-rendering.** `renderPage(...).rerender(nextUi)` keeps the frame and the
  page's state.
- **Contract matrix.** `render` may be async (a click that triggers the
  request); `expectQueryError` is the standard `failed` assertion for a page
  that shows the red QueryError alert; the huge-list variant repeats entries
  with equal keys, so React's "two children with the same key" warning there is
  expected — that warning is deliberately not fatal.

- **Speed.** Nearly all of a run is CPU: whole pages rendered in React's
  development build, then read back through the accessibility tree. What
  keeps it fast:
  - a file pays for what it imports — `render.jsx` frames one element,
    `app.jsx` alone imports App.jsx (and with it every page, the DataGrid and
    both chart libraries), so only the tests of the whole application load it;
  - a contract matrix that renders a whole page 21 times gets a file of its
    own, so the runner spreads the matrices over its workers — the research
    pages' root tables live one per file in `pages/edges/*/page-tables/`
    (vitest starts the biggest files first, and a small file that runs for
    minutes would otherwise be left for last);
  - `setup.js` holds React's per-element owner-stack capture at the limit
    React itself falls back at for large renders — the warnings and the
    components they name are unchanged, only the stack trace they carry is
    generic.

## Style

The house style of the app: a file header banner saying what the file covers,
a banner per `describe` group, seven blank lines between sections, two between
tests; test names are sentences about behaviour ("shows the backend's sentence
under the summary"), not method names.
