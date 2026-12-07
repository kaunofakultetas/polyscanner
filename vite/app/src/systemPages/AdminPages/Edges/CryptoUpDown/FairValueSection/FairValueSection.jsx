// -----------------------------------------------------------
//  [*] CryptoUpDown — FairValueSection
//
//  Q1: is the up/down price a calibrated probability, and
//  does a Binance fair value (FV) know more? Three views of
//  the crypto_updown study:
//
//    q1_calibration     — the market's last trade and the
//                         fitted FV (fv_cal) per 5 % bin for the
//                         page's horizon × period: two series on
//                         the reliability diagram
//    q1_scores          — out-of-sample Δ log-loss of fv_cal vs
//                         the market per horizon (f = "all"),
//                         dots + CIs around 0 (below 0 = the FV
//                         forecasts better)
//    q1_residual_by_age — how far the outcome follows the FV
//                         gap, by the age of the last fill: even
//                         a ≤ 1 s old price leaves ~0.4× of the
//                         gap unpriced
//
//  q1_calibration and q1_scores come from the page root (its
//  tiles read them too); q1_blend and q1_residual_by_age are
//  fetched here:
//
//    q1_blend           — a logistic blend of market and FV fitted
//                         on TRAIN, Δ log-loss vs the market per
//                         horizon × window phase in TEST
//
//  Split into (root component last):
//
//    AGE_LABELS       — the last fill's age buckets as labels
//    PHASE_LABELS     — early / mid / late in words
//    CAL_VIEWS        — the calibration card's curve / gap views
//    fixed            — a figure with fixed decimals, or "—"
//    readScores       — the FV-vs-market takeaway
//    readCalibration  — the calibration takeaway
//    readAge          — the freshest-price takeaway
//    FairValueSection — the section (default export)
//
//  Used by:
//    - CryptoUpDown
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import CalibrationChart from '@/components/Charts/CalibrationChart/CalibrationChart';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import LineChart from '@/components/Charts/LineChart/LineChart';
import useResultTable from '@/hooks/useResultTable';
import { EMPTY, formatNumber, formatPercent, formatPp, isMissing } from '@/utils/format';
import { FORECASTERS, HORIZONS, formatLogLoss, horizonLabel } from '../../edgeLabels';
import { periodLabel, weightedGap } from '../cryptoStats';


// The age buckets of the last fill, as the table names them
const AGE_LABELS = {
  '(0.0, 1.0]': '0–1 s',
  '(1.0, 3.0]': '1–3 s',
  '(3.0, 6.0]': '3–6 s',
  '(6.0, 15.0]': '6–15 s',
  '(15.0, 30.0]': '15–30 s',
  '(30.0, 90.0]': '30–90 s',
  '(90.0, 360.0]': '1.5–6 min',
  '(360.0, 1000000000.0]': '> 6 min',
};

// The window phases of q1_blend (fbucket)
const PHASE_LABELS = { early: 'start', mid: 'middle', late: 'end' };

// The calibration card's two views: the reliability diagram
// and the per-bin gap (the two curves sit on top of each
// other on the diagram — the gap view pulls them apart)
const CAL_VIEWS = [
  { value: 'curve', label: 'Curve' },
  { value: 'gap', label: 'Gap' },
];







// -----------------------------------------------------------
// fixed
// -----------------------------------------------------------
//
// A figure of the study's tables with a fixed number of
// decimals and the true minus the page's other signed
// figures carry (none for one that rounds to zero) — or "—"
// for a cell the table leaves empty: the loader writes an
// infinite log-loss and a fit that failed (NaN) as empty
// cells, which bare toFixed would throw on.
//
// Used by:
//   - readAge (below) — the slope and its CI
//   - FairValueSection (below) — the log-loss and slope
//     columns, the blend weights, the by-age chart's values
// -----------------------------------------------------------

function fixed(value, digits) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);
  const body = Math.abs(amount).toFixed(digits);
  return amount < 0 && Number(body) !== 0 ? `−${body}` : body;
}







// -----------------------------------------------------------
// readScores
// -----------------------------------------------------------
//
// Which horizons the FV beats (CI entirely below 0), which
// are ties (CI straddles 0) and where the market is better
// (CI above 0), in one sentence closed by one full stop. The
// check for a sentence that already ends in one is idle now:
// it guarded hour and day labels that carried their own full
// stop, and no horizon label does any more.
//
// Used by:
//   - FairValueSection (below) — the scores takeaway
// -----------------------------------------------------------

