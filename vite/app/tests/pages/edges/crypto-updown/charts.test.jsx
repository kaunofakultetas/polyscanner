// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: what the charts are handed
//
//  The crypto up/down sections' charts draw nothing under
//  jsdom, and their table views give every value but not how
//  it is plotted — so this file stands in for the four chart
//  components with recorders and checks what each section
//  hands them: the series (keys, names, fixed colour slots,
//  bands, error bars, dashed model curves, dots), the axes
//  (an agreement-rate axis ending at exactly 100 % with its
//  ticks, the absorption axis widened only when the data
//  leave 0–100 %, the latency curve's fixed domain), the
//  reference lines and the formatters. The cards around the
//  charts are the real ones.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect, vi } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { ResultTable, answerTable } from '../../../support/f/edges';
import * as f from '../../../support/backend/fixtures';
import EfficiencyMonitor from '@/systemPages/AdminPages/Edges/CryptoUpDown/EfficiencyMonitor/EfficiencyMonitor';
import ValidationSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/ValidationSection/ValidationSection';
import FairValueSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/FairValueSection/FairValueSection';
import LatencySection from '@/systemPages/AdminPages/Edges/CryptoUpDown/LatencySection/LatencySection';
import FeesSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/FeesSection/FeesSection';
import WalletsSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/WalletsSection/WalletsSection';
import CoverageSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/CoverageSection/CoverageSection';


// Every set of props each chart component was rendered with,
// newest last — filled by the recorders below
const charts = vi.hoisted(() => ({ line: [], bar: [], dots: [], calibration: [] }));

vi.mock('@/components/Charts/LineChart/LineChart', () => ({ default: (props) => { charts.line.push(props); return null; } }));
vi.mock('@/components/Charts/BarChart/BarChart', () => ({ default: (props) => { charts.bar.push(props); return null; } }));
vi.mock('@/components/Charts/DotWhiskerChart/DotWhiskerChart', () => ({ default: (props) => { charts.dots.push(props); return null; } }));
vi.mock('@/components/Charts/CalibrationChart/CalibrationChart', () => ({ default: (props) => { charts.calibration.push(props); return null; } }));







// -----------------------------------------------------------
// lastChart
// -----------------------------------------------------------
//
// The newest props a chart component of that kind was given
// that pass the test's check — waited for, since a chart is
// handed its data once its table is in.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

async function lastChart(kind, check) {
  let found;
  await vi.waitFor(() => {
    found = [...charts[kind]].reverse().find(check);
    if (!found) throw new Error(`no ${kind} chart passing the check yet`);
  }, { timeout: 5000 });
  return found;
}







