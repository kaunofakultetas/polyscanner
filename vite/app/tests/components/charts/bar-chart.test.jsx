// -----------------------------------------------------------
//  [*] Tests — BarChart (magnitude per category)
//
//  The bar chart drawn for real — recharts at a fixed
//  800 × 400 (support/b/recharts.jsx) — inside the production
//  frame:
//
//    - the marks: one bar per category, never thicker than
//      24 px, all growing from one baseline
//    - the color modes: one hue per series (a legend of
//      squares for two or more), a single diverging series
//      colored by sign (blue above zero, red below), a
//      highlight in the accent with the rest in grey, the
//      slot a colorIndex names — and sign colors left to a
//      single series
//    - the value axis anchored at zero (all positive starts
//      at 0, all negative ends there, an interval reaching
//      across zero spans it), a caller's valueDomain clamping
//      it instead
//    - the error bars from the absolute lo / hi bounds — per
//      series, or through the single-series shorthand — and
//      none for a row missing a bound
//    - the zero line under a diverging chart, the labelled
//      reference line, columns and horizontal bars
//    - the tooltip of the hovered category: the value with
//      its interval, through the caller's formatters, its key
//      in the color its bar is drawn in — the series color,
//      a diverging chart's red for a loss, a highlight
//      chart's grey for the rest
//
//  A legend key's shape has no accessible handle; its
//  Tailwind class is the witness (css: false, no layout).
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { axisTicks, chartLabels, drawnBars, hoverAt, referenceLines, tooltipBox, whiskerCount } from '../../support/b/recharts';
import { formatPercent } from '@/utils/format';
import BarChart from '@/components/Charts/BarChart/BarChart';


vi.mock('recharts', async (importOriginal) => {
  const { atFixedSize } = await import('../../support/b/recharts');
  return atFixedSize(await importOriginal());
});


// The return per dollar by price bin, with its interval — the
// longshot bins lose, the favorites earn a little; the
// 15-minute windows beside the 5-minute ones
const BINS = [
  { bin: '0–10¢', ret: -0.12, lo: -0.2, hi: -0.04, ret15: -0.08 },
  { bin: '10–30¢', ret: -0.03, lo: -0.07, hi: 0.01, ret15: -0.01 },
  { bin: '30–70¢', ret: 0.01, lo: -0.01, hi: 0.03, ret15: 0.02 },
  { bin: '70–100¢', ret: 0.02, lo: 0, hi: 0.04, ret15: 0.03 },
];

// The series of the chart above
const RETURN = { key: 'ret', name: 'Return per $' };
const RETURN_15 = { key: 'ret15', name: '15 min' };

// The colors a user sees: the first two categorical slots, the
// diverging poles (a signed series) and the de-emphasis grey
const ROSE = '#9c1752';
const AQUA = '#1baf7a';
const BLUE = '#2a78d6';
const RED = '#e34948';
const GREY = '#cdc5ca';







// -----------------------------------------------------------
// percent
// -----------------------------------------------------------
//
// A return the way the study's charts print it — a whole
// percentage, the true minus for a loss.
//
// Used by:
//   - renderChart (below) — the value formatter
// -----------------------------------------------------------

function percent(value) {
  return formatPercent(value, { digits: 0 });
}







// -----------------------------------------------------------
// renderChart
// -----------------------------------------------------------
//
// Mounts the chart over the four bins with the given props
// (the one return series in percent unless the test says
// otherwise) and hands back the render result.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderChart(props = {}) {
  return renderPage(<BarChart data={BINS} categoryKey="bin" series={[RETURN]} valueFormat={percent} {...props} />);
}







// -----------------------------------------------------------
// The bars and their colors
// -----------------------------------------------------------
//
// One hue per series unless one series diverges or is
// highlighted.
// -----------------------------------------------------------

