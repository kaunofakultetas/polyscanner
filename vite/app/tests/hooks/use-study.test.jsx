// -----------------------------------------------------------
//  [*] Tests — useStudy, one research study of the edges API
//
//  The state the edge pages switch on, against the backend
//  double's studies: loading while the first answer is on
//  the way, ready with the study document, missing on the
//  API's 404 (the study is not published yet — the page's
//  "Study in progress" placeholder), an error on any other
//  failure. A retry keeps the error state until its answer
//  lands (no loading flash), another study starts over, a 401
//  restarts at /login like every read. An answer with no
//  document in it (an empty or null 200 body) is an error
//  too, with an error of its own for the page's alert to
//  word.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { act, waitFor } from '@testing-library/react';
import { renderHookInFrame } from '../support/a/frame';
import { holdAnswers } from '../support/a/requests';
import { given } from '../support/backend/server';
import { installLocationDouble } from '../support/location';
import { settle } from '../support/backend/contract';
import * as edges from '../support/backend/edges';
import { errorDetail, errorText } from '@/utils/api';
import useStudy from '@/hooks/useStudy';


// The failures that are not a missing study, each the way the
// double answers it
const FAILURES = [
  ['a server error', () => given.error('get', '/edges/calibration', 'internal server error', 500)],
  ['a statement timeout', () => given.error('get', '/edges/calibration', 'the query took too long — narrow the time window or the filters', 503)],
  ["the proxy's HTML page", () => given.html('get', '/edges/calibration')],
  ['a dropped connection', () => given.networkError('get', '/edges/calibration')],
];







// -----------------------------------------------------------
// renderStudy
// -----------------------------------------------------------
//
// Mounts useStudy in the app's frame for a study name;
// `rerender` takes another study as a prop.
//
// Used by:
//   - every group below
// -----------------------------------------------------------

function renderStudy(study) {
  return renderHookInFrame((props) => useStudy(props.study), { initialProps: { study } });
}







// -----------------------------------------------------------
// The states
// -----------------------------------------------------------
//
// loading → ready, missing or error.
// -----------------------------------------------------------

describe('useStudy — the states', () => {

  it('is loading while the study is on its way — no document, no error', async () => {
    const held = holdAnswers('get', '/edges/calibration');
    const { result } = renderStudy('calibration');

    await waitFor(() => expect(held).toHaveLength(1));
    expect(result.current).toMatchObject({ state: 'loading', doc: null, error: null });
  });


  it('is ready with the study document once it is in', async () => {
    const { result } = renderStudy('calibration');

    await waitFor(() => expect(result.current.state).toBe('ready'));
    expect(result.current.doc).toEqual(edges.studyDoc('calibration'));
    expect(result.current.error).toBeNull();
  });


  it('asks the study under its API name', async () => {
    const calls = given.capture('get', '/edges/:study', edges.studyDoc('crypto_updown'));
    const { result } = renderStudy('crypto_updown');

    await waitFor(() => expect(result.current.state).toBe('ready'));
    expect(calls.map((call) => call.params.study)).toEqual(['crypto_updown']);
  });


  it('is missing on the API\'s 404 — the study is not published yet', async () => {
    const { result } = renderStudy('liquidity');

    await waitFor(() => expect(result.current.state).toBe('missing'));
    expect(result.current.doc).toBeNull();
    expect(result.current.error.response.status).toBe(404);
    expect(errorDetail(result.current.error)).toBe('no study liquidity');
  });


  it.each(FAILURES)('is an error on %s — the error kept for the page to show', async (_name, fail) => {
    fail();
    const { result } = renderStudy('calibration');

    await waitFor(() => expect(result.current.state).toBe('error'));
    expect(result.current.doc).toBeNull();
    expect(errorText(result.current.error)).not.toBe('');
  });


  it('is not ready on an answer with no document in it — an empty body or null', async () => {
    given.empty('get', '/edges/calibration');
    const empty = renderStudy('calibration');
    await waitFor(() => expect(empty.result.current.state).toBe('error'));
    expect(empty.result.current.doc).toBeNull();
    empty.unmount();

    given.json('get', '/edges/calibration', null);
    const nothing = renderStudy('calibration');
    await waitFor(() => expect(nothing.result.current.state).toBe('error'));
    expect(nothing.result.current.doc).toBeNull();
  });


  it('gives the page something to say about an answer with no document in it', async () => {
    given.empty('get', '/edges/calibration');
    const empty = renderStudy('calibration');
    await waitFor(() => expect(empty.result.current.state).toBe('error'));
    expect(errorText(empty.result.current.error)).toBe('The server answered without data');
    expect(errorDetail(empty.result.current.error)).toBeNull();
    empty.unmount();

    given.json('get', '/edges/calibration', null);
    const nothing = renderStudy('calibration');
    await waitFor(() => expect(nothing.result.current.state).toBe('error'));
    expect(errorText(nothing.result.current.error)).toBe('The server answered without data');
  });
});







// -----------------------------------------------------------
// Retry, another study, a lost session
// -----------------------------------------------------------
//
// What happens after the first answer.
// -----------------------------------------------------------

describe('useStudy — after the first answer', () => {

  it('a retry keeps the error state while it runs — no loading flash — then turns ready', async () => {
    given.error('get', '/edges/calibration', 'internal server error', 500);
    const { result } = renderStudy('calibration');
    await waitFor(() => expect(result.current.state).toBe('error'));
    const held = holdAnswers('get', '/edges/calibration');

    act(() => {
      result.current.refetch();
    });
    await waitFor(() => expect(held).toHaveLength(1));
    await settle();
    expect(result.current.state).toBe('error');

    held[0].answer(edges.studyDoc('calibration'));
    await waitFor(() => expect(result.current.state).toBe('ready'));
    expect(result.current.error).toBeNull();
  });


  it('another study starts over — loading, then that study', async () => {
    const { result, rerender } = renderStudy('calibration');
    await waitFor(() => expect(result.current.state).toBe('ready'));

    rerender({ study: 'signals' });

    expect(result.current).toMatchObject({ state: 'loading', doc: null });
    await waitFor(() => expect(result.current.doc).toEqual(edges.studyDoc('signals')));
  });


  it('a 401 restarts at /login, remembering the page', async () => {
    const location = installLocationDouble('/edges/calibration');
    given.unauthorized('get', '/edges/calibration');
    renderStudy('calibration');

    await waitFor(() => expect(location.navigations).toEqual(['/login?next=%2Fedges%2Fcalibration']));
  });
});