// -----------------------------------------------------------
// render
// -----------------------------------------------------------
//
// A section on the crypto up/down page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function render(ui) {
  return renderPage(ui, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// The efficiency monitor
// -----------------------------------------------------------
//
// The absorption lines, the pick-off bars and the mispriced
// shares.
// -----------------------------------------------------------

describe('charts — the efficiency monitor', () => {

  beforeEach(() => { for (const list of Object.values(charts)) list.length = 0; });

  // The absorption chart is the one whose first series is the 2 s share
  const isAbsorption = (props) => props.series?.[0]?.key === 'absorbed_2';


  it('draws absorption after 2, 4, 6 and 30 s per day, oldest first, on a 0–100 % axis with quarter ticks', async () => {
    render(<EfficiencyMonitor />);
    const absorption = await lastChart('line', isAbsorption);
    expect(absorption.series).toEqual([
      { key: 'absorbed_2', name: 'After 2 s', colorIndex: 0 },
      { key: 'absorbed_4', name: 'After 4 s', colorIndex: 1 },
      { key: 'absorbed_6', name: 'After 6 s', colorIndex: 2 },
      { key: 'absorbed_30', name: 'After 30 s', colorIndex: 3 },
    ]);
    expect(absorption.data.map((day) => day.day)).toEqual(['2026-10-24', '2026-10-25']);
    expect(absorption.yDomain).toEqual([0, 1]);
    expect(absorption.yTicks).toEqual([0, 0.25, 0.5, 0.75, 1]);
    expect(absorption.xFormat('2026-10-25')).toBe('10-25');
    expect(absorption.yFormat(0.62)).toBe('62%');
    expect(absorption).toMatchObject({ xKey: 'day', dots: true, curve: 'linear' });
  });


  it('widens the axis — and lets recharts pick the ticks — when absorption overshoots or reverses', async () => {
    given.json('get', '/updown/efficiency', { days: 30, rows: [{ ...f.updownEfficiency().rows[1], absorbed_30: 1.2, absorbed_2: -0.1 }] });
    render(<EfficiencyMonitor />);
    const absorption = await lastChart('line', (props) => isAbsorption(props) && props.data.length === 1);
    expect(absorption.yDomain).toEqual([-0.1, 1.2]);
    expect(absorption.yTicks).toBeUndefined();
  });


  it('drops the dots once the period holds more than 14 days', async () => {
    given.json('get', '/updown/efficiency', {
      days: 30,
      rows: Array.from({ length: 15 }, (_, i) => ({ ...f.updownEfficiency().rows[0], day: f.at(-(i + 1) * 86400).slice(0, 10) })),
    });
    render(<EfficiencyMonitor />);
    const absorption = await lastChart('line', (props) => isAbsorption(props) && props.data.length === 15);
    expect(absorption.dots).toBe(false);
  });


  it('draws the pick-off return as diverging bars around 0, thinned category labels', async () => {
    render(<EfficiencyMonitor />);
    const pickoffs = await lastChart('bar', (props) => props.series?.[0]?.key === 'pickoff_pnl_per_usd' && props.data.length === 2);
    expect(pickoffs).toMatchObject({ categoryKey: 'day', diverging: true, reference: { value: 0 }, categoryInterval: 'preserveStartEnd' });
    expect(pickoffs.series).toEqual([{ key: 'pickoff_pnl_per_usd', name: 'Return per $1' }]);
    expect(pickoffs.valueFormat(0.071)).toBe('+7.1%');
    expect(pickoffs.categoryFormat('2026-10-24')).toBe('10-24');
  });


  it('draws both mispriced shares with one decimal', async () => {
    render(<EfficiencyMonitor />);
    const mispriced = await lastChart('line', (props) => props.series?.[0]?.key === 'mispriced_share_05');
    expect(mispriced.series).toEqual([
      { key: 'mispriced_share_05', name: '≥ 0.05', colorIndex: 0 },
      { key: 'mispriced_share_20', name: '≥ 0.20', colorIndex: 1 },
    ]);
    expect(mispriced.yFormat(0.031)).toBe('3.1%');
    expect(mispriced.yDomain).toBeUndefined();
  });
});







// -----------------------------------------------------------
// The validation charts
// -----------------------------------------------------------
//
// Agreement rates on an axis that ends at exactly 100 %.
// -----------------------------------------------------------

describe('charts — the validation section', () => {

  beforeEach(() => { for (const list of Object.values(charts)) list.length = 0; });


  it('plots each asset\'s agreement with its interval from the lowest bound floored to 0.5 pp up to 100 %', async () => {
    render(<ValidationSection filters={{ horizon: '15m', period: 'test' }} />);
    const assets = await lastChart('dots', (props) => props.data?.[0]?.label === 'BTC');
    expect(assets.data).toEqual([
      { label: 'BTC', value: 0.9865, lo: 0.9847, hi: 0.9881, n: 18028 },
      { label: 'ETH', value: 0.9893, lo: 0.9877, hi: 0.9907, n: 18024 },
      { label: 'DOGE', value: 0.9824, lo: 0.9773, hi: 0.9864, n: 3188 },
    ]);
    expect(assets.domain).toEqual([0.975, 1]);
    expect(assets.ticks).toEqual([0.975, 0.98, 0.985, 0.99, 0.995, 1]);
    expect(assets).toMatchObject({ name: 'Agreement', reference: { value: 1 }, labelWidth: 60 });
    expect(assets.valueFormat(0.98652)).toBe('98.7%');
  });


  it('keeps every other tick when the axis would carry more than eight', async () => {
    answerTable('crypto_updown', 'validation_by_move', (rows) => rows.map((row) => (row.move_bp === '[0.0, 0.5)' && row.horizon === '15m' ? { ...row, lo: 0.02 } : row)));
    render(<ValidationSection filters={{ horizon: '15m', period: 'test' }} />);
    const moves = await lastChart('dots', (props) => props.orientation === 'vertical' && props.data?.[0]?.lo === 0.02);
    expect(moves.domain).toEqual([0, 1]);
    expect(moves.ticks).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1]);
    expect(moves).toMatchObject({ categoryInterval: 'preserveStartEnd', reference: { value: 1 } });
    expect(moves.valueFormat(0.6247)).toBe('62%');
  });


  it('plots the move buckets as labelled categories on a 10 pp grid', async () => {
    render(<ValidationSection filters={{ horizon: '15m', period: 'test' }} />);
    const moves = await lastChart('dots', (props) => props.orientation === 'vertical' && props.data?.length === 5);
    expect(moves.data.map((point) => point.label)).toEqual(['0–0.5', '0.5–1', '2–5', '5–10', '≥ 50']);
    expect(moves.domain).toEqual([0.5, 1]);
    expect(moves.ticks).toEqual([0.5, 0.6, 0.7, 0.8, 0.9, 1]);
  });
});