describe('BarChart — the bars and their colors', () => {

  it('draws one bar per category in the series\' slot color, never thicker than 24 px', () => {
    const { container } = renderChart();
    const bars = drawnBars(container);
    expect(bars.map((bar) => bar.fill)).toEqual([ROSE, ROSE, ROSE, ROSE]);
    expect(bars.every((bar) => bar.width > 0 && bar.width <= 24)).toBe(true);
    expect(bars.map((bar) => bar.name)).toEqual(Array(4).fill('Return per $'));
  });


  it('grows every bar from the zero baseline — below it for a loss, above it for a gain', () => {
    const { container } = renderChart();
    expect(drawnBars(container).map((bar) => Math.sign(bar.height))).toEqual([-1, -1, 1, 1]);
  });


  it('colors a diverging series by sign — red below zero, blue above', () => {
    const { container } = renderChart({ diverging: true });
    expect(drawnBars(container).map((bar) => bar.fill)).toEqual([RED, RED, BLUE, BLUE]);
  });


  it('highlights the rows the caller picks in the accent and greys the rest', () => {
    const { container } = renderChart({ highlight: (row) => row.bin === '70–100¢' });
    expect(drawnBars(container).map((bar) => bar.fill)).toEqual([GREY, GREY, GREY, ROSE]);
  });


  it('takes the accent of the slot a colorIndex names', () => {
    const { container } = renderChart({ series: [{ ...RETURN, colorIndex: 2 }], highlight: (row) => row.ret > 0 });
    expect(drawnBars(container).map((bar) => bar.fill)).toEqual([GREY, GREY, BLUE, BLUE]);
  });


  it('lets the sign win over a highlight on a diverging chart', () => {
    const { container } = renderChart({ diverging: true, highlight: () => false });
    expect(drawnBars(container).map((bar) => bar.fill)).toEqual([RED, RED, BLUE, BLUE]);
  });


  it('gives two series one color each — bars series by series — and a legend of filled squares', () => {
    const { container } = renderChart({ series: [RETURN, RETURN_15] });
    expect(drawnBars(container).map((bar) => bar.fill)).toEqual([ROSE, ROSE, ROSE, ROSE, AQUA, AQUA, AQUA, AQUA]);
    const items = within(screen.getByRole('list')).getAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual(['Return per $', '15 min']);
    expect(items[1].firstElementChild).toHaveStyle({ backgroundColor: AQUA });
    expect(items[1].firstElementChild).toHaveClass('rounded-[2px]');
  });


  it('keeps the series colors on two series even when asked to diverge — sign colors are for one series', () => {
    const { container } = renderChart({ series: [RETURN, RETURN_15], diverging: true });
    expect(new Set(drawnBars(container).map((bar) => bar.fill))).toEqual(new Set([ROSE, AQUA]));
  });


  it('leaves a single series to the card title — no legend', () => {
    renderChart();
    expect(screen.queryByRole('list')).toBeNull();
  });
});







// -----------------------------------------------------------
// The value axis
// -----------------------------------------------------------
//
// Zero is always on the axis — the baseline every bar grows
// from — unless the caller fixes the domain.
// -----------------------------------------------------------

