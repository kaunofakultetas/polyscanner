// -----------------------------------------------------------
//  [*] Tests — the shared label tables
//      (src/utils/constants.js)
//
//  The tables that give the API's machine values their
//  words, checked for structural sanity: every
//  entry complete, keys and labels unique, the StatusChip
//  tones real ones, and every value the fixture world carries
//  (its categories, archetypes, streams, jobs, run statuses,
//  audit actions, up/down assets, flags and identification
//  methods) covered — a value without a label would show up
//  raw. The research areas are tied to the app itself: each
//  section's path is a route of App.jsx whose page names the
//  section by its key and reads its study, every study the
//  edges API publishes is either a section's or a supporting
//  study's, and a supporting study's anchor is an id its page
//  declares. The lookups fall back to the raw value (an
//  archetype with its underscores as spaces), so a value the
//  backend adds later still reads.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { isValidElementType } from 'react-is';
import * as f from '../support/backend/fixtures';
import * as edges from '../support/backend/edges';
import { appRoutes, pageImports, readSource } from '../support/shell/source';
import {
  CATEGORIES, ARCHETYPES, LEADERBOARD_METRICS, STREAMS, JOB_TEXTS, JOB_STATUSES, AUDIT_ACTIONS,
  EDGE_SECTIONS, SUPPORTING_STUDIES, UPDOWN_ASSETS, UPDOWN_FLAGS, UPDOWN_METHODS, UPDOWN_STALE_PRICE_S,
  PNL_FEE_NOTE, categoryLabel, archetypeLabel, archetypeHint,
} from '@/utils/constants';


// The tones StatusChip knows
const TONES = ['good', 'warn', 'bad', 'info', 'neutral'];

// The fixture wallets, as the leaderboard and profile see
// them
const WALLETS = [f.WALLET_SHARP, f.WALLET_MAKER, f.WALLET_CASUAL].map((address) => f.walletStats(address));







// -----------------------------------------------------------
// expectUnique
// -----------------------------------------------------------
//
// Fails, naming the repeated entries, when a list holds the
// same value twice — a key or a label two entries share.
//
// Used by:
//   - every table's uniqueness test (below)
// -----------------------------------------------------------

function expectUnique(values, what) {
  const repeated = values.filter((value, index) => values.indexOf(value) !== index);
  expect(repeated, `${what} repeated`).toEqual([]);
}







// -----------------------------------------------------------
// expectText
// -----------------------------------------------------------
//
// Fails unless the value is a non-blank string — a label, a
// hint, a description.
//
// Used by:
//   - every table's completeness test (below)
// -----------------------------------------------------------

function expectText(value, what) {
  expect(typeof value, what).toBe('string');
  expect(value.trim(), what).not.toBe('');
}







// -----------------------------------------------------------
// pageSourceAt
// -----------------------------------------------------------
//
// The source text of the page App.jsx routes on a path: the
// route's element, the module it is imported from, that
// module's file.
//
// Used by:
//   - the EDGE_SECTIONS and SUPPORTING_STUDIES tests (below)
// -----------------------------------------------------------

function pageSourceAt(path) {
  const route = appRoutes().find((entry) => entry.path === path);
  expect(route, `a route for ${path}`).toBeDefined();
  const { module } = pageImports().find((entry) => entry.name === route.element);
  return readSource(`src/systemPages/${module}.jsx`);
}







// -----------------------------------------------------------
// CATEGORIES
// -----------------------------------------------------------
//
// The market categories — the filters' options, in their
// order.
// -----------------------------------------------------------

describe('CATEGORIES', () => {

  it('lists the API\'s categories in the order the filters show them, each with its label', () => {
    expect(CATEGORIES.map((c) => c.value)).toEqual(['politics', 'sports', 'crypto_updown', 'crypto_other', 'economics', 'culture', 'weather', 'other']);
    for (const category of CATEGORIES) expectText(category.label, category.value);
    expectUnique(CATEGORIES.map((c) => c.label), 'category label');
  });


  it('covers every category the fixture markets carry', () => {
    for (const { category } of f.marketSummaries()) {
      expect(CATEGORIES.map((c) => c.value), category).toContain(category);
    }
  });
});







// -----------------------------------------------------------
// categoryLabel
// -----------------------------------------------------------
//
// A category value in words — every category cell.
// -----------------------------------------------------------

describe('categoryLabel', () => {

  it('names a category in words', () => {
    expect(categoryLabel('sports')).toBe('Sports');
    expect(categoryLabel('crypto_updown')).toBe('Crypto Up/Down');
    expect(categoryLabel('economics')).toBe('Economics');
  });


  it('falls back to the raw value for a category it does not know, and to null for none', () => {
    expect(categoryLabel('esports')).toBe('esports');
    expect(categoryLabel(null)).toBeNull();
    expect(categoryLabel('')).toBeNull();
  });
});







