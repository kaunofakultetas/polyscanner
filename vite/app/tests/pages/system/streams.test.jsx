// -----------------------------------------------------------
//  [*] Tests — the system page's streams panel ("Streams")
//
//  The two chain streams of the control overview, "Fills"
//  and "Market discovery", each with its live tail and its
//  backfill: the tail's chip from its age and its last error
//  (Running, Lagging, Stopped, Error, Unknown, None — and
//  Paused when it is paused), its facts (next block, blocks
//  behind with the safe-head tooltip — a single block in the
//  singular — the age with the exact local time, rows
//  compact), the red box with the last error; the backfill's
//  meter, its facts, the segment counts (the error count
//  alarming), the newest segment errors and the retry button
//  that only failed segments enable; a stream the overview
//  leaves out.
//
//  Then the actions, each asserted to the exact request it
//  sends and to nothing being sent before the confirmation
//  says so: pausing a LIVE tail asks for the stream's name to
//  be typed (and explains what stops), resuming it and
//  pausing / resuming a backfill are a plain confirm, the
//  retry names how many segments go back; each toasts its own
//  sentence, and the panel shows the state the refresh after
//  the action brings.
//
//  The generic behaviour of the confirmation (Esc, a cancel,
//  the busy dialog, the failure toasts, the 401) is tested
//  once, in actions.test.jsx. The retry question's noun, and
//  its toast's, agrees with the count — singular for one
//  segment, plural for any other count.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach } from 'vitest';
import { screen, within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { panel, pollingClock, valueAfter } from '../../support/d/screen';
import {
  clearToasts, confirmAction, confirmation, confirmationClosed, expectToast, overviewWith, posted, renderSystem, systemLoaded,
} from '../../support/d/system';


// The pause route of both streams and its answer
const PAUSE = '/control/streams/:stream/pause';
const FILLS_PAUSE = '/django/api/control/streams/fills/pause';
const DISCOVERY_PAUSE = '/django/api/control/streams/discovery/pause';

// A backfill half done: segments queued, running and failed,
// with the newest segment error
const BACKFILL_WITH_ERRORS = {
  blocks_done: 3580000, blocks_total: 8424242, percent: 42.5, rows: 21000000,
  segments: { pending: 80, running: 4, done: 82, error: 3 }, workers: 4,
  errors: [{ start_block: 90000000, next_block: 90012345, error: 'eth_getLogs: response size exceeded' }],
};


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// streamCard
// -----------------------------------------------------------
//
// One stream's card inside the streams panel, found by the
// stream's name. The card holds the name with what the stream
// carries, the live block, a divider and the backfill block,
// in that order.
//
// Used by:
//   - liveHalf, backfillHalf (below)
//   - the stream tests
// -----------------------------------------------------------

function streamCard(label) {
  return within(panel('Streams')).getByText(label, { selector: 'div' }).parentElement.parentElement;
}







// -----------------------------------------------------------
// liveHalf
// -----------------------------------------------------------
//
// The live block of a stream's card — the fills stream's
// unless the test names the other.
//
// Used by:
//   - the live tail and pause tests
// -----------------------------------------------------------

const liveHalf = (label = 'Fills') => streamCard(label).children[1];







// -----------------------------------------------------------
// backfillHalf
// -----------------------------------------------------------
//
// The backfill block of a stream's card — the fills stream's
// unless the test names the other.
//
// Used by:
//   - the backfill and retry tests
// -----------------------------------------------------------

const backfillHalf = (label = 'Fills') => streamCard(label).children[3];







// -----------------------------------------------------------
// fact
// -----------------------------------------------------------
//
// The value of one of a block's facts — a small grey label
// over its value.
//
// Used by:
//   - the live tail and backfill tests
// -----------------------------------------------------------

const fact = (block, label) => valueAfter(block, label, { selector: 'div' });







// -----------------------------------------------------------
// factTitle
// -----------------------------------------------------------
//
// The tooltip on the value of one of a block's facts (the
// safe-head distance, the exact time, the exact block
// counts).
//
// Used by:
//   - the live tail and backfill tests
// -----------------------------------------------------------

const factTitle = (block, label) => [...block.querySelectorAll('div')].find((el) => el.textContent === label).nextElementSibling.getAttribute('title');







// -----------------------------------------------------------
// liveSwitch
// -----------------------------------------------------------
//
// A stream's live pause switch, as its label names it; on
// means the tail is running.
//
// Used by:
//   - the live tail and pause tests
// -----------------------------------------------------------

const liveSwitch = (stream = 'Fills') => screen.getByRole('switch', { name: `"${stream}" live tail` });







// -----------------------------------------------------------
// backfillSwitch
// -----------------------------------------------------------
//
// A stream's backfill pause switch, as its label names it; on
// means the workers are running.
//
// Used by:
//   - the backfill and pause tests
// -----------------------------------------------------------

const backfillSwitch = (stream = 'Fills') => screen.getByRole('switch', { name: `"${stream}" backfill` });







// -----------------------------------------------------------
// renderWith
// -----------------------------------------------------------
//
// Mounts the page with the overview answered by an edited
// copy of the fixture, and waits for it to land.
//
// Used by:
//   - the stream tests
// -----------------------------------------------------------

async function renderWith(edit) {
  given.json('get', '/control/overview', overviewWith(edit));
  const rendered = renderSystem();
  await systemLoaded();
  return rendered;
}







// -----------------------------------------------------------
// The streams
// -----------------------------------------------------------
//
// Both stream cards, and a stream the overview leaves out.
// -----------------------------------------------------------

describe('Streams panel — the two streams', () => {

  it('names both streams and what each carries, under the panel subtitle', async () => {
    renderSystem();
    await systemLoaded();

    const box = panel('Streams');
    expect(within(box).getByText('Live chain streams and the V2-era backfill; a pause takes effect after the current step')).toBeInTheDocument();
    expect(within(streamCard('Fills')).getByText('OrderFilled events from the Polymarket exchange contracts')).toBeInTheDocument();
    expect(within(streamCard('Market discovery')).getByText('New markets, questions and resolutions from the chain')).toBeInTheDocument();
  });


  it('shows a dash for a stream the overview leaves out, with no switches of its own', async () => {
    await renderWith((body) => { delete body.streams.discovery; });

    const card = streamCard('Market discovery');
    expect(within(card).getByText('—')).toBeInTheDocument();
    expect(within(card).queryByRole('switch')).toBeNull();
    expect(within(streamCard('Fills')).getAllByRole('switch')).toHaveLength(2);
  });
});







// -----------------------------------------------------------
// The live tail
// -----------------------------------------------------------
//
// The clock frozen at the fixtures' moment: the tails were
// updated 4 s before it.
// -----------------------------------------------------------

describe('Streams panel — the live tail', () => {

  beforeEach(() => {
    freezeClock();
  });


  it('reads a fresh tail: "Running", the next block, 2 blocks behind, updated "just now", the rows compact', async () => {
    renderSystem();
    await systemLoaded();

    const live = liveHalf();
    expect(within(live).getByText('Live tail')).toBeInTheDocument();
    expect(within(live).getByText('Running')).toBeInTheDocument();
    expect(fact(live, 'Next block')).toBe('#96,412,881');
    expect(fact(live, 'Behind')).toBe('2 blocks');
    expect(fact(live, 'Updated')).toBe('just now');
    expect(fact(live, 'Rows')).toBe('52.8M');
    expect(fact(liveHalf('Market discovery'), 'Rows')).toBe('2.8M');
  });


  it('puts the safe-head distance and the exact local update time in the tooltips', async () => {
    renderSystem();
    await systemLoaded();

    expect(factTitle(liveHalf(), 'Behind')).toBe('2 blocks behind the safe head');
    expect(factTitle(liveHalf(), 'Updated')).toBe('2026-10-26 13:59:56');
  });


  it('shows the live switch on and "Active" next to it while the tail runs', async () => {
    renderSystem();
    await systemLoaded();

    expect(liveSwitch()).toBeChecked();
    expect(liveSwitch('Market discovery')).toBeChecked();
    expect(within(liveHalf()).getByText('Active')).toBeInTheDocument();
  });


  it.each([
    ['a tail idle for 90 s', 'Lagging', { updated_at: f.at(-90) }],
    ['a tail idle for 400 s', 'Stopped', { updated_at: f.at(-400) }],
    ['a tail that never reported', 'Unknown', { updated_at: null }],
  ])('reads %s as "%s"', async (_, chip, live) => {
    await renderWith((body) => { Object.assign(body.streams.fills.live, live); });

    expect(within(liveHalf()).getByText(chip)).toBeInTheDocument();
    expect(within(liveHalf()).queryByText('Running')).toBeNull();
  });


  it('turns the chip to "Error" with the error as its tooltip, and shows the error in a box', async () => {
    await renderWith((body) => { body.streams.fills.live.last_error = 'eth_getLogs timed out'; });

    const live = liveHalf();
    expect(within(live).getByText('Error')).toHaveAttribute('title', 'eth_getLogs timed out');
    expect(within(live).getByText('eth_getLogs timed out')).toBeInTheDocument();
    expect(within(liveHalf('Market discovery')).queryByText('Error')).toBeNull();
  });


  it('says how far behind a lagging tail is, and "Unknown" when the head is not known', async () => {
    await renderWith((body) => {
      body.streams.fills.live.blocks_behind = 2400;
      body.streams.discovery.live.blocks_behind = null;
    });

    expect(fact(liveHalf(), 'Behind')).toBe('2,400 blocks');
    expect(factTitle(liveHalf(), 'Behind')).toBe('2,400 blocks behind the safe head');
    expect(fact(liveHalf('Market discovery'), 'Behind')).toBe('Unknown');
    expect(factTitle(liveHalf('Market discovery'), 'Behind')).toBe('The chain head has not been reported yet');
  });


  it('counts a tail a single block behind in the singular, and one at the head in the plural', async () => {
    await renderWith((body) => {
      body.streams.fills.live.blocks_behind = 1;
      body.streams.discovery.live.blocks_behind = 0;
    });

    expect(fact(liveHalf(), 'Behind')).toBe('1 block');
    expect(fact(liveHalf('Market discovery'), 'Behind')).toBe('0 blocks');
  });


  it('reads "None" and dashes for a stream without a live tail', async () => {
    await renderWith((body) => { body.streams.fills.live = null; });

    const live = liveHalf();
    expect(within(live).getByText('None')).toBeInTheDocument();
    expect(fact(live, 'Next block')).toBe('—');
    expect(fact(live, 'Behind')).toBe('Unknown');
    expect(fact(live, 'Updated')).toBe('—');
    expect(fact(live, 'Rows')).toBe('—');
  });


  it('shows a paused tail as "Paused" — the chip and the switch turned off', async () => {
    await renderWith((body) => { body.streams.fills.paused.live = true; });

    const live = liveHalf();
    expect(liveSwitch()).not.toBeChecked();
    expect(within(live).getAllByText('Paused')).toHaveLength(2);
    expect(within(live).queryByText('Running')).toBeNull();
    expect(within(live).queryByText('Active')).toBeNull();
    expect(backfillSwitch()).toBeChecked();
  });
});







// -----------------------------------------------------------
// The backfill
// -----------------------------------------------------------
//
// The meter, the facts, the segment counts and errors, the
// retry button's state.
// -----------------------------------------------------------

describe('Streams panel — the backfill', () => {

  it('shows a finished backfill: the full meter, the blocks, rows, workers and nothing left', async () => {
    renderSystem();
    await systemLoaded();

    const backfill = backfillHalf();
    const meter = within(backfill).getByRole('progressbar', { name: 'Fills: backfill progress' });
    expect(meter).toHaveAttribute('aria-valuenow', '100');
    expect(meter.nextElementSibling).toHaveTextContent('100.0%');
    expect(within(backfill).getByText('History backfill')).toBeInTheDocument();
    expect(fact(backfill, 'Blocks')).toBe('8.4M / 8.4M');
    expect(factTitle(backfill, 'Blocks')).toBe('8,424,242 / 8,424,242');
    expect(fact(backfill, 'Rows')).toBe('791.9M');
    expect(fact(backfill, 'Workers')).toBe('0');
    expect(fact(backfill, 'Segments')).toBe('0 left');
    expect(fact(backfillHalf('Market discovery'), 'Rows')).toBe('42.3M');
  });


  it('counts the segments by state and keeps "Retry failed" disabled while none failed', async () => {
    renderSystem();
    await systemLoaded();

    const backfill = backfillHalf();
    for (const chip of ['Pending 0', 'Running 0', 'Done 169', 'Failed 0']) {
      expect(within(backfill).getByText(chip)).toBeInTheDocument();
    }
    expect(within(backfill).getByRole('button', { name: 'Retry failed' })).toBeDisabled();
  });


  it('shows a backfill under way: the meter at its percent, what is left, the workers, the newest segment error', async () => {
    await renderWith((body) => { body.streams.fills.backfill = structuredClone(BACKFILL_WITH_ERRORS); });

    const backfill = backfillHalf();
    expect(within(backfill).getByRole('progressbar', { name: 'Fills: backfill progress' })).toHaveAttribute('aria-valuenow', '42.5');
    expect(within(backfill).getByText('42.5%')).toBeInTheDocument();
    expect(fact(backfill, 'Blocks')).toBe('3.6M / 8.4M');
    expect(fact(backfill, 'Rows')).toBe('21M');
    expect(fact(backfill, 'Segments')).toBe('84 left');
    expect(fact(backfill, 'Workers')).toBe('4');
    for (const chip of ['Pending 80', 'Running 4', 'Done 82', 'Failed 3']) {
      expect(within(backfill).getByText(chip)).toBeInTheDocument();
    }
    expect(within(backfill).getByText('Segment from #90,000,000 (stopped at #90,012,345)')).toBeInTheDocument();
    expect(within(backfill).getByText('eth_getLogs: response size exceeded')).toBeInTheDocument();
    expect(within(backfill).getByRole('button', { name: 'Retry failed' })).toBeEnabled();
  });


  it('prints a percent under 10 with two decimals', async () => {
    await renderWith((body) => { body.streams.discovery.backfill.percent = 7.25; });

    expect(within(backfillHalf('Market discovery')).getByText('7.25%')).toBeInTheDocument();
  });


  it('draws an empty meter and dashes for a stream with no backfill', async () => {
    await renderWith((body) => { body.streams.discovery.backfill = null; });

    const backfill = backfillHalf('Market discovery');
    const meter = within(backfill).getByRole('progressbar', { name: 'Market discovery: backfill progress' });
    expect(meter).not.toHaveAttribute('aria-valuenow');
    expect(meter.nextElementSibling).toHaveTextContent('—');
    expect(fact(backfill, 'Blocks')).toBe('—');
    expect(fact(backfill, 'Rows')).toBe('—');
    expect(fact(backfill, 'Segments')).toBe('0 left');
    expect(within(backfill).getByRole('button', { name: 'Retry failed' })).toBeDisabled();
  });


  it('shows a paused backfill with its own "Paused" chip and its switch off', async () => {
    await renderWith((body) => { body.streams.fills.paused.backfill = true; });

    expect(backfillSwitch()).not.toBeChecked();
    expect(liveSwitch()).toBeChecked();
    expect(within(backfillHalf()).getAllByText('Paused')).toHaveLength(2);
    expect(within(liveHalf()).queryByText('Paused')).toBeNull();
  });
});







// -----------------------------------------------------------
// Pausing and resuming a live tail
// -----------------------------------------------------------
//
// Pausing stops realtime ingestion: the stream's name must be
// typed. Resuming is a plain confirm.
// -----------------------------------------------------------

describe('Streams panel — pausing and resuming a live tail', () => {

  it('asks before pausing the fills tail: what stops, and the stream\'s name to type — nothing is sent yet', async () => {
    const calls = given.capture('post', PAUSE, f.streamPaused('fills', 'live', true));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(liveSwitch());

    const dialog = await confirmation('Pause the "Fills" live tail?');
    expect(within(dialog).getByText('Real-time recording stops after the current step (up to ~15 s).')).toBeInTheDocument();
    expect(within(dialog).getByText(/^While the tail is paused, new fills are not recorded and the data\s+goes stale\. Once resumed, the tail catches up on the blocks it missed\.$/)).toBeInTheDocument();
    expect(within(dialog).getByText(/This is an important action\. To confirm, type/)).toBeInTheDocument();
    expect(within(dialog).getByText('fills', { selector: 'code' })).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'Pause' })).toBeDisabled();
    expect(calls).toHaveLength(0);
  });


  it.each([
    ['the name capitalised', 'Fills'],
    ['part of the name', 'fill'],
    ['the other stream', 'discovery'],
  ])('keeps "Pause" disabled for %s', async (_, typed) => {
    const { user } = renderSystem();
    await systemLoaded();
    await user.click(liveSwitch());
    const dialog = await confirmation('Pause the "Fills" live tail?');

    await user.type(within(dialog).getByPlaceholderText('fills'), typed);

    expect(within(dialog).getByRole('button', { name: 'Pause' })).toBeDisabled();
  });


  it('pauses the fills tail once "fills" is typed: the exact POST, the toast, the dialog closed', async () => {
    const calls = given.capture('post', PAUSE, f.streamPaused('fills', 'live', true));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(liveSwitch());
    await confirmAction(user, { title: 'Pause the "Fills" live tail?', phrase: 'fills', confirm: 'Pause' });

    expect(posted(calls)).toEqual([[FILLS_PAUSE, { target: 'live', paused: true }]]);
    expect(calls[0].params).toEqual({ stream: 'fills' });
    await expectToast('"Fills" live tail paused');
  });


  it('accepts the typed name with spaces around it', async () => {
    const calls = given.capture('post', PAUSE, f.streamPaused('fills', 'live', true));
    const { user } = renderSystem();
    await systemLoaded();
    await user.click(liveSwitch());
    const dialog = await confirmation('Pause the "Fills" live tail?');

    await user.type(within(dialog).getByPlaceholderText('fills'), '  fills ');
    await user.click(within(dialog).getByRole('button', { name: 'Pause' }));

    await expectToast('"Fills" live tail paused');
    expect(posted(calls)).toEqual([[FILLS_PAUSE, { target: 'live', paused: true }]]);
  });


  it('asks for "discovery" to pause the discovery tail, and says market events stop', async () => {
    const calls = given.capture('post', PAUSE, f.streamPaused('discovery', 'live', true));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(liveSwitch('Market discovery'));
    const dialog = await confirmation('Pause the "Market discovery" live tail?');
    expect(within(dialog).getByText(/^While the tail is paused, new market events are not recorded/)).toBeInTheDocument();
    expect(within(dialog).queryByPlaceholderText('fills')).toBeNull();
    await confirmAction(user, { title: 'Pause the "Market discovery" live tail?', phrase: 'discovery', confirm: 'Pause' });

    expect(posted(calls)).toEqual([[DISCOVERY_PAUSE, { target: 'live', paused: true }]]);
    await expectToast('"Market discovery" live tail paused');
  });


  it('resumes a paused tail with a plain confirm — no name to type', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.streams.fills.paused.live = true; }));
    const calls = given.capture('post', PAUSE, f.streamPaused('fills', 'live', false));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(liveSwitch());
    const dialog = await confirmation('Resume the "Fills" live tail?');
    expect(within(dialog).getByText('The live tail starts recording new chain events again.')).toBeInTheDocument();
    expect(within(dialog).queryByRole('textbox')).toBeNull();
    expect(calls).toHaveLength(0);
    await confirmAction(user, { title: 'Resume the "Fills" live tail?', confirm: 'Resume' });

    expect(posted(calls)).toEqual([[FILLS_PAUSE, { target: 'live', paused: false }]]);
    await expectToast('"Fills" live tail resumed');
  });


  it('shows the paused tail as soon as the refresh after the action brings it', async () => {
    pollingClock();
    given.sequence('get', '/control/overview', [
      { body: f.controlOverview() },
      { body: overviewWith((body) => { body.streams.fills.paused.live = true; }) },
    ]);
    const { user } = renderSystem();
    await systemLoaded();
    expect(liveSwitch()).toBeChecked();

    await user.click(liveSwitch());
    await confirmAction(user, { title: 'Pause the "Fills" live tail?', phrase: 'fills', confirm: 'Pause' });

    await expectToast('"Fills" live tail paused');
    expect(liveSwitch()).not.toBeChecked();
    expect(within(liveHalf()).getAllByText('Paused')).toHaveLength(2);
  });
});







