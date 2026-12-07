// -----------------------------------------------------------
//  [*] Admin — System (route /system, "System")
//
//  The control panel over the control API, auto-refreshing
//  every 10 s:
//
//    GET /django/api/control/overview        — streams, jobs,
//        daemons, compression, candles, analytics,
//        reconciliation, database, config
//    GET /django/api/control/jobs/runs       — run history
//    GET /django/api/control/audit           — audit log
//    GET /django/api/updown/health           — the crypto
//        up/down monitors (their own 60 s poll,
//        UpdownHealthPanel)
//
//  Every action (pause a stream, retry segments, toggle or
//  run a job, compression, candles refresh, reconciliation)
//  goes through ONE ConfirmDialog — dangerous ones need their
//  name typed — then a toast reports the result and all
//  panels refetch (useControlAction). Actions that queue a
//  job run are followed live, queued → running → result
//  (useJobRunTracker), and announced when they finish.
//
//  The panels keep their last data through a failed poll;
//  only a first load that fails shows the error in place of
//  the page.
//
//  Split into (root component last):
//
//    REFRESH_EVERY — the poll interval
//    DaemonTiles   — the top KPI strip
//    System        — the page itself (default export)
// -----------------------------------------------------------

import { useCallback, useState } from 'react';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import StatTile from '@/components/Admin/Widget/StatTile';
import ConfirmDialog from '@/components/Other/ConfirmDialog/ConfirmDialog';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import QueryError from '@/components/Other/QueryError/QueryError';
import RefreshStamp from '@/components/Other/RefreshStamp/RefreshStamp';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { EMPTY, formatBytes, formatNumber } from '@/utils/format';
import { formatDateTime, formatRelative } from '@/utils/timestamps';

import useControlAction from './useControlAction';
import useJobRunTracker from './useJobRunTracker';
import StreamsPanel from './StreamsPanel/StreamsPanel';
import JobsPanel from './JobsPanel/JobsPanel';
import JobRunsPanel from './JobRunsPanel/JobRunsPanel';
import MaintenancePanel from './MaintenancePanel/MaintenancePanel';
import ReconciliationPanel from './ReconciliationPanel/ReconciliationPanel';
import ConfigPanel from './ConfigPanel/ConfigPanel';
import AuditPanel from './AuditPanel/AuditPanel';
import UpdownHealthPanel from './UpdownHealthPanel/UpdownHealthPanel';


// Poll interval of all three sources (s)
const REFRESH_EVERY = 10;







// -----------------------------------------------------------
// DaemonTiles
// -----------------------------------------------------------
//
// The strip above the panels: the live daemon's heartbeat,
// the chain head it last reported, active backfill workers,
// database size, compression state and the candles
// watermark.
//
// Used by:
//   - System (below)
// -----------------------------------------------------------

function DaemonTiles({ overview }) {

  const live = overview.daemons?.live;
  const workers = overview.daemons?.backfill ?? {};
  const compression = overview.compression;
  const candlesUntil = overview.candles?.materialized_until;

  return (
    <div className="grid grid-cols-1 min-[480px]:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-x-6 gap-y-5">
      <StatTile
        label="Live daemon"
        value={live?.alive ? 'Running' : 'Not running'}
        sub={live?.last_tick_at ? `Last cycle ${formatRelative(live.last_tick_at)}` : 'No heartbeat yet'}
        status={live?.alive ? { tone: 'good', label: 'Alive' } : { tone: 'bad', label: 'Silent' }}
        title={formatDateTime(live?.last_tick_at, { seconds: true })}
      />
      <StatTile
        label="Chain head"
        value={overview.head_block ? `#${formatNumber(overview.head_block)}` : 'Unknown'}
        sub="As reported by the live daemon"
      />
      <StatTile
        label="Backfill workers"
        value={`${formatNumber(workers.fills?.workers ?? 0)} + ${formatNumber(workers.discovery?.workers ?? 0)}`}
        sub="Fills + market discovery (last 5 min)"
      />
      <StatTile
        label="Database"
        value={formatBytes(overview.database?.size_bytes)}
        sub={overview.database ? `~${formatNumber(overview.database.trades_estimate, { compact: true })} fills` : EMPTY}
      />
      <StatTile
        label="Compression"
        value={compression ? (compression.scheduled ? 'Running' : 'Paused') : EMPTY}
        sub={compression && !compression.scheduled ? 'On purpose, while the backfill runs' : 'TimescaleDB policy'}
      />
      <StatTile
        label="Candles"
        value={candlesUntil ? formatRelative(candlesUntil) : EMPTY}
        sub={candlesUntil ? `Materialized up to ${formatDateTime(candlesUntil)}` : 'Not materialized yet'}
      />
    </div>
  );
}







