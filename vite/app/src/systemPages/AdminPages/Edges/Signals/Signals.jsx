// -----------------------------------------------------------
//  [*] Edges — Signals (route /edges/signals)
//
//  "Signals": does skilled / informed wallet flow predict
//  outcomes beyond the price? The signals study, presented as
//  what it found — ANALYTICS, NOT A STRATEGY:
//
//    - the verdict — skill persists weakly; flow adds a little
//      information beyond price + tape, almost all where the
//      price is stale; every trading rule loses after costs
//      out of sample; the information half-life is minutes
//    - six headline tiles, every number read from the study's
//      tables (skill_persistence, robustness, freshness,
//      backtest_summary, decay — fetched here and handed to
//      the sections that chart them)
//    - the live smart-money scanner (GET /django/api/signals)
//      with the research verdict on top
//    - one sticky filter row (family R / T / U × TEST / VALID)
//      with jump links, then the sections: where the flow
//      helps (freshness — the key chart), the model ladder,
//      the flow features, skill persistence, decay, the
//      backtest, robustness, every result table (the *_naive
//      first runs left out — a documented mistake) and the
//      report
//
//    GET /django/api/edges/signals            — the study
//    GET /django/api/edges/signals/results/*  — its tables
//
//  Until the study is published (404) the page shows the
//  scanner and the pending cards (EdgePage).
//
//  Split into (root component last):
//
//    DEFAULT_FILTERS   — R daily scans, TEST
//    PLACEHOLDER_TILES — the tiles while unpublished
//    SECTIONS          — the section headings and jump links
//    pct               — a ROI as a signed percent
//    VerdictCard       — the study's conclusion in words
//    HeadlineTiles     — the six headline numbers
//    StudyFilters      — the sticky family / period row
//    Placeholder       — the scanner + pending cards
//    Signals           — the page itself (default export)
//
//  Used by:
//    - App.jsx — route /edges/signals
// -----------------------------------------------------------

import { useState } from 'react';

import StatTile from '@/components/Admin/Widget/StatTile';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import useResultTable from '@/hooks/useResultTable';
import useStudy from '@/hooks/useStudy';
import { EMPTY, formatPercent } from '@/utils/format';

import EdgePage from '../EdgePage/EdgePage';
import VerdictPanel, { VerdictLead, VerdictNote } from '../VerdictPanel/VerdictPanel';
import ResultTableBrowser from '../ResultTableBrowser/ResultTableBrowser';
import SectionHeading from '../SectionHeading/SectionHeading';
import StudyFilterBar from '../StudyFilterBar/StudyFilterBar';
import StudyReport from '../StudyReport/StudyReport';
import { formatLogLoss } from '../edgeLabels';
import { CHOSEN_SKILL, FAMILIES, SPLITS, halfLifeText } from './signalsLabels';
import ScannerSection from './ScannerSection/ScannerSection';
import FreshnessSection from './FreshnessSection/FreshnessSection';
import ForecastSection from './ForecastSection/ForecastSection';
import FlowSection from './FlowSection/FlowSection';
import SkillSection from './SkillSection/SkillSection';
import DecaySection from './DecaySection/DecaySection';
import BacktestSection from './BacktestSection/BacktestSection';
import RobustnessSection from './RobustnessSection/RobustnessSection';


// The study's headline setting: daily scans, out of sample
const DEFAULT_FILTERS = { fam: 'R', split: 'test' };

// The tiles while the study is unpublished
const PLACEHOLDER_TILES = [
  { label: 'Skill persistence', sub: 'Whether past results repeat' },
  { label: 'Flow contribution', sub: 'How much the forecast improves beyond the price' },
  { label: 'Trading test', sub: 'Return after costs, out of sample' },
  { label: 'Information half-life', sub: 'How fast the price absorbs it' },
];

