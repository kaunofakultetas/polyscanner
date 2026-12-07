// -----------------------------------------------------------
//  [*] Tests — CandleChart (hourly OHLC candles)
//
//  The candle chart inside the production frame, with
//  lightweight-charts' createChart replaced by a recording
//  double (support/b/lightweight-charts.js) — the library's
//  series definitions and enums stay real:
//
//    - the lifecycle: one chart created on mount in the
//      canvas box, sized by its container (autoSize), new
//      candles replacing both series' data and refitting the
//      range without a new chart, the same candles changing
//      nothing, the chart and its crosshair listener removed
//      on unmount
//    - the look: the app's chrome on the chart, hollow blue up
//      candles and solid red down ones, the maker volume as a
//      histogram in its own 86 px pane below, prices in cents
//      and volume in dollars on the scales, the legend
//    - the data: the candles in time order with LOCAL
//      wall-clock times (the library only knows UTC — the
//      suite runs in Europe/Vilnius, UTC+2 on these days),
//      unreadable times dropped, the doubled autumn hour moved
//      a minute on so the times keep increasing, each volume
//      bar tinted by its candle's direction
//    - the readout row: the newest candle's local time, OHLC,
//      VWAP, volume and fill count, the hovered candle while
//      the crosshair is on one, "—" for a missing value
//    - the time axis' labels by tick type and the crosshair's
//      time label
//
//  A legend key's shape has no accessible handle; its
//  Tailwind class is the witness (css: false, no layout).
// -----------------------------------------------------------

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, screen, within } from '@testing-library/react';
import { CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineStyle, TickMarkType } from 'lightweight-charts';
import { renderPage } from '../../support/render';
import { charts, resetCharts } from '../../support/b/lightweight-charts';
import * as f from '../../support/backend/fixtures';
import CandleChart from '@/components/Charts/CandleChart/CandleChart';


vi.mock('lightweight-charts', async (importOriginal) => {
  const { createChartDouble } = await import('../../support/b/lightweight-charts');
  return { ...(await importOriginal()), createChart: createChartDouble };
});


// The open market's last day of hourly candles
const CANDLES = f.candleSeries().candles;

// Vilnius is two hours ahead of UTC on the fixtures' days
// (summer time ended on 2026-10-25 at 01:00 UTC)
const VILNIUS_OFFSET_S = 2 * 3600;

// The colors of the candles and their volume
const UP = '#2a78d6';
const DOWN = '#e34948';
const VOLUME_UP = 'rgba(42, 120, 214, 0.35)';
const VOLUME_DOWN = 'rgba(227, 73, 72, 0.35)';

// Three candles across the end of summer time: 03:00 local
// happens twice (00:00 and 01:00 UTC)
const AUTUMN_NIGHT = [
  { time: '2026-10-25T00:00:00Z', open: 0.5, high: 0.52, low: 0.49, close: 0.51, vwap: 0.505, volume_usd: 100, n_fills: 3 },
  { time: '2026-10-25T01:00:00Z', open: 0.51, high: 0.52, low: 0.48, close: 0.49, vwap: 0.5, volume_usd: 200, n_fills: 4 },
  { time: '2026-10-25T02:00:00Z', open: 0.49, high: 0.5, low: 0.48, close: 0.5, vwap: 0.49, volume_usd: 300, n_fills: 5 },
];


beforeEach(() => {
  resetCharts();
});







// -----------------------------------------------------------
// chartTime
// -----------------------------------------------------------
//
// The time the chart is given for a bucket: its UTC seconds
// moved by the Vilnius offset, so the library's UTC clock
// reads local wall time.
//
// Used by:
//   - the data and readout tests (below)
// -----------------------------------------------------------

function chartTime(iso, offset = VILNIUS_OFFSET_S) {
  return Date.parse(iso) / 1000 + offset;
}







// -----------------------------------------------------------
// renderChart
// -----------------------------------------------------------
//
// Mounts the chart with the candles given — the fixture's
// day unless the test hands it others.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderChart(candles = CANDLES) {
  return renderPage(<CandleChart candles={candles} />);
}







// -----------------------------------------------------------
// chart
// -----------------------------------------------------------
//
// The one chart the double recorded — a second one would
// mean the component created a chart it should have reused.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function chart() {
  expect(charts).toHaveLength(1);
  return charts[0];
}