// -----------------------------------------------------------
// The fair-value charts
// -----------------------------------------------------------
//
// The reliability diagram's two forecasters and the scores'
// dots around 0.
// -----------------------------------------------------------

describe('charts — the fair-value section', () => {

  beforeEach(() => { for (const list of Object.values(charts)) list.length = 0; });

  // The section with the root's two tables, as the page feeds it
  const fairValue = () => (
    <ResultTable study="crypto_updown" name="q1_calibration">
      {(calibration) => (
        <ResultTable study="crypto_updown" name="q1_scores">
          {(scores) => <FairValueSection filters={{ horizon: '15m', period: 'test' }} calibration={calibration} scores={scores} />}
        </ResultTable>
      )}
    </ResultTable>
  );


  it('hands the reliability diagram both forecasters\' bins as price, outcome and size', async () => {
    render(fairValue());
    const diagram = await lastChart('calibration', (props) => props.series?.[0]?.points.length === 3);
    expect(diagram.series).toEqual([
      { name: 'Market (last trade)', points: [{ p: 0.0127, y: 0.0141, n: 50000 }, { p: 0.5184, y: 0.5203, n: 20000 }, { p: 0.9847, y: 0.9858, n: 60000 }] },
      { name: 'Binance fair value', points: [{ p: 0.0112, y: 0.0172, n: 60000 }, { p: 0.5228, y: 0.5225, n: 18000 }, { p: 0.9888, y: 0.9876, n: 60000 }] },
    ]);
    expect(diagram).toMatchObject({ xLabel: 'Forecast (probability of "Up")', yLabel: 'Realized "Up" frequency' });
  });


  it('plots the Δ log-loss per horizon around 0 with its interval', async () => {
    render(fairValue());
    const scores = await lastChart('dots', (props) => props.name === 'Δ log-loss' && props.data?.[0]?.label === '5 min');
    expect(scores.data.map((point) => [point.label, point.value])).toEqual([['5 min', -0.00118], ['15 min', -0.00496], ['1 h', -0.00646], ['4 h', -0.01523], ['1 d', -0.02846]]);
    expect(scores).toMatchObject({ reference: { value: 0 }, labelWidth: 70 });
    expect(scores.valueFormat(-0.00496)).toBe('−0.0050');
  });
});







// -----------------------------------------------------------
// The latency chart
// -----------------------------------------------------------
//
// Absorption around the jump, both horizons with their bands.
// -----------------------------------------------------------

describe('charts — the latency section', () => {

  beforeEach(() => { for (const list of Object.values(charts)) list.length = 0; });


  it('draws both horizons with their CI bands on a fixed −25…100 % axis, the jump and the halfway line marked', async () => {
    render(
      <ResultTable study="crypto_updown" name="q2_event_response">
        {(events) => (
          <ResultTable study="crypto_updown" name="q2_stale_fills">
            {(stale) => <LatencySection filters={{ horizon: '15m', period: 'test' }} events={events} stale={stale} />}
          </ResultTable>
        )}
      </ResultTable>,
    );
    const curve = await lastChart('line', (props) => props.xKey === 'lag_s' && props.data?.length > 0);
    expect(curve.series).toEqual([
      { key: '5m', name: '5 min', colorIndex: 0, band: { lo: '5m_lo', hi: '5m_hi' } },
      { key: '15m', name: '15 min', colorIndex: 1, band: { lo: '15m_lo', hi: '15m_hi' } },
    ]);
    expect(curve.data[0]).toEqual({ lag_s: -1, '5m': 0.019, '5m_lo': 0.017, '5m_hi': 0.021, '15m': 0.017, '15m_lo': 0.0147, '15m_hi': 0.0186 });
    expect(curve).toMatchObject({ xType: 'number', yDomain: [-0.25, 1], yTicks: [-0.25, 0, 0.25, 0.5, 0.75, 1], reference: { y: 0.5, label: '50%' }, referenceX: { x: 0, label: 'jump' } });
    expect(curve.xFormat(3)).toBe('3 s');
    const stale = await lastChart('bar', (props) => props.categoryKey === 'label' && props.data?.length === 3);
    expect(stale.series.map((series) => [series.key, series.errors])).toEqual([['5m', { lo: '5m_lo', hi: '5m_hi' }], ['15m', { lo: '15m_lo', hi: '15m_hi' }]]);
    expect(stale.valueFormat(0.2097)).toBe('+21%');
  });
});







