// -----------------------------------------------------------
//  [*] Tests — ChartCard (the container every chart lives in)
//
//  The card on its own inside the production frame, a plain
//  element standing in for the chart (the card never looks
//  inside it):
//
//    - the card: the title as a level-2 heading (no icon),
//      the subtitle naming what is plotted, the actions, the
//      one-line takeaway above the plot, the note and the
//      footer under it, the plot's frame of the given height
//      (280 px by default), faded while a refetch runs
//    - the states the frame shows instead of the chart: the
//      spinner of a first load, the empty state, the red
//      QueryError with its retry, the aggregates still
//      bootstrapping, and the dashed research placeholder —
//      each with its default text or the caller's own, the
//      takeaway held back only while pending
//    - the table view, the chart's accessible twin: the
//      "Chart or table" switch only for a ready card with a
//      table, the table named by the card's title and never
//      shorter than 240 px, the choice kept through a reload
//
//  Fading is a Tailwind opacity class — with css: false and no
//  layout in jsdom the class is its only witness.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { AxiosError } from 'axios';
import { renderPage } from '../../support/render';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';


// A card as the efficiency monitor draws one
const TITLE = 'Absorbed within 2 s';
const SUBTITLE = 'How much of a fair-value jump the price absorbs within 2 s, BTC 5 min windows';

// Its table view: two days, the share as a percentage
const TABLE = {
  columns: [
    { key: 'day', label: 'Day' },
    { key: 'absorbed', label: 'Absorbed', align: 'right', render: (row) => `${Math.round(row.absorbed * 100)}%` },
  ],
  rows: [{ day: '2026-10-24', absorbed: 0.58 }, { day: '2026-10-25', absorbed: 0.61 }],
  rowKey: (row) => row.day,
};







// -----------------------------------------------------------
// apiFailure
// -----------------------------------------------------------
//
// A failed read the way axios hands it to the card's caller:
// an AxiosError carrying the answer's status and the
// backend's own sentence in its body.
//
// Used by:
//   - the error state and table view tests (below)
// -----------------------------------------------------------

function apiFailure(status, message) {
  return new AxiosError(`Request failed with status code ${status}`, 'ERR_BAD_RESPONSE', {}, {}, { status, data: { error: message } });
}







// -----------------------------------------------------------
// Plot
// -----------------------------------------------------------
//
// The stand-in for a chart: a named figure the tests can find
// and whose frame they can measure.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function Plot() {
  return <figure aria-label="Chart: absorbed share" />;
}







// -----------------------------------------------------------
// renderCard
// -----------------------------------------------------------
//
// Mounts the card with its title, its subtitle and the
// stand-in plot, the test's props on top.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderCard(props = {}) {
  return renderPage(<ChartCard title={TITLE} subtitle={SUBTITLE} {...props}><Plot /></ChartCard>);
}







// -----------------------------------------------------------
// plot
// -----------------------------------------------------------
//
// The stand-in plot, or nothing while the card shows another
// state or its table.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function plot() {
  return screen.queryByRole('figure', { name: 'Chart: absorbed share' });
}







// -----------------------------------------------------------
// frame
// -----------------------------------------------------------
//
// The fixed-height box the card holds its chart in.
//
// Used by:
//   - the card tests (below)
// -----------------------------------------------------------

