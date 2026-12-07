// -----------------------------------------------------------
//  [*] CryptoUpDown — IdentifySection
//
//  "How the markets are identified" — the methods behind
//  the page's chain-only markets (study updown_identify):
//  up/down markets discovered on chain carry no question
//  text, so their asset and window are read from WHO created
//  them and WHEN:
//
//    - every (asset, horizon) series is prepared by one
//      dedicated ERC-4337 account, which also resolves it —
//      the creating account names the series (identify_
//      registry: asset + horizon 100 % held out)
//    - markets are prepared a fixed ~23.9 h before their
//      window opens (creation_lead), so the block timestamp
//      gives the window; only catch-up bursts after creation
//      outages are ambiguous (flagged), and they settle once
//      trading starts
//    - the accounts rotate (census_daily: the April registry
//      recognises 0 % of today's markets), so a learning job
//      labels new accounts by matching their resolved outcomes
//      against Binance (outcome_declare: within hours)
//
//  Two cards — the census of creators (how the registry went
//  stale) and the methods table (when each answers, how
//  exactly; time_to_identify, identify_registry,
//  outcome_declare) — and the study's own report, closed.
//
//  Split into (root component last):
//
//    METHOD_HORIZONS  — the horizons of chain-only markets
//    METHOD_LABELS    — the identification methods in words
//    whenText         — seconds from the window start as text
//    MethodCell       — one method × horizon cell
//    readCensus       — the census takeaway
//    IdentifySection  — the section (default export)
//
//  Used by:
//    - CryptoUpDown — only once the study is published
// -----------------------------------------------------------

import { useMemo } from 'react';

import Panel from '@/components/Admin/Widget/Panel';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import LineChart from '@/components/Charts/LineChart/LineChart';
import DataTable from '@/components/DataTable/DataTable';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import useResultTable from '@/hooks/useResultTable';
import { EMPTY, formatNumber, formatPercent } from '@/utils/format';
import StudyReport from '../../StudyReport/StudyReport';
import { horizonLabel } from '../../edgeLabels';


// The horizons of the study's time-to-identify table — the
// chain-only series it measured (the resolver's hourly and
// daily series started after it, on 2026-10-19)
const METHOD_HORIZONS = ['5m', '15m', '4h'];

// The methods of time_to_identify, in the order they answer
const METHOD_LABELS = {
  registry: 'Creator account (registry)',
  slot_elimination: 'Slot elimination',
  outcome_match: 'Outcome match (new account)',
  comovement: 'Price correlation with Binance',
};







// -----------------------------------------------------------
// whenText
// -----------------------------------------------------------
//
// Seconds relative to the window start as text: days from
// two days up and hours from one hour (one decimal each),
// whole minutes from two minutes, else whole seconds — then
// "before the window" before the start, or a leading "+" and
// "from the window start" after it; EMPTY when unknown.
//
// Used by:
//   - IdentifySection (below) — the methods table
// -----------------------------------------------------------

function whenText(seconds) {

  if (seconds === null || seconds === undefined) return EMPTY;
  const abs = Math.abs(seconds);
  const text = abs >= 86400 * 2 ? `${(abs / 86400).toFixed(1)} d` : abs >= 3600 ? `${(abs / 3600).toFixed(1)} h` : abs >= 120 ? `${Math.round(abs / 60)} min` : `${Math.round(abs)} s`;
  return seconds < 0 ? `${text} before the window` : `+${text} from the window start`;
}







// -----------------------------------------------------------
// MethodCell
// -----------------------------------------------------------
//
// When a method answers for one horizon, over how exact it
// is: series (asset + horizon) and, where measured, the
// exact window.
//
// Used by:
//   - IdentifySection (below) — the methods table
// -----------------------------------------------------------

function MethodCell({ row }) {

  if (!row) return <span className="text-gray-400">{EMPTY}</span>;
  const exact = row.accuracy_exact === null || row.accuracy_exact === undefined ? '' : ` · window ${formatPercent(row.accuracy_exact, { digits: 2 })}`;
  return (
    <span className="flex flex-col leading-tight">
      <span className="text-gray-800">{whenText(row.seconds_from_start_median)}</span>
      <span className="text-[11px] text-gray-500">series {formatPercent(row.accuracy_series, { digits: 1 })}{exact}</span>
    </span>
  );
}







// -----------------------------------------------------------
// readCensus
// -----------------------------------------------------------
//
// When the April registry stopped covering the creators and
// what it covers now, in one sentence.
//
// Used by:
//   - IdentifySection (below)
// -----------------------------------------------------------

function readCensus(rows) {

  if (!rows.length) return null;
  const first = rows[0];
  const drop = rows.find((row) => row.known_markets < row.markets);
  const last = rows[rows.length - 1];
  const lead = `On ${first.slot_utc.slice(0, 10)} all markets were created by ${formatNumber(first.accounts)} accounts of the April registry`;
  if (!drop) return `${lead}; the registry still recognizes every market.`;
  return `${lead}; new accounts appeared from ${drop.slot_utc.slice(0, 10)}, and the registry now recognizes ${formatNumber(last.known_markets)} of the ${formatNumber(last.markets)} markets in the latest creation slot — a learning job relabels the new accounts.`;
}







