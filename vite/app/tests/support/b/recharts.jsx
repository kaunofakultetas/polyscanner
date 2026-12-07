// -----------------------------------------------------------
//  [*] Test support (frame and building blocks) — recharts in
//  jsdom
//
//  jsdom lays nothing out: every element measures 0 × 0, so
//  recharts' ResponsiveContainer never learns a size and draws
//  no chart at all. The chart tests mock the library with
//  atFixedSize — every ResponsiveContainer becomes a fixed
//  800 × 400 one — and recharts then computes and draws the
//  real SVG: scales, ticks, lines, areas, bars, dots, error
//  bars, reference lines, and its tooltip on a mouse move.
//
//  The readers below take that SVG apart. They go by
//  recharts' own class names, the only handle into a drawn
//  chart — a chart's marks, colors and tick labels are how a
//  chart shows its data, so they are what the tests assert.
//
//  Split into:
//
//    atFixedSize    — the module mock's factory
//    axisTicks      — the tick labels of one axis
//    drawnLines     — the line series' paths
//    drawnAreas     — the filled areas (bands, area fills)
//    drawnBars      — the bars
//    drawnDots      — the line dots
//    drawnSymbols   — the scatter points
//    whiskerCount   — how many error bars are drawn
//    referenceLines — the reference lines
//    chartLabels    — the texts of the chart's labels
//    hoverAt        — moves the mouse over a category
//    tooltipBox     — the tooltip's content box
//
//  Used by:
//    - components/charts — the recharts-based chart tests
// -----------------------------------------------------------

import { fireEvent, waitFor } from '@testing-library/react';
import { settle } from '../backend/contract';







// -----------------------------------------------------------
// atFixedSize
// -----------------------------------------------------------
//
// The factory a chart test hands to vi.mock('recharts'): the
// real module with ResponsiveContainer replaced by one of a
// fixed size (800 × 400 unless told otherwise), so the chart
// inside is drawn as in a browser card of that size.
// Everything else stays the real library.
//
// Used by:
//   - the vi.mock('recharts') of every recharts chart test
// -----------------------------------------------------------

export function atFixedSize(recharts, { width = 800, height = 400 } = {}) {

  function FixedSizeContainer({ children }) {
    return <recharts.ResponsiveContainer width={width} height={height}>{children}</recharts.ResponsiveContainer>;
  }

  return { ...recharts, ResponsiveContainer: FixedSizeContainer };
}







// -----------------------------------------------------------
// axisTicks
// -----------------------------------------------------------
//
// The tick labels of the x or the y axis as the user reads
// them, in the order recharts draws them (left to right, or
// bottom to top for a number axis).
//
// Used by:
//   - the chart tests
// -----------------------------------------------------------

export function axisTicks(container, axis) {
  return [...container.querySelectorAll(`.recharts-${axis}Axis-tick-labels .recharts-cartesian-axis-tick-value`)]
    .map((tick) => tick.textContent);
}







// -----------------------------------------------------------
// drawnLines
// -----------------------------------------------------------
//
// Every drawn line series: its name, stroke color, dash
// pattern (null when solid), stroke width and path.
//
// Used by:
//   - the line and dot-whisker chart tests
// -----------------------------------------------------------

export function drawnLines(container) {
  return [...container.querySelectorAll('path.recharts-line-curve')].map((path) => ({
    name: path.getAttribute('name'),
    stroke: path.getAttribute('stroke'),
    dash: path.getAttribute('stroke-dasharray'),
    width: path.getAttribute('stroke-width'),
    d: path.getAttribute('d'),
  }));
}







// -----------------------------------------------------------
// drawnAreas
// -----------------------------------------------------------
//
// Every filled area — a confidence band or the soft fill
// under a single line: its fill color and opacity.
//
// Used by:
//   - the line chart tests
// -----------------------------------------------------------

export function drawnAreas(container) {
  return [...container.querySelectorAll('path.recharts-area-area')].map((path) => ({
    fill: path.getAttribute('fill'),
    opacity: path.getAttribute('fill-opacity'),
  }));
}







// -----------------------------------------------------------
// drawnBars
// -----------------------------------------------------------
//
// Every bar in drawing order (series by series, category by
// category): its series name, fill and size in px — a bar
// below the baseline of a column chart has a negative height.
//
// Used by:
//   - the bar chart tests
// -----------------------------------------------------------

