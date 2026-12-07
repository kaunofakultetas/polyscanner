// -----------------------------------------------------------
//  [*] Edges — SmartMoney (route /edges/smart-money)
//
//  "Smart money": is trader skill real, does it persist,
//  and how to measure it at decision time — study
//  research/skill (its score is the skill_score the wallet
//  pages and the leaderboard show):
//
//    - the verdict — a closed game with a small group of
//      winners; skill is real but held by a minority, persists
//      weakly out of sample and is mostly spread capture, so
//      as a signal about outcomes it is weak
//    - four headline tiles read from the study's tables
//      (q1_summary, q1_concentration, q2_luck_rest,
//      q3_topn_rest)
//    - one sticky filter (universe: outside / inside crypto
//      up/down) with jump links, then the sections: who funds
//      whom, skill vs luck + sample size, persistence and the
//      top wallets, every result table and the report
//
//    GET /django/api/edges/skill            — the study
//    GET /django/api/edges/skill/results/*  — its tables
//
//  Until the study is published (404) the page keeps its
//  placeholder layout.
//
//  Split into (root component last):
//
//    DEFAULT_FILTERS   — outside crypto up/down
//    UNIVERSES         — the universe options
//    PLACEHOLDER_TILES — the tiles while unpublished
//    SECTIONS          — the section headings and jump links
//    VerdictCard       — the study's conclusion in prose
//    medianUsd         — the median wallet PnL in dollars
//    HeadlineTiles     — the four headline numbers
//    Placeholder       — the pending card (unpublished)
//    SmartMoney        — the page itself (default export)
//
//  Used by:
//    - App.jsx — route /edges/smart-money
// -----------------------------------------------------------

import { useState } from 'react';

import StatTile from '@/components/Admin/Widget/StatTile';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import useResultTable from '@/hooks/useResultTable';
import useStudy from '@/hooks/useStudy';
import { EMPTY, formatNumber, formatPercent, isMissing } from '@/utils/format';

import EdgePage from '../EdgePage/EdgePage';
import VerdictPanel, { VerdictLead, VerdictNote } from '../VerdictPanel/VerdictPanel';
import ResultTableBrowser from '../ResultTableBrowser/ResultTableBrowser';
import SectionHeading from '../SectionHeading/SectionHeading';
import StudyFilterBar from '../StudyFilterBar/StudyFilterBar';
import StudyReport from '../StudyReport/StudyReport';
import FundingSection from './FundingSection/FundingSection';
import LuckSection from './LuckSection/LuckSection';
import PersistenceSection from './PersistenceSection/PersistenceSection';


// The study's headline universe: markets outside crypto up/down
const DEFAULT_FILTERS = { universe: 'rest' };

// The universe options (the tables' _rest / _updown suffix)
const UNIVERSES = [
  { value: 'rest', label: 'Non-Up/Down markets' },
  { value: 'updown', label: 'Crypto Up/Down markets' },
];

// The tiles while the study is unpublished
const PLACEHOLDER_TILES = [
  { label: 'Skill persistence', sub: 'Rank correlation between periods' },
  { label: 'Top wallets\' ROI later', sub: 'Out-of-sample result' },
];

// Section anchors (ids) in page order, with their headings
const SECTIONS = {
  funding: { id: 'funding', link: 'Who funds whom', kicker: 'Q1', title: 'A closed game', question: 'Which wallets lose and which earn — by volume and by maker share.' },
  luck: { id: 'luck', link: 'Skill or luck', kicker: 'Q2', title: 'Is the skill real?', question: 'How many wallets beat what luck alone would produce, and how much history it takes to see skill.' },
  persistence: { id: 'persistence', link: 'Persistence', kicker: 'Q3', title: 'Does skill persist?', question: 'How the top wallets by score do the next quarter, and their current list.' },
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
//   - SmartMoney (below)
// -----------------------------------------------------------

function VerdictCard() {
  return (
    <VerdictPanel>
      <VerdictLead>
        <b>Skill is real but rare — and a weak signal about outcomes.</b> The market is a closed game: total profit is
        about zero, and small wallets and pure takers fund a small group of winners. Only a minority of wallets have
        real skill; the score ranks next-quarter results in the right direction, but weakly and only for wallets with a
        long history, and most of the persistent skill is market making and spread capture, not predicting outcomes.
      </VerdictLead>
      <VerdictNote>
        The skill score on the wallet pages and the leaderboard is this study's t-statistic; the tiers are percentiles
        among the wallets rated overnight. These are research results, not investment advice.
      </VerdictNote>
    </VerdictPanel>
  );
}







// -----------------------------------------------------------
// medianUsd
// -----------------------------------------------------------
//
// The median wallet PnL in dollars and cents with the true
// minus (none for one that rounds to zero), or "—" when the
// summary leaves it empty — read as 0 it would claim a
// break-even median the study never reported.
//
// Used by:
//   - HeadlineTiles (below) — the profitable-wallets tile
// -----------------------------------------------------------

function medianUsd(value) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);
  const body = Math.abs(amount).toFixed(2);
  return amount < 0 && Number(body) !== 0 ? `−$${body}` : `$${body}`;
}







