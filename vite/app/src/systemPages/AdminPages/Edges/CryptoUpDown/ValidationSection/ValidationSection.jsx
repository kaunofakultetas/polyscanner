// -----------------------------------------------------------
//  [*] CryptoUpDown — ValidationSection
//
//  The foundation every other section stands on: does
//  Binance reproduce how the markets resolved? Hourly markets
//  resolve on the Binance 1h candle, daily ones on the noon-ET
//  close; 5m / 15m / 4h resolve on an aggregated feed
//  (Chainlink Data Streams) that the mean of the last three
//  Binance 1 s closes reproduces best.
//
//    validation_agreement — agreement with the resolution per
//                           asset under the study's rule for the
//                           page's horizon (or, second view, per
//                           rule, pooled over assets: shifting
//                           the boundaries only makes it worse)
//    validation_by_move   — agreement by how far the price moved
//                           in the window: every miss sits below
//                           ~5 bp, the signature of a smoothed
//                           multi-venue feed
//    validation_noise     — the TRAIN MLE of the feed-vs-Binance
//                           noise s (bp), quoted in the note
//
//  Split into (root component last):
//
//    FAMILY_OF         — horizon → the table's family
//    STUDY_RULE        — family → the rule the study adopted
//    RULE_LABELS       — rule codes in words
//    VIEWS             — per asset / per rule toggle values
//    ruleLabel         — a rule code as text
//    moveLabel         — a move bucket as a plain bp range
//    noiseRange        — one horizon's fitted noise range
//    rateAxis          — a value axis ending at exactly 100 %
//    ValidationSection — the section (default export)
//
//  Used by:
//    - CryptoUpDown
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent, isMissing } from '@/utils/format';
import { horizonLabel } from '../../edgeLabels';


// Which family's rows describe a horizon
const FAMILY_OF = { '5m': 'updown', '15m': 'updown', '4h': 'updown', '1h': 'hourly', '1d': 'daily' };

// The rule the study adopted per family
const STUDY_RULE = { updown: '1s_mean3', hourly: '1m_candle', daily: 'noonET' };

// Rule codes without a pattern of their own
const RULE_LABELS = {
  '1s_mean3': '1 s: mean of the last 3 s',
  '1s_mean5': '1 s: mean of the last 5 s',
  '1s_mean10': '1 s: mean of the last 10 s',
  '1s_last': '1 s: last second',
  '1s_first': '1 s: first second',
  '1m_candle': '1 min candles',
  noonET: '12:00 ET close, D vs D−1',
  noonET_prevclose: '12:00 ET vs the previous close',
  utcday: 'UTC daily candle',
  etday: 'ET daily candle',
};

// The first card's two views
const VIEWS = [
  { value: 'asset', label: 'By asset' },
  { value: 'rule', label: 'By rule' },
];







// -----------------------------------------------------------
// ruleLabel
// -----------------------------------------------------------
//
// A validation rule code as text; the shifted variants
// (1s_lag with a signed offset in seconds) are spelled from
// their offset, unknown codes pass through.
//
// Used by:
//   - ValidationSection (below)
// -----------------------------------------------------------

function ruleLabel(rule) {

  const shift = /^1s_lag([+-]\d+)$/.exec(rule);
  if (shift) return `1 s: ${shift[1].replace('-', '−')} s shift`;
  return RULE_LABELS[rule] ?? rule;
}







// -----------------------------------------------------------
// moveLabel
// -----------------------------------------------------------
//
// A move bucket — a half-open interval in bp — as its two
// bounds joined by an en dash; the open top bucket reads as
// "≥" its lower bound.
//
// Used by:
//   - ValidationSection (below)
// -----------------------------------------------------------

function moveLabel(bucket) {

  const match = /^\[([\d.]+), ([\d.]+|inf)\)$/.exec(bucket);
  if (!match) return bucket;
  const [lo, hi] = [Number(match[1]), match[2]];
  return hi === 'inf' ? `≥ ${lo}` : `${lo}–${Number(hi)}`;
}







// -----------------------------------------------------------
// noiseRange
// -----------------------------------------------------------
//
// The fitted noise s of one horizon over the assets that had
// TRAIN windows, as a bp range with two decimals (one value
// when they agree); null without such rows. A fit the table
// leaves empty is left out rather than read as 0.
//
// Used by:
//   - ValidationSection (below) — the move chart's note
// -----------------------------------------------------------