// Section anchors (ids) in page order, with their headings
const SECTIONS = {
  scanner: { id: 'scanner', link: 'Scanner', kicker: 'Live', title: 'Where the skilled wallets stand now', question: 'The skilled wallets\' positions and flows in live markets — recomputed every hour.' },
  freshness: { id: 'freshness', link: 'Freshness', kicker: 'Key chart', title: 'Where the flow helps', question: 'The flow\'s contribution to the forecast, by how long the market has gone without a trade.' },
  forecast: { id: 'forecast', link: 'Forecast', kicker: 'Forecast quality', title: 'What each layer adds', question: 'Price → recalibrated price → + the market\'s tape → + wallet flow, out of sample.' },
  flow: { id: 'flow', link: 'Flow', kicker: 'Features', title: 'What each flow means', question: 'Each flow feature on its own, at the same price, and without any model.' },
  skill: { id: 'skill', link: 'Skill', kicker: 'Skill', title: 'Does skill persist?', question: 'Whether the wallets that earned before keep earning later.' },
  decay: { id: 'decay', link: 'Decay', kicker: 'Latency', title: 'How fast the information is priced in', question: 'How much edge is left for someone who follows the skilled wallets a minute, five minutes or an hour later.' },
  backtest: { id: 'test', link: 'Trading test', kicker: 'Trading', title: 'Can it make money?', question: 'Every rule uses only information known before the decision and trades at a real price, fee included.' },
  robustness: { id: 'robustness', link: 'Robustness', kicker: 'Robustness', title: 'Is the result robust?', question: 'Other skilled sets, skill-only or generic-only flow, a walk-forward test.' },
  tables: { id: 'tables', link: 'Tables', kicker: 'Data', title: 'Result tables', question: 'Every table of the study, raw (the flawed first *_naive runs left out).' },
};







// -----------------------------------------------------------
// pct
// -----------------------------------------------------------
//
// A ROI or relative change as a signed percent, two decimals.
//
// Used by:
//   - HeadlineTiles (below)
// -----------------------------------------------------------

function pct(value, digits = 2) {
  return formatPercent(value, { digits, signed: true });
}







// -----------------------------------------------------------
// VerdictCard
// -----------------------------------------------------------
//
// The conclusion in plain words — qualitative on purpose:
// the numbers live in the tiles and charts, read from the
// data.
//
// Used by:
//   - Signals (below)
// -----------------------------------------------------------

function VerdictCard() {
  return (
    <VerdictPanel>
      <VerdictLead>
        <b>Analytics, not a strategy.</b> The skilled wallets' flow adds a little information beyond the price — but almost
        only in markets that have gone a long time without a trade; where the market is active, the price already reflects
        the flow. Skill persists, but weakly. No trading rule — neither the model's nor "follow the skilled" — makes money
        out of sample after costs, and the information is priced in within a few minutes (within seconds in sports and
        crypto).
      </VerdictLead>
      <VerdictNote>
        Recommendation: the skill score and the market flow panel — as analytics; the model's probability — as a fair-value
        estimate for quiet markets (with a freshness tag), not as a trading signal. These are research results, not
        investment advice.
      </VerdictNote>
    </VerdictPanel>
  );
}







// -----------------------------------------------------------
// HeadlineTiles
// -----------------------------------------------------------
//
// The six headline numbers, each looked up in the study's
// tables at the headline setting (R daily scans, TEST; "—"
// when a row is missing): the Spearman range of skill
// persistence, the top-5 % tier's future ROI, the flow's
// increment beyond price + tape, the same in stale markets,
// the skilled-flow rule's ROI after costs and the half-life
// of the skilled wallets' information.
//
// Used by:
//   - Signals (below)
// -----------------------------------------------------------

