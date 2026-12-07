// -----------------------------------------------------------
//  [*] Edges — TraderTaxonomy (route /edges/traders)
//
//  "Trader taxonomy": who trades on Polymarket, and
//  who funds whom — study research/traders:
//
//    - the verdict — activity and profit are extremely
//      concentrated; professional, market-making and bot flow
//      wins, retail loses; no insider edge was found
//    - four headline tiles read from the study's tables
//      (seg_archetypes, ins_longshot_fresh_stake — fetched
//      here and handed to the sections)
//    - one sticky filter (market group: outside / inside
//      crypto up/down) with jump links, then the sections:
//      PnL by archetype + the archetype profiles and rules,
//      markouts (who is informed), the insider test, every
//      result table and the report
//
//    GET /django/api/edges/traders            — the study
//    GET /django/api/edges/traders/results/*  — its tables
//
//  The archetype chips are the ones the wallet pages and the
//  leaderboard show (ArchetypeChip). Until the study is
//  published (404) the page keeps its placeholder layout.
//
//  Split into (root component last):
//
//    DEFAULT_FILTERS   — outside crypto up/down
//    GROUPS            — the market-group options
//    PLACEHOLDER_TILES — the tiles while unpublished
//    SECTIONS          — the section headings and jump links
//    VerdictCard       — the study's conclusion in prose
//    insiderStatus     — the insider tile's significance chip
//    HeadlineTiles     — the four headline numbers
//    Placeholder       — the pending card (unpublished)
//    TraderTaxonomy    — the page itself (default export)
//
//  Used by:
//    - App.jsx — route /edges/traders
// -----------------------------------------------------------

import { useState } from 'react';

import StatTile from '@/components/Admin/Widget/StatTile';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import useResultTable from '@/hooks/useResultTable';
import useStudy from '@/hooks/useStudy';
import { archetypeLabel } from '@/utils/constants';
import { EMPTY, formatNumber, formatPercent, formatSignedUsd, isMissing } from '@/utils/format';

import EdgePage from '../EdgePage/EdgePage';
import VerdictPanel, { VerdictLead, VerdictNote } from '../VerdictPanel/VerdictPanel';
import ResultTableBrowser from '../ResultTableBrowser/ResultTableBrowser';
import SectionHeading from '../SectionHeading/SectionHeading';
import StudyFilterBar from '../StudyFilterBar/StudyFilterBar';
import StudyReport from '../StudyReport/StudyReport';
import ArchetypeSection from './ArchetypeSection/ArchetypeSection';
import MarkoutSection from './MarkoutSection/MarkoutSection';
import InsiderSection from './InsiderSection/InsiderSection';


// The study's headline group: markets outside crypto up/down
const DEFAULT_FILTERS = { grp: 'other' };

// The market-group options (the study's `grp`)
const GROUPS = [
  { value: 'other', label: 'Non-Up/Down markets' },
  { value: 'updown', label: 'Crypto Up/Down markets' },
];

// The tiles while the study is unpublished
const PLACEHOLDER_TILES = [
  { label: 'Archetypes', sub: 'Trader types' },
  { label: 'Most profitable archetype', sub: 'By PnL in resolved markets' },
];

// Section anchors (ids) in page order, with their headings
const SECTIONS = {
  archetypes: { id: 'archetypes', link: 'Archetypes', kicker: 'Who wins', title: 'PnL by archetype', question: 'Which trader types earn and which fund the others — and how they are defined.' },
  markouts: { id: 'markouts', link: 'Markouts', kicker: 'Informedness', title: 'Whose trades are informed', question: 'How a trade\'s value moves after it — well before resolution.' },
  insider: { id: 'insiders', link: 'Insiders', kicker: 'Insider test', title: 'Do fresh wallets know more?', question: 'Big longshot bets by fresh wallets, and copying them.' },
  tables: { id: 'tables', link: 'Tables', kicker: 'Data', title: 'Result tables', question: 'Every table of the study, raw.' },
};







// -----------------------------------------------------------
// VerdictCard
// -----------------------------------------------------------
//
// The conclusion in plain words — qualitative on purpose;
// the numbers live in the tiles and charts.
//
// Used by:
//   - TraderTaxonomy (below)
// -----------------------------------------------------------

function VerdictCard() {
  return (
    <VerdictPanel>
      <VerdictLead>
        <b>A closed game that few win.</b> Activity and profit are extremely concentrated: less than one percent of
        wallets do most of the volume and take almost all of the profit. Professional traders, market makers and
        Up/Down bots win; active and casual retail traders lose. The groups separate well before resolution, and no
        insider edge — in fresh wallets' big longshot bets — was found.
      </VerdictLead>
      <VerdictNote>
        Archetypes are computed nightly from the wallet and market aggregates; "Insider-like" is decided ex post — it is
        not a signal. These are research results, not investment advice.
      </VerdictNote>
    </VerdictPanel>
  );
}







// -----------------------------------------------------------
// insiderStatus
// -----------------------------------------------------------
//
// What the big-bet bucket's CI says about the ratio of wins
// to price: significant when even its lower bound beats the
// price, none when even its upper bound falls short, not
// significant in between. Both bounds and the price must be
// known — a bound the study left empty, divided by the
// price, would read as 0 and claim "None" — otherwise the
// tile carries no chip.
//
// Used by:
//   - HeadlineTiles (below) — the insider tile
// -----------------------------------------------------------

