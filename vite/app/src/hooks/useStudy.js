// -----------------------------------------------------------
//  [*] useStudy — one research study of the edges API
//
//    GET /django/api/edges/<study>
//
//  The study document carries study, title, summary_md,
//  findings_md and loaded_at, plus results — one entry per
//  result table with its name, columns, rows, truncated and
//  file.
//
//  Studies are loaded into the API one by one as their
//  research finishes; until then the route answers 404. The
//  hook folds that into a `state` the edge pages switch on:
//
//    loading — first answer on the way
//    missing — 404: the study is not published yet (the page
//              shows its "Study in progress" placeholder)
//    error   — anything else went wrong, an answer with no
//              document in it included (retry offered)
//    ready   — `doc` holds the study document
// -----------------------------------------------------------

import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';


// The error handed back for an answer with no document in
// it: the request itself succeeded, so a 200 is all there is
// to say (errorText words it), and no backend message
const EMPTY_ANSWER = { response: { status: 200, data: null } };







// -----------------------------------------------------------
// useStudy (default export)
// -----------------------------------------------------------
//
// Takes the study's name and hands back its `state` (one of
// the four above), the study document as `doc` — only once
// the state is ready, null before — and the error and
// refetch of the fetch underneath; an answer with no
// document in it gets an error of its own, so the page's
// alert always has something to say.
//
// Used by:
//   - Calibration, CryptoUpDown, Signals, SmartMoney,
//     TraderTaxonomy — their study document
// -----------------------------------------------------------

export default function useStudy(study) {

  const { data, loadingData, error, refetch } = useFetchData(apiUrl(`/edges/${study}`));

  let state = 'ready';
  if (loadingData) state = 'loading';
  else if (error?.response?.status === 404) state = 'missing';
  else if (error || !data) state = 'error';

  const failure = state === 'error' && !error ? EMPTY_ANSWER : error;
  return { state, doc: state === 'ready' ? data : null, error: failure, refetch };
}