function noiseRange(rows, family, horizon) {

  const values = rows
    .filter((row) => row.family === family && row.horizon === horizon && row.n_train > 0)
    .map((row) => row.noise_bp)
    .filter((value) => !isMissing(value))
    .map(Number);
  if (!values.length) return null;

  const [lo, hi] = [Math.min(...values), Math.max(...values)];
  return lo.toFixed(2) === hi.toFixed(2) ? `${lo.toFixed(2)} bp` : `${lo.toFixed(2)}–${hi.toFixed(2)} bp`;
}







// -----------------------------------------------------------
// rateAxis
// -----------------------------------------------------------
//
// The domain and ticks of an agreement-rate axis: from the
// lowest value floored to `step` up to exactly 1 — a rate
// can never exceed 100 %, so the axis stops there instead of
// recharts' rounded-up 105 % — with a tick every `step`.
//
// Used by:
//   - ValidationSection (below) — all three charts
// -----------------------------------------------------------

function rateAxis(values, step) {

  const known = values.filter((value) => value !== null && value !== undefined);
  const low = known.length ? Math.max(0, Math.floor(Math.min(...known) / step) * step) : 0;
  const count = Math.round((1 - low) / step);
  const ticks = Array.from({ length: count + 1 }, (_, i) => Number((low + i * step).toFixed(4)));
  return { domain: [low, 1], ticks: count > 8 ? ticks.filter((_, i) => i % 2 === count % 2) : ticks };
}







