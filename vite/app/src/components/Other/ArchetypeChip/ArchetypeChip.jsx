// -----------------------------------------------------------
//  [*] Other — ArchetypeChip
//
//  A wallet's trader archetype (research/traders, assigned by
//  the nightly wallet-stats rebuild) as a small burgundy-
//  tinted chip whose tooltip is the archetype's rule in
//  words. insider_like is decided ex post — from a bet that
//  already won — so its chip is dashed and its tooltip
//  starts "ex post — not a signal". An archetype is a
//  description, not a state, so the chip does not use the
//  status tones.
//
//  Used by:
//    - WalletProfile — the identity chips
//    - Leaderboard — the archetype column
//    - ArchetypeSection, MarkoutSection (TraderTaxonomy) —
//      the archetype rows
// -----------------------------------------------------------

import { EMPTY } from '@/utils/format';
import { archetypeHint, archetypeLabel } from '@/utils/constants';







// -----------------------------------------------------------
// ArchetypeChip (default export)
// -----------------------------------------------------------
//
// `archetype` = the API value; `size` 'small' (table cells)
// or 'medium' (profile header); `empty` renders "—" for no
// archetype instead of nothing.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function ArchetypeChip({ archetype, size = 'small', empty = false }) {

  if (!archetype) return empty ? <span className="text-gray-400">{EMPTY}</span> : null;
  const exPost = archetype === 'insider_like';
  const small = size === 'small';

  return (
    <span
      title={archetypeHint(archetype) ?? undefined}
      className={`inline-flex items-center rounded-full font-semibold whitespace-nowrap text-primary bg-[rgba(var(--mui-palette-primary-mainChannel)/0.08)]
        ${exPost ? 'border border-dashed border-primary/50' : ''} ${small ? 'text-[11px] leading-4 px-2 py-0.5' : 'text-xs px-2.5 py-1'}`}
    >
      {archetypeLabel(archetype)}
      {exPost && <span className="ml-1 font-normal text-primary/70">· ex post</span>}
    </span>
  );
}
