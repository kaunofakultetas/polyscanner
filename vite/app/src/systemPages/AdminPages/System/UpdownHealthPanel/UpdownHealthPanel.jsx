// -----------------------------------------------------------
//  [*] System — UpdownHealthPanel
//
//  The live crypto up/down pipeline at a glance:
//
//    GET /django/api/updown/health?hours=24   (cached 60 s)
//
//  The answer carries status (ok or degraded), the problems,
//  time and hours, coverage (markets, registered,
//  registered_share, by_method, ambiguous, pending), the
//  unknown_creators, lead (median_s, expected_s, drift_s,
//  windows), proxy_agreement per horizon (windows, agree,
//  share), resolution per horizon (windows, off — resolved
//  before their end or over 30 min after it; missing from
//  answers of before 2026-10-27), the feed per symbol
//  (asset, venue, last, lag_s, stale), daemon (alive,
//  last_beat_at, connections, rows_written, repairs) and
//  jobs — per job name its status, started_at and
//  finished_at, or null.
//
//  Status chip in the header, the problems (if any) in a warn
//  banner — the monitor's known sentences reworded in the
//  page's terms (horizon labels, grouped numbers, the true
//  minus), any other one as sent — then six compact blocks,
//  flowed in columns: identification coverage (+ unlabelled
//  creators), the creation lead's drift from 86,033 s,
//  Binance-proxy vs chain-outcome agreement per horizon, the
//  resolution timing per horizon (when the answer has it),
//  the reference feed + its daemon, and the two up/down
//  jobs. Polled every 60 s.
//
//  Split into (root component last):
//
//    POLL_SECONDS      — the refresh interval
//    PROBLEMS          — the monitor's sentences, reworded
//    problemText       — one problem reworded (or as sent)
//    countOf           — a count with its noun, singular or
//                        plural
//    Block             — one titled block
//    Line              — one label / value line of a block
//    UpdownHealthPanel — the panel (default export)
//
//  Used by:
//    - System
// -----------------------------------------------------------

import { Alert } from '@mui/material';

import Panel from '@/components/Admin/Widget/Panel';
import HexId from '@/components/Other/HexId/HexId';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import UpdownFeed from '@/components/Other/UpdownFeed/UpdownFeed';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { JOB_STATUSES, UPDOWN_METHODS } from '@/utils/constants';
import { EMPTY, formatNumber, formatPercent } from '@/utils/format';
import { formatDateTime, formatDuration, formatRelative } from '@/utils/timestamps';
import { HORIZONS, horizonLabel } from '@/systemPages/AdminPages/Edges/edgeLabels';


// The API caches 60 s; re-read at the same pace (s)
const POLL_SECONDS = 60;

// The sentences of updown/monitors.py, matched and reworded
// in the page's terms; countOf is a hoisted function
// declaration, so the table can sit up here with the data
const PROBLEMS = [
  [/^no crypto-resolver market identified in the last (\d+) h$/, (m) => `No Up/Down market identified in the last ${m[1]} h`],
  [/^(\d+) of (\d+) markets of the last (\d+) h lack a registered creator$/, (m) => `No registered creator for ${m[1]} of ${m[2]} markets created in the last ${m[3]} h`],
  [/^(\d+) unlabelled creator\(s\) active in the last (\d+) h$/, (m) => `${countOf(m[1], 'unknown creator')} active in the last ${m[2]} h`],
  [/^median creation lead drifted ([+-]\d+) s from (\d+)$/, (m) => `The median creation lead drifted ${m[1].replace('-', '−')} s from ${formatNumber(Number(m[2]))} s`],
  [/^(\S+) Binance proxy agrees with only (\d+)\/(\d+) outcomes of (.+)$/, (m) => `${horizonLabel(m[1])}: the Binance proxy agrees with only ${m[2]} of ${m[3]} outcomes of ${m[4]}`],
  [/^(\S+) (\S+): Binance proxy agrees with only (\d+)\/(\d+) outcomes of (.+)$/, (m) => `${horizonLabel(m[1])} ${m[2]}: the Binance proxy agrees with only ${m[3]} of ${m[4]} outcomes of ${m[5]}`],
  [/^(\d+) of (\d+) (\S+) windows of the last (\d+) h resolved before their end or more than (\d+) min after it$/, (m) => `${horizonLabel(m[3])}: ${m[1]} of ${m[2]} windows of the last ${m[4]} h resolved before their end or over ${m[5]} min after it`],
  [/^reference feed (\S+) is stale \((.+)\)$/, (m) => `The Binance feed ${m[1]} is stale (${m[2]})`],
  [/^the polyscanner-reference daemon has not reported in the last minute$/, () => 'The Binance daemon (polyscanner-reference) has not reported in the last minute'],
  [/^the last (\S+) run failed$/, (m) => `The last ${m[1]} run failed`],
];







