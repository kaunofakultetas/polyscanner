// -----------------------------------------------------------
//  [*] Timestamps — parsing and display
//
//  The API publishes every timestamp as ISO-8601 in UTC with
//  a Z suffix and whole seconds, and null for "never".
//  new Date() parses that unambiguously in every browser;
//  comparisons are done on Date objects, never on strings.
//
//  Display is always in the VIEWER'S local time zone (the
//  browser's), as "YYYY-MM-DD HH:MM" — the table format of
//  the house apps; relative ages read "… ago".
//  Time PARAMETERS go back to the API as UTC ISO strings
//  (toApiTime), which it accepts next to dates and unix
//  seconds.
//
//    LOCAL_TIME_ZONE  — the browser's zone, for tooltips
//    parseTimestamp   — an API timestamp as a Date, or null
//    formatDateTime   — local date and time, to the minute
//    formatDate       — the local calendar day
//    formatAgo        — an age in seconds, as "… ago"
//    formatRelative   — a timestamp's age from now
//    formatDuration   — a duration in at most two units
//    toApiTime        — a Date in the API's own shape
//    toDateInputValue — a Date as a date input's value
// -----------------------------------------------------------

import { EMPTY, isMissing } from '@/utils/format';


// Local-time parts formatter (the browser's zone, 24 h —
// hourCycle h23 so midnight is 00, never 24); formatDateTime
// assembles its fixed layout from the parts
const PARTS_FORMAT = new Intl.DateTimeFormat('en-GB', {
  year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit',
  hourCycle: 'h23',
});







// -----------------------------------------------------------
// LOCAL_TIME_ZONE
// -----------------------------------------------------------
//
// The browser's IANA zone name — named in column tooltips
// so nobody mistakes local times for UTC.
//
// Used by:
//   - FillsTable, JobRunsPanel, AuditPanel — the time column
//     headers' tooltip
//   - MarketCandles — the chart caption
// -----------------------------------------------------------

export const LOCAL_TIME_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone;







// -----------------------------------------------------------
// parseTimestamp
// -----------------------------------------------------------
//
// An ISO string as a Date (a Date passes through), or null
// for null, an empty string or anything that does not parse.
//
// Used by:
//   - every formatter below
//   - CandleChart — bucket times → chart times
//   - StreamsPanel (a tail's age), WalletFills (the smart
//     default window)
// -----------------------------------------------------------

export function parseTimestamp(value) {

  if (!value) return null;
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}







// -----------------------------------------------------------
// formatDateTime
// -----------------------------------------------------------
//
// A Date or ISO string as "YYYY-MM-DD HH:MM" in local time
// (the `seconds` option appends the seconds); EMPTY when
// there is nothing to show. Built from formatToParts so the
// layout never depends on the locale's punctuation.
//
// Used by:
//   - most pages — first / last trade, run and check times
//   - formatDate (below), RefreshStamp
// -----------------------------------------------------------

export function formatDateTime(value, { seconds = false } = {}) {

  const date = parseTimestamp(value);
  if (!date) return EMPTY;

  const parts = PARTS_FORMAT.formatToParts(date);
  const part = (type) => parts.find((p) => p.type === type)?.value ?? '';

  const day = `${part('year')}-${part('month')}-${part('day')}`;
  const time = `${part('hour')}:${part('minute')}${seconds ? `:${part('second')}` : ''}`;
  return `${day} ${time}`;
}







// -----------------------------------------------------------
// formatDate
// -----------------------------------------------------------
//
// A Date or ISO string as "YYYY-MM-DD" — its local calendar
// day, cut from formatDateTime; EMPTY when there is nothing
// to show.
//
// Used by:
//   - WalletProfile — first / last activity
//   - EdgePage, EdgesHome, EdgesSummary — publication dates
// -----------------------------------------------------------

export function formatDate(value) {

  const text = formatDateTime(value);
  return text === EMPTY ? EMPTY : text.slice(0, 10);
}







