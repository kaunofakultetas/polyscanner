// -----------------------------------------------------------
//  [*] Tests — Signals: what the charts are handed
//
//  The signals sections' charts draw nothing under jsdom, and
//  their table views give every value but not how it is
//  plotted — so this file stands in for the three chart
//  components with recorders and checks what each section
//  hands them: the series (keys, names, fixed colour slots,
//  error bars and CI bands), the rows in their order (the
//  model ladder without its baseline, the backtest's ROI
//  clamped at −100 %), the reference lines and the
//  formatters. The cards around the charts are the real
//  ones.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect, vi } from 'vitest';
import { renderPage } from '../../../support/render';
import { ResultTable } from '../../../support/f/edges';
import FreshnessSection from '@/systemPages/AdminPages/Edges/Signals/FreshnessSection/FreshnessSection';
import ForecastSection from '@/systemPages/AdminPages/Edges/Signals/ForecastSection/ForecastSection';
import FlowSection from '@/systemPages/AdminPages/Edges/Signals/FlowSection/FlowSection';
import SkillSection from '@/systemPages/AdminPages/Edges/Signals/SkillSection/SkillSection';
import DecaySection from '@/systemPages/AdminPages/Edges/Signals/DecaySection/DecaySection';
import BacktestSection from '@/systemPages/AdminPages/Edges/Signals/BacktestSection/BacktestSection';
import RobustnessSection from '@/systemPages/AdminPages/Edges/Signals/RobustnessSection/RobustnessSection';


// Every set of props each chart component was rendered with,
// newest last — filled by the recorders below
const charts = vi.hoisted(() => ({ line: [], bar: [], dots: [] }));

vi.mock('@/components/Charts/LineChart/LineChart', () => ({ default: (props) => { charts.line.push(props); return null; } }));
vi.mock('@/components/Charts/BarChart/BarChart', () => ({ default: (props) => { charts.bar.push(props); return null; } }));
vi.mock('@/components/Charts/DotWhiskerChart/DotWhiskerChart', () => ({ default: (props) => { charts.dots.push(props); return null; } }));

// The page's headline filters
const R_TEST = { fam: 'R', split: 'test' };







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
// A section on the signals page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function render(ui) {
  return renderPage(ui, { route: '/edges/signals' });
}







// -----------------------------------------------------------
// withTable
// -----------------------------------------------------------
//
// A section fed one of the root's tables through the app's
// own hook, as the page feeds it.
//
// Used by:
//   - the tests of the sections that take a table (below)
// -----------------------------------------------------------

function withTable(name, section) {
  return <ResultTable study="signals" name={name}>{section}</ResultTable>;
}







// -----------------------------------------------------------
// Freshness, forecast and flow
// -----------------------------------------------------------
//
// The key chart, the ladder and the flow effects.
// -----------------------------------------------------------

describe('charts — freshness, the forecast ladder and the flows', () => {

  beforeEach(() => { for (const list of Object.values(charts)) list.length = 0; });


  it('draws the flow and the price-shape increment per age bucket with their error bars, around 0', async () => {
    render(withTable('freshness', (freshness) => <FreshnessSection filters={R_TEST} freshness={freshness} />));
    const key = await lastChart('bar', (props) => props.data?.length === 4);
    expect(key.series).toEqual([
      { key: 'flow', name: 'Flow beyond price and tape', colorIndex: 0, errors: { lo: 'flow_lo', hi: 'flow_hi' } },
      { key: 'meta', name: 'Price shape + tape', colorIndex: 1, errors: { lo: 'meta_lo', hi: 'meta_hi' } },
    ]);
    expect(key.data.map((bucket) => bucket.label)).toEqual(['≤ 5 min · 7%', '5 min – 1 h · 18%', '1–24 h · 48%', '> 24 h · 28%']);
    expect(key).toMatchObject({ categoryKey: 'label', reference: { value: 0 }, categoryInterval: 'preserveStartEnd' });
    expect(key.valueFormat(-0.007368)).toBe('−0.0074');
    const monthly = await lastChart('dots', (props) => props.orientation === 'vertical' && props.data?.length === 5);
    expect(monthly.data[0]).toEqual({ label: '2025-07', value: -0.00113, lo: -0.00397, hi: 0.0023, n: 79496 });
  });


  it('plots the ladder\'s rungs above the baseline — the baseline itself left out — and the categories best first', async () => {
    render(withTable('robustness', (robustness) => <ForecastSection filters={R_TEST} robustness={robustness} />));
    const ladder = await lastChart('dots', (props) => props.labelWidth === 190 && props.data?.length > 0);
    expect(ladder.data.map((rung) => rung.label)).toEqual(['Price', 'Logistic: price + tape', 'Logistic: + flow', 'LightGBM: price + tape', 'LightGBM: + flow']);
    expect(ladder).toMatchObject({ name: 'Δ log-loss', reference: { value: 0 } });
    const categories = await lastChart('dots', (props) => props.labelWidth === 110 && props.data?.length === 3);
    expect(categories.data.map((row) => row.label)).toEqual(['Sports', 'Other crypto', 'Weather']);
  });


  it('plots one β per feature with its interval, and the flow sides by price with their bands', async () => {
    render(<FlowSection filters={R_TEST} />);
    const effects = await lastChart('dots', (props) => props.labelWidth === 220 && props.data?.length === 5);
    expect(effects.data[0]).toEqual({ label: 'Skilled 24 h imbalance', value: 0.068303, lo: 0.051808, hi: 0.084797, n: 967398 });
    expect(effects.valueFormat(0.068303)).toBe('0.07');
    const sides = await lastChart('line', (props) => props.xKey === 'label' && props.data?.length === 3);
    expect(sides.series).toEqual([
      { key: 'buy', name: 'Net buying', colorIndex: 0, band: { lo: 'buy_lo', hi: 'buy_hi' } },
      { key: 'sell', name: 'Net selling', colorIndex: 1, band: { lo: 'sell_lo', hi: 'sell_hi' } },
      { key: 'none', name: 'No flow', colorIndex: 2, band: { lo: 'none_lo', hi: 'none_hi' } },
    ]);
    expect(sides).toMatchObject({ reference: { y: 0 }, dots: true, curve: 'linear' });
    expect(sides.yFormat(-0.1394)).toBe('−14 pp');
  });
});







