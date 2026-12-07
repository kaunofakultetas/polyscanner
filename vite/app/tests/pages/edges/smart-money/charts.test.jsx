// -----------------------------------------------------------
//  [*] Tests — SmartMoney: what the charts are handed
//
//  The smart-money sections' charts draw nothing under jsdom,
//  so this file stands them in (support/e/charts) and reads
//  what each section hands its chart: the PnL per wallet tier
//  in dollars (the table's millions × 10⁶) with its CI as
//  diverging horizontal bars around zero; the real share with
//  t > 2 against luck alone per stratum, two series in fixed
//  colors; the averaged IC per prior-sample bucket; the top
//  wallets' next-quarter ROI with its CI around zero.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { waitFor } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { card } from '../../../support/e/research';
import { chartIn } from '../../../support/e/charts';
import FundingSection from '@/systemPages/AdminPages/Edges/SmartMoney/FundingSection/FundingSection';
import LuckSection from '@/systemPages/AdminPages/Edges/SmartMoney/LuckSection/LuckSection';
import PersistenceSection from '@/systemPages/AdminPages/Edges/SmartMoney/PersistenceSection/PersistenceSection';


vi.mock('@/components/Charts/BarChart/BarChart', async () => (await import('../../../support/e/charts')).chartStub('BarChart'));
vi.mock('@/components/Charts/DotWhiskerChart/DotWhiskerChart', async () => (await import('../../../support/e/charts')).chartStub('DotWhiskerChart'));







// -----------------------------------------------------------
// chartOf
// -----------------------------------------------------------
//
// Waits for the card titled `title` to hand its chart of kind
// `kind` some rows, and gives back what it handed.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function chartOf(title, kind) {
  let props;
  await waitFor(() => {
    props = chartIn(card(title), kind);
    expect(props.data.length).toBeGreaterThan(0);
  });
  return props;
}







// -----------------------------------------------------------
// Who funds whom
// -----------------------------------------------------------

describe('charts — who funds whom', () => {

  it('plots each tier\'s PnL in dollars with its CI, as diverging bars around zero', async () => {
    renderPage(<FundingSection filters={{ universe: 'rest' }} />);

    const chart = await chartOf('Who funds whom', 'BarChart');
    expect(chart.data.map((row) => row.label)).toEqual(['< $100', '$100–1k', '$1k–10k', '$10k–100k', '$100k–1M', '$1M–10M', '> $10M']);
    expect(chart.data[0].pnl).toBeCloseTo(-4611420, 0);
    expect(chart.data[0].pnl_lo).toBeCloseTo(-5229827, 0);
    expect(chart.data[6].pnl_hi).toBeCloseTo(292588659, 0);
    expect(chart.series).toEqual([{ key: 'pnl', name: 'PnL', errors: { lo: 'pnl_lo', hi: 'pnl_hi' } }]);
    expect(chart).toMatchObject({ categoryKey: 'label', orientation: 'horizontal', diverging: true, reference: { value: 0 } });
  });
});







// -----------------------------------------------------------
// Skill or luck
// -----------------------------------------------------------

describe('charts — skill or luck', () => {

  it('sets the real share with t > 2 against luck alone per stratum, in fixed colors', async () => {
    renderPage(<LuckSection filters={{ universe: 'rest' }} />);

    const chart = await chartOf('Skill or luck?', 'BarChart');
    expect(chart.data.map((row) => [row.label, row.real_share_t_gt2, row.null_share_t_gt2])).toEqual([
      ['10–19', 0.059942, 0.021214], ['20–49', 0.093151, 0.021857], ['100–299', 0.034314, 0.023305], ['1000+', 0.074974, 0.024067],
    ]);
    expect(chart.series).toEqual([
      { key: 'real_share_t_gt2', name: 'Real data', colorIndex: 0 },
      { key: 'null_share_t_gt2', name: 'Luck alone', colorIndex: 1 },
    ]);
    expect(chart).toMatchObject({ orientation: 'horizontal' });
  });


  it('plots the averaged IC per prior-sample bucket around zero', async () => {
    renderPage(<LuckSection filters={{ universe: 'rest' }} />);

    const chart = await chartOf('Sample size is everything', 'BarChart');
    expect(chart.data.map((row) => row.label)).toEqual(['1–2', '3–4', '5–9', '10–19', '100–299', '300+']);
    expect(chart.data[5].ic).toBeCloseTo((0.330816 + 0.235003) / 2, 9);
    expect(chart.data[5].windows).toBe(2);
    expect(chart.series).toEqual([{ key: 'ic', name: 'Mean IC' }]);
    expect(chart).toMatchObject({ reference: { value: 0 } });
  });
});







// -----------------------------------------------------------
// Persistence
// -----------------------------------------------------------

describe('charts — does skill persist', () => {

  it('plots the top groups\' next-quarter ROI with its CI around zero, selection before hold-out', async () => {
    renderPage(<PersistenceSection filters={{ universe: 'rest' }} />);

    const chart = await chartOf('Does skill persist into the next quarter?', 'DotWhiskerChart');
    expect(chart.data).toEqual([
      { label: 'Top 100 · 2023–25 selection', value: 0.01887, lo: 0.011314, hi: 0.028186 },
      { label: 'Top 100 · 2026 hold-out', value: 0.020624, lo: 0.013571, hi: 0.029043 },
      { label: 'Top 1,000 · 2023–25 selection', value: 0.018896, lo: 0.013134, hi: 0.024158 },
      { label: 'Top 1,000 · 2026 hold-out', value: 0.025654, lo: 0.021638, hi: 0.029322 },
    ]);
    expect(chart).toMatchObject({ name: 'ROI', reference: { value: 0 } });
  });
});
