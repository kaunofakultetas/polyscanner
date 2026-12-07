// -----------------------------------------------------------
//  [*] System — MaintenancePanel
//
//  The one-off maintenance controls, each with its state:
//
//    Analytics     — are the aggregates ready, which bootstrap
//                    steps are done (read-only)
//    Compression   — the trades compression policy switch
//                    POST /django/api/control/compression
//                    (the body carries the enabled flag)
//    Candles       — how far the hourly candles are
//                    materialized, and a refresh over a date
//                    range
//                    POST /django/api/control/candles/refresh
//                    (since and until in the body; the
//                    answer carries the job_run_id)
//    Reconcile     — run the chain reconciliation now
//                    POST /django/api/control/reconcile
//                    (the answer carries the job_run_id)
//
//  Compression is paused ON PURPOSE while the V2 backfill
//  writes into old time ranges (compressed chunks make those
//  writes slow), so flipping it either way needs "compression"
//  typed. The candle refresh and the reconciliation are jobs:
//  their runs are followed live under the buttons (queued →
//  running → result).
//
//  Split into (root component last):
//
//    Block            — one titled maintenance block
//    AnalyticsBlock   — aggregates readiness
//    CompressionBlock — the compression switch
//    CandlesBlock     — watermark + refresh form
//    ReconcileBlock   — the "Run reconciliation" button
//    MaintenancePanel — the panel (default export)
//
//  Used by:
//    - System
// -----------------------------------------------------------

import { useState } from 'react';
import { Button, TextField } from '@mui/material';
import RefreshRoundedIcon from '@mui/icons-material/RefreshRounded';
import FactCheckOutlinedIcon from '@mui/icons-material/FactCheckOutlined';

import Panel from '@/components/Admin/Widget/Panel';
import IOSSwitch from '@/components/Other/IOSSwitch/IOSSwitch';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { JOB_STATUSES } from '@/utils/constants';
import { EMPTY } from '@/utils/format';
import { formatDateTime, formatRelative, toDateInputValue } from '@/utils/timestamps';

import RunProgress from '../RunProgress/RunProgress';







// -----------------------------------------------------------
// Block
// -----------------------------------------------------------
//
// A titled section of the panel with an optional state chip
// on the right and a hairline under it.
//
// Used by:
//   - the four blocks (below)
// -----------------------------------------------------------

function Block({ title, status, children }) {
  return (
    <div className="py-3.5 border-b border-gray-100 last:border-b-0 first:pt-0">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
        <span className="text-[13px] font-semibold text-gray-800">{title}</span>
        {status}
      </div>
      <div className="text-[13px] text-gray-600 flex flex-col gap-2">{children}</div>
    </div>
  );
}







// -----------------------------------------------------------
// AnalyticsBlock
// -----------------------------------------------------------
//
// Ready / bootstrapping, with the bootstrap steps finished
// so far as mono chips.
//
// Used by:
//   - MaintenancePanel (below)
// -----------------------------------------------------------

function AnalyticsBlock({ analytics }) {

  const ready = analytics?.aggregates_ready;
  const steps = analytics?.bootstrap_progress ?? [];

  return (
    <Block
      title="Analytics aggregates"
      status={ready === undefined ? null : ready
        ? <StatusChip tone="good" label="Ready" size="small" />
        : <StatusChip tone="info" label="Backfilling" size="small" />}
    >
      <span>
        {ready
          ? 'Position and market statistics are kept live, in the same write transaction.'
          : 'The initial backfill from the fills archive is running; until it finishes, the market list, the holders and the leaderboard are incomplete.'}
      </span>
      {steps.length > 0 && (
        <span className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs text-gray-500">Steps done:</span>
          {steps.map((step) => (
            <code key={String(step)} className="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-[11px] text-gray-700">{String(step)}</code>
          ))}
        </span>
      )}
    </Block>
  );
}







// -----------------------------------------------------------
// CompressionBlock
// -----------------------------------------------------------
//
// The compression policy state and its switch — typed
// confirmation both ways, with the reason it is off.
//
// Used by:
//   - MaintenancePanel (below)
// -----------------------------------------------------------

