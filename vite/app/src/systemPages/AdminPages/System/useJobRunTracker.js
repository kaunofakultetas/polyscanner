// -----------------------------------------------------------
//  [*] System — useJobRunTracker
//
//  Follows manually requested job runs from "requested"
//  through "running" to their final state, so the jobs table
//  can show the progress inline and a toast can announce the
//  outcome:
//
//    GET /django/api/control/jobs/runs/<id>   every 3 s
//
//  A run is queued, not started: the cron dispatcher picks it
//  up within about a minute, so "Queued" can last that long.
//
//  One stable interval polls every tracked run that is not
//  final (no new timer per update); a poll never overlaps the
//  previous one; each run's outcome is announced exactly once
//  and then `onFinished` refreshes the page's panels. Runs
//  are kept by job name — a new run of the same job replaces
//  the old one in the table. 401 → /login like every GET.
// -----------------------------------------------------------

import { useCallback, useEffect, useRef, useState } from 'react';
import axios from 'axios';
import toast from 'react-hot-toast';
import { apiUrl, redirectToLogin } from '@/utils/api';
import { JOB_STATUSES } from '@/utils/constants';
import { formatDuration } from '@/utils/timestamps';


// How often a tracked run is re-read (ms)
const POLL_MS = 3000;







// -----------------------------------------------------------
// isFinal
// -----------------------------------------------------------
//
// true for the states a run never leaves (ok / failed /
// skipped).
//
// Used by:
//   - useJobRunTracker (below)
// -----------------------------------------------------------

function isFinal(status) {
  return Boolean(JOB_STATUSES[status]?.final);
}







// -----------------------------------------------------------
// announce
// -----------------------------------------------------------
//
// The outcome toast of a finished run: green for ok, red for
// failed (with the hint to open the output), neutral for
// skipped.
//
// Used by:
//   - useJobRunTracker (below)
// -----------------------------------------------------------

function announce(run) {

  const label = JOB_STATUSES[run.status]?.label ?? run.status;
  const duration = run.duration_s !== null && run.duration_s !== undefined ? ` in ${formatDuration(run.duration_s)}` : '';

  if (run.status === 'ok') toast.success(`${run.name}: ${label.toLowerCase()}${duration}`, { duration: 6000 });
  else if (run.status === 'failed') toast.error(`${run.name}: ${label.toLowerCase()} — see the run history for its output`, { duration: 9000 });
  else toast(`${run.name}: ${label.toLowerCase()}`, { duration: 6000 });
}







// -----------------------------------------------------------
// useJobRunTracker (default export)
// -----------------------------------------------------------
//
// Takes an optional `onFinished`, called after a poll in
// which a run reached its final state, and hands back
// `track` — given a job run's id and its job name, it starts
// following that run — and `runs`, the latest detail of
// every tracked run (its id, status and the rest of the
// API's answer), keyed by job name.
//
// Used by:
//   - System — its `track` goes to useControlAction, its
//     `runs` to JobsPanel and MaintenancePanel
// -----------------------------------------------------------

export default function useJobRunTracker({ onFinished } = {}) {

  const [runs, setRuns] = useState({});

  // Mirrors of state for the long-lived interval: the tracked
  // runs, the ids already announced, the in-flight flag and
  // the latest onFinished
  const runsRef = useRef({});
  const announced = useRef(new Set());
  const busy = useRef(false);
  const onFinishedRef = useRef(onFinished);
  onFinishedRef.current = onFinished;


  const store = useCallback((name, run) => {
    runsRef.current = { ...runsRef.current, [name]: run };
    setRuns(runsRef.current);
  }, []);


  const track = useCallback((id, name) => {
    store(name, { id, name, status: 'requested' });
  }, [store]);


  // One interval for the page's lifetime, polling what is open
  useEffect(() => {
    const timer = setInterval(async () => {
      const open = Object.values(runsRef.current).filter((run) => !isFinal(run.status));
      if (busy.current || !open.length) return;

      busy.current = true;
      let finished = false;
      try {
        for (const run of open) {
          const response = await axios.get(apiUrl(`/control/jobs/runs/${run.id}`), { withCredentials: true });
          const detail = response.data;
          // A newer run of the same job may have replaced this one
          if (runsRef.current[detail.name]?.id !== detail.id) continue;
          store(detail.name, detail);
          if (isFinal(detail.status) && !announced.current.has(detail.id)) {
            announced.current.add(detail.id);
            announce(detail);
            finished = true;
          }
        }
      } catch (error) {
        if (error.response?.status === 401) redirectToLogin();
        // Anything else: try again on the next tick
      } finally {
        busy.current = false;
      }

      if (finished) onFinishedRef.current?.();
    }, POLL_MS);

    return () => clearInterval(timer);
  }, [store]);


  return { runs, track };
}
