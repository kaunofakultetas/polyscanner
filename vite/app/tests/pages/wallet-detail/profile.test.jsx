// -----------------------------------------------------------
//  [*] Tests — Wallet page: who the wallet is (WalletProfile)
//
//  The profile on its own, fed the wallet document the page
//  hands it, for the three wallets of the fixtures — the
//  skilled trader, the market maker, the casual account —
//  and for one the nightly rebuild has not reached: the
//  identity card (a colour avatar the address always draws
//  the same, the full address with copy and Polygonscan, the
//  skill-tier chips of both domains, the "Informed" chips,
//  the archetype with its rule as the tooltip — "ex post" for
//  the insider-like one — the top category, the activity
//  window and the last trade's age, when the stats were
//  computed); the eight result tiles (PnL and ROI signed, the
//  exact sums on hover) and the fee footnote; the research
//  scores — t-scores with their tier chips, percentiles and
//  informed samples, "—" until computed, the notes saying
//  why, the collapsible details — and, without stats, the
//  pending card with the API's own sentence.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { freezeClock } from '../../support/setup';
import { section, tileOf } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import WalletProfile from '@/systemPages/AdminPages/WalletDetail/WalletProfile/WalletProfile';


// The result tiles, in order
const TILES = ['PnL', 'ROI', 'Win rate', 'Volume', 'Markets', 'Trades', 'Maker share', 'Up/Down share'];

// The research scores, in order
const SCORES = ['Skill score (t)', 'Skill: crypto Up/Down (t)', 'Informedness (t)', 'Informedness: crypto Up/Down (t)'];

// The fee footnote under the tiles
const FEE_NOTE = 'PnL and ROI are net of on-chain fees (V2 era); the fill tape has no fees before 2026-04-28, so earlier fills count without them.';







// -----------------------------------------------------------
// renderProfile
// -----------------------------------------------------------
//
// Draws the profile of one wallet document (edited when the
// test says so), the clock frozen for the ages.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderProfile(detail = f.walletDetail(f.WALLET_SHARP), edit = () => {}) {
  freezeClock();
  edit(detail);
  return renderPage(<WalletProfile detail={detail} />);
}







// -----------------------------------------------------------
// avatar
// -----------------------------------------------------------
//
// The colour circle of the identity card — a decorative box
// with no role, so its gradient is the only handle.
//
// Used by:
//   - identity, chipsOf (below), the avatar test
// -----------------------------------------------------------

const avatar = () => document.querySelector('div[aria-hidden="true"][style*="linear-gradient"]');







// -----------------------------------------------------------
// identity
// -----------------------------------------------------------
//
// The identity card — the avatar's parent.
//
// Used by:
//   - the identity and no-stats tests
// -----------------------------------------------------------

const identity = () => avatar().parentElement;







// -----------------------------------------------------------
// chipsOf
// -----------------------------------------------------------
//
// The identity card's chip line as text — the second line
// beside the avatar, under the address.
//
// Used by:
//   - the identity tests
// -----------------------------------------------------------

const chipsOf = () => [...avatar().nextElementSibling.children[1].children].map((chip) => chip.textContent);







// -----------------------------------------------------------
// read
// -----------------------------------------------------------
//
// One result tile as a user reads it: its value, the exact
// figure on hover (the signed value's own, else the tile's)
// and the grey line.
//
// Used by:
//   - the result tile tests
// -----------------------------------------------------------

function read(label) {
  const tile = tileOf(label);
  const value = tile.children[1];
  return { value: value.textContent, title: value.querySelector('[title]')?.getAttribute('title') ?? value.getAttribute('title'), sub: tile.children[2]?.textContent ?? null };
}







// -----------------------------------------------------------
// scoreOf
// -----------------------------------------------------------
//
// One research score's box: its value line (the score, the
// chips, the percentile, the sample) and its explanation.
//
// Used by:
//   - the score tests
// -----------------------------------------------------------

function scoreOf(label) {
  const box = within(section('Research scores')).getByText(label, { exact: true }).parentElement;
  return { line: [...box.children[1].children].map((part) => part.textContent), text: box.children[2].textContent };
}







// -----------------------------------------------------------
// The identity card
// -----------------------------------------------------------
//
// The address, the avatar, the chips of the three wallets,
// the archetype's rule, when the stats were computed.
// -----------------------------------------------------------

