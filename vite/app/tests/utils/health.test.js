// -----------------------------------------------------------
//  [*] Tests — pipeline states and their thresholds
//      (src/utils/health.js)
//
//  The one place the top bar's dot, the overview tiles and
//  the system panel agree on what "lagging" means. The
//  overall verdict is the backend's own (ok → Operational,
//  degraded → Degraded, anything else → Down; no
//  document yet is "Checking…", no document because nothing
//  answered is "Unreachable"). A live tail is good under a
//  minute since its last step, late under five, stopped after
//  — an error on record beats its age, a disabled or absent
//  tail is neutral. Blocks behind the safe head: under 150 in
//  sync, under 1,800 late, behind beyond. The newest chain
//  fill: fresh under five minutes, late under thirty, stale
//  beyond, none at all is bad. Each threshold is tested on
//  both sides of its edge, and against the fixture documents.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import * as f from '../support/backend/fixtures';
import { healthStatus, liveTailState, blocksBehindState, freshnessState } from '@/utils/health';







// -----------------------------------------------------------
// healthStatus
// -----------------------------------------------------------
//
// The /health document's verdict as the dot and the badge
// show it.
// -----------------------------------------------------------

describe('healthStatus', () => {

  it('a healthy pipeline is good — "Operational"', () => {
    expect(healthStatus(f.health())).toEqual({ tone: 'good', label: 'Operational', text: 'Data is flowing normally.' });
  });


  it('a degraded one warns — "Degraded", pointing at the list of problems', () => {
    expect(healthStatus(f.healthDegraded())).toEqual({ tone: 'warn', label: 'Degraded', text: 'Problems detected — see the list.' });
  });


  it('the 503 document of an unreachable database is bad — "Down"', () => {
    expect(healthStatus(f.healthDown())).toEqual({ tone: 'bad', label: 'Down', text: 'The database is unreachable or does not answer in time.' });
  });


  it('a status it does not know counts as down', () => {
    expect(healthStatus({ ...f.health(), status: 'maintenance' }).label).toBe('Down');
  });


  it('without a document it is still checking — unless nothing answered at all', () => {
    expect(healthStatus(null)).toEqual({ tone: 'neutral', label: 'Checking…', text: 'Waiting for the system status.' });
    expect(healthStatus(null, { unreachable: true })).toEqual({ tone: 'bad', label: 'Unreachable', text: 'The API does not answer — the system may be restarting.' });
  });


  it('a document beats the unreachable flag — a 503 that carried one is read', () => {
    expect(healthStatus(f.healthDown(), { unreachable: true }).label).toBe('Down');
  });
});







// -----------------------------------------------------------
// liveTailState
// -----------------------------------------------------------
//
// One stream's live tail: its error, else the age of its
// last step.
// -----------------------------------------------------------

describe('liveTailState', () => {

  const live = (seconds, fields = {}) => ({ ...f.health().streams.fills.live, seconds_since_update: seconds, ...fields });


  it('the fixture tails seconds old are good — "Running"', () => {
    expect(liveTailState(f.health().streams.fills.live)).toEqual({ tone: 'good', label: 'Running' });
    expect(liveTailState(f.health().streams.discovery.live)).toEqual({ tone: 'good', label: 'Running' });
  });


  it('turns late at a minute and stopped at five minutes', () => {
    expect(liveTailState(live(59)).label).toBe('Running');
    expect(liveTailState(live(60))).toEqual({ tone: 'warn', label: 'Lagging' });
    expect(liveTailState(live(299)).label).toBe('Lagging');
    expect(liveTailState(live(300))).toEqual({ tone: 'bad', label: 'Stopped' });
  });


  it('an error on record beats the age, its text the tooltip — the degraded fixture', () => {
    expect(liveTailState(f.healthDegraded().streams.fills.live)).toEqual({ tone: 'bad', label: 'Error', title: 'eth_getLogs timed out' });
    expect(liveTailState(live(2, { last_error: 'rpc down' })).label).toBe('Error');
  });


  it('an unknown age is neutral — the control document\'s tail carries a time, not an age', () => {
    expect(liveTailState(f.controlOverview().streams.fills.live)).toEqual({ tone: 'neutral', label: 'Unknown' });
    expect(liveTailState(live(null)).label).toBe('Unknown');
  });


  it('a disabled stream reads "Off" — even with an old error on record — and a missing tail "None"', () => {
    expect(liveTailState(live(2, { last_error: 'rpc down' }), { enabled: false })).toEqual({ tone: 'neutral', label: 'Off' });
    expect(liveTailState(null)).toEqual({ tone: 'neutral', label: 'None' });
    expect(liveTailState(undefined)).toEqual({ tone: 'neutral', label: 'None' });
  });
});







// -----------------------------------------------------------
// blocksBehindState
// -----------------------------------------------------------
//
// Blocks between the live tail and the safe chain head, with
// the count in words.
// -----------------------------------------------------------

describe('blocksBehindState', () => {

  it('the fixture tail two blocks behind is in sync', () => {
    expect(blocksBehindState(f.controlOverview().streams.fills.live.blocks_behind))
      .toEqual({ tone: 'good', label: 'In sync', text: '2 blocks behind the safe head' });
  });


  it('turns late at 150 blocks (about five minutes) and behind at 1,800 (about an hour)', () => {
    expect(blocksBehindState(149).label).toBe('In sync');
    expect(blocksBehindState(150)).toEqual({ tone: 'warn', label: 'Lagging', text: '150 blocks behind the safe head' });
    expect(blocksBehindState(1).text).toBe('1 block behind the safe head');
    expect(blocksBehindState(1799).label).toBe('Lagging');
    expect(blocksBehindState(1800)).toEqual({ tone: 'bad', label: 'Falling behind', text: '1,800 blocks behind the safe head' });
  });


  it('without a head reported yet it is unknown', () => {
    for (const value of [null, undefined]) {
      expect(blocksBehindState(value)).toEqual({ tone: 'neutral', label: 'Unknown', text: 'The chain head has not been reported yet' });
    }
  });
});







// -----------------------------------------------------------
// freshnessState
// -----------------------------------------------------------
//
// The age of the newest chain-decoded fill.
// -----------------------------------------------------------

describe('freshnessState', () => {

  it('the fixture fill seconds old is fresh — "Fresh"', () => {
    expect(freshnessState(f.health().last_chain_trade.seconds_ago)).toEqual({ tone: 'good', label: 'Fresh' });
  });


  it('turns late at five minutes and stale at thirty — the degraded fixture is late', () => {
    expect(freshnessState(299).label).toBe('Fresh');
    expect(freshnessState(300)).toEqual({ tone: 'warn', label: 'Lagging' });
    expect(freshnessState(f.healthDegraded().last_chain_trade.seconds_ago).label).toBe('Lagging');
    expect(freshnessState(1799).label).toBe('Lagging');
    expect(freshnessState(1800)).toEqual({ tone: 'bad', label: 'Stale' });
  });


  it('no fill within the last day is bad — "None new"', () => {
    expect(freshnessState(null)).toEqual({ tone: 'bad', label: 'None new' });
    expect(freshnessState(undefined)).toEqual({ tone: 'bad', label: 'None new' });
  });
});
