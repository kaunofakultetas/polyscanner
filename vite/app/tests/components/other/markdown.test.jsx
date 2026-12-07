// -----------------------------------------------------------
//  [*] Tests — Markdown, the research reports rendered
//
//  The studies' summaries and findings as GitHub-flavoured
//  markdown: headings one level down (the page keeps its
//  single h1), paragraphs, bold and italics, lists (nested,
//  numbered), inline code and code blocks, quotes and rules,
//  GFM tables with each column's alignment kept, struck text,
//  bare links and task lists; every link opens in a new tab
//  without handing the page to it. Raw HTML in the source is
//  shown as text and never rendered, a javascript: link loses
//  its target, the contract matrix's hostile string stays
//  text — a report can never inject markup. Nothing to render
//  renders nothing, and so does a source that is not text (a
//  malformed answer's number). The report is the fixture
//  calibration study's.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { HOSTILE_STRING } from '../../support/backend/contract';
import * as edges from '../../support/backend/edges';
import Markdown from '@/components/Markdown/Markdown';


// The fixture study's full findings and its summary
const STUDY = edges.studyDoc('calibration');







// -----------------------------------------------------------
// A report
// -----------------------------------------------------------
//
// The fixture study as the report page shows it.
// -----------------------------------------------------------

describe('Markdown — a report', () => {

  it('renders a study\'s findings with its headings one level down — the page keeps its single h1', () => {
    renderPage(<Markdown>{STUDY.findings_md}</Markdown>);

    expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
    expect(screen.getByRole('heading', { level: 2, name: STUDY.title })).toBeInTheDocument();
    expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Executive summary', 'Methods']);
    expect(screen.getByText('Out-of-sample tests with event-clustered confidence intervals.')).toBeInTheDocument();
  });


  it('renders the executive summary — the verdict in bold, the bullet as a list', () => {
    renderPage(<Markdown>{STUDY.summary_md}</Markdown>);

    expect(screen.getByText('Verdict (calibration):').tagName).toBe('STRONG');
    expect(within(screen.getByRole('list')).getByRole('listitem')).toHaveTextContent('The measured effects are real but smaller than the spread.');
  });


  it('shifts all four heading levels down — # to h2 through #### to h5', () => {
    renderPage(<Markdown>{'# First\n\n## Second\n\n### Third\n\n#### Fourth'}</Markdown>);

    for (const [level, name] of [[2, 'First'], [3, 'Second'], [4, 'Third'], [5, 'Fourth']]) {
      expect(screen.getByRole('heading', { level, name })).toBeInTheDocument();
    }
  });
});







// -----------------------------------------------------------
// The elements
// -----------------------------------------------------------
//
// Every block and inline element a report uses.
// -----------------------------------------------------------

