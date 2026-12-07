// -----------------------------------------------------------
//  [*] Tests — CalibrationChart (the reliability diagram)
//
//  The reliability diagram drawn for real — recharts at a
//  fixed 800 × 400 (support/b/recharts.jsx) — inside the
//  production frame:
//
//    - the square 0 – 100 % grid in 20-point steps on both
//      axes, the axis titles (the price and the realized
//      frequency, or the caller's own), the diagonal of
//      perfect calibration from corner to corner in the
//      reference grey
//    - the points: one per bin in its series' slot color (or
//      the one colorIndex names), sized by the bin's sample, a
//      thin line joining each series, a whisker for every bin
//      with an interval
//    - the series: a legend of dots for two or three, none for
//      one, and never more than three (a fourth is dropped
//      from the plot and the legend)
//    - the tooltip of a hovered point: its series, the priced
//      probability, the realized frequency with its interval
//      and the bin's sample size — none for a bin that has
//      none
//
//  A legend key's shape has no accessible handle; its
//  Tailwind class is the witness (css: false, no layout).
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { fireEvent, screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { settle } from '../../support/backend/contract';
import { axisTicks, chartLabels, drawnSymbols, referenceLines, tooltipBox, whiskerCount } from '../../support/b/recharts';
import CalibrationChart from '@/components/Charts/CalibrationChart/CalibrationChart';


vi.mock('recharts', async (importOriginal) => {
  const { atFixedSize } = await import('../../support/b/recharts');
  return atFixedSize(await importOriginal());
});


// The market's bins: longshots over-priced, favorites
// under-priced; the outer bins carry an interval
const MARKET = {
  name: 'Market',
  points: [
    { p: 0.05, y: 0.03, n: 612, lo: 0.02, hi: 0.045 },
    { p: 0.25, y: 0.22, n: 1840 },
    { p: 0.5, y: 0.5, n: 4120 },
    { p: 0.75, y: 0.78, n: 1630 },
    { p: 0.95, y: 0.97, n: 580, lo: 0.955, hi: 0.982 },
  ],
};

// A second and a third forecaster on the same bins
const MODEL = { name: 'Model', points: [{ p: 0.05, y: 0.05, n: 612 }, { p: 0.5, y: 0.49, n: 4120 }] };
const FAIR = { name: 'Fair value', points: [{ p: 0.05, y: 0.04, n: 612 }, { p: 0.5, y: 0.51, n: 4120 }] };

// The 20-point ticks both axes carry
const TICKS = ['0%', '20%', '40%', '60%', '80%', '100%'];







// -----------------------------------------------------------
// hoverPoint
// -----------------------------------------------------------
//
// Moves the mouse onto one drawn point and lets recharts open
// the point's tooltip.
//
// Used by:
//   - the tooltip tests (below)
// -----------------------------------------------------------

async function hoverPoint(symbol) {
  fireEvent.mouseEnter(symbol.element);
  await settle();
}







// -----------------------------------------------------------
// The grid
// -----------------------------------------------------------
//
// The square probability grid and the diagonal every point
// is read against.
// -----------------------------------------------------------

describe('CalibrationChart — the grid', () => {

  it('runs both axes from 0 % to 100 % in 20-point steps', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    expect(axisTicks(container, 'x')).toEqual(TICKS);
    expect(axisTicks(container, 'y')).toEqual(TICKS);
  });


  it('titles the axes with the market price and the realized frequency', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    expect(chartLabels(container)).toEqual(['Market price (forecast)', 'Realized frequency']);
  });


  it('takes the axis titles the caller names', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} xLabel="Fair value" yLabel="Up frequency" />);
    expect(chartLabels(container)).toEqual(['Fair value', 'Up frequency']);
  });


  it('draws the diagonal of perfect calibration from the bottom-left to the top-right corner, in the reference grey', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    const [diagonal] = referenceLines(container);
    expect(diagonal.stroke).toBe('#a39aa0');
    expect(diagonal.x2).toBeGreaterThan(diagonal.x1);
    expect(diagonal.y2).toBeLessThan(diagonal.y1);
    // from the corner where both axes read 0 % to the one
    // where both read 100 % — the outermost grid lines
    const columns = [...container.querySelectorAll('.recharts-cartesian-grid-vertical line')].map((line) => Number(line.getAttribute('x1')));
    const rows = [...container.querySelectorAll('.recharts-cartesian-grid-horizontal line')].map((line) => Number(line.getAttribute('y1')));
    expect([diagonal.x1, diagonal.x2]).toEqual([Math.min(...columns), Math.max(...columns)]);
    expect([diagonal.y1, diagonal.y2]).toEqual([Math.max(...rows), Math.min(...rows)]);
  });
});







// -----------------------------------------------------------
// The points
// -----------------------------------------------------------
//
// One point per bin, sized by its sample, joined per series,
// with its interval as a whisker.
// -----------------------------------------------------------

