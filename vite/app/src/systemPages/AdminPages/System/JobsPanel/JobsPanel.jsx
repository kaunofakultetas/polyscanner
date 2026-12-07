// -----------------------------------------------------------
//  [*] System — JobsPanel
//
//  The periodic jobs (ops/jobs.py registry, run by the cron
//  container) as a table: what each does, its schedule (the
//  cron expression lives in cron/crontab and is read-only
//  here, humanized next to it), the enable switch, the state
//  of its latest run, and the "Run" button.
//
//    POST /django/api/control/jobs/<name>
//    POST /django/api/control/jobs/<name>/run
//
//  The first sets the job's enabled flag; the second queues
//  a run with the job's declared params and answers with its
//  job_run_id — the cron dispatcher starts it within about a
//  minute.
//
//  A disabled job's cron runs are recorded as "skipped";
//  manual runs still work. A run requested here is followed
//  live (queued → running → result, via useJobRunTracker)
//  in its row; otherwise the row shows the job's last run.
//  Jobs with parameters (refresh_candles: since / until) get
//  a small form inside the confirmation.
//
//  Split into (root component last):
//
//    HEAVY_JOBS       — jobs worth a load warning
//    PARAM_LABELS     — labels of the known params
//    DATE_PARAMS      — params that take a date picker
//    describeSchedule — cron expression → words
//    JobParamsForm    — the params form in the dialog
//    RunState         — the "Last run" cell
//    JobsPanel        — the panel (default export)
//
//  Used by:
//    - System
// -----------------------------------------------------------

import { useEffect, useRef, useState } from 'react';
import { Button, TextField } from '@mui/material';
import PlayArrowRoundedIcon from '@mui/icons-material/PlayArrowRounded';
import AutorenewRoundedIcon from '@mui/icons-material/AutorenewRounded';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import IOSSwitch from '@/components/Other/IOSSwitch/IOSSwitch';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { JOB_STATUSES, JOB_TEXTS } from '@/utils/constants';
import { formatDateTime, formatDuration, formatRelative, toDateInputValue } from '@/utils/timestamps';

import RunProgress from '../RunProgress/RunProgress';


// Jobs that scan large parts of the database (or the RPC)
const HEAVY_JOBS = new Set(['rebuild_wallet_stats', 'refresh_candles_v2', 'refresh_candles', 'verify_ingestion']);

// Labels of the run parameters the registry declares
const PARAM_LABELS = {
  since: 'Since (date)',
  until: 'Until (date, optional)',
  study: 'Study (empty for all)',
};

// The parameters that take a date picker
const DATE_PARAMS = new Set(['since', 'until']);







// -----------------------------------------------------------
// describeSchedule
// -----------------------------------------------------------
//
// The common cron shapes in words — every N minutes,
// hourly at a fixed minute, daily at a fixed time; anything
// else is shown as the raw expression, and no expression
// means manual-only. A schedule that is not a string at all
// is shown raw as well, never parsed, so a malformed
// overview cannot take the page down. Times are the cron
// container's (server) time.
//
// Used by:
//   - JobsPanel (below)
// -----------------------------------------------------------

function describeSchedule(expression) {

  if (!expression) return 'Manual only';
  if (typeof expression !== 'string') return String(expression);
  const parts = expression.trim().split(/\s+/);
  if (parts.length !== 5) return expression;

  const [minute, hour, day, month, weekday] = parts;
  const everyDay = day === '*' && month === '*' && weekday === '*';
  const pad = (value) => value.padStart(2, '0');

  if (everyDay && hour === '*' && /^\*\/\d+$/.test(minute)) return `Every ${minute.slice(2)} min`;
  if (everyDay && hour === '*' && /^\d+$/.test(minute)) return `Hourly at :${pad(minute)}`;
  if (everyDay && /^\d+$/.test(hour) && /^\d+$/.test(minute)) return `Daily at ${pad(hour)}:${pad(minute)}`;
  return expression;
}







// -----------------------------------------------------------
// JobParamsForm
// -----------------------------------------------------------
//
// The declared run parameters as inputs (dates for since /
// until; since defaults to a week ago). Values are written
// into `valuesRef`, which the action's body function reads
// when the dialog confirms.
//
// Used by:
//   - JobsPanel (below) — the "run now" dialog content
// -----------------------------------------------------------

function JobParamsForm({ params, valuesRef }) {

  const [values, setValues] = useState(() => Object.fromEntries(params.map((name) => [
    name,
    name === 'since' ? toDateInputValue(new Date(Date.now() - 7 * 24 * 3600 * 1000)) : '',
  ])));


  useEffect(() => {
    valuesRef.current = values;
  }, [values, valuesRef]);


  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      {params.map((name) => (
        <TextField
          key={name}
          size="small"
          type={DATE_PARAMS.has(name) ? 'date' : 'text'}
          label={PARAM_LABELS[name] ?? name}
          value={values[name]}
          onChange={(event) => setValues({ ...values, [name]: event.target.value })}
          slotProps={{ inputLabel: { shrink: true } }}
        />
      ))}
    </div>
  );
}







// -----------------------------------------------------------
// RunState
// -----------------------------------------------------------
//
// The "Last run" cell: a run followed from this page wins
// (RunProgress); else "Running" while the job runs; else its
// last run — status, when, how long; else "Not run yet".
//
// Used by:
//   - JobsPanel (below)
// -----------------------------------------------------------

