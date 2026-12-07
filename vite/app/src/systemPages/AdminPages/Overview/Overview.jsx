// -----------------------------------------------------------
//  [*] Admin — Overview (dashboard, route /)
//
//  The landing page: is the pipeline healthy, how far is the
//  rebuild, how big is the data — and the place the research
//  edges will surface. Sources:
//
//    GET /django/api/health            every 15 s — tiles,
//                                      backfill, status badge
//    GET /django/api/control/overview  every 30 s — database
//                                      size, trade count, head
//    GET /django/api/edges             once — published studies
//    GET /django/api/signals           once — signals readiness
//
//  /health answers 503 with a "down" document when the
//  database is unreachable; that document still drives the
//  badge and the alert (useFetchData hands it over in the
//  error's body). No answer at all = the API is unreachable.
//  A failed /edges or /signals read is shown in the edges
//  area itself, never as an empty answer.
//
//  Split into (root component last):
//
//    ProblemsAlert — why the status is not "ok"
//    FactRow       — one label / value line of KeyFacts
//    KeyFacts      — the key-numbers panel
//    Overview      — the page itself (default export)
// -----------------------------------------------------------

import { Alert, AlertTitle, Skeleton } from '@mui/material';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import Panel from '@/components/Admin/Widget/Panel';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import RefreshStamp from '@/components/Other/RefreshStamp/RefreshStamp';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { EMPTY, formatBytes, formatNumber } from '@/utils/format';
import { healthStatus } from '@/utils/health';
import { formatDateTime } from '@/utils/timestamps';

import PipelineTiles from './PipelineTiles/PipelineTiles';
import BackfillProgress from './BackfillProgress/BackfillProgress';
import EdgesSummary from './EdgesSummary/EdgesSummary';


// Health poll interval (s) — cheap, index-backed queries
const HEALTH_EVERY = 15;

// Control-overview poll interval (s) — it sizes the whole
// database, so it is asked less often
const CONTROL_EVERY = 30;







// -----------------------------------------------------------
// ProblemsAlert
// -----------------------------------------------------------
//
// Nothing when the status is ok; otherwise a warning
// (degraded) or error (down / unreachable) alert listing the
// backend's problems in its own words — they name streams
// and numbers precisely.
//
// Used by:
//   - Overview (below)
// -----------------------------------------------------------

function ProblemsAlert({ health, unreachable }) {

  if (unreachable) {
    return (
      <Alert severity="error" sx={{ borderRadius: '12px' }}>
        <AlertTitle sx={{ fontWeight: 600 }}>API unreachable</AlertTitle>
        Could not get the system status — the server may be restarting. The page tries again every {HEALTH_EVERY} s.
      </Alert>
    );
  }

  if (!health || health.status === 'ok') return null;

  const down = health.status === 'down';
  return (
    <Alert severity={down ? 'error' : 'warning'} sx={{ borderRadius: '12px' }}>
      <AlertTitle sx={{ fontWeight: 600 }}>{down ? 'Database unreachable' : 'Problems detected'}</AlertTitle>
      <ul className="m-0 pl-5">
        {(health.problems ?? []).map((problem) => <li key={problem}>{problem}</li>)}
      </ul>
    </Alert>
  );
}







// -----------------------------------------------------------
// FactRow
// -----------------------------------------------------------
//
// One line of the key-numbers list: label left, value right
// (tabular), an optional grey hint under the label; a
// skeleton while the source is still loading.
//
// Used by:
//   - KeyFacts (below)
// -----------------------------------------------------------

function FactRow({ label, value, hint, title, loading }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2.5 border-b border-gray-100 last:border-b-0">
      <div className="min-w-0">
        <div className="text-[13px] text-gray-600">{label}</div>
        {hint && <div className="text-[11px] text-gray-400">{hint}</div>}
      </div>
      <div className="shrink-0 text-sm font-semibold text-gray-900 tabular-nums text-right" title={title}>
        {loading ? <Skeleton variant="text" width={80} /> : value}
      </div>
    </div>
  );
}







