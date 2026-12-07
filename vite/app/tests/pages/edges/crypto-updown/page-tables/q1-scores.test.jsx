// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: the backend contract of
//  q1_scores, one of the tables the page root reads
//
//  Every failure of the table must reach the screen as the
//  QueryError of the card it feeds ("Does the fair value
//  beat the market?") while the rest of the page stands;
//  while it hangs, that card holds its spinner; with the
//  data in, its headline tile reads "4 of 5". The matrix
//  itself is support/f/crypto-root-tables.jsx's.
// -----------------------------------------------------------

import { describeCryptoRootTable } from '../../../../support/f/crypto-root-tables';


describeCryptoRootTable('q1_scores');