// -----------------------------------------------------------
// ARCHETYPES
// -----------------------------------------------------------
//
// The trader taxonomy — the archetype chips and the
// definitions table.
// -----------------------------------------------------------

describe('ARCHETYPES', () => {

  it('holds the study\'s ten archetypes, each with a label and its rule', () => {
    expect(ARCHETYPES).toHaveLength(10);
    for (const archetype of ARCHETYPES) {
      expectText(archetype.label, archetype.value);
      expectText(archetype.hint, archetype.value);
    }
    expectUnique(ARCHETYPES.map((a) => a.value), 'archetype');
    expectUnique(ARCHETYPES.map((a) => a.label), 'archetype label');
  });


  it('covers every archetype the fixture wallets carry', () => {
    for (const { archetype } of WALLETS) {
      expect(ARCHETYPES.map((a) => a.value), archetype).toContain(archetype);
    }
  });


  it('says of the insider-like archetype that it is decided ex post and no signal', () => {
    expect(archetypeHint('insider_like')).toMatch(/^ex post — not a signal/);
  });
});







// -----------------------------------------------------------
// archetypeLabel
// -----------------------------------------------------------
//
// An archetype value in words — the chips' text.
// -----------------------------------------------------------

describe('archetypeLabel', () => {

  it('names an archetype in words', () => {
    expect(archetypeLabel('market_maker')).toBe('Market maker');
    expect(archetypeLabel('pro_trader')).toBe('Professional trader');
    expect(archetypeLabel('casual')).toBe('Casual trader');
  });


  it('shows an archetype it does not know with its underscores as spaces, and nothing for none', () => {
    expect(archetypeLabel('momentum_scalp_bot')).toBe('momentum scalp bot');
    expect(archetypeLabel(null)).toBeNull();
    expect(archetypeLabel(undefined)).toBeNull();
  });


  it('shows a value that is not text as text rather than throwing', () => {
    expect(archetypeLabel(42)).toBe('42');
    expect(archetypeLabel(true)).toBe('true');
  });
});







// -----------------------------------------------------------
// archetypeHint
// -----------------------------------------------------------
//
// An archetype's production rule — the chips' tooltip.
// -----------------------------------------------------------

describe('archetypeHint', () => {

  it('is the archetype\'s rule, or null for one it does not know', () => {
    expect(archetypeHint('whale')).toBe('≥ $1M lifetime volume or a median trade ≥ $2k (≥ 20 trades)');
    expect(archetypeHint('momentum_scalp_bot')).toBeNull();
    expect(archetypeHint(null)).toBeNull();
  });
});







// -----------------------------------------------------------
// LEADERBOARD_METRICS
// -----------------------------------------------------------
//
// The leaderboard's ranking switch: each metric ranks on a
// field the rows carry.
// -----------------------------------------------------------

describe('LEADERBOARD_METRICS', () => {

  it('starts with the API\'s default ranking, PnL', () => {
    expect(LEADERBOARD_METRICS[0].value).toBe(f.leaderboard().metric);
  });


  it('names every metric and ranks it on a field the leaderboard rows carry, printed as money, a share or a score', () => {
    const row = f.leaderboard().wallets[0];
    for (const metric of LEADERBOARD_METRICS) {
      expectText(metric.label, metric.value);
      expectText(metric.by, metric.value);
      expect(row, metric.value).toHaveProperty(metric.field);
      expect(['usd', 'percent', 'score'], metric.value).toContain(metric.kind);
    }
    expectUnique(LEADERBOARD_METRICS.map((m) => m.value), 'metric');
    expectUnique(LEADERBOARD_METRICS.map((m) => m.label), 'metric label');
  });


  it('marks exactly the informed scores as pending', () => {
    expect(LEADERBOARD_METRICS.filter((m) => m.pending).map((m) => m.value)).toEqual(['informed_score', 'informed_score_ud']);
  });
});







// -----------------------------------------------------------
// STREAMS
// -----------------------------------------------------------
//
// The two chain streams of the ingestion ledger.
// -----------------------------------------------------------

describe('STREAMS', () => {

  it('is keyed like the health and the control documents', () => {
    expect(STREAMS.map((s) => s.key)).toEqual(Object.keys(f.health().streams));
    expect(STREAMS.map((s) => s.key)).toEqual(Object.keys(f.controlOverview().streams));
  });


  it('names and describes each stream', () => {
    for (const stream of STREAMS) {
      expectText(stream.label, stream.key);
      expectText(stream.description, stream.key);
    }
  });
});







// -----------------------------------------------------------
// JOB_TEXTS
// -----------------------------------------------------------
//
// The jobs panel's description of every cron job.
// -----------------------------------------------------------

