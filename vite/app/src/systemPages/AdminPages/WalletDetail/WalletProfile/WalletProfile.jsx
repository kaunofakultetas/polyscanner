// -----------------------------------------------------------
//  [*] WalletDetail — WalletProfile
//
//  Who the wallet is and how it trades, from the wallet
//  document's `stats` (rebuilt nightly; results cover
//  RESOLVED markets only, activity covers everything):
//
//    identity — a deterministic color avatar, the full
//               address (copy, Polygonscan), skill-tier,
//               informed, archetype and top-category chips,
//               first / last activity
//    results  — PnL and ROI on resolved markets (net of the
//               on-chain fees — the footnote), win rate,
//               volume, markets (resolved of them), trades,
//               maker share, crypto up/down share
//    scores   — research/skill's t-score and research/traders'
//               informedness t-score (the +1 h taker markout)
//               of the main and the crypto up/down domain, with
//               their tiers / percentiles and samples, and the
//               free-form details
//
//  The informed scores stay null until the markout history is
//  folded in (about a day after the feature went live) — "—"
//  and a note meanwhile.
//
//  `stats` is null until the nightly rebuild has computed
//  the wallet (always while the aggregates bootstrap) — the
//  tiles then give way to the API's explanation.
//
//  Split into (root component last):
//
//    SCORES         — the research scores in display order
//    avatarGradient — address → two-hue gradient
//    InformedChip   — "Informed" for the top decile
//    IdentityCard   — avatar, address, chips, activity
//    ResultTiles    — the eight KPI tiles + the fee footnote
//    percentileText — a skill percentile as text
//    sampleText     — an informed score's markets / fills
//    ScoresPanel    — scores + details
//    WalletProfile  — the section (default export)
//
//  Used by:
//    - WalletDetail
// -----------------------------------------------------------

import { useState } from 'react';
import { Button } from '@mui/material';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';

import Panel from '@/components/Admin/Widget/Panel';
import StatTile from '@/components/Admin/Widget/StatTile';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import HexId from '@/components/Other/HexId/HexId';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import SkillTierChip from '@/components/Other/SkillTierChip/SkillTierChip';
import ArchetypeChip from '@/components/Other/ArchetypeChip/ArchetypeChip';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { PNL_FEE_NOTE, categoryLabel } from '@/utils/constants';
import { formatNumber, formatPercent, formatScore, formatUsd } from '@/utils/format';
import { formatDate, formatDateTime, formatRelative } from '@/utils/timestamps';


// The research scores in display order (pairs: main, up/down).
// Skill scores carry their tier field; every t-score the
// details key of its percentile; the informed scores also
// the details keys of their tier ('informed' = top decile)
// and sample (markets, taker fills)
const SCORES = [
  { key: 'skill_score', kind: 'skill', tier: 'skill_tier', pct: 'skill_pct', domain: 'main', label: 'Skill score (t)', text: 'research/skill: the ROI t-statistic outside crypto Up/Down markets; the tier is the percentile among the wallets rated overnight' },
  { key: 'skill_score_ud', kind: 'skill', tier: 'skill_tier_ud', pct: 'skill_pct_ud', domain: 'ud', label: 'Skill: crypto Up/Down (t)', text: 'The same t-statistic in crypto Up/Down markets only, with its own percentiles' },
  { key: 'informed_score', kind: 'informed', pct: 'informed_pct', informedTier: 'informed_tier', markets: 'informed_markets', fills: 'informed_fills', domain: 'main', label: 'Informedness (t)', text: 'research/traders: the t-statistic of the +1 h taker markout outside crypto Up/Down markets; the top decile later earned +154 bp (out of sample, before fees)' },
  { key: 'informed_score_ud', kind: 'informed', pct: 'informed_pct_ud', informedTier: 'informed_tier_ud', markets: 'informed_markets_ud', fills: 'informed_fills_ud', domain: 'ud', label: 'Informedness: crypto Up/Down (t)', text: 'The same statistic in crypto Up/Down markets — there the top decile\'s edge is about equal to the taker fees' },
];







// -----------------------------------------------------------
// avatarGradient
// -----------------------------------------------------------
//
// Two hues read from the address bytes → a CSS gradient, so
// the same wallet always gets the same avatar (identity at a
// glance, no image service involved). Saturation and
// lightness are held moderate so any pair of hues sits
// quietly next to the burgundy. An answer without a string
// address gets a plain grey tile — slicing anything else
// would crash the whole page.
//
// Used by:
//   - IdentityCard (below)
// -----------------------------------------------------------

function avatarGradient(address) {

  if (typeof address !== 'string') return 'linear-gradient(135deg, hsl(330 6% 82%), hsl(330 5% 64%))';

  const hueA = parseInt(address.slice(2, 6), 16) % 360;
  const hueB = parseInt(address.slice(6, 10), 16) % 360;
  return `linear-gradient(135deg, hsl(${hueA} 46% 56%), hsl(${hueB} 44% 36%))`;
}







