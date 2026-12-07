// -----------------------------------------------------------
//  [*] Tests — TraderTaxonomy: what the charts are handed
//
//  The trader taxonomy sections' charts draw nothing under
//  jsdom, so this file stands them in (support/e/charts) and
//  reads what each section hands its chart: the PnL per
//  archetype best first with its CI as diverging bars; the
//  markouts at resolution with insider_like kept out of the
//  chart (it is chosen from bets that already won, and would
//  dwarf every real group); the insider test's win rate over
//  price per bucket around 1, its whisker the win rate's CI
//  scaled by the price — none for a bucket without a CI.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { waitFor } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { card } from '../../../support/e/research';
import { chartIn } from '../../../support/e/charts';
import useResultTable from '@/hooks/useResultTable';
import ArchetypeSection from '@/systemPages/AdminPages/Edges/TraderTaxonomy/ArchetypeSection/ArchetypeSection';
import MarkoutSection from '@/systemPages/AdminPages/Edges/TraderTaxonomy/MarkoutSection/MarkoutSection';
import InsiderSection from '@/systemPages/AdminPages/Edges/TraderTaxonomy/InsiderSection/InsiderSection';


vi.mock('@/components/Charts/BarChart/BarChart', async () => (await import('../../../support/e/charts')).chartStub('BarChart'));
vi.mock('@/components/Charts/DotWhiskerChart/DotWhiskerChart', async () => (await import('../../../support/e/charts')).chartStub('DotWhiskerChart'));







// -----------------------------------------------------------
// WithTables
// -----------------------------------------------------------
//
// The sections that take one of the page's tables, with that
// table read by the hook the page reads it with, for a market
// group.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function WithTables({ grp }) {
  const profiles = useResultTable('traders', 'seg_archetypes');
  const insider = useResultTable('traders', 'ins_longshot_fresh_stake');
  return (
    <>
      <ArchetypeSection filters={{ grp }} profiles={profiles} />
      <InsiderSection filters={{ grp }} table={insider} />
    </>
  );
}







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
// Who wins and who loses
// -----------------------------------------------------------

describe('charts — PnL by archetype', () => {

  it('plots each archetype\'s PnL with its CI, best first, as diverging bars around zero', async () => {
    renderPage(<WithTables grp="other" />);

    const chart = await chartOf('Who wins and who loses', 'BarChart');
    expect(chart.data.map((row) => row.label)).toEqual([
      'Professional trader', 'Market maker', 'Arbitrageur', 'Insider-like', 'Up/Down bot',
      'Up/Down retail', 'Whale', 'Category specialist', 'Casual trader', 'Active retail',
    ]);
    expect(chart.data[0]).toMatchObject({ archetype: 'pro_trader', pnl: 188773824.411366, pnl_lo: 124903898.862739, pnl_hi: 277209760.203641 });
    expect(chart.series).toEqual([{ key: 'pnl', name: 'PnL', errors: { lo: 'pnl_lo', hi: 'pnl_hi' } }]);
    expect(chart).toMatchObject({ categoryKey: 'label', orientation: 'horizontal', diverging: true, reference: { value: 0 } });
  });
});







// -----------------------------------------------------------
// The markouts
// -----------------------------------------------------------

describe('charts — the markouts', () => {

  it('plots every archetype\'s markout at resolution but insider_like, best first', async () => {
    renderPage(<MarkoutSection filters={{ grp: 'other' }} />);

    const chart = await chartOf('Whose trades are informed', 'BarChart');
    expect(chart.data.map((row) => [row.label, row.bp_res])).toEqual([
      ['Professional trader', 103.362144], ['Market maker', 94.020261], ['Arbitrageur', 59.971615],
      ['Whale', -17.980001], ['Category specialist', -94.639544], ['Active retail', -197.917896],
      ['Up/Down bot', -307.993324], ['Casual trader', -337.813867], ['Up/Down retail', -791.447905],
    ]);
    expect(chart.series).toEqual([{ key: 'bp_res', name: 'Up to resolution' }]);
    expect(chart).toMatchObject({ orientation: 'horizontal', diverging: true, reference: { value: 0 } });
  });


  it('keeps insider_like out of the up/down group\'s chart too', async () => {
    renderPage(<MarkoutSection filters={{ grp: 'updown' }} />);

    const chart = await chartOf('Whose trades are informed', 'BarChart');
    expect(chart.data.map((row) => row.archetype)).toEqual(['hft_updown_bot', 'market_maker', 'casual']);
  });
});







// -----------------------------------------------------------
// The insider test
// -----------------------------------------------------------

describe('charts — the insider test', () => {

  it('plots each bucket\'s win rate over price around 1, the whisker the win rate\'s CI over the price', async () => {
    renderPage(<WithTables grp="other" />);

    const chart = await chartOf('Do fresh wallets\' bets know more?', 'DotWhiskerChart');
    expect(chart.data.map((entry) => entry.label)).toEqual([
      'Fresh wallets · $50–500', 'Fresh wallets · $500–2k', 'Fresh wallets · $2k–10k', 'Fresh wallets · $10k+',
      'Old wallets · $50–500', 'Old wallets · $500–2k', 'Old wallets · $2k–10k', 'Old wallets · $10k+',
    ]);
    const big = chart.data[3];
    expect(big.value).toBe(0.741504);
    expect(big.lo).toBeCloseTo(0.048009 / 0.109347, 9);
    expect(big.hi).toBeCloseTo(0.131836 / 0.109347, 9);
    expect(big.n).toBe(592);
    expect(chart).toMatchObject({ reference: { value: 1, label: 'Fair price' } });
  });


  it('draws no whisker for a bucket without a CI, never a 0–0 one (the up/down fresh ≥ $10k bucket of the real table)', async () => {
    renderPage(<WithTables grp="updown" />);

    const chart = await chartOf('Do fresh wallets\' bets know more?', 'DotWhiskerChart');
    const bucket = chart.data.find((entry) => entry.label === 'Fresh wallets · $10k+');
    expect(bucket.lo).toBeNull();
    expect(bucket.hi).toBeNull();
  });
});
