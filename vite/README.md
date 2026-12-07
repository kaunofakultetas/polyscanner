# Polyscanner Frontend (Vite + React)

The web GUI of the Polyscanner Polymarket analysis platform: a single-page React 19 application built with Vite 7,
MUI 7 (+ the MUI X DataGrid) and Tailwind CSS v4, served as static files by Caddy in production. Every page except
`/login` needs an administrator session; the app talks only to the Django JSON API on its own origin under
`/django/api/...` (the `polyscanner-endpoint` ingress routes `/django/*` to the API and everything else here).

UI texts, identifiers and comments are all English. The code follows the KNF house style
(`.claude/skills/house-comments`, JavaScript rules): banner comments, a "Split into (root component last)" table in
every multi-component file, flat files of small top-level `function` components, the 7-blank-line section rhythm.

<br/>

## Folder layout

```
vite/
├── Dockerfile           # Prod image: npm run build → static files served by Caddy
├── Dockerfile.dev       # Dev image: runs the Vite dev server (hot reload)
├── Caddyfile            # Caddy config of the prod image (SPA fallback, cache headers)
├── runTests.sh          # Regression tests: the builder stage of Dockerfile + vitest, in a throwaway container
└── app/
    ├── index.html       # HTML entry point
    ├── vite.config.js   # Plugins, '@' → src alias, dev server on 0.0.0.0:80, vendor chunks, the vitest block
    ├── eslint.config.js # Lint rules (npm run lint)
    ├── jsconfig.json    # The '@' alias for editors
    ├── public/          # favicon.svg, manifest, self-hosted Archivo + IBM Plex Mono fonts, VU KnF artwork (img/)
    ├── tests/           # The vitest suite against an msw double of the API — see tests/README.md
    └── src/
        ├── main.jsx               # React entry point
        ├── App.jsx                # Router + the session guard (see Routes)
        ├── globals.css            # Tailwind, design tokens (neutrals, status), fonts, base, `figure` utility
        ├── theme.js               # MUI theme (VU burgundy rgb(123,0,63), cssVariables, control overrides)
        ├── providers.jsx          # ThemeProvider + CssBaseline
        ├── auth/AuthProvider.jsx  # Session state from GET /django/api/auth/me
        ├── hooks/                 # useFetchData (GET, polling, 401 → /login), useKeysetFeed ("load more"),
        │                          # useStudy / useResultTable (edges API), useDocumentTitle
        ├── utils/                 # api (URLs, POST, errors), format (money, %, pp, ¢), timestamps
        │                          # (UTC → local), health (thresholds), constants (labels, EDGE_SECTIONS)
        ├── components/
        │   ├── Navbar/            # White top bar: brand, wallet search, health pill, logout, phone menu
        │   ├── Admin/             # Sidebar (the burgundy spine, house fly-over rail), Widget/Panel, Widget/StatTile
        │   ├── Charts/            # ChartCard (+ table view), CandleChart (lightweight-charts), LineChart,
        │   │                      # BarChart, CalibrationChart, DotWhiskerChart (recharts), chartTheme
        │   ├── DataTable/         # Plain styled table (small lists, chart table views)
        │   ├── Tables/FillsTable/ # On-chain fills with keyset "load more"
        │   ├── DatagridCustomComponents/  # Shared DataGrid styling + EmptyState overlay
        │   ├── Markdown/          # Research reports (react-markdown + remark-gfm, no raw HTML)
        │   └── Other/             # PageTitle, EmptyState, QueryError, StatusChip, HexId, SignedValue,
        │                          # Meter, ConfirmDialog, UniversalModal, IOSSwitch, FilterSelect,
        │                          # StaleChip (price freshness), SkillTierChip (Top 1 % / Top 5 % / bottom 5 %),
        │                          # ArchetypeChip (trader archetypes), UpdownFlags / UpdownFeed (live up/down), …
        └── systemPages/
            ├── PublicPages/Login/ # The only public page
            └── AdminPages/        # AdminPageLayout + every signed-in page (see Routes); Edges/ holds the
                                   # research pages, each a root file + one folder per section, with the
                                   # shared EdgePage frame, SectionHeading, StudyFilterBar, StudyReport,
                                   # ResultTableBrowser and edgeLabels (the research vocabulary)
```

<br/>

## Routes

All routing is client-side (`react-router-dom`), declared in `src/App.jsx`. On load `AuthProvider` calls
`GET /django/api/auth/me` once; without a session every page redirects to `/login?next=<page>`, and any API call
answering 401 later does the same (the data hooks).

