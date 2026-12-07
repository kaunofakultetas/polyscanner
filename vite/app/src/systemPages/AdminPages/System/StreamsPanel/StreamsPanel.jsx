// -----------------------------------------------------------
//  [*] System — StreamsPanel
//
//  The two chain streams (fills, discovery), each with its
//  live tail and its backfill, from the control overview:
//
//    live     — next block, blocks behind the safe head (the
//               live daemon's heartbeat), last step, rows,
//               last error; pause / resume switch
//    backfill — progress meter, blocks, rows, workers seen in
//               the last 5 minutes, segments by status, the
//               newest segment errors; pause / resume switch
//               and the "Retry failed" button
//
//    POST /django/api/control/streams/<stream>/pause
//    POST /django/api/control/segments/retry
//
//  The pause route takes the target (live or backfill) and
//  the paused flag in its body; the retry route takes the
//  stream.
//
//  Pausing takes effect after the step in flight (the live
//  daemon checks every tick, workers before every step).
//  Pausing a LIVE tail stops realtime ingestion, so it needs
//  the stream's name typed; everything else is an explicit
//  confirm.
//
//  Split into (root component last):
//
//    SEGMENT_STATES — ledger statuses and their labels
//    ageSeconds     — ISO time → seconds ago
//    failedSegments — the retry question's noun, agreeing
//                     with the count
//    blockCount     — a number of blocks with its noun
//    Fact           — one small label / value pair
//    SwitchRow      — a labelled pause switch
//    LiveBlock      — the live-tail half
//    BackfillBlock  — the backfill half
//    StreamCard     — one stream
//    StreamsPanel   — the panel (default export)
//
//  Used by:
//    - System
// -----------------------------------------------------------

import { Button } from '@mui/material';
import ReplayRoundedIcon from '@mui/icons-material/ReplayRounded';

import Panel from '@/components/Admin/Widget/Panel';
import IOSSwitch from '@/components/Other/IOSSwitch/IOSSwitch';
import Meter from '@/components/Other/Meter/Meter';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { STREAMS } from '@/utils/constants';
import { EMPTY, formatNumber } from '@/utils/format';
import { blocksBehindState, liveTailState } from '@/utils/health';
import { formatDateTime, formatRelative, parseTimestamp } from '@/utils/timestamps';


// Segment statuses in ledger order, with their labels
const SEGMENT_STATES = [
  { key: 'pending', label: 'Pending' },
  { key: 'running', label: 'Running' },
  { key: 'done', label: 'Done' },
  { key: 'error', label: 'Failed' },
];







// -----------------------------------------------------------
// ageSeconds
// -----------------------------------------------------------
//
// Seconds since an ISO time (null for none) — the control
// document gives updated_at, the health thresholds want an
// age.
//
// Used by:
//   - LiveBlock (below)
// -----------------------------------------------------------

function ageSeconds(value) {
  const date = parseTimestamp(value);
  return date ? (Date.now() - date.getTime()) / 1000 : null;
}







// -----------------------------------------------------------
// failedSegments
// -----------------------------------------------------------
//
// The failed segments as the object of the retry question
// and of the toast that answers it, in the form English
// wants after the count: singular for exactly one segment,
// plural for every other count, zero included.
//
// Used by:
//   - BackfillBlock (below) — the retry question and its
//     toast
// -----------------------------------------------------------

function failedSegments(count) {
  return Number(count) === 1 ? 'failed segment' : 'failed segments';
}







// -----------------------------------------------------------
// blockCount
// -----------------------------------------------------------
//
// A number of blocks, grouped, with its noun in the form the
// count wants — singular for exactly one block, plural
// otherwise. A live tail is often a single block behind the
// head, so the singular is a common case, not an edge one.
//
// Used by:
//   - LiveBlock (below) — how far the tail is behind
// -----------------------------------------------------------

function blockCount(count) {
  return `${formatNumber(count)} ${Number(count) === 1 ? 'block' : 'blocks'}`;
}







// -----------------------------------------------------------
// Fact
// -----------------------------------------------------------
//
// A small grey label over its value (tabular figures).
//
// Used by:
//   - LiveBlock, BackfillBlock (below)
// -----------------------------------------------------------

function Fact({ label, children, title }) {
  return (
    <div className="min-w-0">
      <div className="text-[12.5px] font-medium text-gray-500">{label}</div>
      <div className="text-sm font-semibold text-gray-800 tabular-nums truncate" title={title}>{children}</div>
    </div>
  );
}







