// -----------------------------------------------------------
//  [*] Tests — Overview: the history backfill panel
//  (BackfillProgress)
//
//  "History backfill", the V2-era rebuild per chain stream:
//  the panel's title and subtitle, one block per stream
//  (fills, then market discovery) with what it carries, the
//  segment ledger (Pending / Running / Done / Errors — a
//  non-zero error count in red), the meter as a named
//  progressbar (one decimal, two under 10%), blocks done of
//  total and the rows written, and the right-hand line —
//  "Backfill complete" once done, otherwise the measured
//  speed: "Measuring the speed…" until a full
//  minute of observation with progress lies behind the first
//  sample, then blocks per second and the time left, the
//  measurement restarting with every visit; a stream missing
//  from the document (the down one) shows an empty meter and
//  claims no measurement; the note at the bottom says what an
//  unfinished backfill means. The panel is driven on its own
//  with documents the test writes, the clock frozen and moved
//  by hand, and once on the page from /health.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { given } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import { section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import Overview from '@/systemPages/AdminPages/Overview/Overview';
import BackfillProgress from '@/systemPages/AdminPages/Overview/BackfillProgress/BackfillProgress';


// The fills backfill a quarter of the way through
const QUARTER = { blocks_done: 2106061, blocks_total: 8424242, percent: 25.0, rows_written: 199740212, segments: { pending: 120, running: 8, done: 40, error: 1 } };







// -----------------------------------------------------------
// healthWithFills
// -----------------------------------------------------------
//
// A copy of the healthy document with a fills backfill of
// the test's own.
//
// Used by:
//   - the in-progress tests and the page-level test
// -----------------------------------------------------------

function healthWithFills(backfill) {
  const body = f.health();
  body.streams.fills.backfill = { ...body.streams.fills.backfill, ...backfill };
  return body;
}







// -----------------------------------------------------------
// panel
// -----------------------------------------------------------
//
// The "History backfill" section.
//
// Used by:
//   - the helpers below, the panel tests
// -----------------------------------------------------------

const panel = () => section('History backfill');







// -----------------------------------------------------------
// streamBlock
// -----------------------------------------------------------
//
// One stream's block of the panel, found by its name: the
// name sits in the block's header row, two levels down.
//
// Used by:
//   - segmentsOf, lineOf (below), the order tests
// -----------------------------------------------------------

const streamBlock = (name) => within(panel()).getByText(name, { exact: true }).parentElement.parentElement.parentElement;







// -----------------------------------------------------------
// meterOf
// -----------------------------------------------------------
//
// A stream's progress bar, by its accessible name.
//
// Used by:
//   - the finished, in-progress and empty tests
// -----------------------------------------------------------

const meterOf = (name) => within(panel()).getByRole('progressbar', { name: `${name}: backfill progress` });







// -----------------------------------------------------------
// segmentsOf
// -----------------------------------------------------------
//
// A stream's four ledger counters as text, in ledger order.
//
// Used by:
//   - the ledger tests
// -----------------------------------------------------------

const segmentsOf = (name) => [...streamBlock(name).firstElementChild.children[1].children].map((chip) => chip.textContent);







// -----------------------------------------------------------
// lineOf
// -----------------------------------------------------------
//
// The line under a stream's meter: the counts on the left,
// the speed or "Backfill complete" on the right.
//
// Used by:
//   - the finished, speed and empty tests
// -----------------------------------------------------------

const lineOf = (name) => [...streamBlock(name).lastElementChild.children].map((part) => part.textContent);







// -----------------------------------------------------------
// The panel
// -----------------------------------------------------------
//
// The panel's title and note, and the two stream blocks in
// their order.
// -----------------------------------------------------------