function RunState({ job, tracked }) {

  if (tracked) return <RunProgress run={tracked} />;

  if (job.running) {
    return <StatusChip tone="info" label="Running" icon={AutorenewRoundedIcon} spin size="small" />;
  }

  const run = job.last_run;
  if (!run) return <span className="text-xs text-gray-400">Not run yet</span>;

  const status = JOB_STATUSES[run.status] ?? { label: run.status, tone: 'neutral' };
  const when = run.finished_at ?? run.started_at ?? run.requested_at;

  return (
    <span className="inline-flex flex-wrap items-center gap-x-2 gap-y-0.5">
      <StatusChip tone={status.tone} label={status.label} size="small" />
      <span className="text-xs text-gray-500" title={formatDateTime(when, { seconds: true })}>
        {formatRelative(when)}
        {run.duration_s !== null && run.duration_s !== undefined && ` · ${formatDuration(run.duration_s)}`}
        {run.trigger === 'manual' && ' · manual'}
      </span>
    </span>
  );
}







// -----------------------------------------------------------
// JobsPanel (default export)
// -----------------------------------------------------------
//
// `jobs` is overview.jobs, `trackedRuns` the tracker's runs
// by job name, `onAction` the page's useControlAction.
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function JobsPanel({ jobs, trackedRuns, onAction }) {

  // The params form of the open "run now" dialog writes here
  const paramsRef = useRef({});


  const toggle = (job) => {
    onAction({
      title: job.enabled ? `Disable "${job.name}"?` : `Enable "${job.name}"?`,
      description: job.enabled
        ? 'Its scheduled runs will be skipped (status "Skipped"); a manual run still works.'
        : 'The job runs on its schedule again.',
      variant: job.enabled ? 'warning' : 'info',
      confirmText: job.enabled ? 'Disable' : 'Enable',
      path: `/control/jobs/${job.name}`,
      body: { enabled: !job.enabled },
      success: () => (job.enabled ? `"${job.name}" disabled` : `"${job.name}" enabled`),
    });
  };


  const run = (job) => {
    paramsRef.current = {};
    onAction({
      title: `Run "${job.name}" now?`,
      description: 'The job is queued — the cron dispatcher starts it within ~1 min.',
      variant: 'info',
      confirmText: 'Run',
      content: (job.params?.length || HEAVY_JOBS.has(job.name) || !job.enabled) ? (
        <div className="flex flex-col gap-3">
          {job.params?.length > 0 && <JobParamsForm params={job.params} valuesRef={paramsRef} />}
          {HEAVY_JOBS.has(job.name) && (
            <p className="m-0 text-sm text-warn-ink">This job may load the database for a while.</p>
          )}
          {!job.enabled && <p className="m-0 text-sm text-gray-600">The job is disabled, but a manual run still works.</p>}
        </div>
      ) : null,
      path: `/control/jobs/${job.name}/run`,
      body: () => Object.fromEntries(Object.entries(paramsRef.current).filter(([, value]) => value !== '' && value !== null)),
      success: (data) => `"${job.name}" queued (#${data?.job_run_id})`,
      job: job.name,
    });
  };


  const columns = [
    {
      key: 'name',
      label: 'Job',
      wrap: true,
      render: (job) => (
        <div className="min-w-[220px] max-w-[420px]">
          <div className="font-mono text-[12.5px] font-medium text-gray-900">{job.name}</div>
          <div className="text-xs text-gray-500 leading-snug">{JOB_TEXTS[job.name] ?? job.description}</div>
        </div>
      ),
    },
    {
      key: 'schedule',
      label: 'Schedule',
      headerTitle: 'The cron expression from cron/crontab (server time); it can only be changed there',
      render: (job) => (
        <div>
          <div className="text-[13px] text-gray-800">{describeSchedule(job.schedule)}</div>
          {job.schedule && <div className="font-mono text-[11px] text-gray-400">{job.schedule}</div>}
        </div>
      ),
    },
    {
      key: 'enabled',
      label: 'Enabled',
      render: (job) => <IOSSwitch checked={job.enabled} onChange={() => toggle(job)} slotProps={{ input: { 'aria-label': `${job.name} enabled` } }} />,
    },
    { key: 'state', label: 'Last run', render: (job) => <RunState job={job} tracked={trackedRuns[job.name]} /> },
    {
      key: 'actions',
      label: '',
      align: 'right',
      render: (job) => {
        const tracked = trackedRuns[job.name];
        const busy = job.running || (tracked && !JOB_STATUSES[tracked.status]?.final);
        return (
          <Button size="small" variant="outlined" startIcon={<PlayArrowRoundedIcon />} disabled={busy} onClick={() => run(job)}>
            Run
          </Button>
        );
      },
    },
  ];


  return (
    <Panel
      title="Jobs"
      subtitle="Periodic jobs (cron); the schedule is set in cron/crontab — here they are only enabled and run"
    >
      <DataTable
        columns={columns}
        rows={jobs ?? []}
        rowKey={(job) => job.name}
        rowClassName={(job) => (job.enabled ? '' : 'bg-gray-50/80')}
      />
    </Panel>
  );
}