// -----------------------------------------------------------
// InformedChip
// -----------------------------------------------------------
//
// "Informed" (good) when the details mark the wallet's
// informed score as the top decile of its domain; nothing
// otherwise. The ud `domain` adds "· crypto".
//
// Used by:
//   - IdentityCard, ScoresPanel (below)
// -----------------------------------------------------------

function InformedChip({ tier, domain = 'main', size = 'small' }) {

  if (tier !== 'informed') return null;
  const ud = domain === 'ud';
  const title = ud
    ? 'Top informedness decile in crypto Up/Down markets — the edge is about equal to the taker fees'
    : 'Top informedness decile: later taker trades earned +154 bp out of sample (before fees)';

  return <StatusChip tone="good" label={ud ? 'Informed · crypto' : 'Informed'} size={size} title={title} />;
}







// -----------------------------------------------------------
// IdentityCard
// -----------------------------------------------------------
//
// The top card: avatar, full address with copy + explorer,
// skill-tier / informed / archetype / category chips and the
// activity window.
//
// Used by:
//   - WalletProfile (below)
// -----------------------------------------------------------

function IdentityCard({ address, stats }) {

  const category = categoryLabel(stats?.top_category);

  return (
    <div className="bg-white rounded-[12px] border border-rule p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center gap-4">
      <div className="w-14 h-14 rounded-[14px] shrink-0" style={{ background: avatarGradient(address) }} aria-hidden="true" />

      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <HexId value={address} full explorer="address" className="text-[15px]" />
        </div>

        <div className="mt-2 flex flex-wrap items-center gap-2">
          <SkillTierChip tier={stats?.skill_tier} size="medium" />
          <SkillTierChip tier={stats?.skill_tier_ud} domain="ud" size="medium" />
          <InformedChip tier={stats?.details?.informed_tier} size="medium" />
          <InformedChip tier={stats?.details?.informed_tier_ud} domain="ud" size="medium" />
          <ArchetypeChip archetype={stats?.archetype} size="medium" />
          {category && <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-600">Mostly: {category}</span>}
          {stats && (
            <span className="text-[13px] text-gray-500">
              Active {formatDate(stats.first_at)} – {formatDate(stats.last_at)}
              {stats.last_at && <> · last trade {formatRelative(stats.last_at)}</>}
            </span>
          )}
        </div>
      </div>

      {stats?.computed_at && (
        <div className="text-[12.5px] text-gray-500 sm:text-right shrink-0">
          Stats computed<br className="hidden sm:block" /> {formatDateTime(stats.computed_at)}
        </div>
      )}
    </div>
  );
}







// -----------------------------------------------------------
// ResultTiles
// -----------------------------------------------------------
//
// The eight KPI tiles; PnL and ROI carry the sign in text
// and color (SignedValue); the footnote says they are net of
// the on-chain fees.
//
// Used by:
//   - WalletProfile (below)
// -----------------------------------------------------------

function ResultTiles({ stats }) {
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-1 min-[480px]:grid-cols-2 lg:grid-cols-4 gap-x-6 gap-y-5">
        <StatTile label="PnL" value={<SignedValue value={stats.pnl_resolved} />} sub="In resolved markets · net of fees" />
        <StatTile label="ROI" value={<SignedValue value={stats.roi} format="percent" />} sub={`PnL / purchases (${formatUsd(stats.usd_buy_resolved)})`} />
        <StatTile label="Win rate" value={formatPercent(stats.win_rate)} sub="Share of resolved markets with a positive PnL" />
        <StatTile label="Volume" value={formatUsd(stats.usd_vol)} title={formatUsd(stats.usd_vol, { compact: false })} sub="Sum of all trades, USD" />
        <StatTile label="Markets" value={formatNumber(stats.n_markets)} sub={`Resolved: ${formatNumber(stats.n_resolved)}`} />
        <StatTile label="Trades" value={formatNumber(stats.n_trades, { compact: true })} title={formatNumber(stats.n_trades)} sub="Fills of the orders it signed" />
        <StatTile label="Maker share" value={formatPercent(stats.maker_share)} sub="Share of volume as maker" />
        <StatTile label="Up/Down share" value={formatPercent(stats.updown_share)} sub="Share of volume in crypto Up/Down markets" />
      </div>
      <p className="m-0 px-1 text-xs text-gray-500">{PNL_FEE_NOTE}</p>
    </div>
  );
}







// -----------------------------------------------------------
// percentileText
// -----------------------------------------------------------
//
// A score percentile (details.skill_pct / informed_pct and
// their _ud twins — a share 0…1, or already 0…100) rounded
// to a whole number and read as an English ordinal before
// "percentile" (st / nd / rd / th, the teens always th);
// null when missing.
//
// Used by:
//   - ScoresPanel (below)
// -----------------------------------------------------------

function percentileText(value) {

  if (value === null || value === undefined || !Number.isFinite(Number(value))) return null;
  const pct = Math.round(Number(value) <= 1 ? Number(value) * 100 : Number(value));
  const teen = pct % 100 >= 11 && pct % 100 <= 13;
  const suffix = teen ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' })[pct % 10] ?? 'th';
  return `${pct}${suffix} percentile`;
}