describe('Markdown — the elements', () => {

  it('renders paragraphs, bold and italics', () => {
    const { container } = renderPage(<Markdown>{'A first paragraph with **bold** and *italic* words.\n\nA second paragraph.'}</Markdown>);

    expect(container.querySelectorAll('p')).toHaveLength(2);
    expect(screen.getByText('bold').tagName).toBe('STRONG');
    expect(screen.getByText('italic').tagName).toBe('EM');
  });


  it('renders lists — numbered, and nested', () => {
    renderPage(<Markdown>{'1. First finding\n2. Second finding\n   - a detail\n   - another detail'}</Markdown>);
    const [numbered, nested] = screen.getAllByRole('list');

    expect(numbered.tagName).toBe('OL');
    expect(within(numbered).getAllByRole('listitem')).toHaveLength(4);
    expect(nested.tagName).toBe('UL');
    expect(within(nested).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['a detail', 'another detail']);
  });


  it('renders inline code and code blocks', () => {
    const { container } = renderPage(<Markdown>{'Table `calib_curve`:\n\n```\nSELECT 1;\n```'}</Markdown>);

    expect(screen.getByText('calib_curve').tagName).toBe('CODE');
    expect(container.querySelector('pre code')).toHaveTextContent('SELECT 1;');
  });


  it('renders quotes and rules', () => {
    const { container } = renderPage(<Markdown>{'> The market is not efficient.\n\n---\n\nBelow the line.'}</Markdown>);

    expect(container.querySelector('blockquote')).toHaveTextContent('The market is not efficient.');
    expect(screen.getByRole('separator')).toBeInTheDocument();
  });


  it('renders GFM tables — header cells, body cells, each column\'s alignment kept', () => {
    renderPage(<Markdown>{'| Price | Gap | Sample |\n|:--|:-:|--:|\n| 0.05 | −1.2 pp | 149126 |'}</Markdown>);
    const table = screen.getByRole('table');

    expect(within(table).getAllByRole('columnheader').map((th) => th.textContent)).toEqual(['Price', 'Gap', 'Sample']);
    expect(within(table).getAllByRole('cell').map((td) => td.textContent)).toEqual(['0.05', '−1.2 pp', '149126']);
    expect(within(table).getAllByRole('columnheader').map((th) => th.style.textAlign)).toEqual(['left', 'center', 'right']);
    expect(within(table).getAllByRole('cell').map((td) => td.style.textAlign)).toEqual(['left', 'center', 'right']);
  });


  it('renders GFM struck text, bare links and task lists', () => {
    const { container } = renderPage(<Markdown>{'~~old verdict~~\n\nSee https://docs.polymarket.com\n\n- [x] Rated\n- [ ] Waiting'}</Markdown>);

    expect(container.querySelector('del')).toHaveTextContent('old verdict');
    expect(screen.getByRole('link', { name: 'https://docs.polymarket.com' })).toHaveAttribute('href', 'https://docs.polymarket.com');
    const [done, waiting] = screen.getAllByRole('checkbox');
    expect(done).toBeChecked();
    expect(waiting).not.toBeChecked();
    expect(done).toBeDisabled();
  });


  it('opens every link in a new tab without handing the page to it', () => {
    renderPage(<Markdown>{'[Study methods](https://example.org/methods)'}</Markdown>);
    const link = screen.getByRole('link', { name: 'Study methods' });

    expect(link).toHaveAttribute('href', 'https://example.org/methods');
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  });
});







// -----------------------------------------------------------
// Never markup
// -----------------------------------------------------------
//
// A report is text: whatever its source holds, nothing in it
// becomes an element the report did not mean.
// -----------------------------------------------------------

describe('Markdown — never markup', () => {

  it('shows raw HTML in the source as text and never renders it', () => {
    const { container } = renderPage(<Markdown>{'Before <b>bold</b> after.\n\n<script>alert(1)</script>\n\n<img src=x onerror=alert(2)>'}</Markdown>);

    expect(container.querySelector('b, script, img')).toBeNull();
    expect(container).toHaveTextContent('Before <b>bold</b> after.');
    expect(container).toHaveTextContent('<script>alert(1)</script>');
    expect(container).toHaveTextContent('<img src=x onerror=alert(2)>');
  });


  it('takes the target off a javascript: link', () => {
    renderPage(<Markdown>{'[click](javascript:alert(1))'}</Markdown>);

    expect(screen.getByText('click').closest('a').getAttribute('href') ?? '').not.toMatch(/^\s*javascript:/i);
  });


  it('keeps the contract matrix\'s hostile string as text', () => {
    const { container } = renderPage(<Markdown>{HOSTILE_STRING}</Markdown>);

    expect(container.querySelector('script, img')).toBeNull();
    expect(container).toHaveTextContent('💾 Ąžuolas <script>alert(1)</script>');
  });


  it('renders nothing for nothing', () => {
    for (const source of [null, undefined, '']) {
      const { container, unmount } = renderPage(<Markdown>{source}</Markdown>);
      expect(container.textContent).toBe('');
      unmount();
    }
  });


  it('renders nothing, and does not crash, for a source that is not text — a number, an object, a list', () => {
    for (const source of [42, 0, true, { md: '**x**' }, ['# a']]) {
      const { container, unmount } = renderPage(<Markdown>{source}</Markdown>);
      expect(container.textContent).toBe('');
      unmount();
    }
  });
});
