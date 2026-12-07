// -----------------------------------------------------------
//  [*] Health — pipeline states and their thresholds
//
//  Turns the raw health / control numbers into the states the
//  UI shows (StatusChip tone + label), so the top bar dot,
//  the overview tiles and the system panel always agree on
//  what "lagging" means:
//
//    live tail (seconds since its last step)
//      < 60 s → Running · < 5 min → Lagging · else Stopped
//      (the live daemon steps every 15 s)
//    blocks behind the safe head (control overview)
//      < 150 → In sync · < 1,800 → Lagging · else Falling
//      behind
//      (Polygon makes ~1 block / 2 s: 150 ≈ 5 min, 1,800 ≈ 1 h)
//    newest chain fill (seconds ago)
//      < 5 min → Fresh · < 30 min → Lagging · else Stale
//
//  The overall document status is the backend's own verdict
//  (ok / degraded / down); problems stay in its words.
// -----------------------------------------------------------

import { formatNumber } from '@/utils/format';







// -----------------------------------------------------------
// healthStatus
// -----------------------------------------------------------
//
// The overall verdict of the /health document (or of none)
// as a tone, a label and a text. `unreachable` marks the
// case where no document came back at all (network error,
// 502 from the endpoint while the API restarts).
//
// Used by:
//   - Navbar — the health dot
//   - Overview — the status badge in the page heading
// -----------------------------------------------------------

export function healthStatus(doc, { unreachable = false } = {}) {

  if (!doc) {
    if (unreachable) return { tone: 'bad', label: 'Unreachable', text: 'The API does not answer — the system may be restarting.' };
    return { tone: 'neutral', label: 'Checking…', text: 'Waiting for the system status.' };
  }

  if (doc.status === 'ok') return { tone: 'good', label: 'Operational', text: 'Data is flowing normally.' };
  if (doc.status === 'degraded') return { tone: 'warn', label: 'Degraded', text: 'Problems detected — see the list.' };
  return { tone: 'bad', label: 'Down', text: 'The database is unreachable or does not answer in time.' };
}







// -----------------------------------------------------------
// liveTailState
// -----------------------------------------------------------
//
// One stream's live tail as a tone and a label: an error
// beats everything (its text rides along as the title),
// then the age of its last step (seconds). A stream without
// a live tail, or a disabled one, is neutral.
//
// Used by:
//   - PipelineTiles (Overview)
//   - StreamsPanel (System) — with the control document's
//     updated_at converted to an age
// -----------------------------------------------------------

export function liveTailState(live, { enabled = true } = {}) {

  if (!enabled) return { tone: 'neutral', label: 'Off' };
  if (!live) return { tone: 'neutral', label: 'None' };
  if (live.last_error) return { tone: 'bad', label: 'Error', title: live.last_error };

  const age = live.seconds_since_update;
  if (age === null || age === undefined) return { tone: 'neutral', label: 'Unknown' };
  if (age < 60) return { tone: 'good', label: 'Running' };
  if (age < 300) return { tone: 'warn', label: 'Lagging' };
  return { tone: 'bad', label: 'Stopped' };
}







// -----------------------------------------------------------
// blocksBehindState
// -----------------------------------------------------------
//
// The blocks between the live tail and the safe chain head
// as a tone, a label and a text; null (the live daemon has
// not reported a head yet) is a neutral "Unknown".
//
// Used by:
//   - StreamsPanel (System)
// -----------------------------------------------------------

export function blocksBehindState(blocks) {

  if (blocks === null || blocks === undefined) {
    return { tone: 'neutral', label: 'Unknown', text: 'The chain head has not been reported yet' };
  }

  const text = `${formatNumber(blocks)} ${blocks === 1 ? 'block' : 'blocks'} behind the safe head`;
  if (blocks < 150) return { tone: 'good', label: 'In sync', text };
  if (blocks < 1800) return { tone: 'warn', label: 'Lagging', text };
  return { tone: 'bad', label: 'Falling behind', text };
}







// -----------------------------------------------------------
// freshnessState
// -----------------------------------------------------------
//
// The age of the newest chain-decoded fill (seconds, or
// null when none arrived within the last day) as a tone and
// a label.
//
// Used by:
//   - PipelineTiles (Overview)
// -----------------------------------------------------------

export function freshnessState(seconds) {

  if (seconds === null || seconds === undefined) return { tone: 'bad', label: 'None new' };
  if (seconds < 300) return { tone: 'good', label: 'Fresh' };
  if (seconds < 1800) return { tone: 'warn', label: 'Lagging' };
  return { tone: 'bad', label: 'Stale' };
}
