// -----------------------------------------------------------
//  [*] Tests — CryptoUpDown: WalletsSection (Q4), who makes
//  and who loses money
//
//  The section against the backend double: the wallets
//  grouped by volume rank (the top 100 against the > 10,000
//  tail, gross and after the modelled fees), the share of
//  volume the top 10 / 100 / 1,000 hold per horizon and
//  pooled for the page's period, the gross return per $ of
//  the maker and the taker side with the reading of the
//  page's horizon (makers earn what takers pay, a horizon the
//  takers won, both about zero, the same sign), every value
//  in the table views; the named wallets — 50 by volume, 25
//  best and 25 worst by PnL — each linked to its wallet page,
//  with its PnL and CI, maker share, the "Late certainty" tag
//  of a late-certainty bot and its pick-off share; the empty,
//  loading and failed states; and the backend contracts of
//  its four tables.
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import * as f from '../../../support/backend/fixtures';
import WalletsSection from '@/systemPages/AdminPages/Edges/CryptoUpDown/WalletsSection/WalletsSection';


// The cards' titles and the wallets table's caption
const BUCKETS = 'Who earns and who pays';
const CONCENTRATION = 'How concentrated the volume is';
const ROLES = 'Makers and takers';
const WALLETS = 'Wallets';
const WALLETS_TABLE = 'The study\'s wallets';

// The default setting's takeaways
const BUCKETS_TAKEAWAY = 'The top 100 wallets (maker share 68% and 61%) made +$28.1M gross and +$22.5M after fees; the 687.5K smallest lost −$40.5M.';
const CONCENTRATION_TEST = 'TEST: 465.9K wallets traded; the top 10 / 100 / 1,000 hold 10.5% / 30.8% / 59.3% of the volume.';
const ROLES_15M = '15 min: makers +0.02% per $1 (+$136.5K), takers 0.00% (+$13.5K) — both sides near zero.';

// The invented wallets of the fixture lists besides the maker
const RUNNER = `0x${'1e'.repeat(20)}`;
const TAILER = `0x${'2f'.repeat(20)}`;
const BURST = `0x${'3a'.repeat(20)}`;







// -----------------------------------------------------------
// renderWallets
// -----------------------------------------------------------
//
// The section with the page's filters, on the page's route.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderWallets(horizon = '15m', period = 'test') {
  return renderPage(<WalletsSection filters={{ horizon, period }} />, { route: '/edges/crypto-updown' });
}







// -----------------------------------------------------------
// walletsTable
// -----------------------------------------------------------
//
// The named-wallets table, found by its caption once it is
// there.
//
// Used by:
//   - the named-wallet tests (below)
// -----------------------------------------------------------

function walletsTable() {
  return screen.findByRole('table', { name: WALLETS_TABLE });
}







// -----------------------------------------------------------
// The volume-rank buckets
// -----------------------------------------------------------
//
// PnL after the modelled taker fees by the wallet's place in
// the volume ranking, over the whole sample.
// -----------------------------------------------------------

describe('WalletsSection — the volume-rank buckets', () => {

  beforeEach(() => quietCharts());


  it('reads the top 100\'s gross and net PnL against what the tail lost', async () => {
    renderWallets();
    const buckets = await findCard(BUCKETS);
    expect(await within(buckets).findByText(BUCKETS_TAKEAWAY)).toBeInTheDocument();
    expect(within(buckets).getByText('PnL after the modeled taker fees by the wallet\'s place in the volume ranking · whole period')).toBeInTheDocument();
    expect(within(buckets).getByText('Rank — by the wallet\'s total volume in the Up/Down markets. Fees modeled on the recovered regimes.')).toBeInTheDocument();
  });


  it('lists every bucket with its wallets, shares, gross and net PnL in the table view', async () => {
    const { user } = renderWallets();
    const buckets = await findCard(BUCKETS);
    await within(buckets).findByText(BUCKETS_TAKEAWAY);
    const table = await openTable(user, buckets);
    expect(tableHeaders(table)).toEqual(['Rank', 'Wallets', 'Volume share', 'Maker share', 'Gross PnL', 'After fees', 'Profitable']);
    expect(tableRows(table)).toEqual([
      ['Top 10', '10', '8.1%', '68%', '+$9.2M', '+$7.9M', '100%'],
      ['11–100', '90', '19.2%', '61%', '+$18.9M', '+$14.6M', '90%'],
      ['101–1,000', '900', '28.2%', '56%', '+$12.7M', '+$6.1M', '60%'],
      ['1,001–10,000', '9,000', '24.4%', '37%', '−$9.4M', '−$18.1M', '31%'],
      ['> 10,000', '687,485', '20.1%', '23%', '−$31.5M', '−$40.5M', '29%'],
    ]);
  });


  it('gives each PnL cell the exact amount as its tooltip', async () => {
    const { user } = renderWallets();
    const buckets = await findCard(BUCKETS);
    await within(buckets).findByText(BUCKETS_TAKEAWAY);
    const table = await openTable(user, buckets);
    expect(within(table).getByText('+$9.2M')).toHaveAttribute('title', '+$9,186,173');
  });


  it('ignores a bucket it has no label for and reads nothing without the tail', async () => {
    answerTable('crypto_updown', 'q4_rank_buckets', (rows) => [...rows.filter((row) => row.vol_rank !== '10001-max'), { ...rows[0], vol_rank: 'unranked' }]);
    const { user } = renderWallets();
    const buckets = await findCard(BUCKETS);
    await within(buckets).findByRole('button', { name: 'Table' });
    expect(within(buckets).queryByText(/^The top 100 wallets/)).toBeNull();
    expect(tableRows(await openTable(user, buckets)).map(([label]) => label)).toEqual(['Top 10', '11–100', '101–1,000', '1,001–10,000']);
  });
});