describe('BarChart — the value axis', () => {

  const SMALL_GAINS = [{ bin: 'A', ret: 0.02 }, { bin: 'B', ret: 0.05 }, { bin: 'C', ret: 0.09 }];


  it('starts the axis of all-positive values at zero', () => {
    const { container } = renderChart({ data: SMALL_GAINS });
    expect(axisTicks(container, 'y')[0]).toBe('0%');
  });


  it('ends the axis of all-negative values at zero', () => {
    const losses = SMALL_GAINS.map((row) => ({ ...row, ret: -row.ret }));
    const { container } = renderChart({ data: losses });
    expect(axisTicks(container, 'y').at(-1)).toBe('0%');
  });


  it('spans zero when a positive estimate\'s interval reaches below it', () => {
    const data = [{ bin: 'A', ret: 0.03, lo: -0.02, hi: 0.08 }, { bin: 'B', ret: 0.05, lo: 0.01, hi: 0.09 }];
    const { container } = renderChart({ data, errors: { lo: 'lo', hi: 'hi' } });
    const ticks = axisTicks(container, 'y');
    expect(ticks.some((tick) => tick.startsWith('−'))).toBe(true);
    expect(ticks).toContain('0%');
  });


  it('clamps the axis to a valueDomain the caller gives — a return below it is clipped, not stretched to', () => {
    const { container } = renderChart({ valueDomain: [-0.1, 0.05] });
    const ticks = axisTicks(container, 'y');
    expect(ticks[0]).toBe('−10%');
    expect(ticks.at(-1)).toBe('5%');
  });


  it('formats the value ticks through valueFormat', () => {
    const { container } = renderChart({ data: SMALL_GAINS, valueFormat: (value) => `${Math.round(value * 1000) / 10} %` });
    expect(axisTicks(container, 'y')[0]).toBe('0 %');
  });
});







// -----------------------------------------------------------
// Error bars and reference lines
// -----------------------------------------------------------
//
// The study's absolute bounds become whiskers; the baseline
// and the caller's reference stand across the plot.
// -----------------------------------------------------------

describe('BarChart — error bars and reference lines', () => {

  it('draws a whisker per bar from the chart-level errors of a single series', () => {
    const { container } = renderChart({ errors: { lo: 'lo', hi: 'hi' } });
    expect(whiskerCount(container)).toBe(4);
  });


  it('draws whiskers for the series that carry errors, none for the rest', () => {
    const { container } = renderChart({ series: [{ ...RETURN, errors: { lo: 'lo', hi: 'hi' } }, RETURN_15] });
    expect(whiskerCount(container)).toBe(4);
  });


  it('keeps the chart-level shorthand to a single series', () => {
    const { container } = renderChart({ series: [RETURN, RETURN_15], errors: { lo: 'lo', hi: 'hi' } });
    expect(whiskerCount(container)).toBe(0);
  });


  it('skips the whisker of a row missing a bound', () => {
    const data = BINS.map((row, index) => (index === 1 ? { ...row, hi: null } : row));
    const { container } = renderChart({ data, errors: { lo: 'lo', hi: 'hi' } });
    expect(whiskerCount(container)).toBe(3);
  });


  it('draws the zero line under a diverging chart, in the axis grey and unlabelled', () => {
    const { container } = renderChart({ diverging: true });
    const [line, ...more] = referenceLines(container);
    expect(more).toEqual([]);
    expect(line.stroke).toBe('#d6cfd3');
    expect(line.y1).toBe(line.y2);
    expect(chartLabels(container)).toEqual([]);
  });


  it('draws the caller\'s labelled reference line instead', () => {
    const { container } = renderChart({ reference: { value: -0.05, label: 'Costs' } });
    expect(referenceLines(container)).toHaveLength(1);
    expect(chartLabels(container)).toEqual(['Costs']);
  });


  it('draws no reference line unless asked or diverging', () => {
    const { container } = renderChart();
    expect(referenceLines(container)).toEqual([]);
  });
});







// -----------------------------------------------------------
// Orientation
// -----------------------------------------------------------
//
// Columns by default; horizontal bars put the categories
// down the y axis for long labels.
// -----------------------------------------------------------

describe('BarChart — orientation', () => {

  it('stands the bars as columns, the categories along the x axis', () => {
    const { container } = renderChart();
    expect(axisTicks(container, 'x')).toEqual(['0–10¢', '10–30¢', '30–70¢', '70–100¢']);
  });


  it('lays them horizontally with the categories down the y axis, the values along x', () => {
    const { container } = renderChart({ orientation: 'horizontal', diverging: true });
    expect(axisTicks(container, 'y')).toEqual(['0–10¢', '10–30¢', '30–70¢', '70–100¢']);
    expect(axisTicks(container, 'x').every((tick) => tick.endsWith('%'))).toBe(true);
    const [zero] = referenceLines(container);
    expect(zero.x1).toBe(zero.x2);
  });


  it('formats the category ticks through categoryFormat', () => {
    const { container } = renderChart({ categoryFormat: (bin) => `Price ${bin}` });
    expect(axisTicks(container, 'x')[0]).toBe('Price 0–10¢');
  });
});







