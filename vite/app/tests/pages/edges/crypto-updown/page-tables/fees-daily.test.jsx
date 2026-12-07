// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: the backend contract of
//  fees_daily, one of the tables the page root reads
//
//  Every failure of the table must reach the screen as the
//  QueryError of the card it feeds ("Fee regimes from the
//  fill tape") while the rest of the page stands; while it
//  hangs, that card holds its spinner; with the data in, its
//  headline tile reads "B from 2026-03-31". The matrix itself
//  is support/f/crypto-root-tables.jsx's.
// -----------------------------------------------------------

import { describeCryptoRootTable } from '../../../../support/f/crypto-root-tables';


describeCryptoRootTable('fees_daily');
