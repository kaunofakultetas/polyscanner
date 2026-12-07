// -----------------------------------------------------------
//  [*] Tests — EdgePage: the frame of every research page
//
//  The shared frame of the /edges/* pages: the breadcrumb back
//  to "Edges", the heading of the page's research area
//  (title, summary, the browser tab's title) and a body that
//  follows the study's state — a spinner while it loads; the
//  "not published yet" notice with the page's tiles as "—"
//  and its placeholder cards while the API answers 404 (the
//  "Study in progress" chip in the heading); the red error
//  with a retry; and once published the page's own sections,
//  or — for a study whose page has no charts yet — the
//  generic view: a note, every result table and the report.
//  A published study gets the "Published <date>" chip and
//  the "Study report" button, which scrolls to the report
//  without touching the URL. A link with a hash scrolls to its
//  section once the study is ready and the section has
//  rendered, gives up after six seconds, and never scrolls a
//  page still waiting for its study. The same frame driven by
//  useStudy against the backend double: a 404 is the
//  placeholder, a failure the error whose retry recovers, a
//  study the generic view.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import { useEffect, useState } from 'react';
import InsightsOutlinedIcon from '@mui/icons-material/InsightsOutlined';
import { renderPage } from '../../support/render';
import { given } from '../../support/backend/server';
import { settle, SAYS } from '../../support/backend/contract';
import { studyDoc } from '../../support/backend/edges';
import { EDGE_SECTIONS } from '@/utils/constants';
import useStudy from '@/hooks/useStudy';
import EdgePage from '@/systemPages/AdminPages/Edges/EdgePage/EdgePage';


// The tiles a page shows while its study is unpublished — one
// with its own sub line and value, one with neither
const TILES = [
  { label: 'Archetypes', icon: InsightsOutlinedIcon, sub: 'Kinds of trader' },
  { label: 'Most profitable archetype', icon: InsightsOutlinedIcon },
  { label: 'Known already', icon: InsightsOutlinedIcon, value: '10', sub: 'From the production rules' },
];

// The notice of an unpublished study (one sentence across a
// line break in the source)
const PENDING = 'This page\'s study is still running. The layout is final — the charts and tables fill in once the study is published to the edges API.';

// The note of a study shown without its own charts
const GENERIC = 'The study is published. While this page\'s charts are being prepared, its result tables and the full report are below.';

// An axios failure as the hooks hand it on: a 500 carrying
// the API's sentence
const FAILURE = { message: 'Request failed with status code 500', response: { status: 500, data: { error: 'internal server error' } } };

// The research area these tests frame
const TRADERS = EDGE_SECTIONS.find((section) => section.key === 'traders');







// -----------------------------------------------------------
// studyIn
// -----------------------------------------------------------
//
// A useStudy result in the given state: the traders study's
// document when ready, the failure when an error, and a retry
// the test can watch.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function studyIn(state) {
  return {
    state,
    doc: state === 'ready' ? studyDoc('traders') : null,
    error: state === 'error' ? FAILURE : null,
    refetch: vi.fn(),
  };
}







// -----------------------------------------------------------
// renderFrame
// -----------------------------------------------------------
//
// The frame of the traders page in a given study state, with
// the props the test adds, at a route (/edges/traders unless
// the test names one with a hash).
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function renderFrame({ state = 'ready', route = '/edges/traders', ...props } = {}) {
  const study = studyIn(state);
  return { ...renderPage(<EdgePage sectionKey="traders" study={study} {...props} />, { route }), study };
}







// -----------------------------------------------------------
// Later
// -----------------------------------------------------------
//
// A section that renders `after` milliseconds late — the way
// a page's sections appear once their tables have loaded.
//
// Used by:
//   - the hash tests (below)
// -----------------------------------------------------------

function Later({ id, after }) {

  const [shown, setShown] = useState(false);


  useEffect(() => {
    const timer = setTimeout(() => setShown(true), after);
    return () => clearTimeout(timer);
  }, [after]);


  return shown ? <header id={id}>A section that comes later</header> : null;
}







// -----------------------------------------------------------
// StudyFrame
// -----------------------------------------------------------
//
// A page whose study has no bespoke charts — the frame fed by
// the real useStudy, as every research page feeds it.
//
// Used by:
//   - the useStudy tests (below)
// -----------------------------------------------------------

function StudyFrame() {
  const study = useStudy('traders');
  return <EdgePage sectionKey="traders" study={study} tiles={TILES} placeholder={<p>A chart to come</p>} />;
}







// -----------------------------------------------------------
// The heading
// -----------------------------------------------------------

