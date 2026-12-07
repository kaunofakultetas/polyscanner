// -----------------------------------------------------------
//  [*] Tests — LogoMark, the Polyscanner mark
//
//  Three candlesticks in a rounded square, drawn inline so
//  it can switch colors: burgundy square with white candles
//  on white cards (the login card), white square with
//  burgundy candles on the burgundy top bar. It is decorative
//  — hidden from assistive tech, the wordmark beside it
//  carries the name — and sized in pixels, 32 by default.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import LogoMark from '@/components/Other/LogoMark/LogoMark';


// The house burgundy, as the mark writes it
const BURGUNDY = '#7B003F';
const WHITE = '#ffffff';







// -----------------------------------------------------------
// drawing
// -----------------------------------------------------------
//
// The mark's svg, its square (the first rect) and the three
// candle bodies drawn on it.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function drawing(container) {
  const svg = container.querySelector('svg');
  const [square, ...bodies] = svg.querySelectorAll('rect');
  return { svg, square, bodies, wicks: svg.querySelectorAll('line') };
}







// -----------------------------------------------------------
// The mark
// -----------------------------------------------------------
//
// Decorative, sized, in either color scheme; the fills are
// the drawing.
// -----------------------------------------------------------

describe('LogoMark', () => {

  it('is decorative — hidden from assistive tech, no image role of its own', () => {
    const { container } = renderPage(<LogoMark />);

    expect(drawing(container).svg).toHaveAttribute('aria-hidden', 'true');
    expect(screen.queryByRole('img')).toBeNull();
  });


  it('is 32 px square by default, and the size the caller names', () => {
    const { container, unmount } = renderPage(<LogoMark />);
    expect(drawing(container).svg).toHaveAttribute('width', '32');
    expect(drawing(container).svg).toHaveAttribute('height', '32');
    unmount();

    const sized = renderPage(<LogoMark size={22} />);
    expect(drawing(sized.container).svg).toHaveAttribute('width', '22');
    expect(drawing(sized.container).svg).toHaveAttribute('height', '22');
  });


  it('draws three candlesticks — three wicks, three bodies', () => {
    const { container } = renderPage(<LogoMark />);
    const { wicks, bodies } = drawing(container);

    expect(wicks).toHaveLength(3);
    expect(bodies).toHaveLength(3);
  });


  it('brand: a burgundy square with white candles — for white cards', () => {
    const { container } = renderPage(<LogoMark variant="brand" />);
    const { svg, square, bodies } = drawing(container);

    expect(square).toHaveAttribute('fill', BURGUNDY);
    expect(svg.querySelector('g')).toHaveAttribute('stroke', WHITE);
    expect(bodies[0]).toHaveAttribute('fill', WHITE);
    // the hollow middle candle is the square's own color, outlined
    expect(bodies[1]).toHaveAttribute('fill', BURGUNDY);
    expect(bodies[1]).toHaveAttribute('stroke', WHITE);
  });


  it('onBrand: a white square with burgundy candles — for the burgundy top bar', () => {
    const { container } = renderPage(<LogoMark variant="onBrand" />);
    const { svg, square, bodies } = drawing(container);

    expect(square).toHaveAttribute('fill', WHITE);
    expect(svg.querySelector('g')).toHaveAttribute('stroke', BURGUNDY);
    expect(bodies[2]).toHaveAttribute('fill', BURGUNDY);
  });
});
