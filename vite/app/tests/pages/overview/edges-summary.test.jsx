// -----------------------------------------------------------
//  [*] Tests — Overview: the highlighted edges area
//  (EdgesSummary)
//
//  "Edges" at the foot of the dashboard, fed by the study
//  list (/edges) and the scanner (/signals): the burgundy
//  strip with how many of the five research areas are
//  published and "All edges" into /edges; the newest
//  findings — the bold lead sentences of the published
//  studies' summaries, newest study first, two per study and
//  four at most, numbered or bulleted, nested bullets and
//  leads under four words left out, markdown stripped, each
//  linked to its area's page with no language marker of its
//  own — with the smart-money scanner's state beside them
//  ("Ready" / "Not ready yet"), or the "still running" note
//  while no study has a finding to show; and one card per
//  area ("Published <date>" or "Study in progress") linking
//  to its page. A study the GUI has no area for never counts.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { given } from '../../support/backend/server';
import * as f from '../../support/backend/fixtures';
import * as edges from '../../support/backend/edges';
import Overview from '@/systemPages/AdminPages/Overview/Overview';
import EdgesSummary from '@/systemPages/AdminPages/Overview/EdgesSummary/EdgesSummary';


// The five research areas as their cards and links read
const AREAS = [
  ['Calibration and biases', '/edges/calibration'],
  ['Crypto Up/Down', '/edges/crypto-updown'],
  ['Smart money', '/edges/smart-money'],
  ['Signals', '/edges/signals'],
  ['Trader taxonomy', '/edges/traders'],
];

// Summaries in the studies' own shape — numbered or bulleted
// findings with a bold lead. The calibration study's: a
// verdict line without a list marker, three findings, a
// nested bullet that is a detail
const CALIBRATION_SUMMARY = [
  '**Verdict:** small and costly to trade.',
  '',
  '1. **To first order the price is a calibrated probability.** Brier 0.119 against 0.200 for the base rate.',
  '2. **The favorite–longshot bias is real but small.** Under a point at the mid.',
  '   - **A nested detail is never a headline of its own.** It explains the one above.',
  '3. **No pre-registered rule survived costs.** Six rules, tested once.',
].join('\n');

// The skill study's: a topic lead too short to count first
const SKILL_SUMMARY = [
  '- **Universe.** 2.34M wallets outside crypto up/down.',
  '- **Skill persists, but only weakly.** Spearman 0.05–0.19.',
  '- **The top wallets keep their `edge` for *months*.** Out of sample.',
].join('\n');

// The signals study's: two numbered findings
const SIGNALS_SUMMARY = [
  '1. **Flow adds information beyond the price, a little.** Daily scans.',
  '2. **The gain lives in stale markets.** By the age of the last fill.',
].join('\n');

// Three studies with findings, published at different times:
// skill newest, then calibration, then signals
const PUBLISHED = studiesWith({
  calibration: { summary_md: CALIBRATION_SUMMARY, loaded_at: f.at(-86400) },
  skill: { summary_md: SKILL_SUMMARY, loaded_at: f.at(-3600) },
  signals: { summary_md: SIGNALS_SUMMARY, loaded_at: f.at(-2 * 86400 - 600) },
});







// -----------------------------------------------------------
// studiesWith
// -----------------------------------------------------------
//
// The fixture's study list with the named studies edited
// (their summary, their publication time), the others as
// they are.
//
// Used by:
//   - PUBLISHED (above), the date and findings tests
// -----------------------------------------------------------

function studiesWith(changes) {
  const list = edges.edgesList();
  for (const study of list.studies) Object.assign(study, changes[study.study] ?? {});
  return list;
}







// -----------------------------------------------------------
// studiesOnly
// -----------------------------------------------------------
//
// The fixture's study list cut down to the named studies.
//
// Used by:
//   - the strip and area tests
// -----------------------------------------------------------

function studiesOnly(...names) {
  const list = edges.edgesList();
  list.studies = list.studies.filter((study) => names.includes(study.study));
  return list;
}







// -----------------------------------------------------------
// strip
// -----------------------------------------------------------
//
// The burgundy header of the area, with the published count
// and "All edges".
//
// Used by:
//   - the strip tests
// -----------------------------------------------------------

