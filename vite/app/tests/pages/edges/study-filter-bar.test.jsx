// -----------------------------------------------------------
//  [*] Tests — StudyFilterBar: the filter row of a long
//  research page
//
//  The page's filters on the left, and on the right one jump
//  link per section in page order with the report's link
//  ("Report", #report) always last. A jump link scrolls
//  its section smoothly into view instead of the browser's
//  instant hash jump, and leaves the URL as it was; a link
//  whose section is not on the page does nothing.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import StudyFilterBar from '@/systemPages/AdminPages/Edges/StudyFilterBar/StudyFilterBar';


// The jump links of the trader taxonomy page
const SECTIONS = [
  { id: 'archetypes', link: 'Archetypes' },
  { id: 'markouts', link: 'Markouts' },
  { id: 'insiders', link: 'Insiders' },
];







// -----------------------------------------------------------
// renderBar
// -----------------------------------------------------------
//
// The bar above the sections it links to, each a header with
// its id, the report's anchor among them unless the test says
// otherwise; a button stands in for the page's filter.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function renderBar({ sections = SECTIONS, targets = [...SECTIONS.map((section) => section.id), 'report'] } = {}) {
  return renderPage(
    <>
      <StudyFilterBar sections={sections}>
        <button type="button">Market filter</button>
      </StudyFilterBar>
      {targets.map((id) => <header key={id} id={id}>{id}</header>)}
    </>,
  );
}







// -----------------------------------------------------------
// The jump links
// -----------------------------------------------------------

describe('StudyFilterBar — the jump links', () => {

  it('links every section in page order and the report last', () => {
    renderBar();

    const links = within(screen.getByRole('navigation', { name: 'Study sections' })).getAllByRole('link');
    expect(links.map((link) => link.textContent)).toEqual(['Archetypes', 'Markouts', 'Insiders', 'Report']);
    expect(links.map((link) => link.getAttribute('href'))).toEqual(['#archetypes', '#markouts', '#insiders', '#report']);
  });


  it('offers the report link alone on a page without sections', () => {
    renderBar({ sections: [] });

    const links = within(screen.getByRole('navigation', { name: 'Study sections' })).getAllByRole('link');
    expect(links.map((link) => link.textContent)).toEqual(['Report']);
  });


  it('scrolls the section smoothly into view, to its top', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user } = renderBar();

    await user.click(screen.getByRole('link', { name: 'Markouts' }));

    expect(scroll).toHaveBeenCalledTimes(1);
    expect(scroll.mock.contexts[0]).toBe(document.getElementById('markouts'));
    expect(scroll).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
  });


  it('jumps to the report with its own link', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user } = renderBar();

    await user.click(screen.getByRole('link', { name: 'Report' }));

    expect(scroll.mock.contexts[0]).toBe(document.getElementById('report'));
  });


  it('leaves the URL without a hash — the jump replaces the browser\'s own', async () => {
    const { user } = renderBar();

    await user.click(screen.getByRole('link', { name: 'Insiders' }));

    expect(window.location.hash).toBe('');
  });


  it('does nothing for a section that is not on the page', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user } = renderBar({ targets: ['archetypes'] });

    await user.click(screen.getByRole('link', { name: 'Report' }));

    expect(scroll).not.toHaveBeenCalled();
    expect(window.location.hash).toBe('');
  });
});







// -----------------------------------------------------------
// The filters
// -----------------------------------------------------------

describe('StudyFilterBar — the filters', () => {

  it('shows the page\'s own filters beside the links', () => {
    renderBar();

    expect(screen.getByRole('button', { name: 'Market filter' })).toBeInTheDocument();
    expect(within(screen.getByRole('navigation', { name: 'Study sections' })).queryByRole('button')).toBeNull();
  });
});
