// -----------------------------------------------------------
//  [*] Tests — EdgesHome (/edges, "Edges")
//
//  The research hub against the backend double's study list
//  (GET /edges): the heading with how many of the five
//  research areas are published ("Studies published: n of 5",
//  only once the list is in), one link card per area in the
//  order of EDGE_SECTIONS — a published study's card with its
//  load date (Europe/Vilnius), its count of result tables and
//  up to three headline findings, "See the results"; an
//  unpublished area's with "Study in progress", what its page
//  will hold and "Open" — skeletons in place of the chips
//  while the list loads; the supporting studies panel for
//  published studies no area owns (a known methods study
//  under the name SUPPORTING_STUDIES gives it and a link to
//  where its page shows it, an unknown one under its own
//  title and key, unlinked; no panel when there are none);
//  the red error with a retry that recovers; the tab title;
//  and the backend contract matrix of GET /edges.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { renderApp } from '../../support/app';
import { given } from '../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { edgesList } from '../../support/backend/edges';
import { at } from '../../support/backend/fixtures';
import { EDGE_SECTIONS } from '@/utils/constants';
import EdgesHome from '@/systemPages/AdminPages/Edges/EdgesHome/EdgesHome';


// A study summary that leads with numbered findings, one of
// them a topic rather than a finding, and nested details
const HEADLINED = [
  '1. **To first order the price is a calibrated probability.** ECE about 1 pp.',
  '   - **Details under a finding are not headlines.** None.',
  '2. **Universe.** Every resolved market.',
  '3. **A mild favorite–longshot bias exists.** About 1–2 pp.',
  '4. **No rule survives realistic costs out of sample.** Not one.',
  '5. **A fourth finding the card leaves out.** Ever.',
].join('\n');

// A published study no research area or SUPPORTING_STUDIES
// entry knows
const UNKNOWN_STUDY = {
  study: 'favorites_v2',
  title: 'favorites_v2 — do late favorites pay after the V2 fees?',
  summary_md: '- **Late favorites stop paying after fees.** Barely.',
  results: 7,
  loaded_at: at(-5 * 86400),
};







// -----------------------------------------------------------
// renderHome
// -----------------------------------------------------------
//
// The hub on its route, as the guard renders it.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderHome() {
  return renderPage(<EdgesHome />, { route: '/edges' });
}







// -----------------------------------------------------------
// areaCard
// -----------------------------------------------------------
//
// The card of a research area: the link around its title in
// the page's main column (the sidebar links the same titles).
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function areaCard(title) {
  return within(screen.getByRole('main')).getByRole('heading', { level: 2, name: title }).closest('a');
}







// -----------------------------------------------------------
// listWith
// -----------------------------------------------------------
//
// The double's study list with only the named studies, each
// changed by `changes[study]` when the test gives that.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function listWith(studies, changes = {}) {
  const list = edgesList();
  return { studies: list.studies.filter((s) => studies.includes(s.study)).map((s) => ({ ...s, ...changes[s.study] })) };
}







// -----------------------------------------------------------
// The heading
// -----------------------------------------------------------

