// -----------------------------------------------------------
//  [*] Tests — chartTheme (the chart palette and chrome)
//
//  The one module every chart color comes from: the eight
//  categorical slots in their validated order, assigned by a
//  series' position and never cycled — past the eighth comes
//  the de-emphasis grey; the diverging pair around a baseline
//  and the grey midpoint; the candle colors built from that
//  pair (hollow blue up, solid red down, the volume in the
//  same poles at low opacity); the chrome greys and the tick
//  style the recharts charts share. The good / warn / bad
//  status colors of globals.css stay out of the palette.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { readSource } from '../../support/shell/source';
import {
  AXIS_TICK, CANDLE_COLORS, CHART_CHROME, DEEMPHASIS, DIVERGING, SERIES_COLORS, seriesColor,
} from '@/components/Charts/chartTheme';


// The slots in assignment order: burgundy rose, aqua, blue,
// orange, ocean, red, amber, green
const SLOTS = ['#9c1752', '#1baf7a', '#2a78d6', '#eb6834', '#0e8fb0', '#e34948', '#eda100', '#008300'];







// -----------------------------------------------------------
// statusColors
// -----------------------------------------------------------
//
// The good / warn / bad tokens of globals.css (with their ink
// and soft steps), read from the stylesheet.
//
// Used by:
//   - the palette tests (below)
// -----------------------------------------------------------

function statusColors() {
  const css = readSource('src/globals.css');
  return [...css.matchAll(/--color-(?:good|warn|bad)(?:-ink|-soft)?:\s*(#[0-9a-f]{6})/gi)].map((match) => match[1].toLowerCase());
}







// -----------------------------------------------------------
// The categorical slots
// -----------------------------------------------------------
//
// Eight fixed hues in a fixed order, a grey past them.
// -----------------------------------------------------------

describe('chartTheme — the categorical slots', () => {

  it('holds the eight slots in their validated order', () => {
    expect(SERIES_COLORS).toEqual(SLOTS);
  });


  it('gives the n-th series the n-th slot', () => {
    expect(SLOTS.map((_, index) => seriesColor(index))).toEqual(SLOTS);
  });


  it('gives every series past the eighth the de-emphasis grey — never a recycled hue', () => {
    expect(seriesColor(8)).toBe(DEEMPHASIS);
    expect(seriesColor(15)).toBe(DEEMPHASIS);
    expect(SLOTS).not.toContain(DEEMPHASIS);
    expect(DEEMPHASIS).toBe('#cdc5ca');
  });


  it('falls back to the grey for an index that names no slot', () => {
    expect(seriesColor(-1)).toBe(DEEMPHASIS);
    expect(seriesColor(undefined)).toBe(DEEMPHASIS);
  });


  it('keeps the good / warn / bad status colors out of the palette', () => {
    const status = statusColors();
    expect(status.length).toBeGreaterThanOrEqual(9);
    for (const color of [...SLOTS, DEEMPHASIS, DIVERGING.neutral]) expect(status, color).not.toContain(color);
  });
});







// -----------------------------------------------------------
// Polarity and the candles
// -----------------------------------------------------------
//
// Blue above the baseline, red below, a grey middle; the
// candles take the same poles.
// -----------------------------------------------------------

describe('chartTheme — polarity and the candles', () => {

  it('puts blue above the baseline, red below and a grey in the middle', () => {
    expect(DIVERGING).toEqual({ positive: '#2a78d6', negative: '#e34948', neutral: '#d6cfd3' });
  });


  it('draws up candles hollow (a white body in a blue outline) and down candles solid red', () => {
    expect(CANDLE_COLORS.up).toBe(DIVERGING.positive);
    expect(CANDLE_COLORS.down).toBe(DIVERGING.negative);
    expect(CANDLE_COLORS.upBody).toBe('#ffffff');
  });


  it('tints the volume bars with the same poles at low opacity', () => {
    expect(CANDLE_COLORS.volumeUp).toBe('rgba(42, 120, 214, 0.35)');
    expect(CANDLE_COLORS.volumeDown).toBe('rgba(227, 73, 72, 0.35)');
  });
});







// -----------------------------------------------------------
// The chrome
// -----------------------------------------------------------
//
// The surface, the hairlines and the ticks every chart
// shares.
// -----------------------------------------------------------

describe('chartTheme — the chrome', () => {

  it('paints a white surface with hairline greys and muted text', () => {
    expect(CHART_CHROME).toEqual({
      surface: '#ffffff',
      grid: '#eee9ec',
      axis: '#d6cfd3',
      tick: '#736a70',
      text: '#201b1e',
      textSecondary: '#5c5459',
      crosshair: '#a39aa0',
      reference: '#a39aa0',
      fontFamily: "Archivo, system-ui, -apple-system, 'Segoe UI', sans-serif",
    });
  });


  it('sets the axis ticks in 12 px muted grey with tabular figures, so stacked labels line up', () => {
    expect(AXIS_TICK).toEqual({
      fill: CHART_CHROME.tick,
      fontSize: 12,
      fontFamily: CHART_CHROME.fontFamily,
      style: { fontVariantNumeric: 'tabular-nums' },
    });
  });
});