// -----------------------------------------------------------
// readout
// -----------------------------------------------------------
//
// The value row above the plot as its parts — the time, then
// each label with its value — or nothing while the row is
// empty.
//
// Used by:
//   - the data and readout tests (below)
// -----------------------------------------------------------

function readout() {
  const label = screen.queryByText('Open');
  if (!label) return null;
  return [...label.parentElement.parentElement.children].map((part) => part.textContent);
}







// -----------------------------------------------------------
// The lifecycle
// -----------------------------------------------------------
//
// One chart per mount, fed again on new candles, removed on
// unmount.
// -----------------------------------------------------------

describe('CandleChart — the lifecycle', () => {

  it('creates one chart on mount, in an empty canvas box below the readout and the legend', () => {
    renderChart();
    const { container } = chart();
    expect(container).toBeInstanceOf(HTMLDivElement);
    expect(container).toBeEmptyDOMElement();
    expect(container.parentElement).toContainElement(screen.getByRole('list'));
    expect(container.parentElement.lastElementChild).toBe(container);
  });


  it('sizes the chart by its container — it follows every resize of the card', () => {
    renderChart();
    expect(chart().options.autoSize).toBe(true);
  });


  it('feeds both series once and fits the time range to them', () => {
    renderChart();
    const [candles, volume] = chart().series;
    expect(candles.setData).toHaveBeenCalledTimes(1);
    expect(volume.setData).toHaveBeenCalledTimes(1);
    expect(chart().scale.fitContent).toHaveBeenCalledTimes(1);
  });


  it('replaces the data on new candles and refits — the same chart, no new one', () => {
    const { rerender } = renderChart();
    const later = CANDLES.slice(-6);
    rerender(<CandleChart candles={later} />);

    const [candles, volume] = chart().series;
    expect(candles.setData).toHaveBeenCalledTimes(2);
    expect(candles.data).toHaveLength(6);
    expect(volume.data).toHaveLength(6);
    expect(chart().scale.fitContent).toHaveBeenCalledTimes(2);
    expect(chart().addSeries).toHaveBeenCalledTimes(2);
  });


  it('changes nothing when re-rendered with the same candles', () => {
    const { rerender } = renderChart();
    rerender(<CandleChart candles={CANDLES} />);
    expect(chart().series[0].setData).toHaveBeenCalledTimes(1);
  });


  it('removes the chart and its crosshair listener on unmount', () => {
    const { unmount } = renderChart();
    const [handler] = chart().subscribeCrosshairMove.mock.calls[0];
    unmount();

    expect(chart().remove).toHaveBeenCalledTimes(1);
    expect(chart().unsubscribeCrosshairMove).toHaveBeenCalledWith(handler);
    expect(chart().handlers.size).toBe(0);
  });
});







// -----------------------------------------------------------
// The look
// -----------------------------------------------------------
//
// The app's chrome and the candle colors, the volume pane,
// the scales' formats and the legend.
// -----------------------------------------------------------

