// -----------------------------------------------------------
//  [*] CryptoUpDown — LiveWindows
//
//  "Live windows": every crypto up/down window opening within
//  5 minutes or open now, with the Binance fair value of the
//  study next to the market price:
//
//    GET /django/api/updown/live?asset=&horizon=
//
//  The answer carries the snapshot's time, fills_through,
//  the reference feed per symbol (asset, venue, last, lag_s,
//  stale, close) and the windows — each with condition_id,
//  asset, horizon, symbol, start, end, phase, t_rem, s_open,
//  s_t, sigma, sigma_estimator, k, eps, noise_bp, fv,
//  fv_cal, p_last, p_last_at, p_last_age_s, gap, its flags,
//  method, confidence, ambiguous, creator, p_blend and
//  blend — the fit behind p_blend (fitted_at, n_train,
//  ll_blend, ll_market), or null.
//
//  The snapshot is shared and cached for 1 s; the table polls
//  every 3 s (paused while the tab is hidden). gap =
//  fv_cal − p_last: positive = Up is cheap against the fair
//  value. Market prices come from the chain at Polygon
//  finality (fills_through trails real time by ~10 s), and
//  the study found stale-quote gaps close within seconds: the
//  banner says this is a forecast and a monitor, not an
//  automatic trade. A price older than UPDOWN_STALE_PRICE_S
//  (10 s, the research's freshness rule) is stale: its gap is
//  faded and labelled with the price's age. Flags are chips;
//  a window with an ambiguous start (its open price may
//  belong to the neighbouring slot) shows FV and gap faded.
//  A row opens the window's page (its FV-vs-market path).
//  Below the lg breakpoint the table becomes a list of cards,
//  so FV, price and gap stay on screen at phone width.
//
//  p_blend is the study's blend forecast σ(b0 + b_m·logit(p)
//  + b_f·logit(FV_cal)), refitted nightly and served only
//  while the fit beats both the market and the fair value on
//  held-out days. Its column (and a card line) appears once
//  any window has one, with the fits listed under the table;
//  until then a note says that no fit has been adopted. It is
//  null per window before the open and for a missing or
//  stale (> 10 s) price — the tooltip says which.
//
//  Split into (root component last):
//
//    POLL_SECONDS    — the refresh interval
//    HORIZON_SECONDS — window lengths, for the "starts in" time
//    sortWindows     — open windows first, soonest end first
//    moveBp          — Binance move since the open, in bp
//    moveText        — that move as signed text
//    timing          — "… left" / "starts in …"
//    gapNote         — the line under a gap (cheap / dear / stale)
//    blendText       — one adopted fit as text
//    blendReason     — why a window has no p_blend
//    blendFits       — the distinct fits behind the windows
//    liveColumns     — the table columns
//    WindowCard      — one window as a card (narrow screens)
//    LiveWindows     — the panel (default export)
//
//  Used by:
//    - CryptoUpDown — its "Live" section
// -----------------------------------------------------------

import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Alert } from '@mui/material';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import RefreshStamp from '@/components/Other/RefreshStamp/RefreshStamp';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import UpdownFeed from '@/components/Other/UpdownFeed/UpdownFeed';
import UpdownFlags from '@/components/Other/UpdownFlags/UpdownFlags';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { UPDOWN_ASSETS, UPDOWN_METHODS, UPDOWN_STALE_PRICE_S } from '@/utils/constants';
import { EMPTY, formatNumber, formatPercent, formatPrice } from '@/utils/format';
import { formatAgo, formatDateTime, formatDuration, parseTimestamp } from '@/utils/timestamps';
import { horizonLabel } from '../../edgeLabels';


// The snapshot is cached 1 s server-side; poll every 3 s
const POLL_SECONDS = 3;

// Window lengths (s) — an upcoming window starts t_rem − H
// seconds from now
const HORIZON_SECONDS = { '5m': 300, '15m': 900, '4h': 14400 };







// -----------------------------------------------------------
// sortWindows
// -----------------------------------------------------------
//
// Open windows first (soonest end first), then the upcoming
// ones (soonest start first); ties by asset.
//
// Used by:
//   - LiveWindows (below)
// -----------------------------------------------------------

function sortWindows(windows) {
  return [...(windows ?? [])].sort((a, b) => {
    if (a.phase !== b.phase) return a.phase === 'open' ? -1 : 1;
    return a.t_rem - b.t_rem || String(a.asset).localeCompare(String(b.asset));
  });
}







