// -----------------------------------------------------------
//  [*] Charts — CandleChart
//
//  Hourly OHLC candles of a market (TradingView's
//  lightweight-charts, canvas-rendered — thousands of
//  candles pan and zoom smoothly) with the maker volume as a
//  histogram in its OWN pane below: two measures, two
//  scales, never one plot with a second y-axis.
//
//  Prices are token1-equivalent (the probability of outcome
//  0) printed in cents; up candles are hollow blue, down
//  candles solid red (fill + hue, see CANDLE_COLORS).
//
//  Time: the chart library only knows UTC. Bucket times are
//  shifted by the viewer's UTC offset at that moment before
//  they go in, so the axis and the crosshair read LOCAL wall
//  time and day ticks sit on local midnight. The one autumn
//  hour that exists twice (DST end) would map two buckets
//  onto the same wall time; the later one moves a minute on,
//  because the series needs strictly increasing times.
//
//  Readout: the row above the plot shows the hovered candle
//  (or the newest one) — time, open / high / low / close,
//  VWAP, volume, fill count — so no value is hover-only.
//
//  Split into (root component last):
//
//    AXIS_LABEL               — UTC-clock formatter for the
//                               shifted times
//    toChartTime              — Date → shifted chart seconds
//    formatChartTime          — chart seconds → "YYYY-MM-DD HH:MM"
//    tickMark                 — axis tick label per tick type
//    toSeriesRows             — API candles → the two series
//    CandleReadout            — the OHLC row above the plot
//    CandleChart              — the chart (default export)
//
//  Used by:
//    - MarketCandles (MarketDetail)
// -----------------------------------------------------------

import { useEffect, useMemo, useRef, useState } from 'react';
import { createChart, CandlestickSeries, HistogramSeries, ColorType, CrosshairMode, LineStyle, TickMarkType } from 'lightweight-charts';

import { CANDLE_COLORS, CHART_CHROME } from '@/components/Charts/chartTheme';
import ChartLegend from '@/components/Charts/ChartLegend/ChartLegend';
import { formatNumber, formatPrice, formatUsd } from '@/utils/format';
import { parseTimestamp } from '@/utils/timestamps';


// The shifted chart times are UTC timestamps whose UTC clock
// shows local wall time — so they are always formatted in UTC
const AXIS_LABEL = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'UTC',
  year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});

// Height of the volume pane below the candles (px)
const VOLUME_PANE_HEIGHT = 86;

// The legend keys (both candle kinds + volume)
const LEGEND_ITEMS = [
  { label: 'Rise', color: CANDLE_COLORS.up, kind: 'hollow' },
  { label: 'Fall', color: CANDLE_COLORS.down, kind: 'rect' },
  { label: 'Volume (maker, USD)', color: CANDLE_COLORS.volumeUp, kind: 'rect' },
];







// -----------------------------------------------------------
// toChartTime
// -----------------------------------------------------------
//
// A Date → whole seconds, shifted by the viewer's UTC offset
// at that instant (getTimezoneOffset is minutes WEST of UTC,
// hence the minus).
//
// Used by:
//   - toSeriesRows (below)
// -----------------------------------------------------------

function toChartTime(date) {
  return Math.floor(date.getTime() / 1000) - date.getTimezoneOffset() * 60;
}







// -----------------------------------------------------------
// formatChartTime
// -----------------------------------------------------------
//
// Shifted chart seconds as "YYYY-MM-DD HH:MM" (the crosshair
// label and the readout).
//
// Used by:
//   - CandleChart (below) — localization.timeFormatter
//   - CandleReadout (below)
// -----------------------------------------------------------

function formatChartTime(time) {

  const parts = AXIS_LABEL.formatToParts(new Date(time * 1000));
  const part = (type) => parts.find((p) => p.type === type)?.value ?? '';
  return `${part('year')}-${part('month')}-${part('day')} ${part('hour')}:${part('minute')}`;
}







// -----------------------------------------------------------
// tickMark
// -----------------------------------------------------------
//
// Time-axis tick labels cut from formatChartTime: the year
// for year ticks, year and month for month ticks, month and
// day for day ticks, and the hour and minute within a day.
//
// Used by:
//   - CandleChart (below) — timeScale.tickMarkFormatter
// -----------------------------------------------------------

function tickMark(time, tickMarkType) {

  const text = formatChartTime(time);
  if (tickMarkType === TickMarkType.Year) return text.slice(0, 4);
  if (tickMarkType === TickMarkType.Month) return text.slice(0, 7);
  if (tickMarkType === TickMarkType.DayOfMonth) return text.slice(5, 10);
  return text.slice(11, 16);
}







// -----------------------------------------------------------
// toSeriesRows
// -----------------------------------------------------------
//
// The API candles as the chart's candles and volume series
// plus byTime: sorted, with strictly increasing shifted
// times, the volume bars tinted by their candle's
// direction, and byTime mapping each time to its candle for
// the readout.
//
// Used by:
//   - CandleChart (below)
// -----------------------------------------------------------

function toSeriesRows(input) {

  const sorted = (input ?? [])
    .map((candle) => ({ candle, date: parseTimestamp(candle.time) }))
    .filter((item) => item.date)
    .sort((a, b) => a.date - b.date);

  const candles = [];
  const volume = [];
  const byTime = new Map();
  let previous = -Infinity;


  for (const { candle, date } of sorted) {
    let time = toChartTime(date);
    if (time <= previous) time = previous + 60;
    previous = time;

    const up = candle.close >= candle.open;
    candles.push({ time, open: candle.open, high: candle.high, low: candle.low, close: candle.close });
    volume.push({ time, value: candle.volume_usd ?? 0, color: up ? CANDLE_COLORS.volumeUp : CANDLE_COLORS.volumeDown });
    byTime.set(time, candle);
  }

  return { candles, volume, byTime };
}







