// -----------------------------------------------------------
//  [*] Overview — PipelineTiles
//
//  The six health tiles at the top of the dashboard, all
//  read from one /django/api/health document:
//
//    Fills stream         — the fills live tail: age of its
//                           last step, next block, rows
//    Market discovery     — the discovery live tail, same
//    Data freshness       — age of the newest chain fill
//    Reconciliation       — the newest reconciliation run
//    Analytics aggregates — ready, or still bootstrapping
//                           (a dash when the document does
//                           not say)
//    Database             — reachable + round-trip latency
//
//  Each tile's status chip uses the shared thresholds
//  (utils/health.js), so it always agrees with the top-bar
//  dot and the system page. Every tile links to /system,
//  where the matching control lives.
//
//  Used by:
//    - Overview — the first row of the dashboard
// -----------------------------------------------------------


import StatTile from '@/components/Admin/Widget/StatTile';
import { EMPTY, formatNumber } from '@/utils/format';
import { formatAgo, formatDateTime, formatRelative } from '@/utils/timestamps';
import { freshnessState, liveTailState } from '@/utils/health';







// -----------------------------------------------------------
// LiveTailTile
// -----------------------------------------------------------
//
// One stream's live tail: the age of its last step as the
// value, the next block and rows written as context, the
// last error (if any) in the chip's tooltip.
//
// Used by:
//   - PipelineTiles (below) — fills and discovery
// -----------------------------------------------------------

function LiveTailTile({ label, stream, loading }) {

  const live = stream?.live ?? null;
  const enabled = stream?.enabled ?? true;
  const state = liveTailState(live, { enabled });

  const sub = live
    ? `Block #${formatNumber(live.next_block)} · ${formatNumber(live.rows_written, { compact: true })} rows since start`
    : 'No live tail';

  return (
    <StatTile
      label={label}
      value={enabled && live ? formatAgo(live.seconds_since_update) : EMPTY}
      sub={enabled ? sub : 'Switched off in the configuration (DISCOVERY_ENABLED)'}
      status={state}
      title={live ? `Last step ${formatDateTime(live.updated_at, { seconds: true })}` : undefined}
      to="/system"
      loading={loading}
    />
  );
}







// -----------------------------------------------------------
// ReconciliationTile
// -----------------------------------------------------------
//
// The newest reconciliation run: its verdict, when it ran
// and how much it compared; red with the counts when events
// were missing or extra.
//
// Used by:
//   - PipelineTiles (below)
// -----------------------------------------------------------

function ReconciliationTile({ check, loading }) {

  if (!check) {
    return (
      <StatTile
        label="Reconciliation"
        value={EMPTY}
        sub="No reconciliation has run yet"
        status={{ tone: 'neutral', label: 'None' }}
        to="/system"
        loading={loading}
      />
    );
  }

  const status = check.ok
    ? { tone: 'good', label: 'Matches' }
    : { tone: 'bad', label: `${formatNumber(check.missing)} missing · ${formatNumber(check.extra)} extra` };

  return (
    <StatTile
      label="Reconciliation"
      value={formatRelative(check.checked_at)}
      sub={`${formatNumber(check.windows)} windows · ${formatNumber(check.events_chain)} events on chain`}
      status={status}
      title={formatDateTime(check.checked_at)}
      to="/system"
      loading={loading}
    />
  );
}







// -----------------------------------------------------------
// PipelineTiles (default export)
// -----------------------------------------------------------
//
// `health` is the /health document (null while loading, or
// the 503 "down" document — it has no streams and no
// aggregates field then, and the tiles show "—" without
// claiming anything it does not report).
//
// Used by:
//   - Overview
// -----------------------------------------------------------

export default function PipelineTiles({ health, loading }) {

  const streams = health?.streams ?? {};
  const freshness = health?.last_chain_trade ?? null;
  const database = health?.database ?? null;

  // Missing from the 503 "down" document — the aggregates
  // tile then shows a dash and neither chip nor line
  const aggregatesReady = health?.aggregates_ready;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-x-6 gap-y-5">

      <LiveTailTile label="Fills stream" stream={streams.fills} loading={loading} />
      <LiveTailTile label="Market discovery" stream={streams.discovery} loading={loading} />

      <StatTile
        label="Data freshness"
        value={freshness?.seconds_ago !== null && freshness?.seconds_ago !== undefined ? formatAgo(freshness.seconds_ago) : EMPTY}
        sub={freshness?.time ? `Latest chain fill ${formatDateTime(freshness.time, { seconds: true })}` : 'No chain fills in the last 24 h'}
        status={health?.streams ? freshnessState(freshness?.seconds_ago) : undefined}
        loading={loading}
      />

      <ReconciliationTile check={health?.reconciliation ?? null} loading={loading} />

      <StatTile
        label="Analytics aggregates"
        value={aggregatesReady === undefined ? EMPTY : aggregatesReady ? 'Ready' : 'Preparing'}
        sub={aggregatesReady === undefined ? undefined : aggregatesReady ? 'Positions and market stats are kept up to date live' : 'The initial backfill is running — the lists are incomplete for now'}
        status={aggregatesReady === undefined ? undefined : aggregatesReady ? { tone: 'good', label: 'Live' } : { tone: 'info', label: 'Backfilling' }}
        to="/system"
        loading={loading}
      />

      <StatTile
        label="Database"
        value={database?.latency_ms !== null && database?.latency_ms !== undefined ? `${formatNumber(database.latency_ms)} ms` : EMPTY}
        sub="Duration of the first query"
        status={database ? (database.reachable ? { tone: 'good', label: 'Reachable' } : { tone: 'bad', label: 'Unreachable' }) : undefined}
        loading={loading}
      />

    </div>
  );
}