// -----------------------------------------------------------
// sampleText
// -----------------------------------------------------------
//
// An informed score's sample from the details — how many
// markets and how many taker trades it stands on — or null
// when neither is there. Both counts read as plurals: a
// computed score stands on at least 20 taker trades in 5
// markets, and the sample only shows beside one.
//
// Used by:
//   - ScoresPanel (below)
// -----------------------------------------------------------

function sampleText(details, score) {

  const markets = details?.[score.markets];
  const fills = details?.[score.fills];
  const parts = [];
  if (markets !== null && markets !== undefined) parts.push(`${formatNumber(markets)} markets`);
  if (fills !== null && fills !== undefined) parts.push(`${formatNumber(fills)} taker trades`);
  return parts.length ? parts.join(' · ') : null;
}







// -----------------------------------------------------------
// ScoresPanel
// -----------------------------------------------------------
//
// The research scores — t-scores with their tier chips,
// percentiles and (informed) samples — and a collapsible
// list of the free-form score details. A score is "—" until
// computed; notes say why (nightly, the markout history).
//
// Used by:
//   - WalletProfile (below)
// -----------------------------------------------------------

function ScoresPanel({ stats }) {

  const [showDetails, setShowDetails] = useState(false);
  const present = (score) => stats[score.key] !== null && stats[score.key] !== undefined;
  const anyScore = SCORES.some(present);
  const informedPending = SCORES.filter((score) => score.kind === 'informed').every((score) => !present(score));
  const details = stats.details && typeof stats.details === 'object' ? Object.entries(stats.details) : [];

  return (
    <Panel title="Research scores" subtitle="From the trader-skill and informed-flow studies">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {SCORES.map((score) => (
          <div key={score.key} className="rounded-xl border border-gray-100 bg-gray-50/60 px-4 py-3">
            <div className="text-[13px] font-semibold text-gray-600">{score.label}</div>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <span className="text-xl font-semibold text-gray-900 tabular-nums">
                {formatScore(stats[score.key])}
              </span>
              {score.tier && <SkillTierChip tier={stats[score.tier]} domain={score.domain} />}
              {score.informedTier && <InformedChip tier={stats.details?.[score.informedTier]} domain={score.domain} />}
              {score.pct && present(score) && percentileText(stats.details?.[score.pct]) && (
                <span className="text-xs text-gray-500">{percentileText(stats.details[score.pct])}</span>
              )}
              {score.kind === 'informed' && present(score) && sampleText(stats.details, score) && (
                <span className="text-xs text-gray-500">{sampleText(stats.details, score)}</span>
              )}
            </div>
            <div className="mt-0.5 text-xs text-gray-500">{score.text}</div>
          </div>
        ))}
      </div>

      {!anyScore && (
        <p className="m-0 mt-3 text-xs text-gray-500">
          The scores are computed nightly: the skill score needs at least 20 events in resolved markets, the
          informedness score at least 20 taker trades in 5 markets.
        </p>
      )}
      {anyScore && informedPending && (
        <p className="m-0 mt-3 text-xs text-gray-500">
          The informedness scores appear once the whole markout history (trades older than ~8 d) is folded in — about
          a day; they also need at least 20 taker trades in 5 markets.
        </p>
      )}

      {details.length > 0 && (
        <div className="mt-3">
          <Button size="small" onClick={() => setShowDetails(!showDetails)} sx={{ px: 0.5, minWidth: 0 }}>
            {showDetails ? 'Hide details' : `Show score details (${details.length})`}
          </Button>
          {showDetails && (
            <dl className="m-0 mt-2 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1 text-xs">
              {details.map(([key, value]) => (
                <div key={key} className="flex justify-between gap-3 border-b border-gray-100 py-1">
                  <dt className="font-mono text-gray-500">{key}</dt>
                  <dd className="m-0 font-mono text-gray-800 text-right break-all">{typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      )}
    </Panel>
  );
}







// -----------------------------------------------------------
// WalletProfile (default export)
// -----------------------------------------------------------
//
// `detail` is the /wallets/<address> document.
//
// Used by:
//   - WalletDetail
// -----------------------------------------------------------

export default function WalletProfile({ detail }) {

  const stats = detail.stats;

  return (
    <div className="flex flex-col gap-3">
      <IdentityCard address={detail.address} stats={stats} />

      {stats ? (
        <>
          <ResultTiles stats={stats} />
          <ScoresPanel stats={stats} />
        </>
      ) : (
        <Panel>
          <EmptyState tone="pending" icon={HourglassTopRoundedIcon} title="The wallet's stats are not computed yet">
            Results, archetype and scores are recomputed nightly once the analytics aggregates are ready.
            {detail.stats_note && <span className="block mt-1 text-xs text-gray-400">API: {detail.stats_note}</span>}
          </EmptyState>
        </Panel>
      )}
    </div>
  );
}
