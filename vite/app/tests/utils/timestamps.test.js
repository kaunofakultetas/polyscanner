// -----------------------------------------------------------
//  [*] Tests — timestamps (src/utils/timestamps.js)
//
//  The API writes every time as ISO 8601 in UTC; the screen
//  shows it in the viewer's zone — the suite runs in
//  Europe/Vilnius, where the users are — as "YYYY-MM-DD
//  HH:MM" (with seconds on request), across both daylight-
//  saving switches and the turn of the year, midnight as
//  "00". Ages read "just now", "42 s ago", "3 min ago",
//  "2 h ago", "4 d ago", a time in the future "in …";
//  durations print two units at most ("2 min 5 s",
//  "1 h 2 min", "3 d 4 h") or the biggest one alone. Times go back to the API as UTC whole
//  seconds, a date field's value is the LOCAL calendar day.
//  Anything that is no time prints the em dash.
//
//  A duration just under a whole minute rounds up to that
//  minute — never a minute and sixty seconds.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { freezeClock } from '../support/setup';
import { at, FIXTURE_NOW, health, jobRun, updownLive } from '../support/backend/fixtures';
import {
  LOCAL_TIME_ZONE, parseTimestamp, formatDateTime, formatDate, formatAgo, formatRelative,
  formatDuration, toApiTime, toDateInputValue,
} from '@/utils/timestamps';







// -----------------------------------------------------------
// LOCAL_TIME_ZONE
// -----------------------------------------------------------
//
// The zone the column tooltips name.
// -----------------------------------------------------------

describe('LOCAL_TIME_ZONE', () => {

  it('is the browser\'s zone — the users\' Europe/Vilnius', () => {
    expect(LOCAL_TIME_ZONE).toBe('Europe/Vilnius');
  });
});







// -----------------------------------------------------------
// parseTimestamp
// -----------------------------------------------------------
//
// The API's text, or a Date, made a Date — or nothing.
// -----------------------------------------------------------

describe('parseTimestamp', () => {

  it('reads the API\'s UTC text as the moment it names', () => {
    expect(parseTimestamp(at(0)).getTime()).toBe(FIXTURE_NOW);
  });


  it('hands a Date back as it is', () => {
    const date = new Date(FIXTURE_NOW);
    expect(parseTimestamp(date)).toBe(date);
  });


  it('is null for nothing, an empty string, garbage and an invalid Date', () => {
    for (const value of [null, undefined, '', 'not a time', new Date('nonsense')]) {
      expect(parseTimestamp(value), String(value)).toBeNull();
    }
  });
});







// -----------------------------------------------------------
// formatDateTime
// -----------------------------------------------------------
//
// A UTC time shown as Vilnius wall-clock time, in the fixed
// table layout.
// -----------------------------------------------------------

describe('formatDateTime', () => {

  it('shows a UTC time in Vilnius winter time (UTC+2) — the fixtures\' moment', () => {
    expect(formatDateTime(at(0))).toBe('2026-10-26 14:00');
    expect(formatDateTime(at(-95), { seconds: true })).toBe('2026-10-26 13:58:25');
  });


  it('shows a summer time in Vilnius summer time (UTC+3), seconds on request', () => {
    expect(formatDateTime('2026-07-15T09:05:07Z')).toBe('2026-07-15 12:05');
    expect(formatDateTime('2026-07-15T09:05:07Z', { seconds: true })).toBe('2026-07-15 12:05:07');
  });


  it('follows the spring switch — the local clock jumps from 02:59 to 04:00', () => {
    expect(formatDateTime('2026-03-29T00:59:59Z', { seconds: true })).toBe('2026-03-29 02:59:59');
    expect(formatDateTime('2026-03-29T01:00:00Z', { seconds: true })).toBe('2026-03-29 04:00:00');
  });


  it('follows the autumn switch — the local clock goes back from 03:59 to 03:00', () => {
    expect(formatDateTime('2026-10-25T00:59:59Z', { seconds: true })).toBe('2026-10-25 03:59:59');
    expect(formatDateTime('2026-10-25T01:00:00Z', { seconds: true })).toBe('2026-10-25 03:00:00');
  });


  it('moves to the local day — midnight is "00", and the year turns with it', () => {
    expect(formatDateTime('2026-10-26T22:00:00Z')).toBe('2026-10-27 00:00');
    expect(formatDateTime('2026-12-31T22:30:00Z')).toBe('2027-01-01 00:30');
  });


  it('takes a Date as well as the API\'s text', () => {
    expect(formatDateTime(new Date(FIXTURE_NOW))).toBe('2026-10-26 14:00');
  });


  it('prints the em dash for nothing and for garbage', () => {
    for (const value of [null, undefined, '', 'garbage']) {
      expect(formatDateTime(value)).toBe('—');
      expect(formatDateTime(value, { seconds: true })).toBe('—');
    }
  });
});







