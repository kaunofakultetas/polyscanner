// -----------------------------------------------------------
//  [*] Tests — number formatting (src/utils/format.js)
//
//  How every number looks on screen, so a tile, a table and a
//  chart tooltip never disagree: money compact from $1K up,
//  whole dollars from $100, cents below, the full amount on
//  request; PnL with an explicit sign and the true minus
//  (U+2212), no sign once it rounds to zero; counts with
//  en-US grouping or compact; fractions as percentages and as
//  probability points; skill scores to two decimals; token
//  prices in cents (sub-cent prices keep two decimals); token
//  amounts compact from 10,000; byte counts in the binary
//  units psql prints; long hex ids cut to head and tail.
//  Every formatter answers the em dash for a value that does
//  not exist — null, undefined, NaN, an empty string, text
//  that is no number — never "NaN" and never a zero that
//  would claim a fact. The values are the fixture world's
//  where it has one (volumes, PnL, ROI, prices, positions,
//  the database size).
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import * as f from '../support/backend/fixtures';
import {
  EMPTY, isMissing, formatUsd, formatSignedUsd, formatNumber, formatPercent, formatPp,
  formatScore, formatPrice, formatTokens, formatBytes, shortHex,
} from '@/utils/format';


// The true minus every signed formatter prints
const MINUS = '−';

// Every formatter that answers EMPTY for a missing value
const FORMATTERS = {
  formatUsd, formatSignedUsd, formatNumber, formatPercent, formatPp,
  formatScore, formatPrice, formatTokens, formatBytes,
};

// The fixture wallets' nightly stats
const SHARP = f.walletStats(f.WALLET_SHARP);
const CASUAL = f.walletStats(f.WALLET_CASUAL);







// -----------------------------------------------------------
// EMPTY and isMissing
// -----------------------------------------------------------
//
// The shared "nothing to print" rule of every formatter.
// -----------------------------------------------------------

describe('EMPTY and isMissing', () => {

  it('the placeholder is an em dash — never a zero, which would claim a fact', () => {
    expect(EMPTY).toBe('—');
  });


  it('counts null, undefined, an empty string and anything that is no finite number as missing', () => {
    for (const value of [null, undefined, '', NaN, Infinity, -Infinity, 'abc', '12abc', {}]) {
      expect(isMissing(value), String(value)).toBe(true);
    }
  });


  it('counts zero and numeric text as present', () => {
    for (const value of [0, -3, 12.5, '0', '12.5', '-0.25']) {
      expect(isMissing(value), String(value)).toBe(false);
    }
  });


  it.each(Object.entries(FORMATTERS))('%s prints the em dash for null, undefined, NaN and text that is no number', (_name, format) => {
    for (const value of [null, undefined, NaN, '', 'n/a']) {
      expect(format(value)).toBe(EMPTY);
    }
  });
});







// -----------------------------------------------------------
// formatUsd
// -----------------------------------------------------------
//
// Volume, cash and turnover — compact from $1K, whole dollars
// from $100, cents below.
// -----------------------------------------------------------

describe('formatUsd', () => {

  it('is compact from $1K up — the markets\' volumes', () => {
    const [open, resolved, updown] = f.marketSummaries();
    expect(formatUsd(open.volume_usd)).toBe('$1.3M');
    expect(formatUsd(resolved.volume_usd)).toBe('$532.1K');
    expect(formatUsd(updown.volume_usd)).toBe('$18.5K');
    expect(formatUsd(1000)).toBe('$1K');
    expect(formatUsd(1.1e9)).toBe('$1.1B');
  });


  it('rounds into the next magnitude rather than printing a thousand thousands', () => {
    expect(formatUsd(999999)).toBe('$1M');
  });


  it('prints whole dollars from $100 and cents below', () => {
    expect(formatUsd(950)).toBe('$950');
    expect(formatUsd(100)).toBe('$100');
    expect(formatUsd(45.67)).toBe('$45.67');
    expect(formatUsd(0.53)).toBe('$0.53');
    expect(formatUsd(0)).toBe('$0.00');
  });


  it('compact: false prints the full amount — the tooltip twin of a compact cell', () => {
    expect(formatUsd(1234567, { compact: false })).toBe('$1,234,567');
    expect(formatUsd(SHARP.usd_vol, { compact: false })).toBe('$2,841,000');
    expect(formatUsd(45.678, { compact: false })).toBe('$45.68');
  });


  it('sizes a negative amount by its magnitude', () => {
    expect(formatUsd(-1234567)).toBe('-$1.2M');
    expect(formatUsd(-350)).toBe('-$350');
  });


  it('reads numeric text like a number', () => {
    expect(formatUsd('12.5')).toBe('$12.50');
  });
});







// -----------------------------------------------------------
// formatSignedUsd
// -----------------------------------------------------------
//
// PnL — the sign is the point, and the non-color channel of
// SignedValue's green and red.
// -----------------------------------------------------------

