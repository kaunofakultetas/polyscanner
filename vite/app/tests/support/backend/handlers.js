// -----------------------------------------------------------
//  [*] Test support — default handlers for every UI endpoint
//
//  The happy path of the whole API as the SPA sees it: one msw
//  handler per route the code under src/ calls, answering the
//  fixtures. The handlers behave like the Django API where a
//  page depends on it: a malformed condition id or address is
//  its 400 with the API's own sentence, a well-formed id it
//  does not know is the 404 ("unknown market", "unknown
//  wallet", "no study …", "no result table …", "no up/down
//  window …", "no job run …"), the market and wallet fills are
//  keyset paged (the cursor of the first page leads to the
//  second, a cursor the API never issued is a 400), the market
//  list filters by its search, category and status, the
//  leaderboard, scanner and list routes echo the parameters
//  they were given, the login takes only the administrator's
//  password, every control action checks its body the way
//  the backend does, and the run an action queued is read
//  back under that action's job, still waiting for the
//  dispatcher. A session is always there — a test that
//  needs it gone answers the route with given.unauthorized.
//
//  Keep this in step with the SPA: the structural test
//  (tests/core/structural.test.js) extracts every API call
//  from src/ and fails when one has no handler here — the
//  double must never fall behind the frontend it stands in
//  for.
//
//  Used by:
//    - server.js — the msw server starts from these handlers
// -----------------------------------------------------------

import { http, HttpResponse } from 'msw';
import * as f from './fixtures';
import * as edges from './edges';
import { TEST_ORIGIN } from '../location';


const route = (path) => `${TEST_ORIGIN}/django/api${path}`;
const json = (body) => () => HttpResponse.json(body);
const refuse = (message, status = 400) => HttpResponse.json({ error: message }, { status });
const query = (request) => new URL(request.url).searchParams;

// The administrator's password the login double accepts
export const ADMIN_PASSWORD = 'correct-password';

// The API's identifier rules — lowercase hex, exact lengths
const CONDITION_ID_RE = /^0x[0-9a-f]{64}$/;
const ADDRESS_RE = /^0x[0-9a-f]{40}$/;

// Who the double knows
const KNOWN_MARKETS = [f.MARKET_OPEN, f.MARKET_RESOLVED, f.MARKET_UPDOWN];
const KNOWN_WALLETS = [f.WALLET_SHARP, f.WALLET_MAKER, f.WALLET_CASUAL];
const JOB_NAMES = f.controlOverview().jobs.map((job) => job.name);
const STREAMS = ['fills', 'discovery'];

// A market route's guard: the API's 400 for a malformed id,
// its 404 for one it does not know, else nothing
const marketRefusal = (conditionId) => {
  if (!CONDITION_ID_RE.test(conditionId)) return refuse('condition_id must be 0x followed by 64 hex characters');
  if (!KNOWN_MARKETS.includes(conditionId)) return refuse('unknown market', 404);
  return null;
};

// The same for a wallet route
const walletRefusal = (address) => {
  if (!ADDRESS_RE.test(address)) return refuse('address must be 0x followed by 40 hex characters');
  if (!KNOWN_WALLETS.includes(address)) return refuse('unknown wallet', 404);
  return null;
};

// A keyset cursor the API issued (the second page's) or none
const cursorRefusal = (cursor) => (cursor && cursor !== f.SECOND_PAGE
  ? refuse("cursor is malformed — pass the previous page's next_cursor unchanged")
  : null);

// The job the double last queued a run of — the queued run's
// GET answers under that job's name, as the real API does
// (the run tracker matches answers by job name); setup.js
// puts it back to the nightly rebuild after every test
let lastQueued = 'rebuild_wallet_stats';

export function resetQueuedRuns() {
  lastQueued = 'rebuild_wallet_stats';
}

// The body of a POST as an object — the control routes answer
// 400 for anything else, an empty body counting as {}
const bodyOf = async (request) => {
  const text = await request.text();
  if (!text) return {};
  try {
    const body = JSON.parse(text);
    return body !== null && typeof body === 'object' && !Array.isArray(body) ? body : undefined;
  } catch {
    return undefined;
  }
};







// -----------------------------------------------------------
// defaultHandlers
// -----------------------------------------------------------
//
// Grouped like the API's route tags: the session, the
// pipeline's health, the markets, the wallets and the
// leaderboard, the research edges and the smart-money
// scanner, the crypto up/down windows, and the control panel.
// Param handlers compute their answer from the path and the
// query.
//
// Used by:
//   - server.js
// -----------------------------------------------------------

