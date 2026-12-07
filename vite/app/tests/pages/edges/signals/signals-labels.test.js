// -----------------------------------------------------------
//  [*] Tests — Signals: signalsLabels, the study's vocabulary
//
//  The tables and helpers that give the signals study's
//  machine values their readable labels and a fixed display
//  order: the decision families (with their filter hints)
//  and periods, the skill variant the study chose, the
//  freshness buckets, the model ladder, the flow features
//  (skilled first), the flow sides, the robustness variants,
//  the decay horizons, groups and slices; and the helpers —
//  a family's label, a split as printed, a robustness
//  variant (a category's app-wide label, the freshness
//  subsets), a backtest rule with its parameter (θ in pp, a
//  USD threshold in k, a wallet count, a dash for one it
//  does not have), a half-life in s, min or h, a figure with
//  fixed decimals (the true minus, a dash for an empty
//  cell). Lookups fall back to the raw value.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import {
  CHOSEN_SKILL, DECAY_GROUPS, DECAY_HORIZONS, DECAY_SLICES, FAMILIES, FLOW_FEATURES, FLOW_SIDES, MODELS, SPLITS, STALE_BUCKETS, VARIANTS,
  famLabel, fixedText, halfLifeText, splitLabel, strategyLabel, variantLabel,
} from '@/systemPages/AdminPages/Edges/Signals/signalsLabels';
import { categoryLabel } from '@/utils/constants';







// -----------------------------------------------------------
// values
// -----------------------------------------------------------
//
// A vocabulary table's machine values (or keys), in its
// order.
//
// Used by:
//   - the table tests (below)
// -----------------------------------------------------------

function values(table) {
  return table.map((entry) => entry.value ?? entry.key);
}







// -----------------------------------------------------------
// The tables
// -----------------------------------------------------------
//
// The fixed lists the pages' selectors, charts and labels
// are built from.
// -----------------------------------------------------------

describe('signalsLabels — the vocabulary tables', () => {

  it('lists the decision families R, T, U with what each one samples', () => {
    expect(FAMILIES).toEqual([
      { value: 'R', label: 'R — daily scans', hint: 'A random second every day — the sample a real scanner sees (tradable)' },
      { value: 'T', label: 'T — before the last trade', hint: 'Descriptive: 1 / 6 / 24 h before the last trade (future information)' },
      { value: 'U', label: 'U — crypto Up/Down', hint: 'Window end − 50% / 20% of the window; 1 of 8 markets' },
    ]);
  });


  it('offers the two out-of-sample periods, TEST first', () => {
    expect(SPLITS).toEqual([
      { value: 'test', label: 'TEST · January–April 2026', hint: 'No modeling decision was made in this period' },
      { value: 'valid', label: 'VALID · second half of 2025', hint: 'The model settings and rule thresholds were chosen here' },
    ]);
  });


  it('pins the skill variant the study chose: V0 = $100k, gains capped at 1× volume, ≥ 10 markets', () => {
    expect(CHOSEN_SKILL).toEqual({ v0: 100000, cap: 1, n_min: 10 });
  });


  it('orders the freshness buckets freshest first', () => {
    expect(STALE_BUCKETS.map((bucket) => `${bucket.value} ${bucket.label}`)).toEqual(['<=5m ≤ 5 min', '5m-1h 5 min – 1 h', '1h-24h 1–24 h', '>24h > 24 h']);
  });


  it('orders the model ladder from the raw price to LightGBM with the flow', () => {
    expect(values(MODELS)).toEqual(['price', 'recal', 'lr_meta', 'lr_flow', 'gb_meta', 'gb_flow']);
    expect(MODELS[1].label).toBe('Recalibrated price (baseline)');
  });


  it('reads the skilled flow features first, then the bottom tier, then the other proxies', () => {
    expect(FLOW_FEATURES).toHaveLength(18);
    expect(values(FLOW_FEATURES).slice(0, 2)).toEqual(['imb_top_24h', 'fl_top_5m']);
    expect(values(FLOW_FEATURES).slice(10, 13)).toEqual(['fl_bot_24h', 'pos_bot', 'cnt_bot']);
    expect(values(FLOW_FEATURES).at(-1)).toBe('ofi_24h');
    expect(FLOW_FEATURES.find((feature) => feature.value === 'whale_24h').label).toBe('Whale (≥ $5k) 24 h flow');
  });


  it('gives each flow side and each decay group a fixed colour slot', () => {
    expect(FLOW_SIDES.map((side) => [side.value, side.label, side.colorIndex])).toEqual([['buy', 'Net buying', 0], ['sell', 'Net selling', 1], ['none', 'No flow', 2]]);
    expect(DECAY_GROUPS.map((group) => [group.value, group.label, group.colorIndex])).toEqual([['top', 'Skilled (top 5%)', 0], ['control', 'Control (all takers)', 1], ['bot', 'Bottom 5%', 2]]);
  });


  it('orders the robustness variants from the headline set to the walk-forward periods', () => {
    expect(values(VARIANTS)).toEqual(['main', 'set=top10', 'set=top1', 'set=topnomm', 'set=topnoact', 'only=skill', 'only=generic', 'wf=2025H1', 'wf=2025H2', 'wf=2026']);
  });


  it('runs the decay horizons from the trade\'s own price to a day later', () => {
    expect(DECAY_HORIZONS.map((horizon) => `${horizon.key} ${horizon.label}`)).toEqual(['own Own price', 'rem_1m +1 min', 'rem_5m +5 min', 'rem_15m +15 min', 'rem_1h +1 h', 'rem_6h +6 h', 'rem_24h +24 h']);
  });


  it('lists the decay slices with all trades first', () => {
    expect(DECAY_SLICES).toHaveLength(16);
    expect(DECAY_SLICES[0]).toEqual({ value: 'all', label: 'All trades' });
    expect(DECAY_SLICES.find((slice) => slice.value === 'size=>=10k').label).toBe('Trade ≥ $10k');
  });
});







