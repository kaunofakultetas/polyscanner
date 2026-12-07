// -----------------------------------------------------------
//  [*] Signals — BacktestSection
//
//  Can the flow be traded? The study's out-of-sample backtest
//  (TEST), run honestly: the trigger uses only information
//  before t, execution is the realized side VWAP of the next
//  hour (R) or the last print ± 1c (U), the fee on top, one
//  ¼-Kelly bet per market held to resolution, only markets
//  whose last fill is ≤ 5 min old, thresholds chosen on VALID.
//
//    backtest_summary — ROI with CI per rule for the family and
//                       fee: in R every rule loses, the skilled-
//                       flow rule included; random entry loses
//                       most (cheap contracts are overpriced)
//    backtest_equity  — the cumulative PnL of three rules
//
//  The first runs (backtest_*_naive) compared the forecast
//  with the NEXT hour's price — future information — and are
//  shown only as the documented mistake they were (the
//  Alert), never as results.
//
//  Split into (root component last):
//
//    FEES            — the fee levels tested
//    EQUITY_RULES    — the rules drawn on the equity chart
//    pct             — a ROI as a signed percent
//    cents           — a per-share edge as signed cents
//    readBacktest    — the ROI takeaway
//    BacktestSection — the section (default export)
//
//  Used by:
//    - Signals
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { Alert, ToggleButton, ToggleButtonGroup } from '@mui/material';
import ErrorOutlineRoundedIcon from '@mui/icons-material/ErrorOutlineRounded';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import LineChart from '@/components/Charts/LineChart/LineChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent, formatSignedUsd, formatUsd } from '@/utils/format';
import { famLabel, strategyLabel } from '../signalsLabels';


// The fee levels the backtest was run at (share of notional)
const FEES = [0, 0.01, 0.02, 0.03];

// The equity chart: the skilled-flow rule, the recalibrated-
// price rule and one random benchmark (entity-fixed colors)
const EQUITY_RULES = [
  { strategy: 'flow:fl_top_24h', colorIndex: 0, short: 'skilled-flow rule' },
  { strategy: 'model:recal', colorIndex: 1, short: 'recalibrated-price rule' },
  { strategy: 'flow:bench_token1', colorIndex: 2, short: 'random entry' },
];







// -----------------------------------------------------------
// pct
// -----------------------------------------------------------
//
// A ROI as a signed percent, one decimal.
//
// Used by:
//   - readBacktest, BacktestSection (below)
// -----------------------------------------------------------

function pct(value) {
  return formatPercent(value, { digits: 1, signed: true });
}







// -----------------------------------------------------------
// cents
// -----------------------------------------------------------
//
// A per-share edge in dollars (edge_share) as signed cents
// with one decimal and the true minus; "—" for a missing
// value.
//
// Used by:
//   - BacktestSection (below) — the table
// -----------------------------------------------------------

function cents(value) {

  if (value === null || value === undefined) return '—';
  const sign = value > 0 ? '+' : value < 0 ? '−' : '';
  return `${sign}${Math.abs(value * 100).toFixed(1)}¢`;
}







// -----------------------------------------------------------
// readBacktest
// -----------------------------------------------------------
//
// How many rules reliably lose (CI below 0), how many are
// not significant, and whether any reliably wins — with the
// best rule and the benchmarks' range.
//
// Used by:
//   - BacktestSection (below)
// -----------------------------------------------------------

function readBacktest(rows) {

  if (!rows.length) return null;
  const losing = rows.filter((row) => row.roi_hi < 0).length;
  const winning = rows.filter((row) => row.roi_lo > 0);
  const best = rows[0];
  const bench = rows.filter((row) => row.strategy.startsWith('flow:bench'));
  const benchText = bench.length ? `; random entry returns ${bench.map((row) => pct(row.roi)).join(' / ')}` : '';
  const byCount = (count, singular, plural) => (count === 1 ? singular : plural);

  const bestText = `the best, "${best.label}", returns ${pct(best.roi)} [${pct(best.roi_lo)}, ${pct(best.roi_hi)}]`;
  if (winning.length) return `${winning.length} of ${rows.length} rules ${byCount(winning.length, 'has its', 'have their')} CI above 0; ${bestText}${benchText}.`;
  if (losing === rows.length) return `All ${rows.length} rules reliably lose; ${bestText}${benchText}.`;
  const rest = rows.length - losing;
  return `No rule reliably makes money: ${losing} ${byCount(losing, 'loses', 'lose')}, ${rest} ${byCount(rest, 'is', 'are')} not significant (${bestText})${benchText}.`;
}







// -----------------------------------------------------------
// BacktestSection (default export)
// -----------------------------------------------------------
//
// `filters` carries fam and split: R or U (T is descriptive
// only — it falls back to R, the subtitle says so); the
// backtest is TEST only. `summary` is the root's
// backtest_summary table.
//
// Used by:
//   - Signals
// -----------------------------------------------------------

