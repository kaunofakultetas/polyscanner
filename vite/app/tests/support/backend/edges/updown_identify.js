// -----------------------------------------------------------
//  [*] Test support — the updown_identify study's result tables
//
//  The tables of the identification study of the chain-only
//  up/down markets — the census, the creation lead, the
//  registry's accuracy and the time to identify: each as
//  its name, the columns of its CSV in
//  research/updown_identify/results/ and a handful of rows
//  in their range. edges.js turns them into the API's
//  answers.
//
//  The census runs from the April registry covering every
//  creator to the day it recognises none of them (new
//  accounts since August); the methods cover the three
//  chain-only horizons unevenly, as the study does — slot
//  elimination is measured on 15 min only, co-movement keeps
//  two points of its curve. Tables are listed by name, the
//  order the API lists them in.
//
//  Used by:
//    - edges.js — RESULT_TABLES, the study's table list
//    - the crypto up/down page's identification tests
// -----------------------------------------------------------







// -----------------------------------------------------------
// TABLES
// -----------------------------------------------------------
//
// The study's tables, each its name, its CSV's columns and
// its rows — by name, as the API lists them.
//
// Used by:
//   - edges.js — RESULT_TABLES
// -----------------------------------------------------------

export const TABLES = [
  ['census_daily',
    ['slot_utc', 'markets', 'accounts', 'known_markets', 'known_accounts'],
    [
      ['2026-05-04 00:00', 21, 21, 21, 21.0],
      ['2026-05-04 12:00', 21, 21, 21, 21.0],
      ['2026-08-06 12:00', 31, 27, 21, 21.0],
      ['2026-08-14 00:00', 105, 56, 21, 21.0],
      ['2026-09-27 12:00', 24, 24, 0, 0.0],
    ]],

  ['creation_lead',
    ['period', 'horizon', 'p0', 'p0.1', 'p1', 'p5', 'p50', 'p95', 'p99', 'p99.9', 'p100', 'n'],
    [
      ['test', '15m', 85160.0, 85734.0, 85940.0, 86004.0, 86054.0, 86070.0, 86072.0, 86072.0, 86074.0, 9180],
      ['test', '4h', 86002.0, 86002.0, 86002.0, 86034.0, 86060.0, 86070.0, 86074.0, 86074.0, 86074.0, 574],
      ['test', '5m', 85082.0, 85737.198, 85938.0, 86002.0, 86054.0, 86070.0, 86072.0, 86072.0, 86074.0, 27534],
      ['train', '15m', 85762.0, 85938.0, 86002.0, 86011.0, 86064.0, 86071.0, 86073.0, 86075.0, 86075.0, 7075],
    ]],

  ['identify_registry',
    ['horizon', 'asset', 'n', 'series_ok', 'ok', 'flagged', 'ok_unflagged', 'series_accuracy', 'exact_accuracy', 'exact_accuracy_unflagged', 'exact_lo', 'exact_hi', 'series_lo', 'series_hi'],
    [
      ['15m', 'BTC', 1311, 1311, 1310, 2, 1309, 1.0, 0.9992, 1.0, 0.9957, 0.9999, 0.9971, 1.0],
      ['all', 'all', 37288, 37288, 37218, 112, 37176, 1.0, 0.9981, 1.0, 0.9976, 0.9985, 0.9999, 1.0],
    ]],

  ['time_to_identify',
    ['method', 'horizon', 'seconds_from_start_median', 'accuracy_series', 'accuracy_exact', 'note', 'seconds_from_start_p90'],
    [
      ['registry', '5m', -86054.0, 1.0, 0.9977, 'at creation', null],
      ['registry', '15m', -86054.0, 1.0, 0.9992, 'at creation', null],
      ['registry', '4h', -86060.0, 1.0, 1.0, 'at creation', null],
      ['slot_elimination', '15m', -86054.0, 1.0, null, 'applies to 99.6% of single-account rotations', null],
      ['outcome_match', '15m', 18025.0, 1.0, null, 'new account; declared in 96.8% of runs; from its first window start', 28825.0],
      ['outcome_match', '4h', 345625.0, 1.0, null, 'new account; declared in 92.9% of runs; from its first window start', 417625.0],
      ['comovement', '15m', 60.0, 0.4098, null, 'one market, TRAIN-chosen statistic', null],
      ['comovement', '15m', 899.0, 0.7302, null, 'one market, TRAIN-chosen statistic', null],
    ]],
];