// -----------------------------------------------------------
// famLabel and splitLabel
// -----------------------------------------------------------
//
// A family's label and a split as the subtitles print it.
// -----------------------------------------------------------

describe('signalsLabels — famLabel and splitLabel', () => {

  it('labels a family, the raw value for one it does not know', () => {
    expect(famLabel('T')).toBe('T — before the last trade');
    expect(famLabel('X')).toBe('X');
  });


  it('prints a split in capitals — a walk-forward year too — and nothing for none', () => {
    expect(splitLabel('valid')).toBe('VALID');
    expect(splitLabel('2025H1')).toBe('2025H1');
    expect(splitLabel(2026)).toBe('2026');
    expect(splitLabel(null)).toBe('');
  });
});







// -----------------------------------------------------------
// variantLabel
// -----------------------------------------------------------
//
// A robustness variant: the known ones, the freshness subsets,
// the per-category refits.
// -----------------------------------------------------------

describe('signalsLabels — variantLabel', () => {

  it('labels the known variants', () => {
    expect(variantLabel('main', categoryLabel)).toBe('Main: top 5% flow');
    expect(variantLabel('only=generic', categoryLabel)).toBe('Generic flow only (without skill)');
  });


  it('reads the freshness subsets: up to 5 min, or up to an hour', () => {
    expect(variantLabel('main:fresh<=300s', categoryLabel)).toBe('Fresh markets only (≤ 5 min)');
    expect(variantLabel('main:fresh<=3600s', categoryLabel)).toBe('Fresh markets only (≤ 1 h)');
  });


  it('labels a per-category variant with the category\'s app-wide label', () => {
    expect(variantLabel('main:sports', categoryLabel)).toBe('Sports');
    expect(variantLabel('main:crypto_other', categoryLabel)).toBe('Other crypto');
    expect(variantLabel('main:astrology', categoryLabel)).toBe('astrology');
  });


  it('leaves an unknown variant as it is', () => {
    expect(variantLabel('wf=2024H2', categoryLabel)).toBe('wf=2024H2');
  });
});







// -----------------------------------------------------------
// strategyLabel
// -----------------------------------------------------------
//
// A backtest rule with its parameter.
// -----------------------------------------------------------

