// -----------------------------------------------------------
//  [*] Edges — UpdownWindow (route /edges/crypto-updown/window/:conditionId)
//
//  One crypto up/down window: how the Binance fair value and
//  the market price moved through it, and how it resolved.
//
//    GET /django/api/updown/windows/<condition_id>?step=
//
//  The answer carries the window (condition_id, asset,
//  horizon, start, end, method, confidence, ambiguous,
//  creator, created_block, created_at), its params (symbol,
//  sigma, k, eps, noise_bp — or null), s_open, step, fills,
//  the series of points (t, t_rem, s, sigma, fv, fv_cal,
//  p_last, age_s, gap) and the outcome (resolved,
//  winning_index, up, resolved_at, proxy_up, proxy_move_bp,
//  agrees).
//
//  The API's step is kept (1 s; 10 s for 4 h windows). While
//  the window is open the page re-reads it every 5 s, after
//  the end every minute until the outcome is on chain, then
//  never. The main chart puts FV_cal and the market's last
//  price on one probability axis, the outcome marked as a
//  line at 1 (Up) or 0 (Down); a second chart shows the
//  Binance price against the open level. An ambiguous start
//  (the window may be the neighbouring slot) is flagged in
//  the heading and the takeaway, and the fair value and gap
//  are de-emphasised (faded tiles, dashed FV line); a market
//  price older than UPDOWN_STALE_PRICE_S (10 s) at the latest
//  point fades the gap tile and says so in the takeaway.
//  Information, not a trade signal — the note says so.
//
//  Split into (root component last):
//
//    POLL_OPEN / POLL_SETTLING — refresh intervals (s)
//    Breadcrumb   — "Edges › Crypto Up/Down › Window"
//    elapsedFormat — seconds into the window as m:ss / h:mm
//    readPath     — the chart takeaway
//    OutcomeChip  — resolved Up / Down, or waiting
//    unpricedReason — why a window has no FV parameters
//    WindowDetails — ids, identification, parameters
//    UpdownWindow — the page itself (default export)
//
//  Used by:
//    - App.jsx — route /edges/crypto-updown/window/:conditionId
//      (the old /langas/ path redirects there)
// -----------------------------------------------------------

import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import ChevronRightRoundedIcon from '@mui/icons-material/ChevronRightRounded';
import FlagRoundedIcon from '@mui/icons-material/FlagRounded';
import SearchOffRoundedIcon from '@mui/icons-material/SearchOffRounded';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import Panel from '@/components/Admin/Widget/Panel';
import StatTile from '@/components/Admin/Widget/StatTile';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import LineChart from '@/components/Charts/LineChart/LineChart';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import HexId from '@/components/Other/HexId/HexId';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import QueryError from '@/components/Other/QueryError/QueryError';
import RefreshStamp from '@/components/Other/RefreshStamp/RefreshStamp';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import UpdownFlags from '@/components/Other/UpdownFlags/UpdownFlags';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl, isConditionId, normalizeHex } from '@/utils/api';
import { UPDOWN_METHODS, UPDOWN_STALE_PRICE_S } from '@/utils/constants';
import { EMPTY, formatNumber, formatPercent, formatPp, formatPrice } from '@/utils/format';
import { formatAgo, formatDateTime, formatDuration, parseTimestamp } from '@/utils/timestamps';
import { horizonLabel } from '../edgeLabels';


// Re-read interval while the window is open (s)
const POLL_OPEN = 5;

// … and after its end, until the outcome is on chain (s)
const POLL_SETTLING = 60;

// The horizons the backend prices (updown/fairvalue.py
// PRICED_HORIZONS): the hourly and daily series are
// identified, not priced
const PRICED_HORIZONS = ['5m', '15m', '4h'];







// -----------------------------------------------------------
// Breadcrumb
// -----------------------------------------------------------
//
// Back to the edges section and the crypto up/down page.
//
// Used by:
//   - UpdownWindow (below)
// -----------------------------------------------------------

