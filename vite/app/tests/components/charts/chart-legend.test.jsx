// -----------------------------------------------------------
//  [*] Tests — ChartLegend (the HTML legend row)
//
//  The legend above a chart, on its own inside the production
//  frame: one list item per series in the order given, each
//  label in text ink after a key that mirrors its mark — a
//  short line, a dashed line for a model curve, a dot for
//  scatter points, a hollow square for the up-candle outline,
//  a filled square for bars and for any kind it does not know
//  — and nothing at all without items. A label from the API
//  stays text.
//
//  A key's shape has no accessible handle and jsdom computes
//  no layout (css: false), so its Tailwind classes are the
//  witness of the shape; its color is read from the inline
//  style it carries.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import ChartLegend from '@/components/Charts/ChartLegend/ChartLegend';


// Two series as a line chart with a model curve names them
const ITEMS = [
  { label: 'Market', color: '#2a78d6', kind: 'line' },
  { label: 'Model', color: '#eb6834', kind: 'dashed' },
];







// -----------------------------------------------------------
// The items
// -----------------------------------------------------------
//
// One per series, in order, labels as text.
// -----------------------------------------------------------

describe('ChartLegend — the items', () => {

  it('lists one item per series, in the order given', () => {
    renderPage(<ChartLegend items={ITEMS} />);
    const list = screen.getByRole('list');
    expect([...list.children].map((item) => item.textContent)).toEqual(['Market', 'Model']);
  });


  it('writes each label in text ink, never in its series color', () => {
    renderPage(<ChartLegend items={ITEMS} />);
    for (const item of screen.getAllByRole('listitem')) {
      expect(item.getAttribute('style')).toBeNull();
      expect(item.firstElementChild.textContent).toBe('');
    }
  });


  it.each([
    ['no items', []],
    ['items left out', undefined],
  ])('renders nothing for %s', (_, items) => {
    renderPage(<ChartLegend items={items} />);
    expect(screen.queryByRole('list')).toBeNull();
  });


  it('keeps a label from the API as text, never as markup', () => {
    renderPage(<ChartLegend items={[{ label: '<b>Market</b>', color: '#2a78d6', kind: 'rect' }]} />);
    expect(screen.getByRole('listitem')).toHaveTextContent('<b>Market</b>');
    expect(document.querySelector('li b')).toBeNull();
  });
});







// -----------------------------------------------------------
// The keys
// -----------------------------------------------------------
//
// Each key mirrors the mark of its series: lines and squares
// filled with the color, the dashed line and the hollow
// square drawn with it as their border.
// -----------------------------------------------------------

describe('ChartLegend — the keys', () => {

  it.each([
    ['a short line for a line series', 'line', 'backgroundColor', ['h-[2px]', 'w-4']],
    ['a dashed line for a model curve', 'dashed', 'borderColor', ['border-dashed', 'w-4']],
    ['a dot for scatter points', 'dot', 'backgroundColor', ['rounded-full']],
    ['a hollow square for the up-candle outline', 'hollow', 'borderColor', ['border-2', 'bg-white']],
    ['a filled square for bars and areas', 'rect', 'backgroundColor', ['h-3', 'rounded-[2px]']],
  ])('draws %s', (_, kind, property, shape) => {
    renderPage(<ChartLegend items={[{ label: 'Series', color: '#1baf7a', kind }]} />);
    const key = screen.getByRole('listitem').firstElementChild;
    expect(key).toHaveStyle({ [property]: '#1baf7a' });
    expect(key).toHaveClass(...shape);
  });


  it('draws a filled square for a kind it does not know', () => {
    renderPage(<ChartLegend items={[{ label: 'Series', color: '#e87ba4', kind: 'spiral' }, { label: 'Other', color: '#4a3aa7' }]} />);
    for (const item of screen.getAllByRole('listitem')) {
      const key = item.firstElementChild;
      expect(key).toHaveClass('h-3', 'rounded-[2px]');
      expect(key).not.toHaveClass('border-2');
    }
    expect(screen.getAllByRole('listitem')[0].firstElementChild).toHaveStyle({ backgroundColor: '#e87ba4' });
  });


  it('keeps the dashed key solid-free and the line key border-free — one channel per kind', () => {
    renderPage(<ChartLegend items={ITEMS} />);
    const [line, dashed] = screen.getAllByRole('listitem').map((item) => item.firstElementChild);
    expect(line).toHaveStyle({ backgroundColor: '#2a78d6' });
    expect(line.style.borderColor).toBe('');
    expect(dashed).toHaveStyle({ borderColor: '#eb6834' });
    expect(dashed.style.backgroundColor).toBe('');
  });
});
