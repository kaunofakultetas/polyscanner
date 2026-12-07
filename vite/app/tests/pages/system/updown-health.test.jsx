// -----------------------------------------------------------
//  [*] Tests — the system page's crypto up/down monitors
//  ("Crypto Up/Down monitoring")
//
//  GET /updown/health?hours=24 as the panel shows it: the
//  status chip in its header ("Operational" / "Degraded", the
//  check time in its tooltip) and the window in its subtitle;
//  the problems in a warning banner — every sentence of
//  updown/monitors.py reworded in the page's terms (a count
//  of one in the singular), any other as sent; then the six
//  blocks — identification coverage (by method, the
//  unlabelled creators, the first three with their
//  Polygonscan links and their cadence), the
//  creation lead and its signed drift, the Binance proxy's
//  agreement with the chain outcomes per horizon in horizon
//  order, the resolution timing per horizon (left out for an
//  answer without it), the reference feed with its daemon and
//  the state of each connection, and the two up/down jobs
//  with their last runs. The spinner, a first load that fails (the alert, the
//  retry) and a failed poll that keeps the monitors.
//
//  The fixture's daemon reports its connections as bare
//  counts and its jobs without a start time; the tests that
//  read those lines answer with the shape the reference
//  daemon and updown/monitors.py really send.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach } from 'vitest';
import { within } from '@testing-library/react';
import { given, apiError } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { advance, panel, pollingClock, valueAfter } from '../../support/d/screen';
import { clearToasts, renderSystem, systemLoaded } from '../../support/d/system';


// The panel's title
const TITLE = 'Crypto Up/Down monitoring';

// Each sentence of updown/monitors.py and what the panel says
// for it
const PROBLEMS = [
  ['no crypto-resolver market identified in the last 6 h', 'No Up/Down market identified in the last 6 h'],
  ['12 of 2304 markets of the last 24 h lack a registered creator', 'No registered creator for 12 of 2304 markets created in the last 24 h'],
  ['2 unlabelled creator(s) active in the last 24 h', '2 unknown creators active in the last 24 h'],
  ['1 unlabelled creator(s) active in the last 6 h', '1 unknown creator active in the last 6 h'],
  ['median creation lead drifted -120 s from 86064', 'The median creation lead drifted −120 s from 86,064 s'],
  ['median creation lead drifted +45 s from 86064', 'The median creation lead drifted +45 s from 86,064 s'],
  ['5m Binance proxy agrees with only 520/576 outcomes of moves ≥ 5 bp', '5 min: the Binance proxy agrees with only 520 of 576 outcomes of moves ≥ 5 bp'],
  ['15m XRP: Binance proxy agrees with only 33/41 outcomes of moves ≥ 5 bp', '15 min XRP: the Binance proxy agrees with only 33 of 41 outcomes of moves ≥ 5 bp'],
  ['2 of 8 1d windows of the last 24 h resolved before their end or more than 30 min after it', '1 d: 2 of 8 windows of the last 24 h resolved before their end or over 30 min after it'],
  ['reference feed BTCUSDT is stale (no data)', 'The Binance feed BTCUSDT is stale (no data)'],
  ['reference feed HYPEUSDT is stale (42 s)', 'The Binance feed HYPEUSDT is stale (42 s)'],
  ['the polyscanner-reference daemon has not reported in the last minute', 'The Binance daemon (polyscanner-reference) has not reported in the last minute'],
  ['the last identify_updown run failed', 'The last identify_updown run failed'],
];


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// monitors
// -----------------------------------------------------------
//
// The up/down monitors panel.
//
// Used by:
//   - block (below)
//   - every test (below)
// -----------------------------------------------------------

const monitors = () => panel(TITLE);







// -----------------------------------------------------------
// block
// -----------------------------------------------------------
//
// One of the panel's titled blocks — the title over its
// lines.
//
// Used by:
//   - line (below)
//   - the block tests
// -----------------------------------------------------------

const block = (title) => within(monitors()).getByText(title, { selector: 'div' }).parentElement;







// -----------------------------------------------------------
// line
// -----------------------------------------------------------
//
// The value of one line of a block — its label on the left,
// its value on the right.
//
// Used by:
//   - the block tests
// -----------------------------------------------------------

const line = (title, label) => valueAfter(block(title), label, { selector: 'span' });







// -----------------------------------------------------------
// renderWith
// -----------------------------------------------------------
//
// Mounts the page with the monitor answered by an edited copy
// of the happy body, and waits for its blocks.
//
// Used by:
//   - the header, problem and block tests
// -----------------------------------------------------------

async function renderWith(edit) {
  const body = f.updownHealth();
  edit(body);
  given.json('get', '/updown/health', body);
  renderSystem();
  await systemLoaded();
  await within(monitors()).findByText('Identification');
}