// -----------------------------------------------------------
// formatDate
// -----------------------------------------------------------
//
// The local calendar day of a time — publication dates,
// first and last activity.
// -----------------------------------------------------------

describe('formatDate', () => {

  it('is the local calendar day — a late UTC evening is already tomorrow in Vilnius', () => {
    expect(formatDate(at(0))).toBe('2026-10-26');
    expect(formatDate('2026-10-26T21:59:59Z')).toBe('2026-10-26');
    expect(formatDate('2026-10-26T22:30:00Z')).toBe('2026-10-27');
  });


  it('prints the em dash for nothing', () => {
    expect(formatDate(null)).toBe('—');
    expect(formatDate('garbage')).toBe('—');
  });
});







// -----------------------------------------------------------
// formatAgo
// -----------------------------------------------------------
//
// An age in seconds — the health document reports them so.
// -----------------------------------------------------------

describe('formatAgo', () => {

  it('says "just now" under five seconds, and for a negative age', () => {
    expect(formatAgo(0)).toBe('just now');
    expect(formatAgo(4.9)).toBe('just now');
    expect(formatAgo(-10)).toBe('just now');
  });


  it('counts seconds under a minute', () => {
    expect(formatAgo(5)).toBe('5 s ago');
    expect(formatAgo(health().last_chain_trade.seconds_ago)).toBe('6 s ago');
    expect(formatAgo(59.4)).toBe('59 s ago');
  });


  it('counts whole minutes, hours and days, rounding down', () => {
    expect(formatAgo(60)).toBe('1 min ago');
    expect(formatAgo(82.3)).toBe('1 min ago');
    expect(formatAgo(3599)).toBe('59 min ago');
    expect(formatAgo(3600)).toBe('1 h ago');
    expect(formatAgo(86399)).toBe('23 h ago');
    expect(formatAgo(86400)).toBe('1 d ago');
    expect(formatAgo(4 * 86400 + 5)).toBe('4 d ago');
  });


  it('reads numeric text, and prints the em dash for nothing', () => {
    expect(formatAgo('42')).toBe('42 s ago');
    expect(formatAgo(null)).toBe('—');
    expect(formatAgo(undefined)).toBe('—');
  });
});







// -----------------------------------------------------------
// formatRelative
// -----------------------------------------------------------
//
// A time's age against now — the clock, or the moment the
// caller names.
// -----------------------------------------------------------

describe('formatRelative', () => {

  it('reads a past time against the moment given', () => {
    expect(formatRelative(at(-180), FIXTURE_NOW)).toBe('3 min ago');
    expect(formatRelative(at(-2 * 86400 - 600), FIXTURE_NOW)).toBe('2 d ago');
    expect(formatRelative(new Date(FIXTURE_NOW - 7200 * 1000), FIXTURE_NOW)).toBe('2 h ago');
  });


  it('reads against the clock when no moment is given', () => {
    freezeClock();
    expect(formatRelative(at(-95))).toBe('1 min ago');
    expect(formatRelative(at(-4))).toBe('just now');
  });


  it('says "in …" for a time in the future, in its biggest unit', () => {
    expect(formatRelative(at(180), FIXTURE_NOW)).toBe('in 3 min');
    expect(formatRelative(at(30), FIXTURE_NOW)).toBe('in 30 s');
    expect(formatRelative(at(2 * 3600), FIXTURE_NOW)).toBe('in 2 h');
    expect(formatRelative(at(2 * 86400), FIXTURE_NOW)).toBe('in 2 d');
  });


  it('takes a few seconds ahead — clock skew — as "just now"', () => {
    expect(formatRelative(at(3), FIXTURE_NOW)).toBe('just now');
    expect(formatRelative(at(5), FIXTURE_NOW)).toBe('just now');
    expect(formatRelative(at(6), FIXTURE_NOW)).toBe('in 6 s');
  });


  it('prints the em dash for nothing', () => {
    expect(formatRelative(null, FIXTURE_NOW)).toBe('—');
    expect(formatRelative('garbage', FIXTURE_NOW)).toBe('—');
  });
});







