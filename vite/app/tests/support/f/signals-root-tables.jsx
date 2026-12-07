// -----------------------------------------------------------
//  [*] Test support (area F) — the backend contracts of the
//  five tables the Signals page root reads
//
//  skill_persistence, robustness, freshness, backtest_summary
//  and decay are fetched by the page itself (its headline
//  tiles read them) and handed to the sections that chart
//  them, so their matrices run on the whole page: every
//  failure must reach the screen as the QueryError of each
//  card the table feeds — two for robustness (the
//  per-category card and the robustness card) — while the
//  rest of the page stands; while a table hangs its cards
//  hold their spinner; with the data in, the table's tile
//  shows its number.
//
//  Each table's matrix renders the whole page once per
//  variant, so every table has a test file of its own (in
//  pages/edges/signals/page-tables/): one matrix per file
//  lets the runner spread them over its workers instead of
//  queueing them in one file behind each other.
//
//  Used by:
//    - tests/pages/edges/signals/page-tables/*
// -----------------------------------------------------------

import { configure, screen, within } from '@testing-library/react';
import { expect, vi } from 'vitest';
import { renderPage } from '../render';
import { RESULT_TABLES } from '../backend/edges';
import { describeEndpointContract } from '../backend/contract';
import { card, expectCardErrors, quietCharts } from './edges';
import * as f from '../backend/fixtures';
import Signals from '@/systemPages/AdminPages/Edges/Signals/Signals';


// The page's route
const ROUTE = '/edges/signals';

// Its heading, the frame every variant must leave standing
const TITLE = 'Signals';

// Per table: the cards it feeds and the tile value it gives
// the headline row
const ROOT_TABLES = {
  skill_persistence: [['Does skill persist?'], '0.05–0.14'],
  robustness: [['Where the flow helps: by category', 'Is the result robust?'], '−0.75%'],
  freshness: [['Where the flow helps: by the age of the last trade'], '−0.0074'],
  backtest_summary: [['Return after costs by trading rule'], '−11.5%'],
  decay: [['How much edge is left for a follower'], '≈ 4.6 min'],
};







// -----------------------------------------------------------
// describeSignalsRootTable
// -----------------------------------------------------------
//
// The matrix of one root table, the page rendered as App's
// guard renders it. A full page reads the session, its study
// and its tables and mounts every section before it first
// draws — seconds under jsdom, close to the suite's 5 s wait
// on a loaded machine — so the calling file waits up to 15 s
// and gives a test a minute.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export function describeSignalsRootTable(name) {

  configure({ asyncUtilTimeout: 15000 });
  vi.setConfig({ testTimeout: 60000 });
  const [titles, tileValue] = ROOT_TABLES[name];


  describeEndpointContract({
    path: `/edges/signals/results/${name}`,
    fixture: RESULT_TABLES[`signals/${name}`],
    route: ROUTE,
    render: () => {
      quietCharts();
      renderPage(<Signals authData={f.me()} />, { route: ROUTE, path: ROUTE });
    },
    chrome: () => screen.getByRole('heading', { level: 1, name: TITLE }),
    loaded: async () => { expect(await screen.findByText(tileValue)).toBeInTheDocument(); },
    failed: (says) => expectCardErrors(titles, says),
    loading: () => titles.every((title) => within(card(title)).queryByRole('progressbar')),
  });
}