function HeadlineTiles({ skill, robustness, freshness, backtest, decay }) {

  const spearmans = skill.rows.map((row) => row.spearman).filter((value) => value !== null && value !== undefined);
  const latest = skill.rows
    .filter((row) => Number(row.v0) === CHOSEN_SKILL.v0 && Number(row.cap) === CHOSEN_SKILL.cap && Number(row.n_min) === CHOSEN_SKILL.n_min)
    .sort((a, b) => String(b.split).localeCompare(String(a.split)))[0];

  const flow = robustness.rows.find((row) => row.fam === 'R' && row.variant === 'main' && String(row.split) === 'test' && row.ref === 'gb_meta');
  const bucket = (stale) => freshness.rows.find((row) => row.fam === 'R' && row.split === 'test' && row.stale === stale && row.increment === 'flow');
  const [stale, fresh] = [bucket('>24h'), bucket('<=5m')];

  const rules = backtest.rows.filter((row) => row.fam === 'R' && Number(row.fee) === 0.01);
  const follow = rules.find((row) => row.strategy === 'flow:fl_top_24h');
  const bench = rules.filter((row) => row.strategy.startsWith('flow:bench')).map((row) => row.roi).sort((a, b) => a - b);

  const decayOf = (domain, slice) => decay.rows.find((row) => row.domain === domain && row.group === 'top' && row.slice === slice && row.weight === 'trade');
  const [main, sports, updown] = [decayOf('main', 'all'), decayOf('main', 'cat=sports'), decayOf('crypto_updown', 'all')];


  return (
    <div className="grid grid-cols-1 min-[480px]:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-x-6 gap-y-5">
      <StatTile
        label="Skill persistence"
        value={spearmans.length ? `${Math.min(...spearmans).toFixed(2)}–${Math.max(...spearmans).toFixed(2)}` : EMPTY}
        sub="Spearman: past skill vs future ROI · 27 variants × 3 dates"
        loading={skill.loading}
      />
      <StatTile
        label="Top 5% future ROI"
        value={latest ? pct(latest.top5_roi) : EMPTY}
        sub={latest ? `all eligible ${pct(latest.all_roi)}, bottom 5% ${pct(latest.bot5_roi)} · ${String(latest.split).slice(0, 7)}` : 'New positions over the next 6 months'}
        loading={skill.loading}
      />
      <StatTile
        label="Flow beyond price"
        value={flow ? pct(flow.d_ll_rel) : EMPTY}
        sub={flow ? `log-loss ${formatLogLoss(flow.d_ll)} [${formatLogLoss(flow.d_ll_lo)}, ${formatLogLoss(flow.d_ll_hi)}] · R · TEST` : 'Change in log-loss'}
        loading={robustness.loading}
      />
      <StatTile
        label="In stale markets"
        value={stale ? formatLogLoss(stale.d_ll) : EMPTY}
        sub={stale && fresh ? `log-loss with no trade for > 24 h (${formatPercent(stale.share, { digits: 0 })} of rows); ≤ 5 min — ${formatLogLoss(fresh.d_ll)}` : 'Flow contribution by the price\'s age'}
        loading={freshness.loading}
      />
      <StatTile
        label="Follow the skilled"
        value={follow ? pct(follow.roi, 1) : EMPTY}
        sub={follow ? `ROI after costs [${pct(follow.roi_lo, 1)}, ${pct(follow.roi_hi, 1)}] · TEST${bench.length ? ` · random ${pct(bench[0], 0)}…${pct(bench[bench.length - 1], 0)}` : ''}` : 'ROI after costs'}
        status={follow ? (follow.roi_hi < 0 ? { tone: 'bad', label: 'Losing' } : { tone: 'neutral', label: 'Not significant' }) : undefined}
        loading={backtest.loading}
      />
      <StatTile
        label="Information half-life"
        value={halfLifeText(main?.half_life_s) ?? EMPTY}
        sub={`skilled trades · sports ${halfLifeText(sports?.half_life_s) ?? EMPTY}, crypto Up/Down ${halfLifeText(updown?.half_life_s) ?? EMPTY}`}
        loading={decay.loading}
      />
    </div>
  );
}







// -----------------------------------------------------------
// StudyFilters
// -----------------------------------------------------------
//
// The page's filter bar: the decision family and the period,
// plus the jump links to every section. The scanner, skill,
// decay and backtest sections have their own controls.
//
// Used by:
//   - Signals (below)
// -----------------------------------------------------------