describe('EdgePage — the heading', () => {

  it.each(EDGE_SECTIONS.map((section) => [section.key, section]))('heads the %s page with its research area\'s title and summary', (key, section) => {
    renderPage(<EdgePage sectionKey={key} study={{ state: 'loading' }} />, { route: section.path });

    expect(screen.getByRole('heading', { level: 1, name: section.title })).toBeInTheDocument();
    expect(screen.getByText(section.summary)).toBeInTheDocument();
  });


  it('titles the browser tab after the research area', async () => {
    renderFrame();

    await waitFor(() => expect(document.title).toBe('Trader taxonomy · Polyscanner'));
  });


  it('leads back to the edges home in the breadcrumb, the area named after it', () => {
    renderFrame();

    const crumbs = screen.getByRole('navigation', { name: 'Breadcrumb' });
    expect(within(crumbs).getByRole('link', { name: 'Edges' })).toHaveAttribute('href', '/edges');
    expect(crumbs).toHaveTextContent('Edges');
    expect(crumbs).toHaveTextContent(TRADERS.title);
  });


  it('shows when a published study was loaded (Europe/Vilnius) and the way to its report', () => {
    renderFrame();

    expect(screen.getByText('Published 2026-10-24')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Study report' })).toHaveAttribute('href', '#report');
    expect(screen.queryByText('Study in progress')).toBeNull();
  });


  it('says "Study in progress" for an unpublished study, with no report to go to', () => {
    renderFrame({ state: 'missing' });

    expect(screen.getByText('Study in progress')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Study report' })).toBeNull();
    expect(screen.queryByText(/^Published/)).toBeNull();
  });


  it.each(['loading', 'error'])('shows neither chip nor report button while the study is %s', (state) => {
    renderFrame({ state });

    expect(screen.queryByText('Study in progress')).toBeNull();
    expect(screen.queryByText(/^Published/)).toBeNull();
    expect(screen.queryByRole('link', { name: 'Study report' })).toBeNull();
  });
});







// -----------------------------------------------------------
// The body per study state
// -----------------------------------------------------------

describe('EdgePage — the body per study state', () => {

  it('shows a spinner while the study loads, and nothing of the page', () => {
    renderFrame({ state: 'loading', tiles: TILES, placeholder: <p>A chart to come</p>, children: <p>The page's sections</p> });

    expect(screen.getByText('Loading the study…')).toBeInTheDocument();
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
    expect(screen.queryByText("The page's sections")).toBeNull();
    expect(screen.queryByText('A chart to come')).toBeNull();
    expect(screen.queryByText('Archetypes')).toBeNull();
  });


  it('says an unpublished study is still running and that the layout is final', () => {
    renderFrame({ state: 'missing' });

    expect(screen.getByText(PENDING)).toBeInTheDocument();
  });


  it('lays out the page\'s tiles as "—" waiting for the study, with their own sub line or the default', () => {
    renderFrame({ state: 'missing', tiles: TILES });

    const tile = (label) => screen.getByText(label).parentElement.parentElement.parentElement;
    expect(tile('Archetypes')).toHaveTextContent(/^Archetypes—Kinds of trader$/);
    expect(tile('Most profitable archetype')).toHaveTextContent(/^Most profitable archetype—Waiting for the study's data$/);
    expect(tile('Known already')).toHaveTextContent(/^Known already10From the production rules$/);
  });


  it('shows the page\'s placeholder cards under the notice, and never its sections', () => {
    renderFrame({ state: 'missing', placeholder: <p>A chart to come</p>, children: <p>The page's sections</p> });

    expect(screen.getByText('A chart to come')).toBeInTheDocument();
    expect(screen.queryByText("The page's sections")).toBeNull();
  });


  it('draws no tile row when the page has none', () => {
    renderFrame({ state: 'missing' });

    expect(screen.queryByText('Waiting for the study\'s data')).toBeNull();
  });


  it('treats a page without a study at all as unpublished', () => {
    renderPage(<EdgePage sectionKey="traders" />, { route: '/edges/traders' });

    expect(screen.getByText(PENDING)).toBeInTheDocument();
    expect(screen.getByText('Study in progress')).toBeInTheDocument();
  });


  it('shows a failed study as the red error with the backend\'s sentence, and retries on request', async () => {
    const { study, user } = renderFrame({ state: 'error', children: <p>The page's sections</p> });

    expect(screen.getByText(SAYS.server)).toBeInTheDocument();
    expect(screen.getByText('internal server error')).toBeInTheDocument();
    expect(screen.queryByText("The page's sections")).toBeNull();

    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(study.refetch).toHaveBeenCalledTimes(1);
  });


  it('shows the page\'s own sections once the study is published', () => {
    renderFrame({ tiles: TILES, placeholder: <p>A chart to come</p>, children: <p>The page's sections</p> });

    expect(screen.getByText("The page's sections")).toBeInTheDocument();
    expect(screen.queryByText('A chart to come')).toBeNull();
    expect(screen.queryByText('Archetypes')).toBeNull();
    expect(screen.queryByText(GENERIC)).toBeNull();
  });


  it('shows a study whose page has no charts yet as its result tables and its report', async () => {
    renderFrame();

    expect(screen.getByText(GENERIC)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Result tables' })).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Table' })).toHaveTextContent('ins_longshot_fresh_stake (16)');
    expect(await screen.findByText(/^Showing 16 of 16 rows/)).toBeInTheDocument();
    expect(within(document.getElementById('report')).getByRole('heading', { level: 2, name: 'Study report' })).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The report button
// -----------------------------------------------------------

describe('EdgePage — the report button', () => {

  it('scrolls the report smoothly into view and leaves the URL as it was', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user } = renderFrame();

    await user.click(screen.getByRole('link', { name: 'Study report' }));

    expect(scroll).toHaveBeenCalledTimes(1);
    expect(scroll.mock.contexts[0]).toBe(document.getElementById('report'));
    expect(scroll).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
    expect(window.location.hash).toBe('');
  });


  it('does nothing on a page that has not drawn its report', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { user } = renderFrame({ children: <p>The page's sections</p> });

    await user.click(screen.getByRole('link', { name: 'Study report' }));

    expect(scroll).not.toHaveBeenCalled();
    expect(window.location.hash).toBe('');
  });
});







// -----------------------------------------------------------
// A link with a hash
// -----------------------------------------------------------

describe('EdgePage — a link with a hash', () => {

  it('scrolls the section the hash names into view once the study is ready', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    renderFrame({ route: '/edges/traders#insiders', children: <header id="insiders">Insiders</header> });

    await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1));
    expect(scroll.mock.contexts[0]).toBe(document.getElementById('insiders'));
    expect(scroll).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
  });


  it('waits for a section that renders late — as sections do once their tables load', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    renderFrame({ route: '/edges/traders#markouts', children: <Later id="markouts" after={700} /> });

    await settle(400);
    expect(scroll).not.toHaveBeenCalled();
    await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1));
    expect(scroll.mock.contexts[0]).toBe(document.getElementById('markouts'));
  });


  it('reads a percent-encoded hash as the section id it encodes', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    renderFrame({ route: '/edges/traders#caf%C3%A9', children: <header id="café">Café</header> });

    await waitFor(() => expect(scroll).toHaveBeenCalledTimes(1));
    expect(scroll.mock.contexts[0]).toBe(document.getElementById('café'));
  });


  it('gives up after six seconds — a section that appears later is left alone', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    const { rerender } = renderFrame({ route: '/edges/traders#insiders', children: <p>Nothing yet</p> });

    await act(async () => { await vi.advanceTimersByTimeAsync(6400); });
    rerender(<EdgePage sectionKey="traders" study={studyIn('ready')}><header id="insiders">Insiders</header></EdgePage>);
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });

    expect(document.getElementById('insiders')).not.toBeNull();
    expect(scroll).not.toHaveBeenCalled();
  });


  it('never scrolls a page still waiting for its study, even when the hash\'s target is there', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    renderFrame({ state: 'missing', route: '/edges/traders#insiders', placeholder: <header id="insiders">Insiders</header> });

    await settle(500);
    expect(document.getElementById('insiders')).not.toBeNull();
    expect(scroll).not.toHaveBeenCalled();
  });


  it('does nothing without a hash', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    renderFrame({ children: <header id="insiders">Insiders</header> });

    await settle(500);
    expect(scroll).not.toHaveBeenCalled();
  });
});