// -----------------------------------------------------------
// The tooltip
// -----------------------------------------------------------
//
// The hovered category's value, its interval when the series
// has one, through the caller's formatters.
// -----------------------------------------------------------

describe('BarChart — the tooltip', () => {

  it('shows the hovered bin\'s value and its interval', async () => {
    const { container } = renderChart({ errors: { lo: 'lo', hi: 'hi' } });
    await hoverAt(container, '10–30¢');
    const box = tooltipBox(container);
    expect(within(box).getByText('10–30¢')).toBeInTheDocument();
    expect([...box.children].slice(1).map((row) => row.textContent)).toEqual(['−3%(−7% – 1%)Return per $']);
  });


  it('leaves the interval out for a row missing a bound', async () => {
    const data = BINS.map((row, index) => (index === 1 ? { ...row, lo: null } : row));
    const { container } = renderChart({ data, errors: { lo: 'lo', hi: 'hi' } });
    await hoverAt(container, '10–30¢');
    expect([...tooltipBox(container).children].slice(1).map((row) => row.textContent)).toEqual(['−3%Return per $']);
  });


  it('lists both series of a two-series chart, without an interval where none is known', async () => {
    const { container } = renderChart({ series: [RETURN, RETURN_15] });
    await hoverAt(container, '70–100¢');
    expect([...tooltipBox(container).children].slice(1).map((row) => row.textContent)).toEqual(['2%Return per $', '3%15 min']);
  });


  it('titles the tooltip through categoryFormat', async () => {
    const { container } = renderChart({ categoryFormat: (bin) => `Price ${bin}` });
    await hoverAt(container, 'Price 30–70¢');
    expect(within(tooltipBox(container)).getByText('Price 30–70¢')).toBeInTheDocument();
  });


  it('finds the hovered bar on a horizontal chart too', async () => {
    const { container } = renderChart({ orientation: 'horizontal' });
    await hoverAt(container, '0–10¢', 'y');
    expect([...tooltipBox(container).children].slice(1).map((row) => row.textContent)).toEqual(['−12%Return per $']);
  });


  it('prints raw values without a formatter', async () => {
    const { container } = renderChart({ valueFormat: undefined, errors: { lo: 'lo', hi: 'hi' } });
    await hoverAt(container, '30–70¢');
    expect([...tooltipBox(container).children].slice(1).map((row) => row.textContent)).toEqual(['0.01(-0.01 – 0.03)Return per $']);
  });


  it('keys the hovered row in the series color on a plain chart', async () => {
    const { container } = renderChart();
    await hoverAt(container, '70–100¢');
    expect(tooltipBox(container).children[1].firstElementChild).toHaveStyle({ backgroundColor: ROSE });
  });


  it('keys a hovered red bar of a diverging chart in red, as it is drawn', async () => {
    const { container } = renderChart({ diverging: true });
    await hoverAt(container, '0–10¢');
    expect(tooltipBox(container).children[1]).toHaveTextContent('−12%');
    expect(tooltipBox(container).children[1].firstElementChild).toHaveStyle({ backgroundColor: RED });
  });


  it('keys a greyed bar of a highlight chart in grey, as it is drawn', async () => {
    const { container } = renderChart({ highlight: (row) => row.bin === '70–100¢' });
    await hoverAt(container, '0–10¢');
    expect(tooltipBox(container).children[1].firstElementChild).toHaveStyle({ backgroundColor: GREY });
  });
});
