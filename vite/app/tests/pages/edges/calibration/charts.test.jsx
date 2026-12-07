// -----------------------------------------------------------
//  [*] Tests — Calibration: what the charts are handed
//
//  The calibration sections' charts draw nothing under jsdom,
//  so this file stands them in (support/e/charts) and reads
//  what each section hands its chart — the behaviour that
//  lives there: the reliability curve's points in bin order
//  and the gap view's bins around zero; the slopes per moment
//  around b = 1; the returns per price bin of both outcomes
//  with their CIs on the axis clamped at −100 % / +75 %; the
//  "Yes" bias per group in the scopes' order; the trend's one
//  line per scope with its color fixed by the scope's place
//  and the 95 % band (b ± 1.96·se) on the selected scope only;
//  the strategy's cumulative result per day and fill.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { answerTable, card, tableRows } from '../../../support/e/research';
import { chartIn } from '../../../support/e/charts';
import useResultTable from '@/hooks/useResultTable';
import ReliabilitySection from '@/systemPages/AdminPages/Edges/Calibration/ReliabilitySection/ReliabilitySection';
import HorizonScores from '@/systemPages/AdminPages/Edges/Calibration/HorizonScores/HorizonScores';
import LongshotReturns from '@/systemPages/AdminPages/Edges/Calibration/LongshotReturns/LongshotReturns';
import YesBias from '@/systemPages/AdminPages/Edges/Calibration/YesBias/YesBias';
import CalibrationTrend from '@/systemPages/AdminPages/Edges/Calibration/CalibrationTrend/CalibrationTrend';
import StrategyVerdict from '@/systemPages/AdminPages/Edges/Calibration/StrategyVerdict/StrategyVerdict';


vi.mock('@/components/Charts/BarChart/BarChart', async () => (await import('../../../support/e/charts')).chartStub('BarChart'));
vi.mock('@/components/Charts/LineChart/LineChart', async () => (await import('../../../support/e/charts')).chartStub('LineChart'));
vi.mock('@/components/Charts/DotWhiskerChart/DotWhiskerChart', async () => (await import('../../../support/e/charts')).chartStub('DotWhiskerChart'));
vi.mock('@/components/Charts/CalibrationChart/CalibrationChart', async () => (await import('../../../support/e/charts')).chartStub('CalibrationChart'));


// The page's headline selection
const HEADLINE = { scope: 'all_ex_updown', anchor: 'E24h', src: 'pit' };







// -----------------------------------------------------------
// WithTables
// -----------------------------------------------------------
//
// The sections that take one of the page's tables, with that
// table read by the hook the page reads it with.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function WithTables({ filters }) {
  const scores = useResultTable('calibration', 'calib_scores');
  const yesBias = useResultTable('calibration', 'yes_bias');
  const cells = useResultTable('calibration', 'strategy_cells');
  return (
    <>
      <ReliabilitySection filters={filters} scores={scores} />
      <HorizonScores filters={filters} scores={scores} />
      <YesBias filters={filters} table={yesBias} />
      <StrategyVerdict cells={cells} />
    </>
  );
}







// -----------------------------------------------------------
// chartOf
// -----------------------------------------------------------
//
// Waits for the card titled `title` to hand its chart of kind
// `kind` the rows the test expects to be there, and gives back
// what it handed.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function chartOf(title, kind, ready = (props) => (props.data ?? props.series)?.length > 0) {
  let props;
  await waitFor(() => {
    props = chartIn(card(title), kind);
    expect(ready(props)).toBe(true);
  });
  return props;
}







// -----------------------------------------------------------
// The reliability curve
// -----------------------------------------------------------

