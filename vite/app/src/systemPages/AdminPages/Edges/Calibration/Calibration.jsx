// -----------------------------------------------------------
//  [*] Edges — Calibration (route /edges/calibration)
//
//  "Calibration and biases": is Polymarket's price a
//  calibrated probability, and where is it systematically
//  wrong? The calibration study, presented honestly:
//
//    - the verdict — well calibrated; a mild favorite–longshot
//      bias and a "Yes" premium exist; no rule survives
//      realistic costs out of sample
//    - headline tiles, every number read from the study's own
//      tables (calib_scores, yes_bias, strategy_cells)
//    - live deviations — the recalibration applied to what
//      trades now (information, not a signal)
//    - one filter row (scope × anchor × price construction)
//      scoping every chart below it: the reliability diagram,
//      scores per horizon, returns per price, the "Yes" bias,
//      the trend, then the strategy verdict and the report
//
//    GET /django/api/edges/calibration            — the study
//    GET /django/api/edges/calibration/results/*  — its tables
//    GET /django/api/edges/calibration/live       — live table
//
//  Until the study is published (404) the page keeps its
//  placeholder layout (EdgePage).
//
//  Split into (root component last):
//
//    DEFAULT_FILTERS  — pooled markets, E−24 h, pit price
//    PLACEHOLDER_TILES — the tiles while unpublished
//    fitAnchor        — keeps the anchor valid for the scope
//    VerdictCard      — the study's conclusion in prose
//    HeadlineTiles    — the six headline numbers
//    StudyFilters     — the sticky scope / anchor / price row
//    Placeholder      — the pending cards (unpublished)
//    Calibration      — the page itself (default export)
// -----------------------------------------------------------

import { useState } from 'react';

import StatTile from '@/components/Admin/Widget/StatTile';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import CalibrationChart from '@/components/Charts/CalibrationChart/CalibrationChart';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import useResultTable from '@/hooks/useResultTable';
import useStudy from '@/hooks/useStudy';
import { EMPTY, formatNumber, formatPp } from '@/utils/format';

import EdgePage from '../EdgePage/EdgePage';
import VerdictPanel, { VerdictLead, VerdictNote } from '../VerdictPanel/VerdictPanel';
import StudyReport from '../StudyReport/StudyReport';
import { ANCHORS, SCOPES, SOURCES, isUpdownScope, optionsFor } from '../edgeLabels';
import LiveDeviations from './LiveDeviations/LiveDeviations';
import ReliabilitySection from './ReliabilitySection/ReliabilitySection';
import HorizonScores from './HorizonScores/HorizonScores';
import LongshotReturns from './LongshotReturns/LongshotReturns';
import YesBias from './YesBias/YesBias';
import CalibrationTrend from './CalibrationTrend/CalibrationTrend';
import StrategyVerdict from './StrategyVerdict/StrategyVerdict';


// The study's headline setting: pooled non-up/down markets,
// 24 h before the scheduled end (knowable), pit price
const DEFAULT_FILTERS = { scope: 'all_ex_updown', anchor: 'E24h', src: 'pit' };

// The tiles while the study is unpublished
const PLACEHOLDER_TILES = [
  { label: 'Brier score', sub: 'Forecast error' },
  { label: 'Calibration slope', sub: '1 = perfect calibration' },
  { label: '"Yes" bias', sub: 'Price minus realized frequency' },
  { label: 'Sample size', sub: 'Number of resolved markets' },
];







// -----------------------------------------------------------
// fitAnchor
// -----------------------------------------------------------
//
// Up/down windows are measured with the W anchors, every
// other scope with E / T / L — switching the scope moves the
// anchor to the family's headline one when needed.
//
// Used by:
//   - Calibration (below) — every filter change
// -----------------------------------------------------------

function fitAnchor(scope, anchor) {

  const updown = isUpdownScope(scope);
  const windowAnchor = anchor.startsWith('W');
  if (updown && !windowAnchor) return 'W10';
  if (!updown && windowAnchor) return 'E24h';
  return anchor;
}