function readScores(rows) {

  const better = rows.filter((row) => row.d_hi < 0).map((row) => horizonLabel(row.horizon));
  const ties = rows.filter((row) => row.d_lo <= 0 && row.d_hi >= 0).map((row) => horizonLabel(row.horizon));
  const worse = rows.filter((row) => row.d_lo > 0).map((row) => horizonLabel(row.horizon));

  const parts = [];
  if (better.length) parts.push(`the fair value beats the market: ${better.join(', ')}`);
  if (ties.length) parts.push(`ties: ${ties.join(', ')}`);
  if (worse.length) parts.push(`the market is better: ${worse.join(', ')}`);
  const sentence = parts.join('; ');
  return parts.length ? `${sentence}${sentence.endsWith('.') ? '' : '.'}`.replace(/^./, (c) => c.toUpperCase()) : null;
}







// -----------------------------------------------------------
// readCalibration
// -----------------------------------------------------------
//
// Both forecasters' weighted calibration error in one
// sentence; "on the diagonal" only when both stay within
// 1.5 pp — a fair value without bins has no error to read
// (it prints "—"), so it never counts as on the diagonal.
//
// Used by:
//   - FairValueSection (below) — the calibration takeaway
// -----------------------------------------------------------

function readCalibration(marketGap, fvGap) {

  const text = `Mean calibration error: market ${formatPp(marketGap)}, fair value ${formatPp(fvGap)}`;
  return fvGap !== null && Math.max(marketGap, fvGap) <= 0.015 ? `${text} — both almost on the diagonal.` : `${text}.`;
}







// -----------------------------------------------------------
// readAge
// -----------------------------------------------------------
//
// The youngest q1_residual_by_age bucket (last fill ≤ 1 s
// old) as a sentence: a slope whose CI stays above 0 means
// even the freshest price leaves part of the FV gap unpriced.
// The slope and its bounds go through fixed, as in the
// card's table view and chart.
//
// Used by:
//   - FairValueSection (below) — the by-age takeaway
// -----------------------------------------------------------

function readAge(row) {

  const estimate = `${fixed(row.slope, 2)}× [${fixed(row.lo, 2)}, ${fixed(row.hi, 2)}]`;
  if (row.lo > 0) return `Even when the last trade is ≤ 1 s old, the outcome follows ${estimate} of the fair-value gap — the market does not fully price it in.`;
  return `When the last trade is ≤ 1 s old, the slope ${estimate} is not significantly different from zero — the sample is too small or the fresh price prices the gap in.`;
}







