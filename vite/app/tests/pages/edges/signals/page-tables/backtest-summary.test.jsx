// -----------------------------------------------------------
//  [*] Tests — Signals: the backend contract of
//  backtest_summary, one of the tables the page root reads
//
//  Every failure of the table must reach the screen as the
//  QueryError of the card it feeds ("Return after costs by
//  trading rule") while the rest of the page stands; while
//  it hangs, that card holds its spinner; with the data in,
//  its headline tile reads "−11.5%". The matrix itself is
//  support/f/signals-root-tables.jsx's.
// -----------------------------------------------------------

import { describeSignalsRootTable } from '../../../../support/f/signals-root-tables';


describeSignalsRootTable('backtest_summary');
