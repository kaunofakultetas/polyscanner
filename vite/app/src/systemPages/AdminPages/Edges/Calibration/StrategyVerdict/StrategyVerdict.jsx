// -----------------------------------------------------------
//  [*] Calibration — StrategyVerdict
//
//  Can any of it be traded? The study's honest answer, from
//  its strategy tables:
//
//    strategy_cells       — the strict pre-registered scan:
//                           how many cells, how many passed
//    strategy_execution   — out-of-sample return per trade of
//                           each rule family by HOW the trade
//                           is filled (the registered price vs
//                           the asks really traded) × fee
//    strategy_equity_exec — the cumulative result of $1 per
//                           trade over the test period, per
//                           fill assumption
//    strategy_test        — each rule, train vs test
//
//  The execution matrix is the point: with the registered
//  fill the up/down "late favorite" rules look profitable; at
//  the ask actually traded within ~2 s the edge is gone after
//  a 1 % fee. Cells are tinted by what the 95 % CI says
//  (entirely above 0 green, entirely below red, else grey) —
//  with the sign in text, never color alone.
//
//  Split into (root component last):
//
//    FEES / EXECS    — the matrix axes
//    RULE_PATTERN    — the machine form of a rule
//    pct             — a return as a signed percent
//    ruleText        — a rule in words
//    ciTone          — CI → cell tint
//    ExecutionMatrix — exec × fee table
//    RulesTable      — train vs test per rule
//    StrategyVerdict — the section (default export)
//
//  Used by:
//    - Calibration
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import Panel from '@/components/Admin/Widget/Panel';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import LineChart from '@/components/Charts/LineChart/LineChart';
import DataTable from '@/components/DataTable/DataTable';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import useResultTable from '@/hooks/useResultTable';
import { EMPTY, formatNumber, formatPercent } from '@/utils/format';
import { EXEC_LABELS, FAMILY_LABELS, anchorLabel, scopeLabel } from '../../edgeLabels';


// Fee levels of the matrix columns (fraction of the stake)
const FEES = [0, 0.01, 0.02];

// Fill assumptions of the matrix rows, registered first
const EXECS = ['pre_vwap+h (registered)', 'prev_ask', 'next_ask'];

// A rule as the study writes it: "<group> <anchor> buy
// token<k> q∈[lo,hi)"
const RULE_PATTERN = /^(\S+) (\S+) buy token(\d) q∈\[([\d.]+),\s*([\d.]+)\)$/;







// -----------------------------------------------------------
// pct
// -----------------------------------------------------------
//
// A per-trade return (fraction) as a signed percentage with
// one decimal.
//
// Used by:
//   - ExecutionMatrix, RulesTable, StrategyVerdict (below)
// -----------------------------------------------------------

function pct(value) {
  return formatPercent(value, { digits: 1, signed: true });
}







// -----------------------------------------------------------
// ruleText
// -----------------------------------------------------------
//
// A rule in the study's machine form (RULE_PATTERN) told in
// words: the group's scope label, the anchor's short tag,
// then which outcome to buy within which price range, in
// whole cents; an unknown shape comes back unchanged.
//
// Used by:
//   - RulesTable (below)
// -----------------------------------------------------------

function ruleText(desc) {

  const match = RULE_PATTERN.exec(String(desc ?? '').trim());
  if (!match) return desc;

  const [, group, anchor, token, lo, hi] = match;
  const cents = (value) => String(Math.round(Number(value) * 100));
  return `${scopeLabel(group)} · ${anchorLabel(anchor, { short: true })} · buy outcome ${token} at ${cents(lo)}–${cents(hi)}¢`;
}







// -----------------------------------------------------------
// ciTone
// -----------------------------------------------------------
//
// The tint of a matrix cell: the CI entirely above zero is a
// (statistically) positive return, entirely below negative,
// straddling zero indistinguishable from nothing.
//
// Used by:
//   - ExecutionMatrix (below)
// -----------------------------------------------------------

function ciTone(row) {

  if (!row) return 'bg-gray-50 text-gray-400';
  if (row.lo > 0) return 'bg-good-soft text-good-ink';
  if (row.hi < 0) return 'bg-bad-soft text-bad-ink';
  return 'bg-gray-50 text-gray-700';
}







// -----------------------------------------------------------
// ExecutionMatrix
// -----------------------------------------------------------
//
// Rows: fill assumption; columns: fee 0 / 1 / 2 %; cells:
// mean return per trade out of sample with its CI and n.
//
// Used by:
//   - StrategyVerdict (below)
// -----------------------------------------------------------

