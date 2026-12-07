// -----------------------------------------------------------
//  [*] Tests — StaleChip, how stale a market's price is
//
//  The age of a market's last fill in the research's
//  freshness buckets, as a StatusChip: an active market (≤ 5
//  min) in the info tone, the two middle buckets neutral, a
//  price older than a day a warning — each with its icon, and
//  every chip with the study's reading as its tooltip (the
//  smart-money flow is informative almost only where the
//  price is stale). No bucket (no fills yet) is a dash. The
//  fixture prices read as the market and scanner pages show
//  them.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import StaleChip from '@/components/Other/StaleChip/StaleChip';


// The tooltip every chip carries
const HINT = 'Time since the last trade. In the study, smart-money flow carries information almost only when the price is stale (> 24 h); in an active market the price already has it.';

// Per bucket: its label, its icon and its tint
const BUCKETS = [
  ['<=5m', 'Active · ≤ 5 min', 'BoltRoundedIcon', 'bg-info-soft'],
  ['5m-1h', '5 min – 1 h', 'AccessTimeRoundedIcon', 'bg-gray-100'],
  ['1h-24h', '1–24 h', 'AccessTimeRoundedIcon', 'bg-gray-100'],
  ['>24h', 'Stale price · > 24 h', 'HistoryToggleOffRoundedIcon', 'bg-warn-soft'],
];







// -----------------------------------------------------------
// The buckets
// -----------------------------------------------------------
//
// Label, icon, tone and the study's tooltip per bucket.
// -----------------------------------------------------------

describe('StaleChip — the buckets', () => {

  it.each(BUCKETS)('%s reads "%s" with its icon and tone, the study\'s reading as its tooltip', (bucket, label, icon, tint) => {
    renderPage(<StaleChip bucket={bucket} />);
    const chip = screen.getByText(label);

    expect(within(chip).getByTestId(icon)).toBeInTheDocument();
    expect(chip).toHaveClass(tint);
    expect(chip).toHaveAttribute('title', HINT);
  });


  it('the fixture prices read as the market and scanner pages show them', () => {
    renderPage(<><StaleChip bucket={f.smartMoney().price.stale_bucket} /><StaleChip bucket={f.signals().markets[1].stale_bucket} /></>);

    expect(screen.getByText('5 min – 1 h')).toBeInTheDocument();
    expect(screen.getByText('Active · ≤ 5 min')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// No bucket
// -----------------------------------------------------------
//
// A market without fills yet.
// -----------------------------------------------------------

describe('StaleChip — no bucket', () => {

  it('is a dash for no bucket and for one it does not know', () => {
    renderPage(<><StaleChip bucket={null} /><StaleChip bucket="ancient" /></>);

    expect(screen.getAllByText('—')).toHaveLength(2);
  });
});
