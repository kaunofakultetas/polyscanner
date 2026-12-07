// -----------------------------------------------------------
//  [*] Charts — palette and chart chrome
//
//  Every chart color in the app comes from here, each doing
//  exactly one job:
//
//    SERIES_COLORS  — categorical identity, assigned in this
//                     fixed order, never cycled (a 9th series
//                     folds into "Other" / small multiples)
//    DIVERGING      — polarity around a baseline (up / down,
//                     above / below): blue ↔ red, grey middle
//    CANDLE_COLORS  — the candle chart's up / down pair (the
//                     diverging poles) + volume tints
//    CHART_CHROME   — grid, axes, ticks, crosshair: the app's
//                     warm neutrals, recessive hairlines
//
//  The categorical palette opens with the brand: a burgundy
//  rose (the VU burgundy itself is too dark for the marks'
//  lightness band), then aqua and blue, its cool
//  counterparts; violet and magenta are left out. The order
//  was chosen by enumerating every ordering with the rose
//  first and validating each with the dataviz six-checks
//  script against the white panel surface: all eight pass
//  the lightness band, chroma floor, adjacent CVD separation
//  (worst ΔE 15.3) and the normal-vision floor (20.8); the
//  first three also pass all-pairs (worst ΔE 20.1 — scatter
//  / calibration charts cap at three series). Aqua and amber
//  sit under 3:1 contrast on white — which is why every
//  ChartCard can switch to its table view.
//
//  Status colors are NOT here on purpose: good / warn / bad
//  mean state, never "series 4" (globals.css, StatusChip).
// -----------------------------------------------------------







// -----------------------------------------------------------
// SERIES_COLORS
// -----------------------------------------------------------
//
// The eight categorical slots, in assignment order:
// burgundy rose, aqua, blue, orange, ocean, red, amber,
// green.
//
// Used by:
//   - seriesColor (below)
// -----------------------------------------------------------

export const SERIES_COLORS = ['#9c1752', '#1baf7a', '#2a78d6', '#eb6834', '#0e8fb0', '#e34948', '#eda100', '#008300'];







// -----------------------------------------------------------
// DEEMPHASIS
// -----------------------------------------------------------
//
// The grey for context marks — "the rest" in an emphasis
// chart, the "Other" fold of a long tail.
//
// Used by:
//   - seriesColor (below) — past the eighth slot
//   - BarChart — non-highlighted bars
// -----------------------------------------------------------

export const DEEMPHASIS = '#cdc5ca';







// -----------------------------------------------------------
// DIVERGING
// -----------------------------------------------------------
//
// Polarity: `positive` above the baseline, `negative` below,
// `neutral` the grey midpoint (never a hue).
//
// Used by:
//   - BarChart — diverging bars (PnL, biases)
//   - CANDLE_COLORS (below)
// -----------------------------------------------------------

export const DIVERGING = {
  positive: '#2a78d6',
  negative: '#e34948',
  neutral: '#d6cfd3',
};







// -----------------------------------------------------------
// CANDLE_COLORS
// -----------------------------------------------------------
//
// Up candles are HOLLOW blue (white body, blue outline), down
// candles solid red — the fill is a second channel next to
// the hue, so direction survives color-blindness and print.
// Volume bars take the same poles at low opacity.
//
// Used by:
//   - CandleChart
// -----------------------------------------------------------

export const CANDLE_COLORS = {
  up: DIVERGING.positive,
  down: DIVERGING.negative,
  upBody: '#ffffff',
  volumeUp: 'rgba(42, 120, 214, 0.35)',
  volumeDown: 'rgba(227, 73, 72, 0.35)',
};







// -----------------------------------------------------------
// CHART_CHROME
// -----------------------------------------------------------
//
// Surface and furniture: solid hairline grid one step off
// white, a slightly darker baseline, tick labels in the
// muted text grey (5.2:1 on white), crosshair and reference
// lines in a mid grey — the neutrals of globals.css, so a
// chart sits in its panel like the rest of the page.
//
// Used by:
//   - AXIS_TICK (below), every chart component
// -----------------------------------------------------------

export const CHART_CHROME = {
  surface: '#ffffff',
  grid: '#eee9ec',
  axis: '#d6cfd3',
  tick: '#736a70',
  text: '#201b1e',
  textSecondary: '#5c5459',
  crosshair: '#a39aa0',
  reference: '#a39aa0',
  fontFamily: "Archivo, system-ui, -apple-system, 'Segoe UI', sans-serif",
};







// -----------------------------------------------------------
// AXIS_TICK
// -----------------------------------------------------------
//
// The recharts tick style: 12 px muted grey, tabular figures
// so stacked tick labels line up.
//
// Used by:
//   - LineChart, BarChart, CalibrationChart, DotWhiskerChart
// -----------------------------------------------------------

export const AXIS_TICK = {
  fill: CHART_CHROME.tick,
  fontSize: 12,
  fontFamily: CHART_CHROME.fontFamily,
  style: { fontVariantNumeric: 'tabular-nums' },
};







// -----------------------------------------------------------
// seriesColor
// -----------------------------------------------------------
//
// The color of the `index`-th series: its fixed slot, or the
// de-emphasis grey past the eighth — never a generated or
// recycled hue. Callers key the index to the ENTITY (its
// position in the full series list), not to its rank after a
// filter, so a survivor never changes color.
//
// Used by:
//   - LineChart, BarChart, CalibrationChart, DotWhiskerChart
// -----------------------------------------------------------

export function seriesColor(index) {
  return SERIES_COLORS[index] ?? DEEMPHASIS;
}