// -----------------------------------------------------------
// ValidationSection (default export)
// -----------------------------------------------------------
//
// `filters` carries horizon and period: the horizon picks
// the family and its rule; validation pools both periods.
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function ValidationSection({ filters }) {

  const agreement = useResultTable('crypto_updown', 'validation_agreement');
  const byMove = useResultTable('crypto_updown', 'validation_by_move');
  const noise = useResultTable('crypto_updown', 'validation_noise');
  const [view, setView] = useState('asset');

  const horizon = filters.horizon;
  const family = FAMILY_OF[horizon];
  const rule = STUDY_RULE[family];


  const assetRows = agreement.rows
    .filter((row) => row.family === family && row.horizon === horizon && row.rule === rule)
    .sort((a, b) => b.n - a.n);

  const ruleRows = useMemo(() => {
    const totals = new Map();
    for (const row of agreement.rows) {
      if (row.family !== family || row.horizon !== horizon) continue;
      const total = totals.get(row.rule) ?? { rule: row.rule, n: 0, agree: 0 };
      total.n += row.n;
      total.agree += row.n_agree;
      totals.set(row.rule, total);
    }
    return [...totals.values()]
      .map((total) => ({ ...total, rate: total.n ? total.agree / total.n : null }))
      .sort((a, b) => b.rate - a.rate);
  }, [agreement.rows, family, horizon]);

  const moveRows = byMove.rows.filter((row) => row.family === family && row.horizon === horizon);


  const rates = assetRows.map((row) => row.rate);
  const pooledN = assetRows.reduce((sum, row) => sum + row.n, 0);
  const pooledAgree = assetRows.reduce((sum, row) => sum + row.n_agree, 0);
  const assetTakeaway = assetRows.length
    ? `${horizonLabel(horizon)}: ${formatPercent(Math.min(...rates), { digits: 2 })}–${formatPercent(Math.max(...rates), { digits: 2 })} by asset, ${formatNumber(pooledAgree)} of ${formatNumber(pooledN)} markets in all (${ruleLabel(rule)}).`
    : null;
  const best = ruleRows[0];
  const ruleTakeaway = best ? `The best match is "${ruleLabel(best.rule)}" — ${formatPercent(best.rate, { digits: 2 })}; every other rule and shift does worse.` : null;

  const bigMoves = moveRows.filter((row) => /^\[(\d+)/.exec(row.move_bp)?.[1] >= 5);
  const smallest = moveRows[0];
  const moveTakeaway = bigMoves.length && smallest
    ? `When the price moves ≥ 5 bp in the window, the agreement is ≥ ${formatPercent(Math.min(...bigMoves.map((row) => row.rate)), { digits: 2 })}; the misses are concentrated in the smallest moves (< 0.5 bp — ${formatPercent(smallest.rate, { digits: 0 })}).`
    : null;
  const noiseText = noiseRange(noise.rows, family, horizon);

  const statusOf = (table, rows) => (table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty');
  const byAsset = view === 'asset';


  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
      <ChartCard
        title="Does Binance reproduce the resolutions?"
        subtitle={byAsset ? `Agreement with the market's resolution · ${horizonLabel(horizon)} · ${ruleLabel(rule)} · 95% CI` : `Agreement with the market's resolution by rule · ${horizonLabel(horizon)} · all assets`}
        actions={(
          <ToggleButtonGroup size="small" exclusive value={view} onChange={(event, next) => next && setView(next)} aria-label="View">
            {VIEWS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
          </ToggleButtonGroup>
        )}
        status={statusOf(agreement, byAsset ? assetRows : ruleRows)}
        height={Math.max(200, (byAsset ? assetRows.length : ruleRows.length) * 30 + 44)}
        error={agreement.error}
        onRetry={agreement.refetch}
        takeaway={byAsset ? assetTakeaway : ruleTakeaway}
        table={byAsset ? (assetRows.length ? {
          rowKey: (row) => row.asset,
          rows: assetRows,
          columns: [
            { key: 'asset', label: 'Asset' },
            { key: 'n', label: 'Markets', align: 'right', render: (row) => formatNumber(row.n) },
            { key: 'n_agree', label: 'Agreed', align: 'right', render: (row) => formatNumber(row.n_agree) },
            { key: 'rate', label: 'Agreement', align: 'right', render: (row) => `${formatPercent(row.rate, { digits: 2 })} [${formatPercent(row.lo, { digits: 2 })}, ${formatPercent(row.hi, { digits: 2 })}]` },
          ],
        } : null) : (ruleRows.length ? {
          rowKey: (row) => row.rule,
          rows: ruleRows,
          columns: [
            { key: 'rule', label: 'Rule', render: (row) => ruleLabel(row.rule) },
            { key: 'code', label: 'Code', mono: true, render: (row) => row.rule },
            { key: 'n', label: 'Markets', align: 'right', render: (row) => formatNumber(row.n) },
            { key: 'rate', label: 'Agreement', align: 'right', render: (row) => formatPercent(row.rate, { digits: 2 }) },
          ],
        } : null)}
        note="Up — when the close is ≥ the open (a tie counts as Up); in the daily markets — when today's 12:00 ET close is above yesterday's."
      >
        {byAsset ? (
          <DotWhiskerChart
            name="Agreement"
            data={assetRows.map((row) => ({ label: row.asset, value: row.rate, lo: row.lo, hi: row.hi, n: row.n }))}
            valueFormat={(value) => formatPercent(value, { digits: 1 })}
            {...rateAxis(assetRows.map((row) => row.lo), 0.005)}
            reference={{ value: 1 }}
            labelWidth={60}
          />
        ) : (
          <DotWhiskerChart
            name="Agreement"
            data={ruleRows.map((row) => ({ label: ruleLabel(row.rule), value: row.rate, n: row.n }))}
            valueFormat={(value) => formatPercent(value, { digits: 1 })}
            {...rateAxis(ruleRows.map((row) => row.rate), 0.01)}
            reference={{ value: 1 }}
            labelWidth={200}
          />
        )}
      </ChartCard>

      <ChartCard
        title="Misses — only when the price barely moves"
        subtitle={`Agreement by the price move in the window, bp · ${horizonLabel(horizon)} · 95% CI`}
        status={statusOf(byMove, moveRows)}
        height={280}
        error={byMove.error}
        onRetry={byMove.refetch}
        takeaway={moveTakeaway}
        table={moveRows.length ? {
          rowKey: (row) => row.move_bp,
          rows: moveRows,
          columns: [
            { key: 'move_bp', label: 'Move, bp', render: (row) => moveLabel(row.move_bp) },
            { key: 'size', label: 'Markets', align: 'right', render: (row) => formatNumber(row.size) },
            { key: 'sum', label: 'Agreed', align: 'right', render: (row) => formatNumber(row.sum) },
            { key: 'rate', label: 'Agreement', align: 'right', render: (row) => `${formatPercent(row.rate, { digits: 2 })} [${formatPercent(row.lo, { digits: 1 })}, ${formatPercent(row.hi, { digits: 1 })}]` },
          ],
        } : null}
        note={noiseText
          ? `The resolution source is a multi-exchange aggregate; its difference from Binance is modeled as noise s = ${noiseText} (TRAIN estimate), so a near-zero move at the end of the window becomes a coin flip.`
          : 'The resolution source is a multi-exchange aggregate, so a near-zero move at the end of the window becomes a coin flip.'}
      >
        <DotWhiskerChart
          name="Agreement"
          orientation="vertical"
          data={moveRows.map((row) => ({ label: moveLabel(row.move_bp), value: row.rate, lo: row.lo, hi: row.hi, n: row.size }))}
          valueFormat={(value) => formatPercent(value, { digits: 0 })}
          {...rateAxis(moveRows.map((row) => row.lo), 0.1)}
          reference={{ value: 1 }}
          categoryInterval="preserveStartEnd"
        />
      </ChartCard>
    </div>
  );
}