// -----------------------------------------------------------
// FairValueSection (default export)
// -----------------------------------------------------------
//
// `filters` carries horizon and period from the page's
// filter row; `calibration` and `scores` are the root's
// q1_calibration and q1_scores tables (useResultTable
// objects).
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function FairValueSection({ filters, calibration, scores }) {

  const byAge = useResultTable('crypto_updown', 'q1_residual_by_age');
  const blend = useResultTable('crypto_updown', 'q1_blend');
  const [calView, setCalView] = useState('curve');


  const bins = useMemo(() => {
    const rows = calibration.rows.filter((row) => row.horizon === filters.horizon && row.period === filters.period);
    const of = (forecaster) => rows.filter((row) => row.forecaster === forecaster).sort((a, b) => a.bin - b.bin);
    return { market: of('p_mkt'), fv: of('fv_cal') };
  }, [calibration.rows, filters]);

  // Per 5 % bin: realized − priced for both forecasters
  const gaps = bins.market.map((row) => {
    const fv = bins.fv.find((other) => other.bin === row.bin);
    return { bin: row.bin, p: (row.bin * 5 + 2.5) / 100, market: row.mean_y - row.mean_p, fv: fv ? fv.mean_y - fv.mean_p : null };
  });

  const scoreRows = HORIZONS
    .map((h) => scores.rows.find((row) => row.horizon === h.value && row.period === filters.period && String(row.f) === 'all' && row.forecaster === 'fv_cal'))
    .filter(Boolean);

  const ageRows = byAge.rows.filter((row) => row.horizon === filters.horizon && row.period === filters.period);

  const blendRows = HORIZONS.flatMap((h) => ['early', 'mid', 'late']
    .map((phase) => blend.rows.find((row) => row.horizon === h.value && row.fbucket === phase))
    .filter(Boolean)
    .map((row) => ({ ...row, label: `${horizonLabel(row.horizon)} · ${PHASE_LABELS[row.fbucket] ?? row.fbucket}` })));
  const blendBetter = blendRows.filter((row) => row.d_hi < 0).length;


  const marketGap = weightedGap(bins.market);
  const fvGap = weightedGap(bins.fv);
  const statusOf = (table, rows) => (table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty');
  const firstAge = ageRows[0];


  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
        <ChartCard
          title="Calibration: market vs fair value"
          subtitle={`${horizonLabel(filters.horizon)} · ${periodLabel(filters.period)} · 5% price bins${calView === 'gap' ? ' · realized frequency − forecast, pp' : ''}`}
          actions={(
            <ToggleButtonGroup size="small" exclusive value={calView} onChange={(event, next) => next && setCalView(next)} aria-label="View">
              {CAL_VIEWS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
            </ToggleButtonGroup>
          )}
          status={statusOf(calibration, bins.market)}
          height={360}
          error={calibration.error}
          onRetry={calibration.refetch}
          emptyTitle="No data for this selection"
          emptyText="5 min markets have no TRAIN period — choose TEST."
          takeaway={marketGap !== null ? readCalibration(marketGap, fvGap) : null}
          table={bins.market.length ? {
            rowKey: (row) => row.bin,
            rows: gaps.map((gap) => ({ ...gap, ...bins.market.find((row) => row.bin === gap.bin) })),
            columns: [
              { key: 'bin', label: 'Bin', render: (row) => `${row.bin * 5}–${row.bin * 5 + 5}%` },
              { key: 'n', label: 'n', align: 'right', render: (row) => formatNumber(row.n) },
              { key: 'mean_p', label: 'Mean price', align: 'right', render: (row) => formatPercent(row.mean_p) },
              { key: 'mean_y', label: 'Realized "Up" frequency', align: 'right', render: (row) => formatPercent(row.mean_y) },
              { key: 'market', label: 'Market gap', align: 'right', render: (row) => formatPp(row.market, { signed: true }) },
              { key: 'fv', label: 'FV gap', align: 'right', render: (row) => formatPp(row.fv, { signed: true }) },
            ],
          } : null}
          note={calView === 'curve' ? 'Diagonal — perfect calibration; dot size — sample size.' : 'Positive — "Up" wins more often than forecast; 0 — perfect calibration.'}
        >
          {calView === 'curve' ? (
            <CalibrationChart
              series={[
                { name: FORECASTERS.p_mkt, points: bins.market.map((row) => ({ p: row.mean_p, y: row.mean_y, n: row.n })) },
                { name: FORECASTERS.fv_cal, points: bins.fv.map((row) => ({ p: row.mean_p, y: row.mean_y, n: row.n })) },
              ]}
              xLabel='Forecast (probability of "Up")'
              yLabel='Realized "Up" frequency'
            />
          ) : (
            <LineChart
              data={gaps}
              xKey="p"
              xType="number"
              xDomain={[0, 1]}
              xFormat={(value) => formatPercent(value, { digits: 0 })}
              series={[
                { key: 'market', name: FORECASTERS.p_mkt, colorIndex: 0 },
                { key: 'fv', name: FORECASTERS.fv_cal, colorIndex: 1 },
              ]}
              yFormat={(value) => formatPp(value, { signed: true })}
              reference={{ y: 0 }}
              curve="linear"
              dots
            />
          )}
        </ChartCard>

        <ChartCard
          title="Does the fair value beat the market?"
          subtitle={`Δ log-loss: fair value − market · ${filters.period === 'test' ? 'TEST (out of sample)' : 'TRAIN'} · lower is better`}
          status={statusOf(scores, scoreRows)}
          height={Math.max(200, scoreRows.length * 40 + 40)}
          error={scores.error}
          onRetry={scores.refetch}
          takeaway={scoreRows.length ? readScores(scoreRows) : null}
          table={scoreRows.length ? {
            rowKey: (row) => row.horizon,
            rows: scoreRows,
            columns: [
              { key: 'horizon', label: 'Horizon', render: (row) => horizonLabel(row.horizon) },
              { key: 'n', label: 'n', align: 'right', render: (row) => formatNumber(row.n) },
              { key: 'logloss', label: 'Log-loss (FV)', align: 'right', render: (row) => fixed(row.logloss, 4) },
              { key: 'd', label: 'Δ vs market', align: 'right', render: (row) => `${formatLogLoss(row.d_logloss_vs_mkt)} [${formatLogLoss(row.d_lo)}, ${formatLogLoss(row.d_hi)}]` },
            ],
          } : null}
          note="Fair value — a diffusion model of the Binance price, Φ(r / √(k²σ²t + s²)), with k and the tail floor fitted on TRAIN; 95% CI."
        >
          <DotWhiskerChart
            name="Δ log-loss"
            data={scoreRows.map((row) => ({ label: horizonLabel(row.horizon), value: row.d_logloss_vs_mkt, lo: row.d_lo, hi: row.d_hi, n: row.n }))}
            valueFormat={formatLogLoss}
            reference={{ value: 0 }}
            labelWidth={70}
          />
        </ChartCard>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
        <ChartCard
          title="How much even the freshest price leaves unpriced"
          subtitle={`How far the outcome follows the FV gap, by the age of the last trade · ${horizonLabel(filters.horizon)} · ${periodLabel(filters.period)}`}
          status={statusOf(byAge, ageRows)}
          height={280}
          error={byAge.error}
          onRetry={byAge.refetch}
          emptyTitle="No data for this selection"
          emptyText="5 min markets have no TRAIN period — choose TEST."
          takeaway={firstAge ? readAge(firstAge) : null}
          table={ageRows.length ? {
            rowKey: (row) => row.age_s,
            rows: ageRows,
            columns: [
              { key: 'age_s', label: 'Trade age', render: (row) => AGE_LABELS[row.age_s] ?? row.age_s },
              { key: 'n', label: 'n', align: 'right', render: (row) => formatNumber(row.n) },
              { key: 'mean_abs_gap', label: 'Mean |gap|', align: 'right', render: (row) => formatPp(row.mean_abs_gap) },
              { key: 'slope', label: 'Slope', align: 'right', render: (row) => `${fixed(row.slope, 2)} [${fixed(row.lo, 2)}, ${fixed(row.hi, 2)}]` },
            ],
          } : null}
          note="0 — the market has already priced the gap in; 1 — the outcome follows the fair value, not the price. 95% CI."
        >
          <DotWhiskerChart
            name="Slope"
            orientation="vertical"
            data={ageRows.map((row) => ({ label: AGE_LABELS[row.age_s] ?? row.age_s, value: row.slope, lo: row.lo, hi: row.hi, n: row.n }))}
            valueFormat={(value) => fixed(value, 2)}
            reference={{ value: 0 }}
            categoryInterval="preserveStartEnd"
          />
        </ChartCard>

        <ChartCard
          title="Blend of market and fair value"
          subtitle="Δ log-loss: blend fitted on TRAIN − market · TEST · by window phase"
          status={statusOf(blend, blendRows)}
          height={Math.max(220, blendRows.length * 26 + 44)}
          error={blend.error}
          onRetry={blend.refetch}
          takeaway={blendRows.length ? `The blend beats the market in ${blendBetter} of ${blendRows.length} horizon × phase ${blendRows.length === 1 ? 'cell' : 'cells'} (CI below 0)${blendBetter ? ' — the fair value adds information the price does not have' : ''}.` : null}
          table={blendRows.length ? {
            rowKey: (row) => row.label,
            rows: blendRows,
            columns: [
              { key: 'label', label: 'Horizon · phase' },
              { key: 'n_test', label: 'n (TEST)', align: 'right', render: (row) => formatNumber(row.n_test) },
              { key: 'b_mkt', label: 'Market weight', align: 'right', render: (row) => fixed(row.b_mkt, 2) },
              { key: 'b_fv', label: 'FV weight', align: 'right', render: (row) => fixed(row.b_fv, 2) },
              { key: 'd', label: 'Δ vs market', align: 'right', render: (row) => `${formatLogLoss(row.d_blend_vs_mkt)} [${formatLogLoss(row.d_lo)}, ${formatLogLoss(row.d_hi)}]` },
            ],
          } : null}
          note="Blend — a logistic combination of market and fair value, its coefficients (weights) fitted on TRAIN; 5 min markets have no TRAIN period. 95% CI."
        >
          <DotWhiskerChart
            name="Δ log-loss"
            data={blendRows.map((row) => ({ label: row.label, value: row.d_blend_vs_mkt, lo: row.d_lo, hi: row.d_hi, n: row.n_test }))}
            valueFormat={formatLogLoss}
            reference={{ value: 0 }}
            labelWidth={130}
          />
        </ChartCard>
      </div>
    </div>
  );
}
