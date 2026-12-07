// -----------------------------------------------------------
//  [*] Other — SkillTierChip
//
//  A wallet's skill tier — the percentile of its research/
//  skill t-statistic among the night's scored wallets — as a
//  StatusChip:
//
//    top1 — good · "Top 1%"
//    top  — good · "Top 5%"   (top1 ⊂ top)
//    bot  — bad  · "Bottom 5%"
//
//  The ud `domain` marks the crypto up/down tier (its own
//  cuts) with a "crypto" suffix. No tier (null — in between,
//  or under 10 resolved markets) renders nothing unless
//  `empty` asks for a dash.
//
//  Used by:
//    - WalletProfile — the identity chips and the scores
//    - Leaderboard — the skill columns
//    - MarketSmartMoney — the top skilled holders
// -----------------------------------------------------------

import WorkspacePremiumOutlinedIcon from '@mui/icons-material/WorkspacePremiumOutlined';
import StarOutlineRoundedIcon from '@mui/icons-material/StarOutlineRounded';
import TrendingDownRoundedIcon from '@mui/icons-material/TrendingDownRounded';

import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { EMPTY } from '@/utils/format';


// Per tier: chip tone, label and icon
const TIERS = {
  top1: { tone: 'good', label: 'Top 1%', icon: WorkspacePremiumOutlinedIcon },
  top: { tone: 'good', label: 'Top 5%', icon: StarOutlineRoundedIcon },
  bot: { tone: 'bad', label: 'Bottom 5%', icon: TrendingDownRoundedIcon },
};







// -----------------------------------------------------------
// SkillTierChip (default export)
// -----------------------------------------------------------
//
// `tier` = skill_tier / skill_tier_ud; `size` as StatusChip
// (small by default — it sits in table cells).
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function SkillTierChip({ tier, domain = 'main', size = 'small', empty = false }) {

  const config = TIERS[tier];
  if (!config) return empty ? <span className="text-gray-400">{EMPTY}</span> : null;

  const label = domain === 'ud' ? `${config.label} · crypto` : config.label;
  const title = domain === 'ud'
    ? 'Skill tier in crypto Up/Down markets: the percentile among the wallets rated overnight (t-statistic)'
    : 'Skill tier outside crypto Up/Down markets: the percentile among the wallets rated overnight (t-statistic)';
  return <StatusChip tone={config.tone} label={label} icon={config.icon} size={size} title={title} />;
}