const strip = () => screen.getByRole('heading', { level: 2, name: 'Edges' }).closest('header');







// -----------------------------------------------------------
// area
// -----------------------------------------------------------
//
// One research area's card, a link: the cards follow the
// findings, whose links share the areas' paths, so the last
// link to the area's page is its card.
//
// Used by:
//   - the area tests
// -----------------------------------------------------------

const area = (title) => screen.getAllByRole('link')
  .filter((link) => link.getAttribute('href') === AREAS.find(([name]) => name === title)[1] && link.textContent.startsWith(title))
  .at(-1);







// -----------------------------------------------------------
// findingLinks
// -----------------------------------------------------------
//
// The links of the newest findings, in their order.
//
// Used by:
//   - the findings tests
// -----------------------------------------------------------

const findingLinks = () => within(screen.getByText('Latest findings').closest('div').parentElement).getAllByRole('link');







// -----------------------------------------------------------
// The strip
// -----------------------------------------------------------
//
// The burgundy header: how many of the five areas are out,
// and the way to the edges home.
// -----------------------------------------------------------

describe('EdgesSummary — the strip', () => {

  it('says how many of the five areas are published', () => {
    renderPage(<EdgesSummary edges={edges.edgesList()} signals={f.signals()} />);
    expect(within(strip()).getByText('Research-backed market inefficiencies and signals · 5 of 5 published')).toBeInTheDocument();
  });


  it('counts only the studies of the five areas — a supporting study is no area of its own', () => {
    renderPage(<EdgesSummary edges={studiesOnly('calibration', 'updown_identify')} signals={f.signals()} />);
    expect(within(strip()).getByText(/· 1 of 5 published$/)).toBeInTheDocument();
  });


  it('counts none before the research is loaded', () => {
    renderPage(<EdgesSummary edges={{ studies: [] }} signals={f.signals()} />);
    expect(within(strip()).getByText(/· 0 of 5 published$/)).toBeInTheDocument();
  });


  it('leads to the edges home with "All edges"', () => {
    renderPage(<EdgesSummary edges={edges.edgesList()} signals={f.signals()} />);
    expect(within(strip()).getByRole('link', { name: 'All edges' })).toHaveAttribute('href', '/edges');
  });
});







// -----------------------------------------------------------
// The research areas
// -----------------------------------------------------------
//
// One card per area, published with its day or still
// running.
// -----------------------------------------------------------