function StudyFilters({ filters, onChange }) {

  const family = FAMILIES.find((option) => option.value === filters.fam);
  const period = SPLITS.find((option) => option.value === filters.split);

  return (
    <StudyFilterBar sections={Object.values(SECTIONS).filter((section) => section.id !== 'scanner')}>
      <FilterSelect label="Decision family" value={filters.fam} onChange={(fam) => onChange({ fam })} options={FAMILIES.map(({ value, label }) => ({ value, label }))} width={260} hint={family?.hint} />
      <FilterSelect label="Period" value={filters.split} onChange={(split) => onChange({ split })} options={SPLITS.map(({ value, label }) => ({ value, label }))} width={310} hint={period?.hint} />
    </StudyFilterBar>
  );
}







// -----------------------------------------------------------
// Placeholder
// -----------------------------------------------------------
//
// While the study is unpublished: the live scanner (it does
// not depend on the study) and the key chart, pending.
//
// Used by:
//   - Signals (below) — EdgePage's placeholder
// -----------------------------------------------------------

function Placeholder() {
  return (
    <>
      <ScannerSection />
      <ChartCard title="Where the flow helps: by the age of the last trade" subtitle="Δ log-loss from adding the wallet flow" status="pending" height={300}>
        <BarChart data={[]} categoryKey="label" series={[{ key: 'flow', name: 'Flow' }]} reference={{ value: 0 }} />
      </ChartCard>
    </>
  );
}







// -----------------------------------------------------------
// Signals (default export)
// -----------------------------------------------------------
//
// Loads the study and the five tables shared by the tiles
// and the sections, holds the filter row, lays the sections
// out.
//
// Used by:
//   - App.jsx — route /edges/signals
// -----------------------------------------------------------

export default function Signals() {

  const study = useStudy('signals');
  const ready = study.state === 'ready' ? 'signals' : null;

  const skill = useResultTable(ready, 'skill_persistence');
  const robustness = useResultTable(ready, 'robustness');
  const freshness = useResultTable(ready, 'freshness');
  const backtest = useResultTable(ready, 'backtest_summary');
  const decay = useResultTable(ready, 'decay');

  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const updateFilters = (patch) => setFilters((previous) => ({ ...previous, ...patch }));

  // Every table but the *_naive runs; a listed table without a
  // text name (a broken study document) is no such run — it
  // stays in the list instead of taking the page down
  const results = (study.doc?.results ?? []).filter((result) => !String(result.name).endsWith('_naive'));


  return (
    <EdgePage sectionKey="signals" study={study} tiles={PLACEHOLDER_TILES} placeholder={<Placeholder />}>
      <VerdictCard />
      <HeadlineTiles skill={skill} robustness={robustness} freshness={freshness} backtest={backtest} decay={decay} />

      <SectionHeading section={SECTIONS.scanner} />
      <ScannerSection />

      <div className="flex flex-col gap-4">
        <StudyFilters filters={filters} onChange={updateFilters} />

        <SectionHeading section={SECTIONS.freshness} />
        <FreshnessSection filters={filters} freshness={freshness} />

        <SectionHeading section={SECTIONS.forecast} />
        <ForecastSection filters={filters} robustness={robustness} />

        <SectionHeading section={SECTIONS.flow} />
        <FlowSection filters={filters} />

        <SectionHeading section={SECTIONS.skill} />
        <SkillSection skill={skill} />

        <SectionHeading section={SECTIONS.decay} />
        <DecaySection decay={decay} />

        <SectionHeading section={SECTIONS.backtest} />
        <BacktestSection filters={filters} summary={backtest} />

        <SectionHeading section={SECTIONS.robustness} />
        <RobustnessSection filters={filters} robustness={robustness} />

        <SectionHeading section={SECTIONS.tables} />
        {study.doc && <ResultTableBrowser study={study.doc.study} results={results} />}
      </div>

      {study.doc && <StudyReport doc={study.doc} />}
    </EdgePage>
  );
}