// -----------------------------------------------------------
// SwitchRow
// -----------------------------------------------------------
//
// "Active / Paused" with its switch (on = running). The
// running state says "Active" rather than "Running", which
// the live tail's health chip beside it already uses for a
// healthy tail.
//
// Used by:
//   - LiveBlock, BackfillBlock (below)
// -----------------------------------------------------------

function SwitchRow({ running, onToggle, label }) {
  return (
    <label className="inline-flex items-center gap-2.5 cursor-pointer select-none">
      <IOSSwitch checked={running} onChange={onToggle} slotProps={{ input: { 'aria-label': label } }} />
      <span className={`text-[13px] font-semibold ${running ? 'text-gray-700' : 'text-warn-ink'}`}>
        {running ? 'Active' : 'Paused'}
      </span>
    </label>
  );
}







// -----------------------------------------------------------
// LiveBlock
// -----------------------------------------------------------
//
// The live tail: status chip, the numbers, the last error in
// a red box, and the pause switch (typed confirm to pause).
//
// Used by:
//   - StreamCard (below)
// -----------------------------------------------------------

function LiveBlock({ stream, state, onAction }) {

  const live = state.live;
  const paused = state.paused?.live;
  const tail = liveTailState(live ? { ...live, seconds_since_update: ageSeconds(live.updated_at) } : null);
  const behind = blocksBehindState(live?.blocks_behind);


  const toggle = () => {
    if (paused) {
      onAction({
        title: `Resume the "${stream.label}" live tail?`,
        description: 'The live tail starts recording new chain events again.',
        variant: 'info',
        confirmText: 'Resume',
        path: `/control/streams/${stream.key}/pause`,
        body: { target: 'live', paused: false },
        success: () => `"${stream.label}" live tail resumed`,
      });
      return;
    }
    onAction({
      title: `Pause the "${stream.label}" live tail?`,
      description: 'Real-time recording stops after the current step (up to ~15 s).',
      variant: 'danger',
      confirmText: 'Pause',
      confirmPhrase: stream.key,
      content: (
        <p className="m-0 text-sm text-gray-600">
          While the tail is paused, new {stream.key === 'fills' ? 'fills' : 'market events'} are not recorded and the data
          goes stale. Once resumed, the tail catches up on the blocks it missed.
        </p>
      ),
      path: `/control/streams/${stream.key}/pause`,
      body: { target: 'live', paused: true },
      success: () => `"${stream.label}" live tail paused`,
    });
  };


  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[13px] font-semibold text-gray-700">Live tail</span>
          {paused ? <StatusChip tone="warn" label="Paused" size="small" /> : <StatusChip {...tail} size="small" />}
        </div>
        <SwitchRow running={!paused} onToggle={toggle} label={`"${stream.label}" live tail`} />
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Fact label="Next block">{live ? `#${formatNumber(live.next_block)}` : EMPTY}</Fact>
        <Fact label="Behind" title={behind.text}>
          {live?.blocks_behind === null || live?.blocks_behind === undefined ? 'Unknown' : blockCount(live.blocks_behind)}
        </Fact>
        <Fact label="Updated" title={formatDateTime(live?.updated_at, { seconds: true })}>{formatRelative(live?.updated_at)}</Fact>
        <Fact label="Rows">{formatNumber(live?.rows, { compact: true })}</Fact>
      </div>

      {live?.last_error && (
        <div className="rounded-lg border border-bad/25 bg-bad-soft px-3 py-2 text-xs text-bad-ink font-mono break-words">
          {live.last_error}
        </div>
      )}
    </div>
  );
}







// -----------------------------------------------------------
// BackfillBlock
// -----------------------------------------------------------
//
// The backfill: meter, numbers, segment counts, the newest
// segment errors, the pause switch and the retry button
// (enabled only when segments are in error).
//
// Used by:
//   - StreamCard (below)
// -----------------------------------------------------------