describe('WalletProfile — the identity card', () => {

  it('shows the full address, copyable, with its Polygonscan page', () => {
    renderProfile();
    expect(within(identity()).getByText(f.WALLET_SHARP)).toBeInTheDocument();
    expect(within(identity()).getByRole('button', { name: 'Copy' })).toBeInTheDocument();
    const explorer = within(identity()).getByRole('link', { name: 'Open in Polygonscan' });
    expect(explorer).toHaveAttribute('href', `https://polygonscan.com/address/${f.WALLET_SHARP}`);
    expect(explorer).toHaveAttribute('target', '_blank');
  });


  it('draws the same avatar for the same address every time, and another for another wallet', () => {
    const avatarOf = (address) => {
      const { unmount } = renderProfile(f.walletDetail(address));
      const background = avatar().style.background;
      unmount();
      return background;
    };
    const sharp = avatarOf(f.WALLET_SHARP);
    expect(sharp).toMatch(/^linear-gradient/);
    expect(avatarOf(f.WALLET_SHARP)).toBe(sharp);
    expect(avatarOf(f.WALLET_MAKER)).not.toBe(sharp);
  });


  it('names the skilled trader: top 1%, informed, a professional, mostly sports, active until three hours ago', () => {
    renderProfile();
    expect(chipsOf()).toEqual([
      'Top 1%', 'Informed', 'Professional trader', 'Mostly: Sports',
      'Active 2025-09-21 – 2026-10-26 · last trade 3 h ago',
    ]);
  });


  it('names the market maker: top 5% of the crypto domain, mostly crypto up/down, trading right now', () => {
    renderProfile(f.walletDetail(f.WALLET_MAKER));
    expect(chipsOf()).toEqual([
      'Top 5% · crypto', 'Market maker', 'Mostly: Crypto Up/Down',
      'Active 2025-03-05 – 2026-10-26 · last trade just now',
    ]);
  });


  it('names the casual account without a tier', () => {
    renderProfile(f.walletDetail(f.WALLET_CASUAL));
    expect(chipsOf()).toEqual(['Casual trader', 'Mostly: Sports', 'Active 2026-10-06 – 2026-10-26 · last trade 1 min ago']);
  });


  it('gives the archetype\'s rule as its tooltip, and marks the insider-like one "ex post"', () => {
    const { unmount } = renderProfile();
    expect(within(identity()).getByText('Professional trader')).toHaveAttribute('title', '≥ 5,000 trades, ≥ $100k volume, trades around the clock: algorithmic / professional flow, not a pure market maker');
    unmount();
    renderProfile(f.walletDetail(f.WALLET_CASUAL), (detail) => { detail.stats.archetype = 'insider_like'; });
    expect(chipsOf()[0]).toBe('Insider-like· ex post');
  });


  it('marks an informed wallet of the crypto domain "Informed · crypto"', () => {
    renderProfile(f.walletDetail(f.WALLET_MAKER), (detail) => { detail.stats.details.informed_tier_ud = 'informed'; });
    expect(chipsOf()).toContain('Informed · crypto');
  });


  it('says when the stats were computed', () => {
    renderProfile();
    expect(within(identity()).getByText(/^Stats computed/)).toHaveTextContent('Stats computed 2026-10-26 08:00');
  });
});







// -----------------------------------------------------------
// The result tiles
// -----------------------------------------------------------
//
// The eight tiles of each wallet as a user reads them, and
// the fee footnote.
// -----------------------------------------------------------

