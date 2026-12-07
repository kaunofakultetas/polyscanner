// -----------------------------------------------------------
//  [*] System — JobRunsPanel
//
//  The job run history, newest first, optionally for one job:
//
//    GET /django/api/control/jobs/runs?limit=50&name=
//
//  Each row: run id, job (with how it started — cron /
//  manual + who — under its name), status chip, when it
//  started (MM-DD HH:MM; the full time in the tooltip) and
//  how long it ran. "Show" in the "Output" column expands
//  the row with the run's output tail, fetched on demand
//  from GET /django/api/control/jobs/runs/<id> (re-read
//  every 5 s while the run is still open); failed runs are
//  tinted.
//
//  Split into (root component last):
//
//    RunOutput    — the expanded output tail
//    runColumns   — the table columns
//    JobRunsPanel — the panel (default export)
//
//  Used by:
//    - System
// -----------------------------------------------------------

import { useState } from 'react';
import { Button, MenuItem, TextField } from '@mui/material';
import ExpandMoreRoundedIcon from '@mui/icons-material/ExpandMoreRounded';
import ExpandLessRoundedIcon from '@mui/icons-material/ExpandLessRounded';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { JOB_STATUSES } from '@/utils/constants';
import { EMPTY } from '@/utils/format';
import { LOCAL_TIME_ZONE, formatDateTime, formatDuration, formatRelative } from '@/utils/timestamps';







// -----------------------------------------------------------
// RunOutput
// -----------------------------------------------------------
//
// One run's output tail in a dark monospace box (scrolls
// inside itself); polls while the run is not final.
//
// Used by:
//   - JobRunsPanel (below) — the expanded row
// -----------------------------------------------------------

function RunOutput({ run }) {

  const open = !JOB_STATUSES[run.status]?.final;
  const { data, loadingData, error, refetch } = useFetchData(apiUrl(`/control/jobs/runs/${run.id}`), open ? 5 : null);

  if (loadingData) return <PageLoading minHeight={80} />;
  if (error) return <QueryError error={error} onRetry={refetch} />;

  return (
    <div>
      {data?.args?.length > 0 && (
        <div className="mb-2 text-xs text-gray-500">
          Arguments: <code className="font-mono text-gray-700">{data.args.join(' ')}</code>
        </div>
      )}
      <pre className="m-0 max-h-[320px] overflow-auto rounded-lg bg-[#111827] px-3 py-2.5 text-[12px] leading-relaxed text-[#e5e7eb] font-mono whitespace-pre-wrap break-words">
        {data?.output_tail || '(no output)'}
      </pre>
    </div>
  );
}







// -----------------------------------------------------------
// runColumns
// -----------------------------------------------------------
//
// The history columns; the last one toggles the output.
//
// Used by:
//   - JobRunsPanel (below)
// -----------------------------------------------------------

function runColumns(expanded, toggle) {
  return [
    { key: 'id', label: '#', render: (run) => <span className="text-gray-400">{run.id}</span> },
    {
      key: 'name',
      label: 'Job',
      render: (run) => (
        <span>
          <span className="font-mono text-[12.5px] text-gray-900">{run.name}</span>
          <span className="block text-[11px] text-gray-500" title={run.requested_by ?? undefined}>
            {run.trigger === 'manual' ? `manual${run.requested_by ? ` · ${run.requested_by}` : ''}` : 'scheduled'}
          </span>
        </span>
      ),
    },
    {
      key: 'status',
      label: 'Status',
      render: (run) => {
        const status = JOB_STATUSES[run.status] ?? { label: run.status, tone: 'neutral' };
        return <StatusChip tone={status.tone} label={status.label} size="small" spin={run.status === 'running'} />;
      },
    },
    {
      key: 'started_at',
      label: 'Started',
      headerTitle: `Local time (${LOCAL_TIME_ZONE})`,
      render: (run) => {
        const when = run.started_at ?? run.requested_at;
        return <span title={`${formatDateTime(when, { seconds: true })} · ${formatRelative(when)}`}>{formatDateTime(when).slice(5)}</span>;
      },
    },
    {
      key: 'duration_s',
      label: 'Duration',
      align: 'right',
      render: (run) => (run.duration_s === null || run.duration_s === undefined ? EMPTY : formatDuration(run.duration_s)),
    },
    {
      key: 'output',
      label: 'Output',
      align: 'right',
      render: (run) => (
        <Button
          size="small"
          onClick={(event) => {
            event.stopPropagation();
            toggle(run.id);
          }}
          endIcon={expanded.has(run.id) ? <ExpandLessRoundedIcon /> : <ExpandMoreRoundedIcon />}
          sx={{ py: 0 }}
        >
          {expanded.has(run.id) ? 'Hide' : 'Show'}
        </Button>
      ),
    },
  ];
}







// -----------------------------------------------------------
// JobRunsPanel (default export)
// -----------------------------------------------------------
//
// `runs` is the page's useFetchData of the history, `jobs`
// the overview's job list (for the filter), `filter` +
// `onFilter` the selected job name.
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function JobRunsPanel({ runs, jobs, filter, onFilter, className = '' }) {

  const [expanded, setExpanded] = useState(() => new Set());


  const toggle = (id) => {
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };


  const rows = runs.data?.runs ?? [];

  const filterSelect = (
    <TextField
      select
      size="small"
      label="Job"
      value={filter}
      onChange={(event) => onFilter(event.target.value)}
      slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}
      sx={{ width: 220 }}
    >
      <MenuItem value="">All jobs</MenuItem>
      {(jobs ?? []).map((job) => <MenuItem key={job.name} value={job.name}>{job.name}</MenuItem>)}
    </TextField>
  );

  return (
    <Panel title="Run history" subtitle="The newest 50 runs" actions={filterSelect} className={className}>
      {runs.error && !runs.data && <QueryError error={runs.error} onRetry={runs.refetch} />}
      {runs.loadingData && !runs.data ? (
        <PageLoading minHeight={160} />
      ) : (
        <DataTable
          columns={runColumns(expanded, toggle)}
          rows={rows}
          rowKey={(run) => run.id}
          dense
          maxHeight={520}
          expandedKeys={expanded}
          renderExpanded={(run) => <RunOutput run={run} />}
          rowClassName={(run) => (run.status === 'failed' ? 'bg-bad-soft/50' : '')}
          empty={<EmptyState compact title="No runs yet">Once jobs have run, their history appears here.</EmptyState>}
        />
      )}
    </Panel>
  );
}