export function drawnBars(container) {
  return [...container.querySelectorAll('.recharts-bar-rectangle path')].map((path) => ({
    name: path.getAttribute('name'),
    fill: path.getAttribute('fill'),
    width: Number(path.getAttribute('width')),
    height: Number(path.getAttribute('height')),
  }));
}







// -----------------------------------------------------------
// drawnDots
// -----------------------------------------------------------
//
// Every dot drawn on a line: its fill and radius.
//
// Used by:
//   - the line and dot-whisker chart tests
// -----------------------------------------------------------

export function drawnDots(container) {
  return [...container.querySelectorAll('circle.recharts-line-dot')].map((dot) => ({
    fill: dot.getAttribute('fill'),
    r: Number(dot.getAttribute('r')),
  }));
}







// -----------------------------------------------------------
// drawnSymbols
// -----------------------------------------------------------
//
// Every scatter point: its series name, fill, size in px (the
// symbol's width) and the element itself, which the
// calibration tests hover.
//
// Used by:
//   - the calibration chart tests
// -----------------------------------------------------------

export function drawnSymbols(container) {
  return [...container.querySelectorAll('.recharts-scatter-symbol path.recharts-symbols')].map((symbol) => ({
    name: symbol.getAttribute('name'),
    fill: symbol.getAttribute('fill'),
    size: Number(symbol.getAttribute('width')),
    element: symbol,
  }));
}







// -----------------------------------------------------------
// whiskerCount
// -----------------------------------------------------------
//
// How many error bars (one per data point that has one) the
// chart drew.
//
// Used by:
//   - the bar, calibration and dot-whisker chart tests
// -----------------------------------------------------------

export function whiskerCount(container) {
  return container.querySelectorAll('.recharts-errorBar').length;
}







// -----------------------------------------------------------
// referenceLines
// -----------------------------------------------------------
//
// Every reference line: its stroke color and end points in
// px (a horizontal line has equal y ends, a vertical one
// equal x ends). recharts draws a line's label apart from it,
// in a layer above the plot — chartLabels reads those.
//
// Used by:
//   - the chart tests
// -----------------------------------------------------------

export function referenceLines(container) {
  return [...container.querySelectorAll('.recharts-reference-line line')].map((line) => ({
    stroke: line.getAttribute('stroke'),
    x1: Number(line.getAttribute('x1')),
    y1: Number(line.getAttribute('y1')),
    x2: Number(line.getAttribute('x2')),
    y2: Number(line.getAttribute('y2')),
  }));
}







// -----------------------------------------------------------
// chartLabels
// -----------------------------------------------------------
//
// The texts of every label the chart draws — the reference
// lines' labels and the axis titles — in drawing order.
//
// Used by:
//   - the chart tests
// -----------------------------------------------------------

export function chartLabels(container) {
  return [...container.querySelectorAll('.recharts-label')].map((label) => label.textContent);
}







// -----------------------------------------------------------
// hoverAt
// -----------------------------------------------------------
//
// Moves the mouse over a category of the chart — to the spot
// of the named tick label on the category axis ('x' for
// columns and lines, 'y' for horizontal bars and whiskers)
// — and waits until recharts' tooltip is headed by that same
// label, so the test reads the hovered category's box and
// never a stale one.
//
// Used by:
//   - the line, bar and dot-whisker chart tests
// -----------------------------------------------------------

export async function hoverAt(container, label, axis = 'x') {

  const tick = [...container.querySelectorAll(`.recharts-${axis}Axis-tick-labels .recharts-cartesian-axis-tick-value`)]
    .find((candidate) => candidate.textContent === label);
  if (!tick) throw new Error(`no ${axis} tick "${label}"`);

  const x = axis === 'x' ? Number(tick.getAttribute('x')) : 400;
  const y = axis === 'y' ? Number(tick.getAttribute('y')) : 150;
  fireEvent.mouseMove(container.querySelector('.recharts-wrapper'), { clientX: x, clientY: y });

  await waitFor(() => {
    const header = tooltipBox(container)?.firstElementChild?.textContent;
    if (header !== label) throw new Error(`the tooltip shows "${header}", not "${label}"`);
  });
  await settle();
}







// -----------------------------------------------------------
// tooltipBox
// -----------------------------------------------------------
//
// The tooltip content recharts shows, or null while it shows
// none.
//
// Used by:
//   - the chart tests
// -----------------------------------------------------------

export function tooltipBox(container) {
  return container.querySelector('.recharts-tooltip-wrapper')?.firstElementChild ?? null;
}