// -----------------------------------------------------------
// moveBp
// -----------------------------------------------------------
//
// The Binance move since the window's open, in basis points
// ((S_t / S_open − 1) · 10,000); null before the open price
// exists.
//
// Used by:
//   - liveColumns, WindowCard (below)
// -----------------------------------------------------------

function moveBp(row) {

  if (!row.s_open || row.s_t === null || row.s_t === undefined) return null;
  return (row.s_t / row.s_open - 1) * 10000;
}







// -----------------------------------------------------------
// moveText
// -----------------------------------------------------------
//
// A move in bp with an explicit sign (the true minus) and
// one decimal; "—" without an open price.
//
// Used by:
//   - liveColumns, WindowCard (below)
// -----------------------------------------------------------

function moveText(move) {

  if (move === null) return EMPTY;
  return `${move > 0 ? '+' : move < 0 ? '−' : ''}${Math.abs(move).toFixed(1)} bp`;
}







// -----------------------------------------------------------
// timing
// -----------------------------------------------------------
//
// Time left in an open window, or until an upcoming one
// starts (t_rem counts to the END, so minus its length).
//
// Used by:
//   - liveColumns, WindowCard (below)
// -----------------------------------------------------------

function timing(row) {

  if (row.phase === 'open') return `${formatDuration(row.t_rem)} left`;
  return `starts in ${formatDuration(Math.max(0, row.t_rem - (HORIZON_SECONDS[row.horizon] ?? 0)))}`;
}







// -----------------------------------------------------------
// gapNote
// -----------------------------------------------------------
//
// The line under a gap: "stale price" when the market
// price is older than the freshness rule (the gap then means
// nothing), else which side is cheap once |gap| ≥ 1 pp, else
// nothing.
//
// Used by:
//   - liveColumns, WindowCard (below)
// -----------------------------------------------------------

function gapNote(row) {

  if (row.gap === null || row.gap === undefined) return null;
  if (row.p_last_age_s > UPDOWN_STALE_PRICE_S) return 'stale price';
  if (Math.abs(row.gap) < 0.01) return null;
  return row.gap > 0 ? '"Up" is cheap' : '"Up" is expensive';
}







// -----------------------------------------------------------
// blendText
// -----------------------------------------------------------
//
// An adopted blend fit: when it was fitted, on how many rows,
// and its held-out log-loss against the market's.
//
// Used by:
//   - liveColumns, LiveWindows (below) — tooltip, fit list
// -----------------------------------------------------------

function blendText(blend) {
  return `fitted ${formatDateTime(blend.fitted_at)}, ${formatNumber(blend.n_train)} training rows, held-out log-loss ${Number(blend.ll_blend).toFixed(4)} (market ${Number(blend.ll_market).toFixed(4)})`;
}







// -----------------------------------------------------------
// blendReason
// -----------------------------------------------------------
//
// Why a window shows no blend forecast (the API's rules):
// not open yet, no market price, a stale price, or no fit
// adopted for its horizon.
//
// Used by:
//   - liveColumns (below) — the "—" tooltip
// -----------------------------------------------------------

function blendReason(row) {

  if (row.phase !== 'open') return 'The blend is not shown before the window starts';
  if (row.p_last === null || row.p_last === undefined) return 'No market price';
  if (row.p_last_age_s > UPDOWN_STALE_PRICE_S) return `The market price is older than ${UPDOWN_STALE_PRICE_S} s — the blend was trained on fresh prices only`;
  return 'No blend fitted for this horizon';
}







// -----------------------------------------------------------
// blendFits
// -----------------------------------------------------------
//
// The distinct adopted fits behind the windows in view, one
// per horizon × fit, shortest horizon first.
//
// Used by:
//   - LiveWindows (below) — the fit list under the table
// -----------------------------------------------------------

function blendFits(rows) {

  const fits = new Map();
  for (const row of rows) {
    if (!row.blend) continue;
    const key = `${row.horizon}|${row.blend.fitted_at}|${row.blend.n_train}|${row.blend.ll_blend}`;
    if (!fits.has(key)) fits.set(key, { horizon: row.horizon, ...row.blend });
  }
  const order = (horizon) => Object.keys(HORIZON_SECONDS).indexOf(horizon);
  return [...fits.values()].sort((a, b) => order(a.horizon) - order(b.horizon));
}







