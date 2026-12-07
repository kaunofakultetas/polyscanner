// -----------------------------------------------------------
//  [*] Tests — Market page: the smart money (MarketSmartMoney)
//
//  "Smart money" against the backend double (GET
//  /markets/{id}/smart-money), fed the market document for
//  its id and outcome names: when the skill scores were
//  computed; the research verdict, always on — "Analytics,
//  not a trading signal.", the price with its age and its
//  staleness chip (active, minutes, hours, the stale price the
//  flow is informative in), what the study found, the API's
//  own note; the fact grid — the skilled wallets (long
//  / short, the net position in tokens toward the first
//  outcome, the flows since open / 24 h / 1 h, their own taker
//  flow, the imbalance, the share of volume), the bottom
//  tier, the other 24 h flows (whales, new wallets, the taker
//  imbalance, the volume with the holder count); the top
//  skilled holders with their tier chips (the crypto
//  domain's own for an up/down market), scores, records,
//  positions, flows and last trades, each opening its wallet;
//  and the pending state (ready: false), the empty holder
//  list, the spinner and the red QueryError with its retry.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { expectQueryError, settle, SAYS } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import { renderRouted } from '../../support/c/router';
import { headersOf, rowElements, rowsOf, section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import MarketSmartMoney from '@/systemPages/AdminPages/MarketDetail/MarketSmartMoney/MarketSmartMoney';


// What the panel says about the research, in full
const VERDICT = 'In the study, skilled flow carries information almost only when the price is stale (> 24 h); in an active market the price already has it, and no rule built on it beat costs out of sample. Flows are in USD; positive means toward "Yes".';

// The staleness chip's tooltip
const STALE_HINT = 'Time since the last trade. In the study, smart-money flow carries information almost only when the price is stale (> 24 h); in an active market the price already has it.';







// -----------------------------------------------------------
// renderSmartMoney
// -----------------------------------------------------------
//
// Draws the panel for one market, mounted on the market's
// route so a holder can be followed, the clock frozen for the
// ages.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderSmartMoney(id = f.MARKET_OPEN) {
  freezeClock();
  return renderRouted(<MarketSmartMoney market={f.marketDetail(id)} />, { route: `/markets/${id}`, path: '/markets/:conditionId' });
}







// -----------------------------------------------------------
// smartMoneyWith
// -----------------------------------------------------------
//
// Answers the smart-money route with an edited copy of the
// fixture's document for the rest of the test.
//
// Used by:
//   - the staleness, flow, holder and pending tests
// -----------------------------------------------------------

function smartMoneyWith(id, edit) {
  const body = f.smartMoney(id);
  edit(body);
  given.json('get', '/markets/:conditionId/smart-money', body);
}







// -----------------------------------------------------------
// panel
// -----------------------------------------------------------
//
// The "Smart money" section.
//
// Used by:
//   - the helpers below and every test
// -----------------------------------------------------------

const panel = () => section('Smart money');







// -----------------------------------------------------------
// loaded
// -----------------------------------------------------------
//
// Waits for the fact grid — the smart money is in.
//
// Used by:
//   - most tests below
// -----------------------------------------------------------

const loaded = () => within(panel()).findByText('Skilled (top 5%)');







// -----------------------------------------------------------
// group
// -----------------------------------------------------------
//
// One of the three fact boxes, by its title.
//
// Used by:
//   - factsOf, hintOf (below)
// -----------------------------------------------------------

const group = (title) => within(panel()).getByText(title, { exact: true }).parentElement;







// -----------------------------------------------------------
// factsOf
// -----------------------------------------------------------
//
// A fact box's label → value pairs, the hints left out.
//
// Used by:
//   - the flow tests
// -----------------------------------------------------------

const factsOf = (title) => [...group(title).lastElementChild.children].map((fact) => [fact.children[0].textContent, fact.children[1].textContent]);







// -----------------------------------------------------------
// hintOf
// -----------------------------------------------------------
//
// The grey hint under one fact of a box, or nothing when it
// has none.
//
// Used by:
//   - the flow tests
// -----------------------------------------------------------