describe('BackfillProgress — the panel', () => {

  it('names the rebuild and its era, and explains what an unfinished one means', () => {
    renderPage(<BackfillProgress health={f.health()} />);
    expect(within(panel()).getByText('Rebuilding the V2 era (since 2026-04-28) from the Polygon chain')).toBeInTheDocument();
    expect(within(panel()).getByText(/^While the backfill runs, the V2-era fills and the statistics built on them are incomplete/)).toHaveTextContent(
      'While the backfill runs, the V2-era fills and the statistics built on them are incomplete, and fill compression is paused on purpose. Market discovery goes first — the fills never get ahead of the known markets.',
    );
  });


  it('shows one block per stream — the fills first, then the market discovery — with what each carries', () => {
    renderPage(<BackfillProgress health={f.health()} />);
    const fills = streamBlock('Fills');
    const discovery = streamBlock('Market discovery');
    expect(within(fills).getByText('OrderFilled events from the Polymarket exchange contracts')).toBeInTheDocument();
    expect(within(discovery).getByText('New markets, questions and resolutions from the chain')).toBeInTheDocument();
    expect(fills.compareDocumentPosition(discovery) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});







// -----------------------------------------------------------
// A finished backfill
// -----------------------------------------------------------
//
// The fixture's complete rebuild: done lines, full meters,
// the ledger.
// -----------------------------------------------------------

describe('BackfillProgress — finished', () => {

  it('reads "Backfill complete" with every block done and the rows written', () => {
    renderPage(<BackfillProgress health={f.health()} />);
    expect(lineOf('Fills')).toEqual(['8,424,242 / 8,424,242 blocks · 798.8M rows', 'Backfill complete']);
    expect(lineOf('Market discovery')).toEqual(['9,202,842 / 9,202,842 blocks · 14.9M rows', 'Backfill complete']);
  });


  it('fills both meters to 100.0%', () => {
    renderPage(<BackfillProgress health={f.health()} />);
    for (const name of ['Fills', 'Market discovery']) {
      expect(meterOf(name)).toHaveAttribute('aria-valuenow', '100');
      expect(meterOf(name).parentElement).toHaveTextContent('100.0%');
    }
  });


  it('counts the ledger\'s segments by status, in ledger order', () => {
    renderPage(<BackfillProgress health={f.health()} />);
    expect(segmentsOf('Fills')).toEqual(['Pending 0', 'Running 0', 'Done 169', 'Errors 0']);
    expect(segmentsOf('Market discovery')).toEqual(['Pending 0', 'Running 0', 'Done 185', 'Errors 0']);
  });
});







// -----------------------------------------------------------
// A backfill in progress
// -----------------------------------------------------------
//
// Partial progress, the red error counter, the decimals of a
// small percentage, and the speed measured over the visit.
// -----------------------------------------------------------

describe('BackfillProgress — in progress', () => {

  it('shows how far the fills are, the rows so far and the ledger', () => {
    renderPage(<BackfillProgress health={healthWithFills(QUARTER)} />);
    expect(meterOf('Fills')).toHaveAttribute('aria-valuenow', '25');
    expect(meterOf('Fills').parentElement).toHaveTextContent('25.0%');
    expect(lineOf('Fills')[0]).toBe('2,106,061 / 8,424,242 blocks · 199.7M rows');
    expect(segmentsOf('Fills')).toEqual(['Pending 120', 'Running 8', 'Done 40', 'Errors 1']);
  });


  it('turns a non-zero error count red, and only that counter', () => {
    renderPage(<BackfillProgress health={healthWithFills(QUARTER)} />);
    const chips = [...streamBlock('Fills').firstElementChild.children[1].children];
    expect(chips[3]).toHaveClass('text-bad-ink');
    for (const chip of chips.slice(0, 3)) expect(chip).not.toHaveClass('text-bad-ink');
    expect([...streamBlock('Market discovery').firstElementChild.children[1].children][3]).not.toHaveClass('text-bad-ink');
  });


  it('prints two decimals under 10% — the first steps of a fresh backfill still move the number', () => {
    renderPage(<BackfillProgress health={healthWithFills({ blocks_done: 358030, percent: 4.25 })} />);
    expect(meterOf('Fills').parentElement).toHaveTextContent('4.25%');
  });


  it('says the speed is still being measured right after the page opened', () => {
    freezeClock();
    renderPage(<BackfillProgress health={healthWithFills(QUARTER)} />);
    expect(lineOf('Fills')[1]).toBe('Measuring the speed…');
  });


  it('waits for a full minute of observation before it shows a speed', () => {
    freezeClock();
    const { rerender } = renderPage(<BackfillProgress health={healthWithFills(QUARTER)} />);
    vi.setSystemTime(f.FIXTURE_NOW + 59 * 1000);
    rerender(<BackfillProgress health={healthWithFills({ ...QUARTER, blocks_done: QUARTER.blocks_done + 5900 })} />);
    expect(lineOf('Fills')[1]).toBe('Measuring the speed…');
  });


  it('then shows the measured blocks per second and the time left at that pace', () => {
    freezeClock();
    const { rerender } = renderPage(<BackfillProgress health={healthWithFills(QUARTER)} />);
    vi.setSystemTime(f.FIXTURE_NOW + 60 * 1000);
    rerender(<BackfillProgress health={healthWithFills({ ...QUARTER, blocks_done: QUARTER.blocks_done + 6000, percent: 25.07 })} />);
    // 6,000 blocks in 60 s; 6,312,181 blocks left at 100 a second
    expect(lineOf('Fills')[1]).toBe('100 blocks/s · ~17 h left');
  });


  it('averages over the whole visit — the first sample stays the baseline', () => {
    freezeClock();
    const { rerender } = renderPage(<BackfillProgress health={healthWithFills(QUARTER)} />);
    vi.setSystemTime(f.FIXTURE_NOW + 60 * 1000);
    rerender(<BackfillProgress health={healthWithFills({ ...QUARTER, blocks_done: QUARTER.blocks_done + 6000 })} />);
    vi.setSystemTime(f.FIXTURE_NOW + 600 * 1000);
    rerender(<BackfillProgress health={healthWithFills({ ...QUARTER, blocks_done: QUARTER.blocks_done + 15000 })} />);
    // 15,000 blocks over the 600 s since the first sample — 25 a second, 6,303,181 left
    expect(lineOf('Fills')[1]).toBe('25 blocks/s · ~2 d left');
  });


  it('keeps measuring while nothing moved — a stalled backfill shows no speed', () => {
    freezeClock();
    const { rerender } = renderPage(<BackfillProgress health={healthWithFills(QUARTER)} />);
    vi.setSystemTime(f.FIXTURE_NOW + 300 * 1000);
    rerender(<BackfillProgress health={healthWithFills(QUARTER)} />);
    expect(lineOf('Fills')[1]).toBe('Measuring the speed…');
  });


  it('starts measuring afresh when the page is opened again', () => {
    freezeClock();
    const first = renderPage(<BackfillProgress health={healthWithFills(QUARTER)} />);
    vi.setSystemTime(f.FIXTURE_NOW + 60 * 1000);
    first.unmount();
    renderPage(<BackfillProgress health={healthWithFills({ ...QUARTER, blocks_done: QUARTER.blocks_done + 6000 })} />);
    expect(lineOf('Fills')[1]).toBe('Measuring the speed…');
  });


  it('measures each stream on its own', () => {
    freezeClock();
    const discovering = (done) => {
      const body = healthWithFills(QUARTER);
      body.streams.discovery.backfill = { ...body.streams.discovery.backfill, blocks_done: done, percent: (done / 9202842) * 100 };
      return body;
    };
    const { rerender } = renderPage(<BackfillProgress health={discovering(4601421)} />);
    vi.setSystemTime(f.FIXTURE_NOW + 120 * 1000);
    rerender(<BackfillProgress health={discovering(4601421 + 24000)} />);
    // the fills did not move; discovery did 24,000 blocks in 120 s
    expect(lineOf('Fills')[1]).toBe('Measuring the speed…');
    expect(lineOf('Market discovery')[1]).toBe('200 blocks/s · ~6 h left');
  });
});







// -----------------------------------------------------------
// Streams the document does not carry
// -----------------------------------------------------------
//
// The down document and the empty start: empty meters,
// dashes and no speed line.
// -----------------------------------------------------------

describe('BackfillProgress — a document without streams', () => {

  it('shows an empty meter and dashes for each stream of the down document', () => {
    renderPage(<BackfillProgress health={f.healthDown()} />);
    for (const name of ['Fills', 'Market discovery']) {
      expect(meterOf(name)).not.toHaveAttribute('aria-valuenow');
      expect(meterOf(name).parentElement).toHaveTextContent('—');
      expect(lineOf(name)[0]).toBe('—');
      expect(segmentsOf(name)).toEqual(['Pending 0', 'Running 0', 'Done 0', 'Errors 0']);
    }
  });


  it('claims no measurement for a stream it knows nothing about', () => {
    renderPage(<BackfillProgress health={f.healthDown()} />);
    expect(lineOf('Fills')[1]).not.toBe('Measuring the speed…');
  });


  it('draws the same empty panel before the first document (null)', () => {
    renderPage(<BackfillProgress health={null} />);
    expect(meterOf('Fills')).not.toHaveAttribute('aria-valuenow');
    expect(lineOf('Market discovery')[0]).toBe('—');
  });
});







// -----------------------------------------------------------
// On the page
// -----------------------------------------------------------
//
// The panel on the overview, fed by /health.
// -----------------------------------------------------------

describe('BackfillProgress — on the overview', () => {

  it('reads the backfill of /health', async () => {
    given.json('get', '/health', healthWithFills(QUARTER));
    renderPage(<Overview authData={f.me()} />, { route: '/', path: '/' });
    expect(await screen.findByText('2,106,061 / 8,424,242 blocks · 199.7M rows')).toBeInTheDocument();
    expect(meterOf('Fills')).toHaveAttribute('aria-valuenow', '25');
    expect(lineOf('Market discovery')[1]).toBe('Backfill complete');
  });
});