export default function BacktestSection({ filters, summary }) {

  const equity = useResultTable('signals', 'backtest_equity');
  const [fee, setFee] = useState(0.01);
  const fam = filters.fam === 'U' ? 'U' : 'R';
  const famText = filters.fam === 'T' ? `${famLabel('R')} (T is not tradable)` : famLabel(fam);


  const rows = summary.rows
    .filter((row) => row.fam === fam && Number(row.fee) === fee)
    .map((row) => ({ ...row, label: strategyLabel(row.strategy, row.param) }))
    .sort((a, b) => b.roi - a.roi);

  const lines = useMemo(() => {
    const byDate = new Map();
    for (const row of equity.rows) {
      if (row.fam !== fam || !EQUITY_RULES.some((rule) => rule.strategy === row.strategy)) continue;
      const point = byDate.get(row.date) ?? { date: row.date };
      point[row.strategy] = row.cum_pnl;
      byDate.set(row.date, point);
    }
    return [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
  }, [equity.rows, fam]);

  // An equity line's rule parameter comes from the summary
  // table — missing while that table loads or once it failed,
  // which strategyLabel writes as "—" in the line's name
  const labelOf = (strategy) => summary.rows.find((row) => row.fam === fam && row.strategy === strategy)?.param;
  const last = lines[lines.length - 1];
  const finalOf = (strategy) => [...lines].reverse().find((row) => row[strategy] !== undefined)?.[strategy];

  const statusOf = (table, list) => (table.loading ? 'loading' : table.error ? 'error' : list.length ? 'ready' : 'empty');


  return (
    <div className="flex flex-col gap-4">
      <Alert severity="info" icon={<ErrorOutlineRoundedIcon />} sx={{ borderRadius: '12px' }}>
        <b>A documented mistake.</b> The first runs (the <code>backtest_*_naive</code> tables) compared the forecast with
        the next hour's price — future information: they picked markets whose price later fell, and showed −60…−80% in
        both the VALID and the TEST period. Those results are discarded and not shown here; below is the corrected test.
      </Alert>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <ChartCard
          className="xl:col-span-7"
          title="Return after costs by trading rule"
          subtitle={`ROI with 95% CI · ${famText} · TEST · ${formatPercent(fee, { digits: 0 })} fee`}
          actions={(
            <ToggleButtonGroup size="small" exclusive value={fee} onChange={(event, next) => next !== null && setFee(next)} aria-label="Fee">
              {FEES.map((value) => <ToggleButton key={value} value={value} sx={{ px: 1.1, py: 0.4, fontSize: 12.5 }}>{formatPercent(value, { digits: 0 })}</ToggleButton>)}
            </ToggleButtonGroup>
          )}
          status={statusOf(summary, rows)}
          height={Math.max(240, rows.length * 32 + 44)}
          error={summary.error}
          onRetry={summary.refetch}
          takeaway={readBacktest(rows)}
          table={rows.length ? {
            rowKey: (row) => row.strategy,
            rows,
            columns: [
              { key: 'label', label: 'Rule', wrap: true },
              { key: 'bets', label: 'Bets', align: 'right', render: (row) => formatNumber(row.bets) },
              { key: 'staked', label: 'Staked', align: 'right', render: (row) => formatUsd(row.staked) },
              { key: 'pnl', label: 'PnL', align: 'right', render: (row) => formatSignedUsd(row.pnl) },
              { key: 'roi', label: 'ROI', align: 'right', render: (row) => `${pct(row.roi)} [${pct(row.roi_lo)}, ${pct(row.roi_hi)}]` },
              { key: 'edge_share', label: 'Edge per share', align: 'right', render: (row) => cents(row.edge_share) },
              { key: 'max_dd', label: 'Max drawdown', align: 'right', render: (row) => formatUsd(row.max_dd) },
            ],
          } : null}
          note="Cheap contracts are overpriced (the favorite–longshot bias), so with equal stakes the dollar return is especially negative; the edge per share weighs every bet equally."
        >
          <DotWhiskerChart
            name="ROI"
            data={rows.map((row) => ({ label: row.label, value: row.roi, lo: row.roi_lo, hi: row.roi_hi, n: row.bets }))}
            valueFormat={(value) => formatPercent(value, { digits: 0, signed: true })}
            reference={{ value: 0 }}
            domain={[-1, 'auto']}
            labelWidth={260}
          />
        </ChartCard>

        <ChartCard
          className="xl:col-span-5"
          title="Cumulative PnL"
          subtitle={`$100k bankroll, ¼ Kelly · ${famText} · TEST · 1% fee`}
          status={statusOf(equity, lines)}
          height={Math.max(240, rows.length * 32 + 44)}
          error={equity.error}
          onRetry={equity.refetch}
          takeaway={last ? `By ${last.date}: ${EQUITY_RULES.map((rule) => `${rule.short} ${formatSignedUsd(finalOf(rule.strategy))}`).join(', ')}.` : null}
          table={lines.length ? {
            rowKey: (row) => row.date,
            rows: lines,
            columns: [
              { key: 'date', label: 'Day' },
              ...EQUITY_RULES.map((rule) => ({ key: rule.strategy, label: strategyLabel(rule.strategy, labelOf(rule.strategy)), align: 'right', render: (row) => formatSignedUsd(row[rule.strategy]) })),
            ],
          } : null}
        >
          <LineChart
            data={lines}
            xKey="date"
            series={EQUITY_RULES.map((rule) => ({ key: rule.strategy, name: strategyLabel(rule.strategy, labelOf(rule.strategy)), colorIndex: rule.colorIndex }))}
            yFormat={(value) => (value ? formatSignedUsd(value) : '$0')}
            reference={{ y: 0 }}
            curve="linear"
          />
        </ChartCard>
      </div>
    </div>
  );
}