const hintOf = (title, label) => [...group(title).lastElementChild.children].find((fact) => fact.children[0].textContent === label).children[2]?.textContent ?? null;







// -----------------------------------------------------------
// holders
// -----------------------------------------------------------
//
// The top skilled holders' table, by its caption.
//
// Used by:
//   - the holder tests
// -----------------------------------------------------------

const holders = () => within(panel()).getByRole('table', { name: 'Top skilled holders' });







// -----------------------------------------------------------
// The research verdict
// -----------------------------------------------------------
//
// The note that is always on: what the panel is not, the
// price and its staleness, the study's finding, the API's
// own note.
// -----------------------------------------------------------

describe('MarketSmartMoney — the research verdict', () => {

  it('says when the skill scores were computed', async () => {
    renderSmartMoney();
    expect(await within(panel()).findByText('Skill scores computed 2026-10-26 08:00')).toBeInTheDocument();
    expect(within(panel()).getByText('Skilled wallets\' positions and flows in this market')).toBeInTheDocument();
  });


  it('always says it is analytics, not a trading signal — with the price, its age and its staleness', async () => {
    renderSmartMoney();
    await loaded();
    const note = within(panel()).getByRole('alert');
    expect(within(note).getByText('Analytics, not a trading signal.')).toBeInTheDocument();
    expect(within(note).getByText(/^Price 41¢ · 1 min ago/)).toBeInTheDocument();
    const chip = within(note).getByText('5 min – 1 h');
    expect(chip).toHaveAttribute('title', STALE_HINT);
  });


  it('says what the study found, and which way the flows point', async () => {
    renderSmartMoney();
    await loaded();
    expect(within(panel()).getByText(/^In the study/)).toHaveTextContent(VERDICT);
  });


  it('quotes the API\'s research note as it is, with no language marker of its own', async () => {
    renderSmartMoney();
    await loaded();
    const quote = within(panel()).getByText(/^Study note:/);
    expect(quote).toHaveTextContent('Study note: Research (signals): skilled flow adds little beyond the price, mostly in stale markets; no trading rule survived costs.');
    expect(quote).not.toHaveAttribute('lang');
  });


  it.each([
    ['<=5m', 'Active · ≤ 5 min'],
    ['1h-24h', '1–24 h'],
    ['>24h', 'Stale price · > 24 h'],
  ])('marks a %s price as "%s"', async (bucket, label) => {
    smartMoneyWith(f.MARKET_OPEN, (body) => { body.price.stale_bucket = bucket; });
    renderSmartMoney();
    await loaded();
    expect(within(within(panel()).getByRole('alert')).getByText(label)).toBeInTheDocument();
  });


  it('shows the price alone when it has no fill time or bucket yet', async () => {
    smartMoneyWith(f.MARKET_OPEN, (body) => { body.price = { last1: 0.41, last_at: null, stale_bucket: null }; });
    renderSmartMoney();
    await loaded();
    const line = within(within(panel()).getByRole('alert')).getByText(/^Price 41¢/);
    expect(line).toHaveTextContent(/^Price 41¢—$/);
  });
});







// -----------------------------------------------------------
// The flows
// -----------------------------------------------------------
//
// The three fact boxes — the skilled, the bottom tier, the
// other 24 h flows — and which outcome their signs point to.
// -----------------------------------------------------------

