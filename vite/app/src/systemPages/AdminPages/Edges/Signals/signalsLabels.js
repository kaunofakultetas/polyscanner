// -----------------------------------------------------------
//  [*] Signals — the study's vocabulary in words
//
//  The signals study (research/signals) keys its tables by
//  short machine values; these tables give each its label and
//  a fixed display order:
//
//    fam      — the decision family: R daily scans (the
//               headline, tradable), T = t_last − 1/6/24 h
//               (descriptive: t_last is future information),
//               U crypto up/down
//    split    — train / valid / test in time (test = 2026)
//    stale    — the age of the market's last maker fill at t
//    model    — the ladder price → recal → + tape → + flow
//    feature  — the flow features (skilled = the `top` tier)
//    strategy — the backtest rules
//    variant  — the robustness refits
//    decay    — the event-study groups, slices and horizons
//
//  Lookups fall back to the raw value; halfLifeText prints
//  the decay table's half-lives, fixedText the figures the
//  sections print with fixed decimals. A value the tables
//  leave empty prints as "—", never as NaN or a made-up 0.
// -----------------------------------------------------------

import { EMPTY, isMissing } from '@/utils/format';







// -----------------------------------------------------------
// FAMILIES
// -----------------------------------------------------------
//
// Decision families in display order, with the filter hint.
//
// Used by:
//   - famLabel (below)
//   - Signals — the family filter
// -----------------------------------------------------------

export const FAMILIES = [
  { value: 'R', label: 'R — daily scans', hint: 'A random second every day — the sample a real scanner sees (tradable)' },
  { value: 'T', label: 'T — before the last trade', hint: 'Descriptive: 1 / 6 / 24 h before the last trade (future information)' },
  { value: 'U', label: 'U — crypto Up/Down', hint: 'Window end − 50% / 20% of the window; 1 of 8 markets' },
];







// -----------------------------------------------------------
// SPLITS
// -----------------------------------------------------------
//
// The out-of-sample periods the page can show (train is only
// in the model ladder's table).
//
// Used by:
//   - splitLabel (below)
//   - Signals — the period filter
// -----------------------------------------------------------

export const SPLITS = [
  { value: 'test', label: 'TEST · January–April 2026', hint: 'No modeling decision was made in this period' },
  { value: 'valid', label: 'VALID · second half of 2025', hint: 'The model settings and rule thresholds were chosen here' },
];







// -----------------------------------------------------------
// CHOSEN_SKILL
// -----------------------------------------------------------
//
// The skill-score variant the study chose on training data
// (the winner of its excess-PnL criterion among N_MIN ≥ 10):
// V0 = $100k pseudo-volume, gains capped at 1× volume, ≥ 10
// resolved markets — the skill_persistence rows it reports.
//
// Used by:
//   - SkillSection — the chart rows
//   - Signals — the top-5 % tile
// -----------------------------------------------------------

export const CHOSEN_SKILL = { v0: 100000, cap: 1, n_min: 10 };







// -----------------------------------------------------------
// STALE_BUCKETS
// -----------------------------------------------------------
//
// The age of the last maker fill at decision time, freshest
// first (the freshness table's `stale`).
//
// Used by:
//   - FreshnessSection — the key chart
//   - Signals — the stale-markets tile
// -----------------------------------------------------------

export const STALE_BUCKETS = [
  { value: '<=5m', label: '≤ 5 min' },
  { value: '5m-1h', label: '5 min – 1 h' },
  { value: '1h-24h', label: '1–24 h' },
  { value: '>24h', label: '> 24 h' },
];







// -----------------------------------------------------------
// MODELS
// -----------------------------------------------------------
//
// The model ladder in order: the raw price, the recalibrated
// price (the baseline), logistic and LightGBM models on the
// price + the market's own tape ("meta"), then with wallet
// flow added.
//
// Used by:
//   - ForecastSection — the ladder chart and table
// -----------------------------------------------------------

export const MODELS = [
  { value: 'price', label: 'Price' },
  { value: 'recal', label: 'Recalibrated price (baseline)' },
  { value: 'lr_meta', label: 'Logistic: price + tape' },
  { value: 'lr_flow', label: 'Logistic: + flow' },
  { value: 'gb_meta', label: 'LightGBM: price + tape' },
  { value: 'gb_flow', label: 'LightGBM: + flow' },
];







// -----------------------------------------------------------
// FLOW_FEATURES
// -----------------------------------------------------------
//
// The one-feature effects (flow_effects) in reading order:
// the skilled (`top`) tier first, then the bottom tier, then
// the other informed-flow proxies. Flows are net long token1
// in USD; "imbalance" is flow / all volume.
//
// Used by:
//   - FlowSection — the effects chart and the flow selector
// -----------------------------------------------------------

