// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: the backend contract of
//  q5_test, one of the tables the page root reads
//
//  Every failure of the table must reach the screen as the
//  QueryError of the 3 cards it feeds ("Return by delay",
//  "Does the edge last?", "By asset") while the rest of the
//  page stands; while it hangs, those cards hold their
//  spinner; with the data in, its headline tile reads
//  "+17.1% / +6.4%". The matrix itself is
//  support/f/crypto-root-tables.jsx's.
// -----------------------------------------------------------

import { describeCryptoRootTable } from '../../../../support/f/crypto-root-tables';


describeCryptoRootTable('q5_test');