describe('CalibrationChart — the points', () => {

  it('draws one point per bin in the series\' slot color', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    const symbols = drawnSymbols(container);
    expect(symbols).toHaveLength(5);
    expect(symbols.every((symbol) => symbol.fill === '#9c1752' && symbol.name === 'Market')).toBe(true);
  });


  it('sizes a point by its bin\'s sample — the bigger the bin, the bigger the point', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    const sizes = drawnSymbols(container).map((symbol) => symbol.size);
    const bySample = MARKET.points.map((point, index) => [point.n, sizes[index]]).sort(([a], [b]) => a - b);
    const ordered = bySample.map(([, size]) => size);
    expect(ordered).toEqual([...ordered].sort((a, b) => a - b));
    expect(ordered[0]).toBeLessThan(ordered.at(-1));
  });


  it('joins each series\' points with a thin line', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET, MODEL]} />);
    const joints = [...container.querySelectorAll('.recharts-scatter-line path')];
    expect(joints.map((path) => [path.getAttribute('stroke'), path.getAttribute('stroke-width')])).toEqual([
      ['#9c1752', '1.5'],
      ['#1baf7a', '1.5'],
    ]);
  });


  it('draws a whisker for every bin with an interval, none for the others', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    expect(whiskerCount(container)).toBe(2);
  });


  it('draws no whiskers for a series without intervals', () => {
    const { container } = renderPage(<CalibrationChart series={[MODEL]} />);
    expect(whiskerCount(container)).toBe(0);
  });


  it('draws no whisker for a bin with only one bound of its interval', () => {
    const halves = { name: 'Market', points: [{ p: 0.2, y: 0.18, n: 900, lo: 0.15 }, { p: 0.8, y: 0.83, n: 700, hi: 0.86 }, MARKET.points[0]] };
    const { container } = renderPage(<CalibrationChart series={[halves]} />);
    expect(whiskerCount(container)).toBe(1);
  });


  it('pins a series to the slot its colorIndex names', () => {
    const { container } = renderPage(<CalibrationChart series={[{ ...MODEL, colorIndex: 6 }]} />);
    expect(new Set(drawnSymbols(container).map((symbol) => symbol.fill))).toEqual(new Set(['#eda100']));
  });


  it.each([
    ['no series', []],
    ['series left out', undefined],
  ])('stands with %s — no points, no legend, no crash', (_, series) => {
    const { container } = renderPage(<CalibrationChart series={series} />);
    expect(container.querySelector('.recharts-surface')).toBeInTheDocument();
    expect(drawnSymbols(container)).toEqual([]);
    expect(screen.queryByRole('list')).toBeNull();
    expect(screen.queryByTestId('render-crashed')).toBeNull();
  });
});







// -----------------------------------------------------------
// The series
// -----------------------------------------------------------
//
// Any two points can sit side by side, so at most three
// series — the palette's all-pairs cap.
// -----------------------------------------------------------

describe('CalibrationChart — the series', () => {

  it('names two or three series in a legend of dots', () => {
    renderPage(<CalibrationChart series={[MARKET, MODEL, FAIR]} />);
    const items = within(screen.getByRole('list')).getAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual(['Market', 'Model', 'Fair value']);
    expect(items[2].firstElementChild).toHaveClass('rounded-full');
    expect(items[2].firstElementChild).toHaveStyle({ backgroundColor: '#2a78d6' });
  });


  it('leaves a single series to the card title — no legend', () => {
    renderPage(<CalibrationChart series={[MARKET]} />);
    expect(screen.queryByRole('list')).toBeNull();
  });


  it('shows three series at most — a fourth is dropped from the plot and the legend', () => {
    const extra = { name: 'Fourth', points: [{ p: 0.3, y: 0.3, n: 10 }] };
    const { container } = renderPage(<CalibrationChart series={[MARKET, MODEL, FAIR, extra]} />);
    expect(screen.getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Market', 'Model', 'Fair value']);
    expect(new Set(drawnSymbols(container).map((symbol) => symbol.name))).toEqual(new Set(['Market', 'Model', 'Fair value']));
  });
});







// -----------------------------------------------------------
// The tooltip
// -----------------------------------------------------------
//
// The hovered point read out, values first.
// -----------------------------------------------------------

describe('CalibrationChart — the tooltip', () => {

  it('shows no readout before a point is hovered', () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    expect(tooltipBox(container)).toBeNull();
  });


  it('reads a point out: its series, the price, the realized frequency with its interval, the sample', async () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    await hoverPoint(drawnSymbols(container)[0]);
    const lines = [...tooltipBox(container).children].map((line) => line.textContent);
    expect(lines).toEqual(['Market', '5.0% market price', '3.0% (2.0% – 4.5%) realized frequency', 'n = 612']);
  });


  it('leaves the interval out for a bin without one', async () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET]} />);
    await hoverPoint(drawnSymbols(container)[2]);
    const lines = [...tooltipBox(container).children].map((line) => line.textContent);
    expect(lines).toEqual(['Market', '50.0% market price', '50.0% realized frequency', 'n = 4,120']);
  });


  it('leaves the interval out for a bin with only one of its bounds — no half interval with a dash', async () => {
    const { container } = renderPage(<CalibrationChart series={[{ name: 'Market', points: [{ p: 0.2, y: 0.18, n: 900, lo: 0.15 }] }]} />);
    await hoverPoint(drawnSymbols(container)[0]);
    const lines = [...tooltipBox(container).children].map((line) => line.textContent);
    expect(lines).toEqual(['Market', '20.0% market price', '18.0% realized frequency', 'n = 900']);
  });


  it('marks the series by its color', async () => {
    const { container } = renderPage(<CalibrationChart series={[MARKET, MODEL]} />);
    const model = drawnSymbols(container).find((symbol) => symbol.name === 'Model');
    await hoverPoint(model);
    const header = tooltipBox(container).firstElementChild;
    expect(header).toHaveTextContent('Model');
    expect(header.firstElementChild).toHaveStyle({ backgroundColor: '#1baf7a' });
  });


  it('shows no sample size for a bin that has none', async () => {
    const { container } = renderPage(<CalibrationChart series={[{ name: 'Market', points: [{ p: 0.4, y: 0.42 }, { p: 0.6, y: 0.61 }] }]} />);
    await hoverPoint(drawnSymbols(container)[0]);
    expect(tooltipBox(container)).toHaveTextContent('40.0% market price');
    expect(tooltipBox(container).textContent).not.toMatch(/n =/);
  });
});