describe('signalsLabels — strategyLabel', () => {

  it('names the two random benchmarks', () => {
    expect(strategyLabel('flow:bench_token1', 0.5)).toBe('Random: always outcome 1');
    expect(strategyLabel('flow:bench_token2', 0.5)).toBe('Random: always outcome 2');
  });


  it('writes the flow thresholds in dollars, thousands as k', () => {
    expect(strategyLabel('flow:fl_top_24h', 10000)).toBe('Follow the skilled: 24 h flow ≥ $10k');
    expect(strategyLabel('flow:fl_top_24h', 500)).toBe('Follow the skilled: 24 h flow ≥ $500');
    expect(strategyLabel('flow:fl_top1_24h', 2500)).toBe('Follow the top 1%: 24 h flow ≥ $2.5k');
  });


  it('writes the holder-count rule as a wallet count', () => {
    expect(strategyLabel('flow:cnt_top', 10)).toBe('≥ 10 more skilled wallets long than short');
  });


  it('writes a model rule\'s trigger θ in probability points', () => {
    expect(strategyLabel('model:recal', 0.02)).toBe('Recalibrated price (baseline), θ = 2 pp');
    expect(strategyLabel('model:gb_flow', 0.15)).toBe('LightGBM: + flow, θ = 15 pp');
  });


  it('reads a parameter sent as text as its number', () => {
    expect(strategyLabel('flow:fl_top_24h', '10000.0')).toBe('Follow the skilled: 24 h flow ≥ $10k');
  });


  it('writes a dash for a parameter it does not have — never NaN', () => {
    expect(strategyLabel('flow:fl_top_24h', undefined)).toBe('Follow the skilled: 24 h flow ≥ —');
    expect(strategyLabel('flow:fl_top1_24h', null)).toBe('Follow the top 1%: 24 h flow ≥ —');
    expect(strategyLabel('flow:cnt_top', '')).toBe('≥ — more skilled wallets long than short');
    expect(strategyLabel('model:recal', undefined)).toBe('Recalibrated price (baseline), θ = —');
    expect(strategyLabel('flow:bench_token1', undefined)).toBe('Random: always outcome 1');
  });


  it('leaves a rule it does not know as it is', () => {
    expect(strategyLabel('flow:astrology', 1)).toBe('flow:astrology');
    expect(strategyLabel('model:oracle', 0.1)).toBe('model:oracle');
  });
});







// -----------------------------------------------------------
// halfLifeText
// -----------------------------------------------------------
//
// A decay half-life in the largest unit it needs.
// -----------------------------------------------------------

describe('signalsLabels — halfLifeText', () => {

  it('writes seconds under 2 minutes, rounded', () => {
    expect(halfLifeText(9.35)).toBe('≈ 9 s');
    expect(halfLifeText(119.6)).toBe('≈ 120 s');
  });


  it('writes minutes with one decimal from 2 minutes to 2 hours', () => {
    expect(halfLifeText(120)).toBe('≈ 2.0 min');
    expect(halfLifeText(276.49)).toBe('≈ 4.6 min');
    expect(halfLifeText(7199)).toBe('≈ 120.0 min');
  });


  it('writes hours with one decimal from 2 hours on', () => {
    expect(halfLifeText(7200)).toBe('≈ 2.0 h');
    expect(halfLifeText(29293)).toBe('≈ 8.1 h');
  });


  it('gives null for nothing, text that is no number, and infinity (an edge that never halves)', () => {
    expect(halfLifeText(null)).toBeNull();
    expect(halfLifeText(undefined)).toBeNull();
    expect(halfLifeText('soon')).toBeNull();
    expect(halfLifeText(Infinity)).toBeNull();
  });
});







// -----------------------------------------------------------
// fixedText
// -----------------------------------------------------------
//
// A figure of the study's tables with fixed decimals, as the
// sections' tables print it.
// -----------------------------------------------------------

describe('signalsLabels — fixedText', () => {

  it('keeps the decimals it is asked for, trailing zeros included', () => {
    expect(fixedText(0.32296, 4)).toBe('0.3230');
    expect(fixedText(0.9, 3)).toBe('0.900');
    expect(fixedText(8.11617, 1)).toBe('8.1');
  });


  it('writes a negative figure with the true minus, and one that rounds to zero without a sign', () => {
    expect(fixedText(-0.005666, 3)).toBe('−0.006');
    expect(fixedText(-0.0004, 3)).toBe('0.000');
  });


  it('reads a figure sent as text as its number', () => {
    expect(fixedText('0.068303', 3)).toBe('0.068');
  });


  it('writes a dash for an empty cell, text that is no number, and infinity', () => {
    expect(fixedText(null, 3)).toBe('—');
    expect(fixedText(undefined, 3)).toBe('—');
    expect(fixedText('', 3)).toBe('—');
    expect(fixedText('n/a', 3)).toBe('—');
    expect(fixedText(Infinity, 3)).toBe('—');
  });
});