// -----------------------------------------------------------
// CandleReadout
// -----------------------------------------------------------
//
// The value row above the plot for one candle (hovered or
// newest): time, then label + value pairs in tabular
// figures; wraps on narrow screens.
//
// Used by:
//   - CandleChart (below)
// -----------------------------------------------------------

function CandleReadout({ time, candle }) {

  if (!candle) return <div className="h-5" />;

  const items = [
    ['Open', formatPrice(candle.open)],
    ['High', formatPrice(candle.high)],
    ['Low', formatPrice(candle.low)],
    ['Close', formatPrice(candle.close)],
    ['VWAP', formatPrice(candle.vwap)],
    ['Volume', formatUsd(candle.volume_usd)],
    ['Trades', formatNumber(candle.n_fills)],
  ];

  return (
    <div className="flex flex-wrap items-baseline gap-x-3.5 gap-y-0.5 text-xs tabular-nums">
      <span className="font-semibold text-gray-700">{formatChartTime(time)}</span>
      {items.map(([label, value]) => (
        <span key={label} className="whitespace-nowrap">
          <span className="text-gray-500">{label}</span> <span className="font-semibold text-gray-900">{value}</span>
        </span>
      ))}
    </div>
  );
}







// -----------------------------------------------------------
// CandleChart (default export)
// -----------------------------------------------------------
//
// `candles` — the API's Candle objects (time, open, high,
// low, close, vwap, volume_usd, n_fills). Fills its parent's
// height: readout + legend rows, then the chart canvas.
// The chart is created once per mount; new candles replace
// the data and refit the visible range.
//
// Used by:
//   - MarketCandles (MarketDetail)
// -----------------------------------------------------------

export default function CandleChart({ candles }) {

  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRef = useRef(null);
  const byTimeRef = useRef(new Map());
  const [hover, setHover] = useState(null);

  const rows = useMemo(() => toSeriesRows(candles), [candles]);


  // Create the chart once; the cleanup removes the canvas
  useEffect(() => {
    const chart = createChart(containerRef.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: CHART_CHROME.surface },
        textColor: CHART_CHROME.tick,
        fontFamily: CHART_CHROME.fontFamily,
        fontSize: 12,
        attributionLogo: true,
        panes: { separatorColor: CHART_CHROME.grid, separatorHoverColor: CHART_CHROME.grid, enableResize: false },
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { color: CHART_CHROME.grid },
      },
      rightPriceScale: { borderColor: CHART_CHROME.axis, scaleMargins: { top: 0.08, bottom: 0.06 } },
      timeScale: {
        borderColor: CHART_CHROME.axis,
        timeVisible: true,
        secondsVisible: false,
        rightOffset: 3,
        // A handful of candles must not stretch across the whole
        // plot — fitContent never widens a bar beyond this
        maxBarSpacing: 18,
        tickMarkFormatter: tickMark,
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: CHART_CHROME.crosshair, width: 1, style: LineStyle.Solid, labelBackgroundColor: '#2e282c' },
        horzLine: { color: CHART_CHROME.crosshair, width: 1, style: LineStyle.Solid, labelBackgroundColor: '#2e282c' },
      },
      localization: { locale: 'en-GB', timeFormatter: formatChartTime },
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: CANDLE_COLORS.upBody,
      borderUpColor: CANDLE_COLORS.up,
      wickUpColor: CANDLE_COLORS.up,
      downColor: CANDLE_COLORS.down,
      borderDownColor: CANDLE_COLORS.down,
      wickDownColor: CANDLE_COLORS.down,
      borderVisible: true,
      priceLineVisible: false,
      priceFormat: { type: 'custom', formatter: formatPrice, minMove: 0.0001 },
    });

    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceLineVisible: false,
      lastValueVisible: false,
      priceFormat: { type: 'custom', formatter: (value) => formatUsd(value), minMove: 1 },
    }, 1);
    chart.panes()[1]?.setHeight(VOLUME_PANE_HEIGHT);


    // The readout follows the crosshair; leaving the plot
    // falls back to the newest candle
    const onMove = (param) => {
      if (!param.time || !byTimeRef.current.has(param.time)) {
        setHover(null);
        return;
      }
      setHover(param.time);
    };
    chart.subscribeCrosshairMove(onMove);

    chartRef.current = chart;
    seriesRef.current = { candleSeries, volumeSeries };

    return () => {
      chart.unsubscribeCrosshairMove(onMove);
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, []);


  // New data: replace both series and refit the time range
  useEffect(() => {
    if (!seriesRef.current) return;
    byTimeRef.current = rows.byTime;
    seriesRef.current.candleSeries.setData(rows.candles);
    seriesRef.current.volumeSeries.setData(rows.volume);
    chartRef.current?.timeScale().fitContent();
    setHover(null);
  }, [rows]);


  const lastTime = rows.candles.length ? rows.candles[rows.candles.length - 1].time : null;
  const shownTime = hover ?? lastTime;

  return (
    <div className="h-full flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <CandleReadout time={shownTime} candle={shownTime !== null ? rows.byTime.get(shownTime) : null} />
        <ChartLegend items={LEGEND_ITEMS} />
      </div>
      <div ref={containerRef} className="flex-1 min-h-0" />
    </div>
  );
}