describe('JOB_TEXTS', () => {

  it('describes every job the control registry lists', () => {
    for (const { name } of f.controlOverview().jobs) {
      expect(JOB_TEXTS, name).toHaveProperty(name);
      expectText(JOB_TEXTS[name], name);
    }
  });


  it('holds no empty description', () => {
    for (const [name, text] of Object.entries(JOB_TEXTS)) expectText(text, name);
  });
});







// -----------------------------------------------------------
// JOB_STATUSES
// -----------------------------------------------------------
//
// A job run's life cycle as a label and a tone, and where it
// ends.
// -----------------------------------------------------------

describe('JOB_STATUSES', () => {

  it('labels every status of a run, each with a StatusChip tone', () => {
    expect(Object.keys(JOB_STATUSES)).toEqual(['requested', 'running', 'ok', 'failed', 'skipped']);
    for (const [status, config] of Object.entries(JOB_STATUSES)) {
      expectText(config.label, status);
      expect(TONES, status).toContain(config.tone);
    }
    expectUnique(Object.values(JOB_STATUSES).map((s) => s.label), 'status label');
  });


  it('covers every status the fixture runs carry', () => {
    for (const run of f.jobRuns().runs) expect(JOB_STATUSES, run.status).toHaveProperty(run.status);
  });


  it('calls final exactly the states a run never leaves — the tracker stops polling there', () => {
    expect(Object.entries(JOB_STATUSES).filter(([, s]) => s.final).map(([status]) => status)).toEqual(['ok', 'failed', 'skipped']);
  });
});







// -----------------------------------------------------------
// AUDIT_ACTIONS
// -----------------------------------------------------------
//
// The audit log's action names in words.
// -----------------------------------------------------------

describe('AUDIT_ACTIONS', () => {

  it('names every action the fixture audit log carries', () => {
    for (const entry of f.auditLog().entries) {
      expect(AUDIT_ACTIONS, entry.action).toHaveProperty(entry.action);
    }
  });


  it('gives each action a label of its own', () => {
    for (const [action, label] of Object.entries(AUDIT_ACTIONS)) expectText(label, action);
    expectUnique(Object.values(AUDIT_ACTIONS), 'audit label');
  });
});







// -----------------------------------------------------------
// EDGE_SECTIONS
// -----------------------------------------------------------
//
// The research areas — the one list the sidebar, the section
// home and the overview share, tied here to the routes and
// the pages.
// -----------------------------------------------------------

describe('EDGE_SECTIONS', () => {

  it('lists the five areas in the sidebar\'s order', () => {
    expect(EDGE_SECTIONS.map((s) => s.key)).toEqual(['calibration', 'crypto-updown', 'smart-money', 'signals', 'traders']);
  });


  it('every entry is complete — key, study, path, an icon to draw, title, summary and what the page will show', () => {
    for (const section of EDGE_SECTIONS) {
      expectText(section.key, 'key');
      expectText(section.study, section.key);
      expectText(section.title, section.key);
      expectText(section.summary, section.key);
      expect(isValidElementType(section.icon), `${section.key} icon`).toBe(true);
      expect(section.planned.length, `${section.key} planned`).toBeGreaterThan(0);
      for (const item of section.planned) expectText(item, `${section.key} planned`);
    }
  });


  it('keys, studies, paths and titles are each unique', () => {
    expectUnique(EDGE_SECTIONS.map((s) => s.key), 'key');
    expectUnique(EDGE_SECTIONS.map((s) => s.study), 'study');
    expectUnique(EDGE_SECTIONS.map((s) => s.path), 'path');
    expectUnique(EDGE_SECTIONS.map((s) => s.title), 'title');
  });


  it('each path is /edges/<key> and a route of App.jsx', () => {
    const routed = appRoutes().map((route) => route.path);
    for (const section of EDGE_SECTIONS) {
      expect(section.path).toBe(`/edges/${section.key}`);
      expect(routed, section.path).toContain(section.path);
    }
  });


  it('the page routed on each path names the section by its key and reads the section\'s study', () => {
    for (const section of EDGE_SECTIONS) {
      const page = pageSourceAt(section.path);
      expect(page, section.key).toContain(`sectionKey="${section.key}"`);
      expect(page, section.key).toContain(`useStudy('${section.study}')`);
    }
  });


  it('every study the edges API publishes is a section\'s or a supporting study\'s', () => {
    const known = [...EDGE_SECTIONS.map((s) => s.study), ...Object.keys(SUPPORTING_STUDIES)];
    for (const { study } of edges.edgesList().studies) expect(known, study).toContain(study);
  });
});