export const FLOW_FEATURES = [
  { value: 'imb_top_24h', label: 'Skilled 24 h imbalance' },
  { value: 'fl_top_5m', label: 'Skilled 5 min flow' },
  { value: 'fl_top_1h', label: 'Skilled 1 h flow' },
  { value: 'fl_top_24h', label: 'Skilled 24 h flow' },
  { value: 'fl_top_open', label: 'Skilled flow since open' },
  { value: 'tf_top_24h', label: 'Skilled 24 h taker flow' },
  { value: 'pos_top', label: 'Skilled net position' },
  { value: 'cnt_top', label: 'Skilled long − short count' },
  { value: 'share_top', label: 'Skilled share of volume' },
  { value: 'swf_24h', label: 'Skill-weighted 24 h flow' },
  { value: 'fl_bot_24h', label: 'Bottom 5% 24 h flow' },
  { value: 'pos_bot', label: 'Bottom 5% net position' },
  { value: 'cnt_bot', label: 'Bottom 5% long − short count' },
  { value: 'whale_24h', label: 'Whale (≥ $5k) 24 h flow' },
  { value: 'newf_24h', label: 'New-wallet 24 h flow' },
  { value: 'ofi_5m', label: '5 min taker imbalance' },
  { value: 'ofi_1h', label: '1 h taker imbalance' },
  { value: 'ofi_24h', label: '24 h taker imbalance' },
];







// -----------------------------------------------------------
// FLOW_SIDES
// -----------------------------------------------------------
//
// The flow_by_price groups: net buying, net selling, or no
// such flow in the last 24 h — with a fixed color slot each.
//
// Used by:
//   - FlowSection — the model-free chart
// -----------------------------------------------------------

export const FLOW_SIDES = [
  { value: 'buy', label: 'Net buying', colorIndex: 0 },
  { value: 'sell', label: 'Net selling', colorIndex: 1 },
  { value: 'none', label: 'No flow', colorIndex: 2 },
];







// -----------------------------------------------------------
// VARIANTS
// -----------------------------------------------------------
//
// The robustness refits (robustness.variant) in reading
// order; "main:<category>" and the freshness subsets are
// labelled by variantLabel.
//
// Used by:
//   - variantLabel (below)
//   - RobustnessSection — the variant rows
// -----------------------------------------------------------

export const VARIANTS = [
  { value: 'main', label: 'Main: top 5% flow' },
  { value: 'set=top10', label: 'Broader: top 10%' },
  { value: 'set=top1', label: 'Narrower: top 1% only' },
  { value: 'set=topnomm', label: 'Without market makers' },
  { value: 'set=topnoact', label: 'Without hyperactive wallets' },
  { value: 'only=skill', label: 'Skill-labeled flow only' },
  { value: 'only=generic', label: 'Generic flow only (without skill)' },
  { value: 'wf=2025H1', label: 'Walk-forward test: 2025 H1' },
  { value: 'wf=2025H2', label: 'Walk-forward test: 2025 H2' },
  { value: 'wf=2026', label: 'Walk-forward test: 2026' },
];







// -----------------------------------------------------------
// DECAY_HORIZONS
// -----------------------------------------------------------
//
// The event-study horizons: the trade's own price, then the
// remaining edge a follower gets h later (decay columns
// own / rem_<h>, each with _lo / _hi).
//
// Used by:
//   - DecaySection — the x-axis
// -----------------------------------------------------------

export const DECAY_HORIZONS = [
  { key: 'own', label: 'Own price' },
  { key: 'rem_1m', label: '+1 min' },
  { key: 'rem_5m', label: '+5 min' },
  { key: 'rem_15m', label: '+15 min' },
  { key: 'rem_1h', label: '+1 h' },
  { key: 'rem_6h', label: '+6 h' },
  { key: 'rem_24h', label: '+24 h' },
];







// -----------------------------------------------------------
// DECAY_GROUPS
// -----------------------------------------------------------
//
// Whose taker fills the event study follows, each with its
// fixed color slot.
//
// Used by:
//   - DecaySection — the series
// -----------------------------------------------------------

export const DECAY_GROUPS = [
  { value: 'top', label: 'Skilled (top 5%)', colorIndex: 0 },
  { value: 'control', label: 'Control (all takers)', colorIndex: 1 },
  { value: 'bot', label: 'Bottom 5%', colorIndex: 2 },
];







// -----------------------------------------------------------
// DECAY_SLICES
// -----------------------------------------------------------
//
// The decay table's slices in display order (a domain has
// only some of them).
//
// Used by:
//   - DecaySection — the slice selector
// -----------------------------------------------------------

export const DECAY_SLICES = [
  { value: 'all', label: 'All trades' },
  { value: 'cat=sports', label: 'Sports' },
  { value: 'cat=politics', label: 'Politics' },
  { value: 'cat=economics', label: 'Economics' },
  { value: 'cat=crypto_other', label: 'Other crypto' },
  { value: 'cat=culture', label: 'Culture' },
  { value: 'cat=weather', label: 'Weather' },
  { value: 'cat=other', label: 'Other' },
  { value: 'size=<100', label: 'Trade < $100' },
  { value: 'size=100-1k', label: 'Trade $100–1k' },
  { value: 'size=1k-10k', label: 'Trade $1k–10k' },
  { value: 'size=>=10k', label: 'Trade ≥ $10k' },
  { value: 'open>24h', label: 'Market open > 24 h' },
  { value: 'period=train', label: 'Period: TRAIN' },
  { value: 'period=valid', label: 'Period: VALID' },
  { value: 'period=test', label: 'Period: TEST' },
];