// -----------------------------------------------------------
// liveColumns
// -----------------------------------------------------------
//
// The window (asset, horizon, local times, time left / to
// start), the Binance move, the fair value, the market price
// with its age, the blend forecast (only with `blend` — once
// some window has one), the gap, the flags and — small — how
// the asset was identified. An ambiguous start fades FV and
// gap; a stale price fades the gap and marks the price's age.
//
// Used by:
//   - LiveWindows (below)
// -----------------------------------------------------------

function liveColumns({ blend = false } = {}) {

  const faded = (row) => (row.ambiguous ? 'opacity-45' : '');
  const fadedGap = (row) => (row.ambiguous || row.p_last_age_s > UPDOWN_STALE_PRICE_S ? 'opacity-45' : '');
  const time = (value) => formatDateTime(value).slice(11);

  return [
    {
      key: 'window',
      label: 'Window',
      render: (row) => (
        <span className="flex flex-col leading-tight">
          <span className="font-semibold text-gray-900">{row.asset} · {horizonLabel(row.horizon)}</span>
          <span className="text-[12px] text-gray-600">{time(row.start)}–{time(row.end)}</span>
          <span className="text-[11px] text-gray-500">{timing(row)}</span>
        </span>
      ),
    },
    {
      key: 'move',
      label: 'Binance',
      align: 'right',
      headerTitle: 'The price move since the window opened (bp) and the volatility σ',
      render: (row) => {
        const move = moveBp(row);
        return (
          <span className="flex flex-col items-end leading-tight" title={row.sigma ? `σ = ${row.sigma} per √s (${row.sigma_estimator})` : undefined}>
            <span>{moveText(move)}</span>
            <span className="text-[11px] text-gray-500">{row.phase === 'open' ? 'since the open' : 'before the start'}</span>
          </span>
        );
      },
    },
    {
      key: 'fv_cal',
      label: 'Fair value',
      align: 'right',
      headerTitle: 'The Binance fair value FV_cal — the probability of "Up"',
      render: (row) => (
        <span className={`font-semibold ${faded(row)}`} title={row.ambiguous ? 'Ambiguous window start — the value is unreliable' : undefined}>
          {formatPrice(row.fv_cal)}
        </span>
      ),
    },
    {
      key: 'p_last',
      label: 'Market',
      align: 'right',
      headerTitle: 'The "Up" price in the last maker fill and its age',
      render: (row) => (
        <span className="flex flex-col items-end leading-tight">
          <span className={row.p_last_age_s > UPDOWN_STALE_PRICE_S ? 'text-gray-500' : ''}>{formatPrice(row.p_last)}</span>
          <span className={`text-[11px] ${row.p_last_age_s > UPDOWN_STALE_PRICE_S ? 'font-semibold text-warn-ink' : 'text-gray-500'}`}>
            {row.p_last_age_s === null || row.p_last_age_s === undefined ? 'no fills' : formatAgo(row.p_last_age_s)}
          </span>
        </span>
      ),
    },
    ...(blend ? [{
      key: 'p_blend',
      label: 'Blend',
      align: 'right',
      headerTitle: 'A blend of the market price and the fair value, σ(b0 + b_m·logit(p) + b_f·logit(FV)) — shown while the nightly fit beats both on held-out days',
      render: (row) => (row.p_blend === null || row.p_blend === undefined
        ? <span className="text-gray-400" title={blendReason(row)}>{EMPTY}</span>
        : <span className="font-semibold" title={row.blend ? `Blend ${blendText(row.blend)}` : undefined}>{formatPrice(row.p_blend)}</span>),
    }] : []),
    {
      key: 'gap',
      label: 'Gap',
      align: 'right',
      headerTitle: 'Fair value − market price; positive — "Up" is cheap',
      render: (row) => (
        <span
          className={`flex flex-col items-end leading-tight ${fadedGap(row)}`}
          title={row.ambiguous ? 'Ambiguous window start — the gap is unreliable' : row.p_last_age_s > UPDOWN_STALE_PRICE_S ? `The market price is older than ${UPDOWN_STALE_PRICE_S} s — the gap means nothing` : undefined}
        >
          <SignedValue value={row.gap} format="pp" />
          {gapNote(row) && <span className="text-[11px] text-gray-500">{gapNote(row)}</span>}
        </span>
      ),
    },
    { key: 'flags', label: 'Flags', wrap: true, render: (row) => <UpdownFlags flags={row.flags} empty /> },
    {
      key: 'method',
      label: 'Identification',
      render: (row) => (
        <span className="text-[11px] text-gray-500 leading-tight" title={row.creator ? `Creator ${row.creator}` : undefined}>
          {UPDOWN_METHODS[row.method] ?? row.method}
          <span className="block">confidence {formatPercent(row.confidence, { digits: row.confidence > 0.99 ? 2 : 0 })}</span>
        </span>
      ),
    },
  ];
}