describe('CandleChart — the look', () => {

  it('dresses the chart in the app\'s chrome — white surface, hairline grid, muted text, a solid grey crosshair', () => {
    renderChart();
    expect(chart().options).toMatchObject({
      layout: {
        background: { type: ColorType.Solid, color: '#ffffff' },
        textColor: '#736a70',
        fontFamily: "Archivo, system-ui, -apple-system, 'Segoe UI', sans-serif",
        fontSize: 12,
        panes: { separatorColor: '#eee9ec', separatorHoverColor: '#eee9ec', enableResize: false },
      },
      grid: { vertLines: { visible: false }, horzLines: { color: '#eee9ec' } },
      rightPriceScale: { borderColor: '#d6cfd3', scaleMargins: { top: 0.08, bottom: 0.06 } },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: '#a39aa0', width: 1, style: LineStyle.Solid, labelBackgroundColor: '#2e282c' },
        horzLine: { color: '#a39aa0', width: 1, style: LineStyle.Solid, labelBackgroundColor: '#2e282c' },
      },
      localization: { locale: 'en-GB' },
    });
  });


  it('keeps TradingView\'s attribution on the chart', () => {
    renderChart();
    expect(chart().options.layout.attributionLogo).toBe(true);
  });


  it('shows hours on the time axis, never stretching a handful of candles across the plot', () => {
    renderChart();
    expect(chart().options.timeScale).toMatchObject({
      borderColor: '#d6cfd3', timeVisible: true, secondsVisible: false, rightOffset: 3, maxBarSpacing: 18,
    });
  });


  it('draws up candles hollow in a blue outline and down candles solid red', () => {
    renderChart();
    const [candles] = chart().series;
    expect(candles.definition).toBe(CandlestickSeries);
    expect(candles.paneIndex).toBe(0);
    expect(candles.options).toMatchObject({
      upColor: '#ffffff', borderUpColor: UP, wickUpColor: UP,
      downColor: DOWN, borderDownColor: DOWN, wickDownColor: DOWN,
      borderVisible: true, priceLineVisible: false,
    });
  });


  it('puts the maker volume in a histogram of its own, in an 86 px pane below the candles', () => {
    renderChart();
    const [, volume] = chart().series;
    expect(volume.definition).toBe(HistogramSeries);
    expect(volume.paneIndex).toBe(1);
    expect(volume.options).toMatchObject({ priceLineVisible: false, lastValueVisible: false });
    expect(chart().paneList[1].setHeight).toHaveBeenCalledWith(86);
    expect(chart().paneList[0].setHeight).not.toHaveBeenCalled();
  });


  it('prints the prices in cents and the volume in dollars on the scales', () => {
    renderChart();
    const [candles, volume] = chart().series;
    expect(candles.options.priceFormat).toMatchObject({ type: 'custom', minMove: 0.0001 });
    expect(candles.options.priceFormat.formatter(0.635)).toBe('63.5¢');
    expect(candles.options.priceFormat.formatter(0.0035)).toBe('0.35¢');
    expect(volume.options.priceFormat).toMatchObject({ type: 'custom', minMove: 1 });
    expect(volume.options.priceFormat.formatter(11330)).toBe('$11.3K');
  });


  it('names both candle kinds and the volume in the legend', () => {
    renderChart();
    const items = within(screen.getByRole('list')).getAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual(['Rise', 'Fall', 'Volume (maker, USD)']);
    expect(items[0].firstElementChild).toHaveClass('bg-white', 'border-2');
    expect(items[0].firstElementChild).toHaveStyle({ borderColor: UP });
    expect(items[1].firstElementChild).toHaveStyle({ backgroundColor: DOWN });
    expect(items[2].firstElementChild).toHaveStyle({ backgroundColor: VOLUME_UP });
  });
});







// -----------------------------------------------------------
// The data
// -----------------------------------------------------------
//
// What the two series are fed: sorted, local wall-clock
// times, strictly increasing.
// -----------------------------------------------------------