export const defaultHandlers = [

  // The session — /me is asked on every page load
  http.get(route('/auth/me'), json(f.me())),
  http.post(route('/auth/login'), async ({ request }) => {
    const body = await bodyOf(request);
    if (!body || typeof body.email !== 'string' || typeof body.password !== 'string') return refuse('body must be {"email": "...", "password": "..."}');
    if (body.email.trim().toLowerCase() !== f.ADMIN_EMAIL || body.password !== ADMIN_PASSWORD) return refuse('wrong email or password', 401);
    return HttpResponse.json(f.me());
  }),
  http.post(route('/auth/logout'), json(f.loggedOut())),

  // The pipeline's health — public
  http.get(route('/health'), json(f.health())),

  // The markets
  http.get(route('/markets'), ({ request }) => {
    const params = query(request);
    const q = params.get('q');
    if (q !== null && (q.length < 3 || q.length > 200)) return refuse('q must be 3 to 200 characters long');
    const body = f.marketList();
    const category = params.get('category');
    const status = params.get('status') ?? 'all';
    body.markets = body.markets.filter((m) => (
      (!q || (m.question ?? '').toLowerCase().includes(q.toLowerCase()))
      && (!category || m.category === category)
      && (status === 'all' || m.status === status)
    ));
    Object.assign(body, {
      q, category, status, sort: params.get('sort') ?? 'volume',
      limit: Number(params.get('limit') ?? 50), offset: Number(params.get('offset') ?? 0),
    });
    return HttpResponse.json(body);
  }),
  http.get(route('/markets/:conditionId'), ({ params }) => (
    marketRefusal(params.conditionId) ?? HttpResponse.json(f.marketDetail(params.conditionId))
  )),
  http.get(route('/markets/:conditionId/candles'), ({ params }) => (
    marketRefusal(params.conditionId) ?? HttpResponse.json(f.candleSeries(params.conditionId))
  )),
  http.get(route('/markets/:conditionId/trades'), ({ params, request }) => {
    const cursor = query(request).get('cursor');
    return marketRefusal(params.conditionId) ?? cursorRefusal(cursor) ?? HttpResponse.json(f.marketTrades(params.conditionId, cursor));
  }),
  http.get(route('/markets/:conditionId/smart-money'), ({ params }) => (
    marketRefusal(params.conditionId) ?? HttpResponse.json(f.smartMoney(params.conditionId))
  )),

  // The wallets and the leaderboard
  http.get(route('/wallets/:address'), ({ params, request }) => {
    const refusal = walletRefusal(params.address);
    if (refusal) return refusal;
    const q = query(request);
    return HttpResponse.json(f.walletDetail(params.address, {
      sort: q.get('sort') ?? 'pnl', limit: Number(q.get('limit') ?? 50), offset: Number(q.get('offset') ?? 0),
    }));
  }),
  http.get(route('/wallets/:address/trades'), ({ params, request }) => {
    const cursor = query(request).get('cursor');
    return walletRefusal(params.address) ?? cursorRefusal(cursor) ?? HttpResponse.json(f.walletTrades(params.address, cursor));
  }),
  http.get(route('/leaderboard'), ({ request }) => {
    const q = query(request);
    const body = f.leaderboard();
    Object.assign(body, {
      metric: q.get('metric') ?? body.metric, min_markets: Number(q.get('min_markets') ?? body.min_markets),
      category: q.get('category'), archetype: q.get('archetype'), tier: q.get('tier'), limit: Number(q.get('limit') ?? body.limit),
    });
    return HttpResponse.json(body);
  }),

  // The research edges — the live calibration route before
  // the study routes it would otherwise look like
  http.get(route('/edges/calibration/live'), json(f.calibrationLive())),
  http.get(route('/edges'), json(edges.edgesList())),
  http.get(route('/edges/:study'), ({ params }) => {
    const doc = edges.studyDoc(params.study);
    return doc ? HttpResponse.json(doc) : refuse(`no study ${params.study}`, 404);
  }),
  http.get(route('/edges/:study/results/:name'), ({ params }) => {
    const found = edges.RESULT_TABLES[`${params.study}/${params.name}`];
    return found ? HttpResponse.json(structuredClone(found)) : refuse(`no result table ${params.study}/${params.name}`, 404);
  }),

  // The smart-money scanner
  http.get(route('/signals'), ({ request }) => {
    const q = query(request);
    const body = f.signals();
    const category = q.get('category');
    body.markets = body.markets.filter((m) => !category || m.category === category);
    Object.assign(body, {
      sort: q.get('sort') ?? body.sort, category, min_holders: Number(q.get('min_holders') ?? body.min_holders),
      stale: q.get('stale') ?? body.stale, limit: Number(q.get('limit') ?? body.limit),
    });
    return HttpResponse.json(body);
  }),

  // The crypto up/down windows
  http.get(route('/updown/live'), ({ request }) => {
    const q = query(request);
    const body = f.updownLive();
    const asset = q.get('asset');
    const horizon = q.get('horizon');
    body.windows = body.windows.filter((w) => (!asset || w.asset === asset.toUpperCase()) && (!horizon || w.horizon === horizon));
    return HttpResponse.json(body);
  }),
  http.get(route('/updown/windows/:conditionId'), ({ params }) => {
    if (!CONDITION_ID_RE.test(params.conditionId)) return refuse('condition_id must be 0x followed by 64 hex characters');
    if (params.conditionId !== f.MARKET_UPDOWN) return refuse(`no up/down window ${params.conditionId}`, 404);
    return HttpResponse.json(f.updownWindow(params.conditionId));
  }),
  http.get(route('/updown/health'), ({ request }) => {
    const body = f.updownHealth();
    body.hours = Number(query(request).get('hours') ?? 24);
    return HttpResponse.json(body);
  }),
  http.get(route('/updown/efficiency'), json(f.updownEfficiency())),

  // The control panel — reads
  http.get(route('/control/overview'), json(f.controlOverview())),
  http.get(route('/control/jobs/runs'), ({ request }) => {
    const name = query(request).get('name');
    const body = f.jobRuns();
    body.runs = body.runs.filter((run) => !name || run.name === name);
    return HttpResponse.json(body);
  }),
  http.get(route('/control/jobs/runs/:runId'), ({ params }) => {
    const id = Number(params.runId);
    const known = f.jobRuns().runs.some((run) => run.id === id) || id === f.runQueued().job_run_id;
    if (!known) return refuse(`no job run ${params.runId}`, 404);
    // the run an action just queued — still waiting for the
    // dispatcher, which starts it within a minute
    if (id === f.runQueued().job_run_id) {
      return HttpResponse.json({
        ...f.jobRun({ id, name: lastQueued, status: 'requested', trigger: 'manual', requested_by: f.ADMIN_EMAIL, requested_at: f.at(0), started_at: null, finished_at: null, duration_s: null }),
        output_tail: '',
      });
    }
    return HttpResponse.json(f.jobRunDetail(id));
  }),
  http.get(route('/control/audit'), json(f.auditLog())),

  // The control panel — actions
  http.post(route('/control/jobs/:name'), async ({ params, request }) => {
    if (!JOB_NAMES.includes(params.name)) return refuse(`unknown job ${params.name}`, 404);
    const body = await bodyOf(request);
    if (!body || typeof body.enabled !== 'boolean') return refuse('enabled must be true or false');
    return HttpResponse.json(f.jobToggled(params.name, body.enabled));
  }),
  http.post(route('/control/jobs/:name/run'), async ({ params, request }) => {
    if (!JOB_NAMES.includes(params.name)) return refuse(`unknown job ${params.name}`, 404);
    const body = await bodyOf(request);
    const declared = f.controlOverview().jobs.find((job) => job.name === params.name).params;
    if (!body || Object.keys(body).some((key) => !declared.includes(key))) return refuse(`${params.name} takes no such parameter`);
    lastQueued = params.name;
    return HttpResponse.json(f.runQueued());
  }),
  http.post(route('/control/streams/:stream/pause'), async ({ params, request }) => {
    if (!STREAMS.includes(params.stream)) return refuse(`unknown stream ${params.stream}`, 404);
    const body = await bodyOf(request);
    if (!body || !['live', 'backfill'].includes(body.target) || typeof body.paused !== 'boolean') {
      return refuse('body must be {"target": "live"|"backfill", "paused": bool}');
    }
    return HttpResponse.json(f.streamPaused(params.stream, body.target, body.paused));
  }),
  http.post(route('/control/segments/retry'), async ({ request }) => {
    const body = await bodyOf(request);
    if (!body || !STREAMS.includes(body.stream)) return refuse('stream must be fills or discovery');
    return HttpResponse.json(f.segmentsRetried(body.stream));
  }),
  http.post(route('/control/reconcile'), () => {
    lastQueued = 'verify_ingestion';
    return HttpResponse.json(f.runQueued());
  }),
  http.post(route('/control/compression'), async ({ request }) => {
    const body = await bodyOf(request);
    if (!body || typeof body.enabled !== 'boolean') return refuse('enabled must be true or false');
    return HttpResponse.json(f.compressionState(body.enabled));
  }),
  http.post(route('/control/candles/refresh'), async ({ request }) => {
    const body = await bodyOf(request);
    if (!body || typeof body.since !== 'string' || !/^\d{4}-\d{2}-\d{2}/.test(body.since)) return refuse('since/until must be ISO dates, e.g. 2026-05-01');
    lastQueued = 'refresh_candles';
    return HttpResponse.json(f.runQueued());
  }),
];