describe('EdgesSummary — the research areas', () => {

  it('shows one card per area, in order, each linking to its page', () => {
    renderPage(<EdgesSummary edges={edges.edgesList()} signals={f.signals()} />);
    for (const [title, path] of AREAS) {
      expect(area(title), title).toHaveAttribute('href', path);
    }
    const cards = AREAS.map(([title]) => area(title));
    for (let i = 1; i < cards.length; i += 1) {
      expect(cards[i - 1].compareDocumentPosition(cards[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });


  it('marks a published area with its publication day', () => {
    renderPage(<EdgesSummary edges={edges.edgesList()} signals={f.signals()} />);
    for (const [title] of AREAS) expect(area(title), title).toHaveTextContent(`${title}Published 2026-10-24`);
  });


  it('says the research is still running for an area whose study is not out', () => {
    renderPage(<EdgesSummary edges={studiesOnly('calibration', 'skill')} signals={f.signals()} />);
    expect(area('Calibration and biases')).toHaveTextContent('Published 2026-10-24');
    expect(area('Smart money')).toHaveTextContent('Published 2026-10-24');
    for (const title of ['Crypto Up/Down', 'Signals', 'Trader taxonomy']) {
      expect(area(title), title).toHaveTextContent(`${title}Study in progress`);
    }
  });


  it('dates a publication by the viewer\'s calendar day', () => {
    // 22:30 UTC on 2026-10-25 is already the 26th in Vilnius
    renderPage(<EdgesSummary edges={studiesWith({ traders: { loaded_at: '2026-10-25T22:30:00Z' } })} signals={f.signals()} />);
    expect(area('Trader taxonomy')).toHaveTextContent('Published 2026-10-26');
  });
});







// -----------------------------------------------------------
// The newest findings
// -----------------------------------------------------------
//
// The headline block: the note while nothing is out, the
// bold leads of the newest studies, the scanner's state.
// -----------------------------------------------------------

describe('EdgesSummary — the newest findings', () => {

  it('says the results are still being prepared while no study has a finding to show', () => {
    renderPage(<EdgesSummary edges={edges.edgesList()} signals={f.signals()} />);
    expect(screen.getByText('The research results are still being prepared')).toBeInTheDocument();
    expect(screen.getByText(/^Once the studies are published, their key findings show up here/)).toBeInTheDocument();
    expect(screen.queryByText('Latest findings')).toBeNull();
  });


  it('shows the same note before the research is loaded at all', () => {
    renderPage(<EdgesSummary edges={null} signals={null} />);
    expect(screen.getByText('The research results are still being prepared')).toBeInTheDocument();
    expect(within(strip()).getByText(/· 0 of 5 published$/)).toBeInTheDocument();
  });


  it('lists the bold leads of the newest studies — two per study, newest study first, four at most', () => {
    renderPage(<EdgesSummary edges={PUBLISHED} signals={f.signals()} />);
    expect(screen.getByText('Latest findings')).toBeInTheDocument();
    expect(findingLinks().map((link) => [link.firstChild.textContent, link.lastChild.textContent])).toEqual([
      ['Smart money', 'Skill persists, but only weakly.'],
      ['Smart money', 'The top wallets keep their edge for months.'],
      ['Calibration and biases', 'To first order the price is a calibrated probability.'],
      ['Calibration and biases', 'The favorite–longshot bias is real but small.'],
    ]);
  });


  it('links every finding to its area\'s page, with no language marker or note — the page is English throughout', () => {
    renderPage(<EdgesSummary edges={PUBLISHED} signals={f.signals()} />);
    const links = findingLinks();
    expect(links.map((link) => link.getAttribute('href'))).toEqual(['/edges/smart-money', '/edges/smart-money', '/edges/calibration', '/edges/calibration']);
    for (const link of links) expect(link.lastChild).not.toHaveAttribute('lang');
    expect(screen.getByText('Latest findings')).toHaveTextContent(/^Latest findings$/);
  });


  it('leaves out topic leads under four words, nested bullets and leads without bold', () => {
    renderPage(<EdgesSummary edges={PUBLISHED} signals={f.signals()} />);
    expect(screen.queryByText(/^Universe/)).toBeNull();
    expect(screen.queryByText(/nested detail/)).toBeNull();
    expect(screen.queryByText(/^Verdict/)).toBeNull();
  });


  it('shows the third study\'s findings once the newer ones leave room', () => {
    renderPage(<EdgesSummary edges={studiesWith({ signals: { summary_md: SIGNALS_SUMMARY, loaded_at: f.at(-60) } })} signals={f.signals()} />);
    expect(findingLinks().map((link) => link.lastChild.textContent)).toEqual([
      'Flow adds information beyond the price, a little.',
      'The gain lives in stale markets.',
    ]);
  });


  it('says the smart-money scanner is ready when /signals answers ready', () => {
    renderPage(<EdgesSummary edges={PUBLISHED} signals={f.signals()} />);
    const scanner = screen.getByText('Smart-money scanner');
    expect(within(scanner).getByText('Ready')).toBeInTheDocument();
  });


  it('says the scanner is not ready yet while /signals answers ready: false', () => {
    renderPage(<EdgesSummary edges={PUBLISHED} signals={{ ...f.signals(), ready: false, markets: [] }} />);
    expect(within(screen.getByText('Smart-money scanner')).getByText('Not ready yet')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// On the page
// -----------------------------------------------------------
//
// The area on the overview, fed by the API's two reads.
// -----------------------------------------------------------

describe('EdgesSummary — on the overview', () => {

  it('reads the study list and the scanner of the API', async () => {
    given.json('get', '/edges', PUBLISHED);
    renderPage(<Overview authData={f.me()} />, { route: '/', path: '/' });
    expect(await screen.findByText('Skill persists, but only weakly.')).toBeInTheDocument();
    // the analytics aggregates tile reads "Ready" as well, so
    // the scanner's chip is looked for in the edges area
    expect(await within(strip().closest('section')).findByText('Ready')).toBeInTheDocument();
    expect(within(strip()).getByText(/· 5 of 5 published$/)).toBeInTheDocument();
  });
});