describe('formatSignedUsd', () => {

  it('puts "+" before a gain and the true minus before a loss', () => {
    expect(formatSignedUsd(SHARP.pnl_resolved)).toBe('+$412.3K');
    expect(formatSignedUsd(CASUAL.pnl_resolved)).toBe(`${MINUS}$748`);
    expect(formatSignedUsd(-0.006)).toBe(`${MINUS}$0.01`);
  });


  it('prints no sign once the amount rounds to $0.00 — below half a cent', () => {
    expect(formatSignedUsd(0)).toBe('$0.00');
    expect(formatSignedUsd(0.004)).toBe('$0.00');
    expect(formatSignedUsd(-0.004)).toBe('$0.00');
    expect(formatSignedUsd(0.005)).toBe('+$0.01');
  });


  it('compact: false signs the full amount', () => {
    expect(formatSignedUsd(-412300.4, { compact: false })).toBe(`${MINUS}$412,300`);
    expect(formatSignedUsd(12.34, { compact: false })).toBe('+$12.34');
  });
});







// -----------------------------------------------------------
// formatNumber
// -----------------------------------------------------------
//
// Counts and block numbers, en-US grouping.
// -----------------------------------------------------------

describe('formatNumber', () => {

  it('groups thousands with commas and rounds to whole numbers by default', () => {
    expect(formatNumber(f.health().streams.fills.live.next_block)).toBe('96,412,881');
    expect(formatNumber(1234.5)).toBe('1,235');
    expect(formatNumber(0)).toBe('0');
  });


  it('digits allows decimals, up to that many', () => {
    expect(formatNumber(1234.5678, { digits: 2 })).toBe('1,234.57');
    expect(formatNumber(1234.5, { digits: 2 })).toBe('1,234.5');
  });


  it('compact: true shortens from 1,000 up and leaves smaller counts whole', () => {
    expect(formatNumber(f.health().streams.fills.live.rows_written, { compact: true })).toBe('52.8M');
    expect(formatNumber(12345, { compact: true })).toBe('12.3K');
    expect(formatNumber(999, { compact: true })).toBe('999');
    expect(formatNumber(-1500, { compact: true })).toBe('-1.5K');
  });
});







// -----------------------------------------------------------
// formatPercent
// -----------------------------------------------------------
//
// A FRACTION as a percentage — ROI, win rate, shares.
// -----------------------------------------------------------

describe('formatPercent', () => {

  it('reads its input as a fraction, one decimal by default', () => {
    expect(formatPercent(SHARP.roi)).toBe('21.7%');
    expect(formatPercent(SHARP.win_rate)).toBe('61.0%');
    expect(formatPercent(1)).toBe('100.0%');
    expect(formatPercent(0)).toBe('0.0%');
  });


  it('a negative share always carries the true minus; signed adds "+" to a positive one', () => {
    expect(formatPercent(CASUAL.roi)).toBe(`${MINUS}138.5%`);
    expect(formatPercent(-0.1234, { signed: true })).toBe(`${MINUS}12.3%`);
    expect(formatPercent(0.1234, { signed: true })).toBe('+12.3%');
  });


  it('prints no sign for a value that rounds to zero at the printed precision', () => {
    expect(formatPercent(-0.0004)).toBe('0.0%');
    expect(formatPercent(0.0004, { signed: true })).toBe('0.0%');
    expect(formatPercent(0.0005, { signed: true })).toBe('+0.1%');
  });


  it('digits sets the decimals', () => {
    expect(formatPercent(0.1234, { digits: 0 })).toBe('12%');
    expect(formatPercent(0.12345, { digits: 2 })).toBe('12.35%');
  });
});







// -----------------------------------------------------------
// formatPp
// -----------------------------------------------------------
//
// A probability difference in probability points — the
// research's calibration gaps and biases.
// -----------------------------------------------------------

describe('formatPp', () => {

  it('reads a fraction as probability points', () => {
    expect(formatPp(0.018)).toBe('1.8 pp');
    expect(formatPp(f.calibrationLive().markets[0].edge1)).toBe('5.8 pp');
    expect(formatPp(0)).toBe('0.0 pp');
  });


  it('signs like formatPercent — the true minus always, "+" when signed, nothing once it rounds to zero', () => {
    expect(formatPp(-0.00117)).toBe(`${MINUS}0.1 pp`);
    expect(formatPp(0.018, { signed: true })).toBe('+1.8 pp');
    expect(formatPp(0.0004, { signed: true })).toBe('0.0 pp');
    expect(formatPp(-0.004008, { signed: true, digits: 2 })).toBe(`${MINUS}0.40 pp`);
  });
});







// -----------------------------------------------------------
// formatScore
// -----------------------------------------------------------
//
// The skill and informed scores — t-statistics.
// -----------------------------------------------------------

