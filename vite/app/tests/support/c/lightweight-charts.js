// -----------------------------------------------------------
//  [*] Test support (analysis pages) — a lightweight-charts
//  double
//
//  The market page's candle chart is drawn by TradingView's
//  lightweight-charts on a canvas. jsdom has no canvas, and
//  the harness' inert stub (getContext answers null) is not
//  enough for the library: once a series has data, its next
//  animation frame asks the price axis for its width, calls
//  ensureNotNull on the missing 2D context and throws "Value
//  is null" outside any test — vitest then reports an
//  unhandled error and fails the whole run although every
//  test passed. The market-detail tests therefore swap the
//  library for this double (vi.mock in each file).
//
//  The double is a recorder, not a renderer: every chart the
//  page creates is kept with the options it was built with,
//  its series (type, options, pane, the rows of the last
//  setData and how often they were set), how often the time
//  range was refitted, its crosshair subscribers and whether
//  it was removed. The series data is what the chart shows a
//  user, so the tests assert on it, and moveCrosshair plays
//  the user's hover through the subscribers the chart
//  registered. The enums carry the library's own values.
//
//  Split into:
//
//    ColorType … TickMarkType — the library's enums
//    CandlestickSeries,
//    HistogramSeries          — the two series definitions
//    charts                   — the charts created so far
//    lastChart                — the newest of them
//    resetCharts              — forget them (per test)
//    createChart              — the recording chart
//    moveCrosshair            — a hover played to the chart
//
//  Used by:
//    - tests/pages/market-detail/* — vi.mock('lightweight-charts')
// -----------------------------------------------------------







// -----------------------------------------------------------
// ColorType
// -----------------------------------------------------------
//
// How a chart background is painted — CandleChart asks for a
// solid one.
//
// Used by:
//   - CandleChart, through the mock
// -----------------------------------------------------------

export const ColorType = { Solid: 'solid', VerticalGradient: 'gradient' };







// -----------------------------------------------------------
// CrosshairMode
// -----------------------------------------------------------
//
// How the crosshair moves — CandleChart's is the free one.
//
// Used by:
//   - CandleChart, through the mock
// -----------------------------------------------------------

export const CrosshairMode = { Normal: 0, Magnet: 1, Hidden: 2, MagnetOHLC: 3 };







// -----------------------------------------------------------
// LineStyle
// -----------------------------------------------------------
//
// The crosshair lines' dash pattern — CandleChart's are
// solid.
//
// Used by:
//   - CandleChart, through the mock
// -----------------------------------------------------------

export const LineStyle = { Solid: 0, Dotted: 1, Dashed: 2, LargeDashed: 3, SparseDotted: 4 };







// -----------------------------------------------------------
// TickMarkType
// -----------------------------------------------------------
//
// The kinds of time-axis ticks CandleChart's tick formatter
// tells apart (year, month, day, time of day).
//
// Used by:
//   - CandleChart, through the mock
// -----------------------------------------------------------

export const TickMarkType = { Year: 0, Month: 1, DayOfMonth: 2, Time: 3, TimeWithSeconds: 4 };







// -----------------------------------------------------------
// CandlestickSeries
// -----------------------------------------------------------
//
// The candle series definition; the recorded series carries
// its type, so a test can find the candles among the series.
//
// Used by:
//   - CandleChart, through the mock
//   - the candle tests — the candle series of a chart
// -----------------------------------------------------------

export const CandlestickSeries = { type: 'Candlestick' };







// -----------------------------------------------------------
// HistogramSeries
// -----------------------------------------------------------
//
// The volume series definition (the histogram in the second
// pane).
//
// Used by:
//   - CandleChart, through the mock
//   - the candle tests — the volume series of a chart
// -----------------------------------------------------------

export const HistogramSeries = { type: 'Histogram' };







// -----------------------------------------------------------
// charts
// -----------------------------------------------------------
//
// Every chart created since the last reset, oldest first —
// the record the tests read the drawn data from.
//
// Used by:
//   - createChart, lastChart, resetCharts (below)
//   - the candle tests
// -----------------------------------------------------------

export const charts = [];







// -----------------------------------------------------------
// lastChart
// -----------------------------------------------------------
//
// The newest chart the page created, or nothing before the
// first one — the one a mounted CandleChart draws into.
//
// Used by:
//   - the candle tests — the series data on screen
// -----------------------------------------------------------

export function lastChart() {
  return charts[charts.length - 1];
}







// -----------------------------------------------------------
// resetCharts
// -----------------------------------------------------------
//
// Forgets every recorded chart, so a test only ever sees the
// charts its own render created.
//
// Used by:
//   - the market-detail tests — beforeEach
// -----------------------------------------------------------

export function resetCharts() {
  charts.length = 0;
}







// -----------------------------------------------------------
// createChart
// -----------------------------------------------------------
//
// The recording stand-in for the library's createChart: the
// container and options it was given, a series per addSeries
// (setData keeps the rows and counts the calls), two panes
// whose heights are remembered, the refits counted, the
// crosshair subscribers kept for moveCrosshair, and remove
// marking the chart gone.
//
// Used by:
//   - CandleChart, through the mock
// -----------------------------------------------------------

export function createChart(container, options) {

  const paneHeights = [null, null];

  const chart = {
    container,
    options,
    series: [],
    fits: 0,
    removed: false,
    crosshair: new Set(),
    paneHeights,

    addSeries(definition, seriesOptions, pane = 0) {
      const series = {
        type: definition.type,
        options: seriesOptions,
        pane,
        data: [],
        sets: 0,
        setData(rows) {
          series.data = rows;
          series.sets += 1;
        },
      };
      chart.series.push(series);
      return series;
    },

    panes() {
      return paneHeights.map((_, index) => ({ setHeight: (height) => { paneHeights[index] = height; } }));
    },

    timeScale() {
      return { fitContent: () => { chart.fits += 1; } };
    },

    subscribeCrosshairMove(handler) {
      chart.crosshair.add(handler);
    },

    unsubscribeCrosshairMove(handler) {
      chart.crosshair.delete(handler);
    },

    remove() {
      chart.removed = true;
    },
  };

  charts.push(chart);
  return chart;
}







// -----------------------------------------------------------
// moveCrosshair
// -----------------------------------------------------------
//
// Plays a crosshair move over the chart to its subscribers,
// the way the library reports one: the time under the
// pointer, or no time at all once the pointer has left the
// plot.
//
// Used by:
//   - the candle tests — the readout follows the hover
// -----------------------------------------------------------

export function moveCrosshair(chart, time) {
  for (const handler of chart.crosshair) handler(time === undefined ? {} : { time });
}
