// -----------------------------------------------------------
//  [*] Tests — SectionHeading: the heading of one section of
//  a research page
//
//  One <header> per section of a long research page: its
//  anchor id (where the filter bar's jump links land), the
//  title as a second-level heading under the page's own with
//  the kicker tag after it, and the question the section
//  answers.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import SectionHeading from '@/systemPages/AdminPages/Edges/SectionHeading/SectionHeading';


// A section of the smart-money page, as it describes itself
const SECTION = {
  id: 'luck',
  link: 'Skill or luck',
  kicker: 'Q2',
  title: 'Is the skill real?',
  question: 'How many wallets beat what luck alone would produce, and how much history it takes to see skill.',
};







// -----------------------------------------------------------
// The heading
// -----------------------------------------------------------

describe('SectionHeading', () => {

  it('shows the kicker, the title as a second-level heading and the question', () => {
    renderPage(<SectionHeading section={SECTION} />);

    expect(screen.getByText('Q2')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Is the skill real?' })).toBeInTheDocument();
    expect(screen.getByText(SECTION.question)).toBeInTheDocument();
  });


  it('carries the section id, so a jump link or a URL hash lands on it', () => {
    renderPage(<SectionHeading section={SECTION} />);

    const anchor = document.getElementById('luck');
    expect(anchor).not.toBeNull();
    expect(anchor).toContainElement(screen.getByRole('heading', { level: 2, name: 'Is the skill real?' }));
    expect(anchor).toHaveTextContent('Is the skill real?Q2How many wallets');
  });


  it('leaves the jump link text to the filter bar — the heading never shows it', () => {
    renderPage(<SectionHeading section={SECTION} />);

    expect(screen.queryByText('Skill or luck')).toBeNull();
  });
});
