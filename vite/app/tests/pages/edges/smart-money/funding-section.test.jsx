// -----------------------------------------------------------
//  [*] Tests — SmartMoney › FundingSection ("Who funds
//  whom")
//
//  Who funds whom: lifetime resolved PnL by wallet tier, read
//  from the table the universe and the dimension name
//  (q1_tiers_<volume|maker>_<rest|updown>): the subtitle naming
//  the universe; the takeaway summing the tiers whose CI is
//  below zero against those whose CI is above it ("—" for a
//  side with none); the "By volume" / "By maker share" switch
//  asking for the other table, and kept when the page
//  switches the universe; the table view — each tier printed
//  with an en dash, its wallets, share profitable, turnover,
//  PnL in dollars with its CI, ROI with its CI and the median
//  wallet; the empty, loading and failed states; and the
//  backend contract matrix of the tier tables.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { describeEndpointContract, expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, showTable, tableWith } from '../../../support/e/research';
import FundingSection from '@/systemPages/AdminPages/Edges/SmartMoney/FundingSection/FundingSection';


// The card's title
const TITLE = 'Who funds whom';

// The takeaway by turnover outside crypto up/down
const BY_VOLUME = 'The reliably losing tiers (< $100, $100–1k, $1k–10k, $10k–100k, $100k–1M) lose −$228.2M between them; the reliably profitable ones ($1M–10M, > $10M) earn +$227M.';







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
  return renderPage(<FundingSection filters={{ universe }} />);
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------