// -----------------------------------------------------------
// famLabel
// -----------------------------------------------------------
//
// A family value's label from FAMILIES, or the raw value
// when the table does not know it.
//
// Used by:
//   - the Signals sections — subtitles
// -----------------------------------------------------------

export function famLabel(value) {
  return FAMILIES.find((entry) => entry.value === value)?.label ?? value;
}







// -----------------------------------------------------------
// splitLabel
// -----------------------------------------------------------
//
// A split value upper-cased — TEST, VALID or TRAIN, the
// short form the subtitles print.
//
// Used by:
//   - the Signals sections — subtitles
// -----------------------------------------------------------

export function splitLabel(value) {
  return String(value ?? '').toUpperCase();
}







// -----------------------------------------------------------
// variantLabel
// -----------------------------------------------------------
//
// A robustness variant's label: a known one from VARIANTS;
// a freshness subset ("main:fresh<=…s") as the 5-minute or
// the 1-hour one, split at 300 s; any other "main:" variant
// as its category's app-wide label (the caller passes
// categoryLabel); else the raw value.
//
// Used by:
//   - ForecastSection — the per-category view
//   - RobustnessSection
// -----------------------------------------------------------

export function variantLabel(value, categoryLabel) {

  const known = VARIANTS.find((entry) => entry.value === value);
  if (known) return known.label;
  const fresh = /^main:fresh<=(\d+)s$/.exec(value);
  if (fresh) return Number(fresh[1]) <= 300 ? 'Fresh markets only (≤ 5 min)' : 'Fresh markets only (≤ 1 h)';
  if (value.startsWith('main:')) return categoryLabel(value.slice(5));
  return value;
}







// -----------------------------------------------------------
// strategyLabel
// -----------------------------------------------------------
//
// A backtest strategy + its parameter as text: model rules
// trigger at θ (a probability gap, shown in pp), flow rules
// at a USD or wallet-count threshold, the benchmarks always
// buy one side. A parameter the caller does not have prints
// as "—" in its place — the equity lines read theirs from
// the summary table, which may still be loading or have
// failed.
//
// Used by:
//   - BacktestSection — the ROI chart, table and equity lines
// -----------------------------------------------------------

export function strategyLabel(strategy, param) {

  const known = !isMissing(param);
  const value = Number(param);
  const usd = known ? `$${value >= 1000 ? `${value / 1000}k` : value}` : EMPTY;
  const count = known ? value : EMPTY;
  const theta = known ? `${Math.round(value * 100)} pp` : EMPTY;
  if (strategy === 'flow:bench_token1') return 'Random: always outcome 1';
  if (strategy === 'flow:bench_token2') return 'Random: always outcome 2';
  if (strategy === 'flow:fl_top_24h') return `Follow the skilled: 24 h flow ≥ ${usd}`;
  if (strategy === 'flow:fl_top1_24h') return `Follow the top 1%: 24 h flow ≥ ${usd}`;
  if (strategy === 'flow:cnt_top') return `≥ ${count} more skilled wallets long than short`;

  const model = MODELS.find((entry) => `model:${entry.value}` === strategy);
  if (model) return `${model.label}, θ = ${theta}`;
  return strategy;
}







// -----------------------------------------------------------
// halfLifeText
// -----------------------------------------------------------
//
// A half-life in seconds as text: seconds under 2 min,
// minutes (one decimal) under 2 h, hours above; null in,
// null out.
//
// Used by:
//   - DecaySection — the takeaway and table
//   - Signals — the half-life tile
// -----------------------------------------------------------

export function halfLifeText(seconds) {

  if (seconds === null || seconds === undefined || !Number.isFinite(Number(seconds))) return null;
  if (seconds < 120) return `≈ ${Math.round(seconds)} s`;
  if (seconds < 7200) return `≈ ${(seconds / 60).toFixed(1)} min`;
  return `≈ ${(seconds / 3600).toFixed(1)} h`;
}







// -----------------------------------------------------------
// fixedText
// -----------------------------------------------------------
//
// A figure of the study's tables with a fixed number of
// decimals and the true minus the page's other signed
// figures carry (none for one that rounds to zero) — or "—"
// for a cell the table leaves empty: the loader writes a NaN
// or infinite metric as an empty cell, which bare toFixed
// would throw on.
//
// Used by:
//   - ForecastSection — the model ladder's metric columns
//   - FlowSection — β with its CI and z, the effects chart's
//     values
//   - SkillSection — the Spearman column
// -----------------------------------------------------------

export function fixedText(value, digits) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);
  const body = Math.abs(amount).toFixed(digits);
  return amount < 0 && Number(body) !== 0 ? `−${body}` : body;
}
