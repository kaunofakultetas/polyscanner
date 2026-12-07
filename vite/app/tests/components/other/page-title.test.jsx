// -----------------------------------------------------------
//  [*] Tests — PageTitle, the heading row of every page
//
//  The page's single h1 in words alone (no icon before it),
//  a grey subtitle under it and the page-level extras
//  (refresh stamp, status badge, buttons) beside it. It also
//  names the browser tab "<title> · Polyscanner" — from the
//  visible title when that is plain text, from
//  `documentTitle` when it is not (or when the page wants
//  another tab name), and not at all while neither is known.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { QUESTION_OPEN } from '../../support/backend/fixtures';
import PageTitle from '@/components/Other/PageTitle/PageTitle';







// -----------------------------------------------------------
// The heading row
// -----------------------------------------------------------
//
// h1, icon, subtitle, extras.
// -----------------------------------------------------------

describe('PageTitle — the heading row', () => {

  it('is the page\'s single h1, with its subtitle under it', () => {
    renderPage(<PageTitle title="Markets" subtitle="Every Polymarket market that has trades" />);

    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
    expect(screen.getByRole('heading', { level: 1, name: 'Markets' })).toBeInTheDocument();
    expect(screen.getByText('Every Polymarket market that has trades')).toBeInTheDocument();
  });


  it('titles the page in words alone — no icon before the heading', () => {
    renderPage(<PageTitle title="Markets" />);
    const heading = screen.getByRole('heading', { level: 1, name: 'Markets' });
    expect(heading.parentElement.parentElement.querySelector('svg')).toBeNull();
  });


  it('shows the page-level extras beside the title', () => {
    renderPage(
      <PageTitle title="Overview">
        <span>Updated 14:00:00</span>
        <button type="button">Refresh</button>
      </PageTitle>,
    );

    expect(screen.getByText('Updated 14:00:00')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Refresh' })).toBeInTheDocument();
  });


  it('without a subtitle or extras, the heading stands alone', () => {
    const { container } = renderPage(<PageTitle title="System" />);

    expect(container.querySelector('p')).toBeNull();
    expect(container.textContent).toBe('System');
  });


  it('takes a title that is not plain text — a market question with its chip', () => {
    renderPage(<PageTitle title={<>{QUESTION_OPEN} <small>Open</small></>} />);

    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(`${QUESTION_OPEN} Open`);
  });
});







// -----------------------------------------------------------
// The tab title
// -----------------------------------------------------------
//
// "<title> · Polyscanner", from the title or documentTitle.
// -----------------------------------------------------------

describe('PageTitle — the tab title', () => {

  it('names the tab after a plain-text title', () => {
    renderPage(<PageTitle title="Leaderboard" />);

    expect(document.title).toBe('Leaderboard · Polyscanner');
  });


  it('names it after documentTitle when the visible title is not plain text', () => {
    renderPage(<PageTitle title={<>{QUESTION_OPEN} <small>Open</small></>} documentTitle={QUESTION_OPEN} />);

    expect(document.title).toBe(`${QUESTION_OPEN} · Polyscanner`);
  });


  it('documentTitle wins over a plain-text title', () => {
    renderPage(<PageTitle title="Wallet" documentTitle="Wallet 0x5a5a…5a5a" />);

    expect(document.title).toBe('Wallet 0x5a5a…5a5a · Polyscanner');
  });


  it('leaves the tab alone while neither is known — a title still loading', () => {
    renderPage(<PageTitle title={<span>Loading…</span>} />);

    expect(document.title).toBe('');
  });
});