describe('MarketSmartMoney — the flows', () => {

  it('shows where the skilled wallets stand and how their money moved', async () => {
    renderSmartMoney();
    await loaded();
    expect(factsOf('Skilled (top 5%)')).toEqual([
      ['Long / short', '7 / 2'],
      ['Net position', '+41.2K'],
      ['Flow since open', '+$15.8K'],
      ['Flow 24 h', '+$2.3K'],
      ['Flow 1 h', '+$820'],
      ['Their taker flow 24 h', '+$1.9K'],
      ['Imbalance 24 h', '+21.0%'],
      ['Share of volume', '6.0%'],
    ]);
  });


  it('says which outcome the sides and the signs mean', async () => {
    renderSmartMoney();
    await loaded();
    expect(hintOf('Skilled (top 5%)', 'Long / short')).toBe('"Yes" / the opposite');
    expect(hintOf('Skilled (top 5%)', 'Net position')).toBe('tokens; + = "Yes"');
    expect(hintOf('Skilled (top 5%)', 'Imbalance 24 h')).toBe('flow / 24 h volume');
    expect(hintOf('Skilled (top 5%)', 'Share of volume')).toBe('since the market opened');
  });


  it('shows the bottom tier the same way', async () => {
    renderSmartMoney();
    await loaded();
    expect(factsOf('Bottom 5%')).toEqual([
      ['Long / short', '3 / 11'],
      ['Net position', '−9,200'],
      ['Flow since open', '−$4.1K'],
      ['Flow 24 h', '−$600'],
    ]);
  });


  it('shows the other informed-flow readings of the last 24 hours', async () => {
    renderSmartMoney();
    await loaded();
    expect(factsOf('Other flows, 24 h')).toEqual([
      ['Whales (≥ $5k)', '+$5.2K'],
      ['New wallets', '−$310'],
      ['Taker imbalance', '+12.0%'],
      ['Volume', '$10.9K'],
    ]);
    expect(hintOf('Other flows, 24 h', 'Whales (≥ $5k)')).toBe('taker trades');
    expect(hintOf('Other flows, 24 h', 'New wallets')).toBe('younger than 7 d');
    expect(hintOf('Other flows, 24 h', 'Volume')).toBe('1,284 wallets in the market');
  });


  it('leaves the holder count out when the API does not know it', async () => {
    smartMoneyWith(f.MARKET_OPEN, (body) => { body.holders = null; });
    renderSmartMoney();
    await loaded();
    expect(hintOf('Other flows, 24 h', 'Volume')).toBeNull();
  });


  it('counts a lone holder in the singular', async () => {
    smartMoneyWith(f.MARKET_OPEN, (body) => { body.holders = 1; });
    renderSmartMoney();
    await loaded();
    expect(hintOf('Other flows, 24 h', 'Volume')).toBe('1 wallet in the market');
  });


  it('names the up/down window\'s first outcome, and says its tiers are the crypto domain\'s', async () => {
    renderSmartMoney(f.MARKET_UPDOWN);
    await loaded();
    expect(within(panel()).getByText('Skilled wallets\' positions and flows · crypto Up/Down skill tiers')).toBeInTheDocument();
    expect(hintOf('Skilled (top 5%)', 'Long / short')).toBe('"Up" / the opposite');
    expect(within(panel()).getByText(/^In the study/)).toHaveTextContent('Flows are in USD; positive means toward "Up".');
  });
});







// -----------------------------------------------------------
// The skilled holders
// -----------------------------------------------------------
//
// The table of the biggest skilled holders and its way into
// their wallets.
// -----------------------------------------------------------