describe('charts — the reliability curve', () => {

  it('plots the bins of the selection in bin order, mean price against realized frequency with its CI', async () => {
    answerTable('calibration', 'calib_curve', (rows) => [...rows].reverse());
    renderPage(<WithTables filters={{ scope: 'all_ex_updown', anchor: 'T1h', src: 'any' }} />);

    const chart = await chartOf('Calibration curve', 'CalibrationChart', (props) => props.series[0].points.length > 0);
    expect(chart.series).toEqual([{
      name: 'All markets (without Up/Down)',
      points: tableRows('calibration', 'calib_curve').map((row) => ({ p: row.p_mean, y: row.y_mean, lo: row.y_lo, hi: row.y_hi, n: row.n })),
    }]);
  });


  it('plots the gap per bin around zero, the bins labelled in cents', async () => {
    const { user } = renderPage(<WithTables filters={{ scope: 'all_ex_updown', anchor: 'T1h', src: 'any' }} />);
    await chartOf('Calibration curve', 'CalibrationChart', (props) => props.series[0].points.length > 0);

    await user.click(within(card('Calibration curve')).getByRole('button', { name: 'Gap' }));

    const chart = await chartOf('Calibration curve', 'DotWhiskerChart');
    expect(chart.data.map((entry) => entry.label)).toEqual(['0–1¢', '1–2¢', '50–51¢', '99–100¢']);
    expect(chart.data[0]).toEqual({ label: '0–1¢', value: -0.00117, lo: -0.001369, hi: -0.000971, n: 149126 });
    expect(chart).toMatchObject({ name: 'Gap', orientation: 'vertical', reference: { value: 0, label: 'Perfect' }, categoryInterval: 'preserveStartEnd' });
  });
});







// -----------------------------------------------------------
// The slopes per moment
// -----------------------------------------------------------

describe('charts — the slopes per moment', () => {

  it('plots the slope b of every scored moment, far to near, around b = 1', async () => {
    renderPage(<WithTables filters={HEADLINE} />);

    const chart = await chartOf('Scores by moment', 'DotWhiskerChart');
    expect(chart.data.map((entry) => entry.label)).toEqual(['E−7 d', 'E−3 d', 'E−24 h', 'T−24 h', 'T−1 h']);
    expect(chart.data[2]).toEqual({ label: 'E−24 h', value: 1.040032, lo: 1.008843, hi: 1.071222, n: 24193 });
    expect(chart).toMatchObject({ name: 'Slope b', reference: { value: 1, label: 'b = 1' } });
  });
});







// -----------------------------------------------------------
// The returns per price
// -----------------------------------------------------------

describe('charts — the returns per price', () => {

  it('plots both outcomes\' return per bin with its CI, on an axis clamped at −100 % and +75 %', async () => {
    renderPage(<LongshotReturns filters={HEADLINE} />);

    const chart = await chartOf('Return by purchase price', 'BarChart');
    expect(chart.data.map((entry) => entry.label)).toEqual(['1–2¢', '5–10¢', '50–55¢', '80–85¢', '90–95¢']);
    expect(chart.data[1]).toEqual({ qbin: 3, bin: '0.05-0.10', label: '5–10¢', ret1: -0.213856, lo1: -0.359259, hi1: -0.068454, n1: 1873, ret2: -0.346291, lo2: -0.612511, hi2: -0.080071, n2: 475 });
    expect(chart.series).toEqual([
      { key: 'ret1', name: 'Outcome 1 (answer1)', errors: { lo: 'lo1', hi: 'hi1' } },
      { key: 'ret2', name: 'Outcome 2 (answer2)', errors: { lo: 'lo2', hi: 'hi2' } },
    ]);
    expect(chart).toMatchObject({ categoryKey: 'label', valueDomain: [-1, 0.75], reference: { value: 0 } });
  });
});







// -----------------------------------------------------------
// The "Yes" bias
// -----------------------------------------------------------

describe('charts — the "Yes" bias', () => {

  it('plots each group\'s bias with its CI in the scopes\' order, around zero', async () => {
    renderPage(<WithTables filters={HEADLINE} />);

    const chart = await chartOf('"Yes" bias', 'DotWhiskerChart');
    expect(chart.data.map((entry) => entry.label)).toEqual(['All markets (without Up/Down)', 'Politics', 'Other crypto', 'Economics', 'Other']);
    expect(chart.data[1]).toEqual({ label: 'Politics', value: 0.036159, lo: 0.005791, hi: 0.066528, n: 698 });
    expect(chart).toMatchObject({ name: 'Bias', reference: { value: 0 } });
  });
});







// -----------------------------------------------------------
// The trend
// -----------------------------------------------------------

