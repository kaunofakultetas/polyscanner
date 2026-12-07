// -----------------------------------------------------------
//  [*] Tests — LineChart (trends over an ordered x)
//
//  The line chart drawn for real — recharts at a fixed
//  800 × 400 (support/b/recharts.jsx) — inside the production
//  frame:
//
//    - the lines: one 2 px line per series in its fixed color
//      slot (by position, or pinned by colorIndex), a model
//      curve dashed 5-4, monotone curves unless sparse
//      estimates ask for straight segments, a gap in the data
//      bridged, dots on every point when asked (per series
//      too)
//    - the legend row for two or more series (a dashed key
//      for the model curve), none for one — the card title
//      names a single series
//    - the confidence band (the series hue as a 12 % wash),
//      the soft area under a single series (10 %, never under
//      two)
//    - the axes: the formatted x and y ticks, the exact y
//      ticks given, a number x axis over the data's extent or
//      the given domain; the horizontal and the vertical
//      reference lines with their labels
//    - the tooltip at the hovered x: every series there,
//      formatted, the band's range after its value (raw
//      without a formatter, left out unless both bounds are
//      known), the title through the x formatter
//    - no data at all draws an empty frame without a crash
//
//  A legend key's shape has no accessible handle; its
//  Tailwind class is the witness (css: false, no layout).
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { axisTicks, chartLabels, drawnAreas, drawnDots, drawnLines, hoverAt, referenceLines, tooltipBox } from '../../support/b/recharts';
import { formatPercent } from '@/utils/format';
import LineChart from '@/components/Charts/LineChart/LineChart';


vi.mock('recharts', async (importOriginal) => {
  const { atFixedSize } = await import('../../support/b/recharts');
  return atFixedSize(await importOriginal());
});


// Three days of the efficiency monitor: how much of a jump
// the price absorbed (with its interval) and the mispriced
// share
const DAYS = [
  { day: '2026-10-24', absorbed: 0.58, lo: 0.52, hi: 0.64, mispriced: 0.031 },
  { day: '2026-10-25', absorbed: 0.61, lo: 0.55, hi: 0.67, mispriced: 0.028 },
  { day: '2026-10-26', absorbed: 0.66, lo: 0.6, hi: 0.72, mispriced: 0.02 },
];

// The two series of the chart above, the first one banded
const ABSORBED = { key: 'absorbed', name: 'Absorbed within 2 s', band: { lo: 'lo', hi: 'hi' } };
const MISPRICED = { key: 'mispriced', name: 'Mispriced' };







// -----------------------------------------------------------
// percent
// -----------------------------------------------------------
//
// A share the way the efficiency monitor prints it — a
// percentage with one decimal.
//
// Used by:
//   - renderChart (below) — the y formatter
// -----------------------------------------------------------

function percent(value) {
  return formatPercent(value, { digits: 1 });
}







// -----------------------------------------------------------
// shortDay
// -----------------------------------------------------------
//
// A day as the monitor's axis prints it — the month and
// the day, the year left out.
//
// Used by:
//   - renderChart (below) — the x formatter
// -----------------------------------------------------------

function shortDay(day) {
  return day.slice(5);
}







// -----------------------------------------------------------
// renderChart
// -----------------------------------------------------------
//
// Mounts the chart over the three days with the given props
// (the two series, percent values and short days unless the
// test says otherwise) and hands back the render result.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderChart(props = {}) {
  return renderPage(
    <LineChart data={DAYS} xKey="day" series={[ABSORBED, MISPRICED]} xFormat={shortDay} yFormat={percent} {...props} />,
  );
}







// -----------------------------------------------------------
// The lines
// -----------------------------------------------------------
//
// One line per series, its color fixed by its slot.
// -----------------------------------------------------------

