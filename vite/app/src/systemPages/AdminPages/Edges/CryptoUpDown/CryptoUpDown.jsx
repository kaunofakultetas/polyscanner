// -----------------------------------------------------------
//  [*] Edges — CryptoUpDown (route /edges/crypto-updown)
//
//  "Crypto Up/Down": are Polymarket's short crypto
//  Up / Down markets (5 min … 1 d) efficient? The
//  crypto_updown study, presented as what it found:
//
//    - the verdict — the market is well calibrated, but a
//      Binance fair value beats it out of sample, because
//      prices catch up with Binance only within seconds; the
//      best rule is a latency race — MEASURED, not tradable
//      without sub-second infrastructure
//    - six headline tiles, every number read from the study's
//      tables (q1_calibration, q1_scores, q2_event_response,
//      q2_stale_fills, q5_test, fees_daily — fetched here and
//      handed to the sections that chart them)
//    - the live windows (Binance fair value next to the market
//      price — GET /django/api/updown/live, LiveWindows), each
//      opening its window page (UpdownWindow)
//    - the daily efficiency monitor (absorption, pick-offs,
//      mispriced taker flow per day — GET /django/api/updown/
//      efficiency, EfficiencyMonitor)
//    - one sticky filter row (horizon × TRAIN / TEST) with
//      jump links, then the sections: validation, fair value
//      (Q1), latency (Q2), the rule (Q5), biases (Q3), wallets
//      (Q4), fees (the V1-era schedule), how chain-only markets
//      are identified (study updown_identify, once published),
//      coverage, every result table and the report
//
//    GET /django/api/edges/crypto_updown            — the study
//    GET /django/api/edges/crypto_updown/results/*  — its tables
//    GET /django/api/edges/updown_identify          — the methods
//        study (its section and report)
//
//  Until the study is published (404) the page keeps its
//  placeholder layout (EdgePage).
//
//  Split into (root component last):
//
//    DEFAULT_FILTERS   — 15 min, TEST
//    PERIODS           — the TRAIN / TEST options
//    PLACEHOLDER_TILES — the tiles while unpublished
//    SECTIONS          — the section headings and jump links
//    pct               — a return per $ as a signed percent
//    VerdictCard       — the study's conclusion in words
//    HeadlineTiles     — the six headline numbers
//    StudyFilters      — the sticky horizon / period row
//    Placeholder       — the pending cards (unpublished)
//    CryptoUpDown      — the page itself (default export)
// -----------------------------------------------------------

import { useState } from 'react';
import WarningAmberRoundedIcon from '@mui/icons-material/WarningAmberRounded';

import StatTile from '@/components/Admin/Widget/StatTile';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import CalibrationChart from '@/components/Charts/CalibrationChart/CalibrationChart';
import LineChart from '@/components/Charts/LineChart/LineChart';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import useResultTable from '@/hooks/useResultTable';
import useStudy from '@/hooks/useStudy';
import { EMPTY, formatPercent, formatPp } from '@/utils/format';

import EdgePage from '../EdgePage/EdgePage';
import VerdictPanel, { VerdictLead, VerdictNote } from '../VerdictPanel/VerdictPanel';
import ResultTableBrowser from '../ResultTableBrowser/ResultTableBrowser';
import SectionHeading from '../SectionHeading/SectionHeading';
import StudyFilterBar from '../StudyFilterBar/StudyFilterBar';
import StudyReport from '../StudyReport/StudyReport';
import { HORIZONS, formatLogLoss, optionsFor } from '../edgeLabels';
import { findTest, halfLife, regimeStarts, weightedGap } from './cryptoStats';
import ValidationSection from './ValidationSection/ValidationSection';
import FairValueSection from './FairValueSection/FairValueSection';
import LatencySection from './LatencySection/LatencySection';
import RuleSection from './RuleSection/RuleSection';
import BiasSection from './BiasSection/BiasSection';
import WalletsSection from './WalletsSection/WalletsSection';
import FeesSection from './FeesSection/FeesSection';
import IdentifySection from './IdentifySection/IdentifySection';
import LiveWindows from './LiveWindows/LiveWindows';
import EfficiencyMonitor from './EfficiencyMonitor/EfficiencyMonitor';
import CoverageSection from './CoverageSection/CoverageSection';


// The study's headline setting: 15 min windows, out of sample
const DEFAULT_FILTERS = { horizon: '15m', period: 'test' };

// The sample split (windows starting before 2026-02-01 are
// TRAIN; TEST runs to the 2026-04-28 cutover)
const PERIODS = [
  { value: 'test', label: 'TEST · from 2026-02-01', hint: 'Out of sample (until 2026-04-28) — the models were fitted on TRAIN' },
  { value: 'train', label: 'TRAIN · before 2026-02-01', hint: 'In sample — where the models and rules were fitted' },
];

