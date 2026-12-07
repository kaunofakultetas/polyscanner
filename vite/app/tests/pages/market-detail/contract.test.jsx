// -----------------------------------------------------------
//  [*] Tests — Market page: the backend contract of its four
//  reads
//
//  Every response variant against each endpoint the market
//  page reads, the other three answering their happy path,
//  the page at /markets/{open market}:
//
//    /markets/{id}              — its 404 is the page's own
//                                 "Market not found", every
//                                 other failure the red
//                                 QueryError under the
//                                 breadcrumb; its loading
//                                 the "Loading the market…"
//                                 spinner
//    /markets/{id}/candles      — the QueryError inside the
//                                 candle card, its spinner
//    /markets/{id}/trades       — the QueryError in place of
//                                 the fills table, its spinner
//    /markets/{id}/smart-money  — the QueryError in the smart
//                                 money panel, its spinner
//
//  The breadcrumb stands in every state; the heading once the
//  document is in. The chart library is the recording double
//  (support/c/lightweight-charts). A hostile document sends
//  the sections to paths no API routes — answered with the
//  API's 404 (support/c/stray-paths).
// -----------------------------------------------------------

import { beforeEach, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { describeEndpointContract, expectQueryError, SAYS } from '../../support/backend/contract';
import { renderRouted } from '../../support/c/router';
import { section } from '../../support/c/reading';
import { answerStrayMarketPaths } from '../../support/c/stray-paths';
import { resetCharts } from '../../support/c/lightweight-charts';
import * as f from '../../support/backend/fixtures';
import MarketDetail from '@/systemPages/AdminPages/MarketDetail/MarketDetail';

vi.mock('lightweight-charts', () => import('../../support/c/lightweight-charts'));

beforeEach(() => {
  resetCharts();
});


// Where the page stands for every variant
const ROUTE = `/markets/${f.MARKET_OPEN}`;







// -----------------------------------------------------------
// renderMarket
// -----------------------------------------------------------
//
// Mounts the page on its route pattern at the open market, as
// the guard renders it.
//
// Used by:
//   - every matrix below
// -----------------------------------------------------------

const renderMarket = () => renderRouted(<MarketDetail authData={f.me()} />, { route: ROUTE, path: '/markets/:conditionId' });







// -----------------------------------------------------------
// breadcrumb
// -----------------------------------------------------------
//
// The "Breadcrumb" navigation above the heading — there in
// every state of the page, loading and failures included.
//
// Used by:
//   - the document's matrix — its chrome
// -----------------------------------------------------------

const breadcrumb = () => screen.getByRole('navigation', { name: 'Breadcrumb' });







// -----------------------------------------------------------
// title
// -----------------------------------------------------------
//
// The question's heading, there once the document is in.
//
// Used by:
//   - the sections' matrices — their chrome
// -----------------------------------------------------------

const title = () => screen.getByRole('heading', { level: 1, name: f.QUESTION_OPEN });







// -----------------------------------------------------------
// GET /markets/{id}
// -----------------------------------------------------------
//
// The document every section stands on: its 404 is the page's
// own, every other failure the QueryError under the
// breadcrumb.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/markets/:conditionId',
  fixture: f.marketDetail(f.MARKET_OPEN),
  route: ROUTE,
  render: () => {
    answerStrayMarketPaths();
    return renderMarket();
  },
  chrome: breadcrumb,
  loaded: async () => {
    expect(await screen.findByRole('heading', { level: 1, name: f.QUESTION_OPEN })).toBeInTheDocument();
  },
  failed: async (says) => {
    if (says.summary === SAYS.notFound) {
      expect(await screen.findByText('Market not found')).toBeInTheDocument();
      return;
    }
    await expectQueryError(says);
  },
  loading: () => screen.queryByText('Loading the market…'),
});







// -----------------------------------------------------------
// GET /markets/{id}/candles
// -----------------------------------------------------------
//
// The candle card's own read, the document and the other
// sections answering normally.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/markets/:conditionId/candles',
  fixture: f.candleSeries(f.MARKET_OPEN),
  route: ROUTE,
  render: () => renderMarket(),
  chrome: title,
  loaded: async () => {
    await screen.findByRole('heading', { level: 2, name: 'Hourly candles' });
    expect(await within(section('Hourly candles')).findByText('40.8¢')).toBeInTheDocument();
  },
  failed: async (says) => {
    await screen.findByRole('heading', { level: 2, name: 'Hourly candles' });
    const card = section('Hourly candles');
    expect(await within(card).findByText(says.summary)).toBeInTheDocument();
    if (says.detail) expect(within(card).getByText(says.detail)).toBeInTheDocument();
  },
  loading: () => within(section('Hourly candles')).queryByRole('progressbar'),
});







// -----------------------------------------------------------
// GET /markets/{id}/trades
// -----------------------------------------------------------
//
// The fills table's first page, the rest of the page loaded.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/markets/:conditionId/trades',
  fixture: f.marketTrades(f.MARKET_OPEN),
  route: ROUTE,
  render: () => renderMarket(),
  chrome: title,
  loaded: async () => {
    expect(await screen.findByText('Showing 5 fills · 2026-10-19 15:00 – 2026-10-26 14:00')).toBeInTheDocument();
  },
  failed: async (says) => {
    await screen.findByRole('heading', { level: 2, name: 'Latest fills' });
    const panel = section('Latest fills');
    expect(await within(panel).findByText(says.summary)).toBeInTheDocument();
    if (says.detail) expect(within(panel).getByText(says.detail)).toBeInTheDocument();
  },
  loading: () => within(section('Latest fills')).queryByRole('progressbar'),
});







// -----------------------------------------------------------
// GET /markets/{id}/smart-money
// -----------------------------------------------------------
//
// The smart-money panel's read, the rest of the page loaded.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/markets/:conditionId/smart-money',
  fixture: f.smartMoney(f.MARKET_OPEN),
  route: ROUTE,
  render: () => renderMarket(),
  chrome: title,
  loaded: async () => {
    expect(await screen.findByText('Skilled (top 5%)')).toBeInTheDocument();
  },
  failed: async (says) => {
    await screen.findByRole('heading', { level: 2, name: 'Smart money' });
    const panel = section('Smart money');
    expect(await within(panel).findByText(says.summary)).toBeInTheDocument();
    if (says.detail) expect(within(panel).getByText(says.detail)).toBeInTheDocument();
  },
  loading: () => within(section('Smart money')).queryByText('Loading the smart-money data…'),
});
