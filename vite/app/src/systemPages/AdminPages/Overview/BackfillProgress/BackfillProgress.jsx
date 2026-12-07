// -----------------------------------------------------------
//  [*] Overview — BackfillProgress
//
//  The V2-era chain rebuild, per stream: a progress meter
//  (blocks done / total), rows written, the segment ledger
//  by status (pending / running / done / error — errors in
//  red), and a live speed + time-left estimate.
//
//  A note at the bottom says what an unfinished backfill
//  means for the data (V2-era statistics incomplete,
//  compression paused on purpose).
//
//  The estimate is measured, not assumed: the component
//  remembers the first health sample it saw and compares
//  every later one against it, so the speed is the average
//  over however long this page has been open (shown only
//  after a minute of observation — a single 100-block step
//  would make any shorter window meaningless). It restarts
//  when the page is opened again. A stream the document does
//  not carry (the down document, the first load) claims no
//  measurement at all.
//
//  Split into (root component last):
//
//    MIN_OBSERVATION_MS — how long before a speed is shown
//    SEGMENT_STATES     — ledger statuses and their labels
//    useBlockRate       — blocks/s since the first sample
//    SegmentChips       — the four status counts
//    StreamProgress     — one stream's block
//    BackfillProgress   — the panel (default export)
//
//  Used by:
//    - Overview
// -----------------------------------------------------------

import { useRef } from 'react';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';

import Panel from '@/components/Admin/Widget/Panel';
import Meter from '@/components/Other/Meter/Meter';
import { STREAMS } from '@/utils/constants';
import { EMPTY, formatNumber } from '@/utils/format';
import { formatDuration } from '@/utils/timestamps';


// A speed needs at least this much observed time behind it
const MIN_OBSERVATION_MS = 60 * 1000;

// Segment statuses in ledger order, with their labels
const SEGMENT_STATES = [
  { key: 'pending', label: 'Pending' },
  { key: 'running', label: 'Running' },
  { key: 'done', label: 'Done' },
  { key: 'error', label: 'Errors' },
];







// -----------------------------------------------------------
// useBlockRate
// -----------------------------------------------------------
//
// The rate (blocks/s) and the seconds left of one stream,
// from the first and the latest sample of this page visit;
// both null until MIN_OBSERVATION_MS has passed or while
// nothing moved.
//
// Used by:
//   - StreamProgress (below)
// -----------------------------------------------------------

function useBlockRate(blocksDone, blocksTotal) {

  const first = useRef(null);
  const now = Date.now();

  if (blocksDone !== null && blocksDone !== undefined && first.current === null) {
    first.current = { at: now, blocks: blocksDone };
  }


  if (!first.current || blocksDone === null || blocksDone === undefined) return { rate: null, secondsLeft: null };

  const elapsed = now - first.current.at;
  const moved = blocksDone - first.current.blocks;
  if (elapsed < MIN_OBSERVATION_MS || moved <= 0) return { rate: null, secondsLeft: null };

  const rate = moved / (elapsed / 1000);
  return { rate, secondsLeft: (blocksTotal - blocksDone) / rate };
}







// -----------------------------------------------------------
// SegmentChips
// -----------------------------------------------------------
//
// One small counter per segment state of SEGMENT_STATES
// (Pending, Running, Done, Errors), each its label and
// count; a non-zero error count turns red.
//
// Used by:
//   - StreamProgress (below)
// -----------------------------------------------------------

function SegmentChips({ segments }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {SEGMENT_STATES.map(({ key, label }) => {
        const count = segments?.[key] ?? 0;
        const alarming = key === 'error' && count > 0;
        return (
          <span
            key={key}
            className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold tabular-nums
              ${alarming ? 'bg-bad-soft text-bad-ink' : 'bg-gray-100 text-gray-600'}`}
          >
            {label} <span className={alarming ? 'text-bad-ink' : 'text-gray-900'}>{formatNumber(count)}</span>
          </span>
        );
      })}
    </div>
  );
}







// -----------------------------------------------------------
// StreamProgress
// -----------------------------------------------------------
//
// One stream: name + what it carries, the meter, the counts
// and the measured speed / time left — dashes and no speed
// line while the document carries no backfill for it.
//
// Used by:
//   - BackfillProgress (below) — one per stream
// -----------------------------------------------------------

function StreamProgress({ label, description, backfill }) {

  const { rate, secondsLeft } = useBlockRate(backfill?.blocks_done, backfill?.blocks_total);
  const done = backfill && backfill.blocks_total > 0 && backfill.blocks_done >= backfill.blocks_total;

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <div>
          <span className="text-sm font-semibold text-gray-800">{label}</span>
          <span className="ml-2 text-xs text-gray-500">{description}</span>
        </div>
        <SegmentChips segments={backfill?.segments} />
      </div>

      <Meter value={backfill?.percent ?? null} tone={done ? 'good' : 'primary'} ariaLabel={`${label}: backfill progress`} height={6} />

      <div className="flex flex-wrap justify-between gap-x-4 gap-y-0.5 text-xs text-gray-500 tabular-nums">
        <span>
          {backfill ? `${formatNumber(backfill.blocks_done)} / ${formatNumber(backfill.blocks_total)} blocks` : EMPTY}
          {backfill && ` · ${formatNumber(backfill.rows_written, { compact: true })} rows`}
        </span>
        <span>
          {backfill && (done
            ? 'Backfill complete'
            : rate
              ? `${formatNumber(rate, { digits: 1 })} blocks/s · ~${formatDuration(secondsLeft, { short: true })} left`
              : 'Measuring the speed…')}
        </span>
      </div>
    </div>
  );
}







// -----------------------------------------------------------
// BackfillProgress (default export)
// -----------------------------------------------------------
//
// `health` is the /health document; streams missing from it
// (the down document) show empty meters, dashes and no
// speed.
//
// Used by:
//   - Overview
// -----------------------------------------------------------

export default function BackfillProgress({ health, className = '' }) {
  return (
    <Panel
      title="History backfill"
      subtitle="Rebuilding the V2 era (since 2026-04-28) from the Polygon chain"
      className={`flex flex-col ${className}`}
      bodyClassName="flex-1 flex flex-col"
    >
      <div className="flex flex-col gap-6">
        {STREAMS.map((stream) => (
          <StreamProgress
            key={stream.key}
            label={stream.label}
            description={stream.description}
            backfill={health?.streams?.[stream.key]?.backfill ?? null}
          />
        ))}
      </div>

      {/* Why it matters — sits at the bottom of the stretched panel */}
      <p className="m-0 mt-auto pt-5 flex gap-2 text-xs leading-relaxed text-gray-500">
        <InfoOutlinedIcon sx={{ fontSize: 16 }} className="shrink-0 mt-px text-gray-400" />
        <span>
          While the backfill runs, the V2-era fills and the statistics built on them are incomplete, and fill
          compression is paused on purpose. Market discovery goes first — the fills never get ahead of the known markets.
        </span>
      </p>
    </Panel>
  );
}
