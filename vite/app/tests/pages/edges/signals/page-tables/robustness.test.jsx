// -----------------------------------------------------------
//  [*] Tests — Signals: the backend contract of robustness,
//  one of the tables the page root reads
//
//  Every failure of the table must reach the screen as the
//  QueryError of the 2 cards it feeds ("Where the flow helps:
//  by category", "Is the result robust?") while the rest of
//  the page stands; while it hangs, those cards hold their
//  spinner; with the data in, its headline tile reads
//  "−0.75%". The matrix itself is
//  support/f/signals-root-tables.jsx's.
// -----------------------------------------------------------

import { describeSignalsRootTable } from '../../../../support/f/signals-root-tables';


describeSignalsRootTable('robustness');
