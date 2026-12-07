// -----------------------------------------------------------
//  [*] Tests — TraderTaxonomy › InsiderSection ("Do fresh
//  wallets' bets know more?")
//
//  Is there an insider edge? From the page's
//  ins_longshot_fresh_stake table for its market group: fresh
//  wallets first, then old ones, each stake bucket in order —
//  its bets, stake, mean price in cents, win rate, the ratio
//  of win rate to price and what copying it 5 minutes later
//  returned ("—" where nobody copied); the takeaway on the
//  fresh wallets' buckets with at least 100 bets — their ratio
//  range and the ≥ $10k bucket's win rate against its price —
//  saying no insider edge was found, or naming the buckets
//  whose CI clears the price; the empty state; the page's
//  table loading or failing as the spinner or the error with
//  its retry. (What the chart is handed — the whiskers — is in
//  charts.test.jsx.)
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../../support/backend/contract';
import { answerTable, bodyRows, card, headerTexts, showTable, tableWith } from '../../../support/e/research';
import useResultTable from '@/hooks/useResultTable';
import InsiderSection from '@/systemPages/AdminPages/Edges/TraderTaxonomy/InsiderSection/InsiderSection';


// The card's title
const TITLE = 'Do fresh wallets\' bets know more?';

// The takeaway outside crypto up/down
const OTHER = 'Fresh wallets\' big longshot bets win no more often than the price implies: wins-to-price ratio 0.74–0.94 (≥ $10k: 8.1% won at a price of 10.9¢) — no insider edge found.';







// -----------------------------------------------------------
// WithInsider
// -----------------------------------------------------------
//
// The section with the page's ins_longshot_fresh_stake table,
// read by the same hook the page reads it with.
//
// Used by:
//   - renderSection (below)
// -----------------------------------------------------------

function WithInsider({ grp }) {
  const table = useResultTable('traders', 'ins_longshot_fresh_stake');
  return <InsiderSection filters={{ grp }} table={table} />;
}







// -----------------------------------------------------------
// renderSection
// -----------------------------------------------------------
//
// The section for a market group — outside crypto up/down
// unless the test names the other.
//
// Used by:
//   - the tests (below)
// -----------------------------------------------------------

function renderSection(grp = 'other') {
  return renderPage(<WithInsider grp={grp} />);
}







// -----------------------------------------------------------
// The card
// -----------------------------------------------------------

