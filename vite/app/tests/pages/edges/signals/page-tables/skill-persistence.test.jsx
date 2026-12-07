// -----------------------------------------------------------
//  [*] Tests — Signals: the backend contract of
//  skill_persistence, one of the tables the page root reads
//
//  Every failure of the table must reach the screen as the
//  QueryError of the card it feeds ("Does skill persist?")
//  while the rest of the page stands; while it hangs, that
//  card holds its spinner; with the data in, its headline
//  tile reads "0.05–0.14". The matrix itself is
//  support/f/signals-root-tables.jsx's.
// -----------------------------------------------------------

import { describeSignalsRootTable } from '../../../../support/f/signals-root-tables';


describeSignalsRootTable('skill_persistence');