// -----------------------------------------------------------
// The fee charts
// -----------------------------------------------------------
//
// The regime timeline and the measured fee against the two
// model curves.
// -----------------------------------------------------------

describe('charts — the fee section', () => {

  beforeEach(() => { for (const list of Object.values(charts)) list.length = 0; });

  // The section with the root's fees_daily, as the page feeds it
  const fees = () => (
    <ResultTable study="crypto_updown" name="fees_daily">{(daily) => <FeesSection filters={{ horizon: '15m', period: 'test' }} daily={daily} />}</ResultTable>
  );


  it('draws the four horizons\' daily ratio against the regime-A line', async () => {
    render(fees());
    const timeline = await lastChart('line', (props) => props.xKey === 'date' && props.data?.length === 10);
    expect(timeline.series).toEqual([
      { key: '5m', name: '5 min', colorIndex: 0 }, { key: '15m', name: '15 min', colorIndex: 1 },
      { key: '1h', name: '1 h', colorIndex: 2 }, { key: '4h', name: '4 h', colorIndex: 3 },
    ]);
    expect(timeline.reference).toEqual({ y: 1, label: 'Regime A' });
    expect(timeline.yFormat(1.009)).toBe('1.01×');
    expect(timeline.yFormat(null)).toBe('—');
  });


  it('draws the measured fee with dots and both regimes\' formulas dashed, by price in cents', async () => {
    render(fees());
    const byPrice = await lastChart('line', (props) => props.xKey === 'mean_p' && props.data?.length === 4);
    expect(byPrice.series).toEqual([
      { key: 'median_ratio', name: 'Measured', colorIndex: 0, dots: true },
      { key: 'curve', name: 'A: 0.25·(p(1−p))²', colorIndex: 1, dashed: true },
      { key: 'b_curve', name: 'B: 0.0722·(1−p)', colorIndex: 2, dashed: true },
    ]);
    expect(byPrice).toMatchObject({ xType: 'number', xDomain: [0, 1] });
    expect(byPrice.xFormat(0.5)).toBe('50¢');
    expect(byPrice.data[0].b_curve).toBeCloseTo(0.0722 * (1 - 0.1273), 10);
  });
});







// -----------------------------------------------------------
// The wallets and coverage charts
// -----------------------------------------------------------
//
// Diverging PnL bars, concentration shares on 0–100 %, the
// coverage lines per horizon.
// -----------------------------------------------------------

describe('charts — the wallets and coverage sections', () => {

  beforeEach(() => { for (const list of Object.values(charts)) list.length = 0; });


  it('draws the rank buckets\' net PnL as horizontal diverging bars, $0 at zero', async () => {
    render(<WalletsSection filters={{ horizon: '15m', period: 'test' }} />);
    const buckets = await lastChart('bar', (props) => props.series?.[0]?.key === 'pnl_net' && props.data?.length === 5);
    expect(buckets).toMatchObject({ orientation: 'horizontal', diverging: true, categoryKey: 'label', categoryWidth: 96 });
    expect(buckets.valueFormat(0)).toBe('$0');
    expect(buckets.valueFormat(-18051177.72)).toBe('−$18.1M');
    const concentration = await lastChart('bar', (props) => props.series?.[0]?.key === 'top10' && props.data?.length === 3);
    expect(concentration.valueDomain).toEqual([0, 1]);
    expect(concentration.valueFormat(0.3082)).toBe('31%');
  });


  it('draws one coverage line per horizon for the chosen measure, $0 for an empty month', async () => {
    render(<CoverageSection />);
    const coverage = await lastChart('line', (props) => props.xKey === 'month' && props.data?.length === 2);
    expect(coverage.series.map((series) => series.key)).toEqual(['5m_usd_maker', '15m_usd_maker', '1h_usd_maker', '4h_usd_maker', '1d_usd_maker']);
    expect(coverage.yFormat(0)).toBe('$0');
    expect(coverage.yFormat(285401372.65)).toBe('$285.4M');
    expect(coverage).toMatchObject({ dots: true, curve: 'linear' });
    await screen.findByText(/markets, [\d,]+ of them traded/);
  });
});
