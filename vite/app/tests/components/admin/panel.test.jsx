// -----------------------------------------------------------
//  [*] Tests — Panel (the white section card)
//
//  The card every page section lives in, on its own inside
//  the production frame: a header row only when there is a
//  title or actions to show — the title as a level-2 heading
//  in words alone (no icon), the grey subtitle under it, the actions beside it — then the body
//  with whatever the section hands it, and the caller's
//  classes on the card and on the body. A header of actions
//  alone draws no heading at all (no caller builds one
//  today).
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import Panel from '@/components/Admin/Widget/Panel';


// A section as the market page draws one
const TITLE = 'Latest fills';
const SUBTITLE = 'Raw OrderFilled events from the chain; older history lives in the candles';







// -----------------------------------------------------------
// The header
// -----------------------------------------------------------
//
// Title, subtitle and actions — and when the header is
// left out altogether.
// -----------------------------------------------------------

describe('Panel — the header', () => {

  it('titles the section with a level-2 heading above its body', () => {
    renderPage(<Panel title={TITLE}><p>Table</p></Panel>);
    const heading = screen.getByRole('heading', { level: 2, name: TITLE });
    const card = heading.closest('section');
    expect(within(card).getByText('Table')).toBeInTheDocument();
  });


  it('titles itself in words alone — no icon in the heading', () => {
    renderPage(<Panel title={TITLE}>…</Panel>);
    const heading = screen.getByRole('heading', { level: 2, name: TITLE });
    expect(heading.querySelector('svg')).toBeNull();
    expect(heading).toHaveTextContent(new RegExp(`^${TITLE}$`));
  });


  it('shows the subtitle under the title', () => {
    renderPage(<Panel title={TITLE} subtitle={SUBTITLE}>…</Panel>);
    const header = screen.getByRole('heading', { level: 2, name: TITLE }).parentElement;
    expect(within(header).getByText(SUBTITLE)).toBeInTheDocument();
  });


  it('puts the actions in the header, beside the title', () => {
    renderPage(<Panel title={TITLE} actions={<button type="button">Refresh</button>}>…</Panel>);
    const header = screen.getByRole('heading', { level: 2, name: TITLE }).closest('header');
    expect(within(header).getByRole('button', { name: 'Refresh' })).toBeInTheDocument();
  });


  it('draws no header without a title or actions — the body stands alone', () => {
    renderPage(<Panel><p>Content only</p></Panel>);
    expect(screen.queryByRole('heading')).toBeNull();
    expect(screen.getByText('Content only').closest('section')).toBeInTheDocument();
  });


  it('leaves out a subtitle given without a title or actions — the header needs one of them', () => {
    renderPage(<Panel subtitle={SUBTITLE}><p>Content only</p></Panel>);
    expect(screen.queryByText(SUBTITLE)).toBeNull();
  });


  it('draws no empty heading for a header of actions alone', () => {
    renderPage(<Panel actions={<button type="button">Refresh</button>}>…</Panel>);
    expect(screen.getByRole('button', { name: 'Refresh' })).toBeInTheDocument();
    expect(screen.queryByRole('heading')).toBeNull();
  });
});







// -----------------------------------------------------------
// The card and the body
// -----------------------------------------------------------
//
// The caller's classes land where Panel promises them — the
// card takes grid spans and heights, the body its own
// layout.
// -----------------------------------------------------------

describe('Panel — the card and the body', () => {

  it('puts the caller\'s class on the card and the body class on the body', () => {
    renderPage(<Panel title={TITLE} className="xl:col-span-6" bodyClassName="min-h-[300px]"><p>Content</p></Panel>);
    const body = screen.getByText('Content').parentElement;
    expect(body.closest('section')).toHaveClass('xl:col-span-6');
    expect(body).toHaveClass('min-h-[300px]');
  });


  it('renders a body of any shape — several children in order', () => {
    renderPage(
      <Panel title={TITLE} flush>
        <p>First</p>
        <p>Second</p>
      </Panel>,
    );
    const body = screen.getByText('First').parentElement;
    expect([...body.children].map((child) => child.textContent)).toEqual(['First', 'Second']);
  });
});