describe('MarketSmartMoney — the skilled holders', () => {

  it('lists the biggest skilled holders with their tier, score, record, position, flow and last trade', async () => {
    renderSmartMoney();
    await loaded();
    expect(headersOf(holders())).toEqual(['Wallet', 'Tier', 'Skill score (t)', 'Resolved markets', 'Position', 'Flow since open', 'Last trade']);
    expect(rowsOf(holders())).toEqual([['0x5a5a…5a5a', 'Top 1%', '4.12', '171', '+25K', '+$8.8K', '1 min ago']]);
  });


  it('says the position\'s sign means the side', async () => {
    renderSmartMoney();
    await loaded();
    expect(within(holders()).getByRole('columnheader', { name: 'Position' })).toHaveAttribute('title', 'Positive — the first outcome; negative — the opposite one');
  });


  it('marks an up/down holder\'s tier as the crypto one', async () => {
    renderSmartMoney(f.MARKET_UPDOWN);
    await loaded();
    expect(rowsOf(holders())[0][1]).toBe('Top 1% · crypto');
  });


  it('shows "—" for a holder without a tier, and a short position with its minus', async () => {
    smartMoneyWith(f.MARKET_OPEN, (body) => {
      body.top_holders.push({ address: f.WALLET_MAKER, skill: 2.3, tier: null, n_resolved: 1702, position_tokens: -8000, net_flow_open: -3400, last_trade: f.at(-95) });
    });
    renderSmartMoney();
    await loaded();
    expect(rowsOf(holders())[1]).toEqual(['0x6b6b…6b6b', '—', '2.30', '1,702', '−8,000', '−$3.4K', '1 min ago']);
  });


  it('links each holder to their wallet, and a row click opens it', async () => {
    const { user } = renderSmartMoney();
    await loaded();
    expect(within(holders()).getByRole('link', { name: '0x5a5a…5a5a' })).toHaveAttribute('href', `/wallets/${f.WALLET_SHARP}`);
    await user.click(within(rowElements(holders())[0]).getByText('171'));
    expect(await screen.findByText(`Other page: /wallets/${f.WALLET_SHARP}`)).toBeInTheDocument();
  });


  it('says no skilled wallet holds a position here', async () => {
    smartMoneyWith(f.MARKET_OPEN, (body) => { body.top_holders = []; });
    renderSmartMoney();
    await loaded();
    expect(within(holders()).getByText('No skilled holders')).toBeInTheDocument();
    expect(within(holders()).getByText('No skilled wallet holds a position in this market.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Pending, loading and failed
// -----------------------------------------------------------
//
// Before the aggregates and the nightly stats, while the read
// is on its way, when it fails, and which market it asks for.
// -----------------------------------------------------------

describe('MarketSmartMoney — pending, loading and failed', () => {

  it('explains the wait while the aggregates and the nightly stats are not there yet — the verdict still on', async () => {
    smartMoneyWith(f.MARKET_OPEN, (body) => { Object.assign(body, { ready: false, skilled: null, bottom: null, top_holders: [] }); });
    renderSmartMoney();
    expect(await within(panel()).findByText('The smart-money data is still being prepared')).toBeInTheDocument();
    expect(within(panel()).getByText(/^Positions and flows appear/)).toHaveTextContent(
      'Positions and flows appear once the analytics aggregates are ready and the nightly wallet stats have computed the skill scores.',
    );
    expect(within(panel()).getByText('Analytics, not a trading signal.')).toBeInTheDocument();
    expect(within(panel()).queryByText('Skilled (top 5%)')).toBeNull();
    expect(within(panel()).queryByRole('table')).toBeNull();
  });


  it('shows its spinner while the smart money is on its way', async () => {
    given.hang('get', '/markets/:conditionId/smart-money');
    renderSmartMoney();
    await settle(100);
    expect(within(panel()).getByText('Loading the smart-money data…')).toBeInTheDocument();
  });


  it('shows the red QueryError in the panel, and "Try again" loads it', async () => {
    given.sequence('get', '/markets/:conditionId/smart-money', [
      { status: 503, body: { error: 'the query took too long — narrow the time window or the filters' } },
      { body: f.smartMoney(f.MARKET_OPEN) },
    ]);
    const { user } = renderSmartMoney();
    await expectQueryError({ summary: SAYS.timeout, detail: 'the query took too long — narrow the time window or the filters' });
    await user.click(within(panel()).getByRole('button', { name: 'Try again' }));
    expect(await loaded()).toBeInTheDocument();
  });


  it('asks for the smart money of its own market', async () => {
    const calls = given.capture('get', '/markets/:conditionId/smart-money', f.smartMoney(f.MARKET_RESOLVED));
    renderSmartMoney(f.MARKET_RESOLVED);
    await loaded();
    expect(calls.map((call) => call.params.conditionId)).toEqual([f.MARKET_RESOLVED]);
  });
});