// -----------------------------------------------------------
// KeyFacts
// -----------------------------------------------------------
//
// The key numbers: trades stored (TimescaleDB's approximate
// row count — exact counting 1B+ rows would take minutes),
// database size, chain head, rows written by the live tails
// and the backfills, the compression policy and how far the
// hourly candles are materialized.
//
// Used by:
//   - Overview (below)
// -----------------------------------------------------------

function KeyFacts({ health, control, controlLoading, className }) {

  const streams = health?.streams ?? {};
  const liveRows = (key) => streams[key]?.live?.rows_written;
  const backfillRows = (key) => streams[key]?.backfill?.rows_written;
  const compression = health?.compression_policy;

  return (
    <Panel title="Key numbers" className={className}>
      <FactRow
        label="Trades in the database"
        hint="Approximate count"
        value={control?.database ? `~${formatNumber(control.database.trades_estimate, { compact: true })}` : EMPTY}
        title={control?.database ? formatNumber(control.database.trades_estimate) : undefined}
        loading={controlLoading}
      />
      <FactRow label="Database size" value={formatBytes(control?.database?.size_bytes)} loading={controlLoading} />
      <FactRow
        label="Chain head"
        hint="As reported by the live-tail daemon"
        value={control?.head_block ? `#${formatNumber(control.head_block)}` : 'Unknown'}
        loading={controlLoading}
      />
      <FactRow
        label="Written live"
        hint="Since the live tails started"
        value={`${formatNumber(liveRows('fills'), { compact: true })} fills · ${formatNumber(liveRows('discovery'), { compact: true })} market events`}
        loading={!health}
      />
      <FactRow
        label="Written by the backfill"
        value={`${formatNumber(backfillRows('fills'), { compact: true })} fills · ${formatNumber(backfillRows('discovery'), { compact: true })} market events`}
        loading={!health}
      />
      <FactRow
        label="Compression policy"
        hint={compression && !compression.scheduled ? 'Paused on purpose while the backfill runs' : undefined}
        value={compression ? (compression.scheduled ? 'Active' : 'Paused') : EMPTY}
        loading={!health}
      />
      <FactRow
        label="Candles materialized up to"
        value={formatDateTime(control?.candles?.materialized_until)}
        loading={controlLoading}
      />
    </Panel>
  );
}







// -----------------------------------------------------------
// Overview (default export)
// -----------------------------------------------------------
//
// Heading with the overall status badge and the refresh
// stamp, the problems alert, the health tiles, the backfill
// and key-numbers row, and the edges area — handed its two
// reads' failures too, and the study list's retry.
//
// Used by:
//   - App.jsx — route /
// -----------------------------------------------------------

export default function Overview() {

  const health = useFetchData(apiUrl('/health'), HEALTH_EVERY);
  const control = useFetchData(apiUrl('/control/overview'), CONTROL_EVERY);
  const edges = useFetchData(apiUrl('/edges'));
  const signals = useFetchData(apiUrl('/signals'));


  // A 503 still carries the "down" document; no document at
  // all means the API itself did not answer
  const healthDoc = health.data ?? health.error?.response?.data ?? null;
  const unreachable = Boolean(health.error && !health.error.response?.data?.status);
  const status = healthStatus(healthDoc?.status ? healthDoc : null, { unreachable });


  return (
    <AdminPageLayout>
      <PageTitle
        title="Overview"
        subtitle="Data pipeline health, the history backfill and the platform's key figures"
      >
        <StatusChip tone={status.tone} label={`System: ${status.label}`} title={status.text} />
        <RefreshStamp updatedAt={health.updatedAt} every={HEALTH_EVERY} />
      </PageTitle>

      <div className="flex flex-col gap-4">
        <ProblemsAlert health={healthDoc} unreachable={unreachable} />

        <PipelineTiles health={healthDoc} loading={health.loadingData} />

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
          <BackfillProgress health={healthDoc} className="xl:col-span-7" />
          <KeyFacts
            health={healthDoc}
            control={control.data}
            controlLoading={control.loadingData}
            className="xl:col-span-5"
          />
        </div>

        <EdgesSummary
          edges={edges.data}
          signals={signals.data}
          edgesError={edges.error}
          signalsError={signals.error}
          onRetry={edges.refetch}
        />
      </div>
    </AdminPageLayout>
  );
}
