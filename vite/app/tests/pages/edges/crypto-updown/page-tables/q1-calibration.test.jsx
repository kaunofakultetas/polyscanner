// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: the backend contract of
//  q1_calibration, one of the tables the page root reads
//
//  Every failure of the table must reach the screen as the
//  QueryError of the card it feeds ("Calibration: market vs
//  fair value") while the rest of the page stands; while it
//  hangs, that card holds its spinner; with the data in, its
//  headline tile reads "0.1 pp". The matrix itself is
//  support/f/crypto-root-tables.jsx's.
// -----------------------------------------------------------

import { describeCryptoRootTable } from '../../../../support/f/crypto-root-tables';


describeCryptoRootTable('q1_calibration');