// -----------------------------------------------------------
// problemText
// -----------------------------------------------------------
//
// One problem of the health document reworded, or null when
// the sentence is not one of PROBLEMS (shown as sent).
//
// Used by:
//   - UpdownHealthPanel (below) — the problems banner
// -----------------------------------------------------------

function problemText(problem) {
  for (const [pattern, text] of PROBLEMS) {
    const match = pattern.exec(problem);
    if (match) return text(match);
  }
  return null;
}







// -----------------------------------------------------------
// countOf
// -----------------------------------------------------------
//
// A count, grouped, with its noun — singular for exactly
// one, plural for every other count. The plural adds an "s",
// which holds for every noun the panel counts.
//
// Used by:
//   - PROBLEMS (above) — the unknown creators
//   - UpdownHealthPanel (below) — a creator's markets, a
//     connection's reconnects
// -----------------------------------------------------------

function countOf(count, noun) {
  return `${formatNumber(count)} ${Number(count) === 1 ? noun : `${noun}s`}`;
}







// -----------------------------------------------------------
// Block
// -----------------------------------------------------------
//
// A titled group of lines in a soft grey box; never split
// across the panel's columns.
//
// Used by:
//   - UpdownHealthPanel (below)
// -----------------------------------------------------------

function Block({ title, children }) {
  return (
    <div className="mb-3 break-inside-avoid rounded-xl border border-gray-100 bg-gray-50/60 px-3.5 py-3 min-w-0">
      <div className="mb-1.5 text-[13px] font-semibold text-gray-800">{title}</div>
      <div className="flex flex-col gap-1 text-[13px]">{children}</div>
    </div>
  );
}







// -----------------------------------------------------------
// Line
// -----------------------------------------------------------
//
// Label left, value right.
//
// Used by:
//   - UpdownHealthPanel (below)
// -----------------------------------------------------------

function Line({ label, children }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="text-gray-600">{label}</span>
      <span className="min-w-0 text-right font-semibold text-gray-900 tabular-nums">{children}</span>
    </div>
  );
}