// The tiles while the study is unpublished
const PLACEHOLDER_TILES = [
  { label: 'Market calibration', sub: 'Mean |realized − price|' },
  { label: 'Binance fair value', sub: 'Whether it forecasts better than the market' },
  { label: 'Jump half-life', sub: 'How many seconds the price takes to catch up with Binance' },
  { label: 'Best rule', sub: 'Return per $1 out of sample' },
];

// Section anchors (ids) in page order, with their headings
const SECTIONS = {
  live: { id: 'live', link: 'Live', kicker: 'Live', title: 'Active windows', question: 'The Binance fair value next to the market price in every open and upcoming window — refreshed every 3 s.' },
  monitor: { id: 'monitoring', link: 'Monitoring', kicker: 'Monitoring · daily', title: 'Is the market becoming more efficient?', question: 'Every day: how much of a Binance jump the market absorbs within 2–30 s, what takers earn picking off stale quotes, and what share of trades fills better than the fair value.' },
  validation: { id: 'validation', link: 'Validation', kicker: 'Foundation', title: 'Does Binance reproduce the resolutions?', question: 'Everything else rests on Binance prices — so the first check is whether they reproduce how the markets resolved.' },
  fairValue: { id: 'fair-value', link: 'Fair value', kicker: 'Q1', title: 'Market vs Binance fair value', question: 'Is the price a calibrated probability, and does a fair value computed from Binance know more?' },
  latency: { id: 'latency', link: 'Latency', kicker: 'Q2', title: 'How fast the price catches up with Binance', question: 'How many seconds does it take to price in a Binance jump, and who picks off the stale quotes?' },
  rule: { id: 'rule', link: 'Rule', kicker: 'Q5', title: 'The best out-of-sample rule', question: 'Taking stale quotes: picked from 80 variants on TRAIN and tested once.' },
  bias: { id: 'biases', link: 'Biases', kicker: 'Q3', title: 'Cheap biases', question: 'Is there an "Up" bias, a time-of-day effect or momentum between consecutive windows?' },
  wallets: { id: 'wallets', link: 'Wallets', kicker: 'Q4', title: 'Who earns and who pays', question: 'How the profit splits between maker bots and small takers.' },
  fees: { id: 'fees', link: 'Fees', kicker: 'Fees · V1 era', title: 'Fee regimes recovered from the fill tape', question: 'The V1 exchange takes the taker BUY fee in tokens, so the residual of fully exited wallets shows the exact rate and the day it started. Since V2 (2026-04-28) fees are measured straight from the chain.' },
  identify: { id: 'identification', link: 'Identification', kicker: 'Methods', title: 'How the markets are identified', question: 'Up/Down markets created on chain carry no text — their asset and window are identified from the creating account and the block time.' },
  coverage: { id: 'coverage', link: 'Coverage', kicker: 'Data', title: 'Data coverage and tables', question: 'How many markets and trades the study covers, and all of its result tables.' },
};







// -----------------------------------------------------------
// pct
// -----------------------------------------------------------
//
// A return per $ as a signed percent, one decimal.
//
// Used by:
//   - HeadlineTiles (below)
// -----------------------------------------------------------

