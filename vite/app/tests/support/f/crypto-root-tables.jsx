// -----------------------------------------------------------
//  [*] Test support (area F) — the backend contracts of the
//  six tables the CryptoUpDown page root reads
//
//  q1_calibration, q1_scores, q2_event_response,
//  q2_stale_fills, q5_test and fees_daily are fetched by the
//  page itself (its headline tiles read them) and handed to
//  the sections that chart them, so their matrices run on
//  the whole page: every failure must reach the screen as the
//  QueryError of the chart card(s) the table feeds — three
//  cards for the rule's q5_test — while the rest of the page
//  stands; while a table hangs its cards hold their spinner;
//  with the data in, the table's headline tile shows its
//  number. A q5_test whose rows lack the slice column (every
//  row of the null, swapped, huge and hostile variants)
//  leaves the rule's month and asset views empty, the page
//  standing.
//
//  Each table's matrix renders the whole page once per
//  variant, so every table has a test file of its own (in
//  pages/edges/crypto-updown/page-tables/): one matrix per file
//  lets the runner spread them over its workers instead of
//  queueing them in one file behind each other.
//
//  Used by:
//    - tests/pages/edges/crypto-updown/page-tables/*
// -----------------------------------------------------------

import { configure, screen, within } from '@testing-library/react';
import { expect, vi } from 'vitest';
import { renderPage } from '../render';
import { RESULT_TABLES } from '../backend/edges';
import { describeEndpointContract } from '../backend/contract';
import { card, expectCardErrors, quietCharts } from './edges';
import * as f from '../backend/fixtures';
import CryptoUpDown from '@/systemPages/AdminPages/Edges/CryptoUpDown/CryptoUpDown';


// The page's route
const ROUTE = '/edges/crypto-updown';

// Its heading, the frame every variant must leave standing
const TITLE = 'Crypto Up/Down';

// Per table: the cards it feeds and the tile value it gives
// the headline row
const ROOT_TABLES = {
  q1_calibration: [['Calibration: market vs fair value'], '0.1 pp'],
  q1_scores: [['Does the fair value beat the market?'], '4 of 5'],
  q2_event_response: [['How fast the price catches up with Binance'], '~3.5 / 3.6 s'],
  q2_stale_fills: [['Who picks off the stale quotes'], '+21.0%'],
  q5_test: [['Return by delay', 'Does the edge last?', 'By asset'], '+17.1% / +6.4%'],
  fees_daily: [['Fee regimes from the fill tape'], 'B from 2026-03-31'],
};







// -----------------------------------------------------------
// describeCryptoRootTable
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

export function describeCryptoRootTable(name) {

  configure({ asyncUtilTimeout: 15000 });
  vi.setConfig({ testTimeout: 60000 });
  const [titles, tileValue] = ROOT_TABLES[name];


  describeEndpointContract({
    path: `/edges/crypto_updown/results/${name}`,
    fixture: RESULT_TABLES[`crypto_updown/${name}`],
    route: ROUTE,
    render: () => {
      quietCharts();
      renderPage(<CryptoUpDown authData={f.me()} />, { route: ROUTE, path: ROUTE });
    },
    chrome: () => screen.getByRole('heading', { level: 1, name: TITLE }),
    loaded: async () => { expect(await screen.findByText(tileValue)).toBeInTheDocument(); },
    failed: (says) => expectCardErrors(titles, says),
    loading: () => titles.every((title) => within(card(title)).queryByRole('progressbar')),
  });
}