// -----------------------------------------------------------
// SUPPORTING_STUDIES
// -----------------------------------------------------------
//
// The method studies shown inside an area's page, linked by
// anchor from the section home.
// -----------------------------------------------------------

describe('SUPPORTING_STUDIES', () => {

  it('every entry is complete — title, summary, where it is shown, a link', () => {
    for (const [study, entry] of Object.entries(SUPPORTING_STUDIES)) {
      for (const field of ['title', 'summary', 'path', 'where']) expectText(entry[field], `${study} ${field}`);
    }
  });


  it('is no research area of its own', () => {
    for (const study of Object.keys(SUPPORTING_STUDIES)) {
      expect(EDGE_SECTIONS.map((s) => s.study)).not.toContain(study);
    }
  });


  it('links to a routed page and to a section id that page declares', () => {
    for (const [study, entry] of Object.entries(SUPPORTING_STUDIES)) {
      const [path, anchor] = entry.path.split('#');
      expect(anchor, study).toBeTruthy();
      expect(pageSourceAt(path), study).toContain(`id: '${anchor}'`);
    }
  });
});







// -----------------------------------------------------------
// UPDOWN_ASSETS
// -----------------------------------------------------------
//
// The assets the live fair value covers — the asset filters.
// -----------------------------------------------------------

describe('UPDOWN_ASSETS', () => {

  it('pairs each ticker with the API\'s lowercase ?asset= value, each once', () => {
    for (const asset of UPDOWN_ASSETS) expect(asset.value).toBe(asset.label.toLowerCase());
    expectUnique(UPDOWN_ASSETS.map((a) => a.value), 'asset');
  });


  it('covers every asset of the fixture feed and windows', () => {
    const tickers = UPDOWN_ASSETS.map((a) => a.label);
    for (const feed of Object.values(f.updownLive().feed)) expect(tickers, feed.asset).toContain(feed.asset);
    for (const window of f.updownLive().windows) expect(tickers, window.asset).toContain(window.asset);
  });
});







// -----------------------------------------------------------
// UPDOWN_FLAGS
// -----------------------------------------------------------
//
// The live window flags as chips — tone, label and meaning.
// -----------------------------------------------------------

describe('UPDOWN_FLAGS', () => {

  it('gives every flag a StatusChip tone, a label and what it means for the fair value', () => {
    for (const [flag, config] of Object.entries(UPDOWN_FLAGS)) {
      expect(TONES, flag).toContain(config.tone);
      expectText(config.label, flag);
      expectText(config.hint, flag);
    }
    expectUnique(Object.values(UPDOWN_FLAGS).map((c) => c.label), 'flag label');
  });


  it('covers every flag the fixture windows carry', () => {
    for (const window of f.updownLive().windows) {
      for (const flag of window.flags) expect(UPDOWN_FLAGS, flag).toHaveProperty(flag);
    }
  });


  it('warns about an ambiguous start — its open price, and so its fair value, may be off', () => {
    expect(UPDOWN_FLAGS.ambiguous_start.tone).toBe('warn');
  });
});







// -----------------------------------------------------------
// UPDOWN_METHODS
// -----------------------------------------------------------
//
// How a chain-only up/down market was identified, in
// words.
// -----------------------------------------------------------

describe('UPDOWN_METHODS', () => {

  it('names every identification method the fixtures carry', () => {
    const methods = [...Object.keys(f.updownHealth().coverage.by_method), ...f.updownLive().windows.map((w) => w.method)];
    for (const method of methods) expect(UPDOWN_METHODS, method).toHaveProperty(method);
  });


  it('gives each method a label of its own', () => {
    for (const [method, label] of Object.entries(UPDOWN_METHODS)) expectText(label, method);
    expectUnique(Object.values(UPDOWN_METHODS), 'method label');
  });
});







// -----------------------------------------------------------
// UPDOWN_STALE_PRICE_S
// -----------------------------------------------------------
//
// The research's freshness rule for a market price.
// -----------------------------------------------------------

describe('UPDOWN_STALE_PRICE_S', () => {

  it('calls a market price stale after ten seconds — the fixture window\'s four-second price is fresh', () => {
    expect(UPDOWN_STALE_PRICE_S).toBe(10);
    expect(f.updownLive().windows[0].p_last_age_s).toBeLessThan(UPDOWN_STALE_PRICE_S);
  });
});







// -----------------------------------------------------------
// PNL_FEE_NOTE
// -----------------------------------------------------------
//
// The footnote under every PnL and ROI.
// -----------------------------------------------------------

describe('PNL_FEE_NOTE', () => {

  it('says PnL is net of the chain fees, and names the day the fees start', () => {
    expect(PNL_FEE_NOTE).toMatch(/^PnL and ROI are net of on-chain fees/);
    expect(PNL_FEE_NOTE).toContain('2026-04-28');
  });
});