// -----------------------------------------------------------
// Pausing and resuming a backfill
// -----------------------------------------------------------
//
// A plain confirm both ways — the workers finish their step
// and keep their progress.
// -----------------------------------------------------------

describe('Streams panel — pausing and resuming a backfill', () => {

  it('pauses the fills backfill after a plain confirm that says the progress is kept', async () => {
    const calls = given.capture('post', PAUSE, f.streamPaused('fills', 'backfill', true));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(backfillSwitch());
    const dialog = await confirmation('Pause the "Fills" backfill?');
    expect(within(dialog).getByText('The workers finish their current step and stop; the segments keep their progress.')).toBeInTheDocument();
    expect(within(dialog).queryByRole('textbox')).toBeNull();
    expect(calls).toHaveLength(0);
    await confirmAction(user, { title: 'Pause the "Fills" backfill?', confirm: 'Pause' });

    expect(posted(calls)).toEqual([[FILLS_PAUSE, { target: 'backfill', paused: true }]]);
    await expectToast('"Fills" backfill paused');
  });


  it('resumes a paused backfill: the workers take the waiting segments again', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.streams.discovery.paused.backfill = true; }));
    const calls = given.capture('post', PAUSE, f.streamPaused('discovery', 'backfill', false));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(backfillSwitch('Market discovery'));
    const dialog = await confirmation('Resume the "Market discovery" backfill?');
    expect(within(dialog).getByText('The workers start taking the pending segments again.')).toBeInTheDocument();
    await confirmAction(user, { title: 'Resume the "Market discovery" backfill?', confirm: 'Resume' });

    expect(posted(calls)).toEqual([[DISCOVERY_PAUSE, { target: 'backfill', paused: false }]]);
    await expectToast('"Market discovery" backfill resumed');
  });
});