// -----------------------------------------------------------
// Concentration
// -----------------------------------------------------------
//
// The share of wallet volume held by the largest wallets,
// per horizon and pooled, for the page's period.
// -----------------------------------------------------------

describe('WalletsSection — how concentrated the volume is', () => {

  beforeEach(() => quietCharts());


  it('reads the pooled wallets and the top 10 / 100 / 1,000 shares of TEST', async () => {
    renderWallets();
    const concentration = await findCard(CONCENTRATION);
    expect(await within(concentration).findByText(CONCENTRATION_TEST)).toBeInTheDocument();
    expect(within(concentration).getByText('Volume share of the largest wallets · TEST')).toBeInTheDocument();
    expect(within(concentration).getByText('Longer horizons have smaller books — their volume is more concentrated.')).toBeInTheDocument();
  });


  it('lists the horizons in reading order, the pooled row last, in the table view', async () => {
    const { user } = renderWallets();
    const concentration = await findCard(CONCENTRATION);
    await within(concentration).findByText(CONCENTRATION_TEST);
    const table = await openTable(user, concentration);
    expect(tableHeaders(table)).toEqual(['Horizon', 'Wallets', 'Volume', 'Top 10', 'Top 100', 'Top 1,000']);
    expect(tableRows(table)).toEqual([
      ['5 min', '314,475', '$1.7B', '10.6%', '31.8%', '61.7%'],
      ['15 min', '170,225', '$797.4M', '14.7%', '39.5%', '69.8%'],
      ['All', '465,905', '$2.8B', '10.5%', '30.8%', '59.3%'],
    ]);
  });


  it('names the three series in the legend', async () => {
    renderWallets();
    const concentration = await findCard(CONCENTRATION);
    await within(concentration).findByText(CONCENTRATION_TEST);
    expect(within(concentration).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Top 10', 'Top 100', 'Top 1,000']);
  });


  it('follows the period', async () => {
    renderWallets('15m', 'train');
    expect(await screen.findByText('TRAIN: 325.3K wallets traded; the top 10 / 100 / 1,000 hold 10.2% / 35.4% / 62.7% of the volume.')).toBeInTheDocument();
    expect(screen.getByText('Volume share of the largest wallets · TRAIN')).toBeInTheDocument();
  });


  it('reads nothing without the pooled row', async () => {
    answerTable('crypto_updown', 'q4_concentration', (rows) => rows.filter((row) => row.horizon !== 'ALL'));
    renderWallets();
    const concentration = await findCard(CONCENTRATION);
    await within(concentration).findByRole('button', { name: 'Table' });
    expect(within(concentration).queryByText(/^TEST: .* wallets traded; /)).toBeNull();
  });
});







// -----------------------------------------------------------
// Makers and takers
// -----------------------------------------------------------
//
// The gross return per $ of each side per horizon, read for
// the page's horizon.
// -----------------------------------------------------------

describe('WalletsSection — makers and takers', () => {

  beforeEach(() => quietCharts());


  it('reads the 15 min sides as both about zero', async () => {
    renderWallets();
    const roles = await findCard(ROLES);
    expect(await within(roles).findByText(ROLES_15M)).toBeInTheDocument();
    expect(within(roles).getByText('Return per $1 by side · TEST · before fees')).toBeInTheDocument();
  });


  it('lists each horizon\'s turnover and both sides\' return and PnL in the table view', async () => {
    const { user } = renderWallets();
    const roles = await findCard(ROLES);
    await within(roles).findByText(ROLES_15M);
    const table = await openTable(user, roles);
    expect(tableHeaders(table)).toEqual(['Horizon', 'Volume', 'Makers', 'Makers\' PnL', 'Takers', 'Takers\' PnL']);
    expect(tableRows(table)).toEqual([
      ['5 min', '$3.4B', '+0.35%', '+$5M', '−0.35%', '−$5.2M'],
      ['15 min', '$1.6B', '+0.02%', '+$136.5K', '0.00%', '+$13.5K'],
    ]);
  });


  it('reads the 5 min makers earning at the takers\' expense', async () => {
    renderWallets('5m');
    expect(await screen.findByText('5 min: makers +0.35% per $1 (+$5M), takers −0.35% (−$5.2M) — makers earn at the takers\' expense.')).toBeInTheDocument();
  });


  it('reads a horizon the takers won', async () => {
    renderWallets('1d', 'train');
    expect(await screen.findByText('1 d: makers −0.08% per $1 (−$152.3K), takers +0.08% (+$152.2K) — the takers won on this horizon.')).toBeInTheDocument();
  });


  it('says both sides share a sign when neither is about zero and they agree', async () => {
    answerTable('crypto_updown', 'q4_role_pnl', (rows) => rows.map((row) => (row.period === 'test' && row.horizon === '5m' ? { ...row, pnl_per_usd: 0.002, pnl: 3000000 } : row)));
    renderWallets('5m');
    expect(await screen.findByText(/— both sides share the same sign\.$/)).toBeInTheDocument();
  });


  it('reads nothing for a horizon without role rows, while the chart keeps the others', async () => {
    const { user } = renderWallets('4h');
    const roles = await findCard(ROLES);
    await within(roles).findByRole('button', { name: 'Table' });
    expect(within(roles).queryByText(/makers .* per \$1/)).toBeNull();
    expect(tableRows(await openTable(user, roles))).toHaveLength(2);
  });


  it('fills a horizon with only one side\'s row with dashes for the other', async () => {
    answerTable('crypto_updown', 'q4_role_pnl', (rows) => rows.filter((row) => !(row.period === 'test' && row.horizon === '5m' && row.maker === 'False')));
    const { user } = renderWallets();
    const roles = await findCard(ROLES);
    await within(roles).findByText(ROLES_15M);
    expect(tableRows(await openTable(user, roles))[0]).toEqual(['5 min', '$1.7B', '+0.35%', '+$5M', '—', '—']);
  });
});







// -----------------------------------------------------------
// The named wallets
// -----------------------------------------------------------
//
// Three lists of the study's wallets, each address opening
// its wallet page.
// -----------------------------------------------------------

describe('WalletsSection — the named wallets', () => {

  beforeEach(() => quietCharts());


  it('starts on the largest volume, with every column\'s meaning in its header', async () => {
    renderWallets();
    const table = await walletsTable();
    const panel = card(WALLETS);
    expect(within(panel).getByRole('button', { name: 'Largest volume' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(panel).getByText('Whole period · gross PnL with 95% CI and after the modeled taker fees')).toBeInTheDocument();
    expect(tableHeaders(table)).toEqual(['#', 'Wallet', 'Volume', 'Rank', 'Markets', 'Maker share', 'Gross PnL', 'After fees', 'Per $1', 'Extreme prices', 'Pick-off']);
    expect(within(table).getByRole('columnheader', { name: 'Rank' })).toHaveAttribute('title', 'Rank by volume');
    expect(within(table).getByRole('columnheader', { name: 'Extreme prices' })).toHaveAttribute('title', 'Share of volume at prices ≤ 0.1 or ≥ 0.9');
    expect(within(table).getByRole('columnheader', { name: 'Pick-off' })).toHaveAttribute('title', 'Stale-quote share of the taker volume');
  });


  it('lists the volume leaders in the table\'s order, tagging a late-certainty bot', async () => {
    renderWallets();
    const table = await walletsTable();
    expect(tableRows(table)).toEqual([
      ['1', '0x6b6b…6b6b', '$152.2M', '1', '58,481', '65%', '+$1M[+$711.5K, +$1.3M]', '+$984.4K', '+0.7%', 'Late certainty97%', '0.2%'],
      ['2', '0x1e1e…1e1e', '$90.8M', '2', '33,939', '60%', '+$2.4M[+$2M, +$2.8M]', '+$2.1M', '+2.6%', '2%', '12.8%'],
    ]);
  });


  it('links each address to its wallet page', async () => {
    renderWallets();
    const table = await walletsTable();
    expect(within(table).getByRole('link', { name: '0x6b6b…6b6b' })).toHaveAttribute('href', `/wallets/${f.WALLET_MAKER}`);
    expect(within(table).getByRole('link', { name: '0x1e1e…1e1e' })).toHaveAttribute('href', `/wallets/${RUNNER}`);
  });


  it('switches to the best and the worst PnL, numbering each list from 1', async () => {
    const { user } = renderWallets();
    const table = await walletsTable();
    const panel = card(WALLETS);
    await user.click(within(panel).getByRole('button', { name: 'Largest profit' }));
    expect(tableRows(table).map((row) => row.slice(0, 2))).toEqual([['1', '0x1e1e…1e1e']]);
    await user.click(within(panel).getByRole('button', { name: 'Largest loss' }));
    expect(tableRows(table)).toEqual([
      ['1', '0x2f2f…2f2f', '$9.1M', '114', '11,009', '31%', '−$401K[−$578.6K, −$247.3K]', '−$431.3K', '−4.4%', '38%', '2.7%'],
      ['2', '0x3a3a…3a3a', '$3.8M', '299', '34', '47%', '−$290.5K[−$290.5K, −$290.5K]', '−$290.8K', '−7.6%', 'Late certainty100%', '—'],
    ]);
    expect(within(table).getByRole('link', { name: '0x3a3a…3a3a' })).toHaveAttribute('href', `/wallets/${BURST}`);
    expect(within(table).getByRole('link', { name: '0x2f2f…2f2f' })).toHaveAttribute('href', `/wallets/${TAILER}`);
  });


  it('leaves the CI line out for a wallet without one', async () => {
    answerTable('crypto_updown', 'q4_top_wallets', (rows) => rows.map((row) => (row.address === RUNNER ? { ...row, pnl_lo: null, pnl_hi: null } : row)));
    renderWallets();
    const table = await walletsTable();
    expect(tableRows(table)[1][6]).toBe('+$2.4M');
  });


  it('says "No wallets in this list" for a list without wallets', async () => {
    answerTable('crypto_updown', 'q4_top_wallets', (rows) => rows.filter((row) => row.list === 'top_volume'));
    const { user } = renderWallets();
    await walletsTable();
    await user.click(within(card(WALLETS)).getByRole('button', { name: 'Largest profit' }));
    expect(within(card(WALLETS)).getByText('No wallets in this list')).toBeInTheDocument();
  });


  it('shows "Loading the wallets…" while the wallets load and the failure in the panel when they fail', async () => {
    given.hang('get', '/edges/crypto_updown/results/q4_top_wallets');
    const { unmount } = renderWallets();
    expect(await screen.findByText('Loading the wallets…')).toBeInTheDocument();
    unmount();
    given.error('get', '/edges/crypto_updown/results/q4_top_wallets', 'internal server error', 500);
    renderWallets();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(WALLETS)).getByRole('alert')).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: WALLETS_TABLE })).toBeNull();
  });
});