// -----------------------------------------------------------
// Skill, decay, backtest and robustness
// -----------------------------------------------------------
//
// The tiers' future ROI, the remaining edge, the rules' ROI
// and equity, the refits.
// -----------------------------------------------------------

describe('charts — skill, decay, the backtest and robustness', () => {

  beforeEach(() => { for (const list of Object.values(charts)) list.length = 0; });


  it('draws the three tiers\' future ROI per split date', async () => {
    render(withTable('skill_persistence', (skill) => <SkillSection skill={skill} />));
    const tiers = await lastChart('bar', (props) => props.data?.length === 3);
    expect(tiers.series).toEqual([
      { key: 'top5_roi', name: 'Top 5%', colorIndex: 0 },
      { key: 'all_roi', name: 'All eligible', colorIndex: 1 },
      { key: 'bot5_roi', name: 'Bottom 5%', colorIndex: 2 },
    ]);
    expect(tiers.data.map((split) => split.label)).toEqual(['2024-01', '2024-07', '2025-01']);
    expect(tiers.valueFormat(0.008418)).toBe('+0.84%');
  });


  it('draws each group\'s remaining edge at every horizon with its band', async () => {
    render(withTable('decay', (decay) => <DecaySection decay={decay} />));
    const curve = await lastChart('line', (props) => props.data?.length === 7 && props.data[0].top !== undefined);
    expect(curve.series.map((series) => [series.key, series.name, series.colorIndex, series.band])).toEqual([
      ['top', 'Skilled (top 5%)', 0, { lo: 'top_lo', hi: 'top_hi' }],
      ['control', 'Control (all takers)', 1, { lo: 'control_lo', hi: 'control_hi' }],
      ['bot', 'Bottom 5%', 2, { lo: 'bot_lo', hi: 'bot_hi' }],
    ]);
    expect(curve.data.map((point) => point.label)).toEqual(['Own price', '+1 min', '+5 min', '+15 min', '+1 h', '+6 h', '+24 h']);
    expect(curve.data[0]).toMatchObject({ key: 'own', top: 0.003368, top_lo: 0.002422, top_hi: 0.004379 });
    expect(curve.yFormat(0.003368)).toBe('+0.34 pp');
  });


  it('plots the rules\' ROI best first, clamped at −100 %, and the three equity lines around 0', async () => {
    render(withTable('backtest_summary', (summary) => <BacktestSection filters={R_TEST} summary={summary} />));
    const roi = await lastChart('dots', (props) => props.labelWidth === 260 && props.data?.length === 5);
    expect(roi.data[0]).toEqual({ label: 'Follow the skilled: 24 h flow ≥ $10k', value: -0.1153, lo: -0.1553, hi: -0.074, n: 3722 });
    expect(roi.domain).toEqual([-1, 'auto']);
    expect(roi.valueFormat(-0.1153)).toBe('−12%');
    const equity = await lastChart('line', (props) => props.xKey === 'date' && props.data?.length === 3);
    expect(equity.series.map((series) => [series.key, series.name, series.colorIndex])).toEqual([
      ['flow:fl_top_24h', 'Follow the skilled: 24 h flow ≥ $10k', 0],
      ['model:recal', 'Recalibrated price (baseline), θ = 2 pp', 1],
      ['flow:bench_token1', 'Random: always outcome 1', 2],
    ]);
    expect(equity.reference).toEqual({ y: 0 });
    expect(equity.yFormat(0)).toBe('$0');
    expect(equity.yFormat(-92862.77)).toBe('−$92.9K');
  });


  it('plots every refit with its interval in the variants\' reading order', async () => {
    render(withTable('robustness', (robustness) => <RobustnessSection filters={R_TEST} robustness={robustness} />));
    const refits = await lastChart('dots', (props) => props.labelWidth === 230 && props.data?.length === 5);
    expect(refits.data.map((row) => row.label)).toEqual([
      'Main: top 5% flow', 'Narrower: top 1% only', 'Generic flow only (without skill)', 'Walk-forward test: 2025 H1', 'Walk-forward test: 2026',
    ]);
    expect(refits.valueFormat(-0.002351)).toBe('−0.0024');
  });
});