function insiderStatus(row) {

  if (!row || !row.mean_q || isMissing(row.win_lo) || isMissing(row.win_hi)) return undefined;
  if (row.win_lo / row.mean_q > 1) return { tone: 'warn', label: 'Significant' };
  if (row.win_hi / row.mean_q < 1) return { tone: 'neutral', label: 'None' };
  return { tone: 'neutral', label: 'Not significant' };
}







// -----------------------------------------------------------
// HeadlineTiles
// -----------------------------------------------------------
//
// The share of profitable wallets, the biggest winner and
// loser archetype, and the insider test's big-bet ratio —
// each from the study's tables ("—" when a row is missing,
// and for a ratio whose cell is empty).
//
// Used by:
//   - TraderTaxonomy (below)
// -----------------------------------------------------------

function HeadlineTiles({ profiles, insider }) {

  const rows = profiles.rows;
  const wallets = rows.reduce((sum, row) => sum + row.wallets, 0);
  const profitable = wallets ? rows.reduce((sum, row) => sum + row.wallets * row.share_profitable, 0) / wallets : null;
  const sorted = [...rows].sort((a, b) => b.pnl_total - a.pnl_total);
  const [best, worst] = [sorted[0], sorted[sorted.length - 1]];
  const big = insider.rows.find((row) => row.grp === 'other' && String(row.fresh) === 'True' && row.stake_b === '10k+');


  return (
    <div className="grid grid-cols-1 min-[480px]:grid-cols-2 xl:grid-cols-4 gap-x-6 gap-y-5">
      <StatTile
        label="Profitable wallets"
        value={profitable === null ? EMPTY : formatPercent(profitable)}
        sub={wallets ? `of ${formatNumber(wallets, { compact: true })} wallets in resolved markets` : 'In resolved markets'}
        loading={profiles.loading}
      />
      <StatTile
        label="Biggest earner"
        value={best ? formatSignedUsd(best.pnl_total) : EMPTY}
        sub={best ? `${archetypeLabel(best.archetype)} · ${formatPercent(best.wallet_share, { digits: 2 })} of wallets, ${formatPercent(best.vol_share)} of volume · all markets` : EMPTY}
        loading={profiles.loading}
      />
      <StatTile
        label="Biggest loser"
        value={worst ? formatSignedUsd(worst.pnl_total) : EMPTY}
        sub={worst ? `${archetypeLabel(worst.archetype)} · ${formatPercent(worst.wallet_share)} of wallets · all markets` : EMPTY}
        loading={profiles.loading}
      />
      <StatTile
        label="Insider test"
        value={big && !isMissing(big.win_over_q) ? big.win_over_q.toFixed(2) : EMPTY}
        sub={big ? `wins / price of fresh wallets' ≥ $10k longshot bets (1 — fair)` : 'Wins / price'}
        status={insiderStatus(big)}
        loading={insider.loading}
      />
    </div>
  );
}







// -----------------------------------------------------------
// Placeholder
// -----------------------------------------------------------
//
// The layout while the study is unpublished.
//
// Used by:
//   - TraderTaxonomy (below) — EdgePage's placeholder
// -----------------------------------------------------------

function Placeholder() {
  return (
    <ChartCard title="Who wins and who loses" subtitle="PnL in resolved markets by archetype" status="pending" height={300}>
      <BarChart data={[]} categoryKey="label" series={[{ key: 'pnl', name: 'PnL' }]} orientation="horizontal" diverging />
    </ChartCard>
  );
}







// -----------------------------------------------------------
// TraderTaxonomy (default export)
// -----------------------------------------------------------
//
// Loads the study and the two tables shared by the tiles and
// the sections, holds the filter, lays the sections out.
//
// Used by:
//   - App.jsx — route /edges/traders
// -----------------------------------------------------------

export default function TraderTaxonomy() {

  const study = useStudy('traders');
  const ready = study.state === 'ready' ? 'traders' : null;
  const profiles = useResultTable(ready, 'seg_archetypes');
  const insider = useResultTable(ready, 'ins_longshot_fresh_stake');
  const [filters, setFilters] = useState(DEFAULT_FILTERS);


  return (
    <EdgePage sectionKey="traders" study={study} tiles={PLACEHOLDER_TILES} placeholder={<Placeholder />}>
      <VerdictCard />
      <HeadlineTiles profiles={profiles} insider={insider} />

      <div className="flex flex-col gap-4">
        <StudyFilterBar sections={Object.values(SECTIONS)}>
          <FilterSelect label="Markets" value={filters.grp} onChange={(grp) => setFilters({ grp })} options={GROUPS} width={260} />
        </StudyFilterBar>

        <SectionHeading section={SECTIONS.archetypes} />
        <ArchetypeSection filters={filters} profiles={profiles} />

        <SectionHeading section={SECTIONS.markouts} />
        <MarkoutSection filters={filters} />

        <SectionHeading section={SECTIONS.insider} />
        <InsiderSection filters={filters} table={insider} />

        <SectionHeading section={SECTIONS.tables} />
        {study.doc && <ResultTableBrowser study={study.doc.study} results={study.doc.results} />}
      </div>

      {study.doc && <StudyReport doc={study.doc} />}
    </EdgePage>
  );
}
