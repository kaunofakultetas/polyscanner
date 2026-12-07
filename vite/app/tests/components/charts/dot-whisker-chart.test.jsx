// -----------------------------------------------------------
//  [*] Tests — DotWhiskerChart (estimates with intervals)
//
//  The dot-and-whisker chart drawn for real — recharts at a
//  fixed 800 × 400 (support/b/recharts.jsx) — inside the
//  production frame:
//
//    - the layout: categories down the y axis by default (long
//      labels), along the x axis when vertical (many short
//      ones)
//    - the marks: one dot per estimate in the series' slot
//      color (or the one colorIndex names) with no line
//      between them, a whisker for every row with both bounds
//      as numbers and none for the others
//    - the "no effect" reference line with its label, the
//      value axis through the caller's formatter and fixed
//      domain and ticks
//    - the tooltip of the hovered category: the estimate, its
//      interval, the series name and the sample size — the
//      value alone for a row without bounds or sample
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { axisTicks, chartLabels, drawnDots, drawnLines, hoverAt, referenceLines, tooltipBox, whiskerCount } from '../../support/b/recharts';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';


vi.mock('recharts', async (importOriginal) => {
  const { atFixedSize } = await import('../../support/b/recharts');
  return atFixedSize(await importOriginal());
});


// The calibration slope per category, with its interval and
// sample; the crypto row has the estimate only
const SLOPES = [
  { label: 'Sports', value: 1.04, lo: 0.98, hi: 1.1, n: 18342 },
  { label: 'Politics', value: 0.93, lo: 0.88, hi: 0.99, n: 6120 },
  { label: 'Crypto', value: 1.01 },
];







// -----------------------------------------------------------
// twoDecimals
// -----------------------------------------------------------
//
// A slope the way the study prints it — two fixed
// decimals.
//
// Used by:
//   - renderChart (below) — the value formatter
// -----------------------------------------------------------

function twoDecimals(value) {
  return Number(value).toFixed(2);
}







// -----------------------------------------------------------
// renderChart
// -----------------------------------------------------------
//
// Mounts the chart over the three slopes with the given props
// (named "Slope", two decimals, the perfect slope as the
// reference unless the test says otherwise).
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderChart(props = {}) {
  return renderPage(
    <DotWhiskerChart data={SLOPES} name="Slope" valueFormat={twoDecimals} reference={{ value: 1, label: 'Perfect' }} {...props} />,
  );
}







// -----------------------------------------------------------
// tooltipRows
// -----------------------------------------------------------
//
// The tooltip's lines after the hover, as the user reads
// them.
//
// Used by:
//   - the tooltip tests (below)
// -----------------------------------------------------------

function tooltipRows(container) {
  return [...tooltipBox(container).children].map((line) => line.textContent);
}







// -----------------------------------------------------------
// The layout
// -----------------------------------------------------------
//
// Long category labels down the side, many short ones along
// the bottom.
// -----------------------------------------------------------

describe('DotWhiskerChart — the layout', () => {

  it('lists the categories down the y axis by default, the values along x', () => {
    const { container } = renderChart();
    expect(axisTicks(container, 'y')).toEqual(['Sports', 'Politics', 'Crypto']);
    expect(axisTicks(container, 'x').every((tick) => /^\d\.\d\d$/.test(tick))).toBe(true);
  });


  it('puts the categories along the x axis when vertical', () => {
    const { container } = renderChart({ orientation: 'vertical' });
    expect(axisTicks(container, 'x')).toEqual(['Sports', 'Politics', 'Crypto']);
    expect(axisTicks(container, 'y').every((tick) => /^\d\.\d\d$/.test(tick))).toBe(true);
  });


  it('fixes the value axis to the domain and the ticks it is given', () => {
    const { container } = renderChart({ domain: [0.8, 1.2], ticks: [0.8, 1, 1.2] });
    expect(axisTicks(container, 'x')).toEqual(['0.80', '1.00', '1.20']);
  });


  it('prints raw values on the axis without a formatter', () => {
    const { container } = renderChart({ valueFormat: undefined, domain: [0.8, 1.2], ticks: [0.8, 1, 1.2] });
    expect(axisTicks(container, 'x')).toEqual(['0.8', '1', '1.2']);
  });
});







