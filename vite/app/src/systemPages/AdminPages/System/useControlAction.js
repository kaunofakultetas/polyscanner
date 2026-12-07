// -----------------------------------------------------------
//  [*] System — useControlAction
//
//  The one path every control action takes: the panel
//  describes it, the ConfirmDialog asks (a typed phrase for
//  the dangerous ones), the POST goes to the control API, a
//  toast tells the result, the panels refresh and a returned
//  job run is tracked.
//
//  An action carries the ConfirmDialog fields (title,
//  description, content, variant, confirmText,
//  confirmPhrase), the control route to POST to as `path`,
//  and the `body` — an object, or a function that builds one
//  at confirm time, for forms inside the dialog. `success`
//  turns the answer into the toast text on success, and
//  `job` names the job to track when the answer carries a
//  job_run_id.
//
//  Failures toast the short summary of the status (errorText)
//  plus the backend's message (it names the wrong
//  parameter); the panels are refreshed either way — a
//  failed pause may still have raced a change made
//  elsewhere.
// -----------------------------------------------------------

import { useCallback } from 'react';
import toast from 'react-hot-toast';
import { apiPost, errorDetail, errorText } from '@/utils/api';







// -----------------------------------------------------------
// useControlAction (default export)
// -----------------------------------------------------------
//
// Takes three callbacks from the page and hands back the
// function the panels call with an action: `setRequest`
// feeds the page's ConfirmDialog, `refresh` refetches the
// panels, and `track` — the job-run tracker's, given the
// run's id and the job name — follows a started run. An
// action without `success` toasts a plain "Done".
//
// Used by:
//   - System — handed to every panel as `onAction`
// -----------------------------------------------------------

export default function useControlAction({ setRequest, refresh, track }) {
  return useCallback((action) => {
    setRequest({
      title: action.title,
      description: action.description,
      content: action.content,
      variant: action.variant,
      confirmText: action.confirmText,
      confirmPhrase: action.confirmPhrase,
      onConfirm: async () => {
        try {
          const body = typeof action.body === 'function' ? action.body() : action.body ?? {};
          const data = await apiPost(action.path, body);
          toast.success(action.success ? action.success(data) : 'Done', { duration: 4000 });
          if (data?.job_run_id && action.job) track(data.job_run_id, action.job);
        } catch (error) {
          const detail = errorDetail(error);
          toast.error(detail ? `${errorText(error)}: ${detail}` : errorText(error), { duration: 6000 });
        } finally {
          refresh();
        }
      },
    });
  }, [setRequest, refresh, track]);
}