function pct(value) {
  return formatPercent(value, { digits: 1, signed: true });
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
//   - CryptoUpDown (below)
// -----------------------------------------------------------

function VerdictCard() {
  return (
    <VerdictPanel>
      <VerdictLead>
        <b>The market is well calibrated, but not fully efficient.</b> A fair value computed from Binance forecasts
        better out of sample than the last trade (a tie in the 5 min markets), because the price catches up with
        Binance jumps only within a few seconds — and in those seconds the fastest takers pick off the stale quotes.
        The best rule earns in TEST even after fees, but it is a latency race: when the trade fills a few seconds
        later the edge is gone, and in the 5 min markets it is fading. <b>Measured, but not tradable without
        sub-second infrastructure.</b>
      </VerdictLead>
      <VerdictNote>
        There is no "Up" bias and no time-of-day effect; the profit flows from a long tail of small takers to a few
        hundred maker bots; the fee regimes are recovered from the fill tape itself. These are research results, not
        investment advice; every latency is an upper bound (the chain&apos;s block time lags the trade&apos;s match).
      </VerdictNote>
    </VerdictPanel>
  );
}







// -----------------------------------------------------------
// HeadlineTiles
// -----------------------------------------------------------
//
// The six headline numbers, each looked up in the study's
// tables ("—" when a row is missing): the market's 15m TEST
// calibration error, how many horizons the fair value beats
// out of sample, the half-life of a jump (5m / 15m TEST),
// the pick-off return 1–2 s after a jump, the rule's net
// TEST return (D = 4 s, W = 5 s) with its ≥ 6 s delay twin,
// and the date regime B began — labelled V1 era: since the
// V2 exchange (2026-04-28) fees are measured from chain
// fills nightly, so B is not today's fee.
//
// Used by:
//   - CryptoUpDown (below)
// -----------------------------------------------------------

function HeadlineTiles({ calibration, scores, events, stale, rule, fees }) {

  const marketBins = calibration.rows.filter((row) => row.horizon === '15m' && row.period === 'test' && row.forecaster === 'p_mkt');
  const gap = weightedGap(marketBins);

  const scoreRows = scores.rows.filter((row) => row.period === 'test' && String(row.f) === 'all' && row.forecaster === 'fv_cal');
  const better = scoreRows.filter((row) => row.d_hi < 0).length;
  const score15 = scoreRows.find((row) => row.horizon === '15m');

  const testEvents = (horizon) => events.rows.filter((row) => row.horizon === horizon && row.period === 'test');
  const [half5, half15] = [halfLife(testEvents('5m')), halfLife(testEvents('15m'))];

  const fastest = stale.rows.find((row) => row.horizon === '15m' && row.period === 'test' && row.bucket === '1-2s');

  const [base15, base5] = [findTest(rule.rows, '15m', 'ALL'), findTest(rule.rows, '5m', 'ALL')];
  const [late15, late5] = [findTest(rule.rows, '15m', 'ALL', 6), findTest(rule.rows, '5m', 'ALL', 6)];

  const bStarts = [...new Set(regimeStarts(fees.rows).map((row) => row.b).filter(Boolean))].sort();

  const seconds = (value) => (value === null ? EMPTY : value.toFixed(1));


  return (
    <div className="grid grid-cols-1 min-[480px]:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-x-6 gap-y-5">
      <StatTile
        label="Market calibration"
        value={gap === null ? EMPTY : formatPp(gap)}
        sub='Mean |realized "Up" frequency − price| · 15 min · TEST'
        loading={calibration.loading}
      />
      <StatTile
        label="Binance fair value"
        value={scoreRows.length ? `${better} of ${scoreRows.length}` : EMPTY}
        sub={score15 ? `horizons where it beats the market out of sample · 15 min Δ log-loss ${formatLogLoss(score15.d_logloss_vs_mkt)}` : 'Horizons where it beats the market'}
        loading={scores.loading}
      />
      <StatTile
        label="Jump half-life"
        value={half5 === null && half15 === null ? EMPTY : `~${seconds(half5)} / ${seconds(half15)} s`}
        sub="5 min / 15 min · TEST · after a ≥ 10 pp fair-value jump"
        loading={events.loading}
      />
      <StatTile
        label="Fastest takers"
        value={fastest ? pct(fastest.pnl_per_usd) : EMPTY}
        sub={fastest ? `per $1 within 1–2 s of a jump [${pct(fastest.pnl_lo)}, ${pct(fastest.pnl_hi)}] · 15 min · TEST` : 'Stale-quote return'}
        loading={stale.loading}
      />
      <StatTile
        label="Best rule"
        value={base15 && base5 ? `${pct(base15.net_sched)} / ${pct(base5.net_sched)}` : EMPTY}
        sub={late15 && late5 ? `TEST · 15 / 5 min per $1 after fees; with a ≥ 6 s delay — ${pct(late15.net_sched)} / ${pct(late5.net_sched)}` : 'TEST · 15 / 5 min per $1 after fees'}
        status={{ tone: 'warn', label: 'Latency race', icon: WarningAmberRoundedIcon, title: 'Measured, but not tradable without sub-second infrastructure' }}
        loading={rule.loading}
      />
      <StatTile
        label="V1-era fees (tape)"
        value={bStarts.length ? `B from ${bStarts[0]}` : EMPTY}
        sub="0.0722·(1−p): 3.6% at 50¢ · since V2 (2026-04-28) fees are measured from the chain nightly"
        title="The V1 exchange-era rate, recovered from the fill tape — not today's fee"
        loading={fees.loading}
      />
    </div>
  );
}







// -----------------------------------------------------------
// StudyFilters
// -----------------------------------------------------------
//
// The page's filter bar: which horizon and which sample
// (TRAIN / TEST), plus the jump links to every section below
// it (the methods one only once its study is published).
// Sections that compare horizons (scores, latency, the
// rule) ignore the horizon; coverage and the wallet lists
// ignore both.
//
// Used by:
//   - CryptoUpDown (below)
// -----------------------------------------------------------

function StudyFilters({ filters, onChange, identifyReady }) {

  const period = PERIODS.find((option) => option.value === filters.period);
  const sections = Object.values(SECTIONS).filter((section) => section !== SECTIONS.live && section !== SECTIONS.monitor && (identifyReady || section !== SECTIONS.identify));

  return (
    <StudyFilterBar sections={sections}>
      <FilterSelect label="Horizon" value={filters.horizon} onChange={(horizon) => onChange({ horizon })} options={optionsFor(HORIZONS)} width={150} />
      <FilterSelect
        label="Period"
        value={filters.period}
        onChange={(value) => onChange({ period: value })}
        options={PERIODS.map((option) => ({ value: option.value, label: option.label }))}
        width={250}
        hint={period?.hint}
      />
    </StudyFilterBar>
  );
}







// -----------------------------------------------------------
// Placeholder
// -----------------------------------------------------------
//
// The layout while the study is unpublished.
//
// Used by:
//   - CryptoUpDown (below) — EdgePage's placeholder
// -----------------------------------------------------------

function Placeholder() {
  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
      <ChartCard title="Calibration: market vs fair value" subtitle='Forecast vs realized "Up" frequency by 5% price bin' status="pending" height={340}>
        <CalibrationChart series={[]} />
      </ChartCard>
      <ChartCard title="How fast the price catches up with Binance" subtitle="Share of a fair-value jump priced in, second by second" status="pending" height={340}>
        <LineChart data={[]} xKey="lag_s" series={[{ key: 'absorbed', name: 'Share priced in' }]} reference={{ y: 0.5, label: '50%' }} />
      </ChartCard>
    </div>
  );
}







