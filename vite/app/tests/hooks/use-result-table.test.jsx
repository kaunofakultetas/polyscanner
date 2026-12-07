// -----------------------------------------------------------
//  [*] Tests — useResultTable, one result table of a study
//
//  The rows the research charts are drawn from, against the
//  backend double: nothing is asked while the study or the
//  table name is not known yet (and nothing loads); the table
//  is asked under its study; each row array is zipped with
//  the column names into an object — numbers stay numbers,
//  empty cells null — once per answer, so the same answer
//  keeps the same rows; `truncated` says the API cut the
//  table to its row cap; a table the study was published
//  without is the API's 404, an error with no rows; an answer
//  without columns or rows gives no rows rather than a crash.
//  The tables here are the test's own, built with the table
//  helper of edges.js, so no other study's fixtures are
//  leaned on.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { act, waitFor } from '@testing-library/react';
import { renderHookInFrame } from '../support/a/frame';
import { holdAnswers, recordRequests } from '../support/a/requests';
import { given } from '../support/backend/server';
import { settle } from '../support/backend/contract';
import * as edges from '../support/backend/edges';
import { errorDetail } from '@/utils/api';
import useResultTable from '@/hooks/useResultTable';


// The route of every result table
const RESULTS = '/edges/:study/results/:name';

// A small reliability table — the columns of calib_curve, two
// rows, the second with an empty cell
const COLUMNS = ['scope', 'anchor', 'bin', 'n', 'p_mean', 'y_mean'];
const ROWS = [
  ['all_ex_updown', 'T1h', 0, 149126, 0.002592, 0.001422],
  ['sports', 'mid', 1, 19619, 0.014508, null],
];
const TABLE = edges.table('calibration', 'calib_curve', COLUMNS, ROWS);

// The same rows as the charts read them
const ROW_OBJECTS = [
  { scope: 'all_ex_updown', anchor: 'T1h', bin: 0, n: 149126, p_mean: 0.002592, y_mean: 0.001422 },
  { scope: 'sports', anchor: 'mid', bin: 1, n: 19619, p_mean: 0.014508, y_mean: null },
];







// -----------------------------------------------------------
// renderTable
// -----------------------------------------------------------
//
// Mounts useResultTable in the app's frame for a study and a
// table name; `rerender` takes both as props.
//
// Used by:
//   - every group below
// -----------------------------------------------------------

function renderTable(study, name) {
  return renderHookInFrame((props) => useResultTable(props.study, props.name), { initialProps: { study, name } });
}







// -----------------------------------------------------------
// Not known yet
// -----------------------------------------------------------
//
// A page asks for its table before its study is ready.
// -----------------------------------------------------------

describe('useResultTable — not known yet', () => {

  it('asks nothing and loads nothing while the study or the table name is missing', async () => {
    const seen = recordRequests();
    const { result, rerender } = renderTable(null, 'calib_curve');

    expect(result.current).toMatchObject({ rows: [], columns: [], truncated: false, loadedAt: null, loading: false, error: null });
    rerender({ study: 'calibration', name: null });
    expect(result.current.loading).toBe(false);
    await settle(100);
    expect(seen).toEqual([]);
  });


  it('fetches as soon as the study is ready', async () => {
    given.json('get', RESULTS, TABLE);
    const { result, rerender } = renderTable(null, 'calib_curve');

    rerender({ study: 'calibration', name: 'calib_curve' });

    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.rows).toEqual(ROW_OBJECTS));
  });
});







// -----------------------------------------------------------
// The table
// -----------------------------------------------------------
//
// Rows as objects, the columns, the cap, the load time.
// -----------------------------------------------------------

describe('useResultTable — the table', () => {

  it('is loading with no rows while the table is on its way', async () => {
    const held = holdAnswers('get', RESULTS);
    const { result } = renderTable('calibration', 'calib_curve');

    await waitFor(() => expect(held).toHaveLength(1));
    expect(result.current).toMatchObject({ rows: [], columns: [], loading: true, error: null });
  });


  it('asks the table under its study', async () => {
    const calls = given.capture('get', RESULTS, TABLE);
    const { result } = renderTable('calibration', 'calib_curve');

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(calls.map((call) => call.params)).toEqual([{ study: 'calibration', name: 'calib_curve' }]);
  });


  it('puts the names into the path encoded — a "/" or "?" in a name stays inside its own segment', async () => {
    const calls = given.capture('get', RESULTS, TABLE);
    const { result } = renderTable('calibration', 'a/b?c=1 #2');

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(calls).toHaveLength(1);
    expect(new URL(calls[0].url).pathname).toBe('/django/api/edges/calibration/results/a%2Fb%3Fc%3D1%20%232');
    expect(calls[0].query).toEqual({});
  });


  it('zips every row with the column names — numbers stay numbers, an empty cell stays null', async () => {
    given.json('get', RESULTS, TABLE);
    const { result } = renderTable('calibration', 'calib_curve');

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.rows).toEqual(ROW_OBJECTS);
    expect(result.current.columns).toEqual(COLUMNS);
    expect(result.current.truncated).toBe(false);
    expect(result.current.loadedAt).toBe(TABLE.loaded_at);
  });


  it('says when the API cut the table to its row cap', async () => {
    given.json('get', RESULTS, { ...TABLE, truncated: true });
    const { result } = renderTable('calibration', 'calib_curve');

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.truncated).toBe(true);
  });


  it('keeps the same rows across renders of the same answer — the pages memoize on them', async () => {
    given.json('get', RESULTS, TABLE);
    const { result, rerender } = renderTable('calibration', 'calib_curve');
    await waitFor(() => expect(result.current.loading).toBe(false));
    const rows = result.current.rows;

    rerender({ study: 'calibration', name: 'calib_curve' });

    expect(result.current.rows).toBe(rows);
  });


  it('refetch asks the table again', async () => {
    const calls = given.capture('get', RESULTS, TABLE);
    const { result } = renderTable('calibration', 'calib_curve');
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => {
      result.current.refetch();
    });

    await waitFor(() => expect(calls).toHaveLength(2));
  });
});







// -----------------------------------------------------------
// Failures and odd answers
// -----------------------------------------------------------
//
// A table that is not there, and answers without a table in
// them.
// -----------------------------------------------------------

describe('useResultTable — failures and odd answers', () => {

  it('a table the study was published without is the API\'s 404 — an error and no rows', async () => {
    const { result } = renderTable('calibration', 'no_such_table');

    await waitFor(() => expect(result.current.error).not.toBeNull());
    expect(result.current.error.response.status).toBe(404);
    expect(errorDetail(result.current.error)).toBe('no result table calibration/no_such_table');
    expect(result.current).toMatchObject({ rows: [], columns: [], loading: false });
  });


  it('an answer without columns or without rows gives no rows rather than a crash', async () => {
    for (const body of [{}, null, { ...TABLE, columns: undefined }, { ...TABLE, rows: undefined }]) {
      given.json('get', RESULTS, body);
      const { result, unmount } = renderTable('calibration', 'calib_curve');
      await waitFor(() => expect(result.current.loading).toBe(false));
      expect(result.current.rows, JSON.stringify(body)).toEqual([]);
      unmount();
    }
  });
});