// -----------------------------------------------------------
// VerdictCard
// -----------------------------------------------------------
//
// The conclusion in plain words — qualitative on purpose:
// the numbers live in the tiles and charts, read from the
// data, so a re-run of the study cannot leave this text
// stale.
//
// Used by:
//   - Calibration (below)
// -----------------------------------------------------------

function VerdictCard() {
  return (
    <VerdictPanel>
      <VerdictLead>
        <b>Polymarket's price is, by and large, a well-calibrated probability.</b> The deviations are real but small
        (1–2 pp): a mild favorite–longshot bias and an overpriced "Yes" in binary Yes / No markets. No pre-registered
        trading rule passed the out-of-sample test with realistic costs, and the Up/Down "late favorite" profit turned
        out to be an illusion of stale prices.
      </VerdictLead>
      <VerdictNote>
        These are research results, not investment advice. Prices are checked at a moment known in advance (24 h
        before the scheduled end) unless another one is chosen.
      </VerdictNote>
    </VerdictPanel>
  );
}







// -----------------------------------------------------------
// HeadlineTiles
// -----------------------------------------------------------
//
// Brier, skill, ECE (pooled, E−24 h, all rows), the pit
// recalibration slope, the "Yes" bias of binary Yes/No
// markets and the strict rule scan — each looked up in the
// study's tables, "—" if a row is missing.
//
// Used by:
//   - Calibration (below)
// -----------------------------------------------------------

function HeadlineTiles({ scores, yesBias, cells }) {

  const pooled = (src) => scores.rows.find((row) => row.scope === 'all_ex_updown' && row.anchor === 'E24h' && row.src === src);
  const any = pooled('any');
  const pit = pooled('pit');
  const yes = yesBias.rows.find((row) => (
    row.measure === 'mean(p1 - win1)' && row.qbin_label === 'ALL' && row.scope === 'all_ex_updown'
    && row.anchor === 'E24h' && row.atype === 'yes_no' && row.neg_risk === 'binary' && row.src === 'any'
  ));
  const scanned = cells.rows.filter((row) => row.family === 'main');
  const passed = scanned.filter((row) => String(row.keep) === 'True').length;

  const two = (value) => (value === null || value === undefined ? EMPTY : Number(value).toFixed(2));
  const three = (value) => (value === null || value === undefined ? EMPTY : Number(value).toFixed(3));


  return (
    <div className="grid grid-cols-1 min-[480px]:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-x-6 gap-y-5">
      <StatTile
        label="Brier score"
        value={three(any?.brier)}
        sub={any ? `[${three(any.brier_lo)}–${three(any.brier_hi)}] · base rate ${three(any.brier_clim)} · ${formatNumber(any.n)} markets` : 'E−24 h'}
        loading={scores.loading}
      />
      <StatTile
        label="Forecast skill"
        value={two(any?.bss)}
        sub="Brier improvement over the base rate (1 — perfect)"
        loading={scores.loading}
      />
      <StatTile
        label="Calibration error"
        value={any ? formatPp(any.ece_bc) : EMPTY}
        sub={any ? `ECE [${formatPp(any.ece_lo)}–${formatPp(any.ece_hi)}]` : 'ECE'}
        loading={scores.loading}
      />
      <StatTile
        label="Slope (pit price)"
        value={two(pit?.slope)}
        sub={pit ? `[${two(pit.slope_lo)}–${two(pit.slope_hi)}] · > 1 — a mild favorite bias` : '1 = perfect calibration'}
        loading={scores.loading}
      />
      <StatTile
        label='"Yes" bias'
        value={yes ? formatPp(yes.diff, { signed: true }) : EMPTY}
        sub={yes ? `[${formatPp(yes.lo, { signed: true })}, ${formatPp(yes.hi, { signed: true })}] · Yes / No markets` : 'Yes / No markets'}
        loading={yesBias.loading}
      />
      <StatTile
        label="Rules after costs"
        value={scanned.length ? `${formatNumber(passed)} of ${formatNumber(scanned.length)}` : EMPTY}
        sub="Passed the strict out-of-sample test"
        status={scanned.length ? (passed ? { tone: 'warn', label: 'Some' } : { tone: 'neutral', label: 'None' }) : undefined}
        loading={cells.loading}
      />
    </div>
  );
}







