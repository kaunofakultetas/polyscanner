// -----------------------------------------------------------
//  [*] System — RunProgress
//
//  A manually requested job run as a three-step trail:
//
//    Queued  →  Running  →  Succeeded | Failed | Skipped
//
//  Passed steps are ticked green, the current one spins, the
//  final step takes the outcome's tone (a failure red). Every
//  step keeps its word, so the state never rides on color;
//  run id and duration follow in grey.
//
//  Used by:
//    - JobsPanel — the tracked run of a job row
//    - MaintenancePanel — under the candles / reconcile
//      buttons
// -----------------------------------------------------------

import CheckRoundedIcon from '@mui/icons-material/CheckRounded';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';
import AutorenewRoundedIcon from '@mui/icons-material/AutorenewRounded';
import RemoveRoundedIcon from '@mui/icons-material/RemoveRounded';

import { JOB_STATUSES } from '@/utils/constants';
import { formatDuration } from '@/utils/timestamps';







// -----------------------------------------------------------
// StepDot
// -----------------------------------------------------------
//
// One step: a small circle (tick / spinner / cross / dash or
// an empty ring for a future step) and its label.
//
// Used by:
//   - RunProgress (below)
// -----------------------------------------------------------

function StepDot({ state, label }) {

  const styles = {
    done: { ring: 'bg-good text-white border-good', icon: CheckRoundedIcon, text: 'text-good-ink' },
    current: { ring: 'bg-info-soft text-info border-info', icon: AutorenewRoundedIcon, text: 'text-info-ink', spin: true },
    failed: { ring: 'bg-bad text-white border-bad', icon: CloseRoundedIcon, text: 'text-bad-ink' },
    skipped: { ring: 'bg-gray-200 text-gray-600 border-gray-300', icon: RemoveRoundedIcon, text: 'text-gray-600' },
    future: { ring: 'bg-white text-transparent border-gray-300', icon: null, text: 'text-gray-400' },
  }[state];
  const Icon = styles.icon;

  return (
    <span className={`inline-flex items-center gap-1 text-[11px] font-semibold whitespace-nowrap ${styles.text}`}>
      <span className={`inline-flex items-center justify-center w-4 h-4 rounded-full border ${styles.ring}`}>
        {Icon && <Icon sx={{ fontSize: 11 }} className={styles.spin ? 'animate-spin' : ''} />}
      </span>
      {label}
    </span>
  );
}







// -----------------------------------------------------------
// RunProgress (default export)
// -----------------------------------------------------------
//
// `run` is a tracked run from useJobRunTracker — its id,
// status, duration_s and the rest of the API's answer.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function RunProgress({ run }) {

  const status = run.status;
  const final = JOB_STATUSES[status]?.final;
  const outcomeLabel = final ? JOB_STATUSES[status].label : 'Result';

  const first = status === 'requested' ? 'current' : 'done';
  const second = status === 'requested' ? 'future' : status === 'running' ? 'current' : status === 'skipped' ? 'skipped' : 'done';
  const third = !final ? 'future' : status === 'ok' ? 'done' : status === 'failed' ? 'failed' : 'skipped';

  return (
    <span className="inline-flex flex-wrap items-center gap-x-1.5 gap-y-1">
      <StepDot state={first} label="Queued" />
      <span className="w-3 h-px bg-gray-300" />
      <StepDot state={second} label="Running" />
      <span className="w-3 h-px bg-gray-300" />
      <StepDot state={third} label={outcomeLabel} />
      <span className="text-[11px] text-gray-400 tabular-nums">
        #{run.id}{run.duration_s !== null && run.duration_s !== undefined ? ` · ${formatDuration(run.duration_s)}` : ''}
      </span>
    </span>
  );
}