// -----------------------------------------------------------
// HeadlineTiles
// -----------------------------------------------------------
//
// The share of profitable wallets, the concentration of
// profits, the share of genuinely skilled wallets and the
// top-1,000's hold-out return — outside crypto up/down,
// each from the study's tables ("—" when a row is missing,
// and for a Gini whose cell is empty).
//
// Used by:
//   - SmartMoney (below)
// -----------------------------------------------------------

function HeadlineTiles({ summary, concentration, luck, topn }) {

  const rest = summary.rows.find((row) => row.universe === 'rest');
  const profits = concentration.rows.find((row) => row.universe === 'rest' && row.what === 'profits');
  const all = luck.rows.find((row) => row.null === 'B_bootstrap' && row.stratum === 'all');
  const hold = topn.rows.find((row) => row.score === 'tstat_roi_g' && row.top_n === 1000 && row.period === 'holdout');
  const pct = (value, digits = 1) => formatPercent(value, { digits });


  return (
    <div className="grid grid-cols-1 min-[480px]:grid-cols-2 xl:grid-cols-4 gap-x-6 gap-y-5">
      <StatTile
        label="Profitable wallets"
        value={rest ? pct(rest.share_profitable) : EMPTY}
        sub={rest ? `of ${formatNumber(rest.wallets, { compact: true })} · median ${medianUsd(rest.pnl_median)}` : 'Non-Up/Down'}
        loading={summary.loading}
      />
      <StatTile
        label="Profit concentration"
        value={profits && !isMissing(profits.gini) ? `Gini ${profits.gini.toFixed(3)}` : EMPTY}
        sub={profits ? `the top 1% of winners take ${pct(profits.top1pct, 0)} of the profit` : 'Profit distribution'}
        loading={concentration.loading}
      />
      <StatTile
        label="Genuinely skilled"
        value={all ? pct(all['pi_plus_0.05']) : EMPTY}
        sub={all ? `of wallets (FDR ${pct(all['fdr_plus_0.05'], 0)}); reliably unskilled ${pct(all['pi_minus_0.2'], 0)}` : 'Barras–Scaillet–Wermers'}
        loading={luck.loading}
      />
      <StatTile
        label="Top 1,000 next quarter"
        value={hold ? formatPercent(hold.roi, { digits: 2, signed: true }) : EMPTY}
        sub={hold ? `ROI in the 2026 hold-out [${formatPercent(hold.roi_lo, { digits: 2, signed: true })}, ${formatPercent(hold.roi_hi, { digits: 2, signed: true })}] · before fees` : 'Recommended score'}
        loading={topn.loading}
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
//   - SmartMoney (below) — EdgePage's placeholder
// -----------------------------------------------------------

function Placeholder() {
  return (
    <ChartCard title="Who funds whom" subtitle="PnL by wallet tier" status="pending" height={300}>
      <BarChart data={[]} categoryKey="label" series={[{ key: 'pnl', name: 'PnL' }]} orientation="horizontal" diverging />
    </ChartCard>
  );
}







// -----------------------------------------------------------
// SmartMoney (default export)
// -----------------------------------------------------------
//
// Loads the study and the four tables of the tiles, holds
// the universe filter, lays the sections out.
//
// Used by:
//   - App.jsx — route /edges/smart-money
// -----------------------------------------------------------

export default function SmartMoney() {

  const study = useStudy('skill');
  const ready = study.state === 'ready' ? 'skill' : null;
  const summary = useResultTable(ready, 'q1_summary');
  const concentration = useResultTable(ready, 'q1_concentration');
  const luck = useResultTable(ready, 'q2_luck_rest');
  const topn = useResultTable(ready, 'q3_topn_rest');
  const [filters, setFilters] = useState(DEFAULT_FILTERS);


  return (
    <EdgePage sectionKey="smart-money" study={study} tiles={PLACEHOLDER_TILES} placeholder={<Placeholder />}>
      <VerdictCard />
      <HeadlineTiles summary={summary} concentration={concentration} luck={luck} topn={topn} />

      <div className="flex flex-col gap-4">
        <StudyFilterBar sections={Object.values(SECTIONS)}>
          <FilterSelect label="Markets" value={filters.universe} onChange={(universe) => setFilters({ universe })} options={UNIVERSES} width={260} />
        </StudyFilterBar>

        <SectionHeading section={SECTIONS.funding} />
        <FundingSection filters={filters} />

        <SectionHeading section={SECTIONS.luck} />
        <LuckSection filters={filters} />

        <SectionHeading section={SECTIONS.persistence} />
        <PersistenceSection filters={filters} />

        <SectionHeading section={SECTIONS.tables} />
        {study.doc && <ResultTableBrowser study={study.doc.study} results={study.doc.results} />}
      </div>

      {study.doc && <StudyReport doc={study.doc} />}
    </EdgePage>
  );
}
