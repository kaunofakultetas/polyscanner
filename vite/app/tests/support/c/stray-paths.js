// -----------------------------------------------------------
//  [*] Test support (analysis pages) — answering stray API
//  paths
//
//  The market page builds its sections' routes from the
//  document's own condition_id. When a contract variant feeds
//  it a hostile string there, that id carries a slash (the
//  markup's closing tags), and the candles, trades and
//  smart-money requests land on paths with extra segments —
//  paths the real API answers with its 404, but which no
//  default handler of the double matches, so the harness
//  would fail the test for an unhandled request instead of
//  judging the page.
//
//  answerStrayMarketPaths answers exactly those: any GET
//  under /markets whose shape is not one the API routes (a
//  condition id, optionally followed by candles, trades or
//  smart-money) gets the API's 404 body; every well-formed
//  path falls through to the handlers registered before it —
//  the defaults and the variant under test.
//
//  Used by:
//    - tests/pages/market-detail/contract.test.jsx — the
//      market document's matrix
// -----------------------------------------------------------

import { http, HttpResponse } from 'msw';
import { api, apiError, server, url } from '../backend/server';


// What a market route looks like once the API prefix and
// "/markets/" are cut off — any id, as the double itself
// judges the id's form
const ROUTED = /^[^/]+(\/(candles|trades|smart-money))?$/;







// -----------------------------------------------------------
// answerStrayMarketPaths
// -----------------------------------------------------------
//
// Registers the stray-path answer for the rest of the test
// (the harness' handler reset drops it).
//
// Used by:
//   - the market document's contract matrix — its render
// -----------------------------------------------------------

export function answerStrayMarketPaths() {
  server.use(http.get(url(api('/markets/*')), ({ request }) => {
    const rest = decodeURIComponent(new URL(request.url).pathname).slice(api('/markets/').length);
    return ROUTED.test(rest) ? undefined : HttpResponse.json(apiError('not found'), { status: 404 });
  }));
}
