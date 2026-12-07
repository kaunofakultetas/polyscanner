// -----------------------------------------------------------
//  [*] Tests — the system page's reconciliation history
//  ("Reconciliation history")
//
//  The newest ten reconciliation runs of the control overview
//  as a table: when each ran (local time — the fixtures' ten
//  days straddle the end of summer time, so the hours shift by
//  one across it — with its age as the tooltip), "Matches" or
//  "Mismatches", the windows and chain events compared, the
//  missing and extra events and the ledger holes (counted,
//  with the ranges themselves in the tooltip); the column
//  that explains what a ledger hole is; and the empty history.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach } from 'vitest';
import { within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { panel } from '../../support/d/screen';
import { clearToasts, overviewWith, renderSystem, systemLoaded } from '../../support/d/system';


// Every test starts with no toast left over from the one
// before, and the clock frozen where the fixtures are timed
beforeEach(() => {
  clearToasts();
  freezeClock();
});







// -----------------------------------------------------------
// reconciliation
// -----------------------------------------------------------
//
// The reconciliation history panel.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

const reconciliation = () => panel('Reconciliation history');







// -----------------------------------------------------------
// rowsOf
// -----------------------------------------------------------
//
// A table's body rows, each as the texts of its cells.
//
// Used by:
//   - the history tests
// -----------------------------------------------------------

const rowsOf = (box) => within(box).getAllByRole('row').slice(1).map((row) => [...row.cells].map((cell) => cell.textContent));







// -----------------------------------------------------------
// The history
// -----------------------------------------------------------
//
// Clean runs, a run with mismatches and holes, the empty
// history; the clock frozen for the ages.
// -----------------------------------------------------------

describe('Reconciliation history', () => {

  it('heads its columns and explains what a ledger hole is', async () => {
    renderSystem();
    await systemLoaded();

    const box = reconciliation();
    expect(within(box).getByText('Chain windows fetched again from the RPC and compared event by event')).toBeInTheDocument();
    const headers = within(box).getAllByRole('columnheader');
    expect(headers.map((header) => header.textContent)).toEqual(['Time', 'Result', 'Windows', 'Chain events', 'Missing', 'Extra', 'Ledger gaps']);
    expect(headers[6]).toHaveAttribute('title', 'Gaps in the segment ledger (unprocessed block ranges)');
  });


  it('lists the ten clean runs newest first, in local time across the end of summer time', async () => {
    renderSystem();
    await systemLoaded();

    const rows = rowsOf(reconciliation());
    expect(rows).toHaveLength(10);
    expect(rows[0]).toEqual(['2026-10-25 14:00', 'Matches', '20', '40,000', '0', '0', '0']);
    expect(rows[1]).toEqual(['2026-10-24 15:00', 'Matches', '20', '40,113', '0', '0', '0']);
    expect(rows[9]).toEqual(['2026-10-16 15:00', 'Matches', '20', '41,017', '0', '0', '0']);
  });


  it('puts the age of each run in the tooltip of its time', async () => {
    renderSystem();
    await systemLoaded();

    const first = within(reconciliation()).getAllByRole('row')[1];
    expect(within(first).getByText('2026-10-25 14:00')).toHaveAttribute('title', '1 d ago');
  });


  it('marks a run with mismatches "Mismatches", with the counts, and the hole ranges in the tooltip', async () => {
    const holes = [[86128600, 86130000], [86200000, 86200400]];
    given.json('get', '/control/overview', overviewWith((body) => {
      body.reconciliation.unshift({ checked_at: f.at(-3600), ok: false, windows: 20, events_chain: 41230, missing: 3, extra: 1, ledger_holes: holes });
    }));
    renderSystem();
    await systemLoaded();

    const box = reconciliation();
    expect(rowsOf(box)[0]).toEqual(['2026-10-26 13:00', 'Mismatches', '20', '41,230', '3', '1', '2']);
    const cells = within(box).getAllByRole('row')[1].cells;
    expect(cells[6].firstChild).toHaveAttribute('title', JSON.stringify(holes));
    expect(cells[4].firstChild).not.toHaveAttribute('title');
  });


  it('puts no tooltip on a ledger without holes', async () => {
    renderSystem();
    await systemLoaded();

    const cells = within(reconciliation()).getAllByRole('row')[1].cells;
    expect(cells[6].firstChild).not.toHaveAttribute('title');
  });


  it('says "No reconciliations yet" before the first reconciliation', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.reconciliation = []; }));
    renderSystem();
    await systemLoaded();

    const box = reconciliation();
    expect(within(box).getByText('No reconciliations yet')).toBeInTheDocument();
    expect(within(box).getByText('The first one runs with the daily schedule, or when started by hand.')).toBeInTheDocument();
  });


  it('shows the empty history when the overview carries none', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { delete body.reconciliation; }));
    renderSystem();
    await systemLoaded();

    expect(within(reconciliation()).getByText('No reconciliations yet')).toBeInTheDocument();
  });
});
