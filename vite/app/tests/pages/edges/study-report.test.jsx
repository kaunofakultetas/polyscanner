// -----------------------------------------------------------
//  [*] Tests — StudyReport: a study's own words at the bottom
//  of its page
//
//  The report panel (anchor #report, "Study report")
//  under the study's title, its load time in Europe/Vilnius
//  and the note that the research is in English: the
//  executive summary open, the full findings closed until
//  asked for — both rendered markdown, headings shifted one
//  level under the panel's own, GFM tables as tables, links
//  opening a new tab, raw markup shown as text and never run.
//  A supporting study's report takes its own anchor and title
//  and opens with its summary closed; a document without its
//  texts or load time still stands.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { studyDoc } from '../../support/backend/edges';
import StudyReport from '@/systemPages/AdminPages/Edges/StudyReport/StudyReport';


// The findings of a study with a results table, a link and a
// caveat list — the shape FINDINGS.md files have
const FINDINGS = [
  '# Calibration — is the price a calibrated probability?',
  '',
  '## Methods',
  '',
  'Out-of-sample tests, see [the pre-registration](https://example.org/prereg).',
  '',
  '| anchor | n | slope |',
  '|---|---:|---:|',
  '| E24h | 24193 | 1.04 |',
  '| T1h | 93384 | 1.39 |',
  '',
  '### Caveats',
  '',
  '- Last-trade anchors use future information.',
].join('\n');







// -----------------------------------------------------------
// renderReport
// -----------------------------------------------------------
//
// The report of a study document — the double's calibration
// study unless the test hands its own — with the props the
// test gives.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function renderReport({ doc = studyDoc('calibration'), ...props } = {}) {
  return renderPage(<StudyReport doc={doc} {...props} />);
}







// -----------------------------------------------------------
// The panel
// -----------------------------------------------------------

describe('StudyReport — the panel', () => {

  it('is the "Study report" panel at the #report anchor', () => {
    renderReport();

    const anchor = document.getElementById('report');
    expect(anchor).not.toBeNull();
    expect(within(anchor).getByRole('heading', { level: 2, name: 'Study report' })).toBeInTheDocument();
  });


  it('names the study, when it was loaded (Europe/Vilnius) and the language of the research', () => {
    renderReport();

    expect(screen.getByText(`${studyDoc('calibration').title} · published 2026-10-24 15:00`)).toBeInTheDocument();
  });


  it('says "—" for a document without its load time', () => {
    renderReport({ doc: { ...studyDoc('skill'), loaded_at: null } });

    expect(screen.getByText(`${studyDoc('skill').title} · published —`)).toBeInTheDocument();
  });


  it('takes a supporting study\'s own anchor and title', () => {
    renderReport({ doc: studyDoc('updown_identify'), anchor: 'identification-report', title: 'Identification methods' });

    expect(document.getElementById('report')).toBeNull();
    const anchor = document.getElementById('identification-report');
    expect(within(anchor).getByRole('heading', { level: 2, name: 'Identification methods' })).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The summary and the full report
// -----------------------------------------------------------

describe('StudyReport — the summary and the full report', () => {

  it('opens with the summary shown, its key findings hint beside the toggle', () => {
    renderReport();

    const summary = screen.getByRole('button', { name: /^Summary/ });
    expect(summary).toHaveAttribute('aria-expanded', 'true');
    expect(summary).toHaveTextContent('Summarykey findings');
    expect(screen.getByText('The measured effects are real but smaller than the spread.')).toBeInTheDocument();
  });


  it('renders the summary as markdown — the bold verdict, the bullet as a list item', () => {
    renderReport();

    expect(screen.getByText('Verdict (calibration):').tagName).toBe('STRONG');
    expect(screen.getByRole('listitem')).toHaveTextContent('The measured effects are real but smaller than the spread.');
  });


  it('keeps the full report closed until it is asked for — it is long', () => {
    renderReport();

    const full = screen.getByRole('button', { name: /^Full report/ });
    expect(full).toHaveAttribute('aria-expanded', 'false');
    expect(full).toHaveTextContent('Full reportmethods, tables, caveats');
    expect(screen.queryByText('Out-of-sample tests with event-clustered confidence intervals.')).toBeNull();
  });


  it('opens and closes the full report on its toggle', async () => {
    const { user } = renderReport();
    const full = screen.getByRole('button', { name: /^Full report/ });

    await user.click(full);
    expect(full).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('Out-of-sample tests with event-clustered confidence intervals.')).toBeInTheDocument();

    await user.click(full);
    expect(full).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Out-of-sample tests with event-clustered confidence intervals.')).toBeNull();
  });


  it('closes the summary on its toggle, the full report staying as it was', async () => {
    const { user } = renderReport();

    await user.click(screen.getByRole('button', { name: /^Summary/ }));

    expect(screen.getByRole('button', { name: /^Summary/ })).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('The measured effects are real but smaller than the spread.')).toBeNull();
    expect(screen.getByRole('button', { name: /^Full report/ })).toHaveAttribute('aria-expanded', 'false');
  });


  it('opens a supporting study\'s report with its summary closed too', () => {
    renderReport({ doc: studyDoc('updown_identify'), summaryOpen: false });

    expect(screen.getByRole('button', { name: /^Summary/ })).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Verdict (updown_identify):')).toBeNull();
  });


  it('shifts the findings\' headings one level under the panel\'s and draws its table', async () => {
    const { user } = renderReport({ doc: { ...studyDoc('calibration'), findings_md: FINDINGS } });

    await user.click(screen.getByRole('button', { name: /^Full report/ }));

    expect(screen.getByRole('heading', { level: 2, name: 'Calibration — is the price a calibrated probability?' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'Methods' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 4, name: 'Caveats' })).toBeInTheDocument();
    const table = screen.getByRole('table');
    expect(within(table).getAllByRole('columnheader').map((cell) => cell.textContent)).toEqual(['anchor', 'n', 'slope']);
    expect(within(table).getAllByRole('cell').map((cell) => cell.textContent)).toEqual(['E24h', '24193', '1.04', 'T1h', '93384', '1.39']);
  });


  it('opens the findings\' links in a new tab, without handing over the page', async () => {
    const { user } = renderReport({ doc: { ...studyDoc('calibration'), findings_md: FINDINGS } });

    await user.click(screen.getByRole('button', { name: /^Full report/ }));

    const link = screen.getByRole('link', { name: 'the pre-registration' });
    expect(link).toHaveAttribute('href', 'https://example.org/prereg');
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  });


  it('shows raw markup in a study\'s text as text, never as elements', async () => {
    const markup = 'Results <script>alert(1)</script> and <img src=x onerror=alert(2)> here.';
    const { user } = renderReport({ doc: { ...studyDoc('calibration'), summary_md: markup, findings_md: markup } });

    await user.click(screen.getByRole('button', { name: /^Full report/ }));

    expect(document.querySelector('script')).toBeNull();
    expect(document.querySelector('img[src="x"]')).toBeNull();
    expect(screen.getAllByText(/Results/)).toHaveLength(2);
  });


  it('stands with a document that has no summary or findings', async () => {
    const { user } = renderReport({ doc: { ...studyDoc('traders'), summary_md: null, findings_md: null } });

    await user.click(screen.getByRole('button', { name: /^Full report/ }));

    expect(screen.getByRole('heading', { level: 2, name: 'Study report' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Full report/ })).toHaveAttribute('aria-expanded', 'true');
  });
});