// -----------------------------------------------------------
// Driven by useStudy
// -----------------------------------------------------------

describe('EdgePage — driven by useStudy', () => {

  it('shows the placeholder while the API answers 404 "no study"', async () => {
    given.error('get', '/edges/:study', 'no study traders', 404);
    renderPage(<StudyFrame />, { route: '/edges/traders' });

    expect(await screen.findByText(PENDING)).toBeInTheDocument();
    expect(screen.getByText('Study in progress')).toBeInTheDocument();
    expect(screen.getByText('A chart to come')).toBeInTheDocument();
    expect(screen.queryByText(SAYS.notFound)).toBeNull();
    expect(screen.queryByText('no study traders')).toBeNull();
  });


  it('shows the spinner while the study is on its way', async () => {
    given.hang('get', '/edges/:study');
    renderPage(<StudyFrame />, { route: '/edges/traders' });

    await settle(100);
    expect(screen.getByText('Loading the study…')).toBeInTheDocument();
  });


  it('shows any other failure as the red error, and recovers on retry', async () => {
    given.sequence('get', '/edges/:study', [
      { status: 503, body: { error: 'the query took too long — narrow the time window or the filters' } },
      { body: studyDoc('traders') },
    ]);
    const { user } = renderPage(<StudyFrame />, { route: '/edges/traders' });

    expect(await screen.findByText(SAYS.timeout)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(GENERIC)).toBeInTheDocument();
    expect(screen.queryByText(SAYS.timeout)).toBeNull();
    expect(screen.getByText('Published 2026-10-24')).toBeInTheDocument();
  });


  it('asks for the study it frames and shows a published one in the generic view', async () => {
    const calls = given.capture('get', '/edges/:study', studyDoc('traders'));
    renderPage(<StudyFrame />, { route: '/edges/traders' });

    expect(await screen.findByText(GENERIC)).toBeInTheDocument();
    expect(calls.map((call) => call.params.study)).toEqual(['traders']);
  });
});
