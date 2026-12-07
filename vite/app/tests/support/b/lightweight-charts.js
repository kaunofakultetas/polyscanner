// -----------------------------------------------------------
//  [*] Test support (frame and building blocks) — a
//  lightweight-charts double
//
//  The candle chart draws on a canvas through TradingView's
//  lightweight-charts, which jsdom cannot paint. Its tests
//  mock the library's createChart with the double below and
//  keep everything else real (the series definitions, the
//  enums), so they can see exactly what the component asks of
//  the chart: the options it is created with and the
//  container it lives in, the two series and their options,
//  the pane heights, the data each series gets, the range
//  refits, the crosshair listener it subscribes — and that
//  the chart and the listener go away on unmount.
//
//  Split into:
//
//    charts            — every chart created in this test
//    resetCharts       — forget the previous test's charts
//    createChartDouble — the stand-in for createChart
//
//  Used by:
//    - components/charts/candle-chart.test.jsx — its mock of
//      the lightweight-charts module
// -----------------------------------------------------------

import { vi } from 'vitest';







// -----------------------------------------------------------
// charts
// -----------------------------------------------------------
//
// The charts createChartDouble made, in creation order —
// emptied by resetCharts before every test.
//
// Used by:
//   - createChartDouble (below)
//   - the candle chart tests
// -----------------------------------------------------------

export const charts = [];







// -----------------------------------------------------------
// resetCharts
// -----------------------------------------------------------
//
// Forgets every chart of the previous test.
//
// Used by:
//   - the candle chart tests — their beforeEach
// -----------------------------------------------------------

export function resetCharts() {
  charts.length = 0;
}







// -----------------------------------------------------------
// createChartDouble
// -----------------------------------------------------------
//
// Stands in for createChart: records the container and the
// options it is called with and returns a chart that keeps
// what the component does to it — `series` (each with the
// series definition, its options, its pane and the data it
// was last given; setData is a spy), two panes whose
// setHeight is a spy, a time scale whose fitContent is a
// spy, the crosshair handlers currently subscribed, and
// whether it was removed. `moveCrosshair` plays a crosshair
// move to every subscribed handler, as the library does when
// the mouse moves over the plot.
//
// Used by:
//   - the vi.mock('lightweight-charts') of the candle chart
//     tests
// -----------------------------------------------------------

export function createChartDouble(container, options) {

  const series = [];
  const panes = [{ setHeight: vi.fn() }, { setHeight: vi.fn() }];
  const timeScale = { fitContent: vi.fn() };
  const handlers = new Set();

  const chart = {
    container,
    options,
    series,
    panes: () => panes,
    paneList: panes,
    timeScale: () => timeScale,
    scale: timeScale,
    handlers,
    removed: false,

    addSeries: vi.fn((definition, seriesOptions, paneIndex = 0) => {
      const entry = { definition, options: seriesOptions, paneIndex, data: null };
      entry.setData = vi.fn((rows) => {
        entry.data = rows;
      });
      series.push(entry);
      return entry;
    }),

    subscribeCrosshairMove: vi.fn((handler) => handlers.add(handler)),
    unsubscribeCrosshairMove: vi.fn((handler) => handlers.delete(handler)),

    remove: vi.fn(() => {
      chart.removed = true;
    }),

    moveCrosshair: (param) => handlers.forEach((handler) => handler(param)),
  };

  charts.push(chart);
  return chart;
}