// -----------------------------------------------------------
// WindowCard
// -----------------------------------------------------------
//
// One window on a narrow screen: asset and horizon with its
// times and the flag chips, then fair value / market / gap
// side by side, then the blend forecast (when there is one),
// the Binance move and the identification.
// Tinted, with FV and gap faded, when the start is
// ambiguous; the gap faded when the price is stale; a tap
// opens the window's page.
//
// Used by:
//   - LiveWindows (below) — below the lg breakpoint
// -----------------------------------------------------------

function WindowCard({ row, onOpen }) {

  const faded = row.ambiguous ? 'opacity-45' : '';
  const stale = row.p_last_age_s > UPDOWN_STALE_PRICE_S;
  const time = (value) => formatDateTime(value).slice(11);
  const age = row.p_last_age_s === null || row.p_last_age_s === undefined ? 'no fills' : formatAgo(row.p_last_age_s);

  return (
    <button
      type="button"
      onClick={onOpen}
      className={`w-full cursor-pointer rounded-xl border px-3 py-2.5 text-left ${row.ambiguous ? 'border-warn/40 bg-warn-soft/40' : 'border-gray-100 bg-white hover:bg-gray-50'}`}
    >
      <span className="flex items-start justify-between gap-2">
        <span className="flex flex-col leading-tight">
          <span className="font-semibold text-gray-900">{row.asset} · {horizonLabel(row.horizon)}</span>
          <span className="text-[12px] text-gray-500">{time(row.start)}–{time(row.end)} · {timing(row)}</span>
        </span>
        <UpdownFlags flags={row.flags} />
      </span>

      <span className="mt-2 grid grid-cols-3 gap-2 text-[11px] leading-tight text-gray-500">
        <span className="flex flex-col gap-0.5">
          Fair value
          <span className={`text-[15px] font-semibold text-gray-900 ${faded}`}>{formatPrice(row.fv_cal)}</span>
        </span>
        <span className="flex flex-col gap-0.5">
          Market
          <span className={`text-[15px] font-semibold ${stale ? 'text-gray-500' : 'text-gray-900'}`}>{formatPrice(row.p_last)}</span>
          <span className={stale ? 'font-semibold text-warn-ink' : ''}>{age}</span>
        </span>
        <span className={`flex flex-col gap-0.5 ${row.ambiguous || stale ? 'opacity-45' : ''}`}>
          Gap
          <span className="text-[15px] font-semibold"><SignedValue value={row.gap} format="pp" /></span>
          {gapNote(row) && <span>{gapNote(row)}</span>}
        </span>
      </span>

      <span className="mt-2 block text-[11px] text-gray-500">
        {row.p_blend !== null && row.p_blend !== undefined && <><b className="text-gray-800">Blend {formatPrice(row.p_blend)}</b> · </>}
        Binance {moveText(moveBp(row))} · {UPDOWN_METHODS[row.method] ?? row.method} · confidence {formatPercent(row.confidence, { digits: row.confidence > 0.99 ? 2 : 0 })}
      </span>
    </button>
  );
}







