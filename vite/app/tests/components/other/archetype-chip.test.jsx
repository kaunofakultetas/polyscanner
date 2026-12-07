// -----------------------------------------------------------
//  [*] Tests — ArchetypeChip, a wallet's trader archetype
//
//  The archetype's plain-English name as a small burgundy
//  chip, its production rule as the tooltip. The insider-like
//  archetype is decided ex post — from a bet that already won
//  — so its chip is dashed, says "· ex post" and its tooltip
//  starts "ex post — not a signal". An archetype the table
//  does not know shows raw (its underscores as spaces), with
//  no tooltip; no archetype renders nothing, or a dash when
//  asked. The fixture wallets' archetypes read as their
//  profiles show them.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import { ARCHETYPES } from '@/utils/constants';
import ArchetypeChip from '@/components/Other/ArchetypeChip/ArchetypeChip';







// -----------------------------------------------------------
// Known archetypes
// -----------------------------------------------------------
//
// The name, the rule, the ex-post mark.
// -----------------------------------------------------------

describe('ArchetypeChip — known archetypes', () => {

  it('names the archetype in plain English, its rule as the tooltip', () => {
    renderPage(<ArchetypeChip archetype="pro_trader" />);

    expect(screen.getByText('Professional trader')).toHaveAttribute(
      'title',
      '≥ 5,000 trades, ≥ $100k volume, trades around the clock: algorithmic / professional flow, not a pure market maker',
    );
  });


  it('names every archetype of the taxonomy with its own rule', () => {
    renderPage(<>{ARCHETYPES.map((a) => <ArchetypeChip key={a.value} archetype={a.value} />)}</>);

    for (const archetype of ARCHETYPES) {
      expect(screen.getByText(archetype.label), archetype.value).toHaveAttribute('title', archetype.hint);
    }
  });


  it('the fixture wallets read as their profiles show them', () => {
    renderPage(<>{[f.WALLET_SHARP, f.WALLET_MAKER, f.WALLET_CASUAL].map((address) => <ArchetypeChip key={address} archetype={f.walletStats(address).archetype} />)}</>);

    expect(screen.getByText('Professional trader')).toBeInTheDocument();
    expect(screen.getByText('Market maker')).toBeInTheDocument();
    expect(screen.getByText('Casual trader')).toBeInTheDocument();
  });


  it('marks the insider-like archetype as decided ex post — dashed, "· ex post", the tooltip says it is no signal', () => {
    renderPage(<><ArchetypeChip archetype="insider_like" /><ArchetypeChip archetype="whale" /></>);
    const chip = screen.getByText('Insider-like');

    expect(chip).toHaveTextContent('Insider-like· ex post');
    expect(chip.getAttribute('title')).toMatch(/^ex post — not a signal/);
    expect(chip).toHaveClass('border-dashed');
    expect(screen.getByText('Whale')).not.toHaveClass('border-dashed');
    expect(screen.getByText('Whale')).not.toHaveTextContent('ex post');
  });
});







// -----------------------------------------------------------
// Unknown and missing archetypes
// -----------------------------------------------------------
//
// A value the backend adds later, and none at all.
// -----------------------------------------------------------

describe('ArchetypeChip — unknown and missing', () => {

  it('shows an archetype it does not know raw, its underscores as spaces, with no tooltip', () => {
    renderPage(<ArchetypeChip archetype="momentum_scalp_bot" />);

    expect(screen.getByText('momentum scalp bot')).not.toHaveAttribute('title');
  });


  it('renders nothing without an archetype, or a dash when the cell asks for one', () => {
    const { container, unmount } = renderPage(<><ArchetypeChip archetype={null} /><ArchetypeChip archetype="" /></>);
    expect(container).toBeEmptyDOMElement();
    unmount();

    renderPage(<ArchetypeChip archetype={null} empty />);
    expect(screen.getByText('—')).toBeInTheDocument();
  });
});