// -----------------------------------------------------------
// The marks
// -----------------------------------------------------------
//
// A dot per estimate, a whisker per interval, the reference
// where "no effect" sits.
// -----------------------------------------------------------

describe('DotWhiskerChart — the marks', () => {

  it('draws one dot per estimate in the series\' color, with no line between them', () => {
    const { container } = renderChart();
    expect(drawnDots(container)).toEqual([
      { fill: '#9c1752', r: 4.5 },
      { fill: '#9c1752', r: 4.5 },
      { fill: '#9c1752', r: 4.5 },
    ]);
    expect(drawnLines(container).map((line) => line.stroke)).toEqual(['none']);
  });


  it('takes the hue of the slot its colorIndex names', () => {
    const { container } = renderChart({ colorIndex: 1 });
    expect(new Set(drawnDots(container).map((dot) => dot.fill))).toEqual(new Set(['#1baf7a']));
  });


  it('draws a whisker for every row with both bounds, none for a row without', () => {
    const { container } = renderChart();
    expect(whiskerCount(container)).toBe(2);
  });


  it('draws no whisker for a row whose bound is not a number', () => {
    const data = SLOPES.map((row, index) => (index === 0 ? { ...row, lo: 'n/a' } : row));
    const { container } = renderChart({ data });
    expect(whiskerCount(container)).toBe(1);
    expect(drawnDots(container)).toHaveLength(3);
  });


  it('draws the "no effect" line across the categories with its label', () => {
    const { container } = renderChart();
    const [line] = referenceLines(container);
    expect(line.stroke).toBe('#a39aa0');
    expect(line.x1).toBe(line.x2);
    expect(chartLabels(container)).toEqual(['Perfect']);
  });


  it('lays the reference line along the categories when vertical', () => {
    const { container } = renderChart({ orientation: 'vertical' });
    const [line] = referenceLines(container);
    expect(line.y1).toBe(line.y2);
  });


  it('draws no reference line unless asked', () => {
    const { container } = renderChart({ reference: undefined });
    expect(referenceLines(container)).toEqual([]);
    expect(chartLabels(container)).toEqual([]);
  });


  it.each([
    ['an empty list', []],
    ['no list at all', undefined],
  ])('stands without data — %s', (_, data) => {
    const { container } = renderChart({ data });
    expect(drawnDots(container)).toEqual([]);
    expect(screen.queryByTestId('render-crashed')).toBeNull();
  });
});







// -----------------------------------------------------------
// The tooltip
// -----------------------------------------------------------
//
// The hovered category read out: "value (lo – hi) name",
// then the sample.
// -----------------------------------------------------------

describe('DotWhiskerChart — the tooltip', () => {

  it('reads the hovered estimate out with its interval, the series name and the sample', async () => {
    const { container } = renderChart();
    await hoverAt(container, 'Politics', 'y');
    expect(tooltipRows(container)).toEqual(['Politics', '0.93(0.88 – 0.99)Slope', 'n = 6,120']);
  });


  it('shows the value alone for a row without bounds or sample', async () => {
    const { container } = renderChart();
    await hoverAt(container, 'Crypto', 'y');
    expect(tooltipRows(container)).toEqual(['Crypto', '1.01Slope']);
  });


  it('finds the hovered category on a vertical chart too', async () => {
    const { container } = renderChart({ orientation: 'vertical' });
    await hoverAt(container, 'Sports');
    expect(tooltipRows(container)).toEqual(['Sports', '1.04(0.98 – 1.10)Slope', 'n = 18,342']);
  });


  it('prints raw values without a formatter', async () => {
    const { container } = renderChart({ valueFormat: undefined });
    await hoverAt(container, 'Sports', 'y');
    expect(tooltipRows(container)[1]).toBe('1.04(0.98 – 1.1)Slope');
  });
});
