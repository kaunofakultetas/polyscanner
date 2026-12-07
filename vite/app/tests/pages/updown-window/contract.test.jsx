// -----------------------------------------------------------
//  [*] Tests — the up/down window page's backend contract
//
//  The contract matrix (support/backend/contract.js) for the
//  one endpoint the page reads, GET /updown/windows/{id},
//  mounted on the fixtures' BTC window: every failure must
//  reach the screen the way this page shows one — the red
//  alert with its short summary and the backend's sentence,
//  except a 404, which is the page's own "Window not found"
//  — the breadcrumb still standing; a lost session must
//  restart at /login remembering the window; every malformed
//  body must leave the page standing, a hang must hold
//  "Loading the window…" and a slow answer must land.
// -----------------------------------------------------------

import { screen } from '@testing-library/react';
import { beforeEach, expect } from 'vitest';
import { describeEndpointContract, expectQueryError, SAYS } from '../../support/backend/contract';
import { freezeClock } from '../../support/setup';
import * as f from '../../support/backend/fixtures';
import { renderWindow, windowLoaded } from '../../support/d/window';


// Every test starts with the clock frozen where the
// fixtures are timed — the window open, three minutes left
beforeEach(() => {
  freezeClock();
});







// -----------------------------------------------------------
// GET /updown/windows/{condition_id}
// -----------------------------------------------------------
//
// The page's one read: a failure is the alert (a 404 the
// page's own not-found), a hang the loading filler.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/updown/windows/:conditionId',
  fixture: f.updownWindow(),
  route: `/edges/crypto-updown/window/${f.MARKET_UPDOWN}`,
  render: () => { renderWindow(); },
  chrome: () => screen.getByRole('navigation', { name: 'Breadcrumb' }),
  loaded: async () => {
    await windowLoaded();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('BTC · 5 min · 13:58–14:03');
  },
  failed: async (says) => {
    if (says.summary === SAYS.notFound) {
      expect(await screen.findByText('Window not found')).toBeInTheDocument();
      return;
    }
    await expectQueryError(says);
  },
  loading: () => screen.getByText('Loading the window…'),
});