// -----------------------------------------------------------
// realDaemon
// -----------------------------------------------------------
//
// Gives the monitor's daemon the connection states the
// reference daemon really beats with — one per venue,
// connected or not, with its reconnects and its last error —
// instead of the fixture's bare counts.
//
// Used by:
//   - the feed block test
// -----------------------------------------------------------

function realDaemon(body) {
  body.daemon.connections = {
    spot: { connected: true, reconnects: 2, messages: 81234, last_message_at: f.at(-1) },
    perp: { connected: false, reconnects: 5, messages: 9120, last_message_at: f.at(-90), last_error: 'ConnectionClosedError: received 1006' },
  };
}







// -----------------------------------------------------------
// The header and the problems
// -----------------------------------------------------------
//
// The status chip, the window in the subtitle, and every
// problem sentence reworded or as sent.
// -----------------------------------------------------------

describe('Up/down monitors — the header and the problems', () => {

  beforeEach(() => {
    freezeClock();
  });


  it('says "Operational" with the check time in its tooltip, over the last 24 hours, and shows no banner while all is well', async () => {
    renderSystem();
    await systemLoaded();

    const box = monitors();
    const chip = await within(box).findByText('Operational');
    expect(chip).toHaveAttribute('title', 'Checked 2026-10-26 14:00:00');
    expect(within(box).getByText('Market identification, the Binance feed and their jobs · 24 h')).toBeInTheDocument();
    expect(within(box).queryByRole('alert')).toBeNull();
  });


  it('says "Degraded" when the monitor is degraded, and the window it was asked about', async () => {
    await renderWith((body) => { body.status = 'degraded'; body.hours = 6; });

    expect(within(monitors()).getByText('Degraded')).toBeInTheDocument();
    expect(within(monitors()).getByText('Market identification, the Binance feed and their jobs · 6 h')).toBeInTheDocument();
  });


  it('rewords every sentence of the monitor in the page\'s terms', async () => {
    await renderWith((body) => {
      body.status = 'degraded';
      body.problems = PROBLEMS.map(([sentence]) => sentence);
    });

    const banner = within(monitors()).getByRole('alert');
    const items = within(banner).getAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual(PROBLEMS.map(([, text]) => text));
    expect(items.every((item) => !item.hasAttribute('lang'))).toBe(true);
  });


  it('shows a sentence it does not know as sent, with no language of its own marked', async () => {
    await renderWith((body) => {
      body.status = 'degraded';
      body.problems = ['the moon is in the wrong phase'];
    });

    const item = within(within(monitors()).getByRole('alert')).getByRole('listitem');
    expect(item).toHaveTextContent('the moon is in the wrong phase');
    expect(item).not.toHaveAttribute('lang');
  });
});







// -----------------------------------------------------------
// The blocks
// -----------------------------------------------------------
//
// Coverage, creation lead, proxy agreement, the feed and its
// daemon, the jobs; the clock frozen for the ages.
// -----------------------------------------------------------