describe('InsiderSection — the card', () => {

  it('names the longshot bets\' win rate over price in the market group', async () => {
    renderSection();

    expect(within(card(TITLE)).getByText('Longshot bets (price < 20¢): win rate / price paid · non-Up/Down markets · 95% CI')).toBeInTheDocument();
    await screen.findByText(OTHER);
  });


  it('finds no insider edge in the fresh wallets\' big longshots', async () => {
    renderSection();

    expect(await screen.findByText(OTHER)).toBeInTheDocument();
  });


  it('explains the ratio, fresh wallets and the copy return under the chart', async () => {
    renderSection();
    await screen.findByText(OTHER);

    expect(within(card(TITLE)).getByText('1 means the price was fair; below 1 the bet wins less often than the price paid implies. Fresh wallets made their first trade recently; the copy return is the same bet placed 5 min later.')).toBeInTheDocument();
  });


  it('names the buckets whose CI clears the price when there are some', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.map((row) => (row.grp === 'other' && row.fresh === 'True' && row.stake_b === '500-2k' ? { ...row, win_lo: 0.07, win_hi: 0.12, win_over_q: 1.42 } : row)));
    renderSection();

    expect(await screen.findByText('Fresh wallets\' $500–2k bets win reliably more often than the price implies: wins-to-price ratio 0.74–1.42 (≥ $10k: 8.1% won at a price of 10.9¢).')).toBeInTheDocument();
  });


  it('weighs only the fresh buckets with at least 100 bets', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.map((row) => (row.grp === 'other' && row.fresh === 'True' && row.stake_b === '10k+' ? { ...row, episodes: 99, win_over_q: 3.5 } : row)));
    renderSection();

    expect(await screen.findByText('Fresh wallets\' big longshot bets win no more often than the price implies: wins-to-price ratio 0.75–0.94 (≥ $10k: 8.1% won at a price of 10.9¢) — no insider edge found.')).toBeInTheDocument();
  });


  it('leaves the ≥ $10k figure out without that bucket', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.filter((row) => row.stake_b !== '10k+'));
    renderSection();

    expect(await screen.findByText('Fresh wallets\' big longshot bets win no more often than the price implies: wins-to-price ratio 0.75–0.94 — no insider edge found.')).toBeInTheDocument();
  });


  it('reads the crypto up/down group, where one fresh bucket has 100 bets', async () => {
    renderSection('updown');

    expect(await screen.findByText('Fresh wallets\' big longshot bets win no more often than the price implies: wins-to-price ratio 0.84–0.84 (≥ $10k: 0.0% won at a price of 15¢) — no insider edge found.')).toBeInTheDocument();
    expect(within(card(TITLE)).getByText(/· crypto Up\/Down markets · 95% CI$/)).toBeInTheDocument();
  });


  it('says nothing when no fresh bucket has 100 bets', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.map((row) => ({ ...row, episodes: 50 })));
    renderSection();

    await within(card(TITLE)).findByRole('button', { name: 'Table' });
    expect(screen.queryByText(/^Fresh wallets'/)).toBeNull();
  });


  it('leaves a bucket without its ratio out of the range rather than reading it as 0', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.map((row) => (row.grp === 'other' && row.fresh === 'True' && row.stake_b === '50-500' ? { ...row, win_over_q: null } : row)));
    renderSection();

    expect(await screen.findByText(/^Fresh wallets' big longshot bets win no more often than the price implies: wins-to-price ratio 0\.74–0\.94 /)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The table view
// -----------------------------------------------------------

describe('InsiderSection — the table view', () => {

  it('lists the fresh wallets\' buckets first, then the old ones, each in stake order', async () => {
    const { user } = renderSection();
    await screen.findByText(OTHER);

    const table = await showTable(user, TITLE);

    expect(headerTexts(table)).toEqual(['Group', 'Bets', 'Amount', 'Mean price', 'Won', 'Ratio', 'Copy after 5 min']);
    expect(bodyRows(table)).toEqual([
      ['Fresh wallets · $50–500', '152,247', '$22.1M', '5.7¢', '4.4%', '0.77', '—'],
      ['Fresh wallets · $500–2k', '23,404', '$22.8M', '6.1¢', '5.7%', '0.94', '−20%'],
      ['Fresh wallets · $2k–10k', '4,090', '$16.2M', '8.7¢', '6.6%', '0.75', '−46%'],
      ['Fresh wallets · $10k+', '592', '$12.8M', '10.9¢', '8.1%', '0.74', '−30%'],
      ['Old wallets · $50–500', '904,907', '$129.1M', '10.6¢', '8.8%', '0.83', '—'],
      ['Old wallets · $500–2k', '116,028', '$107.9M', '12¢', '9.3%', '0.77', '−33%'],
      ['Old wallets · $2k–10k', '27,792', '$107.7M', '13.1¢', '9.7%', '0.75', '−33%'],
      ['Old wallets · $10k+', '3,530', '$84.9M', '14.2¢', '11.1%', '0.78', '−27%'],
    ]);
  });


  it('writes a dash for a ratio the table leaves empty', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.map((row) => (row.grp === 'other' && row.fresh === 'False' && row.stake_b === '10k+' ? { ...row, win_over_q: null } : row)));
    const { user } = renderSection();
    await screen.findByText(OTHER);

    const table = await showTable(user, TITLE);

    expect(screen.queryByTestId('render-crashed')).toBeNull();
    expect(bodyRows(table)[7]).toEqual(['Old wallets · $10k+', '3,530', '$84.9M', '14.2¢', '11.1%', '—', '−27%']);
  });


  it('lists the crypto up/down group\'s own buckets', async () => {
    const { user } = renderSection('updown');
    await within(card(TITLE)).findByRole('button', { name: 'Table' });

    const table = await showTable(user, TITLE);

    expect(bodyRows(table)).toEqual([
      ['Fresh wallets · $50–500', '584', '$71K', '9.8¢', '8.2%', '0.84', '—'],
      ['Fresh wallets · $500–2k', '24', '$20.8K', '11.5¢', '8.3%', '0.73', '−100%'],
      ['Fresh wallets · $2k–10k', '4', '$12.1K', '14.4¢', '0.0%', '0.00', '—'],
      ['Fresh wallets · $10k+', '1', '$12K', '15¢', '0.0%', '0.00', '—'],
      ['Old wallets · $50–500', '46,983', '$6.1M', '13.5¢', '6.0%', '0.44', '—'],
      ['Old wallets · $500–2k', '3,122', '$2.7M', '14.5¢', '5.0%', '0.35', '−71%'],
      ['Old wallets · $2k–10k', '352', '$1.2M', '14.9¢', '6.8%', '0.46', '−51%'],
      ['Old wallets · $10k+', '7', '$100.8K', '12.2¢', '0.0%', '0.00', '−100%'],
    ]);
  });


  it('leaves out a stake bucket the table does not name', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => [...rows, { ...rows[4], stake_b: '100k+' }]);
    const { user } = renderSection();
    await screen.findByText(OTHER);

    expect(bodyRows(await showTable(user, TITLE))).toHaveLength(8);
  });
});







// -----------------------------------------------------------
// The states
// -----------------------------------------------------------

describe('InsiderSection — empty, loading and failed', () => {

  it('says there is no data for a group the table lacks', async () => {
    answerTable('traders', 'ins_longshot_fresh_stake', (rows) => rows.filter((row) => row.grp !== 'other'));
    renderSection();

    expect(await within(card(TITLE)).findByText('No data')).toBeInTheDocument();
    expect(screen.queryByText(/^Fresh wallets'/)).toBeNull();
  });


  it('spins while the page\'s table is on its way', async () => {
    given.hang('get', '/edges/:study/results/ins_longshot_fresh_stake');
    renderSection();

    await settle(100);
    expect(within(card(TITLE)).getByRole('progressbar')).toBeInTheDocument();
  });


  it('shows the failed table as the red error, and asks again through the page\'s table', async () => {
    given.sequence('get', '/edges/:study/results/ins_longshot_fresh_stake', [{ status: 500, body: { error: 'internal server error' } }, { body: tableWith('traders', 'ins_longshot_fresh_stake') }]);
    const { user } = renderSection();

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    await user.click(within(card(TITLE)).getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(OTHER)).toBeInTheDocument();
  });
});