function Breadcrumb() {
  return (
    <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-[13px] text-gray-500 mb-1">
      <Link to="/edges" className="no-underline text-primary hover:underline">Edges</Link>
      <ChevronRightRoundedIcon sx={{ fontSize: 16 }} />
      <Link to="/edges/crypto-updown#live" className="no-underline text-primary hover:underline">Crypto Up/Down</Link>
      <ChevronRightRoundedIcon sx={{ fontSize: 16 }} />
      <span>Window</span>
    </nav>
  );
}







// -----------------------------------------------------------
// elapsedFormat
// -----------------------------------------------------------
//
// A formatter for seconds into a window: "m:ss" for windows
// up to an hour, "h:mm" for longer ones.
//
// Used by:
//   - UpdownWindow (below) — both charts' x-axis
// -----------------------------------------------------------

function elapsedFormat(length) {
  return (seconds) => {
    const value = Math.max(0, Math.round(Number(seconds)));
    if (length > 3600) return `${Math.floor(value / 3600)}:${String(Math.floor((value % 3600) / 60)).padStart(2, '0')}`;
    return `${Math.floor(value / 60)}:${String(value % 60).padStart(2, '0')}`;
  };
}







// -----------------------------------------------------------
// readPath
// -----------------------------------------------------------
//
// The chart in one sentence: the latest fair value against
// the market's last price (the gap's direction — or that the
// price is too old for the gap to mean anything), then the
// outcome and whether the Binance proxy agreed — prefixed by
// a warning when the start is ambiguous.
//
// Used by:
//   - UpdownWindow (below)
// -----------------------------------------------------------

function readPath(doc, last) {

  if (!last) return null;
  const parts = [];
  if (doc.window?.ambiguous) parts.push('Ambiguous window start — the fair value may be computed from the wrong open.');

  const now = `Latest point: fair value ${formatPrice(last.fv_cal)}, market ${formatPrice(last.p_last)}`;
  if (last.gap === null || last.gap === undefined) parts.push(`${now}.`);
  else if (last.age_s > UPDOWN_STALE_PRICE_S) parts.push(`${now} — the gap is ${formatPp(last.gap, { signed: true })}, but the market price was ${formatDuration(last.age_s)} old at that moment, so the gap means nothing.`);
  else parts.push(`${now} — the gap is ${formatPp(last.gap, { signed: true })}${Math.abs(last.gap) >= 0.01 ? (last.gap > 0 ? ', so "Up" is cheap.' : ', so "Up" is expensive.') : '.'}`);

  const outcome = doc.outcome;
  if (outcome?.resolved) {
    const proxy = outcome.agrees === null || outcome.agrees === undefined ? '' : outcome.agrees ? ' The Binance proxy agrees.' : ' The Binance proxy disagrees.';
    parts.push(`Resolved: ${outcome.up ? '"Up"' : '"Down"'}.${proxy}`);
  }
  return parts.join(' ');
}







// -----------------------------------------------------------
// OutcomeChip
// -----------------------------------------------------------
//
// The window's state: open, ended and waiting for the chain,
// or resolved Up / Down.
//
// Used by:
//   - UpdownWindow (below) — heading and outcome tile
// -----------------------------------------------------------

function OutcomeChip({ outcome, ended }) {

  if (outcome?.resolved) return <StatusChip tone="good" label={`Resolved: ${outcome.up ? 'Up' : 'Down'}`} icon={FlagRoundedIcon} />;
  if (ended) return <StatusChip tone="info" label="Ended — awaiting resolution" />;
  return <StatusChip tone="info" label="In progress" />;
}







// -----------------------------------------------------------
// unpricedReason
// -----------------------------------------------------------
//
// Why a window comes without fair-value parameters: its
// horizon is one the backend does not price (the hourly and
// daily series), or its asset or start is not known yet.
//
// Used by:
//   - WindowDetails (below) — the parameters row
// -----------------------------------------------------------

function unpricedReason(horizon) {
  if (horizon && !PRICED_HORIZONS.includes(horizon)) {
    return `Not priced — the fair value covers the 5 min, 15 min and 4 h windows, not ${horizonLabel(horizon)} ones`;
  }
  return 'The window is not priced (unknown asset or start)';
}







