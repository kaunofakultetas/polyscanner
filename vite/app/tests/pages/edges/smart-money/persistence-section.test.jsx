// -----------------------------------------------------------
//  [*] Tests — SmartMoney › PersistenceSection ("Does skill
//  persist into the next quarter?", "Top wallets by score")
//
//  Does skill persist? With the study's recommended score,
//  from the universe's q3_topn_<universe> and
//  top_wallets_<universe> tables. The persistence card: the
//  top 100 and top 1,000 in the 2023–25 selection and the 2026
//  hold-out, in that order (other scores left out), each with
//  its turnover, next-quarter ROI with its CI, its edge in pp
//  and its maker share; the takeaway on the top 1,000's
//  hold-out and how much of it is market making, nothing
//  without that row. The top wallets panel: the first 100 by
//  the score, each address linked to its wallet page, with its
//  score, markets, turnover, signed PnL and ROI, category
//  focus, maker share and trading style in words — the
//  whole row opening the wallet, as the panel says. Each
//  panel's empty, loading and failed states on its own; and
//  the backend contract matrix of the two tables.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { WALLET_MAKER, WALLET_SHARP } from '../../../support/backend/fixtures';
import { answerTable, bodyRows, card, headerTexts, refuseTable, showTable, tableRows, tableWith } from '../../../support/e/research';
import PersistenceSection from '@/systemPages/AdminPages/Edges/SmartMoney/PersistenceSection/PersistenceSection';


// The two panels' titles
const TOPN = 'Does skill persist into the next quarter?';
const WALLETS = 'Top wallets by score';

// The takeaway outside crypto up/down
const HOLDOUT = 'The top 1,000 by score earned +2.57% [+2.16%, +2.93%] the next quarter in the 2026 hold-out, but they were the maker on 69% of their volume: the most persistent skill is market making, i.e. capturing the spread, not predicting outcomes.';







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section for a universe — outside crypto up/down unless
// the test names the other.
//
// Used by:
//   - the tests and the contract matrix (below)
// -----------------------------------------------------------

function renderSection(universe = 'rest') {
  return renderPage(<PersistenceSection filters={{ universe }} />);
}







// -----------------------------------------------------------
// walletTable
// -----------------------------------------------------------
//
// The top wallets' table, once its rows are in.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

async function walletTable() {
  await within(card(WALLETS)).findByRole('link', { name: '0x6b6b…6b6b' });
  return within(card(WALLETS)).getByRole('table', { name: 'Top wallets by skill score' });
}







// -----------------------------------------------------------
// The persistence card
// -----------------------------------------------------------

