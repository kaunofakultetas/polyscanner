// -----------------------------------------------------------
//  [*] Tests — ChartTooltip (the shared recharts tooltip)
//
//  The tooltip content on its own inside the production
//  frame, fed the props recharts hands it: nothing while
//  inactive or without a payload; the x label on top (through
//  labelFormatter, which sees the payload too, and left out
//  when it comes back empty — a zero stays), then one row per
//  series with a value: its key in the color colorOf gives,
//  else in the series color (or the bar's own fill), the
//  value first in strong ink (through valueFormatter, which
//  sees the entry), the range rangeOf gives, the series name
//  after it; the helper series ("__band_*", "__err") and
//  missing values get no row — and with no row left there is
//  no tooltip at all; the footer line; text from the API
//  rendered as text only.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import ChartTooltip from '@/components/Charts/ChartTooltip/ChartTooltip';


// Two series at one x, as recharts passes them
const PAYLOAD = [
  { dataKey: 'absorbed', name: 'Absorbed', value: 0.61, color: '#2a78d6', payload: { day: '10-25', absorbed: 0.61 } },
  { dataKey: 'mispriced', name: 'Mispriced', value: 0.028, color: '#eb6834', payload: { day: '10-25', mispriced: 0.028 } },
];







// -----------------------------------------------------------
// renderTooltip
// -----------------------------------------------------------
//
// Mounts the tooltip as recharts shows it — active, at the
// x label "10-25" with the two series above — with the props
// the test adds or overrides.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderTooltip(props = {}) {
  return renderPage(<ChartTooltip active payload={PAYLOAD} label="10-25" {...props} />);
}







// -----------------------------------------------------------
// rows
// -----------------------------------------------------------
//
// The tooltip's lines as the user reads them, header first —
// each line the texts of its parts.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function rows(container) {
  const box = container.firstElementChild;
  return [...box.children].map((line) => (line.children.length
    ? [...line.children].map((part) => part.textContent).filter(Boolean)
    : [line.textContent]));
}







// -----------------------------------------------------------
// When it shows
// -----------------------------------------------------------
//
// Only an active tooltip with something to say draws a box.
// -----------------------------------------------------------

describe('ChartTooltip — when it shows', () => {

  it('shows nothing while the mouse is not over the chart', () => {
    const { container } = renderTooltip({ active: false });
    expect(container).toBeEmptyDOMElement();
  });


  it.each([
    ['an empty payload', []],
    ['no payload', undefined],
  ])('shows nothing for %s', (_, payload) => {
    const { container } = renderTooltip({ payload });
    expect(container).toBeEmptyDOMElement();
  });


  it('shows nothing when every entry is a helper series or a missing value', () => {
    const { container } = renderTooltip({
      payload: [
        { dataKey: '__band_absorbed', value: [0.55, 0.67] },
        { dataKey: '__err', value: [0.01, 0.02] },
        { dataKey: 'absorbed', name: 'Absorbed', value: null },
      ],
    });
    expect(container).toBeEmptyDOMElement();
  });
});







// -----------------------------------------------------------
// The lines
// -----------------------------------------------------------
//
// Header, one row per series, footer.
// -----------------------------------------------------------