function frame() {
  return plot().parentElement;
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------
//
// What a ready card shows around its chart.
// -----------------------------------------------------------

describe('ChartCard — the card', () => {

  it('titles the card with a level-2 heading and names what is plotted under it', () => {
    renderCard();
    const heading = screen.getByRole('heading', { level: 2, name: TITLE });
    expect(heading.parentElement).toHaveTextContent(SUBTITLE);
    expect(plot()).toBeInTheDocument();
  });


  it('titles itself in words alone — no icon in the heading', () => {
    renderCard();
    expect(screen.getByRole('heading', { level: 2 }).querySelector('svg')).toBeNull();
  });


  it('holds the chart in a frame 280 px high by default, or as high as it is told', () => {
    const standard = renderCard();
    expect(frame().style.height).toBe('280px');
    standard.unmount();

    renderCard({ height: 360 });
    expect(frame().style.height).toBe('360px');
  });


  it('puts the takeaway above the plot, the note under it and the footer last', () => {
    renderCard({ takeaway: 'The price absorbs more and more.', note: 'Source: research/crypto_updown.', footer: <p>Updated 6 h ago</p> });
    const order = [screen.getByText('The price absorbs more and more.'), plot(), screen.getByText('Source: research/crypto_updown.'), screen.getByText('Updated 6 h ago')];
    for (let i = 1; i < order.length; i += 1) {
      expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });


  it('shows the actions in the header — the range presets', () => {
    renderCard({ actions: <button type="button">30 d</button> });
    const header = screen.getByRole('heading', { level: 2 }).closest('header');
    expect(within(header).getByRole('button', { name: '30 d' })).toBeInTheDocument();
  });


  it('fades the chart while a refetch runs, holding its frame', () => {
    const { rerender } = renderCard();
    expect(frame()).not.toHaveClass('opacity-50');

    rerender(<ChartCard title={TITLE} subtitle={SUBTITLE} refreshing><Plot /></ChartCard>);
    expect(plot()).toBeInTheDocument();
    expect(frame()).toHaveClass('opacity-50');
    expect(frame().style.height).toBe('280px');
  });
});







// -----------------------------------------------------------
// The states
// -----------------------------------------------------------
//
// What the frame shows instead of the chart, status by
// status.
// -----------------------------------------------------------

describe('ChartCard — the states', () => {

  it('spins while the first answer is on the way, in a frame of the chart\'s height', () => {
    renderCard({ status: 'loading', height: 320 });
    const spinner = screen.getByRole('progressbar');
    expect(plot()).toBeNull();
    expect(spinner.parentElement.style.minHeight).toBe('320px');
  });


  it('says "No data" for an empty window, with the caller\'s explanation', () => {
    renderCard({ status: 'empty', emptyText: 'There were no windows in the chosen period.' });
    expect(screen.getByText('No data')).toBeInTheDocument();
    expect(screen.getByText('There were no windows in the chosen period.')).toBeInTheDocument();
    expect(plot()).toBeNull();
  });


  it('takes the empty title the caller gives', () => {
    renderCard({ status: 'empty', emptyTitle: 'No windows' });
    expect(screen.getByText('No windows')).toBeInTheDocument();
    expect(screen.queryByText('No data')).toBeNull();
  });


  it('shows a failure as the red QueryError — the short summary, the backend\'s sentence, a retry', async () => {
    const onRetry = vi.fn();
    const { user } = renderCard({ status: 'error', error: apiFailure(503, 'the query took too long — narrow the time window or the filters'), onRetry });
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('The query took too long');
    expect(alert).toHaveTextContent('the query took too long — narrow the time window or the filters');
    expect(plot()).toBeNull();

    await user.click(within(alert).getByRole('button', { name: 'Try again' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });


  it('offers no retry for a failure the caller does not retry', () => {
    renderCard({ status: 'error', error: apiFailure(500, 'internal server error') });
    expect(screen.getByRole('alert')).toHaveTextContent('Server error');
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();
  });


  it('says the analytics aggregates are still being prepared', () => {
    renderCard({ status: 'notReady' });
    expect(screen.getByText('The analytics aggregates are still being prepared')).toBeInTheDocument();
    expect(screen.getByText('The data appears once the initial aggregate backfill finishes.')).toBeInTheDocument();
    expect(plot()).toBeNull();
  });


  it('takes the caller\'s own words for the aggregates still being prepared', () => {
    renderCard({ status: 'notReady', notReadyText: 'The candles appear after the first materialization.' });
    expect(screen.getByText('The candles appear after the first materialization.')).toBeInTheDocument();
  });


  it('holds the research placeholder — a dashed frame of the chart\'s height saying what it waits for', () => {
    renderCard({ status: 'pending', height: 300 });
    const title = screen.getByText('Waiting for the study\'s data');
    expect(screen.getByText('The chart appears once the study publishes its results.')).toBeInTheDocument();
    expect(title.closest('[style]').style.height).toBe('300px');
    expect(plot()).toBeNull();
  });


  it('names the research a placeholder waits for in the caller\'s words', () => {
    renderCard({ status: 'pending', pendingTitle: 'Waiting for the calibration curve', pendingText: 'Appears once the calibration study is published.' });
    expect(screen.getByText('Waiting for the calibration curve')).toBeInTheDocument();
    expect(screen.getByText('Appears once the calibration study is published.')).toBeInTheDocument();
  });


  it('holds the takeaway back while pending — there is no data to read yet', () => {
    renderCard({ status: 'pending', takeaway: 'The price absorbs more and more.' });
    expect(screen.queryByText('The price absorbs more and more.')).toBeNull();
  });


  it.each(['loading', 'empty', 'notReady'])('keeps the takeaway above the frame while %s', (status) => {
    renderCard({ status, takeaway: 'The price absorbs more and more.' });
    expect(screen.getByText('The price absorbs more and more.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The table view
// -----------------------------------------------------------
//
// Every value one toggle away, without hovering.
// -----------------------------------------------------------

describe('ChartCard — the table view', () => {

  it('offers the "Chart or table" switch for a ready card with a table — the chart pressed', () => {
    renderCard({ table: TABLE });
    const group = screen.getByRole('group', { name: 'Chart or table' });
    expect(within(group).getByRole('button', { name: 'Chart' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(group).getByRole('button', { name: 'Table' })).toHaveAttribute('aria-pressed', 'false');
  });


  it('switches to the table, named by the card\'s title, every value in it', async () => {
    const { user } = renderCard({ table: TABLE });
    await user.click(screen.getByRole('button', { name: 'Table' }));

    const table = screen.getByRole('table', { name: TITLE });
    expect(within(table).getAllByRole('columnheader').map((cell) => cell.textContent)).toEqual(['Day', 'Absorbed']);
    expect(within(table).getAllByRole('row').slice(1).map((row) => row.textContent)).toEqual(['2026-10-2458%', '2026-10-2561%']);
    expect(plot()).toBeNull();
    expect(screen.getByRole('button', { name: 'Table' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('switches back to the chart', async () => {
    const { user } = renderCard({ table: TABLE });
    await user.click(screen.getByRole('button', { name: 'Table' }));
    await user.click(screen.getByRole('button', { name: 'Chart' }));
    expect(plot()).toBeInTheDocument();
    expect(screen.queryByRole('table')).toBeNull();
  });


  it('stays on the table when its pressed button is clicked again', async () => {
    const { user } = renderCard({ table: TABLE });
    await user.click(screen.getByRole('button', { name: 'Table' }));
    await user.click(screen.getByRole('button', { name: 'Table' }));
    expect(screen.getByRole('table', { name: TITLE })).toBeInTheDocument();
  });


  it('keeps the takeaway above the table and the actions beside the switch', async () => {
    const { user } = renderCard({ table: TABLE, takeaway: 'The price absorbs more and more.', actions: <button type="button">30 d</button> });
    await user.click(screen.getByRole('button', { name: 'Table' }));
    expect(screen.getByText('The price absorbs more and more.')).toBeInTheDocument();
    const header = screen.getByRole('heading', { level: 2 }).closest('header');
    expect(within(header).getByRole('button', { name: '30 d' })).toBeInTheDocument();
    expect(within(header).getByRole('group', { name: 'Chart or table' })).toBeInTheDocument();
  });


  it('offers no switch without a table', () => {
    renderCard();
    expect(screen.queryByRole('group', { name: 'Chart or table' })).toBeNull();
  });


  it.each(['loading', 'empty', 'error', 'notReady', 'pending'])('offers no switch while the card is %s, table or not', (status) => {
    renderCard({ status, table: TABLE, error: status === 'error' ? apiFailure(500, 'internal server error') : undefined });
    expect(screen.queryByRole('group', { name: 'Chart or table' })).toBeNull();
    expect(screen.queryByRole('table')).toBeNull();
  });


  it('keeps the reader\'s choice through a reload — the table is back once the data is', async () => {
    const { user, rerender } = renderCard({ table: TABLE });
    await user.click(screen.getByRole('button', { name: 'Table' }));

    rerender(<ChartCard title={TITLE} status="loading" table={TABLE}><Plot /></ChartCard>);
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
    expect(screen.queryByRole('table')).toBeNull();

    rerender(<ChartCard title={TITLE} status="ready" table={TABLE}><Plot /></ChartCard>);
    expect(screen.getByRole('table', { name: TITLE })).toBeInTheDocument();
  });


  it('gives the table at least 240 px of height, more for a taller chart', async () => {
    const low = renderCard({ table: TABLE, height: 180 });
    await low.user.click(screen.getByRole('button', { name: 'Table' }));
    expect(screen.getByRole('table').parentElement.style.maxHeight).toBe('240px');
    low.unmount();

    const tall = renderCard({ table: TABLE, height: 420 });
    await tall.user.click(screen.getByRole('button', { name: 'Table' }));
    expect(screen.getByRole('table').parentElement.style.maxHeight).toBe('420px');
  });


  it('leaves the table unnamed when the title is not plain text', async () => {
    const { user } = renderPage(<ChartCard title={<span>{TITLE}</span>} table={TABLE}><Plot /></ChartCard>);
    await user.click(screen.getByRole('button', { name: 'Table' }));
    expect(screen.getByRole('table')).not.toHaveAccessibleName();
  });
});