describe('Up/down monitors — the blocks', () => {

  beforeEach(() => {
    freezeClock();
  });


  it('counts the identification coverage, by method, and no unknown creators', async () => {
    renderSystem();
    await systemLoaded();
    await within(monitors()).findByText('Identification');

    expect(line('Identification', 'Markets created')).toBe('2,304');
    expect(line('Identification', 'Identified')).toBe('2,304 · 100.0%');
    expect(line('Identification', 'Ambiguous start')).toBe('0');
    expect(line('Identification', 'Pending')).toBe('0');
    expect(line('Identification', '· creator registry')).toBe('2,290');
    expect(line('Identification', '· slug')).toBe('14');
    expect(line('Identification', 'Unknown creators')).toBe('0');
  });


  it('names a method it has no words for as sent', async () => {
    await renderWith((body) => { body.coverage.by_method = { outcome_match: 7, magic: 2 }; });

    expect(line('Identification', '· outcome match')).toBe('7');
    expect(line('Identification', '· magic')).toBe('2');
  });


  it('lists the first three unlabelled creators with their cadence and Polygonscan links', async () => {
    const creator = (hex, horizon, markets) => ({ sender: `0x${hex.repeat(20)}`, horizon, first_seen_block: 96000000, last_seen_block: 96400000, markets, first_created_at: f.at(-86400), last_created_at: f.at(-600) });
    await renderWith((body) => {
      body.unknown_creators = [creator('ab', '5m', 12), creator('cd', null, 3), creator('ef', '1h', 1), creator('12', '15m', 40)];
    });

    const coverage = block('Identification');
    expect(line('Identification', 'Unknown creators')).toBe('4');
    expect(within(coverage).getByText('0xabab…abab')).toBeInTheDocument();
    expect(within(coverage).getByText('5 min · 12 markets')).toBeInTheDocument();
    expect(within(coverage).getByText('horizon unknown · 3 markets')).toBeInTheDocument();
    expect(within(coverage).getByText('1 h · 1 market')).toBeInTheDocument();
    expect(within(coverage).queryByText('0x1212…1212')).toBeNull();
    expect(within(coverage).getAllByRole('link', { name: 'Open in Polygonscan' }).map((link) => link.getAttribute('href'))).toEqual([
      `https://polygonscan.com/address/0x${'ab'.repeat(20)}`, `https://polygonscan.com/address/0x${'cd'.repeat(20)}`, `https://polygonscan.com/address/0x${'ef'.repeat(20)}`,
    ]);
  });


  it('shows the creation lead on schedule: the median, the expected lead, no drift, the windows', async () => {
    renderSystem();
    await systemLoaded();
    await within(monitors()).findByText('Identification');

    expect(line('Creation lead', 'Median')).toBe('23 h 54 min');
    expect(line('Creation lead', 'Expected')).toBe('23 h 54 min');
    expect(line('Creation lead', 'Drift')).toBe('0 s');
    expect(line('Creation lead', 'Windows')).toBe('2,304');
  });


  it.each([
    ['late', 120, '+120 s'],
    ['early', -30, '−30 s'],
  ])('signs a drift that runs %s', async (_, drift, text) => {
    await renderWith((body) => { body.lead.drift_s = drift; });

    expect(line('Creation lead', 'Drift')).toBe(text);
  });


  it('shows dashes before any lead was measured', async () => {
    await renderWith((body) => { body.lead = { median_s: null, expected_s: 86064, drift_s: null, windows: 0 }; });

    expect(line('Creation lead', 'Median')).toBe('—');
    expect(line('Creation lead', 'Drift')).toBe('—');
    expect(line('Creation lead', 'Windows')).toBe('0');
  });


  it("shows the Binance proxy's agreement per horizon, shortest first, with the counts", async () => {
    await renderWith((body) => {
      const { '5m': five, '15m': fifteen } = body.proxy_agreement;
      body.proxy_agreement = { custom: { ...five, windows: 4, agree: 2, share: 0.5 }, '1h': { ...fifteen, windows: 40, agree: 40, share: 1 }, '15m': fifteen, '5m': five };
    });

    const agreement = block('Binance proxy vs outcome · 6 h');
    const labels = [...agreement.lastChild.children].map((row) => row.firstChild.textContent);
    expect(labels).toEqual(['5 min', '15 min', '1 h', 'custom']);
    expect(line('Binance proxy vs outcome · 6 h', '5 min')).toBe('99.1% (571 / 576)');
    expect(line('Binance proxy vs outcome · 6 h', '15 min')).toBe('99.5% (191 / 192)');
    expect(line('Binance proxy vs outcome · 6 h', '1 h')).toBe('100.0% (40 / 40)');
  });


  it('says "No resolved windows yet" before any window resolved', async () => {
    await renderWith((body) => { body.proxy_agreement = {}; });

    expect(within(block('Binance proxy vs outcome · 6 h')).getByText('No resolved windows yet')).toBeInTheDocument();
  });


  it('shows the resolution timing per horizon, shortest first: on time, or how many resolved off their end', async () => {
    await renderWith((body) => { body.resolution = { '1d': { windows: 8, off: 2 }, '1h': { windows: 24, off: 0 }, '5m': { windows: 288, off: 0 } }; });

    const timing = block('Resolution timing · 24 h');
    expect([...timing.lastChild.children].map((row) => row.firstChild.textContent)).toEqual(['5 min', '1 h', '1 d']);
    expect(line('Resolution timing · 24 h', '5 min')).toBe('on time (288 windows)');
    expect(line('Resolution timing · 24 h', '1 d')).toBe('2 off (8 windows)');
  });


  it('leaves the resolution timing out for an answer without it', async () => {
    await renderWith((body) => { delete body.resolution; });

    expect(within(monitors()).queryByText('Resolution timing · 24 h', { selector: 'div' })).toBeNull();
    expect(block('Binance feed')).toBeInTheDocument();
  });


  it('shows the reference daemon alive, its last beat, every connection with its reconnects and last error, and the feed', async () => {
    await renderWith(realDaemon);

    const feed = block('Binance feed');
    expect(line('Binance feed', 'Daemon')).toBe('Alive');
    expect(line('Binance feed', 'Last heartbeat')).toBe('just now');
    expect(line('Binance feed', 'Spot')).toBe('connected · 2 reconnects');
    expect(line('Binance feed', 'Futures (perp)')).toBe('disconnected · 5 reconnects');
    const error = within(feed).getByText('last error: ConnectionClosedError: received 1006');
    expect(error).not.toHaveAttribute('lang');
    expect(line('Binance feed', 'Rows written')).toBe('18.2M');
    expect(line('Binance feed', 'Repairs')).toBe('4');
    expect(within(feed).getAllByRole('listitem').map((pill) => pill.firstChild.textContent)).toEqual(['BTC', 'ETH', 'HYPE']);
  });


  it('counts a connection that reconnected once in the singular', async () => {
    await renderWith((body) => {
      realDaemon(body);
      body.daemon.connections.spot.reconnects = 1;
    });

    expect(line('Binance feed', 'Spot')).toBe('connected · 1 reconnect');
    expect(line('Binance feed', 'Futures (perp)')).toBe('disconnected · 5 reconnects');
  });


  it('says "Silent" for a daemon that stopped beating, with a dash for its last beat', async () => {
    await renderWith((body) => { body.daemon = { alive: false, last_beat_at: null, connections: null, rows_written: null, repairs: null }; });

    expect(line('Binance feed', 'Daemon')).toBe('Silent');
    expect(line('Binance feed', 'Last heartbeat')).toBe('—');
    expect(line('Binance feed', 'Rows written')).toBe('—');
  });


  it('shows both up/down jobs with their last runs: when they started and finished', async () => {
    await renderWith((body) => {
      body.jobs = {
        identify_updown: { status: 'ok', started_at: f.at(-150), finished_at: f.at(-120) },
        learn_updown_accounts: { status: 'running', started_at: f.at(-65), finished_at: null },
      };
    });

    const jobs = block('Jobs');
    expect(within(jobs).getByText('identify_updown').parentElement).toHaveTextContent('identify_updownSucceeded');
    expect(within(jobs).getByText('started 2 min ago · finished 2 min ago')).toBeInTheDocument();
    expect(within(jobs).getByText('learn_updown_accounts').parentElement).toHaveTextContent('learn_updown_accountsRunning');
    expect(within(jobs).getByText('started 1 min ago')).toBeInTheDocument();
  });


  it('says "Not run yet" for a job that never ran, "Failed" for a failed one, and a status it does not know as sent', async () => {
    await renderWith((body) => {
      body.jobs = {
        identify_updown: { status: 'failed', started_at: f.at(-400), finished_at: f.at(-390) },
        learn_updown_accounts: null,
        brand_new_job: { status: 'parked', started_at: null, finished_at: null },
      };
    });

    const jobs = block('Jobs');
    expect(within(jobs).getByText('identify_updown').parentElement).toHaveTextContent('identify_updownFailed');
    expect(within(jobs).getByText('learn_updown_accounts').parentElement).toHaveTextContent('learn_updown_accountsNot run yet');
    expect(within(jobs).getByText('learn_updown_accounts').closest('div').textContent).not.toContain('started');
    expect(within(jobs).getByText('brand_new_job').parentElement).toHaveTextContent('brand_new_jobparked');
  });


  it('shows a dash when the monitor names no jobs', async () => {
    await renderWith((body) => { body.jobs = {}; });

    expect(within(block('Jobs')).getByText('—')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// The spinner, a first answer that fails and its retry, a
// later poll that fails.
// -----------------------------------------------------------

describe('Up/down monitors — loading and failures', () => {

  it('spins, with no chip in the header, while the first answer is on its way', async () => {
    given.hang('get', '/updown/health');
    renderSystem();
    await systemLoaded();

    const box = monitors();
    expect(within(box).getByRole('progressbar')).toBeInTheDocument();
    expect(within(box).queryByText('Operational')).toBeNull();
    expect(within(box).getByText('Market identification, the Binance feed and their jobs · 24 h')).toBeInTheDocument();
  });


  it("shows the red alert with the backend's sentence when the first answer fails, and loads on retry", async () => {
    pollingClock();
    given.sequence('get', '/updown/health', [
      { status: 400, body: apiError('hours must be between 1 and 168') },
      { body: f.updownHealth() },
    ]);
    const { user } = renderSystem();
    await systemLoaded();

    expect(await within(monitors()).findByText('Bad request')).toBeInTheDocument();
    expect(within(monitors()).getByText('hours must be between 1 and 168')).toBeInTheDocument();

    await user.click(within(monitors()).getByRole('button', { name: 'Try again' }));
    expect(await within(monitors()).findByText('Identification')).toBeInTheDocument();
    expect(within(monitors()).queryByText('Bad request')).toBeNull();
  });


  it('keeps the monitors and says nothing when a later poll fails', async () => {
    pollingClock();
    given.sequence('get', '/updown/health', [
      { body: f.updownHealth() },
      { status: 500, body: apiError('internal server error') },
    ]);
    renderSystem();
    await systemLoaded();
    await within(monitors()).findByText('Identification');

    await advance(60000);

    expect(within(monitors()).getByText('Identification')).toBeInTheDocument();
    expect(within(monitors()).queryByText('Server error')).toBeNull();
  });
});