// -----------------------------------------------------------
// StudyFilters
// -----------------------------------------------------------
//
// The one filter row of the study charts — sticky at the top
// of the scrolling content from `lg` up (on a phone the three
// wrapped selects would cover the screen): which markets, at
// which moment, with which price. The anchor list follows the scope family
// (W anchors for up/down windows) and the hint says whether
// the moment is knowable in advance.
//
// Used by:
//   - Calibration (below)
// -----------------------------------------------------------

function StudyFilters({ filters, onChange }) {

  const updown = isUpdownScope(filters.scope);
  const anchors = ANCHORS.filter((anchor) => Boolean(anchor.updown) === updown);
  const anchor = ANCHORS.find((a) => a.value === filters.anchor);

  return (
    <div className="lg:sticky lg:top-0 z-20 -mx-4 sm:-mx-6 lg:-mx-8 px-4 sm:px-6 lg:px-8 py-3 bg-page/95 backdrop-blur-sm border-b border-gray-200">
      <div className="flex flex-wrap items-start gap-3">
        <FilterSelect label="Markets" value={filters.scope} onChange={(scope) => onChange({ scope })} options={optionsFor(SCOPES)} width={250} />
        <FilterSelect
          label="Moment"
          value={filters.anchor}
          onChange={(value) => onChange({ anchor: value })}
          options={optionsFor(anchors, { short: true })}
          width={300}
          hint={anchor ? (anchor.knowable ? 'Known in advance' : 'Uses future information — descriptive only') : undefined}
        />
        <FilterSelect label="Price construction" value={filters.src} onChange={(src) => onChange({ src })} options={optionsFor(SOURCES)} width={300} />
      </div>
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
//   - Calibration (below) — EdgePage's placeholder
// -----------------------------------------------------------

function Placeholder() {
  return (
    <ChartCard title="Calibration curve" subtitle="Market price and the realized frequency of outcomes, by price bin" status="pending" height={340}>
      <CalibrationChart series={[]} />
    </ChartCard>
  );
}







// -----------------------------------------------------------
// Calibration (default export)
// -----------------------------------------------------------
//
// Loads the study and the three tables shared by several
// sections, holds the filter row, lays the sections out.
//
// Used by:
//   - App.jsx — route /edges/calibration
// -----------------------------------------------------------

export default function Calibration() {

  const study = useStudy('calibration');
  const ready = study.state === 'ready' ? 'calibration' : null;

  const scores = useResultTable(ready, 'calib_scores');
  const yesBias = useResultTable(ready, 'yes_bias');
  const cells = useResultTable(ready, 'strategy_cells');

  const [filters, setFilters] = useState(DEFAULT_FILTERS);


  const updateFilters = (patch) => {
    setFilters((previous) => {
      const next = { ...previous, ...patch };
      return { ...next, anchor: fitAnchor(next.scope, next.anchor) };
    });
  };


  return (
    <EdgePage sectionKey="calibration" study={study} tiles={PLACEHOLDER_TILES} placeholder={<Placeholder />}>
      <VerdictCard />
      <HeadlineTiles scores={scores} yesBias={yesBias} cells={cells} />
      <LiveDeviations />

      <div className="flex flex-col gap-4">
        <StudyFilters filters={filters} onChange={updateFilters} />

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
          <ReliabilitySection filters={filters} scores={scores} className="xl:col-span-7" />
          <HorizonScores filters={filters} scores={scores} className="xl:col-span-5" />
        </div>

        <LongshotReturns filters={filters} />

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
          <YesBias filters={filters} table={yesBias} />
          <CalibrationTrend filters={filters} />
        </div>
      </div>

      <StrategyVerdict cells={cells} />
      {study.doc && <StudyReport doc={study.doc} />}
    </EdgePage>
  );
}