describe('CandleChart — the data', () => {

  it('feeds the candles in time order, each at its local wall-clock time', () => {
    renderChart();
    const [candles] = chart().series;
    expect(candles.data).toEqual(CANDLES.map((candle) => ({
      time: chartTime(candle.time), open: candle.open, high: candle.high, low: candle.low, close: candle.close,
    })));
  });


  it('feeds the volume at the same times, each bar tinted by its candle\'s direction', () => {
    renderChart();
    const [, volume] = chart().series;
    expect(volume.data.map((bar) => bar.value)).toEqual(CANDLES.map((candle) => candle.volume_usd));
    // the first hour closed lower, the second higher
    expect(volume.data[0]).toEqual({ time: chartTime(CANDLES[0].time), value: 4200, color: VOLUME_DOWN });
    expect(volume.data[1].color).toBe(VOLUME_UP);
  });


  it('counts a flat candle as up', () => {
    renderChart([{ ...CANDLES[0], close: CANDLES[0].open }]);
    expect(chart().series[1].data[0].color).toBe(VOLUME_UP);
  });


  it('draws a candle without volume over a zero bar', () => {
    renderChart([{ ...CANDLES[0], volume_usd: null }]);
    expect(chart().series[1].data[0].value).toBe(0);
  });


  it('sorts candles that arrive out of order', () => {
    renderChart([...CANDLES].reverse());
    const times = chart().series[0].data.map((candle) => candle.time);
    expect(times).toEqual([...times].sort((a, b) => a - b));
    expect(times[0]).toBe(chartTime(CANDLES[0].time));
  });


  it('drops a candle whose time cannot be read', () => {
    renderChart([{ ...CANDLES[0], time: null }, { ...CANDLES[1], time: 'an ordinary hour' }, CANDLES[2]]);
    expect(chart().series[0].data.map((candle) => candle.time)).toEqual([chartTime(CANDLES[2].time)]);
  });


  it('gives the autumn hour that happens twice a minute of its own — the series needs strictly increasing times', () => {
    renderChart(AUTUMN_NIGHT);
    const summer = chartTime(AUTUMN_NIGHT[0].time, 3 * 3600);
    expect(chart().series[0].data.map((candle) => candle.time)).toEqual([summer, summer + 60, summer + 3600]);
    expect(chart().series[1].data.map((bar) => bar.time)).toEqual([summer, summer + 60, summer + 3600]);
  });


  it.each([
    ['an empty list', []],
    ['no list at all', undefined],
  ])('feeds both series nothing for %s, with an empty readout', (_, candles) => {
    renderPage(<CandleChart candles={candles} />);
    expect(chart().series.map((series) => series.data)).toEqual([[], []]);
    expect(readout()).toBeNull();
    expect(screen.getByRole('list')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The readout
// -----------------------------------------------------------
//
// The row above the plot: no value is hover-only.
// -----------------------------------------------------------

describe('CandleChart — the readout', () => {

  it('reads out the newest candle: local time, OHLC in cents, VWAP, volume and fills', () => {
    renderChart();
    expect(readout()).toEqual([
      '2026-10-26 13:00', 'Open 40.8¢', 'High 41.7¢', 'Low 40.3¢', 'Close 41.1¢', 'VWAP 40.9¢', 'Volume $11.3K', 'Trades 129',
    ]);
  });


  it('follows the crosshair onto a candle', () => {
    renderChart();
    act(() => chart().moveCrosshair({ time: chartTime(CANDLES[0].time) }));
    expect(readout()).toEqual([
      '2026-10-25 14:00', 'Open 38¢', 'High 38.6¢', 'Low 37.1¢', 'Close 37.6¢', 'VWAP 37.8¢', 'Volume $4.2K', 'Trades 60',
    ]);
  });


  it('falls back to the newest candle when the crosshair leaves the plot or rests on no candle', () => {
    renderChart();
    act(() => chart().moveCrosshair({ time: chartTime(CANDLES[0].time) }));
    act(() => chart().moveCrosshair({}));
    expect(readout()[0]).toBe('2026-10-26 13:00');

    act(() => chart().moveCrosshair({ time: chartTime(CANDLES[0].time) + 1800 }));
    expect(readout()[0]).toBe('2026-10-26 13:00');
  });


  it('goes back to the newest candle when new candles arrive under the crosshair', () => {
    const { rerender } = renderChart();
    act(() => chart().moveCrosshair({ time: chartTime(CANDLES[0].time) }));
    rerender(<CandleChart candles={CANDLES.slice(0, 12)} />);
    expect(readout()[0]).toBe('2026-10-26 01:00');
  });


  it('reads out the doubled autumn hour as the minute it was moved to', () => {
    renderChart(AUTUMN_NIGHT);
    act(() => chart().moveCrosshair({ time: chartTime(AUTUMN_NIGHT[0].time, 3 * 3600) + 60 }));
    expect(readout()).toEqual([
      '2026-10-25 03:01', 'Open 51¢', 'High 52¢', 'Low 48¢', 'Close 49¢', 'VWAP 50¢', 'Volume $200', 'Trades 4',
    ]);
  });


  it('prints "—" for a value the candle does not carry', () => {
    renderChart([{ ...CANDLES[0], vwap: null, n_fills: undefined }]);
    expect(readout()).toContain('VWAP —');
    expect(readout()).toContain('Trades —');
  });
});







// -----------------------------------------------------------
// The time labels
// -----------------------------------------------------------
//
// The axis labels per tick type and the crosshair's label,
// all in local wall time.
// -----------------------------------------------------------

describe('CandleChart — the time labels', () => {

  it.each([
    ['a year', TickMarkType.Year, '2026'],
    ['a month', TickMarkType.Month, '2026-10'],
    ['a day', TickMarkType.DayOfMonth, '10-26'],
    ['an hour', TickMarkType.Time, '13:00'],
    ['an hour with seconds', TickMarkType.TimeWithSeconds, '13:00'],
  ])('labels the axis tick of %s as "%s"', (_, type, label) => {
    renderChart();
    expect(chart().options.timeScale.tickMarkFormatter(chartTime(CANDLES.at(-1).time), type)).toBe(label);
  });


  it('labels the crosshair\'s time as local "YYYY-MM-DD HH:MM"', () => {
    renderChart();
    expect(chart().options.localization.timeFormatter(chartTime(CANDLES.at(-1).time))).toBe('2026-10-26 13:00');
  });
});