// -----------------------------------------------------------
// formatAgo
// -----------------------------------------------------------
//
// An age in SECONDS as "… ago" in its largest whole unit —
// seconds, minutes, hours or days — and "just now" under
// 5 s (a negative age counts as none). The
// health endpoint already reports ages as seconds.
//
// Used by:
//   - formatRelative (below)
//   - PipelineTiles — live-tail lag, data freshness
//   - LiveWindows, UpdownWindow — the age of the market price
// -----------------------------------------------------------

export function formatAgo(seconds) {

  if (isMissing(seconds)) return EMPTY;
  const age = Math.max(0, Number(seconds));

  if (age < 5) return 'just now';
  if (age < 60) return `${Math.round(age)} s ago`;
  if (age < 3600) return `${Math.floor(age / 60)} min ago`;
  if (age < 86400) return `${Math.floor(age / 3600)} h ago`;
  return `${Math.floor(age / 86400)} d ago`;
}







// -----------------------------------------------------------
// formatRelative
// -----------------------------------------------------------
//
// A Date or ISO string as its age relative to `now` (by
// default this moment), via formatAgo; a time more than 5 s
// in the future reads "in …" with the short formatDuration.
//
// Used by:
//   - most pages — "last trade", "updated", "checked" cells
//     (always with the absolute time in a tooltip)
// -----------------------------------------------------------

export function formatRelative(value, now = Date.now()) {

  const date = parseTimestamp(value);
  if (!date) return EMPTY;

  const seconds = (now - date.getTime()) / 1000;
  if (seconds < -5) return `in ${formatDuration(-seconds, { short: true })}`;
  return formatAgo(seconds);
}







// -----------------------------------------------------------
// formatDuration
// -----------------------------------------------------------
//
// A duration in SECONDS in short units (s, min, h, d), two
// at most so a long run never prints a sentence: tenths of
// a second under 10 s, whole seconds under a minute, then
// minutes and seconds, hours and minutes, or days and hours
// — the smaller unit left out when it is zero. From 10 s on
// the duration is rounded to whole seconds before it is
// split, so a unit never shows its own full count (no
// "60 s"). The `short` option keeps only the biggest unit.
//
// Used by:
//   - formatRelative (above)
//   - JobsPanel, JobRunsPanel, RunProgress, useJobRunTracker
//     — run durations
//   - BackfillProgress — time left
//   - LiveWindows, UpdownWindow — time left in a window,
//     chain lag, price age
//   - UpdownFeed, UpdownHealthPanel — feed lag, creation lead
// -----------------------------------------------------------

export function formatDuration(seconds, { short = false } = {}) {

  if (isMissing(seconds)) return EMPTY;
  const total = Math.max(0, Number(seconds));

  if (total < 10) return `${total.toFixed(1).replace(/\.0$/, '')} s`;

  // Whole seconds first, then the units: rounding the seconds
  // after flooring the minutes would print 119.6 s as a minute
  // and sixty seconds
  const whole = Math.round(total);
  if (whole < 60) return `${whole} s`;


  const days = Math.floor(whole / 86400);
  const hours = Math.floor((whole % 86400) / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const secs = whole % 60;

  if (days > 0) return short || hours === 0 ? `${days} d` : `${days} d ${hours} h`;
  if (hours > 0) return short || minutes === 0 ? `${hours} h` : `${hours} h ${minutes} min`;
  return short || secs === 0 ? `${minutes} min` : `${minutes} min ${secs} s`;
}







// -----------------------------------------------------------
// toApiTime
// -----------------------------------------------------------
//
// A Date in the API's own timestamp shape — UTC ISO-8601 in
// whole seconds with the Z suffix — for since/until
// parameters.
//
// Used by:
//   - MarketCandles, MarketFills, WalletFills — the window
//     presets
// -----------------------------------------------------------

export function toApiTime(date) {
  return date.toISOString().replace(/\.\d{3}Z$/, 'Z');
}







// -----------------------------------------------------------
// toDateInputValue
// -----------------------------------------------------------
//
// A Date as "YYYY-MM-DD" of its LOCAL calendar day — the
// value format a date-type input expects.
//
// Used by:
//   - WalletFills — the custom window start
//   - JobsPanel, MaintenancePanel — the date form defaults
// -----------------------------------------------------------

export function toDateInputValue(date) {

  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