describe('charts — the trend of the slope', () => {

  it('draws one straight, dotted line per scope, colored by the scope\'s place, banded on the selected one', async () => {
    renderPage(<CalibrationTrend filters={HEADLINE} />);

    const chart = await chartOf('Is the bias fading?', 'LineChart');
    expect(chart.series).toEqual([
      { key: 'all_ex_updown', name: 'All markets (without Up/Down)', colorIndex: 0, band: { lo: '__lo', hi: '__hi' } },
      { key: 'politics', name: 'Politics', colorIndex: 1 },
      { key: 'sports', name: 'Sports', colorIndex: 2 },
    ]);
    expect(chart).toMatchObject({ xKey: 'quarter', reference: { y: 1, label: 'b = 1' }, curve: 'linear', dots: true });
  });


  it('gives each quarter every line\'s slope, null where a scope lacks it, the band b ± 1.96·se of the selected scope', async () => {
    renderPage(<CalibrationTrend filters={HEADLINE} />);

    const chart = await chartOf('Is the bias fading?', 'LineChart');
    expect(chart.data.map((point) => point.quarter)).toEqual(['2025Q2', '2025Q3', '2025Q4', '2026Q1', '2026Q2']);
    const q2 = chart.data[0];
    expect(q2).toMatchObject({ all_ex_updown: 1.008736, politics: 0.888004, sports: null });
    expect(q2.__lo).toBeCloseTo(1.008736 - 1.96 * 0.067607, 9);
    expect(q2.__hi).toBeCloseTo(1.008736 + 1.96 * 0.067607, 9);
    expect(chart.data[4]).toEqual({ quarter: '2026Q2', all_ex_updown: null, politics: null, sports: 1.051749 });
  });


  it('moves the band to the scope the page selects', async () => {
    renderPage(<CalibrationTrend filters={{ ...HEADLINE, scope: 'sports' }} />);

    const chart = await chartOf('Is the bias fading?', 'LineChart');
    expect(chart.series.filter((s) => s.band).map((s) => s.key)).toEqual(['sports']);
    const q4 = chart.data.find((point) => point.quarter === '2025Q4');
    expect(q4.__lo).toBeCloseTo(0.913194 - 1.96 * 0.059451, 9);
    expect(chart.data.find((point) => point.quarter === '2025Q2')).not.toHaveProperty('__lo');
  });


  it('keeps a scope\'s color when another one has no quarters', async () => {
    answerTable('calibration', 'trend', (rows) => rows.filter((row) => row.scope !== 'politics'));
    renderPage(<CalibrationTrend filters={HEADLINE} />);

    const chart = await chartOf('Is the bias fading?', 'LineChart');
    expect(chart.series.map((s) => [s.key, s.colorIndex])).toEqual([['all_ex_updown', 0], ['sports', 2]]);
  });
});







// -----------------------------------------------------------
// The cumulative strategy result
// -----------------------------------------------------------

describe('charts — the cumulative strategy result', () => {

  it('gives each test day the result of every fill assumption, days in order', async () => {
    answerTable('calibration', 'strategy_equity_exec', (rows) => [...rows].reverse());
    renderPage(<WithTables filters={HEADLINE} />);

    const chart = await chartOf('Cumulative return', 'LineChart');
    expect(chart.data).toEqual([
      { day: '2026-02-01', 'pre_vwap+h (registered)': -8.088664, prev_ask: -9.970762, next_ask: -10.624338 },
      { day: '2026-02-02', 'pre_vwap+h (registered)': -0.605975, prev_ask: -5.173515, next_ask: -6.220309 },
      { day: '2026-04-12', 'pre_vwap+h (registered)': 259.635769, prev_ask: -45.251002, next_ask: -29.986907 },
    ]);
    expect(chart.series).toEqual([
      { key: 'pre_vwap+h (registered)', name: 'Recorded price (VWAP up to the window + half the spread)', colorIndex: 0 },
      { key: 'prev_ask', name: 'Real ask before the signal', colorIndex: 1 },
      { key: 'next_ask', name: 'Real ask after the signal (~2 s)', colorIndex: 2 },
    ]);
    expect(chart).toMatchObject({ xKey: 'day', reference: { y: 0 } });
  });


  it('charts the chosen fee and family only', async () => {
    const { user } = renderPage(<WithTables filters={HEADLINE} />);
    await chartOf('Cumulative return', 'LineChart');

    await user.click(within(card('Cumulative return')).getByRole('button', { name: '0%' }));

    const chart = await chartOf('Cumulative return', 'LineChart', (props) => props.data.length === 1);
    expect(chart.data).toEqual([{ day: '2026-02-01', 'pre_vwap+h (registered)': -6.848664 }]);
  });
});
