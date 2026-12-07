// -----------------------------------------------------------
//  [*] useResultTable — one result table of a study
//
//    GET /django/api/edges/<study>/results/<name>
//
//  The answer carries the column names (columns), the rows,
//  truncated, the source file and loaded_at. The API sends
//  rows as arrays in column order (numbers numeric, empty
//  cells null); the charts want objects, so the hook zips
//  each row with the column names once per answer. Pages
//  filter the rows client-side (scope, anchor, price
//  construction, …) — the tables are at most a few tens of
//  thousands of rows, fetched once per page visit.
//
//  `truncated` is the API saying the table was cut to its
//  row cap; charts built on it say so in their note.
// -----------------------------------------------------------

import { useMemo } from 'react';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';







// -----------------------------------------------------------
// useResultTable (default export)
// -----------------------------------------------------------
//
// Takes the study and the table's name and hands back the
// rows as objects keyed by column name, the column names in
// the API's order, `truncated` (true when the API capped the
// rows), `loadedAt`, and the loading, error and refetch of
// the fetch underneath. While the study or the name is
// missing — the study not ready yet — nothing is fetched
// and nothing reports loading. Both go into the path
// encoded: the table names come from the study document, and
// a "/" or "?" in one must not ask for another route.
//
// Used by:
//   - Calibration — calib_scores, yes_bias, strategy_cells
//     (shared by several sections)
//   - ReliabilitySection, LongshotReturns, CalibrationTrend,
//     StrategyVerdict — their own tables
//   - CryptoUpDown — the six tables its tiles share with the
//     sections (q1_calibration, q1_scores, q2_event_response,
//     q2_stale_fills, q5_test, fees_daily)
//   - ValidationSection, FairValueSection, BiasSection,
//     WalletsSection, FeesSection, CoverageSection — their
//     own tables; IdentifySection — the updown_identify
//     methods tables
//   - Signals — the five tables its tiles share
//     (skill_persistence, robustness, freshness,
//     backtest_summary, decay)
//   - FreshnessSection, ForecastSection, FlowSection,
//     SkillSection, BacktestSection — their own tables
//   - ResultTableBrowser
// -----------------------------------------------------------

export default function useResultTable(study, name) {

  const endpoint = study && name ? apiUrl(`/edges/${encodeURIComponent(study)}/results/${encodeURIComponent(name)}`) : null;
  const { data, loadingData, error, refetch } = useFetchData(endpoint, null, true);


  const rows = useMemo(() => {
    if (!data?.columns || !data?.rows) return [];
    return data.rows.map((row) => Object.fromEntries(data.columns.map((column, index) => [column, row[index]])));
  }, [data]);


  return {
    rows,
    columns: data?.columns ?? [],
    truncated: Boolean(data?.truncated),
    loadedAt: data?.loaded_at ?? null,
    loading: Boolean(endpoint) && loadingData,
    error,
    refetch,
  };
}