describe('WalletProfile — the result tiles', () => {

  it('shows eight tiles in order', () => {
    renderProfile();
    const tiles = TILES.map((label) => tileOf(label));
    for (let i = 1; i < tiles.length; i += 1) {
      expect(tiles[i - 1].compareDocumentPosition(tiles[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });


  it('reads the skilled trader\'s results', () => {
    renderProfile();
    expect(read('PnL')).toEqual({ value: '+$412.3K', title: '+$412,300', sub: 'In resolved markets · net of fees' });
    expect(read('ROI')).toEqual({ value: '+21.7%', title: null, sub: 'PnL / purchases ($1.9M)' });
    expect(read('Win rate')).toEqual({ value: '61.0%', title: null, sub: 'Share of resolved markets with a positive PnL' });
    expect(read('Volume')).toEqual({ value: '$2.8M', title: '$2,841,000', sub: 'Sum of all trades, USD' });
    expect(read('Markets')).toEqual({ value: '214', title: null, sub: 'Resolved: 171' });
    expect(read('Trades')).toEqual({ value: '3.1K', title: '3,120', sub: 'Fills of the orders it signed' });
    expect(read('Maker share')).toEqual({ value: '18.0%', title: null, sub: 'Share of volume as maker' });
    expect(read('Up/Down share')).toEqual({ value: '2.0%', title: null, sub: 'Share of volume in crypto Up/Down markets' });
  });


  it('reads the market maker\'s results', () => {
    renderProfile(f.walletDetail(f.WALLET_MAKER));
    expect(TILES.map((label) => read(label).value)).toEqual(['+$91.8K', '+0.5%', '52.0%', '$38.9M', '1,830', '412K', '94.0%', '71.0%']);
    expect(read('Markets').sub).toBe('Resolved: 1,702');
  });


  it('reads the casual account\'s losses with the true minus', () => {
    renderProfile(f.walletDetail(f.WALLET_CASUAL));
    expect(TILES.map((label) => read(label).value)).toEqual(['−$748', '−138.5%', '0.0%', '$2K', '4', '6', '0.0%', '6.0%']);
    expect(read('ROI').sub).toBe('PnL / purchases ($540)');
    expect(read('Volume').title).toBe('$1,997');
  });


  it('says PnL and ROI are net of the on-chain fees', () => {
    renderProfile();
    expect(screen.getByText(FEE_NOTE)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// The research scores
// -----------------------------------------------------------
//
// The four scores with their chips, percentiles and samples,
// the notes on what is not computed yet, the details.
// -----------------------------------------------------------

describe('WalletProfile — the research scores', () => {

  it('lists the four scores in order, each with what it measures', () => {
    renderProfile();
    const boxes = SCORES.map((label) => within(section('Research scores')).getByText(label, { exact: true }));
    for (let i = 1; i < boxes.length; i += 1) {
      expect(boxes[i - 1].compareDocumentPosition(boxes[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
    expect(within(section('Research scores')).getByText('From the trader-skill and informed-flow studies')).toBeInTheDocument();
    expect(scoreOf('Informedness (t)').text).toMatch(/^research\/traders: the t-statistic of the \+1 h taker markout/);
    expect(within(section('Research scores')).queryByText('Insider-trait score')).toBeNull();
  });


  it('gives the skilled trader\'s skill and informedness with their tiers, percentiles and samples', () => {
    renderProfile();
    expect(scoreOf('Skill score (t)').line).toEqual(['4.12', 'Top 1%', '100th percentile']);
    expect(scoreOf('Skill: crypto Up/Down (t)').line).toEqual(['—']);
    expect(scoreOf('Informedness (t)').line).toEqual(['3.05', 'Informed', '97th percentile', '64 markets · 811 taker trades']);
    expect(scoreOf('Informedness: crypto Up/Down (t)').line).toEqual(['—']);
  });


  it('gives the market maker\'s scores of both domains — a negative one with the true minus', () => {
    renderProfile(f.walletDetail(f.WALLET_MAKER));
    expect(scoreOf('Skill score (t)').line).toEqual(['1.20', '71st percentile']);
    expect(scoreOf('Skill: crypto Up/Down (t)').line).toEqual(['2.40', 'Top 5% · crypto', '96th percentile']);
    expect(scoreOf('Informedness (t)').line).toEqual(['−0.80']);
    expect(scoreOf('Informedness: crypto Up/Down (t)').line).toEqual(['0.40']);
  });


  it('takes a percentile the details already give on the 0–100 scale as it is', () => {
    renderProfile(f.walletDetail(f.WALLET_MAKER), (detail) => { detail.stats.details.skill_pct = 85; });
    expect(scoreOf('Skill score (t)').line).toEqual(['1.20', '85th percentile']);
  });


  it.each([
    [2, '2nd'], [3, '3rd'], [11, '11th'], [12, '12th'], [13, '13th'], [21, '21st'], [22, '22nd'], [23, '23rd'],
  ])('reads a percentile of %i as the English ordinal "%s"', (pct, ordinal) => {
    renderProfile(f.walletDetail(f.WALLET_MAKER), (detail) => { detail.stats.details.skill_pct = pct; });
    expect(scoreOf('Skill score (t)').line).toEqual(['1.20', `${ordinal} percentile`]);
  });


  it('says when the scores are computed while the wallet has none', () => {
    renderProfile(f.walletDetail(f.WALLET_CASUAL));
    for (const label of SCORES) expect(scoreOf(label).line, label).toEqual(['—']);
    expect(within(section('Research scores')).getByText(/^The scores are computed nightly/)).toHaveTextContent(
      'The scores are computed nightly: the skill score needs at least 20 events in resolved markets, the informedness score at least 20 taker trades in 5 markets.',
    );
  });


  it('says when the informedness scores will arrive while only the skill scores are in', () => {
    renderProfile(f.walletDetail(f.WALLET_SHARP), (detail) => { Object.assign(detail.stats, { informed_score: null, informed_score_ud: null }); });
    expect(within(section('Research scores')).getByText(/^The informedness scores appear/)).toHaveTextContent(
      'The informedness scores appear once the whole markout history (trades older than ~8 d) is folded in — about a day; they also need at least 20 taker trades in 5 markets.',
    );
    expect(within(section('Research scores')).queryByText(/^The scores are computed nightly/)).toBeNull();
  });


  it('says nothing more when the informedness scores are in too', () => {
    renderProfile();
    expect(within(section('Research scores')).queryByText(/^The informedness scores appear/)).toBeNull();
    expect(within(section('Research scores')).queryByText(/^The scores are computed nightly/)).toBeNull();
  });


  it('opens the score details as key / value pairs and closes them again', async () => {
    const { user } = renderProfile();
    await user.click(within(section('Research scores')).getByRole('button', { name: 'Show score details (11)' }));
    const pairs = [...section('Research scores').querySelectorAll('dl > div')].map((pair) => [pair.children[0].textContent, pair.children[1].textContent]);
    expect(pairs).toEqual([
      ['skill_units', '128'], ['skill_pct', '0.996'], ['signals_skill', '0.14'], ['informed_markets', '64'], ['informed_fills', '811'],
      ['informed_pct', '0.97'], ['informed_tier', 'informed'], ['two_sided_share', '0.07'], ['round_trip_ratio', '0.12'],
      ['top_category_vol', 'sports'], ['top_cat_share_vol', '0.66'],
    ]);
    await user.click(within(section('Research scores')).getByRole('button', { name: 'Hide details' }));
    expect(section('Research scores').querySelector('dl')).toBeNull();
  });


  it('prints a detail that is an object as JSON', async () => {
    const { user } = renderProfile(f.walletDetail(f.WALLET_CASUAL), (detail) => { detail.stats.details = { by_category: { sports: 3 } }; });
    await user.click(screen.getByRole('button', { name: 'Show score details (1)' }));
    expect(section('Research scores').querySelector('dd')).toHaveTextContent('{"sports":3}');
  });


  it('offers no details button when there are none', () => {
    renderProfile(f.walletDetail(f.WALLET_CASUAL), (detail) => { detail.stats.details = {}; });
    expect(screen.queryByRole('button', { name: /^Show score details/ })).toBeNull();
  });
});







// -----------------------------------------------------------
// Before the nightly rebuild
// -----------------------------------------------------------
//
// A wallet without stats: the pending card with the API's
// note, the identity card still standing.
// -----------------------------------------------------------

describe('WalletProfile — before the nightly rebuild', () => {

  it('says the stats are not computed yet, with the API\'s own sentence, and keeps the identity card', () => {
    renderProfile(f.walletWithoutStats(f.WALLET_CASUAL));
    expect(screen.getByText('The wallet\'s stats are not computed yet')).toBeInTheDocument();
    expect(screen.getByText(/^Results, archetype and scores are recomputed nightly/)).toHaveTextContent(
      'Results, archetype and scores are recomputed nightly once the analytics aggregates are ready.API: no stats yet — wallet stats are rebuilt nightly',
    );
    expect(within(identity()).getByText(f.WALLET_CASUAL)).toBeInTheDocument();
    expect(screen.queryByText('PnL')).toBeNull();
    expect(screen.queryByText('Research scores')).toBeNull();
    expect(screen.queryByText(/^Active/)).toBeNull();
    expect(screen.queryByText(/^Stats computed/)).toBeNull();
  });


  it('leaves the API line out when the API sends no note', () => {
    renderProfile(f.walletWithoutStats(f.WALLET_CASUAL), (detail) => { delete detail.stats_note; });
    expect(screen.getByText('The wallet\'s stats are not computed yet')).toBeInTheDocument();
    expect(screen.queryByText(/^API:/)).toBeNull();
  });
});