describe('FundingSection — the card', () => {

  it('names the PnL by wallet tier of the universe, with CIs', async () => {
    renderSection();

    expect(within(card(TITLE)).getByText('PnL in resolved markets by wallet tier · non-Up/Down markets · 95% CI')).toBeInTheDocument();
    await screen.findByText(BY_VOLUME);
  });


  it('names the crypto up/down universe when it is chosen', async () => {
    renderSection('updown');

    expect(within(card(TITLE)).getByText('PnL in resolved markets by wallet tier · crypto Up/Down markets · 95% CI')).toBeInTheDocument();
    await screen.findByText(/^The reliably losing tiers/);
  });


  it('asks for the turnover tiers of the universe first', async () => {
    const calls = given.capture('get', '/edges/skill/results/:name', ({ params }) => tableWith('skill', params.name));
    renderSection('updown');
    await screen.findByText(/^The reliably losing tiers/);

    expect(calls.map((call) => call.params.name)).toEqual(['q1_tiers_volume_updown']);
  });


  it('says the market as a whole returns about zero — what some lose, others win', async () => {
    renderSection();
    await screen.findByText(BY_VOLUME);

    expect(within(card(TITLE)).getByText('A wallet\'s whole life, resolved markets; bootstrap CIs. The market as a whole returns about zero: what some lose, others earn.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The takeaway
// -----------------------------------------------------------

describe('FundingSection — the takeaway', () => {

  it('sums the reliably losing tiers against the reliably winning ones', async () => {
    renderSection();

    expect(await screen.findByText(BY_VOLUME)).toBeInTheDocument();
  });


  it('leaves a tier whose CI spans zero out of both sides', async () => {
    const { user } = renderSection();
    await screen.findByText(BY_VOLUME);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'By maker share' }));

    expect(await screen.findByText('The reliably losing tiers (< 5%, 5–25%) lose −$175.7M between them; the reliably profitable ones (50–75%) earn +$118.3M.')).toBeInTheDocument();
  });


  it('writes "—" for a side without a reliable tier', async () => {
    answerTable('skill', 'q1_tiers_volume_rest', (rows) => rows.filter((row) => row.pnl_lo_m <= 0));
    renderSection();

    expect(await screen.findByText('The reliably losing tiers (< $100, $100–1k, $1k–10k, $10k–100k, $100k–1M) lose −$228.2M between them; the reliably profitable ones (—) earn $0.00.')).toBeInTheDocument();
  });


  it('reads the crypto up/down universe\'s own tiers', async () => {
    renderSection('updown');

    expect(await screen.findByText('The reliably losing tiers (< $100) lose −$1.3M between them; the reliably profitable ones (> $10M) earn +$27.6M.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The dimension switch
// -----------------------------------------------------------

describe('FundingSection — the dimension switch', () => {

  it('starts by turnover', async () => {
    renderSection();
    await screen.findByText(BY_VOLUME);

    expect(within(card(TITLE)).getByRole('button', { name: 'By volume' })).toHaveAttribute('aria-pressed', 'true');
    expect(within(card(TITLE)).getByRole('button', { name: 'By maker share' })).toHaveAttribute('aria-pressed', 'false');
  });


  it('asks for the maker-share tiers of the universe on the switch', async () => {
    const calls = given.capture('get', '/edges/skill/results/:name', ({ params }) => tableWith('skill', params.name));
    const { user } = renderSection();
    await screen.findByText(BY_VOLUME);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'By maker share' }));

    await waitFor(() => expect(calls.map((call) => call.params.name)).toEqual(['q1_tiers_volume_rest', 'q1_tiers_maker_rest']));
    expect(within(card(TITLE)).getByRole('button', { name: 'By maker share' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('builds the table\'s name from both the dimension and the universe', async () => {
    const calls = given.capture('get', '/edges/skill/results/:name', ({ params }) => tableWith('skill', params.name));
    const { user } = renderSection('updown');
    await screen.findByText(/^The reliably losing tiers \(< \$100\)/);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'By maker share' }));

    expect(await screen.findByText('The reliably losing tiers (< 5%, > 95%) lose −$24.6M between them; the reliably profitable ones (50–75%) earn +$14.4M.')).toBeInTheDocument();
    expect(calls.map((call) => call.params.name)).toEqual(['q1_tiers_volume_updown', 'q1_tiers_maker_updown']);
  });


  it('keeps the chosen dimension when the page switches the universe', async () => {
    const calls = given.capture('get', '/edges/skill/results/:name', ({ params }) => tableWith('skill', params.name));
    const { user, rerender } = renderSection('rest');
    await screen.findByText(BY_VOLUME);
    await user.click(within(card(TITLE)).getByRole('button', { name: 'By maker share' }));
    await screen.findByText(/^The reliably losing tiers \(< 5%, 5–25%\)/);

    rerender(<FundingSection filters={{ universe: 'updown' }} />);

    expect(await screen.findByText(/^The reliably losing tiers \(< 5%, > 95%\)/)).toBeInTheDocument();
    expect(calls.map((call) => call.params.name)).toEqual(['q1_tiers_volume_rest', 'q1_tiers_maker_rest', 'q1_tiers_maker_updown']);
    expect(within(card(TITLE)).getByRole('button', { name: 'By maker share' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('stays on the chosen dimension when it is pressed again', async () => {
    const { user } = renderSection();
    await screen.findByText(BY_VOLUME);

    await user.click(within(card(TITLE)).getByRole('button', { name: 'By volume' }));

    expect(within(card(TITLE)).getByRole('button', { name: 'By volume' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText(BY_VOLUME)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The table view
// -----------------------------------------------------------

describe('FundingSection — the table view', () => {

  it('lists every turnover tier with its wallets, profitable share, turnover, PnL, ROI and median', async () => {
    const { user } = renderSection();
    await screen.findByText(BY_VOLUME);

    const table = await showTable(user, TITLE);

    expect(headerTexts(table)).toEqual(['Volume', 'Wallets', 'Profitable', 'Volume', 'PnL', 'ROI', 'Median']);
    expect(bodyRows(table)).toEqual([
      ['< $100', '657,279', '30%', '$21.1M', '−$4.6M [−$5.2M, −$4.1M]', '−21.84% [−24.51%, −19.50%]', '−$1.00'],
      ['$100–1k', '753,363', '31%', '$326.5M', '−$22.8M [−$27.2M, −$19.4M]', '−6.98% [−8.73%, −5.75%]', '−$0.73'],
      ['$1k–10k', '652,966', '33%', '$2.2B', '−$60.9M [−$79.3M, −$49.8M]', '−2.71% [−3.25%, −2.29%]', '−$1.82'],
      ['$10k–100k', '247,195', '35%', '$5.6B', '−$71.5M [−$102.6M, −$49.3M]', '−1.28% [−1.64%, −0.99%]', '−$6.93'],
      ['$100k–1M', '23,612', '45%', '$6.4B', '−$68.4M [−$112.7M, −$33.1M]', '−1.07% [−1.58%, −0.56%]', '−$55.07'],
      ['$1M–10M', '4,714', '56%', '$12.1B', '+$44M [+$8.8M, +$82.7M]', '+0.36% [+0.07%, +0.68%]', '+$277'],
      ['> $10M', '627', '73%', '$19B', '+$183M [+$108.6M, +$292.6M]', '+0.96% [+0.61%, +1.40%]', '+$110.1K'],
    ]);
  });


  it('prints the maker-share tiers with en dashes, a zero median unsigned', async () => {
    const { user } = renderSection();
    await screen.findByText(BY_VOLUME);
    await user.click(within(card(TITLE)).getByRole('button', { name: 'By maker share' }));
    await screen.findByText(/^The reliably losing tiers \(< 5%/);

    const table = await showTable(user, TITLE);

    expect(headerTexts(table)[0]).toBe('Maker share');
    expect(bodyRows(table)).toEqual([
      ['< 5%', '1,526,548', '26%', '$7.4B', '−$128.6M [−$177.1M, −$85M]', '−1.75% [−2.30%, −1.19%]', '−$2.26'],
      ['5–25%', '176,191', '35%', '$5.5B', '−$47.1M [−$76.1M, −$21.3M]', '−0.86% [−1.34%, −0.40%]', '−$6.83'],
      ['25–50%', '322,346', '40%', '$9.3B', '+$32.5M [−$25.7M, +$111.3M]', '+0.35% [−0.30%, +1.09%]', '−$0.24'],
      ['50–75%', '206,613', '48%', '$13.9B', '+$118.3M [+$82.4M, +$155.8M]', '+0.85% [+0.58%, +1.13%]', '$0.00'],
      ['75–95%', '51,993', '49%', '$7.8B', '+$23.2M [−$13.8M, +$58.9M]', '+0.30% [−0.15%, +0.80%]', '$0.00'],
      ['> 95%', '56,065', '46%', '$1.9B', '+$550.4K [−$4.7M, +$4.3M]', '+0.03% [−0.20%, +0.25%]', '$0.00'],
    ]);
  });
});







// -----------------------------------------------------------
// The states
// -----------------------------------------------------------

describe('FundingSection — empty, loading and failed', () => {

  it('says there is no data for a table without tiers', async () => {
    answerTable('skill', 'q1_tiers_volume_rest', () => []);
    renderSection();

    expect(await within(card(TITLE)).findByText('No data')).toBeInTheDocument();
    expect(screen.queryByText(/^The reliably/)).toBeNull();
    expect(within(card(TITLE)).queryByRole('button', { name: 'Table' })).toBeNull();
  });


  it('spins while the tiers are on their way', async () => {
    given.hang('get', '/edges/skill/results/:name');
    renderSection();

    await settle(100);
    expect(within(card(TITLE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows a failed table as the red error, and recovers on retry', async () => {
    given.sequence('get', '/edges/skill/results/:name', [{ error: true }, { body: tableWith('skill', 'q1_tiers_volume_rest') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.network, detail: null });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(BY_VOLUME)).toBeInTheDocument();
  });


  it('says the study published no such table', async () => {
    given.error('get', '/edges/skill/results/:name', 'no result table skill/q1_tiers_volume_rest', 404);
    renderSection();

    await expectQueryError({ summary: SAYS.notFound, detail: 'no result table skill/q1_tiers_volume_rest' });
  });
});







// -----------------------------------------------------------
// Backend contract
// -----------------------------------------------------------
//
// The tier table under every answer it can get: a failure is
// the red QueryError in the card, the loading state its
// spinner, the data the takeaway.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/skill/results/:name',
  fixture: tableWith('skill', 'q1_tiers_volume_rest'),
  render: () => renderSection(),
  chrome: () => screen.getByRole('heading', { level: 2, name: TITLE }),
  loaded: async () => { expect(await screen.findByText(BY_VOLUME)).toBeInTheDocument(); },
  failed: (says) => expectQueryError(says),
  loading: () => within(card(TITLE)).getByRole('progressbar'),
});