// -----------------------------------------------------------
// System (default export)
// -----------------------------------------------------------
//
// Owns the three polls, the single confirmation dialog, the
// action runner and the job-run tracker, and lays the panels
// out: strip, streams, the up/down monitors, jobs, history +
// maintenance, reconciliation + config, audit.
//
// Used by:
//   - App.jsx — route /system
// -----------------------------------------------------------

export default function System() {

  const [runsFilter, setRunsFilter] = useState('');
  const [confirmRequest, setConfirmRequest] = useState(null);

  const overview = useFetchData(apiUrl('/control/overview'), REFRESH_EVERY);
  const runs = useFetchData(apiUrl('/control/jobs/runs', { limit: 50, name: runsFilter || null }), REFRESH_EVERY);
  const audit = useFetchData(apiUrl('/control/audit', { limit: 50 }), REFRESH_EVERY);


  // After any action (and when a tracked run finishes)
  const { refetch: refetchOverview } = overview;
  const { refetch: refetchRuns } = runs;
  const { refetch: refetchAudit } = audit;
  const refreshAll = useCallback(() => {
    refetchOverview();
    refetchRuns();
    refetchAudit();
  }, [refetchOverview, refetchRuns, refetchAudit]);


  const tracker = useJobRunTracker({ onFinished: refreshAll });
  const onAction = useControlAction({ setRequest: setConfirmRequest, refresh: refreshAll, track: tracker.track });


  const doc = overview.data;

  return (
    <AdminPageLayout>
      <PageTitle
        title="System"
        subtitle="Controls for the data streams, jobs and maintenance"
      >
        <RefreshStamp updatedAt={overview.updatedAt} every={REFRESH_EVERY} />
      </PageTitle>

      {!doc && overview.loadingData && <PageLoading label="Loading the system status…" minHeight={360} />}
      {!doc && !overview.loadingData && overview.error && <QueryError error={overview.error} onRetry={overview.refetch} />}

      {doc && (
        <div className="flex flex-col gap-4">
          {overview.error && <QueryError error={overview.error} onRetry={overview.refetch} />}

          <DaemonTiles overview={doc} />
          <StreamsPanel overview={doc} onAction={onAction} />
          <UpdownHealthPanel />
          <JobsPanel jobs={doc.jobs} trackedRuns={tracker.runs} onAction={onAction} />

          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
            <JobRunsPanel runs={runs} jobs={doc.jobs} filter={runsFilter} onFilter={setRunsFilter} className="xl:col-span-8" />
            <MaintenancePanel overview={doc} trackedRuns={tracker.runs} onAction={onAction} className="xl:col-span-4" />
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
            <ReconciliationPanel checks={doc.reconciliation} className="xl:col-span-8" />
            <ConfigPanel overview={doc} className="xl:col-span-4" />
          </div>

          <AuditPanel audit={audit} />
        </div>
      )}

      <ConfirmDialog request={confirmRequest} onClose={() => setConfirmRequest(null)} />
    </AdminPageLayout>
  );
}