// -----------------------------------------------------------
// UpdownHealthPanel (default export)
// -----------------------------------------------------------
//
// `className` places it in the System grid.
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function UpdownHealthPanel({ className = '' }) {

  const { data, loadingData, error, refetch } = useFetchData(apiUrl('/updown/health', { hours: 24 }), POLL_SECONDS);
  const status = data?.status === 'ok'
    ? { tone: 'good', label: 'Operational' }
    : data ? { tone: 'warn', label: 'Degraded' } : null;


  const coverage = data?.coverage ?? {};
  const lead = data?.lead ?? {};
  const daemon = data?.daemon ?? {};
  const rank = (horizon) => {
    const index = HORIZONS.findIndex((h) => h.value === horizon);
    return index < 0 ? HORIZONS.length : index;
  };
  const agreement = Object.entries(data?.proxy_agreement ?? {}).sort(([a], [b]) => rank(a) - rank(b));
  const resolution = data?.resolution ? Object.entries(data.resolution).sort(([a], [b]) => rank(a) - rank(b)) : null;
  const connections = Object.entries(daemon.connections ?? {});
  const jobs = Object.entries(data?.jobs ?? {});


  return (
    <Panel
      title="Crypto Up/Down monitoring"
      subtitle={`Market identification, the Binance feed and their jobs · ${data?.hours ?? 24} h`}
      actions={status && <StatusChip tone={status.tone} label={status.label} title={data?.time ? `Checked ${formatDateTime(data.time, { seconds: true })}` : undefined} />}
      className={className}
    >
      {!data && loadingData && <PageLoading minHeight={140} />}
      {!data && error && <QueryError error={error} onRetry={refetch} />}

      {data && (
        <div className="flex flex-col gap-3">
          {data.problems?.length > 0 && (
            <Alert severity="warning" sx={{ borderRadius: '12px' }}>
              <ul className="m-0 pl-4 list-disc">
                {data.problems.map((problem) => <li key={problem}>{problemText(problem) ?? problem}</li>)}
              </ul>
            </Alert>
          )}

          <div className="columns-1 md:columns-2 2xl:columns-3 gap-3 -mb-3">
            <Block title="Identification">
              <Line label="Markets created">{formatNumber(coverage.markets)}</Line>
              <Line label="Identified">{formatNumber(coverage.registered)} · {formatPercent(coverage.registered_share, { digits: 1 })}</Line>
              <Line label="Ambiguous start">{formatNumber(coverage.ambiguous)}</Line>
              <Line label="Pending">{formatNumber(coverage.pending)}</Line>
              {Object.entries(coverage.by_method ?? {}).map(([method, count]) => (
                <Line key={method} label={`· ${UPDOWN_METHODS[method] ?? method}`}>{formatNumber(count)}</Line>
              ))}
              <Line label="Unknown creators">{formatNumber(data.unknown_creators?.length ?? 0)}</Line>
              {(data.unknown_creators ?? []).slice(0, 3).map((creator) => (
                <span key={creator.sender} className="flex items-center justify-between gap-2 text-[12px]">
                  <HexId value={creator.sender} explorer="address" />
                  <span className="text-gray-500">{creator.horizon ? horizonLabel(creator.horizon) : 'horizon unknown'} · {countOf(creator.markets, 'market')}</span>
                </span>
              ))}
            </Block>

            <Block title="Creation lead">
              <Line label="Median">{lead.median_s === null || lead.median_s === undefined ? EMPTY : formatDuration(lead.median_s)}</Line>
              <Line label="Expected">{formatDuration(lead.expected_s)}</Line>
              <Line label="Drift">{lead.drift_s === null || lead.drift_s === undefined ? EMPTY : `${lead.drift_s > 0 ? '+' : lead.drift_s < 0 ? '−' : ''}${Math.abs(lead.drift_s)} s`}</Line>
              <Line label="Windows">{formatNumber(lead.windows)}</Line>
            </Block>

            <Block title="Binance proxy vs outcome · 6 h">
              {agreement.length === 0 && <span className="text-gray-500">No resolved windows yet</span>}
              {agreement.map(([horizon, row]) => (
                <Line key={horizon} label={horizonLabel(horizon)}>
                  {formatPercent(row.share, { digits: 1 })} <span className="font-normal text-gray-500">({formatNumber(row.agree)} / {formatNumber(row.windows)})</span>
                </Line>
              ))}
            </Block>

            {resolution && (
              <Block title={`Resolution timing · ${data.hours ?? 24} h`}>
                {resolution.length === 0 && <span className="text-gray-500">No resolved windows yet</span>}
                {resolution.map(([horizon, row]) => (
                  <Line key={horizon} label={horizonLabel(horizon)}>
                    {row.off ? `${formatNumber(row.off)} off` : 'on time'} <span className="font-normal text-gray-500">({formatNumber(row.windows)} windows)</span>
                  </Line>
                ))}
              </Block>
            )}

            <Block title="Binance feed">
              <Line label="Daemon">{daemon.alive ? <StatusChip tone="good" label="Alive" size="small" /> : <StatusChip tone="bad" label="Silent" size="small" />}</Line>
              <Line label="Last heartbeat">{formatRelative(daemon.last_beat_at)}</Line>
              {connections.map(([venue, conn]) => (
                <div key={venue} className="flex flex-col">
                  <Line label={venue === 'perp' ? 'Futures (perp)' : venue === 'spot' ? 'Spot' : venue}>
                    {conn?.connected ? 'connected' : 'disconnected'} · {countOf(conn?.reconnects, 'reconnect')}
                  </Line>
                  {conn?.last_error && <span className="text-right text-[11px] text-gray-500 break-words">last error: {conn.last_error}</span>}
                </div>
              ))}
              <Line label="Rows written">{formatNumber(daemon.rows_written, { compact: true })}</Line>
              <Line label="Repairs">{formatNumber(daemon.repairs)}</Line>
              <div className="pt-1"><UpdownFeed feed={data.feed} /></div>
            </Block>

            <Block title="Jobs">
              {jobs.length === 0 && <span className="text-gray-500">{EMPTY}</span>}
              {jobs.map(([name, run]) => {
                const state = run ? JOB_STATUSES[run.status] ?? { label: run.status, tone: 'neutral' } : { label: 'Not run yet', tone: 'neutral' };
                return (
                  <div key={name} className="flex flex-col gap-0.5 border-b border-gray-100 pb-1 last:border-b-0">
                    <span className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[12px] text-gray-700">{name}</span>
                      <StatusChip tone={state.tone} label={state.label} size="small" />
                    </span>
                    {run && <span className="text-[11px] text-gray-500">started {formatRelative(run.started_at)}{run.finished_at ? ` · finished ${formatRelative(run.finished_at)}` : ''}</span>}
                  </div>
                );
              })}
            </Block>
          </div>
        </div>
      )}
    </Panel>
  );
}
