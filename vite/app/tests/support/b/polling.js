// -----------------------------------------------------------
//  [*] Test support (frame and building blocks) — stepping a
//  poll by hand
//
//  The navbar's health dot polls every 30 s through
//  setInterval. Its tests fake ONLY setInterval /
//  clearInterval and step the clock themselves, so a poll
//  happens exactly when the test says — while everything else
//  (msw's answers, React, MUI, settle) keeps running on real
//  time. Testing Library's waitFor re-checks on setInterval
//  too, so under that fake it would only wake up on DOM
//  changes; the helpers here wait on real time instead.
//
//  Split into:
//
//    fakeIntervals — fakes setInterval / clearInterval only
//    nextPoll      — steps the faked clock by some seconds
//    settleUntil   — re-checks an assertion on real time
//
//  Used by:
//    - components/navbar/navbar.test.jsx — the 30 s poll
// -----------------------------------------------------------

import { vi } from 'vitest';
import { act } from '@testing-library/react';
import { settle } from '../backend/contract';







// -----------------------------------------------------------
// fakeIntervals
// -----------------------------------------------------------
//
// Fakes setInterval and clearInterval and nothing else —
// installed BEFORE the component mounts, so the poll it sets
// up lives on the faked clock. setup.js puts the real timers
// back after the test.
//
// Used by:
//   - the polling tests of the navbar
// -----------------------------------------------------------

export function fakeIntervals() {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
}







// -----------------------------------------------------------
// nextPoll
// -----------------------------------------------------------
//
// Moves the faked interval clock on by the given number of
// seconds (30, one poll, unless told otherwise) inside act,
// so the ticks that fall due run and their state updates are
// flushed.
//
// Used by:
//   - the polling tests of the navbar
// -----------------------------------------------------------

export async function nextPoll(seconds = 30) {
  await act(() => vi.advanceTimersByTimeAsync(seconds * 1000));
}







// -----------------------------------------------------------
// settleUntil
// -----------------------------------------------------------
//
// Runs the assertion until it holds, with a short real-time
// settle between attempts, and rethrows its last failure once
// the timeout (5 s, like the suite's findBy) has passed.
// Returns whatever the assertion returns.
//
// Used by:
//   - the polling tests of the navbar
// -----------------------------------------------------------

export async function settleUntil(assertion, timeout = 5000) {

  const deadline = Date.now() + timeout;

  for (;;) {
    try {
      return assertion();
    } catch (error) {
      if (Date.now() > deadline) throw error;
      await settle(20);
    }
  }
}