function ExecutionMatrix({ rows }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-1.5 text-[13px]">
        <thead>
          <tr>
            <th className="text-left text-[12.5px] font-semibold text-gray-500 px-2">Execution</th>
            {FEES.map((fee) => (
              <th key={fee} className="text-center text-[12.5px] font-semibold text-gray-500 px-2">Fee {fee * 100}%</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {EXECS.map((exec) => (
            <tr key={exec}>
              <th scope="row" className="text-left font-medium text-gray-800 px-2 py-1 max-w-[220px]">{EXEC_LABELS[exec] ?? exec}</th>
              {FEES.map((fee) => {
                const row = rows.find((r) => r.exec === exec && r.fee === fee);
                return (
                  <td key={fee} className={`rounded-lg px-3 py-2 text-center tabular-nums ${ciTone(row)}`}>
                    {row ? (
                      <>
                        <div className="text-[15px] font-semibold">{pct(row.mean_r)}</div>
                        <div className="text-[11px] opacity-80">[{pct(row.lo)}, {pct(row.hi)}] · n {formatNumber(row.n)}</div>
                      </>
                    ) : EMPTY}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}







// -----------------------------------------------------------
// RulesTable
// -----------------------------------------------------------
//
// Every rule of the family: what it buys, its return in the
// selection (train) period and out of sample (test) — the
// decay from one to the other is the other half of the
// story.
//
// Used by:
//   - StrategyVerdict (below)
// -----------------------------------------------------------

function RulesTable({ rows }) {

  const rules = [...new Set(rows.map((row) => String(row.rule)))];
  const entries = rules.map((rule) => ({
    rule,
    train: rows.find((row) => String(row.rule) === rule && row.sample === 'train'),
    test: rows.find((row) => String(row.rule) === rule && row.sample === 'test'),
  }));

  const range = (row) => (row ? `${pct(row.mean_r)} [${pct(row.lo)}, ${pct(row.hi)}]` : EMPTY);

  return (
    <DataTable
      dense
      rows={entries}
      rowKey={(entry) => entry.rule}
      rowClassName={(entry) => (entry.rule === 'portfolio' ? 'font-semibold bg-gray-50' : '')}
      columns={[
        {
          key: 'rule',
          label: 'Rule',
          wrap: true,
          render: (entry) => {
            if (entry.rule === 'portfolio') return 'All together (portfolio)';
            const desc = entry.train?.desc ?? entry.test?.desc ?? entry.rule;
            return <span title={desc}>{ruleText(desc)}</span>;
          },
        },
        { key: 'train', label: 'Selection period', align: 'right', render: (entry) => range(entry.train) },
        { key: 'test', label: 'Test (out of sample)', align: 'right', render: (entry) => range(entry.test) },
        { key: 'n', label: 'Test trades', align: 'right', render: (entry) => formatNumber(entry.test?.n) },
      ]}
    />
  );
}







// -----------------------------------------------------------
// StrategyVerdict (default export)
// -----------------------------------------------------------
//
// `cells` is the page's strategy_cells table (it also feeds
// a headline tile).
//
// Used by:
//   - Calibration
// -----------------------------------------------------------

export default function StrategyVerdict({ cells }) {

  const execution = useResultTable('calibration', 'strategy_execution');
  const tests = useResultTable('calibration', 'strategy_test');
  const equity = useResultTable('calibration', 'strategy_equity_exec');

  const [family, setFamily] = useState('updown');
  const [fee, setFee] = useState(0.01);


  const scanned = cells.rows.filter((row) => row.family === 'main');
  const passed = scanned.filter((row) => String(row.keep) === 'True').length;

  const matrixRows = execution.rows.filter((row) => row.family === family && row.sample === 'test' && String(row.rule) === 'portfolio');
  const registered = matrixRows.find((row) => row.exec === EXECS[0] && row.fee === fee);
  const realFill = matrixRows.find((row) => row.exec === 'next_ask' && row.fee === fee);


  const curve = useMemo(() => {
    const days = new Map();
    for (const row of equity.rows) {
      if (row.family !== family || row.fee !== fee) continue;
      const day = String(row.day).slice(0, 10);
      const point = days.get(day) ?? { day };
      point[row.exec] = row.equity;
      days.set(day, point);
    }
    return [...days.values()].sort((a, b) => a.day.localeCompare(b.day));
  }, [equity.rows, family, fee]);


  // The verdict reads the real fill's CI the way the matrix
  // tints it: entirely above zero the edge survives the fee,
  // anything else is no edge
  const verdict = realFill?.lo > 0 ? 'the edge survives' : 'the edge is gone';
  const takeaway = registered && realFill
    ? `At the recorded price the portfolio shows ${pct(registered.mean_r)} per trade, but filled at the real ask (~2 s) it is left with ${pct(realFill.mean_r)} [${pct(realFill.lo)}, ${pct(realFill.hi)}] after a ${fee * 100}% fee — ${verdict}.`
    : null;

  const familyToggle = (
    <ToggleButtonGroup size="small" exclusive value={family} onChange={(event, next) => next && setFamily(next)} aria-label="Rule family">
      <ToggleButton value="updown" sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>Up/Down</ToggleButton>
      <ToggleButton value="main_relaxed" sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>Main markets</ToggleButton>
    </ToggleButtonGroup>
  );
  const feeToggle = (
    <ToggleButtonGroup size="small" exclusive value={fee} onChange={(event, next) => next !== null && setFee(next)} aria-label="Fee">
      {FEES.map((value) => <ToggleButton key={value} value={value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{value * 100}%</ToggleButton>)}
    </ToggleButtonGroup>
  );

  const loading = execution.loading || tests.loading || cells.loading;
  const error = execution.error || tests.error || cells.error;


  return (
    <Panel
      title="Can it be exploited?"
      subtitle="Pre-registered rules tested out of sample, with realistic execution costs"
      actions={familyToggle}
    >
      {error && <QueryError error={error} onRetry={() => { execution.refetch(); tests.refetch(); cells.refetch(); }} />}
      {loading && !error && <PageLoading minHeight={240} />}

      {!loading && !error && (
        <div className="flex flex-col gap-5">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="rounded-xl border border-gray-100 bg-gray-50/70 px-4 py-3">
              <div className="text-[12px] font-semibold text-gray-500">Strict test</div>
              <div className="mt-0.5 text-xl font-semibold text-gray-900 tabular-nums">{formatNumber(passed)} of {formatNumber(scanned.length)}</div>
              <div className="text-xs text-gray-500">rule cells cleared the pre-set bar</div>
            </div>
            <div className="rounded-xl border border-gray-100 bg-gray-50/70 px-4 py-3">
              <div className="text-[12px] font-semibold text-gray-500">Recorded price (fee {fee * 100}%)</div>
              <div className="mt-0.5 text-xl font-semibold text-gray-900 tabular-nums">{registered ? pct(registered.mean_r) : EMPTY}</div>
              <div className="text-xs text-gray-500">mean return per trade out of sample</div>
            </div>
            <div className="rounded-xl border border-gray-100 bg-gray-50/70 px-4 py-3">
              <div className="text-[12px] font-semibold text-gray-500">Real fill (fee {fee * 100}%)</div>
              <div className="mt-0.5 text-xl font-semibold text-gray-900 tabular-nums">{realFill ? pct(realFill.mean_r) : EMPTY}</div>
              <div className="text-xs text-gray-500">the ask actually traded within ~2 s of the signal</div>
            </div>
          </div>

          {takeaway && (
            <p className="m-0 border-l-[3px] border-primary/60 pl-2.5 text-[13px] leading-snug font-medium text-gray-800">{takeaway}</p>
          )}

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-5 items-start">
            <div className="min-w-0">
              <h3 className="m-0 mb-1 text-[13px] font-semibold text-gray-700">{FAMILY_LABELS[family]}: return per trade</h3>
              <p className="m-0 mb-2 text-xs text-gray-500">Portfolio, test period, 95% CI; green — CI above 0, red — below 0.</p>
              <ExecutionMatrix rows={matrixRows} />
            </div>

            <ChartCard
              title="Cumulative return"
              subtitle={`$1 per trade, fee ${fee * 100}% · test period`}
              actions={feeToggle}
              status={equity.loading ? 'loading' : equity.error ? 'error' : curve.length ? 'ready' : 'empty'}
              error={equity.error}
              onRetry={equity.refetch}
              height={280}
              className="shadow-none! border border-gray-100"
            >
              <LineChart
                data={curve}
                xKey="day"
                xFormat={(day) => String(day).slice(5)}
                series={EXECS.map((exec, index) => ({ key: exec, name: EXEC_LABELS[exec], colorIndex: index }))}
                yFormat={(value) => `${value < 0 ? '−' : ''}$${Math.abs(Number(value)).toFixed(0)}`}
                reference={{ y: 0 }}
              />
            </ChartCard>
          </div>

          <div>
            <h3 className="m-0 mb-2 text-[13px] font-semibold text-gray-700">Rules: selection vs test</h3>
            <RulesTable rows={tests.rows.filter((row) => row.family === family)} />
          </div>
        </div>
      )}
    </Panel>
  );
}
