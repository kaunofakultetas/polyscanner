// -----------------------------------------------------------
//  [*] Tests — SignedValue, a signed result in the delta
//      convention
//
//  PnL in dollars, ROI in percent, a gap in probability
//  points — always with its explicit sign ("+", or the true
//  minus), green for up, red for down, grey once it rounds to
//  zero, so the direction survives without color. A compact
//  dollar value carries the exact amount as its tooltip; the
//  full amount and the shares carry none. A value that does
//  not exist is a grey dash. The fixture wallets' PnL and ROI
//  read as their pages show them.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import SignedValue from '@/components/Other/SignedValue/SignedValue';


// The true minus
const MINUS = '−';

// The fixture wallets' nightly stats
const SHARP = f.walletStats(f.WALLET_SHARP);
const CASUAL = f.walletStats(f.WALLET_CASUAL);







// -----------------------------------------------------------
// Dollars
// -----------------------------------------------------------
//
// The default format — PnL. The ink has no accessible
// handle; its class is the witness.
// -----------------------------------------------------------

describe('SignedValue — dollars', () => {

  it('a gain is "+" and green, compact, with the exact amount as its tooltip', () => {
    renderPage(<SignedValue value={SHARP.pnl_resolved} />);
    const value = screen.getByText('+$412.3K');

    expect(value).toHaveAttribute('title', '+$412,300');
    expect(value).toHaveClass('text-good-ink');
  });


  it('a loss carries the true minus and is red', () => {
    renderPage(<SignedValue value={CASUAL.pnl_resolved} />);
    const value = screen.getByText(`${MINUS}$748`);

    expect(value).toHaveAttribute('title', `${MINUS}$748`);
    expect(value).toHaveClass('text-bad-ink');
  });


  it('zero, and anything under half a cent, is grey and unsigned', () => {
    renderPage(<><SignedValue value={0} /><SignedValue value={0.004} /><SignedValue value={-0.004} /></>);

    for (const value of screen.getAllByText('$0.00')) expect(value).toHaveClass('text-gray-600');
    expect(screen.getAllByText('$0.00')).toHaveLength(3);
  });


  it('compact={false} prints the full amount and needs no tooltip', () => {
    renderPage(<SignedValue value={1234.56} compact={false} />);
    const value = screen.getByText('+$1,235');

    expect(value).not.toHaveAttribute('title');
  });


  it('reads numeric text like a number', () => {
    renderPage(<SignedValue value="-350" />);

    expect(screen.getByText(`${MINUS}$350`)).toHaveClass('text-bad-ink');
  });
});







// -----------------------------------------------------------
// Shares and probability points
// -----------------------------------------------------------
//
// ROI as a percentage, gaps as probability points — signed
// the same way, no tooltip.
// -----------------------------------------------------------

describe('SignedValue — percent and pp', () => {

  it('a percentage is signed and inked by its direction, without a tooltip', () => {
    renderPage(<><SignedValue value={SHARP.roi} format="percent" /><SignedValue value={CASUAL.roi} format="percent" /></>);

    const gain = screen.getByText('+21.7%');
    expect(gain).toHaveClass('text-good-ink');
    expect(gain).not.toHaveAttribute('title');
    expect(screen.getByText(`${MINUS}138.5%`)).toHaveClass('text-bad-ink');
  });


  it('probability points are signed the same way — the live calibration gap', () => {
    renderPage(<><SignedValue value={f.calibrationLive().markets[0].edge1} format="pp" /><SignedValue value={-0.004} format="pp" /></>);

    expect(screen.getByText('+5.8 pp')).toHaveClass('text-good-ink');
    expect(screen.getByText(`${MINUS}0.4 pp`)).toHaveClass('text-bad-ink');
  });


  it('a share that rounds to zero at the printed decimal is grey and unsigned', () => {
    renderPage(<><SignedValue value={0.0004} format="percent" /><SignedValue value={-0.0004} format="pp" /></>);

    expect(screen.getByText('0.0%')).toHaveClass('text-gray-600');
    expect(screen.getByText('0.0 pp')).toHaveClass('text-gray-600');
  });
});







// -----------------------------------------------------------
// Missing values
// -----------------------------------------------------------
//
// A value that does not exist yet — never a zero.
// -----------------------------------------------------------

describe('SignedValue — missing values', () => {

  it('is a grey dash for null, undefined and text that is no number — the caller\'s class kept', () => {
    renderPage(<><SignedValue value={null} className="text-lg" /><SignedValue value={undefined} /><SignedValue value="n/a" format="percent" /></>);

    const dashes = screen.getAllByText('—');
    expect(dashes).toHaveLength(3);
    for (const dash of dashes) expect(dash).toHaveClass('text-gray-400');
    expect(dashes[0]).toHaveClass('text-lg');
  });
});