// -----------------------------------------------------------
// IdentifySection (default export)
// -----------------------------------------------------------
//
// `doc` = the updown_identify study document (its report
// closes the section).
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function IdentifySection({ doc }) {

  const census = useResultTable('updown_identify', 'census_daily');
  const registry = useResultTable('updown_identify', 'identify_registry');
  const timing = useResultTable('updown_identify', 'time_to_identify');
  const lead = useResultTable('updown_identify', 'creation_lead');


  // A census row without its slot as text (a broken table) has
  // no place on the timeline — it is left out instead of
  // taking the page down
  const slots = useMemo(() => census.rows
    .filter((row) => typeof row.slot_utc === 'string')
    .sort((a, b) => a.slot_utc.localeCompare(b.slot_utc))
    .map((row) => ({ ...row, day: row.slot_utc.slice(0, 10) })), [census.rows]);

  const pooled = registry.rows.find((row) => row.horizon === 'all' && row.asset === 'all');
  const leads = lead.rows.filter((row) => row.period === 'test');
  const medianLead = leads.length ? leads.reduce((sum, row) => sum + row.p50 * row.n, 0) / leads.reduce((sum, row) => sum + row.n, 0) : null;

  // One row per method, one cell per horizon; co-movement
  // keeps its best point (the end of the window)
  const methodRows = Object.keys(METHOD_LABELS).map((method) => {
    const cells = {};
    for (const horizon of METHOD_HORIZONS) {
      const rows = timing.rows.filter((row) => row.method === method && row.horizon === horizon);
      cells[horizon] = rows.sort((a, b) => b.seconds_from_start_median - a.seconds_from_start_median)[0];
    }
    return { method, label: METHOD_LABELS[method], cells };
  }).filter((row) => Object.values(row.cells).some(Boolean));

  const loading = registry.loading || timing.loading;
  const error = registry.error || timing.error;


  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        <ChartCard
          className="xl:col-span-6"
          title="The creator accounts rotate"
          subtitle="Markets per creation slot (00:00 and 12:00 UTC) and how many of them the April registry recognizes"
          status={census.loading ? 'loading' : census.error ? 'error' : slots.length ? 'ready' : 'empty'}
          height={300}
          error={census.error}
          onRetry={census.refetch}
          takeaway={readCensus(slots)}
          table={slots.length ? {
            rowKey: (row) => row.slot_utc,
            rows: slots,
            columns: [
              { key: 'slot_utc', label: 'Creation slot (UTC)' },
              { key: 'markets', label: 'Markets', align: 'right', render: (row) => formatNumber(row.markets) },
              { key: 'accounts', label: 'Accounts', align: 'right', render: (row) => formatNumber(row.accounts) },
              { key: 'known_markets', label: 'Recognized by the registry', align: 'right', render: (row) => formatNumber(row.known_markets) },
            ],
          } : null}
          note="The April registry — 21 accounts (7 assets × 3 horizons), learned from the catalog; since August new generations and an 8th asset, ZEC, have appeared."
        >
          <LineChart
            data={slots}
            xKey="day"
            series={[
              { key: 'markets', name: 'Markets in the creation slot', colorIndex: 0 },
              { key: 'known_markets', name: 'Recognized by the April registry', colorIndex: 1 },
            ]}
            yFormat={(value) => formatNumber(value)}
            curve="linear"
          />
        </ChartCard>

        <Panel
          className="xl:col-span-6"
          title="Methods: when and how exactly"
          subtitle="When the answer is known after the market is created, and how accurate it is (TEST, out of sample)"
          flush
        >
          {loading && <PageLoading minHeight={200} />}
          {!loading && error && <QueryError error={error} onRetry={() => { registry.refetch(); timing.refetch(); }} sx={{ m: 2 }} />}
          {!loading && !error && (
            <>
              {pooled && (
                <p className="m-0 px-4 sm:px-5 pb-3 text-[13px] leading-relaxed text-gray-700">
                  The creator account gives the asset and horizon in <b>{formatPercent(pooled.series_accuracy, { digits: 2 })}</b> of cases
                  ({formatNumber(pooled.series_ok)} of {formatNumber(pooled.n)}); the exact window in {formatPercent(pooled.exact_accuracy, { digits: 2 })}
                  {' '}[{formatPercent(pooled.exact_lo, { digits: 2 })}, {formatPercent(pooled.exact_hi, { digits: 2 })}], and for unflagged markets {formatPercent(pooled.exact_accuracy_unflagged, { digits: 2 })}.
                  {medianLead !== null && <> A market is created ~{(medianLead / 3600).toFixed(1)} h before its window starts, so the answer is known in advance and without any Binance data.</>}
                </p>
              )}
              <DataTable
                dense
                caption="Identification methods"
                rows={methodRows}
                rowKey={(row) => row.method}
                columns={[
                  { key: 'label', label: 'Method', wrap: true, width: '28%' },
                  ...METHOD_HORIZONS.map((horizon) => ({ key: horizon, label: horizonLabel(horizon), wrap: true, render: (row) => <MethodCell row={row.cells[horizon]} /> })),
                ]}
              />
              <p className="m-0 px-4 sm:px-5 py-3 text-xs text-gray-500">
                Price correlation — the best of 90 variants tried on TRAIN, at the end of the window; it is too weak, so a
                market&apos;s asset is never guessed from prices.
              </p>
            </>
          )}
        </Panel>
      </div>

      {doc && <StudyReport doc={doc} anchor="methods-report" title="Methods report" summaryOpen={false} />}
    </div>
  );
}
