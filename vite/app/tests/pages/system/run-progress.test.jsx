// -----------------------------------------------------------
//  [*] Tests — RunProgress, the trail of a requested job run
//
//  The three-step trail the jobs table and the maintenance
//  panel show for a run requested from the system page —
//  "Queued", "Running", then the outcome — for every state a
//  run passes through: which steps are ticked, which one
//  spins, how the outcome step reads and looks (a tick for a
//  success, a cross for a failure, a dash for a skipped run),
//  and the grey run id with the duration once there is one.
//  A status the trail does not know leaves the outcome open.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import { trail } from '../../support/d/system';
import RunProgress from '@/systemPages/AdminPages/System/RunProgress/RunProgress';







// -----------------------------------------------------------
// run
// -----------------------------------------------------------
//
// A run as the tracker keeps it, queued unless `fields` puts
// it in another state.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

const run = (fields) => ({ id: f.runQueued().job_run_id, name: 'verify_ingestion', status: 'requested', duration_s: null, ...fields });







// -----------------------------------------------------------
// The trail
// -----------------------------------------------------------
//
// Every state of a run, as the trail draws it.
// -----------------------------------------------------------

describe('RunProgress', () => {

  it.each([
    ['queued', { status: 'requested' }, [['Queued', 'current'], ['Running', 'future'], ['Result', 'future']], '#12072'],
    ['running', { status: 'running' }, [['Queued', 'done'], ['Running', 'current'], ['Result', 'future']], '#12072'],
    ['finished', { status: 'ok', duration_s: 42 }, [['Queued', 'done'], ['Running', 'done'], ['Succeeded', 'done']], '#12072 · 42 s'],
    ['failed', { status: 'failed', duration_s: 295 }, [['Queued', 'done'], ['Running', 'done'], ['Failed', 'failed']], '#12072 · 4 min 55 s'],
    ['skipped', { status: 'skipped', duration_s: 0 }, [['Queued', 'done'], ['Running', 'skipped'], ['Skipped', 'skipped']], '#12072 · 0 s'],
  ])('draws a %s run', (_, fields, steps, id) => {
    renderPage(<RunProgress run={run(fields)} />);

    expect(trail(document.body)).toEqual({ steps, id });
  });


  it('keeps the duration out until the run reports one', () => {
    renderPage(<RunProgress run={run({ status: 'running', duration_s: undefined })} />);

    expect(screen.getByText('#12072')).toBeInTheDocument();
  });


  it('leaves the outcome open for a status it does not know', () => {
    renderPage(<RunProgress run={run({ status: 'paused' })} />);

    expect(trail(document.body).steps).toEqual([['Queued', 'done'], ['Running', 'done'], ['Result', 'future']]);
  });
});