// -----------------------------------------------------------
// formatDuration
// -----------------------------------------------------------
//
// Run durations, time left, lags — two units at most.
// -----------------------------------------------------------

describe('formatDuration', () => {

  it('keeps one decimal under ten seconds and whole seconds under a minute', () => {
    expect(formatDuration(updownLive().feed.BTCUSDT.lag_s)).toBe('1.2 s');
    expect(formatDuration(1.44)).toBe('1.4 s');
    expect(formatDuration(0)).toBe('0 s');
    expect(formatDuration(9.96)).toBe('10 s');
    expect(formatDuration(42)).toBe('42 s');
  });


  it('prints two units at most — minutes and seconds, hours and minutes, days and hours', () => {
    expect(formatDuration(125)).toBe('2 min 5 s');
    expect(formatDuration(3725)).toBe('1 h 2 min');
    expect(formatDuration(jobRun().duration_s)).toBe('2 h 44 min');
    expect(formatDuration(3 * 86400 + 4 * 3600)).toBe('3 d 4 h');
    expect(formatDuration(86400 + 59)).toBe('1 d');
  });


  it('drops a second unit that is zero', () => {
    expect(formatDuration(60)).toBe('1 min');
    expect(formatDuration(120)).toBe('2 min');
    expect(formatDuration(3600)).toBe('1 h');
    expect(formatDuration(3 * 86400)).toBe('3 d');
  });


  it('short: true keeps only the biggest unit', () => {
    expect(formatDuration(3725, { short: true })).toBe('1 h');
    expect(formatDuration(125, { short: true })).toBe('2 min');
    expect(formatDuration(3 * 86400 + 4 * 3600, { short: true })).toBe('3 d');
    expect(formatDuration(42, { short: true })).toBe('42 s');
  });


  it('counts a negative duration as zero, and prints the em dash for nothing', () => {
    expect(formatDuration(-5)).toBe('0 s');
    expect(formatDuration(null)).toBe('—');
    expect(formatDuration('garbage')).toBe('—');
  });


  it('rounds a duration just under a whole minute up to that minute — never a minute\'s sixty seconds', () => {
    expect(formatDuration(59.6)).toBe('1 min');
    expect(formatDuration(119.6)).toBe('2 min');
    expect(formatDuration(3599.6)).toBe('1 h');
  });
});







// -----------------------------------------------------------
// toApiTime
// -----------------------------------------------------------
//
// A time going back to the API — the since / until of the
// window presets.
// -----------------------------------------------------------

describe('toApiTime', () => {

  it('writes the API\'s own shape — UTC, whole seconds, a Z', () => {
    expect(toApiTime(new Date(FIXTURE_NOW))).toBe('2026-10-26T12:00:00Z');
    expect(toApiTime(new Date('2026-10-26T12:00:00.789Z'))).toBe('2026-10-26T12:00:00Z');
    expect(toApiTime(new Date(FIXTURE_NOW - 7 * 86400 * 1000))).toBe(at(-7 * 86400));
  });
});







// -----------------------------------------------------------
// toDateInputValue
// -----------------------------------------------------------
//
// A time as the value of a date field — the custom window
// start, the date forms' defaults.
// -----------------------------------------------------------

describe('toDateInputValue', () => {

  it('is the LOCAL calendar day, zero-padded', () => {
    expect(toDateInputValue(new Date(FIXTURE_NOW))).toBe('2026-10-26');
    expect(toDateInputValue(new Date('2026-10-26T22:30:00Z'))).toBe('2026-10-27');
    expect(toDateInputValue(new Date('2026-01-05T10:00:00Z'))).toBe('2026-01-05');
  });
});
