// -----------------------------------------------------------
//  [*] Tests — SkillTierChip, a wallet's skill tier
//
//  The percentile of a wallet's skill t-statistic as a
//  StatusChip: "Top 1%" and "Top 5%" in the good tone,
//  "Bottom 5%" in the bad one, each with its own icon and
//  the tooltip saying what the tier is; the crypto up/down
//  tier carries a "crypto" suffix and its own tooltip. No
//  tier — in between, or too few resolved markets — renders
//  nothing, or a dash when asked. The fixture wallets' tiers
//  read as their pages show them.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import SkillTierChip from '@/components/Other/SkillTierChip/SkillTierChip';


// The tooltips of the two domains
const MAIN_HINT = 'Skill tier outside crypto Up/Down markets: the percentile among the wallets rated overnight (t-statistic)';
const UD_HINT = 'Skill tier in crypto Up/Down markets: the percentile among the wallets rated overnight (t-statistic)';

// Per tier: its label, its icon and its tint
const TIERS = [
  ['top1', 'Top 1%', 'WorkspacePremiumOutlinedIcon', 'bg-good-soft'],
  ['top', 'Top 5%', 'StarOutlineRoundedIcon', 'bg-good-soft'],
  ['bot', 'Bottom 5%', 'TrendingDownRoundedIcon', 'bg-bad-soft'],
];







// -----------------------------------------------------------
// The tiers
// -----------------------------------------------------------
//
// Label, icon, tone and tooltip per tier and domain.
// -----------------------------------------------------------

describe('SkillTierChip — the tiers', () => {

  it.each(TIERS)('%s reads "%s" with its icon, its tone and the tier\'s tooltip', (tier, label, icon, tint) => {
    renderPage(<SkillTierChip tier={tier} />);
    const chip = screen.getByText(label);

    expect(within(chip).getByTestId(icon)).toBeInTheDocument();
    expect(chip).toHaveClass(tint);
    expect(chip).toHaveAttribute('title', MAIN_HINT);
  });


  it('the crypto up/down tier carries the "crypto" suffix and its own tooltip', () => {
    renderPage(<SkillTierChip tier="top1" domain="ud" />);

    expect(screen.getByText('Top 1% · crypto')).toHaveAttribute('title', UD_HINT);
  });


  it('the fixture wallets read as their profiles show them', () => {
    const sharp = f.walletStats(f.WALLET_SHARP);
    const maker = f.walletStats(f.WALLET_MAKER);
    renderPage(<><SkillTierChip tier={sharp.skill_tier} /><SkillTierChip tier={maker.skill_tier_ud} domain="ud" /></>);

    expect(screen.getByText('Top 1%')).toBeInTheDocument();
    expect(screen.getByText('Top 5% · crypto')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// No tier
// -----------------------------------------------------------
//
// In between, or not scored at all.
// -----------------------------------------------------------

describe('SkillTierChip — no tier', () => {

  it('renders nothing for no tier or one it does not know', () => {
    const { container } = renderPage(<><SkillTierChip tier={null} /><SkillTierChip tier={undefined} /><SkillTierChip tier="mid" /></>);

    expect(container).toBeEmptyDOMElement();
  });


  it('renders a dash when the cell asks for one — the casual wallet is not scored', () => {
    renderPage(<SkillTierChip tier={f.walletStats(f.WALLET_CASUAL).skill_tier} empty />);

    expect(screen.getByText('—')).toBeInTheDocument();
  });
});