describe('EdgesHome — the heading', () => {

  it('names the section and what it is about', async () => {
    renderHome();

    expect(screen.getByRole('heading', { level: 1, name: 'Edges' })).toBeInTheDocument();
    expect(screen.getByText('Research-backed, reproducible inefficiencies in Polymarket prices and traders')).toBeInTheDocument();
    await screen.findByText(/^Studies published/);
  });


  it('counts the published research areas out of five — a supporting study is no area', async () => {
    renderHome();

    expect(await screen.findByText('Studies published: 5 of 5')).toBeInTheDocument();
  });


  it.each([
    [['calibration', 'updown_identify'], 'Studies published: 1 of 5'],
    [['skill', 'signals', 'traders'], 'Studies published: 3 of 5'],
    [[], 'Studies published: 0 of 5'],
  ])('counts %j as "%s"', async (studies, text) => {
    given.json('get', '/edges', listWith(studies));
    renderHome();

    expect(await screen.findByText(text)).toBeInTheDocument();
  });


  it('shows no count until the list is in', async () => {
    given.hang('get', '/edges');
    renderHome();

    await settle(100);
    expect(screen.queryByText(/^Studies published/)).toBeNull();
  });


  it('titles the browser tab "Edges" in the real App', async () => {
    renderApp({ route: '/edges' });

    await waitFor(() => expect(document.title).toBe('Edges · Polyscanner'));
    expect(await screen.findByText('Studies published: 5 of 5')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The research area cards
// -----------------------------------------------------------

describe('EdgesHome — the research area cards', () => {

  it('shows one card per research area, in the order of the sections, each linked to its page', async () => {
    renderHome();
    await screen.findByText('Studies published: 5 of 5');

    const titles = within(screen.getByRole('main')).getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent);
    expect(titles.slice(0, 5)).toEqual(EDGE_SECTIONS.map((section) => section.title));
    for (const section of EDGE_SECTIONS) {
      expect(areaCard(section.title)).toHaveAttribute('href', section.path);
      expect(areaCard(section.title)).toHaveTextContent(section.summary);
    }
  });


  it('shows a published study\'s load date, its count of tables and the way to its results', async () => {
    renderHome();
    await screen.findByText('Studies published: 5 of 5');

    const calibration = edgesList().studies.find((study) => study.study === 'calibration');
    const card = areaCard('Calibration and biases');
    expect(within(card).getByText('Published 2026-10-24')).toBeInTheDocument();
    expect(within(card).getByText(`Key findings · ${calibration.results} result tables`)).toBeInTheDocument();
    expect(within(card).getByText('See the results')).toBeInTheDocument();
    expect(within(card).queryByText('Study in progress')).toBeNull();
    expect(within(card).queryByText('Open')).toBeNull();
  });


  it('counts the tables of each published study as its list reports them', async () => {
    given.json('get', '/edges', listWith(['calibration', 'traders'], { calibration: { results: 1234 }, traders: { results: 0 } }));
    renderHome();
    await screen.findByText('Studies published: 2 of 5');

    expect(within(areaCard('Calibration and biases')).getByText('Key findings · 1,234 result tables')).toBeInTheDocument();
    expect(within(areaCard('Trader taxonomy')).getByText('Key findings · 0 result tables')).toBeInTheDocument();
  });


  it('lists up to three headline findings of a published study, as the study words them', async () => {
    given.json('get', '/edges', listWith(['calibration'], { calibration: { summary_md: HEADLINED } }));
    renderHome();
    await screen.findByText('Studies published: 1 of 5');

    const findings = within(areaCard('Calibration and biases')).getAllByRole('listitem');
    expect(findings.map((item) => item.textContent)).toEqual([
      'To first order the price is a calibrated probability.',
      'A mild favorite–longshot bias exists.',
      'No rule survives realistic costs out of sample.',
    ]);
  });


  it('lists no findings for a summary without bold leads', async () => {
    renderHome();
    await screen.findByText('Studies published: 5 of 5');

    expect(within(areaCard('Smart money')).queryAllByRole('listitem')).toHaveLength(0);
  });


  it('shows an unpublished area as "Study in progress" with what its page will hold, to be opened', async () => {
    given.json('get', '/edges', listWith(['calibration']));
    renderHome();
    await screen.findByText('Studies published: 1 of 5');

    for (const section of EDGE_SECTIONS.filter((s) => s.key !== 'calibration')) {
      const card = areaCard(section.title);
      expect(within(card).getByText('Study in progress')).toBeInTheDocument();
      expect(within(card).getAllByRole('listitem').map((item) => item.textContent)).toEqual(section.planned);
      expect(within(card).getByText('Open')).toBeInTheDocument();
      expect(within(card).queryByText(/^Key findings/)).toBeNull();
      expect(card).toHaveAttribute('href', section.path);
    }
  });


  it('draws skeletons in place of the chips while the list loads, the cards already linked', async () => {
    given.hang('get', '/edges');
    renderHome();

    await settle(100);
    // MUI's Skeleton has no role and no text — its class is the only handle
    expect(areaCard('Signals').querySelector('.MuiSkeleton-root')).not.toBeNull();
    expect(within(areaCard('Signals')).getByText('Open')).toBeInTheDocument();
    expect(screen.queryByText('Study in progress')).toBeNull();
    expect(screen.queryByText(/^(Published|Studies published)/)).toBeNull();
    expect(areaCard('Signals')).toHaveAttribute('href', '/edges/signals');
  });
});







// -----------------------------------------------------------
// The supporting studies
// -----------------------------------------------------------

describe('EdgesHome — the supporting studies', () => {

  it('lists a known methods study by the name SUPPORTING_STUDIES gives it, linked to where its page shows it', async () => {
    renderHome();

    const panel = (await screen.findByRole('heading', { level: 2, name: 'Supporting studies' })).closest('section');
    expect(within(panel).getByText('The methods the edges pages rely on')).toBeInTheDocument();
    expect(within(panel).getByText('How chain Up/Down markets are identified')).toBeInTheDocument();
    expect(within(panel).getByText('The asset and window from the creating account and the block time — the method the crypto Up/Down page relies on. · published 2026-10-24')).toBeInTheDocument();
    expect(within(panel).getByRole('link', { name: 'Crypto Up/Down › Identification' })).toHaveAttribute('href', '/edges/crypto-updown#identification');
  });


  it('lists a study nobody knows under its own title and key, without a link', async () => {
    given.json('get', '/edges', { studies: [...listWith(['calibration']).studies, UNKNOWN_STUDY] });
    renderHome();
    await screen.findByText('Studies published: 1 of 5');

    const panel = screen.getByRole('heading', { level: 2, name: 'Supporting studies' }).closest('section');
    expect(within(panel).getByText(UNKNOWN_STUDY.title)).toBeInTheDocument();
    expect(within(panel).getByText('favorites_v2 · published 2026-10-21')).toBeInTheDocument();
    expect(within(panel).queryByRole('link')).toBeNull();
  });


  it('draws no panel when every published study has a research area', async () => {
    given.json('get', '/edges', listWith(['calibration', 'skill', 'traders']));
    renderHome();
    await screen.findByText('Studies published: 3 of 5');

    expect(screen.queryByRole('heading', { name: 'Supporting studies' })).toBeNull();
  });
});







// -----------------------------------------------------------
// A failed list
// -----------------------------------------------------------

describe('EdgesHome — a failed list', () => {

  it('shows the red error with the backend\'s sentence, the cards still there to open', async () => {
    given.error('get', '/edges', 'internal server error', 500);
    renderHome();

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(screen.queryByText(/^Studies published/)).toBeNull();
    expect(areaCard('Calibration and biases')).toHaveAttribute('href', '/edges/calibration');
    expect(within(areaCard('Calibration and biases')).getByText('Open')).toBeInTheDocument();
  });


  it('asks again on "Try again" and shows the list once it answers', async () => {
    given.sequence('get', '/edges', [{ error: true }, { body: edgesList() }]);
    const { user } = renderHome();

    await expectQueryError({ summary: SAYS.network, detail: null });
    await user.click(screen.getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText('Studies published: 5 of 5')).toBeInTheDocument();
    expect(screen.queryByText(SAYS.network)).toBeNull();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The study list under every answer it can get: a failure is
// the red QueryError above the cards, the loading state the
// chips' skeletons, the data the count in the heading.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges',
  fixture: edgesList(),
  route: '/edges',
  render: () => renderHome(),
  chrome: () => screen.getByRole('heading', { level: 1, name: 'Edges' }),
  loaded: async () => { expect(await screen.findByText('Studies published: 5 of 5')).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  // MUI's Skeleton has no role and no text — its class is the only handle
  loading: () => document.querySelector('.MuiSkeleton-root'),
});