// -----------------------------------------------------------
// Loading and failures of the charts
// -----------------------------------------------------------
//
// Each chart card follows its own table.
// -----------------------------------------------------------

describe('WalletsSection — loading and failures of the charts', () => {

  beforeEach(() => quietCharts());


  it('holds a spinner in the card whose table is on its way', async () => {
    given.hang('get', '/edges/crypto_updown/results/q4_concentration');
    renderWallets();
    await screen.findByText(BUCKETS_TAKEAWAY);
    expect(within(card(CONCENTRATION)).getByRole('progressbar')).toBeInTheDocument();
    expect(within(card(ROLES)).queryByRole('progressbar')).toBeNull();
  });


  it('shows a failed read in its own card', async () => {
    given.error('get', '/edges/crypto_updown/results/q4_role_pnl', 'internal server error', 500);
    renderWallets();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(ROLES)).getByRole('alert')).toBeInTheDocument();
    expect(await within(card(BUCKETS)).findByText(BUCKETS_TAKEAWAY)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// walletsContract
// -----------------------------------------------------------
//
// The backend contract of one of the section's tables: its
// failure is the QueryError in the card it feeds, its
// loading that card's spinner (or the wallets panel's
// loading line), its data the text the test names.
//
// Used by:
//   - the backend contracts (below)
// -----------------------------------------------------------

function walletsContract(name, title, landed, loading = () => within(card(title)).getByRole('progressbar')) {
  describeEndpointContract({
    path: `/edges/crypto_updown/results/${name}`,
    fixture: RESULT_TABLES[`crypto_updown/${name}`],
    route: '/edges/crypto-updown',
    render: () => { quietCharts(); renderWallets(); },
    chrome: () => card(title),
    loaded: async () => { expect(await screen.findByText(landed)).toBeInTheDocument(); },
    failed: expectQueryError,
    loading,
  });
}







// -----------------------------------------------------------
// Backend contracts
// -----------------------------------------------------------
//
// The four tables, each failing into its own card or panel.
// -----------------------------------------------------------

walletsContract('q4_rank_buckets', BUCKETS, BUCKETS_TAKEAWAY);


walletsContract('q4_concentration', CONCENTRATION, CONCENTRATION_TEST);


walletsContract('q4_role_pnl', ROLES, ROLES_15M);


walletsContract('q4_top_wallets', WALLETS, '0x6b6b…6b6b', () => screen.getByText('Loading the wallets…'));