describe('LineChart — the lines', () => {

  it('draws one 2 px line per series, each in the color slot of its position', () => {
    const { container } = renderChart();
    expect(drawnLines(container).map(({ name, stroke, width, dash }) => ({ name, stroke, width, dash }))).toEqual([
      { name: 'Absorbed within 2 s', stroke: '#9c1752', width: '2', dash: null },
      { name: 'Mispriced', stroke: '#1baf7a', width: '2', dash: null },
    ]);
  });


  it('pins a series to the slot its colorIndex names, so a survivor of a filter keeps its color', () => {
    const { container } = renderChart({ series: [{ ...MISPRICED, colorIndex: 4 }] });
    expect(drawnLines(container).map((line) => line.stroke)).toEqual(['#0e8fb0']);
  });


  it('dashes a model curve 5-4, the data staying solid', () => {
    const { container } = renderChart({ series: [ABSORBED, { ...MISPRICED, dashed: true }] });
    expect(drawnLines(container).map((line) => line.dash)).toEqual([null, '5 4']);
  });


  it('smooths a dense series and keeps sparse estimates as straight segments with curve "linear"', () => {
    const smooth = renderChart({ series: [MISPRICED] });
    expect(drawnLines(smooth.container)[0].d).toMatch(/C/);
    smooth.unmount();

    const straight = renderChart({ series: [MISPRICED], curve: 'linear' });
    expect(drawnLines(straight.container)[0].d).not.toMatch(/C/);
    expect(drawnLines(straight.container)[0].d.match(/L/g)).toHaveLength(2);
  });


  it('bridges a missing value — the line goes on through the gap', () => {
    const gap = DAYS.map((row, index) => (index === 1 ? { ...row, mispriced: null } : row));
    const { container } = renderChart({ data: gap, series: [MISPRICED], curve: 'linear' });
    const { d } = drawnLines(container)[0];
    expect(d.match(/M/g)).toHaveLength(1);
    expect(d.match(/L/g)).toHaveLength(1);
  });


  it('draws a dot on every point when asked, in the series color', () => {
    const { container } = renderChart({ dots: true });
    const dots = drawnDots(container);
    expect(dots).toHaveLength(6);
    expect(dots.filter((dot) => dot.fill === '#9c1752')).toHaveLength(3);
    expect(dots.every((dot) => dot.r === 4)).toBe(true);
  });


  it('lets one series opt out of the chart-wide dots, or opt in alone', () => {
    const optOut = renderChart({ dots: true, series: [ABSORBED, { ...MISPRICED, dots: false }] });
    expect(drawnDots(optOut.container).map((dot) => dot.fill)).toEqual(['#9c1752', '#9c1752', '#9c1752']);
    optOut.unmount();

    const optIn = renderChart({ series: [ABSORBED, { ...MISPRICED, dots: true }] });
    expect(drawnDots(optIn.container).map((dot) => dot.fill)).toEqual(['#1baf7a', '#1baf7a', '#1baf7a']);
  });


  it('draws no dots unless asked', () => {
    const { container } = renderChart();
    expect(drawnDots(container)).toEqual([]);
  });
});







// -----------------------------------------------------------
// The legend
// -----------------------------------------------------------
//
// Two or more series get the legend row; one is named by the
// card's title.
// -----------------------------------------------------------

describe('LineChart — the legend', () => {

  it('names two or more series in the legend row, a line key in each series\' color', () => {
    renderChart();
    const items = within(screen.getByRole('list')).getAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual(['Absorbed within 2 s', 'Mispriced']);
    expect(items[0].firstElementChild).toHaveStyle({ backgroundColor: '#9c1752' });
    expect(items[1].firstElementChild).toHaveStyle({ backgroundColor: '#1baf7a' });
  });


  it('gives a model curve a dashed key', () => {
    renderChart({ series: [ABSORBED, { ...MISPRICED, dashed: true, colorIndex: 5 }] });
    const key = screen.getAllByRole('listitem')[1].firstElementChild;
    expect(key).toHaveClass('border-dashed');
    expect(key).toHaveStyle({ borderColor: '#e34948' });
  });


  it('leaves a single series to the card title — no legend', () => {
    renderChart({ series: [ABSORBED] });
    expect(screen.queryByRole('list')).toBeNull();
  });
});







// -----------------------------------------------------------
// Bands and areas
// -----------------------------------------------------------
//
// A band washes the series' interval in its hue; the soft
// fill sits under a single series only.
// -----------------------------------------------------------

describe('LineChart — bands and areas', () => {

  it('washes a series\' confidence band in its own hue at 12 %', () => {
    const { container } = renderChart();
    expect(drawnAreas(container)).toEqual([{ fill: '#9c1752', opacity: '0.12' }]);
  });


  it('fills softly under a single series when asked (10 %)', () => {
    const { container } = renderChart({ series: [MISPRICED], area: true });
    expect(drawnAreas(container)).toEqual([{ fill: '#9c1752', opacity: '0.1' }]);
  });


  it('never fills under two series, whatever it is asked', () => {
    const { container } = renderChart({ series: [{ ...ABSORBED, band: undefined }, MISPRICED], area: true });
    expect(drawnAreas(container)).toEqual([]);
  });
});







// -----------------------------------------------------------
// The axes and reference lines
// -----------------------------------------------------------
//
// Ticks through the caller's formatters, a fixed set of y
// ticks, a number x axis, and the reference lines.
// -----------------------------------------------------------