describe('ChartTooltip — the lines', () => {

  it('heads the box with the x label, then one row per series — the value first, the name after', () => {
    const { container } = renderTooltip();
    expect(rows(container)).toEqual([
      ['10-25'],
      ['0.61', 'Absorbed'],
      ['0.028', 'Mispriced'],
    ]);
  });


  it('formats the header and every value with the caller\'s formatters, handing them the payload and the entry', () => {
    const labelFormatter = vi.fn((label) => `2026-${label}`);
    const valueFormatter = vi.fn((value) => `${(value * 100).toFixed(1)}%`);
    const { container } = renderTooltip({ labelFormatter, valueFormatter });

    expect(rows(container)).toEqual([
      ['2026-10-25'],
      ['61.0%', 'Absorbed'],
      ['2.8%', 'Mispriced'],
    ]);
    expect(labelFormatter).toHaveBeenCalledWith('10-25', PAYLOAD);
    expect(valueFormatter).toHaveBeenCalledWith(0.61, PAYLOAD[0]);
  });


  it('prints the range rangeOf gives after a value, and nothing where it gives none', () => {
    const rangeOf = (entry) => (entry.dataKey === 'absorbed' ? '(55% – 67%)' : null);
    const { container } = renderTooltip({ rangeOf });
    expect(rows(container)).toEqual([
      ['10-25'],
      ['0.61', '(55% – 67%)', 'Absorbed'],
      ['0.028', 'Mispriced'],
    ]);
  });


  it('gives no row to the helper series or to a missing value', () => {
    const { container } = renderTooltip({
      payload: [
        { dataKey: '__band_absorbed', name: '__band_absorbed', value: [0.55, 0.67] },
        PAYLOAD[0],
        { dataKey: 'mispriced', name: 'Mispriced', value: undefined },
      ],
    });
    expect(rows(container)).toEqual([['10-25'], ['0.61', 'Absorbed']]);
  });


  it('keeps a zero value — only null and undefined are missing', () => {
    const { container } = renderTooltip({ payload: [{ ...PAYLOAD[0], value: 0 }] });
    expect(rows(container)).toEqual([['10-25'], ['0', 'Absorbed']]);
  });


  it('leaves the header out when the label formats to nothing, but keeps an x of zero', () => {
    const blank = renderTooltip({ labelFormatter: () => '' });
    expect(rows(blank.container)[0]).toEqual(['0.61', 'Absorbed']);
    blank.unmount();

    const zero = renderTooltip({ label: 0 });
    expect(rows(zero.container)[0]).toEqual(['0']);
  });


  it('shows the value alone for a series without a name', () => {
    const { container } = renderTooltip({ payload: [{ dataKey: 'value', value: 1.04, color: '#2a78d6' }], label: undefined });
    expect(rows(container)).toEqual([['1.04']]);
  });


  it('closes with the footer line when the caller gives one, and without it when that gives nothing', () => {
    const footer = vi.fn(() => 'n = 18,342');
    const shown = renderTooltip({ footer });
    expect(rows(shown.container).at(-1)).toEqual(['n = 18,342']);
    expect(footer).toHaveBeenCalledWith(PAYLOAD);
    shown.unmount();

    const none = renderTooltip({ footer: () => null });
    expect(rows(none.container)).toHaveLength(3);
  });
});







// -----------------------------------------------------------
// Colors and text
// -----------------------------------------------------------
//
// The key of a row carries its series color, or the color the
// chart gives its mark; everything from the API stays plain
// text.
// -----------------------------------------------------------

describe('ChartTooltip — colors and text', () => {

  it('keys each row in its series color', () => {
    const { container } = renderTooltip();
    const keys = [...container.firstElementChild.children].slice(1).map((line) => line.firstElementChild);
    expect(keys[0]).toHaveStyle({ backgroundColor: '#2a78d6' });
    expect(keys[1]).toHaveStyle({ backgroundColor: '#eb6834' });
  });


  it('keys a row by its bar\'s own fill when the entry has no color (a recolored bar)', () => {
    const { container } = renderTooltip({ payload: [{ dataKey: 'pnl', name: 'PnL', value: -350, payload: { fill: '#e34948' } }] });
    expect(container.firstElementChild.children[1].firstElementChild).toHaveStyle({ backgroundColor: '#e34948' });
  });


  it('keys a row in the color colorOf gives for its mark, and in the series color where it gives none', () => {
    const colorOf = (entry) => (entry.dataKey === 'mispriced' ? '#e34948' : undefined);
    const { container } = renderTooltip({ colorOf });
    const keys = [...container.firstElementChild.children].slice(1).map((line) => line.firstElementChild);
    expect(keys[0]).toHaveStyle({ backgroundColor: '#2a78d6' });
    expect(keys[1]).toHaveStyle({ backgroundColor: '#e34948' });
  });


  it('renders labels, names and values from the API as text, never as markup', () => {
    renderTooltip({
      label: '<img src=x onerror=alert(1)>',
      payload: [{ dataKey: 'v', name: '<b>Absorbed</b>', value: '<i>0.61</i>', color: '#2a78d6' }],
    });
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument();
    expect(screen.getByText('<b>Absorbed</b>')).toBeInTheDocument();
    expect(screen.getByText('<i>0.61</i>')).toBeInTheDocument();
    expect(document.querySelector('img, b, i')).toBeNull();
  });
});