| Route | Page | Data |
|---|---|---|
| `/login` | Sign-in card (opening it also logs out) | `POST /auth/login`, `POST /auth/logout` |
| `/` | **Overview** — pipeline health tiles, backfill progress with measured speed, key numbers, the Edges teaser with the newest findings and the scanner's readiness (every 15 s) | `/health`, `/control/overview`, `/edges`, `/signals` |
| `/markets` | **Markets** — search / category / status / sort in the URL, server-paginated grid | `/markets` |
| `/markets/:conditionId` | One market: header, stats, hourly candles, top holders, **Smart money** (skilled wallets' positions and flows, always with the research verdict and the price's staleness), recent fills | `/markets/<id>`, `/candles`, `/smart-money`, `/trades` |
| `/wallets/:address` | One wallet: profile with archetype, skill-tier and "Informed" chips, results (PnL / ROI net of on-chain fees — footnote), scores (the skill t-statistic and the informedness t-statistic of the +1 h taker markout, main + crypto up/down, with percentiles, tiers and samples; "—" until computed), positions (server pages; when ranking a huge wallet by PnL times out the grid switches to the latest and says so), fills | `/wallets/<a>`, `/wallets/<a>/trades` |
| `/leaderboard` | **Leaderboard** — metric switch (PnL, ROI, volume, skill, crypto skill, informedness, crypto informedness), category / archetype / skill-tier / min-markets filters, tier and archetype chips, top-10 chart, the fee footnote | `/leaderboard` |
| `/edges` | **Edges** — the five research areas, published or "Study in progress" | `/edges` |
| `/edges/calibration` | Calibration study: verdict, headline tiles, live deviations (with the measured taker fee), reliability diagram, horizons, favorite–longshot returns, "Yes" bias, trend, strategy verdict, full report | `/edges/calibration`, its `/results/*`, `/live` |
| `/edges/crypto-updown` | Crypto up/down study: verdict ("measured, not tradable without sub-second infrastructure"), six tiles (the fee tile labelled V1 era — since V2 fees come from chain fills), the **live windows** table (every 3 s: asset / horizon filters, Binance move, calibrated fair value vs the last market price with its age, the gap, flag chips, identification method, the Binance feed per symbol; a price older than 10 s is stale — its gap faded and its age marked; ambiguous starts tinted with FV and gap faded; cards instead of the table below 1024 px; the **blend** forecast (market + fair value) as its own column once a nightly fit is adopted, otherwise a note that none is; "a prediction and monitor, not an automatic trade"), the **daily efficiency monitor** (per day × asset × horizon: absorption of fair-value jumps after 2 / 4 / 6 / 30 s, pick-off cost and return per $, mispriced taker shares at 0.05 / 0.20 against the study's TEST values; empty state until the first nightly run), a sticky horizon × TRAIN / TEST filter with jump links; validation vs Binance, fair value vs market (Q1), latency and stale quotes (Q2), the best rule as a latency race (Q5), biases (Q3), wallets (Q4), V1-era fee regimes recovered from the tape, how chain-only markets are identified (study `updown_identify`, with its own report), coverage, all 34 result tables, report | `/edges/crypto_updown`, `/edges/updown_identify`, their `/results/*`, `/updown/live`, `/updown/efficiency` |
| `/edges/crypto-updown/window/:conditionId` | One up/down window (the old `/langas/` path redirects here) (a row of the live table): FV_cal vs the market's last price on one probability axis with the outcome marked, the Binance price vs the open level, tiles, identification and FV parameters; re-read every 5 s while open, every minute until resolved | `/updown/windows/<id>` |
| `/edges/signals` | Signals (smart-money) study: verdict ("analytics, not a strategy"), six tiles, the live **smart-money scanner**, a sticky family × period filter; where the flow helps (freshness — the key chart), the model ladder, flow features, skill persistence, information decay, the backtest after costs (the look-ahead `*_naive` runs shown only as a documented mistake), robustness, result tables, report | `/edges/signals`, its `/results/*`, `/signals` |
| `/edges/smart-money` | Skill study (`skill` — the score behind the wallet pages' skill t-statistic): verdict ("skill is real but rare, and a weak signal about outcomes"), four tiles, a universe filter (outside / inside crypto up/down); who funds whom (PnL by turnover / maker-share tier with CIs), skill vs luck (t > 2 real vs bootstrap null, the share of genuinely skilled wallets) and how much history it takes, persistence (top 100 / 1,000 next-quarter ROI, selection vs 2026 hold-out) and the current top wallets, result tables, report | `/edges/skill`, its `/results/*` |
| `/edges/traders` | Trader taxonomy (`traders`): verdict, tiles, a group filter; the ten archetypes (PnL per wallet with CIs, profiles and the production rule behind each chip), markouts by archetype (taker / maker), the insider test (win rate over price by freshness × stake — `insider_like` is ex post, not a signal), 50 result tables, report | `/edges/traders`, its `/results/*` |
| `/system` | **System** — streams (pause / resume, retry segments), the **crypto up/down health** card (identification coverage by method and unknown creators, creation lead, Binance proxy agreement, the Binance daemon and feed, the identify / learn jobs; every minute), jobs (enable, run now with live progress), run history with output, maintenance (compression, candles, reconciliation), reconciliation history, config, audit log (every 10 s) | `/control/*`, `/updown/health` |

Every control action goes through one confirmation dialog (dangerous ones — pausing a live tail, flipping
compression — need their name typed), reports its result in a toast and refreshes the panels; queued job runs are
followed `requested → running → ok / failed`.

While the analytics aggregates bootstrap the API answers `ready: false`; every affected list and panel explains the
wait instead of showing an empty table.

<br/>

## Design

The look is decided in two files — `src/globals.css` (Tailwind tokens) and `src/theme.js` (the MUI half) — and
carried by a handful of shared components, so a page rarely styles itself:

- **The VU burgundy is the spine, not paint.** `#7B003F` (the Vilnius University seal's own color) fills the
  navigation spine down the left edge — the university seal on the rail, the faculty's name beside it when open —
  and marks primary actions, links and outcome 1. The house pink `#E64164` is the one accent: the lit navigation row,
  the keyboard focus ring. The login page opens on the burgundy field with the Kaunas Faculty lockup and the seal as
  a watermark.
- **A quiet work surface.** A warm mist canvas (`#F4F2F3`) under white panels drawn with a hairline, no shadows;
  Tailwind's gray scale is replaced by warm neutrals measured for contrast (gray-500 is 5.2:1 on white). Titles are
  words — no icon in front of a panel title or a figure.
- **Figures set as type.** `StatTile` is a key figure, not a card: a thin ink rule, the label, the number in Archivo
  widened to 112 % with tabular figures (the `figure` utility), one grey context line.
- **One family.** Archivo (a grotesque with a width axis) for all text — tables can run narrower, figures wider —
  and IBM Plex Mono for identifiers only (addresses, hashes, job names). Sentence case everywhere, buttons included.
- **The odds bar.** `OddsBar` draws a market's price the way a prediction market reads it — one bar split at the
  "Yes" price — beside the price in the market list and under a market's last price.
- **Research pages read like papers.** `VerdictPanel` sets a study's conclusion as an abstract (the burgundy rule, the
  verdict in reading type); `SectionHeading` opens each chapter with a hairline, the title and the study question's
  tag.

<br/>

## Libraries

| Library | Why |
|---|---|
| MUI 7 + MUI X DataGrid 8 | House standard (fisingas, tracer); server pagination with unknown totals for markets / positions |
| Tailwind CSS v4 (`@tailwindcss/vite`) | House layout layer; the MUI palette is bridged into Tailwind tokens (`globals.css`) |
| lightweight-charts 5 | Canvas candlesticks: smooth pan / zoom over thousands of hourly candles, a separate volume pane |
| recharts 3 | Everything else (lines with CI bands, bars with error bars, calibration and dot-whisker plots) — the house charting library of jauka / tracer |
| react-markdown + remark-gfm | Renders the studies' GFM reports (tables) without raw HTML |
| axios, react-router-dom 7, react-hot-toast | As in the reference app |

Chart colors come from one validated palette (`src/components/Charts/chartTheme.js` — the brand rose first, no violet); every chart card has a table
view, so no value is hover-only.

<br/>

## Development

The host runs docker only — never install node or npm on it. One-off npm commands run in a throwaway container with
the same node image as the Dockerfile:

```bash
docker run --rm --user 1000:1000 -e HOME=/tmp -e npm_config_cache=/tmp/.npm \
  -v "$PWD/vite/app:/app" -w /app node:24.22.1 sh -c "npm install && npm run build"
```

For hot reload, switch the `polyscanner-vite` service in `docker-compose.yml` to the lines marked `# Dev`
(`Dockerfile.dev`, the `./vite/app:/app` volume, the scratch tmpfs and the `external` network for `npm install`), then:

```bash
docker compose up -d --build polyscanner-vite
```

The container runs `npm install && npm run dev`; the Vite dev server listens on port 80 and the Caddy endpoint proxies
to it exactly as in production.

<br/>

## Production

The default `docker-compose.yml` configuration (lines marked `# Prod`):

```bash
docker compose up -d --build polyscanner-vite
```

`Dockerfile` builds the app (`npm run build`) in a Debian `node:24.22.1` stage — the image `Dockerfile.dev` runs; the
test suite, which `runTests.sh` runs in that stage, is about 30 % faster on it than on alpine — then copies `dist/`
into a `caddy:2.11-alpine` image (user 1000:1000, read-only, isolated network only). `vite/Caddyfile` serves the files
with an SPA fallback to `index.html`, caches the content-hashed `/assets/*` for a year and makes browsers revalidate
everything else, so a redeploy is picked up on the next page load.

<br/>

## Tests

The regression suite lives in `app/tests/` (vitest, jsdom, Testing Library, msw): every page, component, hook and
helper against a double of the API whose answers follow `swagger.yaml`, plus structural rules read from the source
(every API call has a handler, the route table, the session guard) and a sweep of every route under every backend
failure. `vite/runTests.sh` builds the builder stage of `Dockerfile` — so the production build must pass first — and
runs the suite in a throwaway container without a network, on all eight cores with eight vitest workers; arguments go
to vitest. `npm run lint` lints the app and the suite. `app/tests/README.md` has the rules, the layout and the
practical notes.