// -----------------------------------------------------------
// LiveWindows (default export)
// -----------------------------------------------------------
//
// The banner, the filters (asset, horizon), the Binance feed
// strip, the table (lg and up) or the cards, then the notes:
// the formula, the freshness rule and the blend fits (or
// that none is adopted); the last answer stays on screen
// while a new one loads.
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function LiveWindows() {

  const navigate = useNavigate();
  const [asset, setAsset] = useState('');
  const [horizon, setHorizon] = useState('');

  const { data: fresh, loadingData, error, refetch, updatedAt } = useFetchData(apiUrl('/updown/live', { asset: asset || null, horizon: horizon || null }), POLL_SECONDS);

  // The previous answer stays on screen while a new filter loads
  const lastData = useRef(null);
  if (fresh) lastData.current = fresh;
  const data = fresh ?? lastData.current;
  const rows = sortWindows(data?.windows);
  const anyBlend = rows.some((row) => (row.p_blend !== null && row.p_blend !== undefined) || row.blend);
  const fits = blendFits(rows);
  const openWindow = (row) => navigate(`/edges/crypto-updown/window/${row.condition_id}`);
  const empty = (
    <EmptyState compact title="No windows right now">
      Windows show from 5 min before they start and while they are open; there may be none while market
      identification catches up with the chain — the System page shows its status.
    </EmptyState>
  );


  const snapshot = parseTimestamp(data?.time);
  const through = parseTimestamp(data?.fills_through);
  const chainLag = snapshot && through ? Math.max(0, (snapshot - through) / 1000) : null;

  // A stamp's local time of day, cut from formatDateTime's
  // text — "—" for a missing one (fills_through is null when
  // the chain had no fill in the last day), whose "—" the cut
  // would leave empty
  const clock = (date) => (date ? formatDateTime(date, { seconds: true }).slice(11) : EMPTY);
  const subtitle = data
    ? `Snapshot ${clock(snapshot)} · market fills through ${clock(through)}${chainLag !== null ? ` (chain lag ${formatDuration(chainLag)})` : ''}`
    : 'The Binance fair value next to the market price';


  return (
    <Panel
      title="Live windows: Binance fair value vs market"
      subtitle={subtitle}
      actions={<RefreshStamp updatedAt={updatedAt} every={POLL_SECONDS} />}
    >
      <Alert severity="info" icon={<InfoOutlinedIcon />} sx={{ borderRadius: '12px', mb: 2 }}>
        <b>A forecast and a monitor, not an automatic trade.</b> In the study the fair value beats the market out of
        sample on the 15 min, 1 h and 4 h horizons, but stale-quote gaps close within seconds, and the market prices
        here come from the chain with a delay. A positive gap — "Up" is cheap against the fair value.
      </Alert>

      <div className="mb-3 flex flex-wrap items-center gap-3">
        <FilterSelect label="Asset" value={asset} onChange={setAsset} options={[{ value: '', label: 'All' }, ...UPDOWN_ASSETS]} width={150} />
        <FilterSelect
          label="Horizon"
          value={horizon}
          onChange={setHorizon}
          options={[{ value: '', label: 'All' }, { value: '5m', label: '5 min' }, { value: '15m', label: '15 min' }, { value: '4h', label: '4 h' }]}
          width={130}
        />
        <UpdownFeed feed={data?.feed} />
      </div>

      {error && !data && <QueryError error={error} onRetry={refetch} />}
      {!data && loadingData && <PageLoading label="Loading the live windows…" minHeight={180} />}

      {data && (
        <>
          <div className="hidden lg:block">
            <DataTable
              columns={liveColumns({ blend: anyBlend })}
              rows={rows}
              rowKey={(row) => row.condition_id}
              onRowClick={openWindow}
              rowClassName={(row) => (row.ambiguous ? 'bg-warn-soft/40' : '')}
              dense
              maxHeight={620}
              dim={loadingData && !fresh}
              caption="Live Up/Down windows"
              empty={empty}
            />
          </div>
          <div className={`lg:hidden flex flex-col gap-2 ${loadingData && !fresh ? 'opacity-60' : ''}`}>
            {rows.length === 0 && empty}
            {rows.map((row) => <WindowCard key={row.condition_id} row={row} onOpen={() => openWindow(row)} />)}
          </div>
          <p className="m-0 mt-3 text-xs leading-relaxed text-gray-500">
            {rows.length} {rows.length === 1 ? 'window' : 'windows'}. Fair value — Φ(ln(S_t / S_open) / √(k²σ²·(end − t) + s²)) with
            the study&apos;s k, ε and noise s; before the window starts it is 0.5. A market price older than {UPDOWN_STALE_PRICE_S} s
            counts as stale — its gap is dimmed. A row (card) opens the window&apos;s page.
          </p>
          {rows.length > 0 && !anyBlend && (
            <p className="m-0 mt-1.5 text-xs leading-relaxed text-gray-500">
              <b className="text-gray-600">No blend adopted yet.</b> The nightly refit shows the blend forecast of market price
              and fair value only when it beats both the market and the fair value on held-out days — no fit has managed
              that so far.
            </p>
          )}
          {fits.length > 0 && (
            <ul className="m-0 mt-1.5 pl-4 list-disc text-xs leading-relaxed text-gray-500">
              {fits.map((fit) => (
                <li key={`${fit.horizon}-${fit.fitted_at}-${fit.n_train}`}>
                  Blend, {horizonLabel(fit.horizon)}: {blendText(fit)}.
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Panel>
  );
}