function BackfillBlock({ stream, state, onAction }) {

  const backfill = state.backfill;
  const paused = state.paused?.backfill;
  const errors = backfill?.segments?.error ?? 0;


  const toggle = () => {
    onAction({
      title: paused ? `Resume the "${stream.label}" backfill?` : `Pause the "${stream.label}" backfill?`,
      description: paused
        ? 'The workers start taking the pending segments again.'
        : 'The workers finish their current step and stop; the segments keep their progress.',
      variant: paused ? 'info' : 'warning',
      confirmText: paused ? 'Resume' : 'Pause',
      path: `/control/streams/${stream.key}/pause`,
      body: { target: 'backfill', paused: !paused },
      success: () => (paused ? `"${stream.label}" backfill resumed` : `"${stream.label}" backfill paused`),
    });
  };

  const retry = () => {
    onAction({
      title: `Retry ${formatNumber(errors)} ${failedSegments(errors)}?`,
      description: 'The failed segments go back into the queue with their error count cleared and are picked up at once.',
      variant: 'warning',
      confirmText: 'Retry',
      path: '/control/segments/retry',
      body: { stream: stream.key },
      success: (data) => {
        const reset = data?.reset ?? 0;
        return `Requeued ${formatNumber(reset)} ${failedSegments(reset)}`;
      },
    });
  };


  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[13px] font-semibold text-gray-700">History backfill</span>
          {paused && <StatusChip tone="warn" label="Paused" size="small" />}
        </div>
        <SwitchRow running={!paused} onToggle={toggle} label={`"${stream.label}" backfill`} />
      </div>

      <Meter value={backfill?.percent ?? null} ariaLabel={`${stream.label}: backfill progress`} height={10} />

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <Fact label="Blocks" title={backfill ? `${formatNumber(backfill.blocks_done)} / ${formatNumber(backfill.blocks_total)}` : undefined}>
          {backfill ? `${formatNumber(backfill.blocks_done, { compact: true })} / ${formatNumber(backfill.blocks_total, { compact: true })}` : EMPTY}
        </Fact>
        <Fact label="Rows">{formatNumber(backfill?.rows, { compact: true })}</Fact>
        <Fact label="Workers">{formatNumber(backfill?.workers)}</Fact>
        <Fact label="Segments">{formatNumber((backfill?.segments?.pending ?? 0) + (backfill?.segments?.running ?? 0))} left</Fact>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          {SEGMENT_STATES.map(({ key, label }) => {
            const count = backfill?.segments?.[key] ?? 0;
            const alarming = key === 'error' && count > 0;
            return (
              <span key={key} className={`rounded-md px-2 py-0.5 text-[11px] font-semibold tabular-nums ${alarming ? 'bg-bad-soft text-bad-ink' : 'bg-gray-100 text-gray-600'}`}>
                {label} {formatNumber(count)}
              </span>
            );
          })}
        </div>
        <Button size="small" variant="outlined" startIcon={<ReplayRoundedIcon />} disabled={errors === 0} onClick={retry}>
          Retry failed
        </Button>
      </div>

      {backfill?.errors?.length > 0 && (
        <ul className="m-0 p-0 list-none flex flex-col gap-1.5">
          {backfill.errors.map((segment) => (
            <li key={segment.start_block} className="rounded-lg border border-bad/25 bg-bad-soft px-3 py-2 text-xs">
              <div className="font-semibold text-bad-ink tabular-nums">
                Segment from #{formatNumber(segment.start_block)} (stopped at #{formatNumber(segment.next_block)})
              </div>
              <div className="mt-0.5 font-mono text-gray-700 break-words">{segment.error}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}







// -----------------------------------------------------------
// StreamCard
// -----------------------------------------------------------
//
// One stream: name + what it carries, the live half, a
// divider, the backfill half.
//
// Used by:
//   - StreamsPanel (below) — one per stream
// -----------------------------------------------------------

function StreamCard({ stream, state, onAction }) {
  return (
    <div className="min-w-0 rounded-xl border border-gray-200 p-4 flex flex-col gap-4">
      <div>
        <div className="text-[15px] font-semibold text-gray-900">{stream.label}</div>
        <div className="text-xs text-gray-500">{stream.description}</div>
      </div>

      {state ? (
        <>
          <LiveBlock stream={stream} state={state} onAction={onAction} />
          <div className="border-t border-gray-100" />
          <BackfillBlock stream={stream} state={state} onAction={onAction} />
        </>
      ) : (
        <div className="text-sm text-gray-400">{EMPTY}</div>
      )}
    </div>
  );
}







// -----------------------------------------------------------
// StreamsPanel (default export)
// -----------------------------------------------------------
//
// `overview` is the control overview document; `onAction`
// is the page's useControlAction.
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function StreamsPanel({ overview, onAction }) {
  return (
    <Panel
      title="Streams"
      subtitle="Live chain streams and the V2-era backfill; a pause takes effect after the current step"
    >
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {STREAMS.map((stream) => (
          <StreamCard key={stream.key} stream={stream} state={overview?.streams?.[stream.key]} onAction={onAction} />
        ))}
      </div>
    </Panel>
  );
}