describe('formatScore', () => {

  it('prints two fixed decimals', () => {
    expect(formatScore(SHARP.skill_score)).toBe('4.12');
    expect(formatScore(2.5)).toBe('2.50');
    expect(formatScore(0)).toBe('0.00');
  });


  it('a negative score carries the true minus — unless it rounds to zero', () => {
    expect(formatScore(f.walletStats(f.WALLET_MAKER).informed_score)).toBe(`${MINUS}0.80`);
    expect(formatScore(-1.234)).toBe(`${MINUS}1.23`);
    expect(formatScore(-0.001)).toBe('0.00');
  });
});







// -----------------------------------------------------------
// formatPrice
// -----------------------------------------------------------
//
// An outcome-token price in cents, the way Polymarket quotes
// it.
// -----------------------------------------------------------

describe('formatPrice', () => {

  it('prints a price in cents, one decimal, a whole cent without one', () => {
    const [open, resolved, updown] = f.marketSummaries();
    expect(formatPrice(open.last_price1)).toBe('41¢');
    expect(formatPrice(resolved.last_price1)).toBe('99.8¢');
    expect(formatPrice(updown.last_price1)).toBe('63¢');
    expect(formatPrice(0.635)).toBe('63.5¢');
    expect(formatPrice(1)).toBe('100¢');
    expect(formatPrice(0)).toBe('0¢');
  });


  it('keeps two decimals for a sub-cent price, so it never reads as zero', () => {
    expect(formatPrice(0.0035)).toBe('0.35¢');
    expect(formatPrice(0.005)).toBe('0.50¢');
    expect(formatPrice(0.01)).toBe('1¢');
  });
});







// -----------------------------------------------------------
// formatTokens
// -----------------------------------------------------------
//
// Outcome-token amounts — positions and net positions.
// -----------------------------------------------------------

describe('formatTokens', () => {

  it('prints up to two decimals below 10,000 and compact from there', () => {
    const [sharp, casual] = f.marketDetail(f.MARKET_OPEN).holders.long;
    expect(formatTokens(sharp.position1)).toBe('25K');
    expect(formatTokens(casual.position1)).toBe('1,200');
    expect(formatTokens(1234.5)).toBe('1,234.5');
    expect(formatTokens(10000)).toBe('10K');
  });


  it('a short position carries the true minus; signed adds "+" to a long one', () => {
    const skilled = f.smartMoney().skilled;
    const bottom = f.smartMoney().bottom;
    expect(formatTokens(f.marketDetail(f.MARKET_OPEN).holders.short[0].position1)).toBe(`${MINUS}8,000`);
    expect(formatTokens(skilled.net_position_tokens, { signed: true })).toBe('+41.2K');
    expect(formatTokens(bottom.net_position_tokens, { signed: true })).toBe(`${MINUS}9,200`);
  });


  it('prints a plain zero, unsigned, for an amount that rounds to nothing', () => {
    expect(formatTokens(0, { signed: true })).toBe('0');
    expect(formatTokens(-0.001)).toBe('0');
    expect(formatTokens(-0.005)).toBe(`${MINUS}0.01`);
  });
});







// -----------------------------------------------------------
// formatBytes
// -----------------------------------------------------------
//
// The database size, in the binary units of pg_size_pretty.
// -----------------------------------------------------------

describe('formatBytes', () => {

  it('prints binary units with one decimal — the fixture database\'s size', () => {
    expect(formatBytes(f.controlOverview().database.size_bytes)).toBe('394.0 GB');
    expect(formatBytes(180535072447)).toBe('168.1 GB');
    expect(formatBytes(1536)).toBe('1.5 KB');
    expect(formatBytes(1024)).toBe('1.0 KB');
  });


  it('counts plain bytes without decimals and stops at petabytes', () => {
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(1023)).toBe('1023 B');
    expect(formatBytes(1024 ** 6)).toBe('1024.0 PB');
  });
});







// -----------------------------------------------------------
// shortHex
// -----------------------------------------------------------
//
// A long hex id cut to its head and tail — HexId's text.
// -----------------------------------------------------------

describe('shortHex', () => {

  it('keeps six characters of the head and four of the tail around an ellipsis', () => {
    expect(shortHex(f.WALLET_SHARP)).toBe('0x5a5a…5a5a');
    expect(shortHex(f.MARKET_OPEN)).toBe('0xa1a1…a1a1');
  });


  it('takes another head and tail when asked', () => {
    expect(shortHex(f.MARKET_OPEN, 8, 6)).toBe('0xa1a1a1…a1a1a1');
  });


  it('returns a value short enough to show whole unchanged', () => {
    expect(shortHex('0x12345678')).toBe('0x12345678');
    expect(shortHex('0x123456789')).toBe('0x123456789');
    expect(shortHex('0x1234567890')).toBe('0x1234…7890');
  });


  it('prints the em dash for nothing', () => {
    expect(shortHex(null)).toBe(EMPTY);
    expect(shortHex(undefined)).toBe(EMPTY);
    expect(shortHex('')).toBe(EMPTY);
  });
});