function CompressionBlock({ compression, onAction }) {

  const scheduled = Boolean(compression?.scheduled);


  const toggle = () => {
    onAction({
      title: scheduled ? 'Disable the compression policy?' : 'Enable the compression policy?',
      description: scheduled
        ? 'New fill chunks will no longer be compressed — the database will grow faster.'
        : 'TimescaleDB starts compressing the older fill chunks.',
      variant: 'danger',
      confirmText: scheduled ? 'Disable' : 'Enable',
      confirmPhrase: 'compression',
      content: !scheduled && (
        <p className="m-0 text-sm text-gray-600">
          While the V2-era fills backfill runs, compression must stay off: the backfill writes into old time
          ranges, and writing into compressed chunks is very slow. Enable it once the fills backfill has finished.
        </p>
      ),
      path: '/control/compression',
      body: { enabled: !scheduled },
      success: (data) => (data?.scheduled ? 'Compression enabled' : 'Compression disabled'),
    });
  };


  return (
    <Block
      title="Fills compression"
      status={compression ? <StatusChip tone={scheduled ? 'good' : 'neutral'} label={scheduled ? 'Running' : 'Paused'} size="small" /> : null}
    >
      <span>
        {compression
          ? scheduled ? 'The compression policy is running.' : 'Paused on purpose while the history backfill runs.'
          : 'There is no compression policy.'}
        {compression && <span className="text-gray-400"> (job #{compression.job_id})</span>}
      </span>
      {compression && (
        <label className="inline-flex items-center gap-2.5 cursor-pointer select-none self-start">
          <IOSSwitch checked={scheduled} onChange={toggle} slotProps={{ input: { 'aria-label': 'Compression policy' } }} />
          <span className="text-[13px] font-semibold text-gray-700">{scheduled ? 'Enabled' : 'Disabled'}</span>
        </label>
      )}
    </Block>
  );
}







// -----------------------------------------------------------
// CandlesBlock
// -----------------------------------------------------------
//
// The materialization watermark and the refresh form (since
// required, until optional = now); its run shows below.
//
// Used by:
//   - MaintenancePanel (below)
// -----------------------------------------------------------

function CandlesBlock({ candles, tracked, onAction }) {

  const [since, setSince] = useState(() => toDateInputValue(new Date(Date.now() - 7 * 24 * 3600 * 1000)));
  const [until, setUntil] = useState('');
  const busy = tracked && !JOB_STATUSES[tracked.status]?.final;


  const refresh = () => {
    onAction({
      title: 'Refresh the hourly candles?',
      description: `Period: ${since} – ${until || 'now'}. The job is queued.`,
      variant: 'info',
      confirmText: 'Refresh',
      content: <p className="m-0 text-sm text-warn-ink">A long period may load the database for a while.</p>,
      path: '/control/candles/refresh',
      body: until ? { since, until } : { since },
      success: (data) => `Candle refresh queued (#${data?.job_run_id})`,
      job: 'refresh_candles',
    });
  };


  return (
    <Block title="Hourly candles">
      <span>
        Materialized up to{' '}
        <b className="text-gray-800" title={formatDateTime(candles?.materialized_until)}>
          {candles?.materialized_until ? formatRelative(candles.materialized_until) : EMPTY}
        </b>
        {candles?.materialized_until && <span className="text-gray-400"> ({formatDateTime(candles.materialized_until)})</span>}
      </span>

      <div className="flex flex-wrap items-center gap-2">
        <TextField type="date" size="small" label="Since" value={since} onChange={(event) => setSince(event.target.value)} slotProps={{ inputLabel: { shrink: true } }} sx={{ width: 150 }} />
        <TextField type="date" size="small" label="Until (optional)" value={until} onChange={(event) => setUntil(event.target.value)} slotProps={{ inputLabel: { shrink: true } }} sx={{ width: 150 }} />
        <Button variant="outlined" size="small" startIcon={<RefreshRoundedIcon />} onClick={refresh} disabled={!since || busy}>
          Refresh
        </Button>
      </div>

      {tracked && <RunProgress run={tracked} />}
    </Block>
  );
}







// -----------------------------------------------------------
// ReconcileBlock
// -----------------------------------------------------------
//
// "Run reconciliation" (the verify_ingestion job); its run
// shows below; results land in the history panel.
//
// Used by:
//   - MaintenancePanel (below)
// -----------------------------------------------------------

function ReconcileBlock({ tracked, onAction }) {

  const busy = tracked && !JOB_STATUSES[tracked.status]?.final;


  const reconcile = () => {
    onAction({
      title: 'Run the reconciliation now?',
      description: 'Random chain windows are fetched again from the RPC and compared with the fills table.',
      variant: 'info',
      confirmText: 'Run',
      path: '/control/reconcile',
      body: {},
      success: (data) => `Reconciliation queued (#${data?.job_run_id})`,
      job: 'verify_ingestion',
    });
  };


  return (
    <Block title="Reconciliation with the chain">
      <span>Checks that every chain event was recorded exactly once; the results are in the reconciliation history.</span>
      <Button variant="outlined" size="small" startIcon={<FactCheckOutlinedIcon />} onClick={reconcile} disabled={busy} sx={{ alignSelf: 'flex-start' }}>
        Run reconciliation
      </Button>
      {tracked && <RunProgress run={tracked} />}
    </Block>
  );
}







// -----------------------------------------------------------
// MaintenancePanel (default export)
// -----------------------------------------------------------
//
// `overview` is the control overview document, `trackedRuns`
// the tracker's runs by job name, `onAction` the page's
// useControlAction.
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function MaintenancePanel({ overview, trackedRuns, onAction, className = '' }) {
  return (
    <Panel title="Maintenance" subtitle="Analytics, compression, candles and reconciliation" className={className}>
      <AnalyticsBlock analytics={overview?.analytics} />
      <CompressionBlock compression={overview?.compression} onAction={onAction} />
      <CandlesBlock candles={overview?.candles} tracked={trackedRuns.refresh_candles} onAction={onAction} />
      <ReconcileBlock tracked={trackedRuns.verify_ingestion} onAction={onAction} />
    </Panel>
  );
}