// -----------------------------------------------------------
// Retrying failed segments
// -----------------------------------------------------------
//
// The failed segments counted in the question, the count the
// backend reset in the toast.
// -----------------------------------------------------------

describe('Streams panel — retrying failed segments', () => {

  it('names how many failed segments go back to the queue, and sends the stream only after the confirm', async () => {
    given.json('get', '/control/overview', overviewWith((body) => { body.streams.fills.backfill = structuredClone(BACKFILL_WITH_ERRORS); }));
    const calls = given.capture('post', '/control/segments/retry', f.segmentsRetried('fills', 3));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(within(backfillHalf()).getByRole('button', { name: 'Retry failed' }));
    const dialog = await confirmation('Retry 3 failed segments?');
    expect(within(dialog).getByText('The failed segments go back into the queue with their error count cleared and are picked up at once.')).toBeInTheDocument();
    expect(calls).toHaveLength(0);
    await confirmAction(user, { title: 'Retry 3 failed segments?', confirm: 'Retry' });

    expect(posted(calls)).toEqual([['/django/api/control/segments/retry', { stream: 'fills' }]]);
    await expectToast('Requeued 3 failed segments');
  });


  it('toasts the count the backend actually reset, and 0 when it names none', async () => {
    given.json('get', '/control/overview', overviewWith((body) => {
      body.streams.discovery.backfill = { ...structuredClone(BACKFILL_WITH_ERRORS), segments: { pending: 0, running: 0, done: 10, error: 4 } };
    }));
    let retries = 0;
    const calls = given.capture('post', '/control/segments/retry', () => {
      retries += 1;
      return retries === 1 ? f.segmentsRetried('discovery', 11) : {};
    });
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(within(backfillHalf('Market discovery')).getByRole('button', { name: 'Retry failed' }));
    await confirmAction(user, { title: 'Retry 4 failed segments?', confirm: 'Retry' });
    await expectToast('Requeued 11 failed segments');

    await user.click(within(backfillHalf('Market discovery')).getByRole('button', { name: 'Retry failed' }));
    await confirmAction(user, { title: 'Retry 4 failed segments?', confirm: 'Retry' });
    await expectToast('Requeued 0 failed segments');
    expect(posted(calls)).toEqual([
      ['/django/api/control/segments/retry', { stream: 'discovery' }],
      ['/django/api/control/segments/retry', { stream: 'discovery' }],
    ]);
  });


  // English takes the singular after exactly 1 and the
  // plural after every other count — the plural must not
  // stand for a single segment
  it('words the retry question to agree with the count', async () => {
    given.json('get', '/control/overview', overviewWith((body) => {
      body.streams.fills.backfill = { ...structuredClone(BACKFILL_WITH_ERRORS), segments: { pending: 0, running: 0, done: 10, error: 1 } };
      body.streams.discovery.backfill = { ...structuredClone(BACKFILL_WITH_ERRORS), segments: { pending: 0, running: 0, done: 10, error: 12 } };
    }));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(within(backfillHalf()).getByRole('button', { name: 'Retry failed' }));
    const one = await screen.findByRole('heading', { level: 2, name: /^Retry 1 / });
    expect(one.textContent).toBe('Retry 1 failed segment?');
    await user.keyboard('{Escape}');
    await confirmationClosed(one.textContent);

    await user.click(within(backfillHalf('Market discovery')).getByRole('button', { name: 'Retry failed' }));
    const twelve = await screen.findByRole('heading', { level: 2, name: /^Retry 12 / });
    expect(twelve.textContent).toBe('Retry 12 failed segments?');
  });


  it('words the toast to agree with the count the backend reset — one segment in the singular', async () => {
    given.json('get', '/control/overview', overviewWith((body) => {
      body.streams.fills.backfill = { ...structuredClone(BACKFILL_WITH_ERRORS), segments: { pending: 0, running: 0, done: 10, error: 1 } };
    }));
    given.json('post', '/control/segments/retry', f.segmentsRetried('fills', 1));
    const { user } = renderSystem();
    await systemLoaded();

    await user.click(within(backfillHalf()).getByRole('button', { name: 'Retry failed' }));
    await confirmAction(user, { title: 'Retry 1 failed segment?', confirm: 'Retry' });

    await expectToast('Requeued 1 failed segment');
  });
});