// -----------------------------------------------------------
// CryptoUpDown (default export)
// -----------------------------------------------------------
//
// Loads the study, the methods study (updown_identify — its
// section shows only once published) and the six tables
// shared by the tiles and the sections, holds the filter
// row, lays the sections out.
//
// Used by:
//   - App.jsx — route /edges/crypto-updown
// -----------------------------------------------------------

export default function CryptoUpDown() {

  const study = useStudy('crypto_updown');
  const identify = useStudy('updown_identify');
  const ready = study.state === 'ready' ? 'crypto_updown' : null;
  const identifyReady = identify.state === 'ready';

  const calibration = useResultTable(ready, 'q1_calibration');
  const scores = useResultTable(ready, 'q1_scores');
  const events = useResultTable(ready, 'q2_event_response');
  const stale = useResultTable(ready, 'q2_stale_fills');
  const rule = useResultTable(ready, 'q5_test');
  const fees = useResultTable(ready, 'fees_daily');

  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const updateFilters = (patch) => setFilters((previous) => ({ ...previous, ...patch }));


  return (
    <EdgePage sectionKey="crypto-updown" study={study} tiles={PLACEHOLDER_TILES} placeholder={<Placeholder />}>
      <VerdictCard />
      <HeadlineTiles calibration={calibration} scores={scores} events={events} stale={stale} rule={rule} fees={fees} />

      <SectionHeading section={SECTIONS.live} />
      <LiveWindows />

      <SectionHeading section={SECTIONS.monitor} />
      <EfficiencyMonitor />

      <div className="flex flex-col gap-4">
        <StudyFilters filters={filters} onChange={updateFilters} identifyReady={identifyReady} />

        <SectionHeading section={SECTIONS.validation} />
        <ValidationSection filters={filters} />

        <SectionHeading section={SECTIONS.fairValue} />
        <FairValueSection filters={filters} calibration={calibration} scores={scores} />

        <SectionHeading section={SECTIONS.latency} />
        <LatencySection filters={filters} events={events} stale={stale} />

        <SectionHeading section={SECTIONS.rule} />
        <RuleSection table={rule} />

        <SectionHeading section={SECTIONS.bias} />
        <BiasSection filters={filters} />

        <SectionHeading section={SECTIONS.wallets} />
        <WalletsSection filters={filters} />

        <SectionHeading section={SECTIONS.fees} />
        <FeesSection filters={filters} daily={fees} />

        {identifyReady && (
          <>
            <SectionHeading section={SECTIONS.identify} />
            <IdentifySection doc={identify.doc} />
          </>
        )}

        <SectionHeading section={SECTIONS.coverage} />
        <CoverageSection />
        {study.doc && <ResultTableBrowser study={study.doc.study} results={study.doc.results} />}
      </div>

      {study.doc && <StudyReport doc={study.doc} />}
    </EdgePage>
  );
}
