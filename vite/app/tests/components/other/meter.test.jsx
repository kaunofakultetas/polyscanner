// -----------------------------------------------------------
//  [*] Tests — Meter, the horizontal progress track
//
//  A progressbar for assistive tech — named, 0 to 100, its
//  current value — with the fill as wide as the percentage
//  and the percentage beside it in tabular figures (two
//  decimals under 10 %, one above). The value is clamped to
//  0..100; a value that does not exist draws an empty track
//  with a dash and no current value. The printed value can be
//  replaced or hidden; the tone colors the fill (primary
//  unless told otherwise), the height is the caller's.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import Meter from '@/components/Other/Meter/Meter';







// -----------------------------------------------------------
// fillOf
// -----------------------------------------------------------
//
// The filled part of a progressbar — the track's only child.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function fillOf(bar) {
  return bar.firstElementChild;
}







// -----------------------------------------------------------
// The value
// -----------------------------------------------------------
//
// What assistive tech reads, what is printed, how wide the
// fill is.
// -----------------------------------------------------------

describe('Meter — the value', () => {

  it('is a named progressbar from 0 to 100 at its value, the fill as wide, the percentage beside it', () => {
    renderPage(<Meter value={42.5} ariaLabel="Backfill" />);
    const bar = screen.getByRole('progressbar', { name: 'Backfill' });

    expect(bar).toHaveAttribute('aria-valuemin', '0');
    expect(bar).toHaveAttribute('aria-valuemax', '100');
    expect(bar).toHaveAttribute('aria-valuenow', '42.5');
    expect(fillOf(bar)).toHaveStyle({ width: '42.5%' });
    expect(screen.getByText('42.5%')).toBeInTheDocument();
  });


  it('prints two decimals under 10 % and one from there — a finished backfill reads 100.0%', () => {
    renderPage(<><Meter value={4.25} ariaLabel="a" /><Meter value={0} ariaLabel="b" /><Meter value={f.health().streams.fills.backfill.percent} ariaLabel="c" /></>);

    expect(screen.getByText('4.25%')).toBeInTheDocument();
    expect(screen.getByText('0.00%')).toBeInTheDocument();
    expect(screen.getByText('100.0%')).toBeInTheDocument();
  });


  it('clamps the value to 0..100', () => {
    renderPage(<><Meter value={140} ariaLabel="Too much" /><Meter value={-5} ariaLabel="Too little" /></>);

    const over = screen.getByRole('progressbar', { name: 'Too much' });
    expect(over).toHaveAttribute('aria-valuenow', '100');
    expect(fillOf(over)).toHaveStyle({ width: '100%' });
    const under = screen.getByRole('progressbar', { name: 'Too little' });
    expect(under).toHaveAttribute('aria-valuenow', '0');
    expect(fillOf(under)).toHaveStyle({ width: '0%' });
  });


  it('reads numeric text like a number', () => {
    renderPage(<Meter value="55" ariaLabel="Text" />);

    expect(screen.getByRole('progressbar', { name: 'Text' })).toHaveAttribute('aria-valuenow', '55');
    expect(screen.getByText('55.0%')).toBeInTheDocument();
  });


  it('draws an empty track with a dash and no current value for a value that does not exist', () => {
    renderPage(<><Meter value={null} ariaLabel="a" /><Meter value={undefined} ariaLabel="b" /><Meter value={Number.NaN} ariaLabel="c" /><Meter value="n/a" ariaLabel="d" /></>);

    for (const bar of screen.getAllByRole('progressbar')) {
      expect(bar).not.toHaveAttribute('aria-valuenow');
      expect(fillOf(bar)).toHaveStyle({ width: '0%' });
    }
    expect(screen.getAllByText('—')).toHaveLength(4);
  });
});







// -----------------------------------------------------------
// Options
// -----------------------------------------------------------
//
// The printed label, the tone, the height. The fill's color
// has no accessible handle; its class is the witness.
// -----------------------------------------------------------

describe('Meter — options', () => {

  it('label replaces the printed value, and label={false} hides it', () => {
    const { unmount } = renderPage(<Meter value={100} label="8,424,242 / 8,424,242 blocks" ariaLabel="a" />);
    expect(screen.getByText('8,424,242 / 8,424,242 blocks')).toBeInTheDocument();
    expect(screen.queryByText('100.0%')).toBeNull();
    unmount();

    const hidden = renderPage(<Meter value={100} label={false} ariaLabel="b" />);
    expect(screen.getByRole('progressbar', { name: 'b' })).toHaveAttribute('aria-valuenow', '100');
    expect(hidden.container.textContent).toBe('');
  });


  it('colors the fill by its tone — primary unless told otherwise, or for a tone it does not know', () => {
    renderPage(<><Meter value={50} tone="good" ariaLabel="Good" /><Meter value={50} tone="bad" ariaLabel="Bad" /><Meter value={50} ariaLabel="Normal" /><Meter value={50} tone="sparkly" ariaLabel="Odd" /></>);

    expect(fillOf(screen.getByRole('progressbar', { name: 'Good' }))).toHaveClass('bg-good');
    expect(fillOf(screen.getByRole('progressbar', { name: 'Bad' }))).toHaveClass('bg-bad');
    expect(fillOf(screen.getByRole('progressbar', { name: 'Normal' }))).toHaveClass('bg-primary');
    expect(fillOf(screen.getByRole('progressbar', { name: 'Odd' }))).toHaveClass('bg-primary');
  });


  it('is 8 px high unless the caller names a height', () => {
    renderPage(<><Meter value={50} ariaLabel="Normal" /><Meter value={50} height={12} ariaLabel="Tall" /></>);

    expect(screen.getByRole('progressbar', { name: 'Normal' })).toHaveStyle({ height: '8px' });
    expect(screen.getByRole('progressbar', { name: 'Tall' })).toHaveStyle({ height: '12px' });
  });
});