describe('LineChart — the axes and reference lines', () => {

  it('labels the x ticks through xFormat', () => {
    const { container } = renderChart();
    expect(axisTicks(container, 'x')).toEqual(['10-24', '10-25', '10-26']);
  });


  it('uses exactly the y ticks it is given over a fixed domain, through yFormat', () => {
    const { container } = renderChart({ yDomain: [0, 1], yTicks: [0, 0.5, 1] });
    expect(axisTicks(container, 'y')).toEqual(['0.0%', '50.0%', '100.0%']);
  });


  it('spans a number x axis over the data\'s extent, or over the domain it is given', () => {
    const lags = [{ lag: 0, absorbed: 0.1 }, { lag: 15, absorbed: 0.5 }, { lag: 30, absorbed: 0.94 }];
    const seconds = (value) => `${value} s`;
    const extent = renderChart({ data: lags, xKey: 'lag', xType: 'number', xFormat: seconds, series: [{ key: 'absorbed', name: 'Absorbed' }] });
    const ticks = axisTicks(extent.container, 'x');
    expect(ticks[0]).toBe('0 s');
    expect(ticks.at(-1)).toBe('30 s');
    extent.unmount();

    const domain = renderChart({ data: lags, xKey: 'lag', xType: 'number', xFormat: seconds, xDomain: [0, 60], series: [{ key: 'absorbed', name: 'Absorbed' }] });
    expect(axisTicks(domain.container, 'x').at(-1)).toBe('60 s');
  });


  it('draws a labelled horizontal reference line in the reference grey', () => {
    const { container } = renderChart({ reference: { y: 0.6, label: 'Target' } });
    const [line, ...more] = referenceLines(container);
    expect(more).toEqual([]);
    expect(line.stroke).toBe('#a39aa0');
    expect(line.y1).toBe(line.y2);
    expect(chartLabels(container)).toEqual(['Target']);
  });


  it('draws a vertical reference line for an event on the x axis', () => {
    const { container } = renderChart({ referenceX: { x: '2026-10-25', label: 'Fee change' } });
    const [line] = referenceLines(container);
    expect(line.x1).toBe(line.x2);
    expect(chartLabels(container)).toEqual(['Fee change']);
  });


  it('draws a reference line without a label too, and none unless asked', () => {
    const labelled = renderChart({ reference: { y: 0.5 } });
    expect(referenceLines(labelled.container)).toHaveLength(1);
    expect(chartLabels(labelled.container)).toEqual([]);
    labelled.unmount();

    const plain = renderChart();
    expect(referenceLines(plain.container)).toEqual([]);
  });
});







// -----------------------------------------------------------
// The tooltip
// -----------------------------------------------------------
//
// One tooltip at the hovered x lists every series there.
// -----------------------------------------------------------

describe('LineChart — the tooltip', () => {

  it('lists every series at the hovered day, formatted, the band\'s range after its value', async () => {
    const { container } = renderChart();
    await hoverAt(container, '10-25');
    const box = tooltipBox(container);
    expect(within(box).getByText('10-25')).toBeInTheDocument();
    expect([...box.children].slice(1).map((row) => row.textContent)).toEqual([
      '61.0%(55.0% – 67.0%)Absorbed within 2 s',
      '2.8%Mispriced',
    ]);
  });


  it('prints the values and the range raw without a y formatter', async () => {
    const { container } = renderChart({ yFormat: undefined, xFormat: undefined });
    await hoverAt(container, '2026-10-26');
    const box = tooltipBox(container);
    expect(within(box).getByText('2026-10-26')).toBeInTheDocument();
    expect(within(box).getByText('(0.6 – 0.72)')).toBeInTheDocument();
    expect(within(box).getByText('0.66')).toBeInTheDocument();
  });


  it('leaves the range out where the band has no lower bound', async () => {
    const data = DAYS.map((row) => ({ ...row, lo: null }));
    const { container } = renderChart({ data });
    await hoverAt(container, '10-24');
    expect(tooltipBox(container).textContent).not.toMatch(/\(/);
  });


  it('leaves the range out where the band has no upper bound', async () => {
    const data = DAYS.map((row) => ({ ...row, hi: null }));
    const { container } = renderChart({ data, yFormat: (value) => Number(value).toFixed(2) });
    await hoverAt(container, '10-24');
    expect(tooltipBox(container)).toHaveTextContent('0.58');
    expect(tooltipBox(container).textContent).not.toMatch(/\(/);
  });


  it('shows no tooltip before the mouse is over the plot', () => {
    const { container } = renderChart();
    expect(tooltipBox(container)).toBeNull();
  });
});







// -----------------------------------------------------------
// No data
// -----------------------------------------------------------
//
// A chart handed nothing still stands.
// -----------------------------------------------------------

describe('LineChart — no data', () => {

  it.each([
    ['an empty list', []],
    ['no list at all', undefined],
  ])('draws an empty frame for %s, no dots, no crash', (_, data) => {
    const { container } = renderChart({ data, dots: true });
    expect(container.querySelector('.recharts-surface')).toBeInTheDocument();
    expect(drawnDots(container)).toEqual([]);
    expect(screen.queryByTestId('render-crashed')).toBeNull();
  });
});