describe('PersistenceSection — does skill persist', () => {

  it('names the top wallets\' next-quarter return in the universe, with CIs', async () => {
    renderSection();

    expect(within(card(TOPN)).getByText('Pooled next-quarter return of the top wallets by score · non-Up/Down markets · 95% CI')).toBeInTheDocument();
    await screen.findByText(HOLDOUT);
  });


  it('asks for the universe\'s top-N and top-wallet tables', async () => {
    const calls = given.capture('get', '/edges/skill/results/:name', ({ params }) => tableWith('skill', params.name));
    renderSection('updown');
    await screen.findByText(/^The top 1,000 by score/);

    expect(calls.map((call) => call.params.name).sort()).toEqual(['q3_topn_updown', 'top_wallets_updown']);
  });


  it('quotes the top 1,000\'s hold-out return and how much of it is market making', async () => {
    renderSection();

    expect(await screen.findByText(HOLDOUT)).toBeInTheDocument();
  });


  it('lists the top 100 and 1,000 in both periods with turnover, ROI, edge and maker share', async () => {
    const { user } = renderSection();
    await screen.findByText(HOLDOUT);

    const table = await showTable(user, TOPN);

    expect(headerTexts(table)).toEqual(['Group', 'Volume', 'ROI', 'Edge', 'Maker share']);
    expect(bodyRows(table)).toEqual([
      ['Top 100 · 2023–25 selection', '$389.5M', '+1.89% [+1.13%, +2.82%]', '+0.77 pp', '69%'],
      ['Top 100 · 2026 hold-out', '$61M', '+2.06% [+1.36%, +2.90%]', '+1.36 pp', '83%'],
      ['Top 1,000 · 2023–25 selection', '$1.5B', '+1.89% [+1.31%, +2.42%]', '+0.85 pp', '65%'],
      ['Top 1,000 · 2026 hold-out', '$439.7M', '+2.57% [+2.16%, +2.93%]', '+1.20 pp', '69%'],
    ]);
  });


  it('reads the crypto up/down universe\'s own rows', async () => {
    renderSection('updown');

    expect(await screen.findByText('The top 1,000 by score earned +1.40% [+1.32%, +1.48%] the next quarter in the 2026 hold-out, but they were the maker on 62% of their volume: the most persistent skill is market making, i.e. capturing the spread, not predicting outcomes.')).toBeInTheDocument();
  });


  it('says nothing without the top 1,000\'s hold-out row', async () => {
    answerTable('skill', 'q3_topn_rest', (rows) => rows.filter((row) => !(row.top_n === 1000 && row.period === 'holdout' && row.score === 'tstat_roi_g')));
    const { user } = renderSection();

    await within(card(TOPN)).findByRole('button', { name: 'Table' });
    expect(screen.queryByText(/^The top 1,000 by score/)).toBeNull();
    expect(bodyRows(await showTable(user, TOPN))).toHaveLength(3);
  });


  it('says there is no data without the recommended score\'s rows', async () => {
    answerTable('skill', 'q3_topn_rest', (rows) => rows.filter((row) => row.score !== 'tstat_roi_g'));
    renderSection();

    expect(await within(card(TOPN)).findByText('No data')).toBeInTheDocument();
  });


  it('says the score is a floored ROI t-statistic of positive-edge wallets, before fees', async () => {
    renderSection();
    await screen.findByText(HOLDOUT);

    expect(within(card(TOPN)).getByText('The score is the ROI t-statistic with its variance floored, for wallets with a positive price edge only; before fees.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The top wallets
// -----------------------------------------------------------

describe('PersistenceSection — the top wallets', () => {

  it('lists the wallets by the score with their markets, turnover, PnL, ROI, focus, maker share and style', async () => {
    renderSection();

    const table = await walletTable();
    expect(headerTexts(table)).toEqual(['#', 'Wallet', 'Score (t)', 'Markets', 'Volume', 'PnL', 'ROI', 'Category', 'Maker share', 'Style']);
    expect(bodyRows(table)).toEqual([
      ['1', '0x6b6b…6b6b', '115.72', '23', '$17.6K', '+$3.9K', '+22.0%', 'Politics · 100%', '100%', 'Market maker'],
      ['2', '0x9e9e…9e9e', '85.87', '17', '$11.1K', '+$3.1K', '+27.4%', 'Politics · 99%', '0%', 'Mixed'],
      ['3', '0x5a5a…5a5a', '11.86', '12,165', '$3.8K', '+$1.1K', '+28.7%', 'Sports · 100%', '98%', 'Directional'],
    ]);
  });


  it('links every address to its wallet page', async () => {
    renderSection();
    await walletTable();

    expect(screen.getByRole('link', { name: '0x6b6b…6b6b' })).toHaveAttribute('href', `/wallets/${WALLET_MAKER}`);
    expect(screen.getByRole('link', { name: '0x5a5a…5a5a' })).toHaveAttribute('href', `/wallets/${WALLET_SHARP}`);
    expect(screen.getByRole('link', { name: '0x9e9e…9e9e' })).toHaveAttribute('href', `/wallets/${tableRows('skill', 'top_wallets_rest')[1].address}`);
  });


  it('opens a wallet from anywhere on its row, as the panel says ("a row opens its wallet")', async () => {
    const { user } = renderPage(
      <Routes>
        <Route path="/" element={<PersistenceSection filters={{ universe: 'rest' }} />} />
        <Route path="/wallets/:address" element={<p>The wallet page</p>} />
      </Routes>,
    );
    await walletTable();

    await user.click(screen.getByText('115.72'));

    expect(await screen.findByText('The wallet page')).toBeInTheDocument();
  });


  it('shows the first 100 wallets of a longer list', async () => {
    const rows = tableRows('skill', 'top_wallets_rest');
    answerTable('skill', 'top_wallets_rest', () => Array.from({ length: 120 }, (_, i) => ({ ...rows[i % 3], rank: i + 1, address: `0x${(i + 1).toString(16).padStart(40, '0')}` })));
    renderSection();

    const table = await within(card(WALLETS)).findByRole('table', { name: 'Top wallets by skill score' });
    await within(table).findByText('100');
    // read once — every role query walks the whole table
    const shown = bodyRows(table);
    expect(shown).toHaveLength(100);
    expect(shown[99][0]).toBe('100');
    // a minute, not the suite's 20 s: 100 wallet rows take up to
    // ~14 s to render and read back when every core is busy
  }, 60000);


  it('writes a losing wallet\'s PnL and ROI with a minus, an unknown style as the study wrote it', async () => {
    answerTable('skill', 'top_wallets_rest', (rows) => rows.map((row, i) => (i === 2 ? { ...row, pnl_usd: -1102.13, roi: -0.286729, style: 'hedger', category_focus: 'esports' } : row)));
    renderSection();

    const row = bodyRows(await walletTable())[2];
    expect(row.slice(5)).toEqual(['−$1.1K', '−28.7%', 'esports · 100%', '98%', 'hedger']);
  });


  it('reads the crypto up/down universe\'s own wallets', async () => {
    renderSection('updown');

    const table = await walletTable();
    expect(bodyRows(table)).toEqual([
      ['1', '0x6b6b…6b6b', '105.95', '28,617', '$72.6M', '+$874.9K', '+1.2%', 'Crypto Up/Down · 100%', '81%', 'Market maker'],
    ]);
  });


  it('shows an empty list as headers alone', async () => {
    answerTable('skill', 'top_wallets_rest', () => []);
    renderSection();
    await screen.findByText(HOLDOUT);

    await settle(100);
    const table = within(card(WALLETS)).getByRole('table', { name: 'Top wallets by skill score' });
    expect(bodyRows(table)).toHaveLength(0);
  });


  it('spins in its own panel while the wallets are on their way', async () => {
    given.hang('get', '/edges/skill/results/top_wallets_rest');
    renderSection();
    await screen.findByText(HOLDOUT);

    expect(within(card(WALLETS)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed wallet table in its own panel, and recovers on retry', async () => {
    given.sequence('get', '/edges/skill/results/top_wallets_rest', [{ status: 500, body: { error: 'internal server error' } }, { body: tableWith('skill', 'top_wallets_rest') }]);
    const { user } = renderSection();

    expect(await within(card(WALLETS)).findByText(SAYS.server)).toBeInTheDocument();
    expect(await screen.findByText(HOLDOUT)).toBeInTheDocument();
    await user.click(within(card(WALLETS)).getByRole('button', { name: 'Try again' }));

    expect(await walletTable()).toBeInTheDocument();
  });


  it('shows a failed top-N table in its card, the wallets standing', async () => {
    refuseTable('skill', 'q3_topn_rest');
    renderSection();

    await expectQueryError({ summary: SAYS.notFound, detail: 'no result table skill/q3_topn_rest' });
    expect(await walletTable()).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The two tables under every answer they can get, both at
// once (the top wallets' body for both): a failure is the
// red QueryError in each panel, the loading state their
// spinners, the data the wallets' links.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/skill/results/:name',
  fixture: tableWith('skill', 'top_wallets_rest'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: TOPN }),
  loaded: async () => { expect(await screen.findByRole('link', { name: '0x6b6b…6b6b' })).toBeInTheDocument(); },
  failed: async (says) => {
    expect(await within(card(TOPN)).findByText(says.summary)).toBeInTheDocument();
    expect(await within(card(WALLETS)).findByText(says.summary)).toBeInTheDocument();
  },
  loading: () => within(card(WALLETS)).getByRole('progressbar'),
});