// -----------------------------------------------------------
// WindowDetails
// -----------------------------------------------------------
//
// The facts under the charts: ids (market page, creator on
// Polygonscan), when it was created, how its asset and
// window were identified, the FV parameters and the outcome
// details.
//
// Used by:
//   - UpdownWindow (below)
// -----------------------------------------------------------

function WindowDetails({ doc }) {

  const info = doc.window ?? {};
  const params = doc.params;
  const outcome = doc.outcome ?? {};

  const rows = [
    ['Market', <HexId key="m" value={info.condition_id} to={`/markets/${info.condition_id}`} />],
    ['Creator', info.creator ? <HexId key="c" value={info.creator} explorer="address" /> : EMPTY],
    ['Created', `${formatDateTime(info.created_at, { seconds: true })} · block ${formatNumber(info.created_block)}`],
    ['Identification', `${UPDOWN_METHODS[info.method] ?? info.method ?? EMPTY} · confidence ${formatPercent(info.confidence, { digits: info.confidence > 0.99 ? 2 : 0 })}${info.ambiguous ? ' · ambiguous start' : ''}`],
    ['Parameters', params ? `${params.symbol} · σ ${params.sigma} · k ${params.k} · ε ${params.eps} · noise ${params.noise_bp} bp` : unpricedReason(info.horizon)],
    ['Open level S_open', doc.s_open === null || doc.s_open === undefined ? EMPTY : formatNumber(doc.s_open, { digits: 6 })],
    ['Points', `${formatNumber(doc.series?.length)} · every ${doc.step} s · maker fills in the window: ${formatNumber(doc.fills)}`],
    ['Resolution', outcome.resolved ? `${outcome.up ? 'Up' : 'Down'} · ${formatDateTime(outcome.resolved_at)}` : 'Not resolved yet'],
    ['Binance proxy', outcome.proxy_up === null || outcome.proxy_up === undefined ? EMPTY : `${outcome.proxy_up ? 'Up' : 'Down'} · move ${formatNumber(outcome.proxy_move_bp, { digits: 2 })} bp${outcome.agrees === null || outcome.agrees === undefined ? '' : outcome.agrees ? ' · agrees' : ' · disagrees'}`],
  ];

  return (
    <Panel title="Window details">
      <dl className="m-0 grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-2 text-[13px]">
        {rows.map(([label, value]) => (
          <div key={label} className="flex flex-col sm:flex-row sm:items-baseline gap-0.5 sm:gap-3 border-b border-gray-100 pb-1.5">
            <dt className="shrink-0 sm:w-[150px] text-gray-500">{label}</dt>
            <dd className="m-0 min-w-0 break-words text-gray-800">{value}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  );
}







// -----------------------------------------------------------
// UpdownWindow (default export)
// -----------------------------------------------------------
//
// Validates the id, loads the series (re-reading it on the
// schedule above — each answer sets the next interval), lays
// out heading, tiles, the two charts and the details.
//
// Used by:
//   - App.jsx — route /edges/crypto-updown/window/:conditionId
// -----------------------------------------------------------

export default function UpdownWindow() {

  const { conditionId: rawId } = useParams();
  const conditionId = normalizeHex(rawId);
  const valid = isConditionId(conditionId);

  const endpoint = valid ? apiUrl(`/updown/windows/${conditionId}`) : null;
  const [interval, setPollInterval] = useState(POLL_OPEN);
  const { data: doc, error, refetch, updatedAt } = useFetchData(endpoint, interval, true);

  const endAt = parseTimestamp(doc?.window?.end);
  const ended = endAt ? Date.now() >= endAt.getTime() : false;
  const resolved = Boolean(doc?.outcome?.resolved);


  // Each answer sets the next schedule: open → 5 s, ended →
  // 60 s until resolved, resolved → stop
  useEffect(() => {
    if (!doc) return;
    setPollInterval(!ended ? POLL_OPEN : resolved ? null : POLL_SETTLING);
  }, [doc, ended, resolved]);


  if (!valid || error?.response?.status === 404) {
    return (
      <AdminPageLayout>
        <Breadcrumb />
        <EmptyState icon={SearchOffRoundedIcon} title={valid ? 'Window not found' : 'Invalid market identifier'}>
          {valid ? 'This condition id is not among the identified Up/Down windows.' : 'A market condition id must be "0x" followed by 64 hexadecimal characters.'}
        </EmptyState>
      </AdminPageLayout>
    );
  }

  if (!doc) {
    return (
      <AdminPageLayout>
        <Breadcrumb />
        {error ? <QueryError error={error} onRetry={refetch} /> : <PageLoading label="Loading the window…" minHeight={360} />}
      </AdminPageLayout>
    );
  }


  const info = doc.window ?? {};
  const start = parseTimestamp(info.start);
  const length = start && endAt ? (endAt - start) / 1000 : 300;
  const points = (doc.series ?? []).map((point) => ({ ...point, elapsed: length - point.t_rem }));
  const last = [...points].reverse().find((point) => point.fv_cal !== null && point.fv_cal !== undefined) ?? points[points.length - 1];
  const lastPrice = [...points].reverse().find((point) => point.p_last !== null && point.p_last !== undefined);
  const lastS = [...points].reverse().find((point) => point.s !== null && point.s !== undefined);
  const move = doc.s_open && lastS ? (lastS.s / doc.s_open - 1) * 10000 : null;
  const outcome = doc.outcome ?? {};
  const xFormat = elapsedFormat(length);
  const time = (value) => formatDateTime(value).slice(11);
  // The heading leaves out what the identification could not
  // place — horizonLabel hands a missing horizon back as it
  // got it, and missing times would leave a lone dash — so
  // an unplaced window is headed just "Unknown"
  const span = start || endAt ? `${time(info.start)}–${time(info.end)}` : null;
  const title = [info.asset ?? 'Unknown', info.horizon ? horizonLabel(info.horizon) : null, span].filter(Boolean).join(' · ');
  const outcomeLine = outcome.resolved ? { y: outcome.up ? 1 : 0, label: `Outcome: ${outcome.up ? 'Up' : 'Down'}` } : { y: 0.5, label: '50%' };
  const faded = info.ambiguous ? 'opacity-45' : '';
  const stale = last?.age_s > UPDOWN_STALE_PRICE_S;
  const gapSub = info.ambiguous ? 'Unreliable — ambiguous start'
    : stale ? `Unreliable — the market price is ${formatDuration(last.age_s)} old`
      : 'Fair value − market; positive — "Up" is cheap';


  return (
    <AdminPageLayout>
      <Breadcrumb />
      <PageTitle title={title} subtitle={`Crypto Up/Down window · ${formatDateTime(info.start)} – ${formatDateTime(info.end)}`} documentTitle={title}>
        <OutcomeChip outcome={outcome} ended={ended} />
        {info.ambiguous && <UpdownFlags flags={['ambiguous_start']} size="medium" />}
        {interval && <RefreshStamp updatedAt={updatedAt} every={interval} />}
      </PageTitle>

      <div className="flex flex-col gap-4">
        {error && <QueryError error={error} onRetry={refetch} />}

        <div className="grid grid-cols-1 min-[480px]:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5 gap-x-6 gap-y-5">
          <StatTile label="Fair value" value={<span className={faded}>{formatPrice(last?.fv_cal)}</span>} sub={info.ambiguous ? 'Unreliable — ambiguous start' : 'Binance FV_cal, the probability of "Up"'} />
          <StatTile label="Market price" value={formatPrice(lastPrice?.p_last)} sub={lastPrice ? `Last maker fill ${formatAgo(lastPrice.age_s)}` : 'No fills in the window'} status={lastPrice?.age_s > UPDOWN_STALE_PRICE_S ? { tone: 'warn', label: 'Stale' } : undefined} />
          <StatTile label="Gap" value={<span className={info.ambiguous || stale ? 'opacity-45' : ''}><SignedValue value={last?.gap} format="pp" /></span>} sub={gapSub} />
          <StatTile label="Binance move" value={move === null ? EMPTY : `${move > 0 ? '+' : move < 0 ? '−' : ''}${Math.abs(move).toFixed(1)} bp`} sub="Since the window opened" />
          <StatTile label="Result" value={outcome.resolved ? (outcome.up ? 'Up' : 'Down') : EMPTY} sub={outcome.resolved ? (outcome.agrees === false ? 'The Binance proxy disagrees' : 'Resolved on chain') : 'Awaiting resolution'} />
        </div>

        <ChartCard
          title="Fair value and market price"
          subtitle={`The probability of "Up" through the window · x — time since the start${outcome.resolved ? ' · line — outcome' : ''}`}
          status={points.length ? 'ready' : 'empty'}
          height={340}
          emptyTitle="No points yet"
          emptyText="The path appears once the window starts."
          takeaway={readPath(doc, last)}
          table={points.length ? {
            rowKey: (row) => row.t,
            rows: points,
            columns: [
              { key: 't', label: 'Time', render: (row) => formatDateTime(row.t, { seconds: true }).slice(11) },
              { key: 'elapsed', label: 'Since start', align: 'right', render: (row) => xFormat(row.elapsed) },
              { key: 'fv_cal', label: 'Fair value', align: 'right', render: (row) => formatPrice(row.fv_cal) },
              { key: 'p_last', label: 'Market', align: 'right', render: (row) => formatPrice(row.p_last) },
              { key: 'age_s', label: 'Fill age', align: 'right', render: (row) => (row.age_s === null || row.age_s === undefined ? EMPTY : `${row.age_s} s`) },
              { key: 'gap', label: 'Gap', align: 'right', render: (row) => formatPp(row.gap, { signed: true }) },
            ],
          } : null}
          note="Market price — the last maker fill up to that moment (chain time); a forecast to watch, not an automatic trade: the gaps of stale quotes close within seconds."
        >
          <LineChart
            data={points}
            xKey="elapsed"
            xType="number"
            xDomain={[0, length]}
            xFormat={xFormat}
            series={[
              { key: 'fv_cal', name: info.ambiguous ? 'Binance fair value (unreliable)' : 'Binance fair value', colorIndex: 0, dashed: Boolean(info.ambiguous) },
              { key: 'p_last', name: 'Market price (last fill)', colorIndex: 1 },
            ]}
            yFormat={(value) => formatPercent(value, { digits: 0 })}
            yDomain={[0, 1]}
            yTicks={[0, 0.25, 0.5, 0.75, 1]}
            reference={outcomeLine}
            curve="linear"
          />
        </ChartCard>

        <ChartCard
          title="Binance price and the open level"
          subtitle={`${doc.params?.symbol ?? info.asset ?? ''} · 1 s closes · line — S_open`}
          status={points.some((point) => point.s !== null && point.s !== undefined) ? 'ready' : 'empty'}
          height={240}
          emptyTitle="No Binance prices"
          takeaway={move === null ? null : `The Binance price is ${move >= 0 ? 'above' : 'below'} the open level: ${move > 0 ? '+' : move < 0 ? '−' : ''}${Math.abs(move).toFixed(1)} bp — the direction the window is resolving in right now.`}
          table={points.length ? {
            rowKey: (row) => row.t,
            rows: points,
            columns: [
              { key: 't', label: 'Time', render: (row) => formatDateTime(row.t, { seconds: true }).slice(11) },
              { key: 's', label: 'Price', align: 'right', render: (row) => formatNumber(row.s, { digits: 6 }) },
              { key: 'sigma', label: 'σ', align: 'right', render: (row) => (row.sigma === null || row.sigma === undefined ? EMPTY : Number(row.sigma).toExponential(2)) },
            ],
          } : null}
        >
          <LineChart
            data={points}
            xKey="elapsed"
            xType="number"
            xDomain={[0, length]}
            xFormat={xFormat}
            series={[{ key: 's', name: 'Binance price', colorIndex: 0 }]}
            yFormat={(value) => formatNumber(value, { digits: value < 10 ? 5 : 2 })}
            reference={doc.s_open ? { y: doc.s_open, label: 'Open' } : undefined}
            curve="linear"
          />
        </ChartCard>

        <WindowDetails doc={doc} />
      </div>
    </AdminPageLayout>
  );
}
